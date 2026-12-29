"""Xianyun (Anemo, catalyst), up to C6.

Each Skill press is a leap, up to three before she has to land. A Plunging Attack after that ("E PH", or
PL, which is the same here) becomes a Driftcloud Wave, which is stronger after more leaps and raises the
CRIT Rate of everyone's plunges.

Her Burst calls Starwicker with 8 stacks of Adeptal Assistance. While it has stacks, the active
character jumps higher, and each time they land a plunge it uses one up to attack too and adds damage
from her ATK to the plunge.

In the 7.4 betas, which are the same for her, Storm Pinion also raises CRIT DMG. Accord makes
Starwicker last longer, and with Grand Accord it lowers the RES to the active character's element.
"""
from ..engine import Action, Character, FOREVER, Hit, PLUNGES

NORMAL_HITS = [12, 14, 34, 38]
NORMAL_NEXT = [{"N": 17, "C": 17}, {"N": 24, "C": 23}, {"N": 40, "C": 40}, {"N": 93, "C": 91}]
PROJECTILE_FLIGHT = 10
CHARGE_WINDUP = 14                          # skipped after a Normal Attack

# For one, two and three leaps.
LEAP_NEXT = [{"PL": 14, "PH": 14, "E": 14, "swap": 36, "D": 39, "Q": 40, "J": 41, "N": 221, "*": 244},
             {"PL": 15, "PH": 15, "E": 15, "swap": 59, "D": 60, "Q": 60, "J": 60, "*": 243},
             {"PL": 18, "PH": 18, "E": 128, "swap": 126, "D": 130, "Q": 126, "J": 129, "*": 178}]
LEAP_STATE = [220, 238, 179]                # how long after a leap she can still use the wave
WAVE_HITS = [35, 40, 46]
WAVE_NEXT = [{"swap": 49, "D": 51, "Q": 54, "E": 56, "J": 56, "C": 49, "N": 57, "*": 65},
             {"swap": 53, "D": 55, "Q": 61, "E": 55, "J": 62, "C": 54, "N": 60, "*": 70},
             {"swap": 62, "D": 63, "Q": 67, "E": 64, "J": 68, "C": 60, "N": 66, "*": 76}]
WAVE_CRIT_DMG = [0.15, 0.35, 0.70]          # C6


class Xianyun(Character):
    name, element, weapon_type = "xianyun", "anemo", "catalyst"
    energy_cost, normal_hits = 70, 4
    implemented_constellations = 6
    skill_constellation, burst_constellation = 5, 3
    first_attack_delay = first_throw_delay = 10
    accord_sides = ("yin",)
    notes = ("Her healing is not simulated, so C4 does nothing in the live game, and Hu Tao stays below half "
             "HP more often than in the game, which makes her too strong. Xianyun's own plunges are included "
             "only after her Skill.")

    def start(self):
        self.accord = self.enlightened and self.sim.accord
        self.skill_cd.charges = 2 if self.constellation >= 1 else 1
        self.leaps, self.leap, self.free_leaps = 0, 0, False
        self.assistance, self.starwicker_until, self.recovered = 0, 0, 0
        self.free_skills = 0
        self.shockwaves = {}                           # character -> frames of their last plunges
        for each in self.sim.characters:
            each.buff("Storm Pinion", FOREVER, lambda c=each: self._storm_pinion(c),
                      applies=lambda hit: hit.tag == "plunge")
        self.sim.on("hit", self._assist)

    # --- attacks -----------------------------------------------------------------------

    def attack(self):
        index = self.next_combo_hit()
        frame = NORMAL_HITS[index]
        self.sim.hit(Hit(self, f"Normal {index + 1}", "anemo", self.talent("normal", index + 1),
                         tag="normal", gauge=1, icd="normal"), frame + PROJECTILE_FLIGHT)
        cancels = {**NORMAL_NEXT[index], "*": frame}
        return Action("N", self.sped_up(cancels), frame, max(cancels.values()))

    def charge(self):
        skipped = CHARGE_WINDUP if self.sim.state == "N" else 0
        self.sim.hit(Hit(self, "Charged", "anemo", self.talent("normal", 5), tag="charge", gauge=1),
                     56 - skipped + PROJECTILE_FLIGHT)
        cancels = {"D": 56, "J": 56, "swap": 56, "C": 61, "Q": 61, "N": 62, "E": 62, "*": 73}
        return Action("C", {k: v - skipped for k, v in cancels.items()}, 56 - skipped, 73 - skipped)

    # --- skill -------------------------------------------------------------------------

    def why_not_ready(self, kind):
        if kind == "E":
            if 0 < self.leaps < 3 or self.free_skills > 0 and self.has_status("free skills"):
                return None
            if self.leaps and self.skill_cd.charges < 2 - self.free_leaps:   # these leaps still need one
                return "cooldown"
        if kind in PLUNGES and self.leaps:
            return None
        return super().why_not_ready(kind)

    def skill(self):
        if self.leaps == 3:
            self._cool_down(9)
        if self.leaps == 0:
            self.free_leaps = self.free_skills > 0 and self.has_status("free skills")
            self.free_skills -= self.free_leaps
            self.sim.hit(Hit(self, "Skyladder", "anemo", self.talent("skill", 1), tag="skill"), 3)
        if self.constellation >= 2:
            self.buff("Aloof From the World", 15 * 60, {"atk%": 0.20})
            if self.accord:
                for each in self.sim.characters:
                    if each is not self and each.enlightened:
                        each.buff("Aloof From the World", 15 * 60, {"atk%": 0.50})
        index = self.leaps
        self.leaps += 1
        self.leap += 1
        this = self.leap
        # Without a wave, the cooldown starts when she can no longer use one, and is shorter.
        self.after(LEAP_STATE[index], lambda: this == self.leap and self._cool_down(9))
        cancels = LEAP_NEXT[index]
        return Action("E", cancels, cancels["PH"], cancels["*"])

    def _cool_down(self, seconds):
        self.leaps = 0
        self.leap += 1
        if not self.free_leaps:
            self.skill_cd.use(self.sim.now, seconds * 60)

    def plunge(self, kind):
        """The Driftcloud Wave. Plunges after a jump are not included."""
        index, free = self.leaps - 1, self.free_leaps
        self._cool_down(12)

        def landed(hit):
            if not free:                               # none from the Skills C6 gives
                self.sim.particles(5, "anemo", self.particle_delay)
            self._gain_pinion()
            if self.enlightened and self.constellation >= 4 and self.recovered < 2 and self.has_starwicker:
                self.recovered += 1
                self._set_assistance(self.assistance + 1)
            if self.accord and self.constellation >= 6:
                self.sim.enemy.lower_def("They Call Her Cloud Retainer", 0.30, 16 * 60)
        extra = {"cd": WAVE_CRIT_DMG[index]} if self.constellation >= 6 else {}
        self.sim.hit(Hit(self, f"Driftcloud Wave ({index + 1})", "anemo", self.talent("skill", index + 2),
                         tag="plunge", gauge=1, extra=extra, on_damage=(landed,)), WAVE_HITS[index])
        return Action("P", WAVE_NEXT[index], min(WAVE_NEXT[index].values()), WAVE_NEXT[index]["*"])

    def _gain_pinion(self):
        double = self.enlightened and self.constellation >= 1 and self.once_every("pinion wait", 30)
        for each in self.sim.characters:
            for _ in range(2 if double else 1):        # a fifth stack replaces the oldest
                slot = min((f"Storm Pinion {i}" for i in range(4)),
                           key=lambda name: each.statuses.get(name, [0])[0])
                each.set_status(slot, 20 * 60)

    def _storm_pinion(self, character):
        stacks = sum(character.has_status(f"Storm Pinion {i}") for i in range(4))
        if not stacks:
            return None
        bonus = {"cr": 0.02 + 0.02 * stacks}
        if self.enlightened:
            bonus["cd"] = 0.24 + 0.04 * stacks
        return bonus

    # --- burst -------------------------------------------------------------------------

    @property
    def has_starwicker(self):
        return self.sim.now < self.starwicker_until

    def burst(self):
        self.sim.hit(Hit(self, "Stars Gather at Dusk", "anemo", self.talent("burst", 1), tag="burst",
                         gauge=1), 75)
        self.sim.after(75, self._call_starwicker)
        self.burst_cd.use(self.sim.now, 18 * 60)
        self.spend_energy(18)
        return Action("Q", {"swap": 99, "N": 101, "E": 101, "D": 101, "C": 102, "*": 103}, 99, 103)

    def _call_starwicker(self):
        self.recovered = 0
        self.starwicker_until = self.sim.now + (20 if self.accord else 16) * 60
        self._set_assistance(8)
        if self.constellation >= 6:
            self.free_skills = 8
            self.set_status("free skills", 16 * 60)

    def _set_assistance(self, stacks):
        """Everyone can jump high as long as there are stacks."""
        self.assistance = stacks
        for each in self.sim.characters:
            if stacks:
                each.set_status("high-jump", self.starwicker_until - self.sim.now, hitlag=False)
            else:
                each.statuses.pop("high-jump", None)

    def _assist(self, hit):
        """The active character lands a plunge. The hits on the way down apply no element."""
        if hit.tag != "plunge" or hit.gauge <= 0 or hit.owner is not self.sim.active:
            return
        if not self.has_starwicker or not self.assistance:
            return
        # One shockwave every 0.4 s for each character, or two for the 7.4 beta.
        recent = [t for t in self.shockwaves.get(hit.owner, ()) if self.sim.now - t < 24]
        if len(recent) >= (2 if self.enlightened else 1):
            return
        self.shockwaves[hit.owner] = recent + [self.sim.now]
        self._set_assistance(self.assistance - 1)
        share, most = (4, 18000) if self.constellation >= 2 else (2, 9000)
        hit.flat += min(share * self.atk(), most)
        self.sim.hit(Hit(self, "Starwicker", "anemo", self.talent("burst", 2), tag="burst", gauge=1,
                         icd="starwicker", on_damage=(self._lower_res,)), 5)

    def _lower_res(self, hit):
        if self.accord and self.sim.grand_accord:
            element = self.sim.active.element
            self.sim.enemy.lower_res(f"Nimbusrest {element}", element, 0.40, 270)
