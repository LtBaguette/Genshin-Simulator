"""Reactions, including the Stellar ones, against values worked out by hand."""
import tempfile
import unittest
from pathlib import Path

from gsim.build import load_team
from gsim.engine import Hit, Sim
from gsim.formulas import average_team_reaction, team_reaction_damage

LEVEL_90 = 1446.8535
RES = 0.9
WEAPONS = {"varka": "wastergreatsword", "xiangling": "beginnersprotector", "fischl": "huntersbow"}


class Bare(unittest.TestCase):
    """Characters without buffs, stats or an own rotation, so each number can be checked by hand."""

    def fight(self, *names, **stats):
        text = f'rotation = ["{names[0]} W60"]\n'
        for name in names:
            weapon = WEAPONS.get(name, "dullblade")
            text += (f'[characters.{name}]\nconstellation = 0\n'
                     f'weapon = {{ name = "{weapon}", level = 70 }}\n')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "team.toml")
            path.write_text(text)
            self.sim = Sim(load_team(path, custom=folder), log=True)
        self.enemy = self.sim.enemy
        for character in self.sim.characters:
            character.buffs.clear()
            character.base_stats = dict(stats)
        return [self.sim.by_name[name] for name in names]

    def wait(self, frames):
        for _ in range(frames):
            self.sim.now += 1
            self.sim.timeline.run(self.sim.now)
            self.enemy.tick()

    def land(self, character, element, gauge=1, multiplier=0.0, **options):
        hit = Hit(character, "test", element, multiplier, gauge=gauge, **options)
        self.sim.hit(hit)
        self.sim.timeline.run(self.sim.now)
        return hit

    def damage(self, name):
        return sum(amount for (_, ability), amount in self.sim.damage.items() if ability == name)


class Classic(Bare):
    def test_vaporize_and_melt_multiply_the_hit(self):
        for first, second, multiplier in (("hydro", "pyro", 1.5), ("pyro", "hydro", 2.0),
                                          ("cryo", "pyro", 2.0), ("pyro", "cryo", 1.5)):
            with self.subTest(first=first, second=second):
                bennett, kaeya = self.fight("bennett", "kaeya", em=100)
                self.land(kaeya, first)
                self.land(bennett, second, multiplier=1.0)
                expected = (bennett.base_atk * multiplier * (1 + 2.78 * 100 / 1500) * RES * 190 / 390)
                self.assertAlmostEqual(self.damage("test"), expected, places=3)

    def test_reactions_with_their_own_damage(self):
        for first, second, name, multiplier in (
                ("pyro", "electro", "Overload", 2.75), ("cryo", "electro", "Superconduct", 1.5)):
            with self.subTest(name=name):
                bennett, fischl = self.fight("bennett", "fischl", em=200)
                self.land(bennett, first)
                self.land(fischl, second)
                self.wait(2)
                self.assertAlmostEqual(self.damage(name),
                                       multiplier * LEVEL_90 * (1 + 16 * 200 / 2200) * RES, places=2)

    def test_superconduct_lowers_physical_res(self):
        kaeya, fischl = self.fight("kaeya", "fischl")
        self.land(kaeya, "cryo")
        self.land(fischl, "electro")
        self.assertAlmostEqual(self.enemy.resistance("physical"), 0.10 - 0.40)
        self.assertAlmostEqual(self.enemy.resistance("cryo"), 0.10)


class Stellar(Bare):
    def test_the_strongest_contributor_counts_most(self):
        self.assertAlmostEqual(team_reaction_damage([100, 1000, 200, 10]), 600 + 60 + 5 + 0.5)

    def test_crits_are_averaged_before_sorting(self):
        # A crit makes the second one the strongest: half the time 1000/800, half the time 1600/1000.
        self.assertAlmostEqual(average_team_reaction([(1000, 0, 0), (800, 0.5, 1.0)]),
                               (600 + 240) / 2 + (960 + 300) / 2)

    def test_it_needs_someone_who_enables_it(self):
        varka, kaeya = self.fight("varka", "kaeya")
        self.land(kaeya, "cryo")
        self.land(varka, "anemo")
        self.wait(5)
        self.assertGreater(self.damage("Swirl (cryo)"), 0)
        self.assertEqual(self.damage("Stellar Swirl"), 0)

    def test_stellar_swirl_hits_now_and_explodes_later(self):
        varka, kaeya, odette = self.fight("varka", "kaeya", "odette", em=100)
        self.land(kaeya, "cryo")
        self.land(varka, "anemo")
        self.wait(5)
        each = LEVEL_90 * (1 + 6 * 100 / 2100) * RES
        shares = 0.6 + 0.3                                # Varka and Kaeya. Odette did nothing
        self.assertAlmostEqual(self.damage("Stellar Swirl"), 0.75 * each * shares, places=2)
        self.assertEqual(self.damage("Stellar Swirl explosion"), 0)
        self.wait(181)
        self.assertAlmostEqual(self.damage("Stellar Swirl explosion"), 2 * each * shares, places=2)
        self.assertEqual(self.damage("Swirl (cryo)"), 0)

    def test_defense_and_damage_bonus_do_not_matter(self):
        def total(**stats):
            varka, kaeya, _ = self.fight("varka", "kaeya", "odette", **stats)
            self.land(kaeya, "cryo")
            self.land(varka, "anemo")
            self.wait(190)
            return self.damage("Stellar Swirl") + self.damage("Stellar Swirl explosion")
        self.assertAlmostEqual(total(), total(**{"dmg%": 1.0, "cryo%": 1.0, "atk%": 2.0}))
        self.assertAlmostEqual(total(**{"stellar%": 0.5}) / total(), 1.5)

    def test_three_stacks_make_a_stronger_explosion(self):
        varka, kaeya, _ = self.fight("varka", "kaeya", "odette")
        for _ in range(3):
            self.land(kaeya, "cryo")
            self.land(varka, "anemo")
            self.wait(30)
        self.wait(181)
        self.assertAlmostEqual(self.damage("Stellar Swirl explosion"), 3 * LEVEL_90 * 0.9 * RES, places=2)

    def test_the_polestar_field_counts_and_then_buffs(self):
        kaeya, fischl, odette = self.fight("kaeya", "fischl", "odette")
        special = self.sim.special
        self.land(kaeya, "cryo")
        self.land(fischl, "electro")                      # opens the field and isn't counted
        self.assertEqual(self.damage("Superconduct"), 0)
        self.assertEqual(special.conduct_multiplier(odette), 1.0)
        self.assertAlmostEqual(odette.stat("cryo%"), 0.20)
        self.assertAlmostEqual(self.enemy.resistance("physical"), 0.10 - 0.40)
        for _ in range(4):
            self.wait(20)
            self.land(kaeya, "cryo")
            self.land(fischl, "electro")
        self.wait(165)
        self.assertEqual(special.field_hits, 8)
        self.assertAlmostEqual(special.conduct_multiplier(odette), 1.8)
        self.assertAlmostEqual(odette.stat("cryo%"), 0.36)

    def test_stellar_conduct_damage_by_hand(self):
        *_, odette = self.fight("kaeya", "fischl", "odette", em=100, cr=0.5, cd=1.0)
        self.land(odette, "cryo", gauge=0, multiplier=2.0, tag="stellar-conduct", kind="direct")
        self.assertAlmostEqual(self.damage("test"),
                               2 * odette.base_atk * (1 + 6 * 100 / 2100) * 1.5 * RES, places=3)


class LeavingTheField(Bare):
    def test_sturm_und_drang_ends(self):
        varka, bennett = self.fight("varka", "bennett")
        varka.set_status("sturm", 720)
        self.sim.emit("swap", varka, bennett)
        self.assertFalse(varka.in_sturm)


if __name__ == "__main__":
    unittest.main()
