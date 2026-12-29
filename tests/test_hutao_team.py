"""Hu Tao, Yelan, Mona, Fischl's C6, the dash cooldown and the 7.4 betas."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gsim.build import load_team
from gsim.engine import Sim
from gsim.errors import TeamFileError
from gsim.gear import WEAPONS as GEAR

WEAPONS = {"hutao": "deathmatch", "yelan": "favoniuswarbow", "fischl": "thestringless",
           "mona": "thrillingtalesofdragonslayers", "zhongli": "blacktassel",
           "pingmo": "favoniuslance"}


def play(rotation, seconds=20, cons=None, version="live", sets=None, refinements=None):
    names = dict.fromkeys(line.split()[0] for line in rotation)
    text = f"version = '{version}'\nrotation = {rotation}\n[fight]\nduration = {seconds}\nclear_particles_every = []\n"
    for name in names:
        text += (f"[characters.{name}]\nconstellation = {(cons or {}).get(name, 0)}\n"
                 f'weapon = {{ name = "{WEAPONS[name]}", refinement = {(refinements or {}).get(name, 1)} }}\n'
                 f"[characters.{name}.artifacts]\n")
        if name in (sets or {}):
            text += "".join(f'{piece} = {{ set = "{sets[name]}", main = "{main}", level = 0 }}\n'
                            for piece, main in (("flower", "hp"), ("plume", "atk"), ("sands", "hp%"),
                                                ("goblet", "hp%")))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "team.toml")
        path.write_text(text)
        return Sim(load_team(path, custom=folder), log=True).run()


def hits(sim, ability):
    return [h for h in sim.log if h["ability"] == ability]


class HuTao(unittest.TestCase):
    def test_paramita_raises_atk_from_hp_up_to_the_cap(self):
        sim = play(["hutao E W600"], seconds=1)
        hutao = sim.by_name["hutao"]
        self.assertAlmostEqual(hutao.paramita_atk,
                               min(hutao.talent("skill", 2) * hutao.total("hp"), 4 * hutao.base_atk))
        self.assertAlmostEqual(hutao.hp_share, 0.35)

    def test_attacks_are_pyro_only_in_paramita(self):
        log = play(["hutao N1 E N1 W600 N1"], seconds=13).log
        self.assertEqual([h["element"] for h in log if h["ability"].startswith("Normal")][:3],
                         ["physical", "pyro", "physical"])

    def test_blood_blossom_ticks_every_four_seconds_and_c2_adds_hp(self):
        plain = hits(play(["hutao E N1 C W1200"], seconds=14), "Blood Blossom")
        self.assertEqual(len(plain), 2)
        self.assertAlmostEqual(plain[1]["time"] - plain[0]["time"], 4, delta=0.1)
        c2 = play(["hutao E N1 C W1200"], seconds=14, cons={"hutao": 2})
        self.assertAlmostEqual(hits(c2, "Blood Blossom")[0]["flat damage"],
                               0.10 * c2.by_name["hutao"].total("hp"), delta=0.1)

    def test_second_quick_dash_locks_dashing(self):
        def dashes(line):
            return [f for f, _, kind in play([line], cons={"hutao": 2}, seconds=9).actions if kind == "D"][:4]
        quick, steady = dashes("hutao E " + "N1 C D " * 6), dashes("hutao E " + "N2 C D " * 6)
        self.assertLess(quick[1] - quick[0], 50)
        self.assertGreater(quick[2] - quick[1], 90)
        self.assertLess(steady[3] - steady[2], 62)


class Yelan(unittest.TestCase):
    def test_throws_once_a_second_while_attacking(self):
        sim = play(["yelan Q", "hutao N5 N5 N5 W999"], seconds=8)
        starts = [h["time"] for h in hits(sim, "Exquisite Throw")][::3]
        self.assertTrue(all(b - a >= 0.99 for a, b in zip(starts, starts[1:])))
        self.assertGreaterEqual(len(starts), 4)

    def test_bonus_grows_only_for_the_active_character(self):
        sim = play(["yelan Q", "hutao E N1 W120 N1 W999"], seconds=8)
        first, second = [h for h in sim.log if h["ability"].startswith("Normal")]
        self.assertGreater(second["DMG bonus %"], first["DMG bonus %"])


class Mona(unittest.TestCase):
    def test_damage_pops_the_bubble_into_omen(self):
        sim = play(["mona Q N1 W600"], seconds=5)
        self.assertEqual(len(hits(sim, "Illusory Bubble")), 1)
        bonus = 100 * sim.by_name["mona"].talent("burst", 10)
        before, popped = play(["mona N1 W600"], seconds=3), hits(sim, "Normal 1")[0]
        self.assertAlmostEqual(popped["DMG bonus %"] - hits(before, "Normal 1")[0]["DMG bonus %"], bonus,
                               delta=0.1)

    def test_omen_lasts_longer_only_with_a_second_hexerei_character(self):
        def omen_left(rotation):
            sim = play(rotation, seconds=6)
            return sim.enemy.statuses["omen"] - sim.now
        alone = omen_left(["mona Q N3 W600"])
        self.assertGreater(omen_left(["mona Q N3 W600", "fischl N1"]), alone + 200)

    def test_bubble_lasts_eight_seconds_untouched(self):
        popped = hits(play(["mona Q W900"], seconds=12), "Illusory Bubble")
        self.assertAlmostEqual(popped[0]["time"], (108 + 481) / 60, delta=0.05)


class FischlC6(unittest.TestCase):
    def test_oz_stays_longer_and_joins_in(self):
        for cons, ticks in ((5, 10), (6, 12)):
            sim = play(["fischl E W60 N2 W1200"], cons={"fischl": cons}, seconds=16)
            self.assertEqual(len(hits(sim, "Oz")), ticks)
            self.assertEqual(len(hits(sim, "Evernight Raven (C6)")), 2 * (cons == 6))


class ElectroCharged(unittest.TestCase):
    def test_an_ended_reaction_stays_over_when_both_elements_land_again_together(self):
        enemy = play(["yelan E", "fischl N1"], seconds=3).enemy
        enemy.charged, enemy.charged_run = None, 1
        for element in ("electro", "hydro"):
            enemy.attach(element, 1, "fischl")
        enemy._charged_tick(1)                         # the old reaction's timer
        self.assertIsNone(enemy.charged)


class Beta(unittest.TestCase):
    """The unreleased 7.4 numbers. Yelan's Skill first, so that Hu Tao has Accord and Grand Accord."""

    def charged(self, version, string, cons=2):
        sim = play(["yelan E", f"hutao E {string}"], seconds=6, cons={"hutao": cons}, version=version)
        return sim, hits(sim, "Charged")[0]

    def test_full_stacks_need_four_normals_in_beta_1_and_three_in_beta_3(self):
        for version, string, stacks, full in (("7.4 beta 1", "N4 C", 4, 3.8), ("7.4 beta 1", "N3 C", 3, 0),
                                              ("7.4 beta 2", "N4 C", 4, 3.8), ("7.4 beta 3", "N3 C", 3, 3.1),
                                              ("7.4 beta 3", "N2 C", 2, 0), ("7.4 beta 3", "N4 C", 3, 3.1)):
            with self.subTest(version=version, string=string):
                sim, hit = self.charged(version, string, cons=1)
                self.assertAlmostEqual(hit["flat damage"], (0.30 * stacks + full) * hit["stat"], delta=0.5)

    def test_c2_adds_max_hp_once_the_enemy_has_blood_blossom(self):
        sim = play(["yelan E", "hutao E N3 C"], seconds=6, cons={"hutao": 2}, version="7.4 beta 3")
        hp = sim.by_name["hutao"].total("hp")
        self.assertEqual(hits(sim, "Normal 1")[0]["flat damage"], 0)
        self.assertAlmostEqual(hits(sim, "Normal 2")[0]["flat damage"], 0.0333 * hp, delta=0.1)

    def test_only_three_charged_attacks_are_strengthened_per_skill(self):
        sim = play(["yelan E", "hutao E " + "N3 C D " * 4], seconds=9, cons={"hutao": 1}, version="7.4 beta 3")
        self.assertEqual([h["flat damage"] > 0 for h in hits(sim, "Charged")], [True] * 3 + [False])

    def test_multipliers_and_bonuses(self):
        _, live = self.charged("live", "N3 C", cons=0)
        for version, factor in (("7.4 beta 1", 1.10), ("7.4 beta 3", 1.05)):
            _, hit = self.charged(version, "N3 C", cons=0)
            self.assertAlmostEqual(hit["talent %"], live["talent %"] * factor, delta=0.02)
            self.assertAlmostEqual(hit["CRIT DMG %"] - live["CRIT DMG %"], 40, delta=0.1)
            self.assertAlmostEqual(hit["CRIT rate %"] - live["CRIT rate %"], 12, delta=0.1)
            self.assertAlmostEqual(hit["DMG bonus %"] - live["DMG bonus %"], 11, delta=0.1)

    def test_nothing_changes_without_a_yin_character(self):
        def damage(version):
            sim = play(["fischl E", "hutao E N3 C"], seconds=6, cons={"hutao": 2}, version=version)
            return hits(sim, "Charged")[0]
        self.assertEqual(damage("7.4 beta 1")["flat damage"], 0)
        self.assertEqual(damage("7.4 beta 1")["talent %"], damage("live")["talent %"])

    def test_grand_accord_needs_both_sides_within_eight_seconds(self):
        self.assertFalse(play(["yelan E W600", "hutao E"], seconds=12, version="7.4 beta 3").grand_accord)
        self.assertTrue(play(["yelan E W300", "hutao E"], seconds=13, version="7.4 beta 3").grand_accord)

    def test_yelan_uses_up_breakthrough_and_helps_off_field_characters(self):
        rotation = ["yelan Q", "fischl N1", "hutao N5 W999"]
        self.assertEqual(hits(play(rotation, seconds=9), "Exquisite Breakthrough Barb"), [])
        sim = play(rotation, seconds=9, version="7.4 beta 3")
        self.assertEqual(len(hits(sim, "Exquisite Breakthrough Barb")), 1)
        bonus = {name: sim.by_name[name].buffs["Adapt With Ease"].stats()["dmg%"] for name in sim.by_name}
        self.assertAlmostEqual(bonus["fischl"], 0.6 * bonus["hutao"])

    def test_breakthrough_comes_back_four_seconds_after_yelan_uses_it(self):
        sim = play(["yelan Q", "hutao N5 N5 N5 N5 W999"], seconds=13, version="7.4 beta 3")
        times = [h["time"] for h in hits(sim, "Exquisite Breakthrough Barb")]
        self.assertGreaterEqual(len(times), 3)
        for gap in (b - a for a, b in zip(times, times[1:])):
            self.assertTrue(4 <= gap <= 5.1, gap)

    def test_empyrean_sojourn_helps_only_enlightened_characters(self):
        def pyro(version, name):
            sim = play(["yelan E", "fischl N1", "hutao W600"], seconds=5, version=version,
                       sets={"yelan": "empyreansojourn"})
            return sim.by_name[name].stat("pyro%")
        self.assertAlmostEqual(pyro("7.4 beta 3", "hutao") - pyro("live", "hutao"), 0.30 + 0.11)
        self.assertEqual(pyro("7.4 beta 3", "fischl"), 0)

    def test_staff_of_homa_is_stronger_below_half_hp(self):
        sim = play(["hutao E W600"], seconds=4)
        hutao = sim.by_name["hutao"]
        GEAR["staffofhoma"](sim, hutao, 1)
        attack = hutao.buffs["Reckless Cinnabar ATK"].stats
        self.assertLess(hutao.hp_share, 0.5)
        self.assertAlmostEqual(attack()["atk"], 0.018 * hutao.total("hp"))
        hutao.hp_share = 0.6
        self.assertAlmostEqual(attack()["atk"], 0.008 * hutao.total("hp"))

    def test_scarlet_sands_gains_no_stacks_off_the_field(self):
        with patch.dict(WEAPONS, hutao="staffofthescarletsands"):
            stays = play(["hutao E N1 C W900"], seconds=9).by_name["hutao"]
            leaves = play(["hutao E N1 C", "zhongli W900"], seconds=9).by_name["hutao"]
        dream = "Dream of the Scarlet Sands"
        self.assertTrue(stays.has_buff(dream))
        self.assertFalse(leaves.has_buff(dream))

    def test_jade_vista_counts_the_elements_of_the_others(self):
        path = Path(__file__).parent.parent / "teams" / "hutao-c1-7.4-beta-3.toml"
        fischl = Sim(load_team(path)).by_name["fischl"]
        self.assertAlmostEqual(sum(buff.stats().get("atk%", 0) for name, buff in fischl.buffs.items()
                                   if name.startswith("A Candle Woven")), 3 * 0.12)

    def test_an_unknown_version_is_refused(self):
        with self.assertRaises(TeamFileError):
            play(["hutao E"], version="7.5")


if __name__ == "__main__":
    unittest.main()
