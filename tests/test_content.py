"""Your own artifacts, weapons, sets, characters and buffs, read from text files."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gsim import artifacts
from gsim.build import load_team
from gsim.content import Content
from gsim.engine import Sim
from gsim.errors import TeamFileError

TEAM = """
rotation = {rotation}
{top}
[fight]
duration = 20
clear_particles_every = []
[characters.bennett]
constellation = {cons}
weapon = {{ name = "{weapon}", refinement = 5 }}
artifacts = {artifacts}
"""


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def custom(self, name, text):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)

    def team(self, artifacts="{}", weapon="favoniussword", top="", rotation='["bennett N4"]', cons=0, extra=""):
        path = self.folder / "team.toml"
        path.write_text(TEAM.format(artifacts=artifacts, weapon=weapon, top=top, rotation=rotation,
                                    cons=cons) + extra)
        return load_team(path, custom=self.folder)

    def sim(self, **options):
        return Sim(self.team(**options), log=True).run()

    def refuses(self, message, **options):
        with self.assertRaisesRegex(TeamFileError, message):
            self.sim(**options)


class SavedArtifacts(Folder):
    def setUp(self):
        super().setUp()
        self.custom("artifacts.toml", """
[loadouts]
pyro = ["my flower", "my goblet"]
["my flower"]
piece = "flower"
main = "hp"
on = "bennett"
subs = { cr = 10.5, "atk%" = 5.8 }
["my goblet"]
piece = "goblet"
main = "pyro%"
rarity = 4
level = 16
""")

    def test_every_way_to_wear_them(self):
        for given in ('["my flower", "my goblet"]', '"pyro"', '{ flower = "my flower", goblet = "my goblet" }'):
            stats = self.team(artifacts=given).builds[0].stats
            self.assertAlmostEqual(stats["cr"], 0.155)
            self.assertAlmostEqual(stats["pyro%"], 0.348)
        self.assertEqual(self.team(artifacts='"equipped"').builds[0].main_stats, {"hp": 4780})

    def test_mistakes(self):
        self.refuses("no saved artifact 'nope'", artifacts='["nope"]')
        self.refuses("is a flower, not a plume", artifacts='{ plume = "my flower" }')
        self.refuses("no loadout", artifacts='"nope"')

    def test_one_artifact_cannot_be_worn_twice(self):
        self.refuses("both wear", artifacts='["my flower"]', extra="""
[characters.kaeya]
weapon = { name = "favoniussword" }
artifacts = ["my flower"]
""")

    def test_scanner_export(self):
        self.custom("artifacts.json", json.dumps({"format": "GOOD", "artifacts": [{
            "setKey": "ViridescentVenerer", "slotKey": "sands", "level": 20, "rarity": 5,
            "mainStatKey": "atk_", "location": "Bennett",
            "substats": [{"key": "critRate_", "value": 3.9}, {"key": "", "value": 0}]}]}))
        build = self.team(artifacts='["bennett-sands"]').builds[0]
        self.assertAlmostEqual(build.stats["atk%"], 0.466)
        self.assertAlmostEqual(build.stats["cr"], 0.089)

    def test_adding_one_by_answering_questions(self):
        answers = iter(["sands", "viridescent", "", "20", "atk%", "cr 10.5, cd 14.8", "new sands"])
        with mock.patch("builtins.input", lambda _: next(answers)), \
                contextlib.redirect_stdout(io.StringIO()):
            artifacts.add_piece(self.folder / "artifacts.toml")
        build = self.team(artifacts='["my flower", "new sands"]').builds[0]
        self.assertAlmostEqual(build.stats["cr"], 0.05 + 0.105 + 0.105)


class CustomFiles(Folder):
    def damage(self, sim, name="Normal 1"):
        return next(row["damage"] for row in sim.log if row["ability"] == name)

    def test_buff_in_the_team_file(self):
        plain = self.damage(self.sim())
        buffed = self.damage(self.sim(top='[[buffs]]\nname = "Food"\nstats = { "dmg%" = 50 }\n'))
        self.assertAlmostEqual(buffed / plain, 1.5, places=2)

    def test_buff_only_for_some_attacks(self):
        top = '[[buffs]]\nonly = "burst"\nstats = { "dmg%" = 50 }\n'
        self.assertEqual(self.damage(self.sim(top=top)), self.damage(self.sim()))

    def test_buff_from_a_stat(self):
        top = '[[buffs]]\nby = "bennett"\nstats = { "dmg%" = 10 }\nof = "er"\nper = 10\nup_to = 40\n'
        self.assertAlmostEqual(self.damage(self.sim(top=top)) / self.damage(self.sim()), 1.4, places=2)

    def test_custom_weapon(self):
        self.custom("weapons.toml", """
[testblade]
type = "sword"
base_atk = 1000
stats = { cr = 95 }
effects = [{ when = "N", stacks = 3, seconds = 10, stats = { "dmg%" = [1, 2, 3, 4, 10] } }]
""")
        sim = self.sim(weapon="testblade")
        self.assertGreater(sim.characters[0].base_atk, 1100)
        bonuses = [row["DMG bonus %"] for row in sim.log if row["ability"].startswith("Normal")]
        self.assertEqual(bonuses[:4], [10, 20, 30, 30])

    def test_custom_set(self):
        self.custom("sets.toml", '[testset]\n2 = [{ stats = { "physical%" = 30 } }]\n')
        worn = '{ flower = { main = "hp", set = "testset" }, plume = { main = "atk", set = "testset" } }'
        sim = self.sim(artifacts=worn)
        self.assertEqual(sim.log[0]["DMG bonus %"], 30)

    def test_custom_character(self):
        self.custom("characters/newbie.toml", """
element = "cryo"
weapon = "claymore"
energy = 60
base = { hp = 12000, atk = 300, def = 700, stats = { cd = 38.4 } }
normal = [{ hits = [{ at = 20, percent = 100 }], cancels = { other = 40 } }]
[skill]
cooldown = 10
hits = [{ at = 10, percent = 300, gauge = 1, particles = 3 }]
cancels = { other = 30 }
""")
        sim = self.sim(rotation='["newbie E N2"]', extra="""
[characters.newbie]
weapon = { name = "favoniusgreatsword" }
""")
        self.assertEqual({row["element"] for row in sim.log}, {"cryo", "physical"})

    def test_missing_effects_show_the_official_text(self):
        self.refuses("is not implemented: \".*Shield", weapon="summitshaper")
        team = self.team(weapon="summitshaper", top="ignore_missing = true")
        self.assertTrue(any("is not simulated" in w for w in team.warnings))

    def test_mistakes_are_explained(self):
        for top, message in (('[[buffs]]\nstats = { luck = 5 }', "unknown stat 'luck'"),
                             ('[[buffs]]\nwhen = "lunch"\nstats = { em = 5 }', "unknown trigger 'lunch'"),
                             ('[[buffs]]\nwhile = "enemy sad"\nstats = { em = 5 }', "unknown element"),
                             ('[[buffs]]\nto = "nobody"\nstats = { em = 5 }', "'to' can't be 'nobody'"),
                             ('[[buffs]]\nwhile = "on field"\nstats = { em = 5 }', "depends on one character"),
                             ('[[buffs]]\nof = "em"\nstats = { em = 5 }', "depends on one character"),
                             ('[[buffs]]\nstat = { em = 5 }', "unknown setting stat")):
            self.refuses(message, top=top)


class Guide(Folder):
    """Every example in docs/adding-content.md works as written."""

    def test_the_examples(self):
        blocks = re.findall(r"```toml\n# (\S+)\n(.*?)```", Path("docs/adding-content.md").read_text(), re.S)
        examples = dict(blocks)
        self.assertEqual(len(blocks), len(examples))
        for name, text in examples.items():
            if name.startswith("custom/"):
                self.custom(name.removeprefix("custom/"), text)
        self.sim(top=examples["team"], rotation='["bennett E Q N2"]')
        for line in examples["artifacts"].splitlines():
            self.assertAlmostEqual(self.team(artifacts=line.partition("=")[2].partition("  #")[0])
                                   .builds[0].artifact_stats["pyro%"], 0.466)
        self.assertGreater(self.sim(weapon="myfirstsword", rotation='["bennett E"]').damage["bennett", "Echo"], 0)
        self.sim(weapon="summitshaper")
        worn = ', '.join(f'{piece} = {{ main = "{main}", set = "myfirstset" }}' for piece, main in (
            ("flower", "hp"), ("plume", "atk"), ("sands", "atk%"), ("circlet", "cr")))
        self.sim(artifacts=f"{{ {worn} }}")
        sim = self.sim(rotation='["newbie E Q N2 C W600"]', extra="""
[characters.newbie]
constellation = 1
weapon = { name = "favoniussword" }
""")
        self.assertGreater(sim.damage["newbie", "Snowfall"], 0)
        for top, plunge in (("", "PL"), ('[[buffs]]\nstatus = "high-jump"', "PH")):
            sim = self.sim(rotation=f'["newbie J {plunge} N1"]', top=top, extra="""
[characters.newbie]
weapon = { name = "favoniussword" }
""")
            self.assertGreater(sim.damage["newbie", {"PL": "Low", "PH": "High"}[plunge] + " Plunge"], 0)


class EverythingWeShip(Folder):
    def test_all_weapons_and_sets_can_be_connected(self):
        content = Content(self.folder)
        for weapon, connect in content.weapons.items():
            for refinement in (1, 5):
                with self.subTest(weapon=weapon):
                    sim = Sim(self.team())
                    connect(sim, sim.characters[0], refinement)
                    sim.run()
        for name, connect in content.sets.items():
            with self.subTest(set=name):
                sim = Sim(self.team())
                connect(sim, sim.characters[0], 4)
                sim.run()

    def test_all_shipped_teams_run(self):
        for path in Path(__file__).parent.parent.glob("teams/*.toml"):
            with self.subTest(team=path.name):
                self.assertGreater(sum(Sim(load_team(path)).run().damage.values()), 0)

    def test_every_constellation_works(self):
        for name in ("bennett",):
            for cons in range(7):
                self.sim(cons=cons, rotation=f'["{name} E? Q? N4"]')


if __name__ == "__main__":
    unittest.main()
