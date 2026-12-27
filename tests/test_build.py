"""Checks of character stats and of how team files are read."""
import unittest

from gsim.build import load_team, merge, read_build
from gsim.errors import RotationError, TeamFileError
from gsim.rotation import Rotation

TEAM = "teams/varka-durin-prune-nicole.toml"


def durin(**changes):
    table = {"weapon": {"name": "wolffang"}, **changes}
    warnings = []
    return read_build("durin", table, warnings), warnings


class Stats(unittest.TestCase):
    def test_level_90_base_stats(self):
        build, _ = durin()
        self.assertAlmostEqual(build.base_hp, 12429.60, places=1)
        self.assertAlmostEqual(build.base_atk, 346.809 + 509.606, places=1)
        self.assertAlmostEqual(build.stats["cd"], 0.884, places=3)
        self.assertAlmostEqual(build.stats["cr"], 0.05 + 0.2756, places=3)

    def test_ascension_matters_at_a_cap(self):
        before, _ = durin(level=80, ascended=False)
        after, _ = durin(level=80)
        self.assertLess(before.base_hp, after.base_hp)

    def test_hand_entered_pieces(self):
        pieces = {
            "flower": {"set": "adaycarvedfromrisingwinds", "main": "hp", "subs": {"cr": 10.5, "cd": 21.0}},
            "circlet": {"set": "adaycarvedfromrisingwinds", "level": 0, "main": "cd", "subs": {"atk": 19}},
        }
        build, warnings = durin(artifacts=pieces)
        self.assertEqual(build.sets, {"adaycarvedfromrisingwinds": 2})
        self.assertAlmostEqual(build.artifact_stats["cr"], 0.105)
        self.assertAlmostEqual(build.artifact_stats["cd"], 0.21 + 0.093)
        self.assertEqual(len(warnings), 3)        # plume, sands and goblet are empty

    def test_impossible_pieces_are_reported(self):
        with self.assertRaises(TeamFileError):
            durin(artifacts={"flower": {"main": "cd"}})
        _, warnings = durin(artifacts={"flower": {"main": "hp", "subs": {"cr": 40}}})
        self.assertTrue(any("cr 40" in w for w in warnings))

    def test_typos_are_errors(self):
        for wrong in ({"talent": [1, 1, 1]}, {"talents": [1, 1, 13]}, {"constellation": 7},
                      {"weapon": {"name": "skywardatlas"}}, {"constellation": 2, "levl": 90}):
            with self.assertRaises(TeamFileError):
                durin(**wrong)


class Variants(unittest.TestCase):
    base = {"artifacts": {"standard": "kqms", "sands": "atk%", "rolls": {"cr": 10, "cd": 10}}}

    def test_changing_one_setting_keeps_the_rest(self):
        merged = merge(self.base, {"artifacts": {"sands": "er"}})
        self.assertEqual(merged["artifacts"]["rolls"], {"cr": 10, "cd": 10})

    def test_rolls_are_replaced_whole(self):
        merged = merge(self.base, {"artifacts": {"rolls": {"er": 4}}})
        self.assertEqual(merged["artifacts"], {"standard": "kqms", "sands": "atk%", "rolls": {"er": 4}})

    def test_real_pieces_replace_the_standard(self):
        merged = merge(self.base, {"artifacts": {"flower": {"main": "hp"}}})
        self.assertEqual(merged["artifacts"], {"flower": {"main": "hp"}})

    def test_talents_change_damage_inputs(self):
        self.assertEqual(load_team(TEAM, "Varka talents 6/9/6").builds[0].talents, [6, 9, 6])


class RotationText(unittest.TestCase):
    def test_reading(self):
        line = Rotation(["varka while sturm: E | N3 Q?"], ["varka"]).lines[0]
        self.assertEqual(line, ("varka", "sturm",
                                [[("E", False)], [("N", False)] * 3 + [("Q", True)]]))

    def test_mistakes(self):
        for line in ("kaeya E", "varka X", "varka", "varka E |"):
            with self.assertRaises(RotationError):
                Rotation([line], ["varka"])


if __name__ == "__main__":
    unittest.main()
