"""Reads a team file: characters, weapons, artifacts, fight settings and variants.

Team files use the numbers you see in the game, so ATK% 46.6 is written 46.6.
"""
import copy
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .artifacts import (ALLOWED_MAIN_STATS, MAIN_STATS, CUSTOM, PIECES, Collection,
                        check_piece, main_stat_value)
from .content import Content
from .effects import STATS
from .errors import TeamFileError

DATA = Path(__file__).parent / "data"


def read_data(name):
    return json.loads((DATA / f"{name}.json").read_text())


CHARACTER_CURVES, WEAPON_CURVES = read_data("character_curves"), read_data("weapon_curves")

ELEMENTS = ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro", "physical")
# Game versions a team file can ask for. The betas are unreleased and can still change.
VERSIONS = {"live": "live", "7.4 beta 1": "7.4 beta 1", "7.4 beta 2": "7.4 beta 1",
            "7.4 beta 3": "7.4 beta 3"}
SPECIAL_REACTIONS = {"stellar", "lunar-charged", "lunar-crystallize", "lunar-bloom"}
FLAT_STATS = {"hp", "atk", "def", "em"}
# Short names people use, and the full ones.
ALIASES = {"kazuha": "kaedeharakazuha", "raiden": "raidenshogun", "ayaka": "kamisatoayaka",
           "ayato": "kamisatoayato", "itto": "aratakiitto", "kokomi": "sangonomiyakokomi",
           "sara": "kujousara", "kuki": "kukishinobu", "heizou": "shikanoinheizou",
           "mizuki": "yumemizukimizuki", "yae": "yaemiko", "childe": "tartaglia"}

# The average roll in the KQM standards.
KQMS_ROLL = {"hp": 253.94, "atk": 16.54, "def": 19.68, "hp%": 4.96, "atk%": 4.96, "def%": 6.20,
             "em": 19.82, "er": 5.51, "cr": 3.31, "cd": 6.62}

SPECIALIZED = {"FIGHT_PROP_CRITICAL": "cr", "FIGHT_PROP_CRITICAL_HURT": "cd",
               "FIGHT_PROP_ATTACK_PERCENT": "atk%", "FIGHT_PROP_CHARGE_EFFICIENCY": "er",
               "FIGHT_PROP_ELEMENT_MASTERY": "em", "FIGHT_PROP_HP_PERCENT": "hp%",
               "FIGHT_PROP_DEFENSE_PERCENT": "def%", "FIGHT_PROP_HEAL_ADD": "healing%",
               "FIGHT_PROP_PHYSICAL_ADD_HURT": "physical%", "FIGHT_PROP_FIRE_ADD_HURT": "pyro%",
               "FIGHT_PROP_WATER_ADD_HURT": "hydro%", "FIGHT_PROP_ELEC_ADD_HURT": "electro%",
               "FIGHT_PROP_ICE_ADD_HURT": "cryo%", "FIGHT_PROP_WIND_ADD_HURT": "anemo%",
               "FIGHT_PROP_ROCK_ADD_HURT": "geo%", "FIGHT_PROP_GRASS_ADD_HURT": "dendro%"}


@dataclass
class Build:
    """One character, ready to fight. Stats are fractions, except HP, ATK, DEF and EM."""
    name: str
    level: int
    constellation: int
    talents: list
    talent_data: dict
    weapon: str
    refinement: int
    base_atk: float
    base_hp: float
    base_def: float
    stats: dict
    sets: dict
    weapon_level: int
    artifact_stats: dict
    main_stats: dict = field(default_factory=dict)
    substats: dict = field(default_factory=dict)
    dash: int = 20                   # frames
    jump: int = 31
    dash_jump: int = 4               # frame of a dash at which a jump works
    notes: str = ""                  # what the simulation leaves out for this character


@dataclass
class Fight:
    duration: int
    enemy_level: int
    enemy_res: dict
    swap_delay: int
    human_delay: int
    clear_particles: tuple | None
    freezable: bool = True
    shielded: bool = False
    enable: tuple = ()
    plunge_collision: bool = False


@dataclass
class Team:
    name: str
    builds: list
    fight: Fight
    rotation: object
    warnings: list
    content: object                  # the characters, weapons and sets it can use
    buffs: list = field(default_factory=list)       # effects written in the team file
    version: str = "live"            # which numbers to use for characters a beta changes


def check_keys(table, allowed, where):
    unknown = set(table) - set(allowed)
    if unknown:
        raise TeamFileError(f"{where}: unknown setting {', '.join(sorted(unknown))}. "
                            f"Allowed: {', '.join(sorted(allowed))}")


def ascension_at(entry, level, ascended, where):
    """Pick the ascension bonus for a level. At 80, `ascended = false` means 80/80, not 80/90."""
    steps = entry["promotion"]
    if not (1 <= level <= 90 or level in (95, 100)):
        raise TeamFileError(f"{where}: level must be 1 to 90, 95 or 100")
    for index, step in enumerate(steps):
        if level < step["maxlevel"] or (level == step["maxlevel"] and
                                        (not ascended or index == len(steps) - 1)):
            return step
    return steps[-1]


def as_fraction(stat, value):
    return value if stat in FLAT_STATS else value / 100


def add(total, stat, value):
    total[stat] = total.get(stat, 0.0) + value


def kqms_substats(rolls, mains, where):
    """20 fixed rolls (2 of each) plus up to 20 of your choice, within the KQMS limits."""
    check_keys(rolls, KQMS_ROLL, where)
    if sum(rolls.values()) > 20:
        raise TeamFileError(f"{where}: {sum(rolls.values())} rolls, but KQMS allows 20")
    for stat, count in rolls.items():
        limit = 2 * sum(main != stat for main in mains)
        if count > limit:
            raise TeamFileError(f"{where}: {count} rolls of {stat}, but KQMS allows {limit} "
                                "with these main stats")
    return {stat: value * (2 + rolls.get(stat, 0)) for stat, value in KQMS_ROLL.items()}


def read_artifacts(table, where, warnings):
    """Returns (main stats, substats, set piece counts), in in-game numbers."""
    mains, subs, sets = {}, {}, {}
    if "standard" in table:
        check_keys(table, {"standard", "sets", "sands", "goblet", "circlet", "rolls"}, where)
        if table["standard"] != "kqms":
            raise TeamFileError(f"{where}: the only standard available is \"kqms\"")
        chosen = {"flower": "hp", "plume": "atk",
                  **{p: table.get(p) for p in ("sands", "goblet", "circlet")}}
        for piece, main in chosen.items():
            if main not in ALLOWED_MAIN_STATS[piece]:
                raise TeamFileError(f"{where}: {piece} can't have main stat {main!r}")
            add(mains, main, MAIN_STATS[main][1])
        subs = kqms_substats(table.get("rolls", {}), chosen.values(), f"{where} rolls")
        sets = dict(table.get("sets", {}))
        if sum(sets.values()) > 5:
            raise TeamFileError(f"{where}: more than 5 set pieces")
        return mains, subs, sets

    check_keys(table, PIECES, where)
    for piece in PIECES:
        if piece not in table:
            warnings.append(f"{where} {piece}: empty")
            continue
        artifact, rarity = table[piece], table[piece].get("rarity", 5)
        warnings += check_piece(artifact, piece, f"{where} {piece}")
        main, level = artifact["main"], artifact.get("level", 20 if rarity == 5 else 16)
        add(mains, main, artifact.get("main_value", main_stat_value(main, level, rarity)))
        if "set" in artifact:
            sets[artifact["set"]] = sets.get(artifact["set"], 0) + 1
        for stat, value in artifact.get("subs", {}).items():
            add(subs, stat, value)
    return mains, subs, sets


def missing(kind, name, options, facts):
    """Explain what is not implemented, with the official effect so it can be added."""
    text = f"{kind} {name!r} is not implemented"
    if facts:
        effect = facts.get("effect") or " / ".join(facts[n] for n in "124" if facts.get(n))
        text = (f"the effect of {facts.get('title', name)} is not implemented"
                + (f": \"{effect}\"" if effect else ""))
        return (text + "\n  Add it in custom/ (see docs/adding-content.md), or put "
                "ignore_missing = true at the top of the team file to go on without it.")
    return text + f". Available: {', '.join(sorted(options))}"


def base_numbers(entry, curves, level, ascended, where):
    """Base stats and the ascension or weapon stat at a level."""
    step = ascension_at(entry, level, ascended, where)
    base = {stat: entry["base"][stat] * curves[entry["curve"][stat]][level - 1] + step.get(stat, 0)
            for stat in ("hp", "attack", "defense") if stat in entry["base"]}
    return base, step


def read_weapon(name, table, kit, content, ignore_missing, warnings):
    """Returns (weapon name, refinement, level, base ATK, its extra stat)."""
    check_keys(table, {"name", "level", "ascended", "refinement"}, f"{name} weapon")
    weapon, facts = table.get("name"), content.weapon_facts.get(table.get("name"))
    if weapon not in content.weapons and not (facts and not facts["effect"]):
        if not facts or not ignore_missing:
            raise TeamFileError(f"{name}: " + missing("weapon", weapon, content.weapons, facts))
        warnings.append(f"{name}: the effect of {facts['title']} is not simulated")
    if content.weapon_types[weapon] != kit.weapon_type:
        raise TeamFileError(f"{name} can't use {weapon}: it is a {content.weapon_types[weapon]}")
    refinement, level = table.get("refinement", 1), table.get("level", 90)
    if not 1 <= refinement <= 5:
        raise TeamFileError(f"{name}: refinement must be 1 to 5")
    if weapon in content.weapon_stats:             # an invented weapon, with its own numbers
        own = content.weapon_stats[weapon]
        return weapon, refinement, level, own["base_atk"], {
            stat: as_fraction(stat, value) for stat, value in own["stats"].items()}
    if not 1 <= level <= 90:
        raise TeamFileError(f"{name} weapon: level must be 1 to 90")
    base, _ = base_numbers(facts, WEAPON_CURVES, level, table.get("ascended", True), f"{name} weapon")
    extra = {}
    if facts["specialized"]:
        growth = WEAPON_CURVES[facts["curve"]["specialized"]][level - 1]
        extra[SPECIALIZED[facts["specialized"]]] = facts["base"]["specialized"] * growth
    return weapon, refinement, level, base["attack"], extra


def read_build(name, table, warnings, content=None, collection=None, used=None, ignore_missing=False):
    content = content or Content()
    collection, used = collection or Collection(), {} if used is None else used
    if name not in content.kits:
        raise TeamFileError(
            f"{name!r} is not implemented. Available: {', '.join(sorted(content.kits))}.\n"
            "  You can describe a character in custom/characters/: see docs/adding-content.md")
    kit = content.kits[name]
    check_keys(table, {"level", "ascended", "constellation", "talents", "weapon", "artifacts",
                       "extra_stats"}, name)
    level, talents = table.get("level", 90), list(table.get("talents", [10, 10, 10]))
    if len(talents) != 3 or not all(isinstance(t, int) and 1 <= t <= 10 for t in talents):
        raise TeamFileError(f"{name}: talents must be three levels from 1 to 10, as "
                            "[normal, skill, burst], without the constellation bonus")
    constellation = table.get("constellation", 0)
    if not 0 <= constellation <= 6:
        raise TeamFileError(f"{name}: constellation must be 0 to 6")

    stats = {"cr": 0.05, "cd": 0.50, "er": 1.0}
    if name in content.character_stats:            # an invented character, with its own numbers
        own = content.character_stats[name]
        base = {"hp": own["hp"], "attack": own["atk"], "defense": own["def"]}
        for stat, value in own.get("stats", {}).items():
            add(stats, stat, as_fraction(stat, value))
        talent_data, moves = {}, {}
    else:
        facts = content.character_facts[name]
        base, step = base_numbers(facts, CHARACTER_CURVES, level, table.get("ascended", True), name)
        if step.get("specialized"):
            add(stats, SPECIALIZED[facts["specialized"]], step["specialized"])
        talent_data = content.talents[name]
        moves = {move: facts[move] for move in ("dash", "jump", "dash_jump")}

    weapon, refinement, weapon_level, weapon_atk, extra = read_weapon(
        name, table.get("weapon", {}), kit, content, ignore_missing, warnings)
    for stat, value in extra.items():
        add(stats, stat, value)

    pieces, names = collection.resolve(table.get("artifacts", {}), name, f"{name} artifacts")
    for each in names:
        if each in used:
            raise TeamFileError(f"{name} and {used[each]} both wear the saved artifact {each!r}")
        used[each] = name
    mains, subs, sets = read_artifacts(pieces, f"{name} artifacts", warnings)
    for set_name in list(sets):
        facts = content.set_facts.get(set_name)
        if sets[set_name] >= 4 and set_name in content.two_piece_only:
            if not ignore_missing:
                raise TeamFileError(f"{name}: " + missing("artifact set", set_name, content.sets, facts))
            warnings.append(f"{name}: only the 2-piece effect of {facts['title']} is simulated")
        if set_name not in content.sets:
            if sets[set_name] >= 2 and not (facts and ignore_missing):
                raise TeamFileError(f"{name}: " + missing("artifact set", set_name, content.sets, facts))
            if sets[set_name] >= 2:
                warnings.append(f"{name}: the effect of {facts['title']} is not simulated")
            elif not facts:
                raise TeamFileError(f"{name}: unknown artifact set {set_name!r}")
            del sets[set_name]
    extra = table.get("extra_stats", {})
    check_keys(extra, STATS, f"{name} extra_stats")
    artifact_stats = {}
    for source in (mains, subs, extra):
        for stat, value in source.items():
            add(artifact_stats, stat, as_fraction(stat, value))
    for stat, value in artifact_stats.items():
        add(stats, stat, value)
    return Build(name, level, constellation, talents, talent_data, weapon, refinement,
                 base["attack"] + weapon_atk, base["hp"], base["defense"], stats, sets, weapon_level,
                 artifact_stats, mains, subs, notes=getattr(kit, "notes", ""), **moves)


def read_fight(table):
    check_keys(table, {"duration", "enemy_level", "enemy_res", "swap_delay", "human_delay",
                       "clear_particles_every", "freezable", "shielded", "enable", "plunge_collision"}, "fight")
    given = table.get("enemy_res", 10)
    if isinstance(given, dict):
        check_keys(given, {*ELEMENTS, "other"}, "fight enemy_res")
        resistances = {e: given.get(e, given.get("other", 10)) / 100 for e in ELEMENTS}
    else:
        resistances = {e: given / 100 for e in ELEMENTS}
    every, enable = table.get("clear_particles_every", [8, 12]), table.get("enable", [])
    if unknown := set(enable) - SPECIAL_REACTIONS:
        raise TeamFileError(f"fight enable: unknown {', '.join(sorted(unknown))}. "
                            f"Allowed: {', '.join(sorted(SPECIAL_REACTIONS))}")
    return Fight(round(table.get("duration", 200) * 60), table.get("enemy_level", 100), resistances,
                 table.get("swap_delay", 12), table.get("human_delay", 0),
                 tuple(round(s * 60) for s in every) if every else None,
                 table.get("freezable", True), table.get("shielded", False), tuple(enable),
                 table.get("plunge_collision", False))


def merge(base, changes):
    """Changes replace settings one by one. A list or value replaces the old one whole."""
    result = copy.deepcopy(base)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            # Switching between the KQMS shortcut and real pieces replaces the whole block.
            to_standard = "standard" in value and "standard" not in result[key]
            to_pieces = "standard" in result[key] and any(
                isinstance(value.get(piece), dict)
                or value.get(piece, "hp") not in MAIN_STATS for piece in PIECES)
            if key in ("rolls", "sets", *PIECES) or key == "artifacts" and (to_standard or to_pieces):
                result[key] = copy.deepcopy(value)
            else:
                result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load(path):
    try:
        return tomllib.loads(Path(path).read_text())
    except FileNotFoundError:
        raise TeamFileError(f"no such file: {path}") from None
    except tomllib.TOMLDecodeError as error:
        raise TeamFileError(f"{path}: {error}") from None


def variants(path):
    return list(load(path).get("variants", {}))


def load_team(path, variant=None, custom=None):
    table = load(path)
    every_variant = table.pop("variants", {})
    if variant is not None:
        if variant not in every_variant:
            raise TeamFileError(f"no variant {variant!r}. Available: {', '.join(every_variant)}")
        table = merge(table, every_variant[variant])
    return read_team(table, path, custom)


def read_team(table, path, custom=None):
    """A team from the settings of a team file. The path is for its name and for messages."""
    from .rotation import Rotation
    check_keys(table, {"name", "fight", "characters", "rotation", "buffs", "ignore_missing",
                       "version"}, str(path))
    warnings, version = [], table.get("version", "live")
    if version not in VERSIONS:
        raise TeamFileError(f"unknown version {version!r}. Available: {', '.join(VERSIONS)}")
    if version != "live":
        warnings.append(f"uses numbers from {version}, which are unofficial and can still change")
    characters = table.get("characters", {})
    if not 1 <= len(characters) <= 4:
        raise TeamFileError("a team needs 1 to 4 characters")
    content, collection, used = Content(custom), Collection(custom or CUSTOM), {}
    characters = {ALIASES.get(name, name): entry for name, entry in characters.items()}
    builds = [read_build(name, entry, warnings, content, collection, used, table.get("ignore_missing"))
              for name, entry in characters.items()]
    rotation = Rotation(table.get("rotation", []), [b.name for b in builds], ALIASES)
    buffs = [{key: ALIASES.get(value, value) if key in ("by", "to") and isinstance(value, str) else value
              for key, value in buff.items()} for buff in table.get("buffs", [])]
    return Team(table.get("name", Path(path).stem), builds, read_fight(table.get("fight", {})),
                rotation, warnings, content, buffs, VERSIONS[version])
