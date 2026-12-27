"""Durin (Pyro, sword), up to C1.

E opens a 6 s window. Then E again picks Confirmation of Purity (white: lowers RES, and at C1
adds damage for the team), or a Normal Attack picks Denial of Darkness (dark: more own damage).
The burst follows the last choice.
"""
from ..engine import Action, Character, FOREVER, Hit

NORMAL_HITS = [[(11, 0.02)], [(9, 0.03)], [(14, 0), (37, 0.03)], [(38, 0.05)]]
NORMAL_ROWS = [[1], [2], [3, 4], [5]]
NORMAL_CANCELS = [{"N": 19, "C": 21, "*": 11}, {"N": 14, "C": 21, "*": 9},
                  {"N": 48, "C": 43, "*": 37}, {"N": 66, "C": 66, "*": 38}]
NORMAL_LENGTHS = [29, 30, 55, 66]
DRAGON_FRAMES = 1230             # 20.5 s, from the first burst hit


class Durin(Character):
    name, element, weapon_type = "durin", "pyro", "sword"
    energy_cost, normal_hits = 70, 4
    implemented_constellations = 1
    first_attack_delay = 11
    skill_constellation, burst_constellation = 5, 3
    hexerei = True

    def start(self):
        self.form = None
        self.burst_number = 0
        self.fusion_stacks = 0
        self.enlightenment = {}      # C1 stacks left, by character name
        self.sim.on("swirl", self._light_manifest)
        if self.constellation >= 1:
            self.sim.on("hit", self._cycle_of_enlightenment)

    def dragon(self, form):
        return self.has_status(form + " dragon")

    def _light_manifest(self, hit, element):
        """White dragon: Pyro Swirl lowers Pyro and Anemo RES."""
        if element == "pyro" and self.dragon("white"):
            amount = 0.20 * (1.75 if self.sim.hexerei_active else 1)
            for lowered in ("pyro", "anemo"):
                self.sim.enemy.lower_res(f"Durin {lowered}", lowered, amount, 6 * 60)

    def _cycle_of_enlightenment(self, hit):
        owner = hit.owner
        if self.enlightenment.get(owner.name, 0) <= 0:
            return
        if self.dragon("white") and owner is not self:
            if owner is self.sim.active and hit.tag in ("normal", "charge", "plunge", "skill", "burst"):
                self.enlightenment[owner.name] -= 1
                hit.flat += 0.60 * self.atk()
        elif self.dragon("dark") and owner is self and hit.tag == "burst":
            self.enlightenment[owner.name] -= 2
            hit.flat += 1.50 * self.atk()

    # --- actions -----------------------------------------------------------------------

    def why_not_ready(self, kind):
        if kind == "E" and self.has_status("transmutation"):
            return None
        return super().why_not_ready(kind)

    def attack(self):
        if self.has_status("transmutation"):
            return self._denial_of_darkness()
        index = self.next_combo_hit()
        for (frame, hitlag), row in zip(NORMAL_HITS[index], NORMAL_ROWS[index]):
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", row),
                             tag="normal", gauge=1, icd="normal", hitlag=hitlag),
                         frame, own_clock=True)
        return Action("N", self.sped_up(NORMAL_CANCELS[index]), NORMAL_HITS[index][-1][0],
                      NORMAL_LENGTHS[index])

    def charge(self):
        self.sim.hit(Hit(self, "Charged", "physical", self.talent("normal", 6), tag="charge",
                         gauge=1, icd="normal"), 17)
        return Action("C", {"N": 53, "E": 52, "Q": 52, "swap": 51, "*": 58}, 17, 58)

    def charge_stamina(self):
        return 20

    def skill(self):
        if self.has_status("transmutation"):
            return self._confirmation_of_purity()
        self.set_status("transmutation", 6 * 60)
        self.skill_cd.use(self.sim.now, 12 * 60)
        return Action("E", {"N": 16, "E": 15, "Q": 4, "swap": 13, "*": 49}, 4, 49)

    def _transmute(self, form):
        self.statuses.pop("transmutation")
        self.form = form
        self.set_status("form", 30 * 60)
        if self.once_every("transmutation energy wait", 6 * 60):
            self.gain_energy(self.talent("skill", 5))

    def _confirmation_of_purity(self):
        self.sim.hit(Hit(self, "Confirmation of Purity", "pyro", self.talent("skill", 1),
                         tag="skill", gauge=1, icd="skill", on_damage=(self._drop_particles,)),
                     35, own_clock=True)
        self._transmute("white")
        return Action("E", {"N": 62, "E": 53, "Q": 50, "swap": 48, "*": 83}, 46, 83)

    def _denial_of_darkness(self):
        for frame, row in ((32, 2), (37, 3), (42, 4)):
            self.sim.hit(Hit(self, "Denial of Darkness", "pyro", self.talent("skill", row),
                             tag="skill", gauge=1, icd="skill", icd_group="durin dark skill",
                             on_damage=(self._drop_particles,)), frame, own_clock=True)
        self._transmute("dark")
        return Action("N", {"N": 64, "E": 48, "Q": 45, "swap": 43, "*": 67}, 41, 67)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 18):
            self.sim.particles(4, "pyro")

    def burst(self):
        dark = self.form == "dark" and self.has_status("form")
        form, other = ("dark", "white") if dark else ("white", "dark")
        self.statuses.pop(other + " dragon", None)
        self.burst_number += 1
        number = self.burst_number

        for frame, row in zip((97, 121, 154), (4, 5, 6) if dark else (1, 2, 3)):
            self.sim.hit(Hit(self, "Burst (dark)" if dark else "Burst (white)", "pyro",
                             self.talent("burst", row), tag="burst", gauge=1, icd="burst"), frame)

        def dragon_attack():
            if number != self.burst_number:
                return                   # a newer burst replaced this dragon
            fusion = 1.0
            if self.fusion_stacks > 0 and self.dragon(form):
                self.fusion_stacks -= 1
                fusion += min(self.atk() / 100 * 0.03, 0.75)
            self.sim.hit(Hit(self, f"Dragon ({form})", "pyro",
                             self.talent("burst", 8 if dark else 7) * fusion, tag="burst", gauge=1,
                             icd=f"{form} dragon", icd_group=f"durin {form} dragon",
                             stats=self.snapshot()), 9 if dark else 0)

        first, interval, count = (249, 73.6, 16) if dark else (214, 58.8, 20)
        for tick in range(count):
            self.sim.after(-int(-(first - interval + interval * tick) // 1), dragon_attack)

        def dragon_arrives():
            self.set_status(form + " dragon", DRAGON_FRAMES, hitlag=False)
            self.fusion_stacks = 10
            if self.constellation >= 1:
                self.enlightenment = {self.name: 20} if dark else {
                    c.name: 20 for c in self.sim.characters if c is not self}
        self.after(97, dragon_arrives)

        self.burst_cd.use(self.sim.now, 18 * 60)
        self.spend_energy(10)
        return Action("Q", {"N": 103, "E": 103, "swap": 102, "*": 104}, 102, 104)
