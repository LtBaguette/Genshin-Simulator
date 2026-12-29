"""Mona (Hydro, catalyst), up to C3.

Her burst traps the enemy in a bubble. The first damage pops it and leaves Omen, which makes the
enemy take more damage. With a second Hexerei character, her attacks make Omen last longer and
collect Astral Glow, which strengthens the next Vaporize of someone else.
"""
from ..engine import Action, Character, FOREVER, Hit

NORMAL_HITS = [11, 14, 25, 27]
NORMAL_NEXT = [{"N": 18, "C": 29}, {"N": 23, "C": 30}, {"N": 39, "C": 54}, {"N": 67, "C": 67}]
NORMAL_LENGTHS = [29, 30, 54, 67]
BUBBLE_HIT = 107
C1_REACTIONS = {"vaporize%": 0.15, "electro-charged%": 0.15, "lunar-charged%": 0.15,
                "lunar-crystallize%": 0.15}


class Mona(Character):
    name, element, weapon_type = "mona", "hydro", "catalyst"
    energy_cost, normal_hits = 60, 4
    implemented_constellations = 3
    skill_constellation, burst_constellation = 5, 3
    hexerei = True
    notes = "The phantom from dashing for 2 s and C1's longer Freeze are not included."

    def start(self):
        self.glow, self.glow_run = 0, 0
        self.omen_refreshes = 0
        self.bubble = 0
        omen_bonus = {"dmg%": self.talent("burst", 10)}
        for each in self.sim.characters:
            each.buff("Omen", FOREVER, omen_bonus, applies=lambda hit: self.foretold)
            if each is not self:
                each.buff("Astral Glow", FOREVER, lambda: {"vaporize%": 0.05 * self.glow})
        self.buff("Waterborne Destiny", FOREVER,
                  lambda: {"hydro%": 0.20 * self.stat("er", conversions=False)}, converted=True)
        self.sim.on("damage", self._on_damage)

    # --- bubble and Omen ---------------------------------------------------------------

    def _on_enemy(self, status):
        return self.sim.enemy.statuses.get(status, 0) > self.sim.now

    @property
    def foretold(self):
        """The bubble already counts, so the hit that pops it is stronger too."""
        return self._on_enemy("bubble") or self._on_enemy("omen")

    def _on_damage(self, hit):
        own_attack = hit.owner is self and hit.tag in ("normal", "charge")
        if own_attack:
            self._extend_omen()
        if self._on_enemy("bubble"):
            self._pop()
        if self.constellation >= 1 and self._on_enemy("omen"):
            self.sim.after(1, lambda: self._submersion(hit.owner))
        if own_attack and self.sim.hexerei_active:
            self._gain_glow()
        elif hit.owner is not self and "vaporize" in hit.reactions:
            self.glow = 0
        if hit.owner is self and hit.tag == "normal" and self.constellation >= 2:
            self._lunar_chain()

    def _extend_omen(self):
        """Hexerei: 2 s longer, up to four times for each Omen."""
        if (self.sim.hexerei_active and self._on_enemy("omen") and self.omen_refreshes
                and self.sim.enemy.once_every("omen wait", 30)):
            self.omen_refreshes -= 1
            self.sim.enemy.statuses["omen"] += 2 * 60

    def _pop(self):
        enemy = self.sim.enemy
        enemy.statuses.pop("bubble")
        enemy.statuses["omen"] = self.sim.now + self.talent("burst", 4) * 60
        self.omen_refreshes = 4
        self.sim.hit(Hit(self, "Illusory Bubble", "hydro", self.talent("burst", 2), tag="burst",
                         gauge=2, icd="burst"), 1)

    def _submersion(self, character):
        """C1: stronger Hydro reactions, more so while their owner is off the field."""
        def share(stats):
            boost = 1.6 if self.sim.active is not character else 1.0
            return {name: value * boost for name, value in stats.items()}
        character.buff("Submersion", 8 * 60, lambda: share(C1_REACTIONS))
        character.buff("Submersion (Swirl)", 8 * 60, lambda: share({"swirl%": 0.15}),
                       applies=lambda hit: hit.element == "hydro")

    def _gain_glow(self):
        if self.once_every("glow wait", 6, hitlag=False):
            self.glow = min(3, self.glow + 1)
            self.glow_run += 1
            this = self.glow_run
            self.after(8 * 60, lambda: this == self.glow_run and self._lose_glow())

    def _lose_glow(self):
        self.glow = 0

    # --- attacks -----------------------------------------------------------------------

    def attack(self):
        index = self.next_combo_hit()
        self.sim.hit(Hit(self, f"Normal {index + 1}", "hydro", self.talent("normal", index + 1),
                         tag="normal", gauge=1, icd="normal"), NORMAL_HITS[index])
        cancels = {**NORMAL_NEXT[index], "*": NORMAL_HITS[index]}
        return Action("N", self.sped_up(cancels), NORMAL_HITS[index], NORMAL_LENGTHS[index])

    def charge(self):
        skipped = 0 if self.sim.state in ("idle", "swap") else 14
        self._charged_hit(66 - skipped)
        cancels = {"C": 105, "E": 92, "Q": 68, "D": 72, "swap": 54, "*": 113}
        return Action("C", {k: v - skipped for k, v in cancels.items()}, 54 - skipped, 113 - skipped)

    def _charged_hit(self, frame):
        def share_em(hit):
            if self.constellation >= 2:
                for each in self.sim.characters:
                    each.buff("Lunar Chain", 12 * 60, {"em": 80})
        self.sim.hit(Hit(self, "Charged", "hydro", self.talent("normal", 5), tag="charge", gauge=1,
                         on_damage=(share_em,)), frame)

    def _lunar_chain(self):
        """C2: a free Charged Attack, by chance or for certain right after her burst."""
        if self.has_status("Lunar Chain wait"):
            return
        if self.has_status("sure Lunar Chain") or self.sim.rng.random() < 0.20:
            self.statuses.pop("sure Lunar Chain", None)
            self.set_status("Lunar Chain wait", 5 * 60)
            self._charged_hit(53)

    def _cool_down_dash(self):
        """Illusory Torrent has no cooldown."""

    def dash(self):
        super().dash()
        self.sim.hit(Hit(self, "Illusory Torrent (applies Hydro)", "hydro", gauge=1, icd="dash"), 20)
        return Action("D", {"C": 36, "E": 35, "Q": 21, "D": 30, "swap": 34, "*": 42}, 21, 42)

    # --- skill and burst ---------------------------------------------------------------

    def skill(self, later=0, first_tick=86, last_tick=300):
        stats = self.snapshot()
        for frame in range(first_tick, last_tick, 59):
            self.sim.hit(Hit(self, "Mirror Reflection of Doom", "hydro", self.talent("skill", 1),
                             tag="skill", gauge=1, icd="skill", stats=stats), frame)
        self.sim.hit(Hit(self, "Mirror Reflection of Doom (explosion)", "hydro",
                         self.talent("skill", 2), tag="skill", gauge=1,
                         on_damage=(self._drop_particles,)), first_tick + 243)
        self.sim.after(24, lambda: self.skill_cd.use(self.sim.now, 12 * 60))
        cancels = {"C": 46, "Q": 28, "D": 36, "swap": 43, "*": 50}
        return Action("E", {k: v + later for k, v in cancels.items()}, 28 + later, 50 + later)

    def hold_skill(self):
        return self.skill(later=30, first_tick=101)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 60, hitlag=False):
            self.sim.particles(3 + (self.sim.rng.random() < 0.33), "hydro")

    def burst(self):
        def trap(hit):
            self.sim.enemy.statuses["bubble"] = self.sim.now + 481
            self.bubble += 1
            this = self.bubble
            self.sim.after(480, lambda: this == self.bubble and self._on_enemy("bubble") and self._pop())
        self.sim.hit(Hit(self, "Illusory Bubble (applies Hydro)", "hydro", gauge=1, icd="burst",
                         on_damage=(trap,)), BUBBLE_HIT)
        if self.constellation >= 2:
            self.set_status("sure Lunar Chain", 5 * 60, hitlag=False)
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(5)
        return Action("Q", {"N": 121, "C": 118, "E": 115, "D": 115, "*": 127}, 115, 127)
