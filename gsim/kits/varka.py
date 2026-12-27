"""Varka (Anemo, claymore), up to C2.

His skill opens Sturm und Drang (status "sturm"). In it, his attacks deal the converted element
and Anemo, and E becomes Four Winds' Ascension. A Charged Attack becomes Azure Devour while a
Four Winds' charge is available.
"""
from ..engine import Action, Character, Cooldown, FOREVER, Hit

CONVERSION_ORDER = ("pyro", "hydro", "electro", "cryo")

# For each Normal Attack: when each hit lands, and its hitlag in seconds.
NORMAL_HITS = [[(19, 0.03)], [(18, 0), (28, 0.06)], [(27, 0), (43, 0.06)],
               [(19, 0), (24, 0.09)], [(44, 0), (45, 0.10)]]
NORMAL_CANCELS = [{"N": 23, "C": 22, "*": 19}, {"N": 29, "C": 30, "*": 28},
                  {"N": 55, "C": 48, "*": 43}, {"N": 40, "C": 28, "*": 24},
                  {"N": 73, "C": 48, "*": 45}]
NORMAL_LENGTHS = [46, 46, 60, 47, 82]
# Talent rows for each hit, and whether that hit is the off-hand blade (Anemo while converted).
NORMAL_ROWS = [[1], [3, 2], [5, 4], [6, 7], [8, 9]]
STURM_ROWS = [[3], [5, 4], [7, 6], [8, 9], [10, 11]]
OFF_HAND = [[False], [True, False], [True, False], [False, True], [False, True]]


class Varka(Character):
    name, element, weapon_type = "varka", "anemo", "claymore"
    energy_cost, normal_hits = 60, 5
    implemented_constellations = 2
    first_attack_delay = 21
    hexerei = True

    def start(self):
        sim = self.sim
        elements = [c.element for c in sim.characters]
        self.converted = next((e for e in CONVERSION_ORDER if e in elements), None)
        self.four_winds = Cooldown(self, charges=2)
        self.cooldown_cuts = 0
        self.lyrical_libation = False
        self.oath_stacks = 0

        pairs = (elements.count("anemo") >= 2) + any(elements.count(e) >= 2 for e in CONVERSION_ORDER)
        self.sturm_multiplier = (1.0, 1.4, 2.2)[pairs]

        if self.converted:
            self.dawn_bonus = 0.0
            self.buff("Dawn Wind's March", FOREVER,
                      lambda: {"anemo%": self.dawn_bonus, self.converted + "%": self.dawn_bonus})
            self._refresh_dawn_bonus()

        self.buff("Azure Fang's Oath", FOREVER, self._oath_bonus,
                  applies=lambda hit: hit.special or hit.tag in ("normal", "charge"))
        sim.on("swirl", self._on_swirl)
        sim.on("swap", self._on_swap)

    def _refresh_dawn_bonus(self):
        self.dawn_bonus = min(self.atk(conversions=False) / 1000 * 0.10, 0.25)
        self.after(60, self._refresh_dawn_bonus)

    def _on_swap(self, old, new):
        if old is self:                                # Sturm und Drang ends when he leaves the field
            self.statuses.pop("sturm", None)

    def _on_swirl(self, hit, element):
        if hit.owner.once_every("Azure Fang's Oath wait", 60):
            self.oath_stacks = min(4, 1 + (self.oath_stacks if self.has_status("oath") else 0))
            self.set_status("oath", 8 * 60)

    def _oath_bonus(self):
        return {"dmg%": 0.075 * self.oath_stacks} if self.has_status("oath") else None

    # --- actions -----------------------------------------------------------------------

    def _windup(self, frames, unless):
        return 0 if self.sim.state in unless else frames

    @property
    def in_sturm(self):
        return self.has_status("sturm")

    def why_not_ready(self, kind):
        if kind == "E" and self.in_sturm and self.converted:
            return None if self.four_winds.ready(self.sim.now) else "cooldown"
        return super().why_not_ready(kind)

    def charge_stamina(self):
        return 0 if self.empowered_charge_ready() else 50

    def empowered_charge_ready(self):
        return self.in_sturm and self.converted and self.four_winds.ready(self.sim.now)

    def attack(self):
        sturm = self.in_sturm
        index = self.next_combo_hit()
        windup = self._windup(5, unless="NCEQ")
        rows = (STURM_ROWS if sturm else NORMAL_ROWS)[index]
        for (frame, hitlag), row, off_hand in zip(NORMAL_HITS[index], rows, OFF_HAND[index]):
            hit = Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", row) if not sturm
                      else self.talent("skill", row) * self.sturm_multiplier,
                      tag="normal", gauge=1, icd="normal", hitlag=hitlag,
                      heavy_target=hitlag > 0)
            if sturm:
                hit.name = f"Sturm Normal {index + 1}"
                hit.element = "anemo" if off_hand else self.converted or "physical"
                hit.icd = "sturm normal wind" if off_hand else "sturm normal element"
                hit.on_damage = (self._cut_four_winds_cooldown,)
            self.sim.hit(hit, frame + windup, own_clock=not sturm)
        return Action("N", self.sped_up(NORMAL_CANCELS[index], windup),
                      NORMAL_HITS[index][-1][0] + windup, NORMAL_LENGTHS[index] + windup)

    def _cut_four_winds_cooldown(self, hit):
        if self.cooldown_cuts < 15 and self.in_sturm:
            self.cooldown_cuts += 1
            self.four_winds.reduce(self.sim.now, 60 if self.sim.hexerei_active else 30)

    def charge(self):
        if self.empowered_charge_ready():
            return self._azure_devour()
        windup = self._windup(14, unless="NC")
        for row, off_hand, hitlag in ((0, False, 0), (1, True, 0.09)):
            if self.in_sturm:
                hit = Hit(self, "Sturm Charged", "anemo" if off_hand else self.converted or "physical",
                          self.talent("skill", 12 + row) * self.sturm_multiplier,
                          icd="sturm charged wind" if off_hand else "sturm charged element")
            else:
                hit = Hit(self, "Charged", "physical", self.talent("normal", 10 + row), icd="normal")
            hit.tag, hit.gauge, hit.hitlag, hit.heavy_target = "charge", 1, hitlag, hitlag > 0
            self.sim.hit(hit, 41)
        cancels = {"N": 58, "Q": 58, "E": 59, "swap": 49, "*": 67}
        return Action("C", {k: v + windup for k, v in cancels.items()}, 41 + windup, 67 + windup)

    def _azure_devour(self):
        windup = self._windup(14, unless="NC")
        boost = self._spend_libation()
        for frame in (40, 60):
            for row, off_hand, hitlag in ((16, False, 0), (17, True, 0.09)):
                self.sim.hit(Hit(
                    self, "Azure Devour", "anemo" if off_hand else self.converted,
                    self.talent("skill", row) * self.sturm_multiplier * boost, tag="charge",
                    gauge=1, icd="sturm charged wind" if off_hand else "sturm charged element",
                    hitlag=hitlag, heavy_target=hitlag > 0), frame)
        self.four_winds.use(self.sim.now, 11 * 60)
        self._c2_strike()
        cancels = {"N": 64, "C": 74, "E": 66, "Q": 65, "swap": 60, "*": 75}
        return Action("C", {k: v + windup for k, v in cancels.items()}, 60 + windup, 75 + windup)

    def skill(self):
        if self.in_sturm and self.converted:
            return self._four_winds_ascension()
        self.sim.hit(Hit(self, "Windbound Execution", "anemo", self.talent("skill", 1), tag="skill",
                         gauge=1, hitlag=0.09, heavy_target=True,
                         on_damage=(self._drop_particles,)), 40)
        self.after(39, self._enter_sturm)
        self.sim.after(39, lambda: self.skill_cd.use(self.sim.now, 16 * 60))
        return Action("E", {"N": 49, "C": 49, "Q": 44, "E": 44, "swap": 49, "*": 55}, 43, 55)

    def _enter_sturm(self):
        self.set_status("sturm", 12 * 60)
        if not self.converted:
            return
        self.cooldown_cuts = 0
        self.four_winds.restart(self.sim.now, 11 * 60)
        if self.constellation >= 1:
            self.lyrical_libation = True
            self.four_winds.finish_one(self.sim.now)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 18):
            self.sim.particles(6, "anemo")

    def _four_winds_ascension(self):
        boost = self._spend_libation()
        for frame, row, element, hitlag in ((34, 14, self.converted, 0.09), (43, 15, "anemo", 0)):
            self.sim.hit(Hit(self, "Four Winds' Ascension", element,
                             self.talent("skill", row) * self.sturm_multiplier * boost, tag="skill",
                             gauge=1, special=True, hitlag=hitlag, heavy_target=hitlag > 0), frame)
        self.after(39, lambda: self.four_winds.use(self.sim.now, 11 * 60))
        self._c2_strike()
        return Action("E", {"N": 55, "C": 64, "E": 56, "Q": 55, "*": 68}, 55, 68)

    def _spend_libation(self):
        """C1: the first special attack of each Sturm und Drang deals 200% damage."""
        boost = 2.0 if self.lyrical_libation else 1.0
        self.lyrical_libation = False
        return boost

    def _c2_strike(self):
        if self.constellation >= 2:
            self.sim.hit(Hit(self, "C2 strike", "anemo", 8.0), 10)

    def burst(self):
        for frame, row, element in ((112, 1, self.converted or "anemo"), (131, 2, "anemo")):
            self.sim.hit(Hit(self, "Northwind Avatar", element, self.talent("burst", row),
                             tag="burst", gauge=1), frame)
        if self.in_sturm:
            self.statuses["sturm"][0] += 138      # the burst animation doesn't use up Sturm time
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(4)
        return Action("Q", {"N": 137, "E": 138, "swap": 136, "*": 152}, 136, 152)
