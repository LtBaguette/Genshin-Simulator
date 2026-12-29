"""Checks of the website's own-artifacts page: frontend/custom.py and the setups in frontend/results.js."""
import json
import random
import sys
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
sys.path.insert(0, str(FRONTEND))
import custom  # noqa: E402
from gsim.artifacts import ALLOWED_MAIN_STATS, MAX_ROLL  # noqa: E402
from gsim.build import KQMS_ROLL  # noqa: E402
from gsim.errors import TeamFileError  # noqa: E402
from gsim.report import simulate  # noqa: E402

RESULTS = custom.read_results(FRONTEND / "results.js")
ROWS = [row for row in RESULTS["rows"] if "note" not in row]
FIRST = {row["s"]: row for row in reversed(ROWS)}
EM_CR = ["EM", "Pyro DMG", "CRIT Rate"]


def average(setup, row, runs):
    each = list(custom.fights(custom.prepare(setup, row), runs, setup["order"]))
    return sum(map(sum, each)) / runs


class Setups(unittest.TestCase):
    def test_own_artifacts_with_the_kqms_stats_make_the_same_team(self):
        for name, row in FIRST.items():
            with self.subTest(name):
                setup = RESULTS["setups"][name]
                kqms = custom.prepare(setup, custom.kqms_row(RESULTS, row))
                own = custom.prepare(setup, custom.own_row(RESULTS, row))
                self.assertEqual([b.name for b in kqms.builds], [b.name for b in own.builds])
                for a, b in zip(kqms.builds, own.builds):
                    self.assertEqual((a.weapon, a.refinement, a.constellation, a.talents, a.sets),
                                     (b.weapon, b.refinement, b.constellation, b.talents, b.sets))
                    self.assertEqual(set(a.stats), set(b.stats))
                    for stat in a.stats:
                        self.assertAlmostEqual(a.stats[stat], b.stats[stat], places=9)

    def test_same_number_as_the_website(self):
        row = next(r for r in ROWS if (r["s"], r["w"], r["a"]) == ("hex3c2", 3, 1))    # its fights hardly vary
        self.assertEqual(round(average(RESULTS["setups"]["hex3c2"], custom.own_row(RESULTS, row), 2)), row["dps"])

    def test_one_fight_at_a_time_gives_the_same_average(self):
        setup, row = RESULTS["setups"]["yxs3c1"], custom.own_row(RESULTS, FIRST["yxs3c1"])
        self.assertAlmostEqual(average(setup, row, 3), simulate(custom.prepare(setup, row), 3).mean, places=6)


class Totals(unittest.TestCase):
    def refused(self, subs, main=EM_CR):
        with self.assertRaises(TeamFileError) as caught:
            custom.own_artifacts("Gilded Dreams", main, subs)
        return str(caught.exception)

    def test_real_artifacts_are_never_refused(self):
        rng = random.Random(1)
        for _ in range(300):
            main = [rng.choice(sorted(ALLOWED_MAIN_STATS[p])) for p in ("sands", "goblet", "circlet")]
            totals = {}
            for piece_main in ("hp", "atk", *main):
                stats = rng.sample([s for s in KQMS_ROLL if s != piece_main], 4)
                favourite = rng.random() < 0.5                 # many real artifacts have most rolls on one stat
                rolls = stats + [stats[0] if favourite else rng.choice(stats) for _ in range(rng.randint(0, 5))]
                for stat in stats:
                    value = sum(MAX_ROLL[s] * rng.choice((0.7, 0.8, 0.9, 1)) for s in rolls if s == stat)
                    totals[stat] = totals.get(stat, 0) + round(value, 0 if stat in ("hp", "atk", "def", "em") else 1)
            subs = {custom.LABELS[stat]: value for stat, value in totals.items()}
            custom.own_artifacts("Gilded Dreams", [custom.LABELS[stat] for stat in main], subs)

    def test_impossible_totals_are_refused(self):
        self.assertIn("at most 93.4%", self.refused({"CRIT Rate": 100}))
        self.assertIn("at most 233.1%", self.refused({"CRIT DMG": 240}))
        self.assertIn("too high together", self.refused({"CRIT Rate": 80, "CRIT DMG": 180}))
        self.assertIn("one substat roll gives", self.refused({"CRIT Rate": 1}))
        self.assertIn("isn't negative", self.refused({"EM": -5}))
        self.assertIn("isn't negative", self.refused({"EM": float("nan")}))
        self.assertIn("isn't negative", self.refused({"EM": "40"}))
        self.assertIn("isn't a substat", self.refused({"Pyro DMG": 40}))
        self.assertIn("Goblet", self.refused({}, ["EM", "CRIT Rate", "CRIT Rate"]))

    def test_the_visitor_gets_the_simulators_message(self):
        row = {**custom.own_row(RESULTS, FIRST["zp3c1"]), "weapon": "Mystery Stick R1"}
        answer = json.loads(custom.fight(json.dumps({"setup": RESULTS["setups"]["zp3c1"], "row": row}), 1))
        self.assertIn("mysterystick", answer["error"])


if __name__ == "__main__":
    unittest.main()
