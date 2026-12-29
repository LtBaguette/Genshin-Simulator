"""Lan Yan (Anemo, catalyst), C6.

Her Skill is two presses. The first dashes into the enemy, gives a shield and leaps back into the air.
A second press of the Skill or of Normal Attack, while she is in the air, throws the Feathermoon Rings.
If the enemy has Pyro, Hydro, Electro or Cryo on it when the dash hits, every ring hit gets a second hit
of that element. So what she swirls and absorbs depends on who acted right before her.
"""
from ..engine import Action, Character, Hit

NORMAL_HITS = [[11], [17, 37], [15, 21], [40]]
NORMAL_ROWS = [[1], [2, 3], [4, 5], [6]]
NORMAL_HITLAG = [[0.03], [0.03, 0], [0.03, 0], [0.06]]
NORMAL_CANCELS = [{"N": 20, "C": 21, "*": 11}, {"N": 46, "C": 30, "*": 30},
                  {"N": 53, "C": 37, "*": 21}, {"N": 63, "C": 50, "*": 40}]
NORMAL_LENGTHS = [30, 46, 53, 63]
DASH_HITS, SHIELD_AT = 7, 18
AIRBORNE = 66                                          # frames after the dash hits
RING_HITS, SECOND_RING_HITS = [38, 62, 85], [38, 64, 90]


class LanYan(Character):
    name, element, weapon_type = "lanyan", "anemo", "catalyst"
    energy_cost, normal_hits = 60, 4
    implemented_constellations = 6
    notes = ("Her shield counts as a shield, but its strength is not simulated, so C2 does nothing. Her dash always "
             "reaches the enemy, and absorbs only elements on the enemy, not those on herself, such as Pyro from "
             "Bennett's Burst. Holding her Skill only aims it, so it is not included.")

    def start(self):
        self.absorbed_element = None
        if self.constellation >= 6:
            self.skill_cd.charges = 2

    def _em_bonus(self, share):
        return share * self.total("em")

    def attack(self):
        index = self.next_combo_hit()
        for frame, row, hitlag in zip(NORMAL_HITS[index], NORMAL_ROWS[index], NORMAL_HITLAG[index]):
            self.sim.hit(Hit(self, f"Normal {index + 1}", "anemo", self.talent("normal", row), tag="normal",
                             gauge=1, icd="normal", hitlag=hitlag, heavy_target=index != 2), frame)
        cancels = NORMAL_CANCELS[index]
        return Action("N", self.sped_up(cancels), cancels["*"], NORMAL_LENGTHS[index])

    def charge(self):
        for frame in (42, 49, 56):
            self.sim.hit(Hit(self, "Charged", "anemo", self.talent("normal", 7), tag="charge", gauge=1,
                             icd="charge"), frame)
        return Action("C", {"N": 41, "E": 44, "Q": 44, "D": 59, "swap": 45, "*": 70}, 41, 70)

    # --- skill ---------------------------------------------------------------------------

    def acts_as(self, kind):
        return "E" if kind == "N" and self.has_status("airborne") else kind

    def why_not_ready(self, kind):
        if kind == "E" and self.has_status("airborne"):
            return None
        return super().why_not_ready(kind)

    def skill(self):
        if self.has_status("airborne"):
            return self._throw_rings()

        def reach():
            self.set_status("airborne", AIRBORNE)
            self.absorbed_element = next((e for e in ("pyro", "hydro", "electro", "cryo")
                                          if self.sim.enemy.affected_by(e)), None)
        self.sim.after(DASH_HITS, reach)
        self.sim.after(SHIELD_AT, lambda: self.sim.shield(12.5 * 60, self))
        self.sim.after(4, lambda: self.skill_cd.use(self.sim.now, 16 * 60))
        return Action("E", {"N": 33, "E": 33, "Q": 79, "D": 77, "J": 79, "*": 80}, 33, 80)

    def _throw_rings(self):
        self.statuses.pop("airborne")
        landed = []

        def drop_particles(hit):
            if not landed:
                landed.append(hit)
                self.sim.particles(3, "anemo")

        def land(element):
            for name, kind, share in (("Feathermoon Ring", "anemo", 1.0),
                                      ("Feathermoon Ring (absorbed)", element, 0.5)):
                if kind:
                    self.sim.hit(Hit(self, name, kind, share * self.talent("skill", 1), tag="skill", gauge=1,
                                     icd=name, flat=self._em_bonus(3.09), heavy_target=True,
                                     on_damage=(drop_particles,)))
        element = self.absorbed_element
        rings = [RING_HITS, SECOND_RING_HITS] if self.constellation >= 1 and element else [RING_HITS]
        for frames in rings:
            for frame in frames:
                self.sim.after(frame, lambda: land(element))
        return Action("E", {"N": 37, "Q": 39, "D": 38, "J": 39, "*": 41}, 37, 41)

    # --- burst ---------------------------------------------------------------------------

    def burst(self):
        for frame in (30, 46, 51):
            self.sim.after(frame, lambda: self.sim.hit(Hit(
                self, "Lustrous Moonrise", "anemo", self.talent("burst", 1), tag="burst", gauge=2, icd="burst",
                flat=self._em_bonus(7.74))))
        if self.constellation >= 4:
            for each in self.sim.characters:
                each.buff("Drakefalcon's Blood-Pearls (C4)", 12 * 60, {"em": 60})
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(4)
        return Action("Q", {"N": 75, "E": 75, "D": 72, "swap": 75, "*": 100}, 72, 100)
