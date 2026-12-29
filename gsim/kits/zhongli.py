"""Zhongli (Geo, polearm), C0.

Tapping his Skill sets down a Stone Stele, which hits every 2 s. Holding it also gives a Jade Shield,
which lowers the RES of enemies nearby. His damage grows with Max HP.

In the 7.4 betas, Accord adds Empyrean Resonance: a Stele's hits also deal damage from his Max HP and
lower RES further. In beta 3 that is stronger, his Burst scales with other Liyue characters and leaves
a Stele, and Grand Accord raises the Max HP of Enlightened characters.
"""
from ..engine import Action, Character, FOREVER, Hit, LIYUE

NORMAL_HITS = [[11], [9], [8], [16], [11, 18, 23, 29], [29]]
NORMAL_NEXT = [18, 13, 19, 34, 27, 54]
NORMAL_LENGTHS = [30, 30, 28, 34, 31, 54]
ELEMENTS = ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro", "physical")
STELE_FRAMES = 31 * 60
RES_PER_1000_HP = {"7.4 beta 1": (0.0025, 0.10), "7.4 beta 3": (0.005, 0.175)}      # and the most it can be


class Zhongli(Character):
    name, element, weapon_type = "zhongli", "geo", "polearm"
    energy_cost, normal_hits = 40, 6
    implemented_constellations = 0
    first_attack_delay = 9
    accord_sides = ("yang", "yin")
    notes = ("The enemy always stays near him and his Stele, and nothing breaks his shield. In the 7.4 beta, "
             "Empyrean Resonance is counted as Skill damage that applies no Geo, which is a guess.")

    def start(self):
        self.stele, self.stele_until = 0, 0
        self.accord = self.enlightened and self.sim.accord
        if self.accord and self.sim.version == "7.4 beta 3":
            for each in self.sim.characters:
                if each.enlightened:
                    each.buff("Grand Accord (Zhongli)", FOREVER,
                              lambda: {"hp%": 0.25} if self.sim.grand_accord else None)

    def attack(self):
        index = self.next_combo_hit()
        for frame in NORMAL_HITS[index]:
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", index + 1),
                             tag="normal", gauge=1, icd="normal", flat=0.0139 * self.total("hp"),
                             hitlag=0 if index == 4 else 0.02, heavy_target=index != 4), frame, own_clock=True)
        length = NORMAL_LENGTHS[index]
        return Action("N", self.sped_up({"N": NORMAL_NEXT[index], "C": length, "*": NORMAL_HITS[index][0]}),
                      NORMAL_HITS[index][0], length)

    # --- Stone Stele -------------------------------------------------------------------

    def _skill_hit(self, name, row, gauge, stats=None):
        def landed(hit):
            if self.once_every("particle wait", 90) and self.sim.rng.random() < 0.5:
                self.sim.particles(1, "geo")
        self.sim.hit(Hit(self, name, "geo", self.talent("skill", row), tag="skill", gauge=gauge,
                         icd="skill", flat=0.019 * self.total("hp", stats), blunt=True, stats=stats,
                         on_damage=(landed,) if name != "Dominus Lapidis (hold)" else ()))

    def _set_stele(self):
        self._skill_hit("Stone Stele", 1, 2)
        self.stele += 1
        self.stele_until = self.sim.now + STELE_FRAMES
        run, stats = self.stele, self.snapshot()
        self.sim.after(120, lambda: self._resonate(run, stats))

    def _resonate(self, run, stats):
        if run != self.stele or self.sim.now >= self.stele_until:
            return
        self._skill_hit("Stone Stele (resonance)", 2, 1, dict(stats))
        if self.accord and self.once_every("empyrean wait", 108, hitlag=False):
            self.sim.hit(Hit(self, "Empyrean Resonance", "geo", 0.259, tag="skill", scaling="hp",
                             on_damage=(self._lower_res,)))
        self.sim.after(120, lambda: self._resonate(run, stats))

    def _lower_res(self, hit):
        share, most = RES_PER_1000_HP[self.sim.version]
        for element in ELEMENTS:
            self.sim.enemy.lower_res(f"Empyrean Resonance {element}", element,
                                     min(most, share * self.total("hp") / 1000), 6 * 60)

    # --- skill and burst ---------------------------------------------------------------

    def skill(self):
        self.sim.after(24, self._set_stele)
        self.sim.after(22, lambda: self.skill_cd.use(self.sim.now, 4 * 60))
        return Action("E", {"D": 23, "N": 37, "swap": 37, "*": 38}, 23, 38)

    def hold_skill(self):
        def shield():
            self._skill_hit("Dominus Lapidis (hold)", 4, 1)
            if self.sim.now >= self.stele_until:       # it doesn't replace a Stele
                self._set_stele()
            self.sim.shield(20 * 60, self)
            for element in ELEMENTS:
                self.sim.enemy.lower_res(f"Jade Shield {element}", element, 0.20, 20 * 60)
        self.sim.after(48, shield)
        self.sim.after(47, lambda: self.skill_cd.use(self.sim.now, 12 * 60))
        return Action("E", {"D": 55, "*": 96}, 55, 96)

    def burst(self):
        beta = self.accord and self.sim.version == "7.4 beta 3"

        def fall():
            share = 0.33
            if beta:
                others = sum(c.name in LIYUE for c in self.sim.characters) - 1
                share += {0: 0.0, 1: 0.49, 2: 0.59}.get(others, 0.69)
            self.sim.hit(Hit(self, "Planet Befall", "geo", self.talent("burst", 1), tag="burst", gauge=4,
                             flat=share * self.total("hp"), blunt=True))
            if beta:
                self._set_stele()
        self.sim.after(101, fall)
        self.burst_cd.use(self.sim.now, 12 * 60)
        self.spend_energy(7)
        return Action("Q", {"D": 123, "swap": 138, "*": 139}, 123, 139)
