"""The target: its auras, resistances and internal cooldowns, and which reaction happens when.

Gauges are in elemental units (U). A 1U attack leaves an aura of 0.8U. Every aura remembers how
much each character put there, because Stellar and Lunar reactions pay out by contributor. The
largest share is the aura's size.
"""
from .formulas import CATALYZE, LEVEL_DAMAGE, catalyze_bonus
from .timeline import Timeline

EMPTY = 1e-9
FREEZE_DECAY, FREEZE_RAMP = 10 / 60 / 25, 2.5 / 3600 / 25      # U per frame, and its growth

# Internal cooldown groups: (reset time, which hits apply their element, which hits deal damage).
# After the last entry in a pattern, its final value repeats.
ICD_GROUPS = {
    "standard": (150, [1, 0, 0] * 8, [1]),
    "polearm charge": (30, [1, 0], [1, 0]),
    "reaction pair": (30, [1], [1, 1, 0]),
    "reaction single": (30, [1], [1, 0]),
    "burning": (120, [1, 0], [1]),
    "durin white dragon": (90, [1, 0], [1]),
    "durin dark dragon": (120, [1, 0], [1]),
    "durin dark skill": (18, [1, 0, 0], [1]),
    "fischl": (300, [1, 0, 0, 0] * 6, [1]),
    "yelan dice": (120, [1, 0, 0] * 8, [1]),
    "yelan breakthrough": (18, [1, 0], [1, 0]),
    "odette duet": (180, [1, 0], [1]),
}


class Enemy:
    def __init__(self, sim, level, resistances, freezable=True):
        self.sim, self.level, self.resistances, self.freezable = sim, level, resistances, freezable
        self.res_changes = {}        # name -> [end frame, element, amount]
        self.def_changes = {}        # name -> [end frame, amount]
        self.auras = {}              # element -> {character name: units}
        self.decay = {}              # element -> units lost per frame
        self.decay["frozen"] = FREEZE_DECAY
        self.icd = {}
        self.statuses = {}           # name -> end frame
        self.timeline = Timeline()   # its own clock, which hitlag pauses
        self.frozen = 0              # frames of hitlag left
        self.reaction_ready = {}     # reaction -> first frame it can deal damage again
        self.charged, self.charged_run = None, 0        # Electro-Charged: last trigger, and which run
        self.burning, self.burning_run = None, 0        # Burning: last trigger, and which run

    # --- time --------------------------------------------------------------------------

    def tick(self):
        if self.frozen > 0:
            self.frozen -= 1
            return
        self.timeline.run(self.sim.now)
        if not self.auras:
            self.decay["frozen"] = max(FREEZE_DECAY, self.decay["frozen"] - 2 * FREEZE_RAMP)
            return
        for element in ("electro", "pyro", "cryo", "hydro", "fuel"):
            if element in self.auras:
                self.lose(element, self.decay[element])
        fuel = "fuel" in self.auras
        if self.burning and not fuel:              # out of fuel: Burning takes Dendro with it
            self.burning = None
            for element in ("burning", "dendro", "quicken"):
                self.auras.pop(element, None)
        for element in ("dendro", "quicken"):
            if element in self.auras:
                rate = self.decay[element]
                if fuel:
                    rate = max(self.decay["fuel"], 2 * rate if element == "dendro" else 0)
                self.lose(element, rate)
        if "frozen" in self.auras:
            self.decay["frozen"] += FREEZE_RAMP
            self.lose("frozen", self.decay["frozen"])
        else:
            self.decay["frozen"] = max(FREEZE_DECAY, self.decay["frozen"] - 2 * FREEZE_RAMP)
        if self.charged and not self.both("electro", "hydro"):
            self.charged = None

    def freeze(self, frames):
        """Hitlag: stop this target's clock."""
        extra = max(frames, self.frozen) - self.frozen
        self.frozen += extra
        now = self.sim.now
        for change in (*self.res_changes.values(), *self.def_changes.values()):
            if change[0] > now:
                change[0] += extra
        for name, end in self.statuses.items():
            if end > now:
                self.statuses[name] = end + extra
        self.timeline.shift(extra)

    def after(self, delay, callback):
        self.timeline.add(self.sim.now + delay, callback)

    def once_every(self, name, duration):
        if self.statuses.get(name, 0) > self.sim.now:
            return False
        self.statuses[name] = self.sim.now + duration
        return True

    # --- resistances and DEF ------------------------------------------------------------

    def lower_res(self, name, element, amount, duration):
        self.res_changes[name] = [self.sim.now + duration, element, -amount]

    def resistance(self, element):
        now = self.sim.now
        return self.resistances[element] + sum(
            amount for end, changed, amount in self.res_changes.values()
            if changed == element and end > now)

    @property
    def superconducted(self):
        """Affected by Superconduct or Stellar-Conduct, which both lower Physical RES."""
        return any(self.res_changes.get(name, [0])[0] > self.sim.now
                   for name in ("superconduct", "Polestar Field"))

    def lower_def(self, name, amount, duration):
        self.def_changes[name] = [self.sim.now + duration, amount]

    @property
    def def_reduction(self):
        now = self.sim.now
        return sum(amount for end, amount in self.def_changes.values() if end > now)

    # --- internal cooldown ---------------------------------------------------------------

    def passes_icd(self, hit, column):
        """1 if internal cooldown lets this hit through, else 0. Counts the hit.

        column 1 is the pattern for applying the element, column 2 the one for dealing damage.
        """
        if hit.icd is None:
            return 1
        # Files can also describe a group on the spot, as (frames, pattern, damage pattern).
        reset, *patterns = ICD_GROUPS.get(hit.icd_group, hit.icd_group)
        pattern = patterns[column - 1]
        # Burning's cooldown is shared by the whole team.
        who = "team" if hit.icd_group == "burning" else hit.owner.name
        key = (who, hit.icd, hit.icd_group, column)
        if key not in self.icd:
            self.icd[key] = 0
            self.sim.after(reset - 1, lambda: self.icd.pop(key))
        count = self.icd[key]
        self.icd[key] += 1
        return pattern[min(count, len(pattern) - 1)]

    # --- auras ---------------------------------------------------------------------------

    def aura(self, element):
        """Units of an aura: pyro, hydro, electro, cryo, dendro, frozen, quicken, burning, fuel."""
        shares = self.auras.get(element)
        return max(shares.values()) if shares else 0.0

    def both(self, first, second):
        return first in self.auras and second in self.auras

    def affected_by(self, *elements):
        """Whether any of these is on the target. Frozen counts as Cryo and Burning as Pyro."""
        extra = {"cryo": "frozen", "pyro": "burning", "dendro": "quicken"}
        return any(e in self.auras or extra.get(e) in self.auras for e in elements)

    def contributors(self, *elements):
        return {name for e in elements for name in self.auras.get(e, ())}

    def lose(self, element, units):
        shares = self.auras[element]
        for name in list(shares):
            shares[name] -= units
            if shares[name] <= EMPTY:
                del shares[name]
        if not shares:
            del self.auras[element]

    def consume(self, hit, factor, *elements):
        """React with these auras. Each unit of the hit removes `factor` units of aura.

        Returns how much of the hit's own gauge was used.
        """
        used = 0.0
        for element in elements:
            if element in self.auras:
                removed = min(hit.gauge * factor, self.aura(element))
                self.lose(element, removed)
                used = max(used, removed)
        return used / factor

    def spend(self, hit, gauge):
        hit.gauge = max(0.0, hit.gauge - gauge)

    def attach(self, element, gauge, name):
        """Leave an element on the target. New auras keep 80% of their gauge."""
        units, duration = 0.8 * gauge, 150 * gauge + 420
        if element == "pyro":                      # only Pyro takes the newer decay rate
            self.attach_if_stronger("pyro", units, duration, name)
        elif element in self.auras:
            shares = self.auras[element]
            shares[name] = max(units, shares.get(name, 0.0))
        else:
            self.auras[element], self.decay[element] = {name: units}, units / duration

    def attach_if_stronger(self, element, units, duration, name):
        if units >= self.aura(element):
            self.auras.setdefault(element, {})[name] = units
            self.decay[element] = units / duration

    # --- which reaction happens ------------------------------------------------------------

    def react(self, hit):
        """Try each reaction the element can trigger, in the game's order."""
        for reaction in REACTION_ORDER[hit.element]:
            if hit.gauge <= EMPTY or not self.auras:
                break
            reaction(self, hit)

    def announce(self, name, hit, element=None, attaches=False):
        """Record a reaction. Normally the hit's element is then used up instead of attaching."""
        hit.reactions.append(name)
        hit.reacted = hit.reacted or not attaches
        self.sim.emit("reaction", name, hit)
        if name in ("swirl", "stellar-swirl"):
            self.sim.emit("swirl", hit, element)

    def reaction_hit(self, name, owner, delay, element=None, every=6):
        """Deal a reaction's own damage, at most once per `every` frames."""
        key = f"{name} {element}" if element else name
        if self.sim.now >= self.reaction_ready.get(key, 0):
            self.reaction_ready[key] = self.sim.now + every
            self.sim.transformative(name, owner, delay, element)
            return True
        return False

    def aggravate(self, hit):
        self._catalyze(hit, "aggravate")

    def spread(self, hit):
        self._catalyze(hit, "spread")

    def _catalyze(self, hit, name):
        if "quicken" in self.auras:
            owner = hit.owner
            self.announce(name, hit, attaches=True)
            hit.flat += CATALYZE[name] * LEVEL_DAMAGE[owner.level - 1] * (
                1 + catalyze_bonus(owner.stat("em")) + owner.stat(name + "%"))

    def overload(self, hit):
        others = ("pyro", "burning") if hit.element == "electro" else ("electro",)
        if any(e in self.auras for e in others):
            self.spend(hit, self.consume(hit, 1, *others))
            self.check_burning()
            self.announce("overload", hit)
            self.reaction_hit("overload", hit.owner, 1)

    def superconduct(self, hit):
        other = "cryo" if hit.element == "electro" else "electro"
        if "frozen" not in self.auras and other in self.auras:
            self.spend(hit, self.consume(hit, 1, other))
            self._superconduct(hit)

    def superconduct_frozen(self, hit):
        if "frozen" in self.auras:
            self.spend(hit, self.consume(hit, 1, "cryo"))
            if hit.gauge > EMPTY:
                self.consume(hit, 1, "frozen")
            hit.gauge = 0.0
            self._superconduct(hit)

    def _superconduct(self, hit):
        if "stellar" in self.sim.enabled:
            self.announce("stellar-conduct", hit)
            self.sim.special.stellar_conduct()
        else:
            self.announce("superconduct", hit)
            self.reaction_hit("superconduct", hit.owner, 1)
            self.lower_res("superconduct", "physical", 0.40, 12 * 60)

    def vaporize(self, hit):
        if hit.element == "pyro":
            if "hydro" not in self.auras or "frozen" in self.auras:
                return
            self.spend(hit, self.consume(hit, 0.5, "hydro"))
            hit.amplify = 1.5
        else:
            if not self.affected_by("pyro"):
                return
            self.spend(hit, self.consume(hit, 2, "pyro", "burning"))
            hit.amplify = 2.0
            self.check_burning()
        self.announce("vaporize", hit)

    def melt(self, hit):
        if hit.element == "pyro":
            if not self.affected_by("cryo"):
                return
            self.spend(hit, self.consume(hit, 2, "cryo", "frozen"))
            hit.amplify = 2.0
        else:
            if not self.affected_by("pyro"):
                return
            self.spend(hit, self.consume(hit, 0.5, "pyro", "burning"))
            hit.amplify = 1.5
            self.check_burning()
        self.announce("melt", hit)

    def freeze_reaction(self, hit):
        other = "cryo" if hit.element == "hydro" else "hydro"
        if other not in self.auras:
            return
        names = list(self.auras["cryo"]) if hit.element == "hydro" else [hit.owner.name]
        used = min(self.aura(other), hit.gauge)
        self.lose(other, used)
        self.spend(hit, used)
        if self.freezable:
            shares = self.auras.setdefault("frozen", {})
            for name in names:
                shares[name] = max(2 * used, shares.get(name, 0.0))
        self.announce("freeze", hit)

    def shatter(self, hit):
        """A heavy hit or Geo breaks Frozen."""
        if "frozen" in self.auras and (hit.blunt or hit.element == "geo"):
            del self.auras["frozen"]
            self.sim.emit("reaction", "shatter", hit)
            self.reaction_hit("shatter", hit.owner, 0, every=12)

    def electro_charge(self, hit):
        other = "electro" if hit.element == "hydro" else "hydro"
        if "frozen" in self.auras or other not in self.auras:
            return
        if not hit.reacted:
            self.attach(hit.element, hit.gauge, hit.owner.name)
        if "lunar-charged" in self.sim.enabled:
            self.announce("lunar-charged", hit)
            self.sim.special.lunar_charged(hit.owner)
            return
        self.announce("electro-charged", hit)
        started = self.charged is None
        self.charged = self.sim.transformative_hit("electro-charged", hit.owner)
        if started:
            self.charged_run += 1
            run = self.charged_run
            self._charged_hit(10)
            self.sim.after(70, lambda: self._charged_tick(run))

    def _charged_tick(self, run):
        """Electro-Charged hits every second for as long as both elements are there."""
        if self.charged and run == self.charged_run and self.both("electro", "hydro"):
            self._charged_hit(0)
            self.sim.after(60, lambda: self._charged_tick(run))

    def _charged_hit(self, delay):
        def use_up():                              # each hit that lands uses 0.4U of both elements
            for element in ("electro", "hydro"):
                if element in self.auras:
                    self.lose(element, 0.4)

        def landed(hit):
            if hit.amount and self.both("electro", "hydro"):
                self.sim.after(6, use_up)
        hit = self.charged.copy()
        hit.on_damage = (landed,)
        self.sim.hit(hit, delay)

    def quicken(self, hit):
        other = "dendro" if hit.element == "electro" else "electro"
        if other not in self.auras:
            return
        used = self.consume(hit, 1, *(("dendro", "fuel") if other == "dendro" else ("electro",)))
        self.spend(hit, used)
        self.announce("quicken", hit)
        self.attach_if_stronger("quicken", used, 300 * used + 360, hit.owner.name)
        if "hydro" in self.auras:
            self.sim.after(0, lambda: self._quicken_bloom(hit))

    def _quicken_bloom(self, hit):
        if self.both("quicken", "hydro"):
            available = self.aura("quicken")
            used = min(2 * available, self.aura("hydro"))
            self.lose("hydro", used)
            self.lose("quicken", used / 2)
            self._bloomed(hit)

    def bloom(self, hit):
        if hit.element == "hydro":
            if not any(e in self.auras for e in ("dendro", "quicken", "fuel")):
                return
            self.spend(hit, self.consume(hit, 0.5, "dendro", "fuel", "quicken"))
        else:
            if "hydro" not in self.auras:
                return
            self.spend(hit, self.consume(hit, 2, "hydro"))
        self._bloomed(hit)

    def _bloomed(self, hit):
        self.announce("lunar-bloom" if "lunar-bloom" in self.sim.enabled else "bloom", hit)
        self.sim.special.grow_core(hit.owner)

    def burn(self, hit):
        dendro = self.aura("dendro")
        if hit.element == "pyro":
            if not self.affected_by("dendro"):
                return
        else:
            if not self.affected_by("pyro"):
                return
            dendro = max(dendro, 0.8 * hit.gauge)
        if "fuel" not in self.auras:
            self._add_fuel(max(dendro, self.aura("quicken")), 1, hit.owner.name)
            self.auras["burning"] = {hit.owner.name: 2.0}
            self.announce("burning", hit, attaches=True)
            started = self.burning is None
            self.burning = self.sim.transformative_hit("burning", hit.owner, gauge=1)
            if started:
                self.burning_run += 1
                run = self.burning_run
                self.after(15, lambda: self._burning_tick(run, 1))
            return
        if hit.element == "dendro":
            self._add_fuel(hit.gauge, 0.8, hit.owner.name)
        self.burning = self.sim.transformative_hit("burning", hit.owner, gauge=1)

    def _add_fuel(self, gauge, share, name):
        self.auras["fuel"] = {name: share * gauge}
        self.decay["fuel"] = max(share * gauge / (150 * gauge + 420), FREEZE_DECAY)

    def _burning_tick(self, run, number):
        """Burning ticks every 0.25 s for as long as there is fuel. The ninth tick is skipped."""
        if run != self.burning_run or self.burning is None or not self.both("fuel", "burning"):
            return
        if number != 9:
            self.sim.hit(self.burning.copy())
        self.after(15, lambda: self._burning_tick(run, number + 1))

    def check_burning(self):
        """Stop Burning once another reaction has used up its Pyro."""
        if "fuel" in self.auras and "burning" not in self.auras:
            self.burning = None
            del self.auras["fuel"]

    def swirl(self, hit):
        """Anemo spreads each element it can still reach: half its own gauge, one after another."""
        for element in ("electro", "pyro", "hydro", "cryo", "frozen"):
            if element not in self.auras or hit.gauge <= EMPTY:
                continue
            stellar = element in ("cryo", "frozen") and "stellar" in self.sim.enabled
            if stellar:                            # contributors are read before the aura shrinks
                self.announce("stellar-swirl", hit, "cryo")
                self.sim.special.stellar_swirl(hit.owner, self.contributors(element))
            self.spend(hit, self.consume(hit, 0.5, *(("pyro", "burning") if element == "pyro"
                                                     else (element,))))
            if element == "pyro":
                self.check_burning()
            if not stellar:
                spread = "cryo" if element == "frozen" else element
                self.announce("swirl", hit, spread)
                if self.reaction_hit("swirl", hit.owner, 1, spread) and spread in ("pyro", "electro"):
                    self.sim.after(5, lambda e=spread: self.sim.special.touch_cores(hit.owner, e))

    def crystallize(self, hit):
        for element in ("electro", "hydro", "cryo", "pyro", "frozen"):
            if hit.gauge <= EMPTY:
                return
            if element == "hydro" and "hydro" in self.auras and "lunar-crystallize" in self.sim.enabled:
                names = self.contributors("hydro") | {hit.owner.name}
                self.announce("lunar-crystallize", hit)
                self.sim.special.lunar_crystallize(hit.owner, names)
                self.spend(hit, self.consume(hit, 0.5, "hydro"))
                continue
            present = element in self.auras or element == "pyro" and "burning" in self.auras
            if not present or self.sim.now < self.reaction_ready.get("crystallize", 0):
                continue
            self.reaction_ready["crystallize"] = self.sim.now + 60
            self.spend(hit, self.consume(hit, 0.5, *(("pyro", "burning") if element == "pyro"
                                                     else (element,))))
            self.announce("crystallize", hit)
            self.sim.emit("crystallize", hit, "cryo" if element == "frozen" else element)
            if element == "pyro":
                self.check_burning()


REACTION_ORDER = {
    "electro": (Enemy.aggravate, Enemy.overload, Enemy.electro_charge, Enemy.superconduct_frozen,
                Enemy.superconduct, Enemy.quicken),
    "pyro": (Enemy.overload, Enemy.vaporize, Enemy.melt, Enemy.burn),
    "cryo": (Enemy.superconduct, Enemy.melt, Enemy.freeze_reaction),
    "hydro": (Enemy.vaporize, Enemy.freeze_reaction, Enemy.bloom, Enemy.electro_charge),
    "anemo": (Enemy.swirl,),
    "geo": (Enemy.crystallize,),
    "dendro": (Enemy.spread, Enemy.quicken, Enemy.burn, Enemy.bloom),
}
