"""Lan Yan and Angelos' Heptades."""
import unittest
from unittest.mock import patch

from gsim.errors import UnsupportedMechanic
from tests import test_hutao_team
from tests.test_hutao_team import hits, play

test_hutao_team.WEAPONS.setdefault("lanyan", "magicguide")
test_hutao_team.WEAPONS.setdefault("nicole", "magicguide")
RING, ABSORBED = "Feathermoon Ring", "Feathermoon Ring (absorbed)"


def with_heptades(rotation, seconds, refinement=1, **options):
    """Lan Yan wears the weapon."""
    with patch.dict(test_hutao_team.WEAPONS, lanyan="angelosheptades"):
        return play(rotation, seconds=seconds, refinements={"lanyan": refinement}, **options)


class Skill(unittest.TestCase):
    def test_the_second_press_throws_the_rings(self):
        for press in "NE":
            sim = play([f"lanyan E {press} W999"], seconds=4)
            self.assertEqual([round(h["time"] * 60) for h in hits(sim, RING)][0], 1 + 33 + 38)
            self.assertEqual(len(hits(sim, RING)), 3)
            self.assertEqual(hits(sim, "Normal 1"), [])
        self.assertEqual(hits(play(["lanyan E W999"], seconds=4), RING), [])

    def test_the_throw_is_not_a_normal_attack_and_the_next_one_is(self):
        sim = play(["yelan Q", "lanyan E N1 W999"], seconds=6)
        self.assertEqual(hits(sim, "Exquisite Throw"), [])
        sim = play(["lanyan E N2 W999"], seconds=4)
        self.assertEqual(len(hits(sim, "Normal 1")), 1)

    def test_she_lands_after_a_while(self):
        sim = play(["lanyan E W80 N1 W999"], seconds=5)
        self.assertEqual((len(hits(sim, RING)), len(hits(sim, "Normal 1"))), (0, 1))

    def test_the_rings_by_hand(self):
        sim = play(["lanyan E N1 W999"], seconds=4)
        hit, lanyan = hits(sim, RING)[0], sim.by_name["lanyan"]
        atk, em = lanyan.total("atk"), lanyan.total("em")
        defense = 190 / (190 + sim.enemy.level + 100)
        amount = (1.732608 * atk + 3.09 * em) * (1 + 0.05 * 0.5) * defense * 0.9        # Skill level 10
        self.assertGreater(em, 0)
        self.assertAlmostEqual(hit["damage"], amount, delta=1)

    def test_she_absorbs_what_is_on_the_enemy_when_the_dash_hits(self):
        self.assertEqual(hits(play(["lanyan E N1 W999"], seconds=4), ABSORBED), [])
        for first, element in (("yelan E", "hydro"), ("nicole E", "pyro"), ("fischl E", "electro")):
            sim = play([first, "lanyan E N1 W999"], seconds=6)
            absorbed = hits(sim, ABSORBED)
            self.assertEqual([h["element"] for h in absorbed], [element] * 3)
            self.assertAlmostEqual(absorbed[0]["talent %"], hits(sim, RING)[0]["talent %"] / 2, delta=0.01)
            self.assertEqual(len(hits(sim, f"Swirl ({element})")), 1)      # only the first of three applies Anemo

    def test_viridescent_lowers_only_the_res_of_the_swirled_element(self):
        for first, lowered in (("yelan E", "hydro"), ("nicole E", "pyro")):
            sim = play([first, "lanyan E N1 W999"], seconds=5, sets={"lanyan": "viridescentvenerer"})
            for element in ("hydro", "pyro"):
                self.assertAlmostEqual(sim.enemy.resistance(element), 0.10 - 0.40 * (element == lowered))

    def test_three_particles_and_a_shield_for_half_the_cooldown(self):
        sim = play(["lanyan E N1 W999"], seconds=12)
        self.assertTrue(sim.shielded)
        self.assertAlmostEqual(sim.by_name["lanyan"].energy_since_burst[1], 9)
        self.assertFalse(play(["lanyan E N1 W999"], seconds=13).shielded)
        casts = [f for f, _, kind in play(["lanyan E N1"], seconds=20).actions if kind == "E"]
        self.assertAlmostEqual(casts[1] - casts[0], 16 * 60, delta=5)

    def test_constellations(self):
        sim = play(["yelan E", "lanyan E N1 W999"], seconds=6, cons={"lanyan": 1})
        self.assertEqual((len(hits(sim, RING)), len(hits(sim, ABSORBED))), (6, 6))
        self.assertEqual(len(hits(play(["lanyan E N1 W999"], seconds=6, cons={"lanyan": 1}), RING)), 3)
        em = [play(["hutao N1", "lanyan Q W999"], seconds=4, cons={"lanyan": c}).by_name["hutao"].total("em")
              for c in (3, 4)]
        self.assertAlmostEqual(em[1] - em[0], 60)
        self.assertEqual(len(hits(play(["lanyan E N1"], seconds=5, cons={"lanyan": 6}), RING)), 6)

    def test_plunging_is_not_included(self):
        with self.assertRaises(UnsupportedMechanic):
            play(["lanyan J PL"], seconds=2)


class Burst(unittest.TestCase):
    def test_three_hits_and_one_swirl(self):
        sim = play(["yelan E", "lanyan Q W999"], seconds=5)
        self.assertEqual(len(hits(sim, "Lustrous Moonrise")), 3)
        self.assertEqual(len(hits(sim, "Swirl (hydro)")), 1)


class Beta(unittest.TestCase):
    def test_she_counts_as_liyue_but_is_not_enlightened(self):
        def gap(rotation):
            sim = play(rotation, seconds=14, version="7.4 beta 3")
            times = [h["time"] for h in hits(sim, "Arbored Zithersong")]
            return sim, times[1] - times[0]
        sim, faster = gap(["pingmo Q", "lanyan W999"])
        self.assertAlmostEqual(faster, 3.0, delta=0.02)
        self.assertFalse(sim.by_name["lanyan"].enlightened)
        self.assertFalse(sim.accord)


class AngelosHeptades(unittest.TestCase):
    def bonus(self, sim, name):
        return 100 * sim.by_name[name].buffs["Pathfinder's Light"].stats()["dmg%"]

    def test_only_the_active_character_deals_more_damage_after_a_shield(self):
        for refinement, per, most in ((1, 10, 26), (5, 22, 58)):
            sim = with_heptades(["lanyan E N1", "hutao N1 W999"], 4, refinement)
            expected = min(most, per * sim.by_name["lanyan"].total("atk") / 1000)
            self.assertLess(expected, most)
            self.assertAlmostEqual(self.bonus(sim, "hutao"), expected)
            self.assertAlmostEqual(self.bonus(sim, "lanyan"), 0)
            self.assertAlmostEqual(hits(sim, "Normal 1")[0]["DMG bonus %"], round(expected, 1))

    def test_it_stops_at_the_maximum(self):
        sim = with_heptades(["lanyan E N1", "hutao N1 W999"], 4)
        sim.by_name["lanyan"].buff("test", 600, {"atk": 9999})
        self.assertAlmostEqual(self.bonus(sim, "hutao"), 26)

    def test_nothing_without_a_shield_of_the_wearer(self):
        sim = with_heptades(["lanyan N1", "zhongli Eh", "hutao N1 W999"], 6)
        self.assertTrue(sim.shielded)
        self.assertIsNone(sim.by_name["hutao"].buffs["Pathfinder's Light"].stats())

    def test_it_ends_after_twenty_seconds(self):
        for seconds, there in ((20, True), (21, False)):
            sim = with_heptades(["lanyan E N1", "hutao N1 W9999"], seconds)
            self.assertEqual(sim.by_name["lanyan"].has_status("Pathfinder's Light"), there)

    def test_hexerei_off_the_field_gets_half_only_with_two_of_them(self):
        def off_field(others):
            sim = with_heptades([f"{name} N1" for name in others] + ["lanyan E N1", "hutao N1 W999"], 9)
            return self.bonus(sim, "nicole") / self.bonus(sim, "hutao")
        self.assertAlmostEqual(off_field(["nicole"]), 0)
        self.assertAlmostEqual(off_field(["nicole", "mona"]), 0.5)

    def test_energy_once_every_fourteen_seconds(self):
        for refinement in (1, 5):
            sim = with_heptades(["lanyan E N1 E N1 W999"], 4, refinement, cons={"lanyan": 6})
            self.assertEqual(len(hits(sim, RING)), 6)                       # two shields
            self.assertEqual(sim.by_name["lanyan"].energy_since_burst[0], 13 + refinement)


if __name__ == "__main__":
    unittest.main()
