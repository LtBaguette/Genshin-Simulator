"""Checks of the formulas against values worked out by hand."""
import unittest

from gsim.build import load_team
from gsim.report import simulate
from gsim.engine import (Cooldown, Hit, Sim, UnsupportedMechanic, defense_multiplier,
                         resistance_multiplier)

TEAM = "teams/varka-durin-prune-nicole.toml"
GCSIM = {
    None: 208_136,
    "Strong artifacts, +8 useful rolls each": 241_725,
    "Nicole bursts too": 201_681,
    "Prune uses E twice": 193_663,
    "Varka uses E whenever ready": 201_082,
    "Nicole on Noblesse, Durin on A Day Carved": 178_444,
    "Varka talents 6/9/6": 199_654,
}


class NoReduction:
    @staticmethod
    def shorten(cooldown):
        return cooldown


class Formulas(unittest.TestCase):
    def test_defense(self):
        self.assertAlmostEqual(defense_multiplier(90, 90), 0.5)
        self.assertAlmostEqual(defense_multiplier(90, 100), 190 / 390)
        self.assertAlmostEqual(defense_multiplier(90, 100, 1.0), 1.0)

    def test_resistance(self):
        for resistance, expected in ((0.10, 0.90), (-0.40, 1.20), (0.75, 0.25), (1.0, 0.20)):
            self.assertAlmostEqual(resistance_multiplier(resistance), expected)


class Cooldowns(unittest.TestCase):
    def test_charges_refill_one_after_another(self):
        cooldown = Cooldown(NoReduction, charges=2)
        cooldown.use(0, 100)
        cooldown.use(10, 100)
        self.assertFalse(cooldown.ready(99))
        self.assertTrue(cooldown.ready(100))
        cooldown.use(100, 100)
        self.assertFalse(cooldown.ready(199))
        self.assertTrue(cooldown.ready(200))

    def test_reduce_carries_only_to_the_current_charge(self):
        cooldown = Cooldown(NoReduction, charges=1)
        cooldown.use(0, 100)
        cooldown.reduce(10, 60)
        self.assertFalse(cooldown.ready(39))
        self.assertTrue(cooldown.ready(40))


class Fight(unittest.TestCase):
    def setUp(self):
        self.sim = Sim(load_team(TEAM), log=True)
        self.durin, self.varka = self.sim.by_name["durin"], self.sim.by_name["varka"]

    def land(self, *hits):
        for hit in hits:
            self.sim.hit(hit)
        self.sim.timeline.run(self.sim.now)

    def test_one_hit_by_hand(self):
        stats = {"atk%": 0.5, "atk": 100, "pyro%": 0.4, "cr": 0.5, "cd": 1.0}
        self.land(Hit(self.durin, "test", "pyro", 2.0, stats=stats))
        atk = self.durin.base_atk * 1.5 + 100
        self.assertAlmostEqual(self.sim.damage["durin", "test"], atk * 2 * 1.4 * 1.5 * 190 / 390 * 0.9)

    def test_aura_loses_a_fifth_and_swirl_takes_half_a_unit(self):
        self.land(Hit(self.durin, "test", "pyro", 1, gauge=1))
        self.assertAlmostEqual(self.sim.enemy.auras["pyro"][0], 0.8)
        self.land(Hit(self.varka, "test", "anemo", 1, gauge=1))
        self.assertAlmostEqual(self.sim.enemy.auras["pyro"][0], 0.3)

    def test_standard_icd_applies_every_third_hit(self):
        hits = [Hit(self.durin, "test", "pyro", 1, gauge=1, icd="x") for _ in range(7)]
        self.land(*hits)
        self.assertEqual([h.gauge for h in hits], [1, 0, 0, 1, 0, 0, 1])

    def test_unmodelled_reaction_stops_the_fight(self):
        self.land(Hit(self.durin, "test", "pyro", 1, gauge=1))
        with self.assertRaises(UnsupportedMechanic):
            self.land(Hit(self.varka, "test", "hydro", 1, gauge=1))

    def test_pyro_swirl_damage(self):
        em = 16 * 200 / 2200
        self.varka.buffs.clear()
        self.varka.base_stats = {"em": 200}
        self.land(Hit(self.durin, "test", "pyro", 1, gauge=1))
        self.land(Hit(self.varka, "test", "anemo", 1, gauge=1))
        self.sim.now += 1
        self.sim.timeline.run(self.sim.now)
        self.assertAlmostEqual(self.sim.damage["varka", "Swirl (pyro)"],
                               0.6 * 1446.8535 * (1 + em) * 0.9, places=3)


class Team(unittest.TestCase):
    def test_same_seed_gives_same_result(self):
        runs = [Sim(load_team(TEAM), seed=3, random_crits=True).run().damage for _ in range(2)]
        self.assertEqual(*runs)

    def test_log_adds_up_to_the_damage(self):
        sim = Sim(load_team(TEAM), log=True).run()
        self.assertAlmostEqual(sum(h["damage"] for h in sim.log), sum(sim.damage.values()), delta=50)

    def test_every_variant_stays_close_to_gcsim(self):
        """gcsim v2.52.1, 1000 fights each. Update these after a deliberate change."""
        for variant, expected in GCSIM.items():
            with self.subTest(variant=variant):
                result = simulate(load_team(TEAM, variant), runs=3, whole_rotations=False)
                self.assertAlmostEqual(result.mean / expected, 1, delta=0.01)


class Gear(unittest.TestCase):
    def setUp(self):
        self.sim = Sim(load_team(TEAM))
        self.varka, self.nicole = self.sim.by_name["varka"], self.sim.by_name["nicole"]

    def swap(self, frame, previous, current):
        self.sim.now, self.sim.active = frame, current
        self.sim.emit("swap", previous, current)
        return current.has_buff("Thrilling Tales")

    def test_thrilling_tales_needs_21_seconds(self):
        self.assertTrue(self.swap(100, self.nicole, self.varka))
        self.swap(1240, self.varka, self.nicole)
        self.assertFalse(self.swap(100 + 1259, self.nicole, self.varka))
        self.assertTrue(self.swap(100 + 1260, self.nicole, self.varka))

    def test_celestial_gift_covers_both_elements_without_a_burst(self):
        def bonuses():
            return self.varka.stat("pyro%"), self.varka.stat("anemo%")
        self.sim.active = self.varka
        pyro, anemo = bonuses()
        self.sim.emit("action", self.nicole, "E")
        self.assertAlmostEqual(bonuses()[0], pyro + 0.40)
        self.assertAlmostEqual(bonuses()[1], anemo + 0.40)
        self.sim.active = self.nicole               # same element as the wearer: no second bonus
        self.assertAlmostEqual(bonuses()[1], anemo)


if __name__ == "__main__":
    unittest.main()
