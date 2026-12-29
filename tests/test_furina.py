"""Furina, Jean and the sword Furina often uses."""
import tempfile
import unittest
from pathlib import Path

from gsim.build import load_team
from gsim.engine import Sim

WEAPONS = {"furina": "favoniussword", "jean": "favoniussword", "hutao": "whitetassel",
           "yelan": "favoniuswarbow"}


def play(rotation, seconds=10, weapons=None):
    names = dict.fromkeys(line.split()[0] for line in rotation)
    text = f"rotation = {rotation}\n[fight]\nduration = {seconds}\nclear_particles_every = []\n"
    for name in names:
        weapon = (weapons or {}).get(name, WEAPONS[name])
        text += f'[characters.{name}]\nconstellation = 0\nweapon = {{ name = "{weapon}" }}\n'
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "team.toml")
        path.write_text(text)
        return Sim(load_team(path, custom=folder), log=True).run()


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


class Jean(unittest.TestCase):
    def test_burst_hits_as_it_starts_and_ends_and_gives_back_energy(self):
        sim = play(["jean Q W9999"], seconds=12)
        self.assertEqual([h["time"] for h in hits(sim, "Dandelion Field (edge)")], [0.683, 10.683])
        self.assertEqual(len(hits(sim, "Dandelion Breeze")), 1)
        self.assertAlmostEqual(sim.by_name["jean"].energy, 16)


class FleuveCendreFerryman(unittest.TestCase):
    def test_skill_crit_and_energy_recharge(self):
        sim = play(["jean E W9999"], seconds=3, weapons={"jean": "fleuvecendreferryman"})
        jean = sim.by_name["jean"]
        self.assertAlmostEqual(hits(sim, "Gale Blade")[0]["CRIT rate %"], 5 + 8)
        self.assertAlmostEqual(jean.stat("er"), jean.base_stats["er"] + 0.16)


if __name__ == "__main__":
    unittest.main()
