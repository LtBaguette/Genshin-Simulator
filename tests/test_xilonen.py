"""Xilonen, Nightsoul Burst, Scroll of the Hero of Cinder City and her weapons."""
import unittest

from gsim.engine import Hit
from gsim.gear import SETS
from tests import test_hutao_team
from tests.test_hutao_team import hits, play

test_hutao_team.WEAPONS.setdefault("xilonen", "favoniussword")
test_hutao_team.WEAPONS.setdefault("xingqiu", "favoniussword")
TEAM = ["yelan N1", "xilonen E N2", "hutao N1 W9999"]        # turns two samples: Hydro and Pyro
SHRED = 0.36                                                 # at Skill level 10


def res(sim, *elements):
    return [round(0.10 - sim.enemy.resistance(e), 4) for e in elements]


def at(rotation, second, **options):
    """The fight as it is at this second."""
    return play(rotation, seconds=second, **options)


class SourceSamples(unittest.TestCase):
    def test_two_normal_attacks_start_them_for_the_elements_of_the_party(self):
        sim = play(TEAM, seconds=8)
        self.assertEqual(sim.by_name["xilonen"].turned, 2)
        self.assertEqual(res(sim, "hydro", "pyro", "geo"), [SHRED] * 3)
        self.assertEqual(res(sim, "cryo", "electro", "anemo", "dendro", "physical"), [0] * 5)

    def test_three_turned_samples_leave_no_geo(self):
        sim = play(["yelan N1", "fischl N1", "xilonen E N2", "hutao N1 W9999"], seconds=9)
        self.assertEqual(res(sim, "hydro", "pyro", "electro", "geo"), [SHRED] * 3 + [0])

    def test_the_same_element_twice_counts_as_two_samples_but_does_not_stack(self):
        sim = play(["yelan N1", "xingqiu N1", "xilonen E N2 W9999"], seconds=9)
        self.assertEqual(sim.by_name["xilonen"].turned, 2)
        self.assertEqual(res(sim, "hydro"), [SHRED])

    def test_one_normal_attack_is_not_enough(self):
        sim = play(["yelan N1", "xilonen E N1", "hutao N1 W9999"], seconds=8)
        self.assertEqual(res(sim, "hydro", "pyro", "geo"), [0, 0, 0])

    def test_they_last_fifteen_seconds(self):
        sim = play(TEAM, seconds=30)
        started = hits(sim, "Blade Roller 2")[0]["time"]
        self.assertEqual(res(at(TEAM, started - 0.1), "pyro"), [0])
        self.assertEqual(res(at(TEAM, started + 14.9), "pyro"), [SHRED])
        self.assertEqual(res(at(TEAM, started + 16.1), "pyro"), [0])     # each pulse lasts 1 s

    def test_alone_only_geo_works_and_only_in_nightsouls_blessing(self):
        self.assertEqual(res(at(["xilonen E W9999"], 5), "geo", "pyro"), [SHRED, 0])
        self.assertEqual(res(at(["xilonen E W9999"], 11), "geo"), [0])

    def test_skill_level_raises_it(self):
        sim = play(TEAM, seconds=8, cons={"xilonen": 3})
        self.assertEqual(res(sim, "pyro"), [0.45])                       # level 13

    def test_c2_keeps_geo_active_and_helps_each_element(self):
        plain, sim = (play(TEAM, seconds=8, cons={"xilonen": c}) for c in (0, 2))
        self.assertEqual(res(at(["xilonen N1 W9999"], 3, cons={"xilonen": 2}), "geo"), [SHRED])

        def gained(name, stat):
            return round(sim.by_name[name].stat(stat) - plain.by_name[name].stat(stat), 4)
        self.assertEqual([gained("hutao", "atk%"), gained("yelan", "hp%"), gained("xilonen", "dmg%")],
                         [0.45, 0.45, 0.50])


class Nightsoul(unittest.TestCase):
    def test_her_skill_by_hand(self):
        sim = play(["xilonen E W9999"], seconds=2)
        hit, xilonen = hits(sim, "Yohual's Scratch")[0], sim.by_name["xilonen"]
        defense = 190 / (190 + sim.enemy.level + 100)
        res_multiplier = 1 - (0.10 - SHRED) / 2      # her own Geo sample. Below 0, RES counts half
        self.assertAlmostEqual(hit["damage"], xilonen.base_def * 1.36 * 3.2256 * (1 + 0.05 * 0.5) * defense
                               * res_multiplier, delta=1)

    def test_attacks_are_geo_from_def_and_stronger_when_alone(self):
        alone = play(["xilonen E N4 W9999"], seconds=5)
        helped = play(["yelan N1", "hutao N1", "xilonen E N1 W99"], seconds=5)
        roller = hits(alone, "Blade Roller 1")[0]
        self.assertEqual((roller["element"], roller["scales with"], roller["DMG bonus %"]), ("geo", "DEF", 30))
        self.assertEqual(hits(helped, "Blade Roller 1")[0]["DMG bonus %"], 0)
        self.assertEqual(len(hits(alone, "Blade Roller 4")), 1)

    def test_it_ends_with_the_points_and_the_cooldown_starts_then(self):
        sim = play(["yelan N1", "hutao N1", "xilonen E N3 E W99"], seconds=14)
        normal = next(h for h in hits(sim, "Normal 1") if h["character"] == "xilonen")
        self.assertEqual(normal["element"], "physical")
        first, second = [f for f, name, kind in sim.actions if (name, kind) == ("xilonen", "E")][:2]
        ended = [f for f, name, kind in sim.actions if (name, kind) == ("xilonen", "N")][2]
        self.assertEqual(second - ended, 7 * 60)

    def test_it_lasts_nine_seconds_or_thirteen_with_c1(self):
        for cons, last in ((0, 9), (1, 13.05)):
            for second, there in ((last - 0.2, True), (last + 0.3, False)):
                sim = play(["xilonen E W9999"], seconds=second, cons={"xilonen": cons})
                self.assertEqual(sim.by_name["xilonen"].has_status("nightsoul"), there)

    def test_leaving_the_field_or_pressing_the_skill_again_ends_it(self):
        for rotation in (["xilonen E", "hutao W9999"], ["xilonen E W60 E W9999"]):
            self.assertFalse(play(rotation, seconds=3).by_name["xilonen"].has_status("nightsoul"))

    def test_filling_the_points_acts_as_a_nightsoul_burst(self):
        sim = play(TEAM, seconds=5)
        self.assertTrue(sim.by_name["xilonen"].has_buff("Portable Armored Sheath"))

    def test_nightsoul_burst_needs_natlan_and_comes_every_18_seconds(self):
        for rotation, expected in ((["xilonen E N4 W9999"], 1), (["hutao E N5"], 0)):
            sim, bursts = play(rotation, seconds=1), []
            sim.on("nightsoul burst", lambda: bursts.append(sim.now))
            for sim.now in (3000, 3600, 3000 + 18 * 60 - 1):
                sim.emit("damage", Hit(sim.characters[0], "test", "geo", tag="other", amount=1.0))
            self.assertEqual(len(bursts), expected)
            sim.now = 3000 + 18 * 60
            sim.emit("damage", Hit(sim.characters[0], "test", "geo", tag="other", amount=1.0))
            self.assertEqual(len(bursts), 2 * expected)

    def test_her_burst_has_two_more_beats_with_fewer_than_two_turned_samples(self):
        alone = play(["xilonen Q W9999"], seconds=4)
        helped = play(["xilonen Q W120", "hutao N1", "yelan N1"], seconds=4)
        self.assertEqual([len(hits(s, "Follow-Up Beat")) for s in (alone, helped)], [2, 0])
        self.assertEqual(hits(alone, "Ocelotlicue Point!")[0]["talent %"], 506.3)

    def test_c4_adds_her_def_to_six_hits(self):
        sim = play(["xilonen E", "hutao N5 N5 W9999"], seconds=12, cons={"xilonen": 4})
        flat = [h["flat damage"] for h in sim.log
                if h["character"] == "hutao" and h["ability"].startswith("Normal")]
        self.assertAlmostEqual(flat[0], 0.65 * sim.by_name["xilonen"].total("def"), delta=0.1)
        self.assertEqual([f > 0 for f in flat[:8]], [True] * 6 + [False] * 2)

    def test_c6_adds_three_times_her_def_for_five_seconds(self):
        sim = play(["xilonen E N4 N4 N4 N4"], seconds=9, cons={"xilonen": 6})
        rollers = [h for h in sim.log if h["ability"].startswith("Blade Roller")]
        added = [h["flat damage"] for h in rollers if h["time"] > rollers[0]["time"] + 5.3]
        blooming, extra = 0.65 * sim.by_name["xilonen"].total("def"), 3 * sim.by_name["xilonen"].total("def")
        self.assertAlmostEqual(rollers[0]["flat damage"], blooming + extra, delta=0.1)
        self.assertEqual(set(added), {0})


class Gear(unittest.TestCase):
    def bonuses(self, status, reaction):
        sim = play(["xilonen N1", "hutao N1", "yelan N1"], seconds=2)
        xilonen, hutao = sim.by_name["xilonen"], sim.by_name["hutao"]
        SETS["scrolloftheheroofcindercity"](sim, xilonen, 4)
        if status:
            xilonen.set_status("nightsoul", 60)
        before = {e: hutao.stat(e + "%") for e in ("geo", "hydro", "pyro", "electro")}
        sim.emit(*reaction(xilonen))
        return [round(hutao.stat(e + "%") - v, 2) for e, v in before.items()]

    def test_scroll_raises_both_elements_and_more_in_nightsouls_blessing(self):
        def crystallize(owner):
            return "crystallize", Hit(owner, "test", "geo"), "hydro"
        self.assertEqual(self.bonuses(False, crystallize), [0.12, 0.12, 0, 0])
        self.assertEqual(self.bonuses(True, crystallize), [0.40, 0.40, 0, 0])

    def test_scroll_ignores_reactions_without_the_wearers_element(self):
        self.assertEqual(self.bonuses(True, lambda owner: ("reaction", "overload", Hit(owner, "test", "pyro"))),
                         [0, 0, 0, 0])

    def test_scroll_gives_six_energy_for_a_nightsoul_burst(self):
        sim = play(["xilonen N1"], seconds=1)
        xilonen = sim.by_name["xilonen"]
        SETS["scrolloftheheroofcindercity"](sim, xilonen, 2)
        xilonen.energy = 0
        sim.emit("nightsoul burst")
        self.assertEqual(xilonen.energy, 6)

    def test_her_crystallize_buffs_hydro_in_a_real_fight(self):
        sim = play(TEAM, seconds=6, sets={"xilonen": "scrolloftheheroofcindercity"})
        self.assertEqual(hits(sim, "Yohual's Scratch")[0]["reaction"], "")      # nothing there to crystallize
        sim = play(["yelan E", *TEAM[1:]], seconds=6, sets={"xilonen": "scrolloftheheroofcindercity"})
        self.assertEqual(hits(sim, "Yohual's Scratch")[0]["reaction"], "crystallize")
        self.assertAlmostEqual(sim.by_name["hutao"].stat("hydro%"), 0.40)

    def test_peak_patrol_song(self):
        sim = play(["yelan N1", "hutao N1", "xilonen N2 W9999"], seconds=4.5)
        plain = {n: c.stat("pyro%") for n, c in sim.by_name.items()}
        test_hutao_team.WEAPONS["xilonen"] = "peakpatrolsong"
        try:
            sim = play(["yelan N1", "hutao N1", "xilonen N2 W9999"], seconds=4.5)
        finally:
            test_hutao_team.WEAPONS["xilonen"] = "favoniussword"
        xilonen, hutao = sim.by_name["xilonen"], sim.by_name["hutao"]
        self.assertTrue(xilonen.has_buff("Ode to Flowers"))
        team = min(0.256, 0.08 * xilonen.total("def") / 1000)
        self.assertAlmostEqual(hutao.stat("pyro%") - plain["hutao"], team)
        self.assertAlmostEqual(xilonen.stat("pyro%") - plain["xilonen"], team + 2 * 0.10)


if __name__ == "__main__":
    unittest.main()
