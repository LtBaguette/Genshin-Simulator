"""Xianyun and the weapons that suit her."""
import unittest

from gsim.engine import Hit, Sim
from gsim.errors import RotationError, UnsupportedMechanic
from tests.test_hutao_team import WEAPONS, hits, play
from tools.compare_gcsim import export

WEAPONS["xianyun"] = "magicguide"


def plunge(sim, name, gauge=1, multiplier=1.0):
    """Land a plunge of this character now, and return the hit."""
    hit = Hit(sim.by_name[name], "Test Plunge", "physical", multiplier, tag="plunge", gauge=gauge)
    sim.hit(hit)
    return hit


def after_burst(cons=0, version="live", rotation=("yelan E", "xianyun Q", "hutao W9999"), seconds=5):
    """A fight stopped with Starwicker out and Hu Tao on the field."""
    return play(list(rotation), seconds=seconds, cons={"xianyun": cons}, version=version)


def forward(sim, frames):
    for _ in range(frames):
        sim._tick()


class Starwicker(unittest.TestCase):
    def test_a_plunge_gets_twice_her_atk_and_an_extra_attack(self):
        sim = after_burst()
        xianyun = sim.by_name["xianyun"]
        hit = plunge(sim, "hutao")
        self.assertAlmostEqual(hit.flat, 2 * xianyun.atk())
        self.assertEqual(xianyun.assistance, 7)
        self.assertEqual(hits(sim, "Starwicker"), [])
        forward(sim, 6)
        starwicker = hits(sim, "Starwicker")[0]
        self.assertAlmostEqual(starwicker["talent %"], 70.56, places=1)        # talent level 10
        # Level 90 against level 100, 10% RES, 5% CRIT Rate and 50% CRIT DMG.
        self.assertAlmostEqual(starwicker["damage"],
                               0.7056 * xianyun.atk() * (190 / 390) * 0.9 * 1.025, delta=0.2)

    def test_the_bonus_has_a_limit_and_c2_doubles_both(self):
        for cons, share, most in ((0, 2, 9000), (2, 4, 18000)):
            sim = after_burst(cons)
            xianyun = sim.by_name["xianyun"]
            self.assertAlmostEqual(plunge(sim, "hutao").flat, share * xianyun.atk())
            xianyun.buff("Test", 600, {"atk": 5000})
            forward(sim, 30)
            self.assertEqual(plunge(sim, "hutao").flat, most)

    def test_eight_plunges_for_each_burst(self):
        sim = after_burst()
        bonuses = []
        for _ in range(10):
            bonuses.append(plunge(sim, "hutao").flat > 0)
            forward(sim, 30)
        self.assertEqual(bonuses, [True] * 8 + [False] * 2)
        self.assertEqual(len(hits(sim, "Starwicker")), 8)

    def test_only_the_landing_of_the_active_character_counts(self):
        sim = after_burst()
        self.assertEqual(plunge(sim, "hutao", gauge=0).flat, 0)                # on the way down
        self.assertEqual(plunge(sim, "yelan").flat, 0)                         # off the field
        self.assertEqual(sim.by_name["xianyun"].assistance, 8)

    def test_it_lasts_16_seconds_and_20_with_accord(self):
        for version, seconds in (("live", 16), ("7.4 beta 1", 20), ("7.4 beta 3", 20)):
            sim = after_burst(version=version)
            cast = next(frame for frame, who, kind in sim.actions if (who, kind) == ("xianyun", "Q"))
            self.assertEqual(sim.by_name["xianyun"].starwicker_until - cast, 75 + seconds * 60)
            forward(sim, 75 + seconds * 60 - (sim.now - cast) + 1)
            self.assertEqual(plunge(sim, "hutao").flat, 0)

    def test_burst_uses_her_energy_and_hits_once(self):
        sim = after_burst()
        self.assertLess(sim.by_name["xianyun"].energy, 10)
        self.assertAlmostEqual(hits(sim, "Stars Gather at Dusk")[0]["talent %"], 194.4, places=1)


class RealPlunges(unittest.TestCase):
    def test_eight_assisted_plunges_and_then_no_more_high_jumps(self):
        sim = play(["yelan E", "xianyun Q", "hutao while high-jump: J PH", "hutao W9999"], seconds=20)
        plunges = hits(sim, "High Plunge")
        self.assertEqual(len(plunges), 8)
        self.assertEqual(len(hits(sim, "Starwicker")), 8)
        xianyun, hutao = sim.by_name["xianyun"], sim.by_name["hutao"]
        for hit in plunges:
            self.assertAlmostEqual(hit["flat damage"], 2 * xianyun.atk(), delta=0.1)
        self.assertFalse(hutao.has_status("high-jump"))
        self.assertAlmostEqual(plunges[0]["damage"], (hutao.talent("normal", 12) * hutao.atk() + 2 * xianyun.atk())
                               * (1 + hutao.stat("cr") * hutao.stat("cd")) * 190 / 390 * 0.9, delta=0.2)

    def test_high_jumps_also_end_with_starwicker(self):
        sim = play(["xianyun Q", "hutao W1000 J N1 W9999"], seconds=20)
        self.assertEqual(sim.by_name["xianyun"].assistance, 8)                 # it was a normal jump
        with self.assertRaises(RotationError):
            play(["xianyun Q", "hutao W1000 J PH"], seconds=20)

    def test_the_hit_on_the_way_down_uses_no_stack(self):
        team = play(["xianyun Q", "hutao J PH W9999"], seconds=5).team
        team.fight.plunge_collision = True
        sim = Sim(team, log=True).run()
        self.assertEqual(hits(sim, "Plunge Collision")[0]["flat damage"], 0)
        self.assertEqual(sim.by_name["xianyun"].assistance, 7)

    def test_the_wave_follows_a_leap_and_nothing_else(self):
        for rotation in (["xianyun E PH W9999"], ["xianyun E PL W9999"]):
            sim = play(rotation, seconds=3)
            self.assertEqual(len(hits(sim, "Driftcloud Wave (1)")), 1)
        sim = play(["xianyun E E E PH N1 W9999"], seconds=6)
        frames = {kind: frame for frame, _, kind in sim.actions}
        self.assertEqual(frames["N"] - frames["PH"], 66)
        self.assertAlmostEqual(hits(sim, "Driftcloud Wave (3)")[0]["time"] * 60, frames["PH"] + 46, delta=0.1)
        with self.assertRaises(UnsupportedMechanic):
            play(["xianyun J PH"], seconds=3)

    def test_gcsim_gets_no_second_xianyun(self):
        config = export(play(["xianyun E PH Q", "hutao J PH W9999"], seconds=5).team, 10)
        self.assertEqual(config.count("xianyun char"), 1)
        self.assertIn("xianyun high_plunge;", config)


class Beta(unittest.TestCase):
    def test_starwicker_lowers_the_res_of_the_active_characters_element(self):
        for version, expected in (("live", 0.10), ("7.4 beta 1", -0.30), ("7.4 beta 3", -0.30)):
            sim = after_burst(version=version, rotation=("yelan E", "xianyun Q", "hutao E W9999"), seconds=6)
            self.assertEqual(sim.grand_accord, version != "live")
            plunge(sim, "hutao")
            forward(sim, 7)
            self.assertAlmostEqual(sim.enemy.resistance("pyro"), expected)
            self.assertAlmostEqual(sim.enemy.resistance("anemo"), 0.10)
            forward(sim, 271)
            self.assertAlmostEqual(sim.enemy.resistance("pyro"), 0.10)

    def test_a_second_shockwave_counts_only_in_the_beta(self):
        for version, expected in (("live", [True, False, False]), ("7.4 beta 3", [True, True, False])):
            sim = after_burst(version=version)
            self.assertEqual([plunge(sim, "hutao").flat > 0 for _ in range(3)], expected)


class Skill(unittest.TestCase):
    def test_leaps_hit_once_and_a_third_is_the_last(self):
        sim = play(["xianyun E E E W9999"], seconds=3)
        self.assertEqual(len(hits(sim, "Skyladder")), 1)
        self.assertEqual(sim.by_name["xianyun"].why_not_ready("E"), "cooldown")

    def test_without_a_wave_the_cooldown_is_nine_seconds_and_there_are_no_particles(self):
        sim = play(["xianyun Q E W230 E"], seconds=16)
        self.assertEqual(sim.by_name["xianyun"].energy, 0)
        casts = [frame for frame, _, kind in sim.actions if kind == "E"]
        self.assertAlmostEqual(casts[1] - casts[0], 220 + 540, delta=1)

    def test_c2_raises_her_atk_after_a_leap(self):
        def share(cons, version="live", name="xianyun"):
            sim = play(["xianyun E", "hutao W9999"], seconds=3, cons={"xianyun": cons}, version=version)
            return sim.by_name[name].stat("atk%")
        self.assertAlmostEqual(share(2) - share(0), 0.20)
        self.assertAlmostEqual(share(2, name="hutao") - share(0, name="hutao"), 0)
        self.assertAlmostEqual(share(2, "7.4 beta 3", "hutao") - share(0, "7.4 beta 3", "hutao"), 0.50)


class DriftcloudWave(unittest.TestCase):
    def wave(self, leaps=1, cons=0, version="live"):
        sim = play(["hutao E", "xianyun " + "E " * leaps + "W9999"], seconds=2 + leaps / 5,
                   cons={"xianyun": cons}, version=version)
        sim.by_name["xianyun"].plunge("PH")
        forward(sim, 50)
        return sim

    def test_each_leap_makes_it_stronger(self):
        for leaps, percent in ((1, 208.8), (2, 266.4), (3, 607.68)):           # talent level 10
            hit = hits(self.wave(leaps), f"Driftcloud Wave ({leaps})")[0]
            self.assertAlmostEqual(hit["talent %"], percent, places=1)
            self.assertAlmostEqual(hit["CRIT DMG %"], 50)

    def test_five_particles_and_a_twelve_second_cooldown(self):
        sim = self.wave()
        xianyun = sim.by_name["xianyun"]
        xianyun.energy = 0
        forward(sim, 110)
        self.assertAlmostEqual(xianyun.energy, 15)
        self.assertFalse(xianyun.skill_cd.ready(sim.now + 720 - 161))
        self.assertTrue(xianyun.skill_cd.ready(sim.now + 720 - 160))

    def test_storm_pinion_raises_everyones_plunge_crit(self):
        cases = ((0, "live", 0.04, 0), (1, "live", 0.04, 0), (0, "7.4 beta 3", 0.04, 0.28),
                 (1, "7.4 beta 3", 0.06, 0.32))
        for cons, version, rate, crit_damage in cases:
            hit = plunge(self.wave(cons=cons, version=version), "hutao")
            self.assertAlmostEqual(hit.extra["cr"], rate)
            self.assertAlmostEqual(hit.extra.get("cd", 0), crit_damage)

    def test_storm_pinion_stacks_to_four_and_each_lasts_20_seconds(self):
        sim = self.wave()
        xianyun, found = sim.by_name["xianyun"], []
        for _ in range(4):
            xianyun._gain_pinion()
            found.append(round(plunge(sim, "hutao").extra["cr"], 2))
        self.assertEqual(found, [0.06, 0.08, 0.10, 0.10])
        forward(sim, 1201)
        self.assertEqual(plunge(sim, "hutao").extra, {})

    def test_it_uses_up_a_stack_and_c4_gives_it_back_in_the_beta(self):
        for version, left in (("live", 7), ("7.4 beta 3", 8)):
            sim = play(["hutao E", "xianyun Q E W9999"], seconds=5, cons={"xianyun": 4}, version=version)
            sim.by_name["xianyun"].plunge("PH")
            forward(sim, 50)
            self.assertEqual(sim.by_name["xianyun"].assistance, left)
            self.assertGreater(hits(sim, "Driftcloud Wave (1)")[0]["flat damage"], 0)

    def test_c6_crit_dmg_and_free_skills_after_the_burst(self):
        for leaps, extra in ((1, 15), (2, 35), (3, 70)):
            hit = hits(self.wave(leaps, cons=6), f"Driftcloud Wave ({leaps})")[0]
            self.assertAlmostEqual(hit["CRIT DMG %"], 50 + extra)
        sim = play(["xianyun Q E W9999"], seconds=3, cons={"xianyun": 6})
        xianyun = sim.by_name["xianyun"]
        self.assertEqual(xianyun.free_skills, 7)
        xianyun.plunge("PH")
        forward(sim, 200)
        self.assertEqual(xianyun.skill_cd.charges, 2)
        self.assertEqual(xianyun.energy, 0)

    def test_c6_lowers_def_only_with_accord(self):
        self.assertEqual(self.wave(cons=6).enemy.def_reduction, 0)
        self.assertAlmostEqual(self.wave(cons=6, version="7.4 beta 3").enemy.def_reduction, 0.30)


class Weapons(unittest.TestCase):
    def test_cranes_echoing_call(self):
        WEAPONS["xianyun"] = "cranesechoingcall"
        try:
            sim = after_burst()
        finally:
            WEAPONS["xianyun"] = "magicguide"
        xianyun, hutao = sim.by_name["xianyun"], sim.by_name["hutao"]
        before = xianyun.energy
        first = plunge(sim, "hutao")
        forward(sim, 1)
        self.assertAlmostEqual(xianyun.energy - before, 2.5)
        self.assertEqual(first.extra.get("dmg%", 0), 0)
        plunge(sim, "xianyun")                         # within 0.7 s, so no more Energy
        forward(sim, 45)
        self.assertAlmostEqual(xianyun.energy - before, 2.5)
        second = plunge(sim, "hutao")
        self.assertAlmostEqual(second.extra["dmg%"], 0.28)
        self.assertTrue(hutao.has_buff("Cloudfall Axiom"))

    def test_oathsworn_eye(self):
        WEAPONS["xianyun"] = "oathsworneye"
        try:
            sim = play(["xianyun E W9999"], seconds=5)
        finally:
            WEAPONS["xianyun"] = "magicguide"
        self.assertAlmostEqual(sim.by_name["xianyun"].stat("er"), 1.24)
        forward(sim, 360)
        self.assertAlmostEqual(sim.by_name["xianyun"].stat("er"), 1)


if __name__ == "__main__":
    unittest.main()
