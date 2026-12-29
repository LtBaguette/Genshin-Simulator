"""Yelan (Hydro, bow), C0.

After her burst, Exquisite Throw attacks along with the active character's Normal Attacks, once a
second, and gives them more and more DMG Bonus. Her damage grows with Max HP.

In the 7.4 betas, Accord also lets a throw use up her Breakthrough state for an extra barb. She
starts with Breakthrough. It comes back 4 s after she uses it, even in combat, and each Skill hit has
a 34% chance to bring it back sooner.
"""
from ..engine import Action, Character, FOREVER, Hit

ARROW_FLIGHT = 10
NORMAL_HITS = [[13], [13], [18], [15, 29]]
NORMAL_LENGTHS = [15, 21, 38, 67]


class Yelan(Character):
    name, element, weapon_type = "yelan", "hydro", "bow"
    energy_cost, normal_hits = 70, 4
    implemented_constellations = 0
    skill_constellation, burst_constellation = 5, 3
    first_attack_delay = 9
    accord_sides = ("yin",)
    notes = ("Her Skill is always tapped. Aimed Shots are not included. How often the extra barb of the "
             "7.4 beta applies Hydro is a guess, taken from her Breakthrough Barb.")

    def start(self):
        elements = len({c.element for c in self.sim.characters})
        self.buff("Turn Control", FOREVER, {"hp%": 0.30 if elements >= 4 else 0.06 * elements})
        self.throws = 0
        self.accord = self.enlightened and self.sim.accord
        self.breakthrough_at = 0                       # the frame it is back
        self.sim.on("action", self._on_action)

    def _on_action(self, character, kind):
        if kind == "N" and character is self:          # her own attacks call it a little later
            self.sim.after(6, self._attack_along)
        elif kind == "N" and character.combo == 0 and character.first_throw_delay:
            self.sim.after(character.first_throw_delay, self._attack_along)
        elif kind == "N":
            self._attack_along()

    def _attack_along(self):
        """Throw, and look again a second later in case the Normal Attacks go on."""
        if not self.has_status("dice") or not self.once_every("dice wait", 60):
            return
        self._throw()
        self.throws += 1
        this = self.throws
        self.after(60, lambda: this == self.throws and self.sim.state == "N" and self._attack_along())

    def _throw(self):
        stats = self.snapshot()
        for number in range(3):
            self.sim.hit(Hit(self, "Exquisite Throw", "hydro", self.talent("burst", 2), tag="burst",
                             gauge=1, icd="dice", icd_group="yelan dice", scaling="hp",
                             single=True, stats=stats), 20 + 6 * number)
        if self.accord and self.sim.now >= self.breakthrough_at:
            self.breakthrough_at = self.sim.now + 4 * 60
            if self.sim.grand_accord:
                stats = {**stats, "dmg%": stats.get("dmg%", 0.0) + 0.60}
            self.sim.hit(Hit(self, "Exquisite Breakthrough Barb", "hydro", 0.08, tag="burst",
                             gauge=1, icd="breakthrough", icd_group="yelan breakthrough",
                             scaling="hp", stats=stats), 20)

    def attack(self):
        index = self.next_combo_hit()
        for frame in NORMAL_HITS[index]:
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", index + 1),
                             tag="normal", gauge=1, single=True), frame + ARROW_FLIGHT)
        length, last = NORMAL_LENGTHS[index], NORMAL_HITS[index][-1]
        return Action("N", self.sped_up({"N": length, "C": length, "*": last}), last, length)

    def skill(self):
        def landed(hit):
            if self.once_every("particle wait", 18):
                self.sim.particles(4, "hydro")
            if self.accord and self.sim.rng.random() < 0.34:
                self.breakthrough_at = 0
            if self.has_status("dice"):
                self._throw()
        self.sim.hit(Hit(self, "Lingering Lifeline", "hydro", self.talent("skill", 1), tag="skill",
                         gauge=1, scaling="hp", on_damage=(landed,)), 36)
        self.sim.after(33, lambda: self.skill_cd.use(self.sim.now, 10 * 60))
        return Action("E", {"swap": 40, "N": 42, "C": 42, "*": 41}, 40, 42)

    def burst(self):
        self.sim.hit(Hit(self, "Depth-Clarion Dice", "hydro", self.talent("burst", 1), tag="burst",
                         gauge=2, scaling="hp", hitlag=0.05, hitlag_factor=0.05, spares_owner=True), 76)
        self.sim.after(76, self._start_dice)
        self.burst_cd.use(self.sim.now, 18 * 60)
        self.spend_energy(6)
        return Action("Q", {"swap": 90, "E": 92, "*": 93}, 90, 93)

    def _start_dice(self):
        self.set_status("dice", 15 * 60, hitlag=False)
        started = self.sim.now

        def bonus(character):
            share = 1.0 if character is self.sim.active else 0.6 if self.accord else 0.0
            return {"dmg%": share * min(0.50, 0.01 + 0.035 * ((self.sim.now - started) // 60))}
        for each in self.sim.characters:               # read when a hit lands, not when it is cast
            each.buff("Adapt With Ease", 15 * 60, lambda c=each: bonus(c),
                      applies=lambda hit: True, hitlag=False)
