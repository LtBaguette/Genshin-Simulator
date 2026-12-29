"""Zhongli, and Pingmo from the 7.4 betas."""
import unittest

from gsim.errors import UnsupportedMechanic
from gsim.gear import WEAPONS
from tests.test_hutao_team import hits, play


class Zhongli(unittest.TestCase):
    def test_a_tap_sets_a_stele_that_hits_every_two_seconds_and_gives_no_shield(self):
        sim = play(["zhongli E W1200"], seconds=9)
        times = [h["time"] for h in hits(sim, "Stone Stele (resonance)")]
        self.assertEqual([round(t - times[0], 1) for t in times], [0, 2, 4, 6])
        self.assertFalse(sim.shielded)

    def test_holding_shields_and_lowers_all_res(self):
        sim = play(["zhongli Eh W1200"], seconds=9)
        self.assertTrue(sim.shielded)
        for element in ("pyro", "geo", "physical"):
            self.assertAlmostEqual(sim.enemy.resistance(element), 0.10 - 0.20)

    def test_empyrean_resonance_lowers_res_by_his_hp_up_to_a_limit(self):
        for version, share, most in (("7.4 beta 1", 0.0025, 0.10), ("7.4 beta 3", 0.005, 0.175)):
            sim = play(["yelan E", "zhongli Eh W1200", "hutao N1"], seconds=9, version=version)
            lost = 0.10 - 0.20 - sim.enemy.resistance("pyro")
            self.assertAlmostEqual(lost, min(most, share * sim.by_name["zhongli"].total("hp") / 1000), places=4)
        live = play(["yelan E", "zhongli Eh W1200", "hutao N1"], seconds=9)
        self.assertEqual(hits(live, "Empyrean Resonance"), [])

    def test_grand_accord_raises_enlightened_hp_only_in_beta_3(self):
        def share(version, name):
            sim = play(["yelan E", "zhongli Eh", "hutao N1 W600", "fischl N1"], seconds=6, version=version)
            self.assertTrue(sim.grand_accord)
            return sim.by_name[name].stat("hp%")
        self.assertAlmostEqual(share("7.4 beta 3", "hutao") - share("7.4 beta 1", "hutao"), 0.25)
        self.assertAlmostEqual(share("7.4 beta 3", "fischl"), share("7.4 beta 1", "fischl"))


class BalladOfTheFjords(unittest.TestCase):
    def em(self, others, refinement=1):
        """Hu Tao's EM from the weapon's effect, next to these characters."""
        sim = play(["hutao N1"] + [f"{name} N1" for name in others], seconds=4)
        hutao = sim.by_name["hutao"]
        before = hutao.total("em")
        WEAPONS["balladofthefjords"](sim, hutao, refinement)
        return hutao.total("em") - before

    def test_it_needs_three_elements_in_the_party(self):
        self.assertAlmostEqual(self.em(["yelan", "zhongli"]), 120)
        self.assertAlmostEqual(self.em(["yelan", "zhongli"], refinement=5), 240)
        self.assertAlmostEqual(self.em(["yelan", "mona"]), 0)


class Pingmo(unittest.TestCase):
    TEAM = ["pingmo E Q", "yelan E", "hutao E N3 C N3 C N3 C W999"]

    def sim(self, rotation=None, seconds=11, version="7.4 beta 3"):
        return play(rotation or self.TEAM, seconds=seconds, version=version)

    def test_she_needs_a_beta_version(self):
        with self.assertRaises(UnsupportedMechanic):
            self.sim(version="live")

    def test_enigmas_deal_damage_only_after_her_burst(self):
        before = self.sim(["pingmo E N5 N5 W999"], seconds=6)
        self.assertTrue(hits(before, "Lake Lotus"))
        self.assertEqual({h["damage"] for h in hits(before, "Lake Lotus")}, {0})
        after = self.sim(["pingmo E Q N5 N5 W999"], seconds=8)
        self.assertGreater(hits(after, "Lake Lotus")[-1]["damage"], 0)
        self.assertTrue(hits(after, "Arbored Zithersong"))

    def test_liyue_teammates_make_zithersongs_faster(self):
        def gap(rotation):
            times = [h["time"] for h in hits(self.sim(rotation, seconds=14), "Arbored Zithersong")]
            return times[1] - times[0]
        self.assertAlmostEqual(gap(["pingmo Q", "fischl W999"]), 3.4, delta=0.02)
        self.assertAlmostEqual(gap(["pingmo Q", "yelan W999", "hutao N1"]), 2.6, delta=0.02)

    def test_cleansing_adds_her_atk_to_one_hit_per_stack(self):
        sim = self.sim(["pingmo Q", "hutao N1 N1 N1 N1 N1 W999"], seconds=5)
        pingmo = sim.by_name["pingmo"]
        first = next(h for h in sim.log if h["character"] == "hutao" and h["ability"].startswith("Normal"))
        self.assertAlmostEqual(first["flat damage"], 1.313 * pingmo.base_atk, delta=0.1)

    def test_off_field_cleansing_is_stronger_in_beta_3(self):
        def extra(version):
            sim = self.sim(["yelan Q", "pingmo Q", "hutao N5 W999"], seconds=8, version=version)
            return max(h["flat damage"] for h in hits(sim, "Exquisite Throw"))
        self.assertAlmostEqual(extra("7.4 beta 3") / extra("7.4 beta 1"), 0.876 / 0.583, places=2)

    def test_panorama_and_grand_accord(self):
        sim = self.sim(["yelan E", "pingmo Q", "hutao N1 W999"], seconds=5)
        pingmo, hutao = sim.by_name["pingmo"], sim.by_name["hutao"]
        self.assertTrue(sim.grand_accord)
        self.assertAlmostEqual(pingmo._panorama()["pyro%"], min(0.40, 0.016 * pingmo.atk() / 100))
        self.assertAlmostEqual(hutao.buffs["Grand Accord (Pingmo)"].stats()["atk%"], 0.30)

    def test_one_character_cannot_be_both_sides_alone(self):
        self.assertFalse(self.sim(["pingmo E Q", "fischl N1"], seconds=5).accord)
        self.assertTrue(self.sim(["pingmo E Q", "zhongli E"], seconds=5).accord)


if __name__ == "__main__":
    unittest.main()
