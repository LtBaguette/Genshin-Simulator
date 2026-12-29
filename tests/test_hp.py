"""HP, healing and draining, with values worked out by hand."""
import re
from pathlib import Path

from gsim.build import load_team
from gsim.engine import FOREVER, Sim
from gsim.errors import UnsupportedMechanic

from .test_content import Folder

WEAPONS = {"hutao": "whitetassel", "bennett": "harbingerofdawn", "xingqiu": "favoniussword",
           "kaeya": "favoniussword", "sucrose": "magicguide"}


class HP(Folder):
    def ready(self, *names, rotation=None, seconds=20, cons=None, weapons=None, top=""):
        """A fight that hasn't started yet."""
        rotation = rotation or [f"{names[0]} W9999"]
        text = f"rotation = {rotation}\n{top}\n[fight]\nduration = {seconds}\nclear_particles_every = []\n"
        for name in names:
            weapon = (weapons or {}).get(name, WEAPONS[name])
            text += (f"[characters.{name}]\nconstellation = {(cons or {}).get(name, 0)}\n"
                     f'weapon = {{ name = "{weapon}" }}\nartifacts = {{}}\n')
        path = self.folder / "team.toml"
        path.write_text(text)
        sim = Sim(load_team(path, custom=self.folder), log=True)
        sim.heals, sim.changes = [], []
        sim.on("heal", lambda healer, target, amount, gained: sim.heals.append(
            (sim.now, healer.name, target.name, amount, gained)))
        sim.on("hp", lambda character, change: sim.changes.append((sim.now, character.name, change)))
        return sim, *(sim.by_name[name] for name in names)

    def refuses_buff(self, message, buff):
        self.refuses(message, top="[[buffs]]\n" + buff)


class Engine(HP):
    def test_healing_bonus_of_both_sides(self):
        sim, bennett, kaeya = self.ready("bennett", "kaeya")
        self.assertEqual(kaeya.hp, kaeya.total("hp"))
        kaeya.lose_hp(5000)
        bennett.buff("test", FOREVER, {"healing%": 0.20})
        kaeya.buff("test", FOREVER, {"healing received%": 0.10, "healing%": 0.50})
        bennett.heal(kaeya, 1000)                      # Kaeya's own Healing Bonus doesn't count
        self.assertAlmostEqual(kaeya.hp, kaeya.total("hp") - 5000 + 1300)
        self.assertAlmostEqual(kaeya.hp_share, 1 - 3700 / kaeya.total("hp"))

    def test_healing_stops_at_max_hp(self):
        sim, bennett, kaeya = self.ready("bennett", "kaeya")
        kaeya.lose_hp(300)
        bennett.heal(kaeya, 1000)
        bennett.heal(kaeya, 1000)
        self.assertEqual(kaeya.hp_share, 1)
        self.assertEqual([round(gained) for *_, gained in sim.heals], [300, 0])
        self.assertEqual([round(change) for *_, change in sim.changes], [-300, 300])

    def test_max_hp_can_change(self):
        sim, bennett = self.ready("bennett")
        bennett.lose_hp(0.4 * bennett.hp)
        before = bennett.hp
        bennett.buff("test", FOREVER, {"hp": 1000})
        self.assertAlmostEqual(bennett.hp_share, 0.6)
        self.assertAlmostEqual(bennett.hp, before + 600)

    def test_nobody_can_fall(self):
        sim, bennett = self.ready("bennett")
        with self.assertRaisesRegex(UnsupportedMechanic, "last HP"):
            bennett.lose_hp(bennett.total("hp"))

    def test_changes_can_be_counted_for_the_whole_team(self):
        """Points for each % of Max HP that anyone gains or loses."""
        sim, bennett, kaeya = self.ready("bennett", "kaeya")
        points = []
        sim.on("hp", lambda who, change: points.append(100 * abs(change) / who.total("hp")))
        kaeya.lose_hp(0.30 * kaeya.total("hp"))
        bennett.heal(kaeya, 0.10 * kaeya.total("hp"))
        bennett.heal(kaeya, kaeya.total("hp"))         # only 20% is missing
        self.assertAlmostEqual(sum(points), 60)


class Healers(HP):
    def test_bennett_heals_up_to_70_percent(self):
        for cons in (0, 1):
            sim, hutao, bennett = self.ready("hutao", "bennett", cons={"bennett": cons}, seconds=12,
                                             rotation=["hutao E", "bennett Q", "hutao W9999"])
            buffed = []
            sim.on("heal", lambda *_: buffed.append(hutao.has_buff("Inspiration Field")))
            sim.run()
            each = bennett.talent("burst", 2) * bennett.total("hp") + bennett.talent("burst", 3)
            self.assertAlmostEqual(sim.heals[0][3], each)
            self.assertEqual({target for _, _, target, *_ in sim.heals}, {"hutao"})
            self.assertEqual([b[0] - a[0] for a, b in zip(sim.heals, sim.heals[1:])],
                             [60] * (len(sim.heals) - 1))
            gain = each / hutao.total("hp")
            self.assertAlmostEqual(hutao.hp_share, 0.35 + len(sim.heals) * gain)
            self.assertTrue(hutao.hp_share > 0.70 >= hutao.hp_share - gain)
            # Below C1 the ATK waits until she is above 70%.
            self.assertEqual(buffed[1], cons == 1)
            self.assertTrue(hutao.has_buff("Inspiration Field"))

    def test_bennett_c2_needs_less_than_70_percent(self):
        sim, bennett = self.ready("bennett", cons={"bennett": 2})
        before = bennett.stat("er")
        bennett.hp_share = 0.70
        self.assertAlmostEqual(bennett.stat("er"), before)
        bennett.hp_share = 0.69
        self.assertAlmostEqual(bennett.stat("er"), before + 0.30)

    def test_the_cooldown_is_shorter_in_the_field_even_without_its_buff(self):
        sim, bennett = self.ready("bennett", rotation=["bennett Q E W9999"], seconds=3)
        bennett.hp_share = 0.1
        sim.run()
        self.assertFalse(bennett.has_buff("Inspiration Field"))
        self.assertEqual(bennett.skill_cd.waiting or [120], [120])
        self.assertTrue(bennett.has_status("Inside the field"))

    def test_kaeya_heals_himself(self):
        sim, kaeya = self.ready("kaeya", rotation=["kaeya E W9999"], seconds=3)
        kaeya.hp_share = 0.5
        sim.run()
        self.assertEqual(len(sim.heals), 1)
        self.assertAlmostEqual(kaeya.hp_share, 0.5 + 0.15 * kaeya.atk() / kaeya.total("hp"))

    def test_rain_swords_heal_whoever_is_there_when_they_end(self):
        for cons, swords in ((0, 3), (1, 4)):
            sim, xingqiu, kaeya = self.ready("xingqiu", "kaeya", rotation=["xingqiu E Q", "kaeya W9999"],
                                             cons={"xingqiu": cons})
            sim.run()
            (_, healer, target, amount, _), = sim.heals
            self.assertEqual((healer, target), ("xingqiu", "kaeya"))
            self.assertAlmostEqual(amount, swords * 0.06 * xingqiu.total("hp"))


class HuTao(HP):
    def test_she_starts_at_half_and_her_skill_takes_30_percent(self):
        sim, hutao = self.ready("hutao", rotation=["hutao E W9999"], seconds=2)
        self.assertEqual(hutao.hp_share, 0.5)
        sim.run()
        self.assertAlmostEqual(sim.changes[0][2], -0.15 * hutao.total("hp"))
        self.assertAlmostEqual(hutao.hp_share, 0.35)

    def test_healing_above_half_takes_her_bonus_away(self):
        sim, hutao, bennett = self.ready("hutao", "bennett")
        low = hutao.stat("pyro%")
        bennett.heal(hutao, 0.01 * hutao.total("hp"))
        self.assertAlmostEqual(low - hutao.stat("pyro%"), 0.33)

    def test_her_burst_checks_her_hp_when_it_hits(self):
        damage = {}
        for healed in (False, True):
            sim, hutao, bennett = self.ready("hutao", "bennett", rotation=["hutao Q W9999"], seconds=3)
            if healed:
                sim.after(30, lambda b=bennett, h=hutao: b.heal(h, 0.05 * h.total("hp")))
            sim.run()
            damage[healed] = next(hit for hit in sim.log if hit["ability"] == "Spirit Soother")
            row = 3 if healed else 4
            self.assertAlmostEqual(sim.heals[-1][3], hutao.talent("burst", row) * hutao.total("hp"))
        self.assertAlmostEqual(damage[False]["talent %"], 100 * hutao.talent("burst", 2), delta=0.01)
        self.assertAlmostEqual(damage[True]["talent %"], 100 * hutao.talent("burst", 1), delta=0.01)

    def test_staff_of_homa_switches_when_she_is_healed(self):
        sim, hutao, bennett = self.ready("hutao", "bennett", weapons={"hutao": "staffofhoma"})
        attack = hutao.buffs["Reckless Cinnabar ATK"].stats
        max_hp = hutao.total("hp")
        self.assertAlmostEqual(attack()["atk"], 0.008 * max_hp)       # exactly 50% is not below 50%
        hutao.lose_hp(0.02 * max_hp)
        self.assertAlmostEqual(attack()["atk"], 0.018 * max_hp)
        bennett.heal(hutao, 0.05 * max_hp)
        self.assertAlmostEqual(attack()["atk"], 0.008 * max_hp)


class Effects(HP):
    def test_the_example_in_the_guide(self):
        text = re.search(r"```toml\n# hp\n(.*?)```", Path("docs/adding-content.md").read_text(), re.S)[1]
        sim, bennett = self.ready("bennett", rotation=["bennett E W9999"], seconds=6, top=text,
                                  weapons={"bennett": "favoniussword"})
        sim.run()
        max_hp = bennett.total("hp")
        self.assertEqual([round(change) for *_, change in sim.changes],
                         [round(-0.20 * max_hp), round(0.05 * max_hp + 800)])
        self.assertAlmostEqual(bennett.stat("cr") - bennett.base_stats["cr"], 0.20)

    def test_triggers(self):
        top = "".join(f'[[buffs]]\nname = "{when}"\nby = "kaeya"\nwhen = "{when}"\nstats = {{ em = 1 }}\n'
                      for when in ("hp up", "hp down", "healed", "heals"))
        sim, bennett, kaeya = self.ready("bennett", "kaeya", top=top)

        def seen():
            found = {name for name in ("hp up", "hp down", "healed", "heals") if bennett.has_buff(name)}
            for name in found:
                del bennett.buffs[name]
            return found
        bennett.heal(kaeya, 1)                         # full HP, so nothing changes
        self.assertEqual(seen(), {"healed"})
        kaeya.lose_hp(1000)
        self.assertEqual(seen(), {"hp down"})
        bennett.heal(kaeya, 1)
        self.assertEqual(seen(), {"healed", "hp up"})
        kaeya.heal(bennett, 1)
        self.assertEqual(seen(), {"heals"})
        bennett.lose_hp(1)                             # someone else
        self.assertEqual(seen(), set())

    def test_an_always_on_buff_can_follow_each_receiver(self):
        top = '[[buffs]]\nto_while = "hp below 50"\nstats = { em = 100 }\n'
        sim, bennett, kaeya = self.ready("bennett", "kaeya", top=top)
        kaeya.hp_share = 0.49
        self.assertEqual((bennett.stat("em"), kaeya.stat("em")), (0, 100))
        kaeya.hp_share = 0.50
        self.assertEqual(kaeya.stat("em"), 0)

    def test_drain_and_heal_from_the_receivers_own_hp(self):
        top = ('[[buffs]]\nwhen = "start"\ndrain = { percent = 40 }\n'
               '[[buffs]]\nby = "bennett"\nwhen = "start"\nto = "kaeya"\ndelay = 1\n'
               'heal = { percent = 10, of = "their hp" }\n')
        sim, bennett, kaeya = self.ready("bennett", "kaeya", seconds=2, top=top)
        sim.run()
        self.assertAlmostEqual(bennett.hp_share, 0.6)
        self.assertAlmostEqual(kaeya.hp_share, 0.7)

    def test_weapons_and_sets_that_follow_hp(self):
        sim, bennett = self.ready("bennett")
        content, base = sim.team.content, bennett.base_stats["cr"]
        self.assertAlmostEqual(bennett.stat("cr"), base + 0.14)       # Harbinger of Dawn
        bennett.lose_hp(0.10 * bennett.hp)
        self.assertAlmostEqual(bennett.stat("cr"), base)              # 90% is not above 90%
        content.sets["marechausseehunter"](sim, bennett, 4)
        for expected in (0.12, 0.24, 0.36, 0.36):
            bennett.lose_hp(100)
            self.assertAlmostEqual(bennett.stat("cr"), base + expected)
        bennett.buffs.clear()
        content.sets["berserker"](sim, bennett, 4)
        self.assertAlmostEqual(bennett.stat("cr"), base + 0.12)
        bennett.hp_share = 0.69
        self.assertAlmostEqual(bennett.stat("cr"), base + 0.36)

    def test_marechaussee_hunter_gains_nothing_off_the_field(self):
        sim, bennett, kaeya = self.ready("bennett", "kaeya")
        sim.team.content.sets["marechausseehunter"](sim, kaeya, 4)
        before = kaeya.stat("cr")
        kaeya.lose_hp(100)
        self.assertAlmostEqual(kaeya.stat("cr"), before)
        sim.active = kaeya
        kaeya.lose_hp(100)
        self.assertAlmostEqual(kaeya.stat("cr"), before + 0.12)

    def test_mistakes_are_explained(self):
        by = 'by = "bennett"\nwhen = "E"\n'
        self.refuses_buff("depends on one character", 'when = "E"\nheal = { flat = 5 }')
        self.refuses_buff("depends on one character", 'while = "hp below 50"\nstats = { em = 5 }')
        self.refuses_buff("should be like", by + 'heal = 5')
        self.refuses_buff("should be like", by + 'heal = { of = "hp" }')
        self.refuses_buff("can't be a share of", by + 'drain = { percent = 5, of = "luck" }')
        self.refuses_buff("can't be negative", by + 'heal = { flat = -5 }')
        self.refuses_buff("unknown setting percentage", by + 'heal = { percentage = 5, flat = 1 }')
        self.refuses_buff("should be like 'hp below 50'", by + 'while = "hp under 50"\nstats = { em = 5 }')
        self.refuses_buff("needs a cooldown", 'by = "bennett"\nwhen = "healed"\nheal = { flat = 5 }')
