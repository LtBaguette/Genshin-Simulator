"""Jumps and Plunging Attacks."""
import tempfile
import unittest
from pathlib import Path

from gsim.build import load_team
from gsim.engine import Sim
from gsim.errors import EffectError, RotationError, UnsupportedMechanic
from tools.compare_gcsim import export

HIGH = '[[buffs]]\nstatus = "high-jump"\n'
WEAPONS = {"hutao": "deathmatch", "kaeya": "favoniussword", "xingqiu": "favoniussword",
           "xiangling": "favoniuslance", "tall": "favoniussword"}
TALL = """
element = "cryo"
weapon = "sword"
base = { hp = 10000, atk = 300, def = 700 }
normal = [{ hits = [{ at = 10, percent = 100 }], cancels = { D = 12, other = 30 } }]
[plunge]
normal_jump = { low = 20 }
high_jump = { low = 5 }
low = { hits = [{ at = 40, percent = 200 }], cancels = { other = 60 } }
"""


def team(rotation, top=HIGH, seconds=10, fight="", tall=TALL):
    names = dict.fromkeys(line.split()[0] for line in rotation)
    text = f"rotation = {rotation}\n{top}\n[fight]\nduration = {seconds}\nclear_particles_every = []\n{fight}\n"
    for name in names:
        text += f'[characters.{name}]\ntalents = [9, 9, 9]\nweapon = {{ name = "{WEAPONS[name]}" }}\n'
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "characters").mkdir()
        Path(folder, "characters", "tall.toml").write_text(tall)
        path = Path(folder, "team.toml")
        path.write_text(text)
        return load_team(path, custom=folder)


def play(rotation, **options):
    return Sim(team(rotation, **options), log=True).run()


def hits(sim, ability):
    return [h for h in sim.log if h["ability"] == ability]


def presses(sim):
    return {kind: frame for frame, _, kind in reversed(sim.actions)}


class Damage(unittest.TestCase):
    def test_low_and_high_plunge_by_hand(self):
        """Talent level 9 is 220% and 274.79%, level 90 against 100, 10% RES."""
        for button, name, percent in (("PL", "Low Plunge", 2.199998), ("PH", "High Plunge", 2.747916)):
            with self.subTest(button):
                sim = play([f"hutao J {button} W999"])
                hutao, (hit,) = sim.by_name["hutao"], hits(sim, name)
                crit = 1 + hutao.stat("cr") * hutao.stat("cd")
                self.assertEqual(hit["element"], "physical")
                self.assertAlmostEqual(hit["damage"], percent * hutao.atk() * crit * 190 / 390 * 0.9, delta=0.1)

    def test_pyro_in_paramita_with_her_bonus_below_half_hp(self):
        sim = play(["hutao E J PH W999"], seconds=3)
        hutao, (hit,) = sim.by_name["hutao"], hits(sim, "High Plunge")
        crit = 1 + hutao.stat("cr") * hutao.stat("cd")
        self.assertEqual((hit["element"], hit["DMG bonus %"]), ("pyro", 33))
        self.assertAlmostEqual(hit["damage"], 2.747916 * hutao.atk() * crit * 1.33 * 190 / 390 * 0.9, delta=0.1)

    def test_stays_pyro_when_paramita_runs_out_on_the_way_down(self):
        sim = play(["hutao E W490 J PL W999"], seconds=12)
        self.assertGreater(hits(sim, "Low Plunge")[0]["time"] * 60, 1 + 554)
        self.assertEqual(hits(sim, "Low Plunge")[0]["element"], "pyro")

    def test_every_plunge_applies_pyro(self):
        sim = play(["xingqiu E", "hutao E J PH W999"], seconds=5)
        self.assertEqual(hits(sim, "High Plunge")[0]["reaction"], "vaporize")
        sim, gauges = Sim(team(["hutao E J PL J PL J PL W999"])), []
        sim.on("damage", lambda hit: hit.tag == "plunge" and gauges.append(hit.gauge))
        sim.run()
        self.assertEqual(gauges, [1, 1, 1])

    def test_an_infusion_turns_a_plunge(self):
        infused = HIGH + '[[buffs]]\ninfuse = "cryo"\n'
        self.assertEqual(hits(play(["tall J PL W999"]), "Low Plunge")[0]["element"], "physical")
        self.assertEqual(hits(play(["tall J PL W999"], top=infused), "Low Plunge")[0]["element"], "cryo")

    def test_the_collision_hit_is_a_choice(self):
        self.assertEqual(hits(play(["hutao E J PH W999"]), "Plunge Collision"), [])
        sim = play(["hutao E J PH W999"], fight="plunge_collision = true")
        self.assertEqual(hits(sim, "Plunge Collision")[0]["talent %"], 110.02)
        with self.assertRaisesRegex(UnsupportedMechanic, "collision"):
            play(["tall J PL"], fight="plunge_collision = true")

    def test_plunges_break_frozen(self):
        sim = Sim(team(["hutao J PL W999"]))
        sim.enemy.auras["frozen"] = 1
        broken = []
        sim.on("reaction", lambda name, hit: broken.append(name))
        hutao = sim.by_name["hutao"]
        sim.state, hutao.airborne = "J", hutao.high_jump
        hutao.plunge("PL")
        for sim.now in range(1, 50):
            sim.timeline.run(sim.now)
        self.assertEqual(broken, ["shatter"])


class Frames(unittest.TestCase):
    def test_hu_tao(self):
        for button, wait, lands, after in (("PL", 5, 45, 58), ("PH", 9, 46, 60)):
            sim = play([f"hutao E J {button} N1 W999"])
            at = presses(sim)
            self.assertEqual((at["J"] - at["E"], at[button] - at["J"], at["N"] - at[button]), (37, wait, after))
            landed = [h for h in sim.log if h["ability"].endswith("Plunge")][0]["time"] * 60
            self.assertAlmostEqual(landed - at[button], lands, delta=0.1)

    def test_jump_cancels(self):
        for string, frames in (("N1 C", 2), ("N2 C", 5), ("N3 C", 2), ("N4 C", 3)):
            at = presses(play([f"hutao E {string} J N1 W999"], top=""))
            self.assertEqual(at["J"] - at["C"], frames)
        sim = play(["hutao J D J N1 W999"], top="")
        frames = [frame for frame, _, _ in sim.actions]
        self.assertEqual([b - a for a, b in zip(frames, frames[1:4])], [31, 4, 31])

    def test_a_jump_ends_her_slide(self):
        sim = play(["hutao E N1 C J W999"], top="", seconds=3)
        dashed = play(["hutao E N1 C D W999"], top="", seconds=3)
        self.assertEqual(sim.by_name["hutao"].statuses["paramita"], dashed.by_name["hutao"].statuses["paramita"])

    def test_jumps_cut_animations_like_dashes_unless_told_otherwise(self):
        at = presses(play(["tall N1 J W999"], top=""))
        self.assertEqual(at["J"] - at["N"], 12)

    def test_plunging_costs_no_stamina(self):
        self.assertEqual(play(["hutao J PL J PH W999"], seconds=3).stamina, 240)


class Height(unittest.TestCase):
    def test_a_normal_jump_is_too_low(self):
        for line in ("hutao J PL", "hutao J PH", "hutao N1 PL", "tall J PH"):
            with self.subTest(line), self.assertRaises((RotationError, UnsupportedMechanic)):
                play([line], top="")
        with self.assertRaisesRegex(RotationError, "high-jump"):
            play(["hutao J PL"], top="")

    def test_tall_characters_can_do_a_low_plunge(self):
        at = presses(play(["tall J PL W999"], top=""))
        self.assertEqual(at["PL"] - at["J"], 20)

    def test_a_plunge_needs_a_jump_even_with_help(self):
        with self.assertRaisesRegex(RotationError, "follow J"):
            play(["hutao N1 PH"])

    def test_nothing_else_can_follow_a_high_jump(self):
        for line in ("hutao J N1", "hutao J W30", "hutao J J"):
            with self.subTest(line), self.assertRaisesRegex(UnsupportedMechanic, "high jump"):
                play([line])
        with self.assertRaisesRegex(UnsupportedMechanic, "high jump"):
            play(["hutao J", "kaeya N1"])

    def test_only_while_the_help_lasts(self):
        brief = '[[buffs]]\nstatus = "high-jump"\nseconds = 3\nby = "hutao"\nwhen = "E"\n'
        sim = play(["hutao E", "hutao while high-jump: N1 J PH", "hutao J PH? N1 W999"], top=brief)
        self.assertGreaterEqual(len(hits(sim, "High Plunge")), 2)
        self.assertTrue(all(frame < 1 + 3 * 60 + 60 for frame, _, kind in sim.actions if kind == "PH"))
        self.assertEqual([kind for _, _, kind in sim.actions][-3:], ["J", "N", "W999"])

    def test_characters_without_plunges_are_refused(self):
        for line in ("kaeya J PL", "kaeya J PH?", "xiangling J PL", "tall J PH"):
            for top in ("", HIGH):
                with self.subTest(line, top=top), self.assertRaises(UnsupportedMechanic):
                    play([line], top=top)


class Text(unittest.TestCase):
    def test_tokens(self):
        for word in ("P", "PX", "LP", "HP", "J!", "PLH", "Ph"):
            with self.subTest(word), self.assertRaisesRegex(RotationError, "can't read"):
                team([f"hutao J {word}"])
        (_, _, (actions,)), = team(["hutao J2 PL? PH"]).rotation.lines
        self.assertEqual(actions, [("J", False), ("J", False), ("PL", True), ("PH", False)])

    def test_mistakes_in_a_character_file(self):
        for before, after in (("normal_jump = { low", "normal_jump = { high"), ("high_jump", "higher_jump"),
                              ("high_jump = { low = 5", "high_jump = { low = 5, high = 9")):
            with self.subTest(after), self.assertRaises(EffectError):
                team(["tall N1"], tall=TALL.replace(before, after))

    def test_effects_can_wait_for_jumps_and_plunges(self):
        top = HIGH + '[[buffs]]\nwhen = "P"\nstats = { atk = 100 }\n'
        sim = play(["hutao J PL W999"], top=top)
        self.assertEqual(sim.by_name["hutao"].stat("atk"), 100)

    def test_export_to_gcsim(self):
        text = export(team(["hutao E", "hutao while high-jump: N1 J PH?"], fight="plunge_collision = true"), 1)
        self.assertIn("hutao attack; hutao jump; if .hutao.status.xianyun-airborne-buff > 0 "
                      "{ hutao high_plunge[collision=1]; }", text)
        self.assertIn("xianyun burst;", text)
        self.assertNotIn("xianyun", export(team(["hutao E N1 C J"], top=""), 1))


if __name__ == "__main__":
    unittest.main()
