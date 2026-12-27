"""Nicole (Pyro, catalyst), C0.

E raises the team's ATK based on hers. While her burst is up, the active character's hits summon
Arcane Projections that deal damage as that character. Shields are not simulated.
"""
from ..engine import Action, Character, Hit

NORMAL_HIT_FRAMES = [10, 8, 38]
NORMAL_CANCELS = [{"N": 18, "C": 19, "*": 10}, {"N": 22, "C": 17, "*": 8},
                  {"N": 52, "C": 52, "*": 38}]
NORMAL_LENGTHS = [26, 34, 67]
KENOSIS, THEOSIS = "Grace of Kenosis", "Guidance of Theosis"


class Nicole(Character):
    name, element, weapon_type = "nicole", "pyro", "catalyst"
    energy_cost, normal_hits = 60, 3
    implemented_constellations = 0
    first_attack_delay = 8
    hexerei = True

    def start(self):
        self.projections = 0
        self.observing = 0
        self.sim.on("swap", self._observe)
        self.sim.on("hit", self._philokalia)
        self.sim.on("hit", self._arcane_projection)

    # --- passives ----------------------------------------------------------------------

    def _observe(self, previous, current):
        """The active character's ATK bonus grows: at once for Hexerei, else after 3 s."""
        if previous is not self:
            previous.buffs.pop(THEOSIS, None)
        self.observing += 1
        number = self.observing
        if current is self:
            return

        def upgrade():
            if number == self.observing:
                self._upgrade(current)
        self.after(0 if current.hexerei else 180, upgrade)

    def _philokalia(self, hit):
        if hit.owner is self.sim.active and hit.element != "physical":
            self._upgrade(self, at_most=8 * 60)

    def _upgrade(self, character, at_most=float("inf")):
        if character.has_buff(KENOSIS):
            left = character.buffs[KENOSIS].until - self.sim.now
            character.buff(THEOSIS, min(left, at_most), {"atk": 300}, hitlag=False)

    def _arcane_projection(self, hit):
        owner = hit.owner
        if (owner is not self.sim.active or self.projections >= 4
                or not self.has_status("contemplation") or not self.once_every("projection wait", 180)):
            return
        self.projections += 1

        def strike():
            hexerei = owner.hexerei and self.sim.hexerei_active
            self.sim.hit(Hit(owner, "Arcane Projection (Nicole)", owner.element,
                             self.talent("burst", 2), flat=3.0 * self.atk() if hexerei else 0.0))
        self.sim.after(30, strike)

    # --- actions -----------------------------------------------------------------------

    def attack(self):
        previous = self.sim.state
        windup = 7 if previous == "N" and self.combo == 0 else 3 if previous == "C" else 0
        index = self.next_combo_hit()
        frame = NORMAL_HIT_FRAMES[index] + windup
        self.sim.hit(Hit(self, f"Normal {index + 1}", "pyro", self.talent("normal", index + 1),
                         tag="normal", gauge=1, icd="normal"), frame)
        return Action("N", self.sped_up(NORMAL_CANCELS[index], windup), frame,
                      NORMAL_LENGTHS[index] + windup)

    def skill(self):
        self.sim.hit(Hit(self, "Uncreated Light", "pyro", self.talent("skill", 1), tag="skill",
                         gauge=1, on_damage=(self._drop_particles,)), 9)
        for each in self.sim.characters:
            each.buffs.pop(KENOSIS, None)
            each.buffs.pop(THEOSIS, None)

        def bestow():
            bonus = min(self.atk(conversions=False) * self.talent("skill", 5), self.talent("skill", 6))
            for each in self.sim.characters:
                each.buff(KENOSIS, 20 * 60, {"atk": bonus}, converted=True, hitlag=False)
        self.after(8, bestow)
        self.skill_cd.use(self.sim.now, 16 * 60)
        return Action("E", {"N": 40, "C": 40, "E": 33, "Q": 32, "swap": 31, "*": 42}, 31, 42)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 30):
            self.sim.particles(5, "pyro")

    def burst(self):
        self.statuses.pop("contemplation", None)
        self.sim.hit(Hit(self, "Burst", "pyro", self.talent("burst", 1), tag="burst", gauge=1), 108)

        def contemplate():
            self.projections = 0
            self.set_status("contemplation", 20 * 60)
        self.after(109, contemplate)
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(12)
        return Action("Q", {"N": 117, "C": 120, "E": 116, "swap": 113, "*": 128}, 113, 128)
