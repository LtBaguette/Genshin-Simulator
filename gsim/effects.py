"""Effects written in TOML: buffs, debuffs, extra hits, energy and so on, without any Python.

Teams, weapons, artifact sets and characters all describe their effects with the same settings.
docs/adding-content.md explains each one with examples.
"""
import math
from dataclasses import dataclass

from .enemy import ICD_GROUPS
from .engine import FOREVER, STELLAR_TAGS, TALENT_TAGS, Hit
from .errors import EffectError

ELEMENTS = ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro")
REACTIONS = ("vaporize", "melt", "overload", "superconduct", "electro-charged", "freeze", "shatter",
             "swirl", "crystallize", "burning", "bloom", "hyperbloom", "burgeon", "quicken",
             "aggravate", "spread", "stellar-conduct", "stellar-swirl", "lunar-charged",
             "lunar-crystallize", "lunar-bloom")
FLAT = {"hp", "atk", "def", "em", "flat dmg"}
FAMILIES = ("stellar", "stellar-conduct", "stellar-swirl", "lunar", "lunar-charged",
            "lunar-crystallize", "lunar-bloom")
STATS = (FLAT | {"hp%", "atk%", "def%", "er", "cr", "cd", "healing%", "healing received%", "dmg%",
                 "speed", "cdr", "stamina%", "base%", "elevation", "ignore def%", "physical%", "all elements%"}
         | {name + "%" for name in ELEMENTS + REACTIONS + FAMILIES}
         | {name + end for name in FAMILIES for end in (" base%", " elevation")}
         | {"swirled%", "absorbed%", "own element%"})
ACTIONS = {"N", "C", "E", "Q", "D", "J", "P"}
HIT_TRIGGERS = {"hit", *(tag + " hit" for tag in TALENT_TAGS), "elemental hit", "stellar hit"}
HP_TRIGGERS = {"heals", "healed", "hp up", "hp down"}
OTHER_TRIGGERS = {"always", "start", "attacking", "swap in", "swap out", "reaction", "absorb", "vortex"}
CONDITIONS = {"on field", "off field", "shielded", "hexerei", "energy full", "energy empty",
              "melee", "ranged", "skill ready"}
HIT_KEYS = {"name", "at", "talent", "percent", "of", "element", "tag", "gauge", "icd", "icd_group",
            "hitlag", "heavy", "blunt", "single", "particles", "particle_wait", "particle_element",
            "ignore_def", "own_clock", "deals", "c", "before_c", "special", "boost_while", "snapshot"}
EFFECT_KEYS = {
    "name", "c", "before_c",
    "when", "by", "while", "cooldown", "chance", "crits_only", "needs", "rest", "wait",          # when
    "to", "to_while", "only", "elements", "stats", "of", "per", "over", "up_to", "on_field",     # buffs
    "seconds", "stacks", "separate", "at_max", "extend", "keep_old", "own_clock", "status", "ends",
    "delay", "every", "times", "pattern", "snapshot", "stats_of", "absorb",                      # repeats
    "hits", "res", "def", "energy", "energy_pattern", "particles", "particle_element",           # other
    "infuse", "shield", "reduce_cooldown", "reset_skill", "heal", "drain"}


def check(table, allowed, where):
    if unknown := set(table) - allowed:
        raise EffectError(f"{where}: unknown setting {', '.join(sorted(unknown))}. "
                          f"Allowed: {', '.join(sorted(allowed))}")


def as_list(value):
    return [] if value is None else value if isinstance(value, list) else [value]


@dataclass
class Source:
    """Where numbers written as text come from: "{0}" is a weapon's refinement value, and
    "burst.4" is row 4 of the holder's burst talent."""
    holder: object
    where: str
    values: list | None = None       # the weapon's official values at each refinement
    refinement: int = 1

    def number(self, value):
        """Returns (number, is it already a fraction)."""
        if isinstance(value, list):                    # one number per refinement
            value = value[self.refinement - 1]
        if isinstance(value, str) and value.startswith("{") and self.values:
            text = self.values[self.refinement - 1][int(value.strip("{}"))]
            return float(text.rstrip("%s")), False
        if isinstance(value, str):
            kind, _, row = value.partition(".")
            try:
                return self.holder.talent(kind, row), True
            except (ValueError, KeyError):
                raise EffectError(f"{self.where}: can't read the number {value!r}") from None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EffectError(f"{self.where}: {value!r} should be a number")
        return value, False

    def amount(self, stat, value):
        """A stat in the engine's units: fractions, except HP, ATK, DEF and EM."""
        if stat not in STATS:
            raise EffectError(f"{self.where}: unknown stat {stat!r}. "
                              f"Allowed: {', '.join(sorted(STATS))}")
        number, fraction = self.number(value)
        return number if fraction or stat in FLAT else number / 100

    def percent(self, value):
        number, fraction = self.number(value)
        return number if fraction else number / 100

    def frames(self, value):
        """Times are seconds, or frames when written like "73f"."""
        if isinstance(value, str) and value.endswith("f"):
            return float(value[:-1])
        return self.number(value)[0] * 60


def team_buffs(sim, effects):
    """Connect the [[buffs]] of a team file, which belong to everyone unless they name someone."""
    for number, effect in enumerate(effects, 1):
        effect = {"by": "anyone", "to": "team", "name": f"buff {number}", **effect}
        holder = sim.by_name.get(effect["by"]) if isinstance(effect["by"], str) else None
        conditions = {str(text).removeprefix("not ") for text in as_list(effect.get("while"))}
        personal = [key for key in ("of", "hits", "snapshot", "energy_pattern", "heal") if key in effect]
        personal += [text for text in conditions if text in CONDITIONS - {"shielded"}
                     or text.startswith(("energy ", "hp "))]
        if personal and holder is None:
            raise EffectError(f"team file: {effect['name']}: {personal[0]!r} depends on one character. "
                              "Say which one with by = \"<name>\"")
        add_effects(sim, holder or sim.characters[0], [effect], "team file")


def available(entry, constellation):
    return entry.get("c", 0) <= constellation < entry.get("before_c", 99)


def make_hits(source, entries, **defaults):
    """Read hits once, and return a function that lands them."""
    holder, plans = source.holder, []
    for entry in entries:
        entry = {**defaults, **entry}
        check(entry, HIT_KEYS, source.where)
        if not available(entry, holder.constellation):
            continue
        group = entry.get("icd_group", "standard")
        if isinstance(group, dict):                    # { seconds = 3, applies = [1, 0, 0] }
            check(group, {"seconds", "applies"}, f"{source.where} icd_group")
            entry["icd_group"] = (source.frames(group["seconds"]), tuple(group["applies"]), (1,))
        elif group not in ICD_GROUPS:
            raise EffectError(f"{source.where}: unknown icd_group {group!r}. Allowed: "
                              f"{', '.join(ICD_GROUPS)}, or {{ seconds = 3, applies = [1, 0, 0] }}")
        tag = entry.get("tag", "other")
        multiplier = source.percent(entry.get("percent", 0))
        if "talent" in entry:                          # 3 means row 3 of this ability's own table
            row = entry["talent"]
            own = tag if tag in ("skill", "burst") else "normal"
            multiplier += source.number(row if isinstance(row, str) else f"{own}.{row}")[0]
        plans.append((entry, multiplier))

    def land(stats=None, only=None, earlier=0):
        for number, (entry, multiplier) in enumerate(plans):
            if only is not None and number not in only:
                continue
            element = entry.get("element", holder.element)
            if element == "absorbed":
                element = getattr(holder, "absorbed", None)
                if element is None:
                    continue
            deals, options = entry.get("deals"), {}
            if deals == "radiance":                    # Stellar damage of whichever kind is active
                deals = holder.radiance or "stellar-conduct"
            tag = deals or entry.get("tag", "other")
            if deals:
                options = {"kind": "direct"}
            if "particles" in entry:
                options["on_damage"] = (lambda hit, e=entry: drop_particles(holder, source, e),)
            boost = math.prod(times for status, times in entry.get("boost_while", {}).items()
                              if holder.has_status(status) or holder.has_buff(status))
            planned = Hit(
                holder, entry.get("name", "Hit"), element, multiplier * boost, tag=tag,
                gauge=entry.get("gauge", 0 if deals or element == "physical" else 1), icd=entry.get("icd"),
                icd_group=entry.get("icd_group", "standard"), scaling=entry.get("of", "atk"),
                hitlag=entry.get("hitlag", 0), heavy_target=entry.get("heavy", False),
                blunt=entry.get("blunt"), single=entry.get("single", False),
                special=entry.get("special", False), ignore_def=entry.get("ignore_def", 0) / 100,
                stats=dict(stats) if stats is not None else None, **options)
            if "snapshot" in entry:                    # the frame at which it reads the stats
                read = lambda each=planned: setattr(each, "stats", holder.snapshot())  # noqa: E731
                holder.sim.after(entry["snapshot"], read) if entry["snapshot"] else read()
            holder.sim.hit(planned, entry.get("at", 0) - earlier, own_clock=entry.get("own_clock", False))
    land.count = len(plans)
    return land


def drop_particles(holder, source, entry):
    """2.25 particles means 2, and a third one a quarter of the time."""
    if holder.once_every("particles from " + entry.get("name", "Hit"),
                         source.frames(entry.get("particle_wait", 0.3)), hitlag=False):
        count, sim = source.number(entry["particles"])[0], holder.sim
        count = int(count) + (sim.rng.random() < count % 1)
        if count:
            sim.particles(count, entry.get("particle_element", holder.element), holder.particle_delay)


class Effect:
    """One effect, connected to the fight. `holder` is whoever has the weapon, set or talent."""

    def __init__(self, sim, holder, table, source, number=1, known=()):
        self.sim, self.holder, self.table, self.source = sim, holder, table, source
        check(table, EFFECT_KEYS, source.where)
        self.name = table.get("name", f"{source.where} ({number})")
        self.where = f"{source.where}: {self.name}"
        self.known = known
        self.seconds = (source.frames(table["seconds"]) if "seconds" in table else FOREVER)
        self.stacks = table.get("stacks", 1)
        self.only, self.elements = set(as_list(table.get("only"))), set(as_list(table.get("elements")))
        self.conditions = [self._condition(text) for text in as_list(table.get("while"))]
        self.stats = {k: source.amount(k, v) for k, v in table.get("stats", {}).items()}
        self.at_max = self._resolve({k: source.amount(k, v) for k, v in table.get("at_max", {}).items()}, None)
        self.cap = table.get("up_to")
        self.fits = [self._hp_condition(text) for text in as_list(table.get("to_while"))]
        self.heal = self._hp_amount("heal", "hp") if "heal" in table else None
        self.drain = self._hp_amount("drain", "their hp") if "drain" in table else None
        if (self.heal or self.drain) and not table.get("cooldown") and (
                HP_TRIGGERS & set(as_list(table.get("when")))):
            raise EffectError(f"{self.where}: healing or losing HP starts this effect and is also what it "
                              "does, so it needs a cooldown")
        tag = {"E": "skill", "Q": "burst"}.get(str(table.get("when")), "other")
        self.land = make_hits(source, table["hits"], name=self.name, tag=tag) if "hits" in table else None
        self.swung, self.seen, self.checking, self.counted = 0, None, False, 0
        self._connect()

    # --- when ------------------------------------------------------------------------------

    def _hp_condition(self, text):
        """A test of someone's HP: "hp below 50", "hp above 50", or either after "not "."""
        try:
            hp, side, percent = text.removeprefix("not ").split()
            share = float(percent) / 100
        except ValueError:
            hp = side = None
        if hp != "hp" or side not in ("above", "below"):
            raise EffectError(f"{self.where}: {text!r} should be like 'hp below 50' or 'not hp above 50'")
        wanted = not text.startswith("not ")
        return lambda who: (who.hp_share > share if side == "above" else who.hp_share < share) == wanted

    def _condition(self, text):
        sim, holder = self.sim, self.holder
        wanted, plain = not text.startswith("not "), text.removeprefix("not ")
        if plain.startswith("enemy "):
            element = plain.removeprefix("enemy ")
            if element not in (*ELEMENTS, "frozen", "quicken", "burning", "superconducted"):
                raise EffectError(f"{self.where}: unknown element in {text!r}")
            test = ((lambda: sim.enemy.superconducted) if element == "superconducted"
                    else lambda: sim.enemy.affected_by(element))
        elif plain in CONDITIONS:
            test = {"on field": lambda: sim.active is holder, "off field": lambda: sim.active is not holder,
                    "shielded": lambda: sim.shielded,
                    "hexerei": lambda: holder.hexerei and sim.hexerei_active,
                    "energy full": lambda: holder.energy >= holder.energy_cost,
                    "energy empty": lambda: holder.energy <= 0,
                    "skill ready": lambda: holder.skill_cd.ready(sim.now),
                    "melee": lambda: holder.weapon_type not in ("bow", "catalyst"),
                    "ranged": lambda: holder.weapon_type in ("bow", "catalyst")}[plain]
        elif plain.startswith("energy ") and plain.split()[1].isdigit():
            test = lambda: holder.energy >= int(plain.split()[1])              # noqa: E731
        elif plain.startswith("hp "):
            hp_test = self._hp_condition(plain)
            test = lambda: hp_test(holder)                                     # noqa: E731
        elif plain.endswith(" at max") and plain.removesuffix(" at max") in self.known:
            test = lambda: holder.has_status(plain)                            # noqa: E731
        elif plain in self.known:
            test = lambda: holder.has_status(plain) or holder.has_buff(plain)  # noqa: E731
        else:
            raise EffectError(f"{self.where}: unknown condition {text!r}. Allowed: "
                              f"{', '.join(sorted(CONDITIONS))}, 'energy <number>', 'hp below <percent>', "
                              "'hp above <percent>', 'enemy <element>', "
                              "the name of another effect here, or any of these after 'not '")
        return test if wanted else lambda: not test()

    def _allowed(self):
        return all(test() for test in self.conditions)

    def _by(self, character):
        by = self.table.get("by", "self")
        if by == "self":
            return character is self.holder
        if by == "active":
            return character is self.sim.active
        if by == "others":
            return character is not self.holder
        return by == "anyone" or character.name in as_list(by)

    def _connect(self):
        sim, triggers = self.sim, as_list(self.table.get("when", "always"))
        by = as_list(self.table.get("by", "self"))
        names = {"self", "active", "others", "anyone", *(c.name for c in sim.characters)}
        if unknown := [each for each in by if each not in names]:
            raise EffectError(f"{self.where}: 'by' can't be {unknown[0]!r}")
        for when in triggers:
            if when in ("always", "start"):
                sim.after(0, self._start) if when == "start" else self._start()
            elif when in ACTIONS:
                sim.on("action", lambda c, kind, w=when: kind == w and self._by(c) and self._start())
            elif when == "attacking":
                sim.on("action", lambda c, kind: kind == "N" and self._by(c) and (
                    sim.after(c.first_attack_delay, self._attacking)
                    if c.combo == 0 and c.first_attack_delay else self._attacking()))
            elif when in HIT_TRIGGERS:
                sim.on("damage", lambda hit, w=when: self._matches(hit, w) and self._start(hit))
            elif when == "swap in":
                sim.on("swap", lambda old, new: self._by(new) and self._start())
            elif when == "swap out":
                sim.on("swap", lambda old, new: self._by(old) and self._start(incoming=new))
            elif when == "reaction" or when in REACTIONS:
                self._connect_reaction(when)
            elif when.endswith(" swirl") and when.removesuffix(" swirl") in ELEMENTS:
                sim.on("swirl", lambda hit, element, w=when: element + " swirl" == w
                       and self._by(hit.owner) and self._start(hit, element=element))
            elif when in ("heals", "healed"):
                sim.on("heal", lambda healer, healed, *_, w=when: self._by(healer if w == "heals" else healed)
                       and self._start())
            elif when in ("hp up", "hp down"):
                sim.on("hp", lambda c, change, w=when: (change > 0) == (w == "hp up") and self._by(c)
                       and self._start())
            elif when in ("absorb", "vortex"):
                sim.on(when, lambda c, *_: self._by(c) and self._start())
            else:
                raise EffectError(f"{self.where}: unknown trigger {when!r}. Allowed: " + ", ".join(
                    sorted(ACTIONS | HIT_TRIGGERS | HP_TRIGGERS | OTHER_TRIGGERS | set(REACTIONS)))
                    + ", '<element> swirl'")

    def _attacking(self):
        """Trigger as often as the cooldown allows while someone keeps using Normal Attacks."""
        self._start()
        left = self.holder.statuses.get(f"{self.where} wait", [0])[0] - self.sim.now
        if left > 0 and not self.checking:
            self.checking = True

            def again():
                self.checking = False
                if self.sim.state == "N" and self._by(self.sim.active):
                    self._attacking()
            self.sim.after(left, again)

    def _connect_reaction(self, when):
        """Reactions, including Hyperbloom and Burgeon, which happen to a core instead."""
        def on_swirl(hit, element):
            name = "stellar-swirl" if hit.reactions[-1] == "stellar-swirl" else "swirl"
            if when in (name, "reaction") and self._by(hit.owner):
                self._start(hit, element=element)
        self.sim.on("swirl", on_swirl)
        self.sim.on("reaction", lambda name, hit: "swirl" not in name and when in (name, "reaction")
                    and self._by(hit.owner) and self._start(hit))
        self.sim.on("core", lambda name, owner: when in (name, "reaction") and self._by(owner)
                    and self._start())

    def _matches(self, hit, when):
        if hit.multiplier == 0 and hit.kind == "talent":       # only applies an element
            return False
        if hit.kind == "reaction" and when != "stellar hit" or not self._by(hit.owner):
            return False
        if self.only and hit.tag not in self.only and "stats" not in self.table:
            return False
        return (when == "hit" or when == hit.tag + " hit"
                or when == "elemental hit" and hit.element != "physical"
                or when == "stellar hit" and hit.tag in STELLAR_TAGS)

    # --- what --------------------------------------------------------------------------------

    def _start(self, hit=None, element=None, incoming=None):
        if "wait" in self.table:                       # nothing is decided until then
            self.sim.after(round(self.source.frames(self.table["wait"])),
                           lambda: self._begin(hit, element, incoming))
        else:
            self._begin(hit, element, incoming)

    def _begin(self, hit, element, incoming):
        table, source, holder = self.table, self.source, self.holder
        always = table.get("when", "always") == "always"
        if not always and not self._allowed():
            return
        chance = source.percent(table["chance"]) if "chance" in table else 1
        if table.get("crits_only") and hit:
            chance *= min(max(hit.stats.get("cr", 0), 0), 1)
        wait = f"{self.where} wait"
        if holder.has_status(wait) or chance < 1 and self.sim.rng.random() >= chance:
            return
        if "cooldown" in table:
            holder.set_status(wait, source.frames(table["cooldown"]))
        if "needs" in table:                           # counts up before anything happens
            self.counted += 1
            if self.counted < table["needs"]:
                return
            self.counted = 0
            holder.set_status(wait, source.frames(table.get("rest", table.get("cooldown", 0))))
        if table.get("extend"):                        # using it again only makes it last longer
            running = self.sim.now < holder.effect_ends.get(self.name, 0)
            holder.effect_ends[self.name] = self.sim.now + self.seconds
            if running:
                return
        if "ends" in table:
            holder.statuses.pop(table["ends"], None)
        if not table.get("keep_old"):
            holder.effect_runs[self.name] = holder.effect_runs.get(self.name, 0) + 1
        run = holder.effect_runs.get(self.name, 0)
        delay, times = source.frames(table.get("delay", 0)), table.get("times")
        every = source.frames(table["every"]) if "every" in table else None
        if every and times is None:
            times = math.floor(self.seconds / every) + 1 if self.seconds < FOREVER else FOREVER
        stats = {}
        if "snapshot" in table:
            def remember():
                stats.update(holder.snapshot())
                holder.effect_stats[self.name] = dict(stats)
            self.sim.after(source.frames(table["snapshot"]), remember)
        elif "stats_of" in table:                      # uses the stats another effect remembered
            stats = dict(holder.effect_stats.get(table["stats_of"], {}))
        if "absorb" in table:
            holder.absorbed = None
            self.sim.after(source.frames(table["absorb"]), lambda: self._absorb(run))

        own_clock = table.get("own_clock", False)      # true, false, or "start" for the first time only
        later = holder.after if own_clock is True else self.sim.after

        if every:
            holder.effect_stacks.pop(self.name, None)  # a new start builds up its stacks again

        def act(number):
            if run != holder.effect_runs.get(self.name, 0) and not table.get("keep_old"):
                return
            if table.get("extend") and self.sim.now >= holder.effect_ends[self.name]:
                return
            self._apply(stats or None, element, incoming)
            if every and (number < times or table.get("extend")):
                following = delay + every * number
                later(round(following) - round(following - every), lambda: act(number + 1))
        # A pattern starts over with each use, or with each new status that the effect depends on.
        seen = [holder.statuses.get(name) for name in as_list(table.get("while"))]
        if not table.get("keep_old") or self.seen is None or any(
                a is not b for a, b in zip(seen, self.seen)):
            self.swung = 0
        self.seen = seen
        if delay:
            (holder.after if own_clock else self.sim.after)(round(delay), lambda: act(1))
        else:
            act(1)

    def _absorb(self, run, tries=0):
        """Take on the first element found on the target, checked every 0.3 s."""
        if run != self.holder.effect_runs[self.name] or tries > 60:
            return
        for element in ("pyro", "hydro", "electro", "cryo"):
            if self.sim.enemy.affected_by(element):
                self.holder.absorbed = element
                self.sim.emit("absorb", self.holder)
                return
        self.sim.after(18, lambda: self._absorb(run, tries + 1))

    def _receivers(self, element, incoming, skip=None):
        sim, holder, found = self.sim, self.holder, []
        for to in as_list(self.table.get("to", "self")):
            if to == skip:
                continue
            if to == "active":
                found.append(incoming or sim.active)
            elif to == "reacted element":
                found += [c for c in sim.characters if c.element == element]
            elif to in ("self", "team", "others"):
                found += [c for c in sim.characters if to == "team" or (c is holder) == (to == "self")]
            elif to == "hexerei":
                found += [c for c in sim.characters if c.hexerei]
            elif to in ELEMENTS:
                found += [c for c in sim.characters if c.element == to]
            elif to in sim.by_name:
                found.append(sim.by_name[to])
            else:
                raise EffectError(f"{self.where}: 'to' can't be {to!r}")
        return found

    def _hp_amount(self, key, default):
        """How much HP to heal or drain, as a function of who it happens to."""
        table, source, holder = self.table[key], self.source, self.holder
        if not isinstance(table, dict) or not {"percent", "flat"} & set(table):
            raise EffectError(f"{self.where}: {key} should be like {{ percent = 10, flat = 500 }}")
        check(table, {"percent", "of", "flat"}, f"{self.where} {key}")
        percent, flat = source.percent(table.get("percent", 0)), source.number(table.get("flat", 0))[0]
        of = table.get("of", default)
        if of not in ("hp", "atk", "def", "em", "their hp", "their current hp"):
            raise EffectError(f"{self.where}: {key} can't be a share of {of!r}")
        if percent < 0 or flat < 0:
            raise EffectError(f"{self.where}: {key} can't be negative")
        read = {"their hp": lambda who: who.total("hp"), "their current hp": lambda who: who.hp}.get(
            of, lambda who: holder.total(of))
        return lambda who: percent * read(who) + flat

    def _scale(self):
        """How many times over the stats count, when they grow with one of the holder's stats."""
        if "of" not in self.table:
            return 1.0
        of, each = self.table["of"], self.source.number(self.table.get("per", 1))[0]
        if of == "base atk":
            value = self.holder.base_atk
        elif of == "energy cost":
            value = self.holder.energy_cost
        elif of == "team energy cost":
            value = sum(c.energy_cost for c in self.sim.characters)
        elif of in ("same element", "other elements"):
            same = sum(c.element == self.holder.element for c in self.sim.characters) - 1
            value = same if of == "same element" else len(self.sim.characters) - 1 - same
        elif of in STATS:
            value = self.holder.total(of, conversions=False) * (1 if of in FLAT else 100)
        else:
            raise EffectError(f"{self.where}: 'of' can't be {of!r}")
        return max(0.0, value - self.source.number(self.table.get("over", 0))[0]) / each

    def _resolve(self, stats, element):
        """Names such as "swirled%" depend on what happened."""
        found = {}
        for name, value in stats.items():
            names = [name]
            if name == "swirled%":
                names = [element + "%"] if element else []
            elif name == "absorbed%":
                names = [self.holder.absorbed + "%"] if self.holder.absorbed else []
            elif name == "own element%":
                names = [self.holder.element + "%"]
            elif name == "all elements%":
                names = [e + "%" for e in ELEMENTS]
            for each in names:
                found[each] = found.get(each, 0.0) + value
        return found

    def _apply(self, stats, element, incoming):
        table, source, holder, sim = self.table, self.source, self.holder, self.sim
        receivers = self._receivers(element, incoming)
        if table.get("when", "always") != "always":    # always: checked whenever the stats are read
            receivers = [each for each in receivers if all(test(each) for test in self.fits)]
        if self.stats or self.at_max:
            self._give_buff(receivers, element)
        for changed, amount in table.get("res", {}).items():
            changed = element if changed == "swirled" else changed
            for each in ELEMENTS if changed == "all" else [changed]:
                sim.enemy.lower_res(f"{self.name} {each}", each, source.percent(amount), self.seconds)
        if "def" in table:
            sim.enemy.lower_def(self.name, source.percent(table["def"]), self.seconds)
        swing, self.swung = self.swung, self.swung + 1
        if self.land:
            pattern = table.get("pattern", [1])        # such as [2, 3]: how often to repeat the hits
            for _ in range(pattern[swing % len(pattern)]):
                self.land(stats)
        if "energy_pattern" in table:
            holder.gain_energy(table["energy_pattern"][swing % len(table["energy_pattern"])])
        for each in receivers:
            if self.heal:
                holder.heal(each, self.heal(each))
            if self.drain:
                each.lose_hp(self.drain(each))
            if "energy" in table:
                each.gain_energy(source.number(table["energy"])[0])
            if "status" in table:
                each.set_status(table["status"], self.seconds)
            if "infuse" in table:
                each.infuse(self.name, table["infuse"], self.seconds)
            if table.get("reset_skill"):
                each.skill_cd.finish_one(sim.now)
            if "reduce_cooldown" in table:
                each.skill_cd.reduce(sim.now, source.frames(table["reduce_cooldown"]))
        if "particles" in table:
            sim.particles(source.number(table["particles"])[0],
                          table.get("particle_element", holder.element), holder.particle_delay)
        if table.get("shield"):
            sim.shield(self.seconds, None if table.get("by") == "anyone" else holder)

    def _give_buff(self, receivers, element):
        scaled, always = "of" in self.table, self.table.get("when", "always") == "always"
        applies = None
        if self.only or self.elements:
            applies = lambda hit: ((not self.only or hit.tag in self.only)     # noqa: E731
                                   and (not self.elements or hit.element in self.elements))
        if always and any(text.removeprefix("not ").startswith("enemy")
                          for text in as_list(self.table.get("while"))):
            wanted, applies = applies, lambda hit: self._allowed() and (wanted is None or wanted(hit))

        def grown(stats, scale):
            amounts = {name: value * scale for name, value in stats.items()}
            if self.cap is not None:
                amounts = {name: min(value, self.source.amount(name, self.cap))
                           for name, value in amounts.items()}
            return amounts

        def limited(receiver, amounts):
            """With on_field, the buff only counts while its receiver is on the field."""
            if not self.table.get("on_field"):
                return amounts
            return lambda: ((amounts() if callable(amounts) else amounts)
                            if self.sim.active is receiver else None)

        stats = self._resolve(self.stats, element)
        follows_active = always and "active" in as_list(self.table.get("to"))
        fixed = []                                     # get it even while off the field
        if follows_active:
            fixed = self._receivers(element, None, skip="active")
            receivers = self.sim.characters
        for each in receivers:
            given = grown(stats, 1 if always else self._scale())
            if always and (scaled or self.conditions or follows_active or self.fits):
                def given(receiver=each):
                    if self._allowed() and all(test(receiver) for test in self.fits) and (
                            not follows_active or receiver is self.sim.active or receiver in fixed):
                        return grown(stats, self._scale())
                    return None
            options = {"applies": applies, "converted": scaled}
            if self.stacks == 1:
                each.buff(self.name, self.seconds, limited(each, given), **options)
            elif self.table.get("separate"):
                slots = [f"{self.name} #{i + 1}" for i in range(self.stacks)]
                oldest = min(slots, key=lambda s: each.buffs[s].until if s in each.buffs else 0)
                each.buff(oldest, self.seconds, limited(each, given), **options)
                if all(map(each.has_buff, slots)):
                    each.set_status(self.name + " at max", min(
                        each.buffs[slot].until for slot in slots) - self.sim.now)
                    if self.at_max:
                        each.buff(self.name + " at max", min(
                            each.buffs[slot].until for slot in slots) - self.sim.now, self.at_max, **options)
            else:
                count = min(self.stacks, 1 + (each.effect_stacks.get(self.name, 0)
                                              if each.has_buff(self.name) else 0))
                each.effect_stacks[self.name] = count
                total = {name: value * count for name, value in given.items()}
                if count == self.stacks:
                    each.set_status(self.name + " at max", self.seconds)
                    for name, value in self.at_max.items():
                        total[name] = total.get(name, 0.0) + value
                each.buff(self.name, self.seconds, limited(each, total), **options)


def add_effects(sim, holder, tables, where, values=None, refinement=1):
    """Connect a list of effects to a fight."""
    tables = [t for t in tables if available(t, holder.constellation)]
    known = {t[key] for t in tables for key in ("name", "status") if key in t} | set(holder.known_statuses)
    source = Source(holder, where, values, refinement)
    for number, table in enumerate(tables, 1):
        Effect(sim, holder, table, source, number, known)
