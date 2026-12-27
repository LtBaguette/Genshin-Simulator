"""Reactions that leave something on the field: Stellar and Lunar reactions, and Dendro Cores.

How Stellar reactions work (they exist only with a character such as Odette in the party):

Stellar-Conduct replaces Superconduct. The reaction deals no damage. It opens a Polestar Field for
6 s, which every further Stellar-Conduct refreshes. The field counts attacks that apply Cryo or
Electro. Every 4 s it turns the count (up to 12) into 4 s of buffs and starts counting again:
20-40% Cryo and Electro DMG Bonus, 40% less Physical RES, and a multiplier of 1 to 2 on talents
that deal "Stellar-Conduct DMG".

Stellar Swirl replaces Cryo Swirl. It deals Anemo damage at once and leaves a vortex, which
explodes for Cryo damage after 3 s, or at once on the sixth Stellar Swirl. Everyone whose element
was involved contributes, and the game adds 60% of the strongest contribution, 30% of the second
and 5% of each other. See average_team_reaction in formulas.py.
"""
from .formulas import CONDUCT_DMG_BONUS, CONDUCT_MULTIPLIER

FIELD_TIME, FIELD_COUNT_TIME = 6 * 60, 4 * 60
VORTEX_TIME, VORTEX_MULTIPLIER = 181, (0, 2, 2, 3, 3, 3, 3)
SWIRL_RADIANCE_TIME = 8 * 60


class Special:
    def __init__(self, sim):
        self.sim = sim
        self.field_until, self.field_number, self.recorded, self.field_hits = 0, 0, 0, 0
        self.vortex_stacks, self.vortex_names, self.vortex_owner, self.vortex_number = 0, set(), None, 0
        self.cloud_until, self.cloud_owner, self.cloud_number = 0, None, 0
        self.drifts_until, self.drift_count, self.drift_names, self.harmony_ready = 0, 0, set(), 0
        self.cores = []

    # --- Stellar-Conduct -------------------------------------------------------------------

    def stellar_conduct(self):
        sim, new = self.sim, self.sim.now >= self.field_until
        self.field_until = sim.now + FIELD_TIME
        if new:
            self.recorded = 0
            self.field_number += 1
            self._field_pulse(self.field_number)

    def _field_pulse(self, number):
        sim = self.sim
        if number != self.field_number or sim.now >= self.field_until:
            return
        self.field_hits, self.recorded = min(self.recorded, 12), 0
        bonus = CONDUCT_DMG_BONUS[self.field_hits]
        sim.enemy.lower_res("Polestar Field", "physical", 0.40, FIELD_COUNT_TIME + 1)
        for each in sim.characters:
            each.buff("Polestar Field", FIELD_COUNT_TIME + 1, {"cryo%": bonus, "electro%": bonus})
        sim.after(FIELD_COUNT_TIME, lambda: self._field_pulse(number))

    def conduct_multiplier(self, character):
        return CONDUCT_MULTIPLIER[self.field_hits] if character.has_buff("Polestar Field") else 1.0

    def record(self, hit):
        """The field counts attacks that apply Cryo or Electro, once per 0.1 s per character."""
        if (self.sim.now < self.field_until and hit.element in ("cryo", "electro")
                and hit.owner.once_every("Polestar Field count", 6)):
            self.recorded += 1

    # --- Stellar Swirl -----------------------------------------------------------------------

    def stellar_swirl(self, owner, names):
        sim, names = self.sim, names | {owner.name}
        for each in sim.characters:
            each.set_status("stellar swirl radiance", SWIRL_RADIANCE_TIME, hitlag=False)
        sim.after(3, lambda: sim.team_reaction("Stellar Swirl", "stellar-swirl", "anemo", owner,
                                               names, 0.75))
        self.vortex_names |= names
        self.vortex_owner = owner
        self.vortex_stacks += 1
        if self.vortex_stacks == 1:
            self.vortex_number += 1
            number = self.vortex_number
            sim.after(VORTEX_TIME, lambda: number == self.vortex_number and self._explode())
        if self.vortex_stacks >= 6:
            sim.after(0, self._explode)

    def _explode(self):
        stacks, names = self.vortex_stacks, self.vortex_names
        self.vortex_stacks, self.vortex_names = 0, set()
        self.vortex_number += 1
        if stacks:
            self.sim.team_reaction("Stellar Swirl explosion", "stellar-swirl", "cryo",
                                   self.vortex_owner, names, VORTEX_MULTIPLIER[stacks], gauge=1)
            self.sim.emit("vortex", self.vortex_owner)

    # --- Lunar reactions ----------------------------------------------------------------------

    def lunar_charged(self, owner):
        """A thundercloud strikes every 2 s while the target has both Electro and Hydro."""
        sim, new = self.sim, self.sim.now >= self.cloud_until
        self.cloud_owner, self.cloud_until = owner, sim.now + 330
        if new:
            self.cloud_number += 1
            number = self.cloud_number
            sim.after(9, lambda: self._cloud(number))

    def _cloud(self, number):
        sim, enemy = self.sim, self.sim.enemy
        if number != self.cloud_number or sim.now >= self.cloud_until:
            return
        if enemy.both("electro", "hydro") and enemy.once_every("thundercloud", 120):
            def use_up(hit):
                for element in ("electro", "hydro"):
                    if element in enemy.auras:
                        enemy.lose(element, 0.4)
            sim.team_reaction("Lunar-Charged", "lunar-charged", "electro", self.cloud_owner,
                              enemy.contributors("electro", "hydro"), 1, on_damage=(use_up,))
        sim.after(6, lambda: self._cloud(number))

    def lunar_crystallize(self, owner, names):
        """The first one makes three Moondrifts; every third one after makes them strike."""
        sim = self.sim
        self.drift_count = min(self.drift_count + 1, 6)
        self.drift_names |= names
        if sim.now >= self.drifts_until:
            self.drifts_until = sim.now + 9 * 60
        elif self.drift_count >= 3 and sim.now >= self.harmony_ready:
            self.drift_count -= 3
            self.harmony_ready, self.drifts_until = sim.now + 37, sim.now + 9 * 60
            names, self.drift_names = self.drift_names, set()
            sim.emit("moondrift harmony", owner)
            for frame in (13, 25, 37):
                sim.after(frame + 10, lambda: sim.team_reaction(
                    "Lunar-Crystallize", "lunar-crystallize", "geo", owner, names, 1))

    # --- Dendro Cores ---------------------------------------------------------------------------

    def grow_core(self, owner):
        """A core appears after 0.5 s and bursts 5 s later. A sixth core bursts the oldest."""
        def grow():
            core = [owner]
            if len(self.cores) >= 5:
                self._burst_core(self.cores[0])
            self.cores.append(core)
            self.sim.after(300, lambda: self._burst_core(core))
        self.sim.after(30, grow)

    def _burst_core(self, core):
        if any(core is each for each in self.cores):
            self.cores = [each for each in self.cores if each is not core]
            self.sim.transformative("bloom", core[0], 1)

    def touch_cores(self, owner, element):
        """Electro turns cores into Hyperbloom, Pyro into Burgeon."""
        cores, self.cores = self.cores, []
        for _ in cores:
            name, delay = ("hyperbloom", 60) if element == "electro" else ("burgeon", 1)
            self.sim.emit("core", name, owner)
            self.sim.transformative(name, owner, delay)
