"""Odette (Cryo, sword), up to C6. With her in the party, Superconduct becomes Stellar-Conduct and
Cryo Swirl becomes Stellar Swirl (see gsim/special.py).

E summons a Dance Double that attacks on its own. E again within 6 s ends in a Stellar hit and adds
Stellar damage to the Double's attacks. Which kind of Stellar damage depends on her Radiance.
"""
from ..engine import Action, Character, FOREVER, Hit, STELLAR_TAGS

NORMAL_HITS = [[(9, 1, 0.03)], [(9, 2, 0.03)], [(16, 3, 0), (31, 4, 0.03)], [(15, 5, 0.05)], [(15, 6, 0)]]
HEAVY = [True, True, False, False, True]           # the freeze is longer on targets that don't stagger
NORMAL_CANCELS = [{"N": 17, "C": 25, "D": 9, "swap": 9, "E": 9, "Q": 9, "*": 25},
                  {"N": 19, "C": 21, "D": 9, "swap": 9, "E": 9, "Q": 9, "*": 23},
                  {"N": 54, "C": 69, "D": 31, "swap": 31, "E": 31, "Q": 31, "*": 69},
                  {"N": 53, "C": 73, "D": 15, "swap": 15, "E": 15, "Q": 15, "*": 85},
                  {"N": 62, "D": 15, "swap": 15, "E": 15, "Q": 15, "*": 70}]
DANCE_TIME = 1262
STEP_FRAMES = {"Plume": 109, "Wing": 125}          # until the next step
# Skill talent rows: the plain hit, then Stellar-Conduct, then Stellar Swirl.
STEP_ROWS = {"Plume": (5, 6, 7), "Wing": (8, 9, 10)}


def is_stellar(hit):
    return hit.tag in STELLAR_TAGS


class Odette(Character):
    name, element, weapon_type = "odette", "cryo", "sword"
    energy_cost, normal_hits = 60, 5
    implemented_constellations = 6
    first_attack_delay = 12
    enables = ("stellar",)

    def start(self):
        self.dance_number = self.splendor_number = 0
        self.next_step = "Plume"
        self.own_splendor = self.shared_splendor = 0
        sim = self.sim
        for each in sim.characters:
            mine = each is self
            each.buff("Stellar Jubilee", FOREVER, applies=is_stellar,
                      stats=lambda: {"stellar base%": min(self.atk() / 100 * 0.007, 0.14)})
            each.buff("Marvelous Splendor", FOREVER, lambda mine=mine: self._splendor(mine),
                      applies=is_stellar)
            if self.constellation >= 2:
                each.buff("Marvelous Splendor ATK (C2)", FOREVER,
                          lambda mine=mine: {"atk%": 0.07 * self._stacks(mine)})
        if self.constellation >= 4:
            sim.on("damage", self._join_in)

    # --- passives and constellations ---------------------------------------------------------

    @property
    def dancing(self):
        return self.has_status("dance double")

    def _stacks(self, mine):
        if not self.dancing:
            return 0
        return self.own_splendor if mine else self.shared_splendor

    def _splendor(self, mine):
        stacks = self._stacks(mine)
        stats = {"stellar%": 0.15 * stacks}
        if self.constellation >= 6 and stacks:
            stats["stellar elevation"] = 0.45 if mine else 0.25
        return stats

    def _gain_splendor(self):
        self.most_splendor = 6 if self.constellation >= 1 else 4
        self.own_splendor, self.shared_splendor = self.most_splendor, 0
        self.splendor_number += 1
        self._share_splendor(self.splendor_number, 0)

    def _share_splendor(self, number, count):
        """While she is off the field, about once a second a stack moves to the rest of the team."""
        if (number != self.splendor_number or not self.dancing or not self.own_splendor
                or self.shared_splendor == self.most_splendor):
            return
        step = int(59.25 * (count + 1)) - int(59.25 * count)
        self.after(step, lambda: self._share_splendor(number, count + 1))
        if self.sim.active is self:
            return
        moved = min(2 if self.constellation >= 1 else 1, self.own_splendor)
        if self.constellation < 6:
            self.own_splendor -= moved
        self.shared_splendor = min(self.shared_splendor + moved, self.most_splendor)

    def _lower_res(self, number):
        """C2: while she is in a Radiance, lower Cryo RES and the other element's."""
        if number != self.dance_number or not self.dancing:
            return
        self.after(60, lambda: self._lower_res(number))
        other = {"stellar-conduct": "electro", "stellar-swirl": "anemo"}.get(self.radiance)
        if other:
            for element in ("cryo", other):
                self.sim.enemy.lower_res(f"Odette C2 {element}", element, 0.20, 2 * 60)

    def _join_in(self, hit):
        """C4: she adds a hit when anyone deals Stellar damage."""
        if is_stellar(hit) and self.once_every("C4 wait", 210):
            swirl = self.radiance == "stellar-swirl"
            self.sim.hit(self._stellar("Coordinated attack (C4)", 0.99 if swirl else 0.66, glimmer=False,
                                       hitlag=0.04), 5)

    def _stellar(self, name, multiplier, glimmer=True, **options):
        """A hit of Stellar damage. For every 100 ATK above 1,000 it deals 1.5% more, up to 30%."""
        if glimmer:
            multiplier *= 1 + min(max(self.atk() - 1000, 0) / 100 * 0.015, 0.30)
        kind = self.radiance or "stellar-conduct"
        return Hit(self, name, "cryo", multiplier, tag=kind, kind="direct", **options)

    def _row(self, rows):
        return rows[2] if self.radiance == "stellar-swirl" else rows[1]

    # --- the Dance Double --------------------------------------------------------------------

    def _summon(self, first_step, delay, new=True):
        self.dance_number += 1
        number = self.dance_number
        self.set_status("dance double", DANCE_TIME, hitlag=False)
        self.sim.after(delay, lambda: self._dance(number, first_step))
        if new:
            self._gain_splendor()
        if self.constellation >= 2:
            self._lower_res(number)

    def _dance(self, number, step):
        if number != self.dance_number or not self.dancing:
            return
        self.sim.hit(Hit(self, step, "cryo", self.talent("skill", STEP_ROWS[step][0]), tag="skill", gauge=1))
        self.next_step = "Wing" if step == "Plume" else "Plume"
        following = self.next_step
        self.sim.after(STEP_FRAMES[step], lambda: self._dance(number, following))
        if self.has_status("upgraded dance") and self.radiance:
            self.sim.hit(self._stellar(f"{step} (Stellar)", self.talent("skill", self._row(STEP_ROWS[step]))))

    # --- actions -----------------------------------------------------------------------------

    def why_not_ready(self, kind):
        if kind == "E" and self.dancing and self.has_status("coda window"):
            return "cooldown" if self.has_status("coda cooldown") else None
        return super().why_not_ready(kind)

    def attack(self):
        index = self.next_combo_hit()
        for frame, row, hitlag in NORMAL_HITS[index]:
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", row),
                             tag="normal", gauge=1, icd="normal", hitlag=hitlag,
                             heavy_target=HEAVY[index]), frame, own_clock=True)
        last = NORMAL_HITS[index][-1][0]
        cancels = self.sped_up(NORMAL_CANCELS[index])
        return Action("N", cancels, last, cancels["*"])

    def charge(self):
        self.sim.hit(Hit(self, "Charged", "physical", self.talent("normal", 7), tag="charge", gauge=1,
                         icd="normal"), 30)
        return Action("C", {"N": 83, "E": 57, "Q": 58, "D": 30, "swap": 30, "*": 83}, 30, 83)

    def charge_stamina(self):
        return 20

    def skill(self):
        if self.dancing and self.has_status("coda window"):
            return self._coda()
        self.sim.hit(Hit(self, "Phantom Night Dancers", "cryo", self.talent("skill", 1), tag="skill",
                         gauge=1, on_damage=(self._drop_particles,)), 23)
        self.after(23, lambda: self._summon("Plume", 134))
        self.set_status("coda window", 394)
        self.sim.after(14, lambda: self.skill_cd.use(self.sim.now, 15 * 60))
        return Action("E", {"N": 41, "E": 41, "Q": 41, "D": 40, "swap": 40, "*": 42}, 40, 42)

    def _coda(self):
        for frame in (11, 20, 28):
            self.sim.hit(Hit(self, "Coda at Dawn's Tolling", "cryo", self.talent("skill", 2), tag="skill",
                             gauge=1, icd="duet", icd_group="odette duet",
                             on_damage=(self._drop_particles,)), frame)

        def finale():
            self.sim.hit(self._stellar("Coda (Stellar)", self.talent("skill", self._row((0, 3, 4))),
                                       hitlag=0.04, on_damage=(self._drop_particles,)))
            self.set_status("upgraded dance", 20 * 60, hitlag=False)
            if self.constellation >= 1:
                swirl = self.radiance == "stellar-swirl"
                self.sim.hit(self._stellar("Daybreak Finale (C1)", 4.5 if swirl else 3.0,
                                           on_damage=(self._drop_particles,)))
        self.after(62, finale)
        self.dance_number += 1
        number = self.dance_number
        self.sim.after(62 + 52, lambda: self._dance(number, "Plume"))
        if self.constellation >= 2:
            self._lower_res(number)
        self.set_status("coda cooldown", self.shorten(15 * 60))
        self.statuses.pop("coda window")
        return Action("E", {"N": 75, "Q": 76, "D": 74, "swap": 74, "*": 76}, 74, 76)

    def _drop_particles(self, hit):
        if self.once_every("particle wait", 12 * 60):
            self.sim.particles(5, "cryo")

    def burst(self):
        for frame, row in ((112, 1), (128, 1), (140, 1), (144, 2)):
            self.sim.hit(Hit(self, "Bluebird Finale", "cryo", self.talent("burst", row), tag="burst",
                             gauge=1, icd="burst"), frame, own_clock=True)
        self.after(144, self._snow_swans_dream)
        dancing = self.dancing
        step = self.next_step if dancing else "Plume"
        self.after(1, lambda: self._summon(step, 252, new=not dancing))
        self.set_status("coda window", 361, hitlag=False)
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(7)
        return Action("Q", {"N": 108, "E": 107, "D": 108, "swap": 106, "*": 126}, 106, 126)

    def _snow_swans_dream(self):
        bonus = self.talent("burst", 3)
        self.buff("Snow Swan's Dream", 20 * 60, {"stellar%": bonus})
        if self.constellation >= 4:
            for each in self.sim.characters:
                if each is not self:
                    each.buff("Snow Swan's Dream (C4)", 20 * 60, {"stellar%": bonus / 2})
