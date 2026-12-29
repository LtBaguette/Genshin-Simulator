"""Furina (Hydro, sword), up to C5.

E summons three Salon Members, who attack for 30 s from off the field. They take HP from everyone
above 50% and hit harder for each of them. Her Charged Attack changes her Arkhe and swaps them for the
Singer of Many Waters, who heals instead.

During her burst, every percent of Max HP that someone gains or loses is a point of Fanfare, which
raises the whole team's damage and the healing they receive.
"""
from ..engine import Action, Character, FOREVER, Hit

NORMAL_HITS = [15, 12, 21, 27]
NORMAL_HITLAG = [0.01, 0.01, 0.02, 0.02]
NORMAL_NEXT = [{"N": 31, "C": 34}, {"N": 23, "C": 28}, {"N": 36, "C": 45}, {"N": 53, "C": 58}]
NORMAL_LENGTHS = [34, 28, 48, 58]

# Salon Members: first attack after they appear, time between attacks, time until an attack lands, and
# rows for damage and HP cost. The times are averages, and vary a few frames.
SALON = {"Gentilhomme Usher": (74.5, 202.14, 40, 3, 6),
         "Surintendante Chevalmarin": (72.3, 97.59, 20, 4, 7),
         "Mademoiselle Crabaletta": (71.6, 313.86, 41, 5, 8)}
SALON_ICD = (1800, (1, 0) * 12, (1,))            # every other hit applies Hydro
REVELRY = 1092                                   # how long Fanfare counts, 18.2 s
FANFARE_DELAY, FANFARE_WAIT = 6, 35              # frames until a change of HP counts, and between two counts
OUSIA, PNEUMA = "ousia", "pneuma"


class Furina(Character):
    name, element, weapon_type = "furina", "hydro", "sword"
    energy_cost, normal_hits = 60, 4
    implemented_constellations = 5
    skill_constellation, burst_constellation = 5, 3
    first_attack_delay = 13
    notes = ("C6 is not included. She is taken to be in Ousia again each time she takes the field, while her "
             "guests stay as they are.")

    def start(self):
        self.arkhe = OUSIA
        self.lineup = 0                          # which summoning the current guests came from
        self.buff("Unheard Confession", FOREVER,
                  lambda: {"dmg%": min(0.28, 0.007 * self.total("hp") / 1000)},
                  applies=lambda hit: hit.name in SALON)
        self.fanfare = 0.0
        self.fanfare_limit = 400 if self.constellation >= 1 else 300
        self.uncounted, self.next_count, self.counting = 0.0, 0, False
        self.waltzing, self.waltz_until = False, 0
        for each in self.sim.characters:         # read when a hit lands or a heal happens
            each.buff("Fanfare", FOREVER, lambda: self._fanfare_bonus("dmg%", 5), applies=lambda hit: True)
            each.buff("Fanfare (healing)", FOREVER, lambda: self._fanfare_bonus("healing received%", 6))
        if self.constellation >= 2:
            self.buff("Duckweed in Water (C2)", FOREVER, self._extra_hp)
        self.sim.on("swap", self._on_swap)
        self.sim.on("hp", self._on_hp_change)
        self.sim.on("heal", self._on_heal)

    def _on_swap(self, previous, current):
        if current is self:
            self.arkhe = OUSIA

    # --- Fanfare -----------------------------------------------------------------------

    def _fanfare_bonus(self, stat, row):
        if not self.has_status("revelry"):
            return None
        return {stat: min(self.fanfare, self.fanfare_limit) * self.talent("burst", row)}

    def _extra_hp(self):
        """C2: 0.35% Max HP for each point above the limit."""
        if not self.has_status("revelry"):
            return None
        return {"hp%": 0.0035 * max(0, self.fanfare - self.fanfare_limit)}

    def _on_hp_change(self, character, change):
        """Changes count together: soon after the first one, then about every half second."""
        if not self.has_status("revelry"):
            return
        self.uncounted += 100 * abs(change) / character.total("hp")
        if not self.counting:
            self.counting = True
            self.sim.after(max(FANFARE_DELAY, self.next_count - self.sim.now), self._count_fanfare)

    def _count_fanfare(self):
        gained = self.uncounted * (3.5 if self.constellation >= 2 else 1)
        most = 800 if self.constellation >= 2 else self.fanfare_limit
        self.fanfare = min(most, self.fanfare + gained)
        self.uncounted, self.counting = 0.0, False
        self.next_count = self.sim.now + FANFARE_WAIT

    # --- Endless Waltz -----------------------------------------------------------------

    def _on_heal(self, healer, target, amount, gained):
        """When someone else heals the active character too much, she heals everyone twice."""
        if healer is self or target is not self.sim.active or amount - gained < 1e-6:
            return
        self.waltz_until = self.sim.now + 4 * 60
        if not self.waltzing:
            self.waltzing = True
            self.sim.after(2 * 60, self._waltz)

    def _waltz(self):
        for each in self.sim.characters:
            self.heal(each, 0.02 * each.total("hp"))
        if self.sim.now + 2 * 60 <= self.waltz_until:
            self.sim.after(2 * 60, self._waltz)
        else:
            self.waltzing = False

    # --- Salon Solitaire ---------------------------------------------------------------

    def _summon(self):
        """The guests of her current Arkhe replace the ones on the field."""
        self.lineup += 1
        this = self.lineup
        if self.arkhe == PNEUMA:
            self.sim.after(63, lambda: self._sing(this))
            return
        for member in SALON:
            self._plan_attack(this, member, self.sim.now, 0)

    def _present(self, lineup):
        return lineup == self.lineup and self.has_status("guests")

    def _plan_attack(self, lineup, member, summoned, number):
        first, every, *_ = SALON[member]
        varies = min(7, max(-7, self.sim.rng.gauss(0, 2.4)))
        when = round(summoned + first + number * every + varies)
        self.sim.after(when - self.sim.now, lambda: self._attack(lineup, member, summoned, number))

    def _attack(self, lineup, member, summoned, number):
        if not self._present(lineup):
            return
        _, _, travel, row, cost = SALON[member]
        strength = 1 + 0.1 * self._take_hp(self.talent("skill", cost))
        hit = Hit(self, member, "hydro", self.talent("skill", row) * strength, tag="skill", gauge=1, scaling="hp",
                  icd=None if member == "Mademoiselle Crabaletta" else member, icd_group=SALON_ICD,
                  on_damage=(self._salon_landed,))
        self.sim.after(travel, lambda: self._present(lineup) and self.sim.hit(hit))
        self._plan_attack(lineup, member, summoned, number + 1)

    def _take_hp(self, share):
        """Returns how many characters are above 50% HP. Someone casting a burst counts, but loses nothing."""
        healthy = [each for each in self.sim.characters if each.hp_share > 0.5]
        for each in healthy:
            if each is not self.sim.active or self.sim.state != "Q":
                each.lose_hp(share * each.total("hp"))
        return len(healthy)

    def _salon_landed(self, hit):
        if self.once_every("particle wait", 150):
            self.sim.particles(1, "hydro")
        self._restore_energy()

    def _restore_energy(self):
        if self.constellation >= 4 and self.once_every("C4 wait", 5 * 60):
            self.gain_energy(4)

    def _sing(self, lineup):
        if not self._present(lineup):
            return
        self.heal(self.sim.active, self.talent("skill", 9) * self.total("hp") + self.talent("skill", 10))
        self._restore_energy()
        shorter = min(0.16, 0.004 * self.total("hp") / 1000)
        self.sim.after(round(120 * (1 - shorter)), lambda: self._sing(lineup))

    # --- actions -----------------------------------------------------------------------

    def attack(self):
        index = self.next_combo_hit()
        self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", index + 1),
                         tag="normal", gauge=1, icd="normal", hitlag=NORMAL_HITLAG[index],
                         heavy_target=True, on_damage=(self._arkhe_attack,)),
                     NORMAL_HITS[index], own_clock=True)
        return Action("N", self.sped_up({**NORMAL_NEXT[index], "*": NORMAL_HITS[index]}),
                      NORMAL_HITS[index], NORMAL_LENGTHS[index])

    def _arkhe_attack(self, hit):
        name = "Surging Blade" if self.arkhe == PNEUMA else "Spiritbreath Thorn"
        if self.once_every(name, 6 * 60):
            self.after(30, lambda: self.sim.hit(
                Hit(self, name, "hydro", self.talent("normal", 10), tag="normal")))

    def charge_stamina(self):
        return 20

    def charge(self):
        skipped = 11 if self.sim.state == "N" else 0
        self.sim.hit(Hit(self, "Charged", "physical", self.talent("normal", 5), tag="charge", gauge=1,
                         icd="charge", hitlag=0.02), 33 - skipped, own_clock=True)
        self.after(34 - skipped, self._change_arkhe)
        cancels = {"N": 37, "E": 47, "Q": 33, "D": 33, "swap": 33, "*": 253}
        return Action("C", {button: frame - skipped for button, frame in cancels.items()},
                      33 - skipped, 253 - skipped)

    def _change_arkhe(self):
        self.arkhe = OUSIA if self.arkhe == PNEUMA else PNEUMA
        if self.has_status("guests"):
            self._summon()

    def skill(self):
        singer = self.arkhe == PNEUMA
        delay = 10 if singer else 18

        def summon():
            self.set_status("guests", 1736, hitlag=False)
            self._summon()
        self.sim.after(delay, summon)
        if singer:
            self.sim.after(delay, lambda: self.skill_cd.use(self.sim.now, 20 * 60))
            return Action("E", {"N": 56, "C": 56, "D": 15, "swap": 56, "*": 57}, 15, 57)
        self.sim.hit(Hit(self, "Ousia Bubble", "hydro", self.talent("skill", 1), tag="skill", gauge=1,
                         scaling="hp"), delay)
        self.skill_cd.use(self.sim.now, 20 * 60)
        return Action("E", {"N": 53, "C": 53, "D": 18, "swap": 53, "*": 54}, 18, 54)

    def burst(self):
        self.statuses.pop("revelry", None)

        def rejoice():
            self.fanfare, self.uncounted = 150.0 if self.constellation >= 1 else 0.0, 0.0
            self.set_status("revelry", REVELRY)
        self.after(95, rejoice)
        self.sim.hit(Hit(self, "Let the People Rejoice", "hydro", self.talent("burst", 1), tag="burst",
                         gauge=1, scaling="hp"), 98)
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(7)
        return Action("Q", {"N": 113, "C": 113, "E": 114, "D": 115, "swap": 111, "*": 121}, 111, 121)
