"""Pingmo (Hydro, polearm), C0. She arrives in 7.4, so everything here is from the betas.

Her Skill opens a realm that follows the active character and creates Enigmas. An attack from the
active character turns one into a Lake Lotus, and anyone's Skill or Burst into a Mountain Pavilion.
Her Burst improves the realm: Enigmas deal damage and Arbored Zithersongs appear on their own.

Every Enigma gives her a stack of Cleansing, and with Accord every Enlightened character too. A stack
adds damage from her ATK to one hit: a Normal or Charged Attack of the active character, or a Skill or
Burst hit of someone off the field.

Her frames, particles, element application and how many Enigmas can wait are not known yet. The
guesses are together at the top.
"""
from ..engine import Action, Character, FOREVER, Hit, LIYUE
from ..errors import UnsupportedMechanic

# Guesses.
SKILL_HIT, SKILL_LENGTH = 21, 39
BURST_HIT, BURST_LENGTH = 54, 90
NORMAL_HITS = [[11], [12], [12, 20, 28], [15], [19]]
NORMAL_LENGTHS = [23, 23, 43, 31, 38]
SKILL_PARTICLES = 3
WAITING_ENIGMAS = 1                  # how many can wait for a hit
ENIGMA_ICD = None                    # None: every Enigma applies Hydro. "standard": like most attacks

# Known at talent level 10. Other levels follow the game's usual growth.
PHYSICAL = [1, 1.081, 1.163, 1.279, 1.36, 1.454, 1.581, 1.709, 1.837, 1.977]
ELEMENTAL = [1, 1.075, 1.15, 1.25, 1.325, 1.4, 1.5, 1.6, 1.7, 1.8]
NORMALS = [0.843, 0.849, 0.338, 1.179, 1.458]
SKILL, BURST = 1.771, 3.816
SCENES = {"Lake Lotus": 2.268, "Mountain Pavilion": 2.268, "Arbored Zithersong": 2.772}
CLEANSING_ACTIVE = 1.313
CLEANSING_OFF_FIELD = {"7.4 beta 1": 0.583, "7.4 beta 3": 0.876}


class Pingmo(Character):
    name, element, weapon_type = "pingmo", "hydro", "polearm"
    energy_cost, normal_hits = 55, 5
    implemented_constellations = 0
    accord_sides = ("yang", "yin")
    own_stats = {"hp": 12368, "atk": 359, "def": 811, "stats": {"cd": 38.4}}        # at level 90
    notes = ("Unreleased. Her cast times, energy particles, Hydro application and how many Enigmas can wait "
             "are guesses. Charged Attacks are not included.")

    def start(self):
        if self.sim.version == "live":
            raise UnsupportedMechanic("pingmo is not in the live game yet. Put version = \"7.4 beta 3\" "
                                      "at the top of the team file")
        if self.level != 90:
            raise UnsupportedMechanic("pingmo: her stats are only known at level 90")
        self.realm_until, self.realm, self.improved_until = 0, 0, 0
        self.waiting = 0
        self.scene_times = {}
        self.cleansing = {}                            # character -> [stacks, end frame]
        others = min(2, sum(c.name in LIYUE for c in self.sim.characters) - 1)
        self.faster = 24 * others                      # frames, for other Liyue characters
        for each in self.sim.characters:
            each.buff("Preserved Panorama", FOREVER, self._panorama, converted=True)
            if each.enlightened and self.sim.accord:
                each.buff("Grand Accord (Pingmo)", FOREVER,
                          lambda: {"atk%": 0.30} if self.sim.grand_accord else None)
        self.sim.on("hit", self._spend_cleansing)
        self.sim.on("damage", self._on_damage)

    def _at_level(self, kind, value):
        curve = PHYSICAL if kind == "normal" else ELEMENTAL
        level = self.build.talents[("normal", "skill", "burst").index(kind)]
        return value * curve[level - 1] / curve[9]

    # --- Cleansing ---------------------------------------------------------------------

    def _gain_cleansing(self, count):
        for each in self.sim.characters:
            if each is self or each.enlightened and self.sim.accord:
                stacks, end = self.cleansing.get(each, (0, 0))
                self.cleansing[each] = [min(5, count + (stacks if end > self.sim.now else 0)),
                                        self.sim.now + 20 * 60]

    def _spend_cleansing(self, hit):
        stack = self.cleansing.get(hit.owner)
        if (not stack or not stack[0] or stack[1] <= self.sim.now or hit.kind != "talent"
                or not (hit.multiplier or hit.flat)):
            return
        active = hit.owner is self.sim.active
        if hit.tag not in (("normal", "charge", "plunge") if active else ("skill", "burst")):
            return
        stack[0] -= 1
        share = CLEANSING_ACTIVE if active else CLEANSING_OFF_FIELD[self.sim.version]
        hit.flat += self._at_level("skill", share) * min(2500, self.atk())

    # --- the realm ---------------------------------------------------------------------

    def _open_realm(self):
        now, was_open = self.sim.now, self.realm_until > self.sim.now
        self.realm_until = now + 20 * 60
        if self.improved_until > now:                  # her Skill doesn't undo her Burst's realm
            self.improved_until = self.realm_until
        if not was_open:
            self.realm += 1
            self.waiting = 0
            self._create_enigma(self.realm)

    def _create_enigma(self, realm):
        if realm == self.realm and self.realm_until > self.sim.now:
            self.waiting = min(WAITING_ENIGMAS, self.waiting + 1)
            self.sim.after(192 - self.faster, lambda: self._create_enigma(realm))

    def _zithersong(self, realm):
        if realm == self.realm and self.improved_until > self.sim.now:
            self._manifest("Arbored Zithersong")
            self.sim.after(204 - self.faster, lambda: self._zithersong(realm))

    def _on_damage(self, hit):
        if (not self.waiting or self.realm_until <= self.sim.now or hit.name in SCENES
                or hit.kind != "talent" or not (hit.multiplier or hit.flat)):
            return
        if hit.tag in ("normal", "charge", "plunge") and hit.owner is self.sim.active:
            scene, wait = "Lake Lotus", 180
        elif hit.tag in ("skill", "burst"):
            scene, wait = "Mountain Pavilion", 240
        else:
            return
        if self.once_every(scene, wait - self.faster, hitlag=False):
            self.waiting -= 1
            self._manifest(scene)

    def _manifest(self, scene):
        improved = self.improved_until > self.sim.now
        self.sim.hit(Hit(self, scene, "hydro", self._at_level("burst", SCENES[scene]) if improved else 0.0,
                         tag="burst" if improved else "other", gauge=1, icd=scene if ENIGMA_ICD else None,
                         icd_group=ENIGMA_ICD or "standard"), 1)
        self._gain_cleansing(1)
        self.scene_times[scene] = self.sim.now
        if (len(self.scene_times) == 3
                and self.sim.now - min(self.scene_times.values()) <= 6 * 60):
            self.set_status("panorama", 10 * 60, hitlag=False)

    def _panorama(self):
        if not self.has_status("panorama"):
            return None
        bonus = min(0.40, 0.016 * self.atk(conversions=False) / 100)
        return {f"{e}%": bonus for e in ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro")}

    # --- actions -----------------------------------------------------------------------

    def attack(self):
        index = self.next_combo_hit()
        for frame in NORMAL_HITS[index]:
            self.sim.hit(Hit(self, f"Normal {index + 1}", "physical", self._at_level("normal", NORMALS[index]),
                             tag="normal", gauge=1, icd="normal"), frame, own_clock=True)
        length = NORMAL_LENGTHS[index]
        return Action("N", self.sped_up({"N": length, "*": NORMAL_HITS[index][-1]}), NORMAL_HITS[index][-1],
                      length)

    def skill(self):
        def land():
            self._open_realm()
            self.sim.hit(Hit(self, "Sanctifying Strains", "hydro", self._at_level("skill", SKILL), tag="skill",
                             gauge=1, on_damage=(lambda hit: self.sim.particles(SKILL_PARTICLES, "hydro"),)))
        self.sim.after(SKILL_HIT, land)
        self.skill_cd.use(self.sim.now, 15 * 60)
        return Action("E", {"*": SKILL_LENGTH}, SKILL_LENGTH, SKILL_LENGTH)

    def burst(self):
        def land():
            was_improved = self.improved_until > self.sim.now
            self._open_realm()
            self.improved_until = self.realm_until
            if not was_improved:
                realm = self.realm
                self.sim.after(204 - self.faster, lambda: self._zithersong(realm))
            self.set_status("panorama", 10 * 60, hitlag=False)
            self.sim.hit(Hit(self, "Threefold Heart-Strings", "hydro", self._at_level("burst", BURST),
                             tag="burst", gauge=1, on_damage=(lambda hit: self._gain_cleansing(3),)))
        self.sim.after(BURST_HIT, land)
        self.burst_cd.use(self.sim.now, 18 * 60)
        self.spend_energy(5)
        return Action("Q", {"*": BURST_LENGTH}, BURST_LENGTH, BURST_LENGTH)
