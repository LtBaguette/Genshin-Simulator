"""Furina, Jean and the swords Furina often uses."""
import tempfile
import unittest
from pathlib import Path

from gsim.build import load_team
from gsim.engine import Sim

WEAPONS = {"furina": "favoniussword", "jean": "favoniussword", "hutao": "whitetassel",
           "yelan": "favoniuswarbow"}


def prepare(rotation, seconds=10, weapons=None, cons=None):
    names = dict.fromkeys(line.split()[0] for line in rotation)
    text = f"rotation = {rotation}\n[fight]\nduration = {seconds}\nclear_particles_every = []\n"
    for name in names:
        weapon = (weapons or {}).get(name, WEAPONS[name])
        text += (f'[characters.{name}]\nconstellation = {(cons or {}).get(name, 0)}\n'
                 f'weapon = {{ name = "{weapon}" }}\n')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "team.toml")
        path.write_text(text)
        return Sim(load_team(path, custom=folder), log=True)


def play(*arguments, **options):
    return prepare(*arguments, **options).run()


def hits(sim, ability):
    return [h for h in sim.log if h["ability"] == ability]


class Guests(unittest.TestCase):
    def test_salon_members_attack_for_30_seconds(self):
        sim = play(["furina E W9999"], seconds=35)
        for member, count in (("Gentilhomme Usher", 9), ("Surintendante Chevalmarin", 17),
                              ("Mademoiselle Crabaletta", 6)):
            self.assertAlmostEqual(len(hits(sim, member)), count, delta=1)
        self.assertLess(max(h["time"] for h in sim.log), 29.5)

    def test_max_hp_strengthens_them(self):
        sim = play(["furina E W9999"])
        hp = sim.by_name["furina"].total("hp")
        self.assertAlmostEqual(hits(sim, "Gentilhomme Usher")[0]["DMG bonus %"], 0.7 * hp / 1000, delta=0.1)
        self.assertEqual(hits(sim, "Ousia Bubble")[0]["DMG bonus %"], 0)

    def test_charged_attack_brings_the_singer_and_back(self):
        sim = play(["furina E C C W9999"], seconds=12)
        times = [h["time"] for h in hits(sim, "Surintendante Chevalmarin")]
        second = [h["time"] for h in hits(sim, "Charged")][1]
        self.assertGreater(min(times), second + 1)
        singer = play(["furina E C W9999"])
        self.assertFalse(hits(singer, "Gentilhomme Usher"))
        self.assertEqual(singer.by_name["furina"].arkhe, "pneuma")

    def test_in_pneuma_her_skill_deals_no_damage(self):
        self.assertEqual({h["ability"] for h in play(["furina C E W9999"]).log}, {"Charged"})

    def test_a_particle_every_two_and_a_half_seconds_at_most(self):
        sim = play(["furina E Q", "yelan W9999"], seconds=33)
        flat, particles = sim.by_name["furina"].energy_since_burst
        self.assertEqual(flat, 0)
        self.assertTrue(8 <= round(particles / (3 * 0.8)) <= 11)


class SalonHP(unittest.TestCase):
    def usher(self, *shares):
        """Damage in % of Max HP of the first Usher hit, and everyone's HP after each member attacked once."""
        sim = prepare(["furina E W9999", "yelan W1", "jean W1"], seconds=2.9)
        for character, share in zip(sim.characters, shares):
            character.hp_share = share
        sim.run()
        return hits(sim, "Gentilhomme Usher")[0]["talent %"], [c.hp_share for c in sim.characters]

    def test_each_character_above_half_hp_adds_ten_percent(self):
        base = 10.728                                  # talent level 10
        self.assertAlmostEqual(self.usher(0.5, 0.5, 0.5)[0], base, places=1)
        self.assertAlmostEqual(self.usher(0.5, 0.9, 0.5)[0], base * 1.1, places=1)
        self.assertAlmostEqual(self.usher(1, 1, 1)[0], base * 1.3, places=1)

    def test_they_take_hp_only_above_half(self):
        _, left = self.usher(1, 0.5, 0.8)
        for share, expected in zip(left, (1 - 0.076, 0.5, 0.8 - 0.076)):      # 2.4% + 1.6% + 3.6%
            self.assertAlmostEqual(share, expected)

    def test_nobody_is_drained_in_the_middle_of_a_burst(self):
        sim = play(["furina E Q W9999"], seconds=2.5)
        self.assertEqual(sim.by_name["furina"].hp_share, 1)
        self.assertAlmostEqual(hits(sim, "Gentilhomme Usher")[0]["talent %"], 10.728 * 1.1, places=1)


class Fanfare(unittest.TestCase):
    def ready(self, cons=0):
        """Furina used her burst and nothing else changes anyone's HP."""
        sim = prepare(["furina Q W9999", "yelan W1"], seconds=2, cons={"furina": cons})
        sim.run()
        return sim, sim.by_name["furina"], sim.by_name["yelan"]

    def wait(self, sim, frames):
        for _ in range(frames):
            sim._tick()

    def test_a_point_for_each_percent_of_max_hp(self):
        sim, furina, yelan = self.ready()
        yelan.lose_hp(0.30 * yelan.hp)
        self.assertEqual(furina.fanfare, 0)
        self.wait(sim, 6)
        self.assertAlmostEqual(furina.fanfare, 30)
        yelan._change_hp(0.20 * yelan.total("hp"))
        self.wait(sim, 40)
        self.assertAlmostEqual(furina.fanfare, 50)

    def test_damage_and_healing_bonus(self):
        sim, furina, yelan = self.ready()
        furina.fanfare = 100
        self.assertAlmostEqual(yelan.buffs["Fanfare"].stats()["dmg%"], 0.25)       # 0.25% a point
        self.assertAlmostEqual(yelan.stat("healing received%"), 0.10)
        furina.fanfare = 9999
        self.assertAlmostEqual(yelan.buffs["Fanfare"].stats()["dmg%"], 0.75)
        self.wait(sim, 1092)
        self.assertIsNone(yelan.buffs["Fanfare"].stats())
        self.assertEqual(yelan.stat("healing received%"), 0)

    def test_limit(self):
        for cons, limit in ((0, 300), (1, 400), (2, 800)):
            sim, furina, yelan = self.ready(cons)
            for _ in range(20):
                yelan.lose_hp(0.5 * yelan.hp)
                yelan._change_hp(yelan.total("hp"))
            self.wait(sim, 6)
            self.assertEqual(furina.fanfare, limit)

    def test_c1_and_c2(self):
        sim, furina, yelan = self.ready(1)
        self.assertEqual(furina.fanfare, 150)
        sim, furina, yelan = self.ready(2)
        yelan.lose_hp(0.10 * yelan.hp)
        self.wait(sim, 6)
        self.assertAlmostEqual(furina.fanfare, 150 + 35)
        before = furina.stat("hp%"), yelan.stat("hp%")
        furina.fanfare = 500
        self.assertAlmostEqual(furina.stat("hp%"), before[0] + 0.35)
        self.assertEqual(yelan.stat("hp%"), before[1])


class Healing(unittest.TestCase):
    def test_jeans_burst_heals_everyone(self):
        sim = prepare(["jean Q W9999", "yelan W1"], seconds=1)
        for each in sim.characters:
            each.hp_share = 0.1
        heals = []
        sim.on("heal", lambda healer, target, amount, gained: heals.append((target.name, amount)))
        sim.run()
        expected = (4.5216 * sim.by_name["jean"].atk() + 3388.97) * 1.2215
        self.assertEqual([name for name, _ in heals], ["jean", "yelan"])
        self.assertAlmostEqual(heals[0][1], expected, delta=1)

    def test_endless_waltz_heals_twice_after_too_much_healing(self):
        sim = prepare(["jean W9999", "furina W1"], seconds=6)
        jean, furina = sim.by_name["jean"], sim.by_name["furina"]
        furina.hp_share = 0.5
        jean.heal(jean, 1000)
        sim.run()
        self.assertAlmostEqual(furina.hp_share, 0.54)

    def test_the_singer_heals_the_active_character(self):
        sim = prepare(["furina E C W9999"], seconds=4)
        furina = sim.by_name["furina"]
        furina.hp_share = 0.3
        sim.run()
        gained = 0.0864 * furina.total("hp") + 1016.97
        self.assertAlmostEqual(furina.hp_share, 0.3 + gained / furina.total("hp"), places=4)


class Jean(unittest.TestCase):
    def test_burst_hits_as_it_starts_and_ends_and_gives_back_energy(self):
        sim = play(["jean Q W9999"], seconds=12)
        self.assertEqual([h["time"] for h in hits(sim, "Dandelion Field (edge)")], [0.683, 10.683])
        self.assertEqual(len(hits(sim, "Dandelion Breeze")), 1)
        self.assertAlmostEqual(sim.by_name["jean"].energy, 16)


class SplendorOfTranquilWaters(unittest.TestCase):
    def test_own_and_other_changes_of_hp(self):
        sim = prepare(["furina W9999", "yelan W1"], weapons={"furina": "splendoroftranquilwaters"})
        furina, yelan = sim.by_name["furina"], sim.by_name["yelan"]
        hp = furina.stat("hp%")
        for stacks in (1, 2, 2):
            yelan.lose_hp(100)
            self.assertAlmostEqual(furina.stat("hp%"), hp + 0.14 * stacks)
            sim.now += 12
        for stacks in (1, 2, 3, 3):
            furina.lose_hp(100)
            self.assertAlmostEqual(furina.buffs["Dawn and Dusk by the Lake"].stats["dmg%"], 0.08 * stacks)
            sim.now += 12


class FleuveCendreFerryman(unittest.TestCase):
    def test_skill_crit_and_energy_recharge(self):
        sim = play(["jean E W9999"], seconds=3, weapons={"jean": "fleuvecendreferryman"})
        jean = sim.by_name["jean"]
        self.assertAlmostEqual(hits(sim, "Gale Blade")[0]["CRIT rate %"], 5 + 8)
        self.assertAlmostEqual(jean.stat("er"), jean.base_stats["er"] + 0.16)


if __name__ == "__main__":
    unittest.main()
