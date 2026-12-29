"""The fight itself: a 60 FPS clock, hits, buffs, auras, energy and cooldowns.

Everything here is independent of any one character. Character kits live in gsim/kits/ and
call `sim.hit(...)`, `sim.after(...)`, `character.buff(...)` and so on.

Times are in frames (60 per second). Percentages are fractions here (0.466, not 46.6).
"""
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field, replace

from . import formulas, nightsoul
from .enemy import Enemy
from .errors import RotationError, UnsupportedMechanic
from .special import Special
from .timeline import Timeline

FOREVER = math.inf

TALENT_TAGS = {"normal", "charge", "plunge", "skill", "burst"}
LIYUE = {"hutao", "lanyan", "pingmo", "xiangling", "xingqiu", "yelan", "zhongli"}      # of those we have
PLUNGES = {"PL": "a low Plunging Attack", "PH": "a high Plunging Attack"}
STELLAR_TAGS = {"stellar-conduct", "stellar-swirl"}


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
    """One instance of damage.

    kind decides the formula: "talent" for ordinary hits, "direct" for talents that deal Stellar
    or Lunar reaction damage (the tag says which), "reaction" for damage already worked out.
    """
    owner: "Character"
    name: str
    element: str
    multiplier: float = 0.0          # share of the scaling stat, 1.0 = 100%
    tag: str = "other"               # normal, charge, plunge, skill, burst, other or a reaction
    gauge: float = 0.0               # elemental units applied, usually 1
    icd: str | None = None           # hits sharing this name share an internal cooldown
    icd_group: str = "standard"
    flat: float = 0.0
    ignore_def: float = 0.0
    hitlag: float = 0.0              # seconds the attacker and target freeze
    hitlag_factor: float = 0.01
    heavy_target: bool = False       # freeze 0.06 s longer on targets that don't stagger
    spares_owner: bool = False       # hitlag stops only the target, not the attacker
    special: bool = False            # counts for bonuses that name Varka's special attacks
    on_damage: tuple = ()
    stats: dict | None = None        # the attacker's stats, filled in when snapshotted
    scaling: str = "atk"             # atk, hp, def or em
    kind: str = "talent"
    blunt: bool | None = None        # shatters Frozen. None: plunges, and claymore attacks
    single: bool = False             # can't reach Dendro Cores next to the target
    extra: dict = field(default_factory=dict)           # stats from buffs limited to such hits
    amplify: float = 1.0             # Vaporize or Melt
    reacted: bool = False            # a reaction used up the element
    reactions: list = field(default_factory=list)
    amount: float = 0.0              # damage dealt

    def copy(self):
        stats = None if self.stats is None else dict(self.stats)
        return replace(self, stats=stats, extra={}, reactions=[])


@dataclass(slots=True)
class Action:
    """What pressing a button did: when each next input is allowed, and when to look for it."""
    kind: str
    cancels: object                  # {"N": 20, ..., "*": 40}, or a function of the next kind
    decide_at: float                 # earliest frame at which the next action is chosen
    length: float                    # the character is idle after this
    through_hitlag: tuple = ()       # next inputs whose wait goes on during hitlag
    passed: float = 0
    elapsed: float = 0               # like passed, but counting hitlag too
    on_time: list = field(default_factory=list)

    def cancel_frame(self, following):
        if callable(self.cancels):
            return self.cancels(following)
        if following == "J" and "J" not in self.cancels:
            following = "D"                            # jumps and dashes cut animations equally short
        return self.cancels.get(following, self.cancels["*"])


class Character:
    """Base class for kits. A kit sets the class fields and defines the action methods."""

    name = element = weapon_type = ""
    energy_cost = 60
    normal_hits = 1
    implemented_constellations = 0
    skill_constellation, burst_constellation = 3, 5   # which constellation adds 3 levels
    hexerei = False
    accord_sides = ()                # "yang", "yin" or both, for characters the 7.4 beta changes
    particle_delay = 100             # frames until dropped particles arrive
    first_attack_delay = 0           # frames until the first Normal Attack of a string calls sword waves
    known_statuses = ()              # statuses that TOML effects may name in "while"
    # The frames of a jump at which plunges work, such as {"PL": 5, "PH": 9}. Only tall characters can
    # plunge from a normal jump. A high jump needs the status "high-jump", which others have to give.
    normal_jump, high_jump = {}, {}
    airborne = {}                    # the plunges the current jump allows
    enables = ()                     # reactions this character unlocks, such as "stellar"
    start_hp = 1.0                   # share of Max HP at the start of the fight

    def __init__(self, sim, build):
        if build.constellation > self.implemented_constellations:
            raise UnsupportedMechanic(
                f"{self.name} is only implemented up to C{self.implemented_constellations}, "
                f"but the team file asks for C{build.constellation}")
        self.sim, self.build = sim, build
        self.level, self.constellation = build.level, build.constellation
        self.base_atk, self.base_hp, self.base_def = build.base_atk, build.base_hp, build.base_def
        self.base_stats = build.stats
        self.energy = self.energy_cost
        self.hp_share = self.start_hp            # of Max HP, and stays the same when Max HP changes
        self.buffs = {}
        self.statuses = {}           # name -> [end frame, is it extended by hitlag]
        self.timeline = Timeline()
        # Used by effects written in TOML.
        self.effect_runs, self.effect_stacks, self.effect_ends = {}, {}, {}
        self.effect_stats = {}
        self.absorbed = None
        self.infusions = {}          # name -> [end frame, element, tags]
        self.frozen = 0
        self.combo = 0
        self.dash_cd_end, self.dash_locked = 0, False
        self.skill_cd, self.burst_cd = Cooldown(self), Cooldown(self)
        self.energy_since_burst = [0.0, 0.0]     # flat, and particles before Energy Recharge
        self.er_needed = 0.0
        self.has_burst = False
        self.energy_chance = self.first_energy_chance

    def start(self):
        """Called once after the whole team exists. Kits subscribe to events here."""

    @property
    def enlightened(self):
        return bool(self.accord_sides) and self.sim.version != "live"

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

    def total(self, name, stats=None, conversions=True):
        """Total ATK, HP or DEF, or any other stat. From a snapshot if `stats` is given."""
        def read(stat):
            return stats.get(stat, 0.0) if stats is not None else self.stat(stat, conversions)
        base = {"atk": self.base_atk, "hp": self.base_hp, "def": self.base_def}.get(name)
        return read(name) if base is None else base * (1 + read(name + "%")) + read(name)

    def atk(self, conversions=True):
        return self.total("atk", conversions=conversions)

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

    def infuse(self, name, element, duration, tags=("normal", "charge", "plunge")):
        """Turn Physical attacks into an element for a while. Bows and catalysts can't be infused."""
        if self.weapon_type in ("bow", "catalyst"):
            return
        self.infusions[name] = [self.sim.now + duration, element, tags]

    def infusion(self, tag):
        found = {element for end, element, tags in self.infusions.values()
                 if end > self.sim.now and tag in tags}
        if len(found) > 1:
            raise UnsupportedMechanic(f"{self.name} is infused with {' and '.join(sorted(found))} "
                                      "at once. Which one wins is not modelled")
        return found.pop() if found else None

    @property
    def radiance(self):
        """Which Stellar reaction this character's talents currently follow, or None."""
        if self.has_buff("Polestar Field"):
            return "stellar-conduct"
        return "stellar-swirl" if self.has_status("stellar swirl radiance") else None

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
        for infusion in self.infusions.values():
            if infusion[0] > now:
                infusion[0] += extra
        if self.dash_cd_end > now:
            self.dash_cd_end += extra
        self.timeline.shift(extra)

    def shorten(self, cooldown):
        """Cooldown length after Skill and Burst cooldown reduction."""
        return int(cooldown * (1 - self.stat("cdr")))

    # --- HP ----------------------------------------------------------------------------

    @property
    def hp(self):
        return self.hp_share * self.total("hp")

    def heal(self, target, amount):
        """Heal someone. Bonuses are added here. Emits "heal", also when the target has full HP."""
        amount *= 1 + self.stat("healing%") + target.stat("healing received%")
        gained = target._change_hp(amount)
        self.sim.emit("heal", self, target, amount, gained)

    def lose_hp(self, amount):
        if amount >= self.hp:
            raise UnsupportedMechanic(f"{self.name} would lose their last HP. Falling is not modelled")
        self._change_hp(-amount)

    def _change_hp(self, amount):
        """Emits "hp" with the HP gained or lost, unless nothing changed."""
        before, max_hp = self.hp_share, self.total("hp")
        self.hp_share = min(1.0, before + amount / max_hp)
        change = (self.hp_share - before) * max_hp
        if change:
            self.sim.emit("hp", self, change)
        return change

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
        if kind[0] == "E" and not self.skill_cd.ready(now):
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
        if kind == "D" and self.sim.stamina < 18 * (1 + self.stat("stamina%")):
            return "stamina"
        if kind == "D" and self.dash_locked and now < self.dash_cd_end:
            return "cooldown"
        if kind[0] == "P":
            if kind not in {**self.normal_jump, **self.high_jump}:
                self._missing(PLUNGES[kind])
            if self.sim.active is not self or self.sim.state != "J" or kind not in self.airborne:
                return "height"
        return None

    def acts_as(self, kind):
        """The button this one counts as right now, for characters whose Skill changes their attacks."""
        return kind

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

    def _cool_down_dash(self):
        """A second dash within 0.8 s of the last one locks dashing for 1.5 s."""
        now = self.sim.now
        self.dash_locked = now < self.dash_cd_end
        self.dash_cd_end = now + (90 if self.dash_locked else 48)

    def dash(self):
        def pay():                                     # at the end of the dash
            self.sim.stamina -= 18 * (1 + self.stat("stamina%"))
            self.sim.last_stamina_use = self.sim.now
        self._cool_down_dash()
        self.sim.after(self.build.dash - 1, pay)
        length, jump = self.build.dash, self.build.dash_jump
        return Action("D", {"J": jump, "*": length}, jump if self.sim.next_button == "J" else length, length)

    def jump(self):
        high = self.has_status("high-jump")
        if high and not self.high_jump:
            self._missing("a Plunging Attack from a high jump")
        self.airborne = self.high_jump if high else self.normal_jump
        length = FOREVER if high else self.build.jump  # how long falling takes is not known
        return Action("J", {**self.airborne, "*": length}, min([length, *self.airborne.values()]), length)

    def plunge(self, kind):
        self._missing(PLUNGES[kind])

    def hold_skill(self):
        self._missing("holding the Elemental Skill")

    def skill(self):
        self._missing("Elemental Skill")

    def burst(self):
        self._missing("Elemental Burst")


class Sim:
    """One fight from start to finish."""

    MAX_STAMINA = 240

    def __init__(self, team, seed=0, random_crits=False, log=False):
        from .effects import team_buffs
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
        self.enemy = Enemy(self, fight.enemy_level, fight.enemy_res, fight.freezable)
        self.special = Special(self)
        self.shield_until = FOREVER if fight.shielded else 0
        self.characters = [team.content.kits[build.name](self, build) for build in team.builds]
        self.by_name = {c.name: c for c in self.characters}
        self.version = team.version
        self.accord = any(self._pair(a, b) for a in self.characters for b in self.characters)
        self.grand_accord_until, self.grand_accord_ready = 0, 0
        self.last_cast = {}                       # Enlightened character -> last Skill or Burst
        self.on("action", self._watch_grand_accord)
        self.enabled = {name for c in self.characters for name in c.enables} | set(fight.enable)
        self.active = self.by_name[team.rotation.first_character]
        self.action, self.state = None, "idle"
        self.next_button = None                   # what follows the current action in its line, if anything
        self.swap_ready = 0
        self.last_energy_proc = -FOREVER

        for character in self.characters:
            connect = team.content.weapons.get(character.build.weapon)
            if connect:                           # missing only with ignore_missing in the team file
                connect(self, character, character.build.refinement)
            for name, pieces in character.build.sets.items():
                team.content.sets[name](self, character, pieces)
        self._resonance()
        nightsoul.connect(self)
        for character in self.characters:
            character.start()
        team_buffs(self, team.buffs)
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

    @staticmethod
    def _pair(first, second):
        """Accord needs a Yang and a Yin character, and one who is both can't be both at once."""
        return (first is not second and first.enlightened and second.enlightened
                and "yang" in first.accord_sides and "yin" in second.accord_sides)

    @property
    def grand_accord(self):
        return self.grand_accord_until > self.now

    def _watch_grand_accord(self, character, kind):
        """A Skill or Burst from each side within 8 s gives 30 s of Grand Accord, once every 18 s."""
        if not self.accord or not character.enlightened or kind not in "EQ":
            return
        self.last_cast[character] = self.now
        recent = [c for c, when in self.last_cast.items() if self.now - when <= 8 * 60]
        if self.now >= self.grand_accord_ready and any(
                self._pair(character, c) or self._pair(c, character) for c in recent):
            self.grand_accord_until = self.now + 30 * 60
            self.grand_accord_ready = self.now + 18 * 60

    @property
    def shielded(self):
        return self.shield_until > self.now

    def shield(self, duration, owner=None):
        """The active character is protected by a shield. How much it absorbs is not modelled.

        Emits "shield" with whoever created it, or None if that isn't known.
        """
        self.shield_until = max(self.shield_until, self.now + duration)
        self.emit("shield", owner)

    def _resonance(self):
        elements = [c.element for c in self.characters]
        if len(elements) < 4:
            return
        for element in set(elements):
            if elements.count(element) >= 2:
                RESONANCES[element](self)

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

    def _add_hit_buffs(self, hit):
        """Add the buffs that only count for certain hits."""
        for buff in hit.owner.buffs.values():
            if buff.applies and buff.until > self.now and buff.applies(hit):
                stats = buff.stats() if callable(buff.stats) else buff.stats
                for name, value in (stats or {}).items():
                    hit.extra[name] = hit.extra.get(name, 0.0) + value
        for name, value in hit.extra.items():
            hit.stats[name] = hit.stats.get(name, 0.0) + value

    def _land(self, hit):
        enemy, owner = self.enemy, hit.owner
        hit.stats = dict(hit.stats)
        if hit.element == "physical" and hit.tag in TALENT_TAGS and owner.infusions:
            hit.element = owner.infusion(hit.tag) or "physical"
        if hit.blunt is None:
            hit.blunt = hit.tag == "plunge" or owner.weapon_type == "claymore" and hit.tag in ("normal", "charge")
        deals_damage = enemy.passes_icd(hit, 2)
        if deals_damage:
            self.emit("hit", hit)
        if hit.kind != "reaction":
            self._add_hit_buffs(hit)
        enemy.shatter(hit)

        if hit.gauge > 0:
            if self.special.cores and hit.element in ("pyro", "electro") and not hit.single:
                self.special.touch_cores(owner, hit.element)
            hit.gauge *= enemy.passes_icd(hit, 1)
            if hit.gauge > 0 and hit.element != "physical":
                self.special.record(hit)
                enemy.react(hit)

        hit.amount, details = self._amount(hit)
        hit.amount *= deals_damage

        freeze = hit.hitlag * 60 + (3.6 if hit.heavy_target else 0)
        if freeze > 0:
            enemy.freeze(math.ceil(math.ceil(freeze) * (1 - hit.hitlag_factor)))

        def settle():
            key = (owner.name, hit.name)
            self.damage[key] += hit.amount
            self.hits[key] += 1
            if self.log is not None:
                self.log.append({"time": round(self.now / 60, 3), "character": owner.name,
                                 "ability": hit.name, "element": hit.element,
                                 "damage": round(hit.amount, 1),
                                 "reaction": " + ".join(hit.reactions), **details})
            if hit.gauge > 0 and not hit.reacted and hit.element not in ("anemo", "geo", "physical"):
                enemy.attach(hit.element, hit.gauge, owner.name)
            self.emit("damage", hit)
            for callback in hit.on_damage:
                callback(hit)
        self.after(0, settle)

        if freeze > 0 and not hit.spares_owner:
            owner.freeze(math.ceil(freeze * (1 - hit.hitlag_factor)))

    def _crit(self, stats):
        rate, crit_damage = min(max(stats.get("cr", 0), 0), 1), stats.get("cd", 0)
        if self.random_crits:
            return 1 + crit_damage if self.rng.random() < rate else 1.0
        return formulas.crit_multiplier(rate, crit_damage)

    def _amount(self, hit):
        """The damage formula for one hit, and its parts for the log."""
        stats, owner, enemy = hit.stats, hit.owner, self.enemy
        resistance = formulas.resistance_multiplier(enemy.resistance(hit.element))
        flat = hit.flat if hit.kind == "reaction" else hit.flat + stats.get("flat dmg", 0)
        scaling = bonus = 0.0
        crit = defense = reaction = 1.0
        if hit.kind == "reaction":
            amount = flat * resistance
        else:
            scaling, crit = owner.total(hit.scaling, stats), self._crit(stats)
            if hit.kind == "direct":
                reaction, base, elevation = self._stellar_parts(hit)
                amount = (hit.multiplier * scaling * (1 + base) * reaction + flat) * (1 + elevation)
            else:
                bonus = stats.get(hit.element + "%", 0) + stats.get("dmg%", 0)
                defense = formulas.defense_multiplier(
                    owner.level, enemy.level, hit.ignore_def + stats.get("ignore def%", 0),
                    enemy.def_reduction)
                if hit.amplify != 1:
                    name = next(r for r in hit.reactions if r in ("vaporize", "melt")) + "%"
                    reaction = hit.amplify * (
                        1 + formulas.amplifying_bonus(stats.get("em", 0)) + owner.stat(name)
                        + hit.extra.get(name, 0))
                amount = ((hit.multiplier * scaling * (1 + stats.get("base%", 0)) + flat)
                          * (1 + bonus) * defense * reaction * (1 + stats.get("elevation", 0)))
            amount *= crit * resistance
        if self.log is None:
            return amount, None
        return amount, {
            "talent %": round(hit.multiplier * 100, 2), "scales with": hit.scaling.upper(),
            "stat": round(scaling, 1), "flat damage": round(flat, 1),
            "DMG bonus %": round(bonus * 100, 1),
            "CRIT rate %": round(stats.get("cr", 0) * 100, 1),
            "CRIT DMG %": round(stats.get("cd", 0) * 100, 1), "crit multiplier": round(crit, 4),
            "reaction multiplier": round(reaction, 4), "DEF multiplier": round(defense, 4),
            "RES multiplier": round(resistance, 4)}

    # --- reaction damage -------------------------------------------------------------------

    def _stellar_parts(self, hit):
        """(reaction multiplier with EM and bonuses, Base DMG Bonus, elevation) for a hit of
        Stellar or Lunar damage. Buffs can name the reaction or the family: "stellar%"."""
        family = hit.tag.split("-")[0]

        def bonus(suffix):
            return hit.stats.get(hit.tag + suffix, 0) + hit.stats.get(family + suffix, 0)
        table = formulas.DIRECT if hit.kind == "direct" else formulas.TEAM_REACTION
        multiplier = table[hit.tag]
        if hit.kind == "direct" and hit.tag == "stellar-conduct":
            multiplier = self.special.conduct_multiplier(hit.owner)
        multiplier *= 1 + formulas.stellar_bonus(hit.stats.get("em", 0)) + bonus("%")
        return multiplier, bonus(" base%"), bonus(" elevation")

    def transformative_hit(self, name, owner, element=None, gauge=0):
        """A reaction's own damage, from the stats of whoever triggered it."""
        _, own_element, group = formulas.TRANSFORMATIVE[name]
        element = element or own_element
        label = name.title() + (f" ({element})" if name == "swirl" else "")
        hit = Hit(owner, label, element, tag=name, kind="reaction", gauge=gauge, blunt=False,
                  icd=label, icd_group=group, stats={})
        self._add_hit_buffs(hit)
        bonus = owner.stat(name + "%") + hit.extra.get(name + "%", 0)
        hit.flat = formulas.transformative_damage(name, owner.level, owner.stat("em"), bonus)
        return hit

    def transformative(self, name, owner, delay, element=None):
        self.hit(self.transformative_hit(name, owner, element), delay)

    def team_reaction(self, name, tag, element, owner, contributors, multiplier, gauge=0, on_damage=()):
        """Stellar and Lunar reaction damage, which everyone involved contributes to."""
        contributions = []
        for character in self.characters:
            if character.name not in contributors:
                continue
            part = Hit(character, name, element, tag=tag, kind="contribution", stats=character.snapshot())
            self._add_hit_buffs(part)
            reaction, base, elevation = self._stellar_parts(part)
            level = formulas.LEVEL_DAMAGE[character.level - 1]
            contributions.append((level * reaction * (1 + base) * (1 + elevation) * multiplier,
                                  min(max(part.stats.get("cr", 0), 0), 1), part.stats.get("cd", 0)))
        if self.random_crits:
            amount = formulas.team_reaction_damage(
                [part * (1 + cd if self.rng.random() < rate else 1) for part, rate, cd in contributions])
        else:
            amount = formulas.average_team_reaction(contributions)
        self.hit(Hit(owner, name, element, tag=tag, kind="reaction", gauge=gauge, flat=amount,
                     blunt=False, stats={}, on_damage=on_damage))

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
            action.elapsed += 1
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
        wait = 0 if action.kind == "swap" else self.team.fight.human_delay
        if kind[0] in action.through_hitlag:
            return action.elapsed >= action.cancel_frame(kind[0]) + wait
        if self.active.frozen > 0 and action.kind != "swap":
            return False
        button = "swap" if kind[0] in "sW" else kind if kind in PLUNGES else kind[0]
        return action.passed >= action.cancel_frame(button) + wait

    def _try(self, character, kind):
        """Start the action, or the swap it needs first. True once the action itself started."""
        if self.state == "J" and self.action.length == FOREVER and (
                character is not self.active or kind not in character.airborne):
            if kind in PLUNGES:
                character._missing(PLUNGES[kind])
            raise UnsupportedMechanic(f"{self.active.name}: only a Plunging Attack can follow a high jump. "
                                      "Landing without one is not modelled")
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
        if reason == "height":
            raise RotationError(f"{character.name} can't use {kind} here. It has to follow J, and a normal jump "
                                "is only high enough for PL by tall characters. For anything else, someone "
                                "has to give the status 'high-jump', as Xianyun's Burst does")
        if reason:
            self.waits[character.name, kind, reason] += 1
            return False

        if kind[0] == "W":
            frames = int(kind[1:])
            self.actions.append((self.now, character.name, kind))
            self.action, self.state = Action("W", {"*": frames}, frames, frames), "idle"
            return True
        full, hold, kind = kind, kind == "Eh", kind[0]         # "C!" is pressed like any Charged Attack
        kind = character.acts_as(kind)
        if kind == "C":
            self.stamina -= character.stamina_cost()
            self.last_stamina_use = self.now      # even a free one pauses regeneration, as in gcsim
        self.emit("action", character, kind)
        method = {"N": character.attack, "C": character.charge, "D": character.dash,
                  "E": character.hold_skill if hold else character.skill,
                  "Q": character.burst, "J": character.jump, "P": lambda: character.plunge(full)}[kind]
        self.actions.append((self.now, character.name, full.rstrip("!")))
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


# --- Elemental Resonance: what two characters of one element give a full team -------------------

def _everyone(name, stats, **options):
    def apply(sim):
        for character in sim.characters:
            character.buff(name, FOREVER, stats, **options)
    return apply


def _cryo_resonance(sim):
    _everyone("Cryo Resonance", {"cr": 0.15},
              applies=lambda hit: sim.enemy.affected_by("cryo"))(sim)


def _electro_resonance(sim):
    triggers = {"overload", "superconduct", "stellar-conduct", "electro-charged", "lunar-charged",
                "quicken", "aggravate"}
    last = -300

    def give_particle():
        nonlocal last
        if sim.now - last >= 300:
            last = sim.now
            sim.particles(1, "electro", 0)
    sim.on("reaction", lambda name, hit: name in triggers and give_particle())
    sim.on("core", lambda name, owner: name == "hyperbloom" and give_particle())


def _geo_resonance(sim):
    def applies(hit):
        return sim.shielded and hit.owner is sim.active

    def on_damage(hit):
        if applies(hit):
            sim.enemy.lower_res("Geo Resonance", "geo", 0.20, 15 * 60)
    _everyone("Geo Resonance", {"dmg%": 0.15}, applies=applies)(sim)
    sim.on("damage", on_damage)


def _dendro_resonance(sim):
    _everyone("Dendro Resonance", {"em": 50})(sim)

    def share(buff):
        for character in sim.characters:
            character.buff(f"Dendro Resonance +{buff}", 6 * 60, {"em": buff})

    def on_reaction(name, hit):
        if name in ("burning", "quicken", "bloom", "lunar-bloom"):
            share(30)
        elif name in ("aggravate", "spread"):
            share(20)
    sim.on("reaction", on_reaction)
    sim.on("core", lambda name, owner: share(20))


RESONANCES = {
    "pyro": _everyone("Pyro Resonance", {"atk%": 0.25}),
    "hydro": _everyone("Hydro Resonance", {"hp%": 0.25}),
    "anemo": _everyone("Anemo Resonance", {"cdr": 0.05, "stamina%": -0.15}),
    "cryo": _cryo_resonance, "electro": _electro_resonance, "geo": _geo_resonance,
    "dendro": _dendro_resonance,
}
