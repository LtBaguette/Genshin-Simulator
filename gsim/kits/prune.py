"""Prune (Anemo, catalyst), up to C6.

If her E Swirls, E again within about 6 s kicks the hammer in the swirled element. Her burst's
bell attacks for the active character, and each Swirl from it calls another hammer. Hammer hits
give the rest of the team Tolling Rally.
"""
from ..engine import Action, Character, Hit, TALENT_TAGS

NORMAL_HIT_FRAMES = [19, 24, 42]
NORMAL_CANCELS = [{"N": 23, "C": 47, "*": 19}, {"N": 49, "C": 50, "*": 24},
                  {"N": 63, "C": 84, "*": 42}]
NORMAL_LENGTHS = [47, 54, 84]


class Prune(Character):
    name, element, weapon_type = "prune", "anemo", "catalyst"
    energy_cost, normal_hits = 70, 3
    implemented_constellations = 6
    first_attack_delay = 9
    skill_constellation, burst_constellation = 5, 3
    hexerei = True

    def start(self):
        self.hammer_element = None
        self.burst_number = 0
        self.hunt_bonus = 0.0        # C2 ATK%
        self.rally_bonus = 0.0
        self.rally_check = 0
        self.sim.on("swirl", self._on_swirl)

    # --- passives and constellations ---------------------------------------------------

    def _on_swirl(self, hit, element):
        owner = hit.owner
        if owner is self and hit.name == "Hexhunter Chime":
            self.hammer_element = element
            self.set_status("hammer ready", 364)
        if owner is self and hit.name == "Witchlure Bell" and self.once_every(
                "bell hammer wait", 72, hitlag=False):
            self.sim.hit(self._hammer("Oathhammer (bell)", element, 1.5, "burst"), 45)

        if owner.has_buff("Tolling Rally"):
            if owner.hexerei and self.sim.hexerei_active:
                self.buff("Hexerei (own)", 5 * 60, {"atk%": 0.60})
                owner.buff("Hexerei (Prune)", 5 * 60, {"atk%": 0.30})
            if self.constellation >= 6:
                self.buff("Prune C6 (own)", 330, {"atk": 350})
                self.set_status("C6 window", 330)
                self.rally_check += 1
                self._share_c6(self.rally_check)

    def _share_c6(self, check):
        """C6: 350 ATK for whoever is on the field with Tolling Rally, checked twice a second."""
        if check != self.rally_check:
            return
        window = self.has_status("C6 window")
        for each in self.sim.characters:
            if each is self:
                continue
            if window and each is self.sim.active and each.has_buff("Tolling Rally"):
                each.buff("Prune C6", float("inf"), {"atk": 350})
            else:
                each.buffs.pop("Prune C6", None)
        if window:
            self.sim.after(30, lambda: self._share_c6(check))

    def _hammer(self, name, element, multiplier, tag, **options):
        return Hit(self, name, element, multiplier, tag=tag, on_damage=(self._hammer_landed,),
                   **options)

    def _hammer_landed(self, hit):
        self.rally_bonus = min(max(self.atk(conversions=False) - 2000, 0) * 0.00025, 0.50)
        for each in self.sim.characters:
            if each is not self:
                each.buff("Tolling Rally", 5 * 60, lambda: {"dmg%": self.rally_bonus},
                          applies=lambda other: other.tag in TALENT_TAGS)
        if self.constellation >= 1 and self.once_every("C1 wait", 108, hitlag=False):
            self.gain_energy(2)
        self._extend_hunt(hit)
        if (self.constellation >= 4 and hit.name != "Hammer ricochet (C4)"
                and self.once_every("C4 wait", 6, hitlag=False)):
            self.sim.hit(self._hammer("Hammer ricochet (C4)", hit.element, 0.8, hit.tag,
                                      stats=hit.stats), 63)

    def _extend_hunt(self, hit):
        if self.constellation >= 2 and self.has_status("bell"):
            self.hunt_bonus = min(self.hunt_bonus + 0.05, 0.40)

    # --- actions -----------------------------------------------------------------------

    def why_not_ready(self, kind):
        if kind == "E" and self.has_status("hammer ready"):
            return None
        return super().why_not_ready(kind)

    def attack(self):
        index = self.next_combo_hit()
        frame = NORMAL_HIT_FRAMES[index]
        self.sim.hit(Hit(self, f"Normal {index + 1}", "anemo", self.talent("normal", index + 1),
                         tag="normal", gauge=1, icd="normal", hitlag=0.03, heavy_target=True), frame)
        return Action("N", self.sped_up(NORMAL_CANCELS[index]), frame, NORMAL_LENGTHS[index])

    def skill(self):
        if self.has_status("hammer ready"):
            return self._witch_tribution()
        self.sim.hit(Hit(self, "Hexhunter Chime", "anemo", self.talent("skill", 1), tag="skill",
                         gauge=1, hitlag=0.02, hitlag_factor=0.05,
                         on_damage=(self._drop_particles,)), 26)
        self.sim.after(25, lambda: self.skill_cd.use(self.sim.now, 15 * 60))
        cancels = {"N": 56, "E": 41, "Q": 28, "swap": 27, "*": 59}

        def cancel_frame(following):
            if following == "E" and self.has_status("hammer ready"):
                return 28
            return cancels.get(following, cancels["*"])
        return Action("E", cancel_frame, 27, 59)

    def _witch_tribution(self):
        self.sim.hit(self._hammer("Witch-tribution", self.hammer_element, self.talent("skill", 2),
                                  "skill", gauge=1, hitlag=0.05, heavy_target=True), 30)
        self.statuses.pop("hammer ready")
        return Action("E", {"N": 65, "C": 76, "E": 69, "Q": 67, "swap": 65, "*": 82}, 65, 82)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 18, hitlag=False):
            self.sim.particles(5, "anemo")

    def burst(self):
        self.sim.hit(Hit(self, "Burst", "anemo", self.talent("burst", 1), tag="burst", gauge=1), 34)
        self.burst_number += 1
        number = self.burst_number
        bell_time = 813 + (240 if self.constellation >= 6 else 0) - 57

        def bell_arrives():
            self.set_status("bell", bell_time, hitlag=False)
            if self.constellation >= 2:
                self.hunt_bonus = 0.10
                self.buff("Hunt the Witch (C2)", bell_time, lambda: {"atk%": self.hunt_bonus})
        self.after(57, bell_arrives)

        def bell_attack():
            if number != self.burst_number or not self.has_status("bell"):
                return
            self.sim.hit(Hit(self, "Witchlure Bell", "anemo", self.talent("burst", 2), tag="burst",
                             gauge=1, on_damage=(self._extend_hunt,)))
            self.sim.after(117, bell_attack)
        self.sim.after(137, bell_attack)

        self.burst_cd.use(self.sim.now, 18 * 60)
        self.spend_energy(18)
        return Action("Q", {"N": 73, "E": 72, "swap": 71, "*": 82}, 71, 82)
