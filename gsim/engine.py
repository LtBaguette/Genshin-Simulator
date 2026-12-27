"""The fight itself: a 60 FPS clock, hits, buffs, auras, energy and cooldowns.

Everything here is independent of any one character. Character kits live in gsim/kits/ and
call `sim.hit(...)`, `sim.after(...)`, `character.buff(...)` and so on.

Times are in frames (60 per second). Percentages are fractions here (0.466, not 46.6).
"""
import heapq
import json
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

FOREVER = math.inf
LEVEL_DAMAGE = json.loads((Path(__file__).parent / "data/reaction_levels.json").read_text())

# Internal cooldown groups: (reset time, which hits apply their element, which hits deal damage).
# After the last entry in a pattern, its final value repeats.
ICD_GROUPS = {
    "standard": (150, [1, 0, 0] * 8, [1]),
    "swirl": (30, [1], [1, 1, 0]),
    "durin white dragon": (90, [1, 0], [1]),
    "durin dark dragon": (120, [1, 0], [1]),
    "durin dark skill": (18, [1, 0, 0], [1]),
}

TALENT_TAGS = {"normal", "charge", "plunge", "skill", "burst"}


class UnsupportedMechanic(Exception):
    """The fight reached something the simulator does not model yet."""


class Timeline:
    """Callbacks waiting for their frame, run in order of (frame, order added)."""

    def __init__(self):
        self.queue = []
        self.count = 0

    def add(self, frame, callback):
        heapq.heappush(self.queue, (frame, self.count, callback))
        self.count += 1

    def run(self, now):
        while self.queue and self.queue[0][0] <= now:
            heapq.heappop(self.queue)[2]()

    def shift(self, frames):
        self.queue = [(frame + frames, order, callback) for frame, order, callback in self.queue]


@dataclass(slots=True)
class Buff:
    """Stats added while active. `stats` is a dict, or a function returning a dict or None.

    With `applies`, the buff only counts for hits where applies(hit) is true.
    `converted` marks stats derived from another character's stats; the game does not let
    those feed further conversions.
    """
    until: float
    stats: object
    applies: object = None
    converted: bool = False
    hitlag: bool = True


class Cooldown:
    """A cooldown with one or more charges that refill one after another."""

    def __init__(self, owner, charges=1):
        self.owner = owner
        self.charges = charges
        self.waiting = []
        self.started = 0

    def update(self, now):
        while self.waiting and now >= self.started + self.waiting[0]:
            self.started += self.waiting.pop(0)
            self.charges += 1

    def use(self, now, duration):
        self.update(now)
        if not self.waiting:
            self.started = now
        self.waiting.append(self.owner.shorten(duration))
        self.charges -= 1

    def ready(self, now):
        self.update(now)
        return self.charges > 0

    def finish_one(self, now):
        self.update(now)
        if self.waiting:
            self.waiting.pop(0)
            self.charges += 1
            self.started = now

    def reduce(self, now, frames):
        self.update(now)
        if not self.waiting:
            return
        left = self.started + self.waiting[0] - now
        if frames >= left:
            self.finish_one(now)
        else:
            self.waiting[0] = left - frames
            self.started = now

    def restart(self, now, duration):
        """Empty every charge; whichever charge was refilling starts over."""
        self.update(now)
        if self.waiting:
            self.waiting = self.waiting[1:] + [self.owner.shorten(duration)]
            self.started = now
        while self.charges:
            self.use(now, duration)


@dataclass(slots=True)
class Hit:
    """One instance of damage."""
    owner: "Character"
    name: str
    element: str
    multiplier: float = 0.0          # share of ATK, 1.0 = 100%
    tag: str = "other"               # normal, charge, skill, burst, swirl or other
    gauge: float = 0.0               # elemental units applied, usually 1
    icd: str | None = None           # hits sharing this name share an internal cooldown
    icd_group: str = "standard"
    flat: float = 0.0
    ignore_def: float = 0.0
    hitlag: float = 0.0              # seconds the attacker and target freeze
    hitlag_factor: float = 0.01
    heavy_target: bool = False       # freeze 0.06 s longer on targets that don't stagger
    special: bool = False            # counts for bonuses that name Varka's special attacks
    on_damage: tuple = ()
    stats: dict | None = None        # the attacker's stats, filled in when snapshotted
    reaction: str = ""


@dataclass(slots=True)
class Action:
    """What pressing a button did: when each next input is allowed, and when to look for it."""
    kind: str
    cancels: object                  # {"N": 20, ..., "*": 40}, or a function of the next kind
    decide_at: float                 # earliest frame at which the next action is chosen
    length: float                    # the character is idle after this
    passed: float = 0
    on_time: list = field(default_factory=list)

    def cancel_frame(self, following):
        if callable(self.cancels):
            return self.cancels(following)
        return self.cancels.get(following, self.cancels["*"])


class Character:
    """Base class for kits. A kit sets the class fields and defines the action methods."""

    name = element = weapon_type = ""
    energy_cost = 60
    normal_hits = 1
    implemented_constellations = 0
    skill_constellation, burst_constellation = 3, 5   # which constellation adds 3 levels
    hexerei = False

    def __init__(self, sim, build):
        if build.constellation > self.implemented_constellations:
            raise UnsupportedMechanic(
                f"{self.name} is only implemented up to C{self.implemented_constellations}, "
                f"but the team file asks for C{build.constellation}")
        self.sim, self.build = sim, build
        self.level, self.constellation = build.level, build.constellation
        self.base_atk = build.base_atk
        self.base_stats = build.stats
        self.energy = self.energy_cost
        self.buffs = {}
        self.statuses = {}           # name -> [end frame, is it extended by hitlag]
        self.timeline = Timeline()
        self.frozen = 0
        self.combo = 0
        self.skill_cd, self.burst_cd = Cooldown(self), Cooldown(self)
        self.energy_since_burst = [0.0, 0.0]     # flat, and particles before Energy Recharge
        self.er_needed = 0.0
        self.has_burst = False
        self.energy_chance = self.first_energy_chance

    def start(self):
        """Called once after the whole team exists. Kits subscribe to events here."""

    # --- numbers -----------------------------------------------------------------------

    def talent(self, kind, param):
        level = self.build.talents[("normal", "skill", "burst").index(kind)]
        if kind == "skill" and self.constellation >= self.skill_constellation:
            level += 3
        if kind == "burst" and self.constellation >= self.burst_constellation:
            level += 3
        return self.build.talent_data[kind]["params"][str(param)][level - 1]

    def stat(self, name, conversions=True):
        total = self.base_stats.get(name, 0.0)
        now = self.sim.now
        for buff in self.buffs.values():
            if buff.until > now and buff.applies is None and (conversions or not buff.converted):
                stats = buff.stats() if callable(buff.stats) else buff.stats
                if stats:
                    total += stats.get(name, 0.0)
        return total

    def atk(self, conversions=True):
        return (self.base_atk * (1 + self.stat("atk%", conversions))
                + self.stat("atk", conversions))

    def snapshot(self):
        total = dict(self.base_stats)
        now = self.sim.now
        for buff in self.buffs.values():
            if buff.until > now and buff.applies is None:
                stats = buff.stats() if callable(buff.stats) else buff.stats
                for name, value in (stats or {}).items():
                    total[name] = total.get(name, 0.0) + value
        return total

    # --- buffs and timers --------------------------------------------------------------

    def buff(self, name, duration, stats, **options):
        self.buffs[name] = Buff(self.sim.now + duration, stats, **options)

    def has_buff(self, name):
        return name in self.buffs and self.buffs[name].until > self.sim.now

    def set_status(self, name, duration, hitlag=True):
        self.statuses[name] = [self.sim.now + duration, hitlag]

    def has_status(self, name):
        return name in self.statuses and self.statuses[name][0] > self.sim.now

    def once_every(self, name, duration, hitlag=True):
        """True if `name` is off cooldown, and puts it on cooldown."""
        if self.has_status(name):
            return False
        self.set_status(name, duration, hitlag)
        return True

    def after(self, delay, callback):
        """Run later on this character's own clock, which hitlag pauses."""
        if delay <= 0:
            callback()
        else:
            self.timeline.add(self.sim.now + delay, callback)

    def freeze(self, frames):
        extra = max(frames, self.frozen) - self.frozen
        self.frozen += extra
        now = self.sim.now
        for buff in self.buffs.values():
            if buff.hitlag and buff.until > now:
                buff.until += extra
        for status in self.statuses.values():
            if status[1] and status[0] > now:
                status[0] += extra
        self.timeline.shift(extra)

    def shorten(self, cooldown):
        """Cooldown length after Skill and Burst cooldown reduction."""
        return int(cooldown * (1 - self.stat("cdr")))

    # --- energy ------------------------------------------------------------------------

    @property
    def first_energy_chance(self):
        return 0.10 if self.weapon_type == "sword" else 0.0

    @property
    def energy_chance_step(self):
        return {"sword": 0.05, "claymore": 0.10, "polearm": 0.04, "bow": 0.05,
                "catalyst": 0.10}[self.weapon_type]

    def gain_energy(self, amount):
        self.energy = min(self.energy + amount, self.energy_cost)
        self.energy_since_burst[0] += amount

    def catch_particles(self, count, element, on_field, party_size):
        value = {self.element: 3, "clear": 2}.get(element, 1) * count
        if not on_field:
            value *= 1 - 0.1 * party_size
        self.energy_since_burst[1] += value
        self.energy = min(self.energy + value * self.stat("er"), self.energy_cost)

    def spend_energy(self, delay):
        if self.has_burst:
            flat, particles = self.energy_since_burst
            if particles:
                self.er_needed = max(self.er_needed, (self.energy_cost - flat) / particles)
        self.has_burst = True

        def drain():
            self.energy = 0.0
            self.energy_since_burst = [0.0, 0.0]
        self.sim.after(delay, drain)

    # --- actions -----------------------------------------------------------------------

    def why_not_ready(self, kind):
        """None if the action can be used now, else the reason it can't."""
        now = self.sim.now
        if kind == "E" and not self.skill_cd.ready(now):
            return "cooldown"
        if kind == "Q":
            if self.energy < self.energy_cost - 1e-9:
                return "energy"
            if not self.burst_cd.ready(now):
                return "cooldown"
        if kind == "C!" and not self.empowered_charge_ready():
            return "no empowered charge"
        if kind == "C" and self.sim.stamina < self.stamina_cost():
            return "stamina"
        return None

    def empowered_charge_ready(self):
        return False

    def charge_stamina(self):
        """Stamina a Charged Attack costs before reductions."""
        return 50

    def stamina_cost(self):
        return self.charge_stamina() * (1 + self.stat("stamina%"))

    def next_combo_hit(self):
        """Index of this Normal Attack in the string, and move to the next one."""
        index = self.combo
        self.combo = (self.combo + 1) % self.normal_hits
        return index

    def sped_up(self, cancels, windup=0):
        """Normal Attack cancel frames after ATK SPD. The windup is not sped up."""
        speed = min(self.stat("speed"), 0.6)
        speed = min(speed, 0.1 + (speed - 0.1) / 2)
        return {k: v - int(speed * v) + windup for k, v in cancels.items()}

    def _missing(self, what):
        raise UnsupportedMechanic(f"{self.name}: {what} is not implemented")

    def attack(self):
        self._missing("Normal Attack")

    def charge(self):
        self._missing("Charged Attack")

    def skill(self):
        self._missing("Elemental Skill")

    def burst(self):
        self._missing("Elemental Burst")


class Enemy:
    """One target: its auras, resistances and internal cooldown counters."""

    def __init__(self, sim, level, resistances):
        self.sim, self.level, self.resistances = sim, level, resistances
        self.res_changes = {}        # name -> [end frame, element, amount]
        self.auras = {}              # element -> [units left, units lost per frame]
        self.icd = {}
        self.frozen = 0
        self.swirl_ready = {}

    def tick(self):
        if self.frozen > 0:
            self.frozen -= 1
            return
        for element in list(self.auras):
            aura = self.auras[element]
            aura[0] -= aura[1]
            if aura[0] <= 1e-9:
                del self.auras[element]

    def freeze(self, frames):
        extra = max(frames, self.frozen) - self.frozen
        self.frozen += extra
        for change in self.res_changes.values():
            if change[0] > self.sim.now:
                change[0] += extra

    def lower_res(self, name, element, amount, duration):
        self.res_changes[name] = [self.sim.now + duration, element, -amount]

    def resistance(self, element):
        now = self.sim.now
        return self.resistances[element] + sum(
            amount for end, changed, amount in self.res_changes.values()
            if changed == element and end > now)

    def passes_icd(self, hit, column):
        """1 if internal cooldown lets this hit through, else 0. Counts the hit.

        column 1 is the pattern for applying the element, column 2 the one for dealing damage.
        """
        if hit.icd is None:
            return 1
        reset, *patterns = ICD_GROUPS[hit.icd_group]
        pattern = patterns[column - 1]
        key = (hit.owner.name, hit.icd, hit.icd_group, column)
        if key not in self.icd:
            self.icd[key] = 0
            self.sim.after(reset - 1, lambda: self.icd.pop(key))
        count = self.icd[key]
        self.icd[key] += 1
        return pattern[min(count, len(pattern) - 1)]

    # --- elements ----------------------------------------------------------------------

    def react(self, hit):
        others = [e for e in self.auras if e != hit.element]
        if not others:
            return
        if hit.element == "anemo" and others == ["pyro"]:
            self.swirl(hit, "pyro")
        else:
            raise UnsupportedMechanic(
                f"{hit.element} hitting {' + '.join(others)}: only Pyro Swirl is implemented so far")

    def swirl(self, hit, element):
        aura = self.auras[element]
        used = min(hit.gauge * 0.5, aura[0])      # Anemo removes half its own gauge
        aura[0] -= used
        if aura[0] <= 1e-9:
            del self.auras[element]
        hit.gauge -= used / 0.5
        hit.reaction = "swirl"
        self.sim.emit("swirl", hit, element)

        if self.sim.now >= self.swirl_ready.get(element, 0):
            self.swirl_ready[element] = self.sim.now + 6
            owner = hit.owner
            em = owner.stat("em")
            bonus = 16 * em / (2000 + em) + owner.stat("swirl%")
            self.sim.hit(Hit(owner, f"Swirl ({element})", element, tag="swirl",
                             icd=f"swirl {element}", icd_group="swirl", ignore_def=1.0,
                             flat=0.6 * (1 + bonus) * LEVEL_DAMAGE[owner.level - 1],
                             stats={}), 1)

    def attach(self, hit):
        """Leave the hit's element on the target. New auras keep 80% of their gauge."""
        if hit.element in ("anemo", "geo", "physical"):
            return
        units, duration = 0.8 * hit.gauge, 60 * (2.5 * hit.gauge + 7)
        aura = self.auras.get(hit.element)
        if aura is None:
            self.auras[hit.element] = [units, units / duration]
        elif units >= aura[0]:
            aura[0] = units
            if hit.element == "pyro":             # only Pyro also takes the new decay rate
                aura[1] = units / duration


def resistance_multiplier(resistance):
    if resistance < 0:
        return 1 - resistance / 2
    if resistance < 0.75:
        return 1 - resistance
    return 1 / (4 * resistance + 1)


def defense_multiplier(attacker_level, enemy_level, ignored=0.0):
    attacker = attacker_level + 100
    return attacker / (attacker + (enemy_level + 100) * (1 - ignored))


class Sim:
    """One fight from start to finish."""

    MAX_STAMINA = 240

    def __init__(self, team, seed=0, random_crits=False, log=False):
        from .kits import KITS
        from .gear import SETS, WEAPONS
        self.team, self.rng, self.random_crits = team, random.Random(seed), random_crits
        self.now = 0
        self.listeners = defaultdict(list)
        self.timeline = Timeline()
        self.stamina, self.last_stamina_use = self.MAX_STAMINA, -FOREVER
        self.damage = defaultdict(float)          # (character, ability) -> total
        self.hits = defaultdict(int)
        self.waits = defaultdict(int)             # (character, action, reason) -> frames
        self.log = [] if log else None
        self.actions = []                         # (frame, character, action)
        self.rotation_starts = []                 # index into actions where each rotation begins
        self.last_whole = None                    # (frame, damage, hits) when a rotation last ended

        fight = team.fight
        self.enemy = Enemy(self, fight.enemy_level, fight.enemy_res)
        self.characters = [KITS[build.name](self, build) for build in team.builds]
        self.by_name = {c.name: c for c in self.characters}
        self.active = self.by_name[team.rotation.first_character]
        self.action, self.state = None, "idle"
        self.swap_ready = 0
        self.last_energy_proc = -FOREVER

        for character in self.characters:
            WEAPONS[character.build.weapon](self, character, character.build.refinement)
            for name, pieces in character.build.sets.items():
                SETS[name](self, character, pieces)
        self._resonance()
        for character in self.characters:
            character.start()
        self.on("damage", self._energy_from_attacks)
        self.on("swap", self._reset_energy_chances)
        if fight.clear_particles:
            self._schedule_clear_particle()

    # --- plumbing ----------------------------------------------------------------------

    def on(self, event, callback):
        self.listeners[event].append(callback)

    def emit(self, event, *arguments):
        for callback in self.listeners[event]:
            callback(*arguments)

    def after(self, delay, callback):
        """Run later on the world clock, which hitlag does not pause."""
        self.timeline.add(self.now + delay, callback)

    @property
    def hexerei_active(self):
        """The 'Hexerei: Secret Rite' bonus needs two Hexerei characters."""
        return sum(c.hexerei for c in self.characters) >= 2

    def _resonance(self):
        elements = [c.element for c in self.characters]
        if len(elements) == 4 and elements.count("pyro") >= 2:
            for character in self.characters:
                character.buff("Pyro Resonance", FOREVER, {"atk%": 0.25})
        if len(elements) == 4 and elements.count("anemo") >= 2:
            for character in self.characters:
                character.buff("Anemo Resonance", FOREVER, {"cdr": 0.05, "stamina%": -0.15})
        for element in ("hydro", "electro", "cryo", "geo", "dendro"):
            if len(elements) == 4 and elements.count(element) >= 2:
                raise UnsupportedMechanic(f"{element} resonance is not implemented")

    # --- energy ------------------------------------------------------------------------

    def particles(self, count, element, delay=100):
        def arrive():
            for character in self.characters:
                character.catch_particles(count, element, character is self.active,
                                          len(self.characters))
        self.after(delay, arrive)

    def _schedule_clear_particle(self):
        low, high = self.team.fight.clear_particles

        def drop():
            self.particles(1, "clear", 0)
            self._schedule_clear_particle()
        self.after(self.rng.randint(low, high), drop)

    def _energy_from_attacks(self, hit):
        """Normal and Charged Attack hits sometimes give 1 energy; the chance grows on misses."""
        if hit.tag not in ("normal", "charge") or self.now < self.last_energy_proc + 12:
            return
        owner = hit.owner
        if self.rng.random() > owner.energy_chance:
            owner.energy_chance += owner.energy_chance_step
            return
        owner.gain_energy(1)
        owner.energy_chance = owner.first_energy_chance
        self.last_energy_proc = self.now

    def _reset_energy_chances(self, previous, current):
        for character in self.characters:
            character.energy_chance = character.first_energy_chance

    # --- damage ------------------------------------------------------------------------

    def hit(self, hit, delay=0, own_clock=False):
        """Land a hit after `delay` frames. Stats are read when it lands, unless already set.

        own_clock: the delay is part of the character's animation, so hitlag stretches it.
        """
        def land():
            if hit.stats is None:
                hit.stats = hit.owner.snapshot()
            self._land(hit)
        if own_clock:
            hit.owner.after(delay, land)
        elif delay <= 0:
            land()
        else:
            self.after(delay, land)

    def _land(self, hit):
        enemy, owner = self.enemy, hit.owner
        hit.stats = dict(hit.stats)
        deals_damage = enemy.passes_icd(hit, 2)
        if deals_damage:
            self.emit("hit", hit)
        if hit.tag != "swirl":
            for buff in owner.buffs.values():
                if buff.applies and buff.until > self.now and buff.applies(hit):
                    stats = buff.stats() if callable(buff.stats) else buff.stats
                    for name, value in (stats or {}).items():
                        hit.stats[name] = hit.stats.get(name, 0.0) + value

        if hit.gauge > 0:
            hit.gauge *= enemy.passes_icd(hit, 1)
            if hit.gauge > 0 and hit.element != "physical":
                enemy.react(hit)

        amount, details = self._amount(hit)
        amount *= deals_damage

        freeze = hit.hitlag * 60 + (3.6 if hit.heavy_target else 0)
        if freeze > 0:
            enemy.freeze(math.ceil(math.ceil(freeze) * (1 - hit.hitlag_factor)))

        def settle():
            key = (owner.name, hit.name)
            self.damage[key] += amount
            self.hits[key] += 1
            if self.log is not None:
                self.log.append({"time": round(self.now / 60, 3), "character": owner.name,
                                 "ability": hit.name, "element": hit.element,
                                 "damage": round(amount, 1), "reaction": hit.reaction, **details})
            if hit.gauge > 0 and not hit.reaction:
                enemy.attach(hit)
            self.emit("damage", hit)
            for callback in hit.on_damage:
                callback(hit)
        self.after(0, settle)

        if freeze > 0:
            owner.freeze(math.ceil(freeze * (1 - hit.hitlag_factor)))

    def _amount(self, hit):
        """The damage formula for one hit, and its parts for the log."""
        stats, owner = hit.stats, hit.owner
        atk = owner.base_atk * (1 + stats.get("atk%", 0)) + stats.get("atk", 0)
        bonus = stats.get(hit.element + "%", 0) + stats.get("dmg%", 0)
        rate, crit_damage = min(max(stats.get("cr", 0), 0), 1), stats.get("cd", 0)
        defense = defense_multiplier(owner.level, self.enemy.level, hit.ignore_def)
        resistance = resistance_multiplier(self.enemy.resistance(hit.element))
        if self.random_crits:
            crit = 1 + crit_damage if self.rng.random() < rate else 1.0
        else:
            crit = 1 + rate * crit_damage
        amount = (hit.multiplier * atk + hit.flat) * (1 + bonus) * crit * defense * resistance
        if self.log is None:
            return amount, None
        return amount, {
            "talent %": round(hit.multiplier * 100, 2), "ATK": round(atk, 1),
            "flat damage": round(hit.flat, 1), "DMG bonus %": round(bonus * 100, 1),
            "CRIT rate %": round(rate * 100, 1), "CRIT DMG %": round(crit_damage * 100, 1),
            "crit multiplier": round(crit, 4), "DEF multiplier": round(defense, 4),
            "RES multiplier": round(resistance, 4)}

    # --- the clock and player input ------------------------------------------------------

    def run(self):
        """Play the rotation until time runs out. Returns self."""
        end = self.team.fight.duration
        plan = self.team.rotation.play(self)
        pending = next(plan, None)
        while self.now < end:
            self._tick()
            if pending is None and self._can_decide():
                pending = next(plan, None)
            if pending is not None and self._try(*pending):
                pending = None
        return self

    def _can_decide(self):
        return self.action is None or self.action.passed >= self.action.decide_at

    def _tick(self):
        self.now += 1
        now = self.now
        self.enemy.tick()
        if self.stamina < self.MAX_STAMINA and now - self.last_stamina_use > 90:
            self.stamina = min(self.stamina + 25 / 60, self.MAX_STAMINA)
        action = self.action
        if action is not None:
            if self.active.frozen <= 0 or action.kind == "swap":
                action.passed += 1
            for item in [i for i in action.on_time if i[0] <= action.passed]:
                action.on_time.remove(item)
                item[1]()
            if action.passed > action.length:
                self.action, self.state = None, "idle"
        for character in self.characters:
            if character.frozen > 0:
                character.frozen -= 1
            character.timeline.run(now)
        self.timeline.run(now)

    def _animation_allows(self, kind):
        action = self.action
        if action is None:
            return True
        if self.active.frozen > 0 and action.kind != "swap":
            return False
        wait = 0 if action.kind == "swap" else self.team.fight.human_delay
        return action.passed >= action.cancel_frame("swap" if kind[0] in "sW" else kind[0]) + wait

    def _try(self, character, kind):
        """Start the action, or the swap it needs first. True once the action itself started."""
        if character is not self.active:
            if not self._animation_allows("swap"):
                return False
            if self.now < self.swap_ready:
                self.waits[character.name, "swap", "swap cooldown"] += 1
                return False
            self._swap_to(character)
            return False
        if not self._animation_allows(kind):
            return False
        reason = character.why_not_ready(kind)
        if reason:
            self.waits[character.name, kind, reason] += 1
            return False

        if kind[0] == "W":
            frames = int(kind[1:])
            self.actions.append((self.now, character.name, kind))
            self.action, self.state = Action("W", {"*": frames}, frames, frames), "idle"
            return True
        kind = kind[0]                            # "C!" is pressed like any Charged Attack
        if kind == "C":
            self.stamina -= character.stamina_cost()
            self.last_stamina_use = self.now      # even a free one pauses regeneration, as in gcsim
        self.emit("action", character, kind)
        method = {"N": character.attack, "C": character.charge,
                  "E": character.skill, "Q": character.burst}[kind]
        self.actions.append((self.now, character.name, kind))
        self.action = method()
        self.state = kind
        if kind != "N":
            for each in self.characters:
                each.combo = 0
        return True

    def _swap_to(self, character):
        delay = self.team.fight.swap_delay

        def arrive():
            previous, self.active = self.active, character
            self.swap_ready = self.now + 60
            for each in self.characters:
                each.combo = 0
            self.emit("swap", previous, character)
        self.action = Action("swap", {"*": delay}, delay, delay, on_time=[(delay, arrive)])
        self.state = "swap"
