"""Hu Tao (Pyro, polearm), up to C5.

E opens Paramita Papilio (status "paramita"): Max HP becomes ATK, her attacks turn Pyro, and
Charged Attacks leave Blood Blossom on the enemy.

She is stronger at 50% HP or less. She starts there, E takes 30% of what is left, and her burst
heals her. So can the rest of the team.

The 7.4 betas change her a lot when the team has Accord, which Yelan can give. With C1, only the
first three Charged Attacks of each Skill are strengthened, and most of that needs full stacks: four
Normal Attacks before each in beta 1 and 2, three in beta 3.
"""
from ..engine import Action, Character, FOREVER, Hit

# For each Normal Attack: when each hit lands (also in Paramita Papilio), and its hitlag in seconds.
NORMAL_HITS = [[12], [9], [17], [22], [16, 26], [23]]
PARAMITA_HITS = [[12], [9], [17], [22], [15, 26], [27]]
NORMAL_HITLAG = [0.01, 0.01, 0.01, 0.02, 0.02, 0.04]
NORMAL_ROWS = [[1], [2], [3], [4], [5, 6], [7]]
NORMAL_NEXT = [{"N": 14, "C": 20}, {"N": 12, "C": 16}, {"N": 26, "C": 23}, {"N": 29, "C": 31},
               {"N": 37, "C": 48}, {"N": 72, "C": 72}]
NORMAL_LENGTHS = [20, 16, 26, 31, 48, 72]
DASH_AFTER_CHARGE = [1, 4, 2, 3, 3, 3]      # by the Normal Attack before the Charged Attack
JUMP_AFTER_CHARGE = [2, 5, 2, 3, 3, 3]
SLIDE = 108                                 # Paramita Papilio can't run out during a Charged Attack

# Plunging Attacks out of and in Paramita Papilio: when they land, and what can follow when. The game has
# her Skill on cooldown during Paramita Papilio, so its frame there is a guess.
PLUNGES = {"PL": ("Low Plunge", 11, (44, {"N": 58, "E": 59, "Q": 59, "J": 74, "swap": 61, "*": 75}),
                  (45, {"N": 58, "E": 58, "Q": 58, "swap": 61, "*": 75})),
           "PH": ("High Plunge", 12, (45, {"N": 59, "E": 60, "Q": 60, "swap": 64, "*": 76}),
                  (46, {"N": 60, "E": 60, "Q": 59, "swap": 63, "*": 77}))}
PLUNGE_COLLISION = (38, 39)

# With Accord, in Paramita Papilio. The last three are for C1.
ACCORD = {"7.4 beta 1": {"normal": 1.75, "charge": 1.10, "bonus": 0.33, "stacks": 4, "full": 3.8},
          "7.4 beta 3": {"normal": 1.50, "charge": 1.05, "bonus": 0.20, "stacks": 3, "full": 3.1}}


class HuTao(Character):
    name, element, weapon_type = "hutao", "pyro", "polearm"
    energy_cost, normal_hits = 60, 6
    implemented_constellations = 5
    first_attack_delay = 10
    accord_sides = ("yang",)
    known_statuses = ("paramita",)
    high_jump = {"PL": 5, "PH": 9}
    start_hp = 0.5
    notes = ("Starts at 50% HP. Healing her above that makes her weaker. "
             "C4 needs a defeated enemy, so it does nothing.")

    def start(self):
        self.paramita_atk = 0.0
        self.sliding, self.slides = False, 0
        self.flutter_by = False
        self.blossom, self.blossom_flat = 0, 0.0
        self.buff("Paramita Papilio", FOREVER,
                  lambda: {"atk": self.paramita_atk} if self.in_paramita else None, converted=True)
        self.buff("Sanguine Rouge", FOREVER, self._sanguine_rouge)
        self.low_until = 0
        self.umbra, self.charges = 0, 0
        self.accord = ACCORD[self.sim.version] if self.enlightened and self.sim.accord else None
        if self.enlightened:
            for each in self.sim.characters:
                if each.enlightened:
                    each.buff("Flutter By (Enlightened)", FOREVER,
                              lambda: {"cr": 0.12} if self.in_paramita else None)
        if self.accord:
            self.buff("Grand Accord", FOREVER, lambda: {"cd": 0.40} if self.sim.grand_accord else None)
            self.sim.on("hit", self._strengthen)
            if self.constellation >= 1:
                self.buff("Crimson Bouquet", FOREVER, {"dmg%": self.accord["bonus"]},
                          applies=self._in_accord)
        self.sim.on("action", self._on_action)
        self.sim.on("swap", self._on_swap)

    @property
    def in_paramita(self):
        return self.has_status("paramita")

    def _sanguine_rouge(self):
        low = self.hp_share <= 0.5
        if not self.enlightened:
            return {"pyro%": 0.33} if low else None
        if low or self.low_until > self.sim.now:
            return {"pyro%": 0.44}
        return {"pyro%": 0.33} if self.hp_share <= 0.75 else None

    # --- Accord ------------------------------------------------------------------------

    def _in_accord(self, hit):
        return hit.tag in ("normal", "charge") and self.in_paramita

    def _strengthen(self, hit):
        if hit.owner is not self or not self._in_accord(hit):
            return
        hit.multiplier *= self.accord[hit.tag]
        if self.constellation >= 2 and self.sim.enemy.statuses.get("Blood Blossom", 0) > self.sim.now:
            hit.flat += (0.0333 if hit.tag == "normal" else 0.03) * self.total("hp", hit.stats)

    def _gain_umbra(self):
        if self.in_paramita and self.charges < 3:
            self.umbra = min(self.umbra + 1, self.accord["stacks"])

    def _spend_umbra(self, stats):
        """C1: the Charged Attack uses up every stack for extra damage, much more with all of them."""
        stacks, self.umbra = self.umbra, 0
        self.charges += 1
        share = 0.30 * stacks + (self.accord["full"] if stacks == self.accord["stacks"] else 0)
        return share * self.total("atk", stats)

    def _on_swap(self, old, new):
        if old is self and self.in_paramita:
            self.statuses.pop("paramita")
            self.sliding = False
            self._flutter_by()

    def _flutter_by(self):
        """Once each time Paramita Papilio ends: CRIT Rate for everyone else."""
        if self.flutter_by:
            self.flutter_by = False
            for each in self.sim.characters:
                if each is not self:
                    each.buff("Flutter By", 8 * 60, {"cr": 0.12})

    # --- attacks -----------------------------------------------------------------------

    def attack(self):
        paramita, index = self.in_paramita, self.next_combo_hit()
        frames = (PARAMITA_HITS if paramita else NORMAL_HITS)[index]
        for number, (frame, row) in enumerate(zip(frames, NORMAL_ROWS[index])):
            self.after(frame, lambda n=number, r=row: self.sim.hit(Hit(
                self, f"Normal {index + 1}", "pyro" if self.in_paramita else "physical",
                self.talent("normal", r), tag="normal", gauge=1, icd="normal",
                hitlag=NORMAL_HITLAG[index], heavy_target=n == len(frames) - 1,
                on_damage=self._after_normal(paramita))))
        if paramita and self.accord and self.constellation >= 1:
            self.after(frames[0], self._gain_umbra)
        cancels = {**NORMAL_NEXT[index], "*": frames[-1]}
        if paramita and index == 4:
            cancels["N"] = 36
        return Action("N", self.sped_up(cancels), frames[-1], NORMAL_LENGTHS[index],
                      through_hitlag=("C",) if paramita and index == 1 else ())

    def _after_normal(self, paramita):
        if paramita and self.accord and self.constellation >= 2:
            return self._drop_particles, self._leave_blossom
        return (self._drop_particles,) if paramita else ()

    def charge_stamina(self):
        return 0 if self.constellation >= 1 and self.in_paramita else 25

    def charge(self):
        paramita = self.in_paramita
        hit = Hit(self, "Charged", "pyro" if paramita else "physical", self.talent("normal", 8),
                  tag="charge", gauge=1, icd="charge", icd_group="polearm charge",
                  heavy_target=True, spares_owner=True, stats=self.snapshot())
        if not paramita:
            self.sim.hit(hit, 19)
            return Action("C", {"N": 57, "E": 60, "D": 19, "*": 62}, 19, 62)
        hit.on_damage = (self._drop_particles, self._leave_blossom)
        if self.accord and self.constellation >= 1:
            hit.flat = self._spend_umbra(hit.stats)
        self.sim.hit(hit, 3)
        self.statuses["paramita"][0] += SLIDE
        self.sliding = True
        self.slides += 1
        this = self.slides
        self.after(42, lambda: this == self.slides and self._end_slide())
        dash = jump = 3
        if self.sim.state == "N":
            dash, jump = (table[(self.combo - 1) % 6] for table in (DASH_AFTER_CHARGE, JUMP_AFTER_CHARGE))
        return Action("C", {"Q": 33, "D": dash, "J": jump, "*": 42}, 1, 42)

    def plunge(self, kind):
        """Pyro if Paramita Papilio was active at the start, even if it runs out on the way down."""
        element = "pyro" if self.in_paramita else "physical"
        name, row, *versions = PLUNGES[kind]
        frame, cancels = versions[self.in_paramita]
        if self.sim.team.fight.plunge_collision:       # touching the enemy on the way down applies no element
            self.sim.hit(Hit(self, "Plunge Collision", element, self.talent("normal", 10), tag="plunge"),
                         PLUNGE_COLLISION[self.in_paramita])
        self.sim.hit(Hit(self, name, element, self.talent("normal", row), tag="plunge", gauge=1), frame)
        return Action("P", cancels, min(cancels.values()), max(cancels.values()))

    def _on_action(self, character, kind):
        if character is self and self.sliding:
            if kind == "Q":                            # her burst keeps the extra time
                self.sliding = False
            self._end_slide()

    def _end_slide(self):
        if self.sliding:
            self.sliding = False
            self.statuses["paramita"][0] -= SLIDE

    def _drop_particles(self, hit):
        if self.in_paramita and self.once_every("particle wait", 5 * 60):
            self.sim.particles(2 + (self.sim.rng.random() < 0.5), "pyro")

    # --- Blood Blossom -----------------------------------------------------------------

    def _leave_blossom(self, hit):
        enemy = self.sim.enemy
        active = enemy.statuses.get("Blood Blossom", 0) > self.sim.now
        enemy.statuses["Blood Blossom"] = self.sim.now + 570
        self.blossom_flat = 0.10 * self.total("hp") if self.constellation >= 2 else 0.0
        if not active:
            self.blossom += 1
            run = self.blossom
            enemy.after(240, lambda: self._blossom_tick(run))

    def _blossom_tick(self, run):
        if run != self.blossom or self.sim.enemy.statuses["Blood Blossom"] <= self.sim.now:
            return
        self.sim.hit(Hit(self, "Blood Blossom", "pyro", self.talent("skill", 3), tag="skill",
                         gauge=1, flat=self.blossom_flat))
        self.sim.enemy.after(240, lambda: self._blossom_tick(run))

    # --- skill and burst ---------------------------------------------------------------

    def skill(self):
        self.paramita_atk = min(self.talent("skill", 2) * self.total("hp"), 4 * self.base_atk)
        self.set_status("paramita", 554)
        self.umbra, self.charges = 0, 0
        self.flutter_by = True
        self.after(554, self._flutter_by)
        self.lose_hp(self.talent("skill", 1) * self.hp)
        # Knocks enemies back without damage, which is enough to pop Mona's bubble.
        self.sim.hit(Hit(self, "Guide to Afterlife (no damage)", "physical"), 14)
        self.sim.after(14, lambda: self.skill_cd.use(self.sim.now, 16 * 60))
        return Action("E", {"N": 29, "Q": 28, "D": 37, "*": 52}, 28, 52)

    def burst(self):
        stats = self.snapshot()

        def land():                                    # her HP counts when it hits, not when it is cast
            damage = 2 if self.hp_share <= 0.5 else 1
            self.sim.hit(Hit(self, "Spirit Soother", "pyro", self.talent("burst", damage), tag="burst",
                             gauge=2, stats=stats, on_damage=(landed,)))

        def landed(hit):
            share = self.talent("burst", 4 if self.hp_share <= 0.5 else 3)
            if self.accord:                            # double when it hits a single enemy
                share *= 2
            if self.hp_share <= 0.5:
                self.low_until = self.sim.now + 8 * 60
            self.heal(self, share * self.total("hp"))
            if self.constellation >= 2:
                self._leave_blossom(hit)
        self.sim.after(66, land)
        self.sim.after(62, lambda: self.burst_cd.use(self.sim.now, 15 * 60))
        self.spend_energy(68)
        return Action("Q", {"N": 97, "E": 97, "swap": 95, "*": 98}, 95, 98)
