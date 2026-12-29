"""Xilonen (Geo, sword), C6.

Her Skill starts Nightsoul's Blessing, in which her Normal Attacks are Geo and scale with DEF. She has
three Source Samples. Every Pyro, Hydro, Cryo or Electro party member turns one into their element, and
the others stay Geo. With at least two turned, two Normal Attacks fill her Nightsoul points, and all her
samples lower the RES of their elements for 15 s, also while she is off the field. With fewer, her
attacks are stronger and only her Geo sample works, during Nightsoul's Blessing.
"""
from ..engine import Action, Character, FOREVER, Hit

NORMAL_ROWS = [[1], [2, 3], [4]]
NORMAL_HITS = [[18], [16, 32], [22]]
NORMAL_HITLAG = [0.03, 0.03, 0.06]
NORMAL_CANCELS = [{"N": 20, "C": 26, "*": 18}, {"N": 46, "C": 39, "*": 32}, {"N": 57, "C": 70, "*": 22}]
NORMAL_LENGTHS = [34, 57, 70]
ROLLER_HITS = [17, 17, 22, 32]
ROLLER_HITLAG = [0.03, 0.03, 0.03, 0.06]
ROLLER_NEXT = [20, 28, 30, 68]
ROLLER_LENGTHS = [44, 48, 50, 69]
MAX_POINTS = 90
C2_BONUS = {"geo": {"dmg%": 0.50}, "pyro": {"atk%": 0.45}, "hydro": {"hp%": 0.45}, "cryo": {"cd": 0.60}}


class Xilonen(Character):
    name, element, weapon_type = "xilonen", "geo", "sword"
    energy_cost, normal_hits = 60, 3
    implemented_constellations = 6
    first_attack_delay = 12
    notes = ("Healing by her Burst and C6 is not simulated, so they don't bring Hu Tao above half HP here. The "
             "enemy is always close enough for her Source Samples. The fight is not in Natlan, so there is no "
             "Phlogiston or Nightsoul Transmission.")

    def start(self):
        others = [c.element for c in self.sim.characters if c is not self]
        turned = [e for e in others if e in ("pyro", "hydro", "cryo", "electro")]
        self.turned = len(turned)
        self.samples = set(turned) | ({"geo"} if self.turned < 3 else set())
        self.points, self.blessing, self.sampling = 0.0, 0, 0
        self.sim.on("action", self._on_action)
        self.sim.on("swap", self._on_swap)
        self.sim.on("nightsoul burst", lambda: self.buff("Portable Armored Sheath", 15 * 60, {"def%": 0.20}))
        if self.turned < 2:
            self.buff("Netotiliztli's Echoes", FOREVER, {"dmg%": 0.30}, applies=self._from_roller)
        if self.constellation >= 2 and "geo" in self.samples:
            self.sim.enemy.lower_res("Source Sample geo", "geo", self.talent("skill", 2), FOREVER)
            for each in self.sim.characters:
                if each.element == "geo":
                    each.buff("Chiucue Mix (C2)", FOREVER, C2_BONUS["geo"])
        if self.constellation >= 4:
            self.sim.on("hit", self._blooming)
        if self.constellation >= 6:
            self.buff("Imperishable Night (C6)", FOREVER, lambda: {"flat dmg": 3 * self.total("def")},
                      applies=lambda hit: self._from_roller(hit) and self.has_status("imperishable night"))

    def _from_roller(self, hit):
        return hit.name.startswith("Blade Roller")

    # --- Nightsoul's Blessing ----------------------------------------------------------

    @property
    def rolling(self):
        return self.has_status("nightsoul") and (self.points > 1e-3 or self.has_status("imperishable night"))

    def _enter(self):
        self.blessing += 1
        self.points, self.normal_hits, self.combo = 45.0, 4, 0
        self.set_status("nightsoul", FOREVER)
        self.sim.stamina = min(max(15, self.sim.stamina + 5), self.sim.MAX_STAMINA)
        self.last_stamina_use, self.sim.last_stamina_use = self.sim.last_stamina_use, FOREVER   # no regeneration
        limit = 9 * 60 * (1.45 if self.constellation >= 1 else 1)
        self.set_status("nightsoul limit", limit)
        run = self.blessing
        self.after(6, lambda: self._drain(run))
        if self.constellation < 2 and self.turned < 3:
            self._carry_geo(run)

    def _exit(self):
        if not self.has_status("nightsoul"):
            return
        self.blessing += 1
        for status in ("nightsoul", "imperishable night"):
            self.statuses.pop(status, None)
        self.points, self.normal_hits, self.combo = 0.0, 3, 0
        if self.sim.last_stamina_use == FOREVER:                 # not if this action just used some
            self.sim.last_stamina_use = self.last_stamina_use
        self.skill_cd.use(self.sim.now, 7 * 60)

    def _drain(self, run):
        """She loses 5 points per second. An attack that has begun is finished first."""
        if run != self.blessing:
            return
        if not self.has_status("imperishable night"):
            self.points = max(0.0, self.points - 0.5 * (0.7 if self.constellation >= 1 else 1))
        if not self.has_status("nightsoul limit"):
            self.points = 0.0
        if not self.rolling and not self._attacking():
            self._exit()
        else:
            self.after(6, lambda: self._drain(run))

    def _attacking(self):
        return self.sim.active is self and self.sim.state == "N"

    def _on_action(self, character, kind):
        if character is self and kind != "E" and not self.rolling:
            self._exit()

    def _on_swap(self, previous, current):
        if previous is self:
            self._exit()

    # --- Source Samples ----------------------------------------------------------------

    def _lower_res(self, element):
        self.sim.enemy.lower_res(f"Source Sample {element}", element, self.talent("skill", 2), 60)

    def _carry_geo(self, run):
        if run == self.blessing:
            self._lower_res("geo")
            self.after(18, lambda: self._carry_geo(run))

    def _gain_points(self, hit):
        if self.turned < 2 or self.points <= 1e-3 or not self.once_every("points wait", 6):
            return
        self.points = min(MAX_POINTS, self.points + 35)
        if self.points < MAX_POINTS:
            return
        if self.once_every("sheath wait", 14 * 60):
            self.sim.emit("nightsoul burst")
        self.points = 0.0
        self.set_status("samples", 15 * 60, hitlag=False)
        self.sampling += 1
        self._play(self.sampling)
        if self.constellation >= 2:
            for each in self.sim.characters:
                if each.element == "electro":
                    each.gain_energy(25)
                    each.burst_cd.reduce(self.sim.now, 6 * 60)

    def _play(self, run):
        """Every 0.3 s the samples lower RES for a second, near whoever is on the field."""
        if run != self.sampling or not self.has_status("samples"):
            return
        for element in self.samples:
            if element != "geo" or self.constellation < 2:
                self._lower_res(element)
        if self.constellation >= 2:
            for each in self.sim.characters:
                if each.element in ("pyro", "hydro", "cryo"):
                    each.buff("Chiucue Mix (C2)", 60, C2_BONUS[each.element])
        self.sim.active.after(18, lambda: self._play(run))

    def _blooming(self, hit):
        """C4: each character's next six Normal, Charged or Plunging hits deal more damage."""
        if hit.tag in ("normal", "charge", "plunge") and hit.owner.has_status("blooming"):
            self.blooms[hit.owner] -= 1
            hit.flat += 0.65 * self.total("def")
            if not self.blooms[hit.owner]:
                hit.owner.statuses.pop("blooming")

    # --- actions -----------------------------------------------------------------------

    def why_not_ready(self, kind):
        if kind == "E" and self.has_status("nightsoul"):         # pressing it again ends the state
            return "cooldown" if self.has_status("recast wait") else None
        if kind == "C" and self.rolling:
            return "Nightsoul's Blessing"
        if kind == "D" and self.rolling:                         # costs no Stamina
            return "cooldown" if self.dash_locked and self.sim.now < self.dash_cd_end else None
        return super().why_not_ready(kind)

    def charge_stamina(self):
        return 20

    def attack(self):
        rolling = self.rolling
        if rolling:
            self._imperishable()
        index = self.next_combo_hit()
        if rolling:
            return self._roll(index)
        for frame, row in zip(NORMAL_HITS[index], NORMAL_ROWS[index]):
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self.talent("normal", row), tag="normal",
                             gauge=1, icd="normal", hitlag=NORMAL_HITLAG[index], heavy_target=True),
                         frame, own_clock=True)
        return Action("N", self.sped_up(NORMAL_CANCELS[index]), NORMAL_HITS[index][-1], NORMAL_LENGTHS[index])

    def _roll(self, index):
        frame, length = ROLLER_HITS[index], ROLLER_LENGTHS[index]
        self.sim.hit(Hit(self, f"Blade Roller {index + 1}", "geo", self.talent("normal", 10 + index),
                         tag="normal", gauge=1, icd="roller", scaling="def", blunt=True,
                         hitlag=ROLLER_HITLAG[index], heavy_target=index == 0,
                         on_damage=(self._gain_points,)), frame, own_clock=True)
        return Action("N", self.sped_up({"N": ROLLER_NEXT[index], "C": length, "*": frame}), frame, length)

    def charge(self):
        self.sim.hit(Hit(self, "Charged", "physical", self.talent("normal", 5), tag="charge", gauge=1,
                         icd="normal", blunt=True), 23)
        return Action("C", {"Q": 40, "D": 23, "swap": 27, "*": 42}, 23, 42)

    def dash(self):
        if not self.rolling:
            return super().dash()
        self._imperishable()
        if not self.has_status("imperishable night"):            # costs points instead of Stamina
            self.points = max(0.0, self.points - 5 * (0.7 if self.constellation >= 1 else 1))
        self._cool_down_dash()
        return Action("D", {"*": self.build.dash}, self.build.dash, self.build.dash)

    def _imperishable(self):
        """C6: for 5 s nothing uses up her points or her time in Nightsoul's Blessing."""
        if self.constellation >= 6 and self.once_every("imperishable wait", 15 * 60):
            self.set_status("imperishable night", 5 * 60)
            self.statuses["nightsoul limit"][0] += 5 * 60

    def skill(self):
        if self.has_status("nightsoul"):
            self._exit()
            return Action("E", {"*": 1}, 1, 1)

        def landed(hit):
            if self.once_every("particle wait", 30):
                self.sim.particles(4, "geo")
        self.sim.hit(Hit(self, "Yohual's Scratch", "geo", self.talent("skill", 1), tag="skill", gauge=1,
                         icd="skill", scaling="def", heavy_target=True, spares_owner=True,
                         on_damage=(landed,)), 6)
        self.set_status("recast wait", 60)
        self._enter()
        if self.constellation >= 4:
            self.blooms = {each: 6 for each in self.sim.characters}
            for each in self.sim.characters:
                each.set_status("blooming", 15 * 60)
        return Action("E", {"N": 19, "D": 15, "swap": 19, "*": 20}, 15, 20)

    def burst(self):
        for number, frame in enumerate((96, 128, 164) if self.turned < 2 else (96,)):
            self.sim.hit(Hit(self, "Follow-Up Beat" if number else "Ocelotlicue Point!", "geo",
                             self.talent("burst", 5 if number else 1), tag="burst", gauge=1, icd="burst",
                             scaling="def", blunt=True), frame)
        self.burst_cd.use(self.sim.now, 15 * 60)
        self.spend_energy(16)
        return Action("Q", {"N": 95, "E": 93, "D": 95, "swap": 92, "*": 101}, 92, 101)
