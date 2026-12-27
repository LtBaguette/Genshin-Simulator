"""Reads a team file: characters, weapons, artifacts, fight settings and variants.

Team files use the numbers you see in the game, so ATK% 46.6 is written 46.6.
"""
import copy
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(__file__).parent / "data"


def read_data(name):
    return json.loads((DATA / f"{name}.json").read_text())


CHARACTERS, CHARACTER_CURVES = read_data("characters"), read_data("character_curves")
WEAPONS, WEAPON_CURVES = read_data("weapons"), read_data("weapon_curves")
TALENTS = read_data("talents")

PIECES = ("flower", "plume", "sands", "goblet", "circlet")
ELEMENTS = ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro", "physical")
ELEMENT_BONUSES = tuple(e + "%" for e in ELEMENTS)
FLAT_STATS = {"hp", "atk", "def", "em"}

# 5-star main stats at +0 and +20. They grow by the same amount each level.
MAIN_STATS = {
    "hp": (717, 4780), "atk": (47, 311), "hp%": (7.0, 46.6), "atk%": (7.0, 46.6),
    "def%": (8.7, 58.3), "em": (28, 186.5), "er": (7.8, 51.8), "cr": (4.7, 31.1),
    "cd": (9.3, 62.2), "healing%": (5.4, 35.9), "physical%": (8.7, 58.3),
    **{e: (7.0, 46.6) for e in ELEMENT_BONUSES if e != "physical%"},
}
ALLOWED_MAIN_STATS = {
    "flower": {"hp"}, "plume": {"atk"},
    "sands": {"hp%", "atk%", "def%", "em", "er"},
    "goblet": {"hp%", "atk%", "def%", "em", *ELEMENT_BONUSES},
    "circlet": {"hp%", "atk%", "def%", "em", "cr", "cd", "healing%"},
}
# The largest single 5-star substat roll, and the KQMS average roll.
MAX_ROLL = {"hp": 298.75, "atk": 19.45, "def": 23.15, "hp%": 5.83, "atk%": 5.83, "def%": 7.29,
            "em": 23.31, "er": 6.48, "cr": 3.89, "cd": 7.77}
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


class TeamFileError(Exception):
    """Something in the team file is wrong. The message says what and where."""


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


@dataclass
class Fight:
    duration: int
    enemy_level: int
    enemy_res: dict
    swap_delay: int
    human_delay: int
    clear_particles: tuple | None


@dataclass
class Team:
    name: str
    builds: list
    fight: Fight
    rotation: object
    warnings: list


def check_keys(table, allowed, where):
    unknown = set(table) - set(allowed)
    if unknown:
        raise TeamFileError(f"{where}: unknown setting {', '.join(sorted(unknown))}. "
                            f"Allowed: {', '.join(sorted(allowed))}")


def ascension_at(entry, level, ascended, where):
    """Pick the ascension bonus for a level. At 80, `ascended = false` means 80/80, not 80/90."""
    steps = entry["promotion"]
    if not 1 <= level <= 90:
        raise TeamFileError(f"{where}: level must be 1 to 90")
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
        spot = f"{where} {piece}"
        if piece not in table:
            warnings.append(f"{spot}: empty")
            continue
        artifact = table[piece]
        check_keys(artifact, {"set", "level", "main", "main_value", "subs"}, spot)
        main, level = artifact.get("main"), artifact.get("level", 20)
        if main not in ALLOWED_MAIN_STATS[piece]:
            raise TeamFileError(f"{spot}: main stat {main!r} is not possible here. "
                                f"Allowed: {', '.join(sorted(ALLOWED_MAIN_STATS[piece]))}")
        if not 0 <= level <= 20:
            raise TeamFileError(f"{spot}: level must be 0 to 20")
        low, high = MAIN_STATS[main]
        add(mains, main, artifact.get("main_value", low + (high - low) * level / 20))
        if "set" in artifact:
            sets[artifact["set"]] = sets.get(artifact["set"], 0) + 1

        lines = artifact.get("subs", {})
        check_keys(lines, MAX_ROLL, f"{spot} subs")
        rolls = 0
        for stat, value in lines.items():
            add(subs, stat, value)
            needed = value / MAX_ROLL[stat]
            rolls += max(1, needed)
            if needed > 6.02:
                warnings.append(f"{spot}: {stat} {value} is more than one substat can reach")
            if stat == main:
                warnings.append(f"{spot}: {stat} is both the main stat and a substat")
        if len(lines) > 4:
            warnings.append(f"{spot}: {len(lines)} substats, but artifacts have at most 4")
        if rolls > 4 + level // 4 + 0.05:
            warnings.append(f"{spot}: these substats need more rolls than a +{level} artifact has")
    return mains, subs, sets


def read_build(name, table, warnings):
    from .gear import SETS, WEAPON_TYPES
    from .kits import KITS
    if name not in KITS:
        raise TeamFileError(f"{name!r} is not implemented. Available: {', '.join(sorted(KITS))}")
    check_keys(table, {"level", "ascended", "constellation", "talents", "weapon", "artifacts",
                       "extra_stats"}, name)
    entry, level = CHARACTERS[name], table.get("level", 90)
    talents = list(table.get("talents", [10, 10, 10]))
    if len(talents) != 3 or not all(isinstance(t, int) and 1 <= t <= 10 for t in talents):
        raise TeamFileError(f"{name}: talents must be three levels from 1 to 10, as "
                            "[normal, skill, burst], without the constellation bonus")
    constellation = table.get("constellation", 0)
    if not 0 <= constellation <= 6:
        raise TeamFileError(f"{name}: constellation must be 0 to 6")

    weapon = table.get("weapon", {})
    check_keys(weapon, {"name", "level", "ascended", "refinement"}, f"{name} weapon")
    weapon_name = weapon.get("name")
    if weapon_name not in WEAPON_TYPES:
        raise TeamFileError(f"{name}: weapon {weapon_name!r} is not implemented. "
                            f"Available: {', '.join(sorted(WEAPON_TYPES))}")
    if WEAPON_TYPES[weapon_name] != KITS[name].weapon_type:
        raise TeamFileError(f"{name} can't use {weapon_name}: it is a {WEAPON_TYPES[weapon_name]}")
    refinement = weapon.get("refinement", 1)
    if not 1 <= refinement <= 5:
        raise TeamFileError(f"{name}: refinement must be 1 to 5")

    step = ascension_at(entry, level, table.get("ascended", True), name)
    base = {stat: entry["base"][stat] * CHARACTER_CURVES[entry["curve"][stat]][level - 1] + step.get(stat, 0)
            for stat in ("hp", "attack", "defense")}
    weapon_data, weapon_level = WEAPONS[weapon_name], weapon.get("level", 90)
    weapon_step = ascension_at(weapon_data, weapon_level, weapon.get("ascended", True),
                               f"{name} weapon")
    growth = {stat: WEAPON_CURVES[curve][weapon_level - 1]
              for stat, curve in weapon_data["curve"].items()}
    base["attack"] += weapon_data["base"]["attack"] * growth["attack"] + weapon_step.get("attack", 0)

    stats = {"cr": 0.05, "cd": 0.50, "er": 1.0}
    if step.get("specialized"):
        add(stats, SPECIALIZED[entry["specialized"]], step["specialized"])
    if weapon_data["specialized"]:
        add(stats, SPECIALIZED[weapon_data["specialized"]],
            weapon_data["base"]["specialized"] * growth["specialized"])

    mains, subs, sets = read_artifacts(table.get("artifacts", {}), f"{name} artifacts", warnings)
    for set_name in sets:
        if set_name not in SETS:
            raise TeamFileError(f"{name}: artifact set {set_name!r} is not implemented. "
                                f"Available: {', '.join(sorted(SETS))}")
    extra = table.get("extra_stats", {})
    check_keys(extra, {*MAIN_STATS, "def", "dmg%"}, f"{name} extra_stats")
    artifact_stats = {}
    for source in (mains, subs, extra):
        for stat, value in source.items():
            add(artifact_stats, stat, as_fraction(stat, value))
    for stat, value in artifact_stats.items():
        add(stats, stat, value)
    return Build(name, level, constellation, talents, TALENTS[name], weapon_name, refinement,
                 base["attack"], base["hp"], base["defense"], stats, sets, weapon_level,
                 artifact_stats, mains, subs)


def read_fight(table):
    check_keys(table, {"duration", "enemy_level", "enemy_res", "swap_delay", "human_delay",
                       "clear_particles_every"}, "fight")
    given = table.get("enemy_res", 10)
    if isinstance(given, dict):
        check_keys(given, {*ELEMENTS, "other"}, "fight enemy_res")
        resistances = {e: given.get(e, given.get("other", 10)) / 100 for e in ELEMENTS}
    else:
        resistances = {e: given / 100 for e in ELEMENTS}
    every = table.get("clear_particles_every", [8, 12])
    return Fight(round(table.get("duration", 200) * 60), table.get("enemy_level", 100), resistances,
                 table.get("swap_delay", 12), table.get("human_delay", 0),
                 tuple(round(s * 60) for s in every) if every else None)


def merge(base, changes):
    """Changes replace settings one by one. A list or value replaces the old one whole."""
    result = copy.deepcopy(base)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            # Switching between the KQMS shortcut and real pieces replaces the whole block.
            to_standard = "standard" in value and "standard" not in result[key]
            to_pieces = "standard" in result[key] and any(
                isinstance(value.get(piece), dict) for piece in PIECES)
            if key in ("rolls", "sets") or key == "artifacts" and (to_standard or to_pieces):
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


def load_team(path, variant=None):
    from .rotation import Rotation
    table = load(path)
    every_variant = table.pop("variants", {})
    if variant is not None:
        if variant not in every_variant:
            raise TeamFileError(f"no variant {variant!r}. Available: {', '.join(every_variant)}")
        table = merge(table, every_variant[variant])
    check_keys(table, {"name", "fight", "characters", "rotation"}, str(path))
    warnings = []
    characters = table.get("characters", {})
    if not 1 <= len(characters) <= 4:
        raise TeamFileError("a team needs 1 to 4 characters")
    builds = [read_build(name, entry, warnings) for name, entry in characters.items()]
    rotation = Rotation(table.get("rotation", []), [b.name for b in builds])
    return Team(table.get("name", Path(path).stem), builds, read_fight(table.get("fight", {})),
                rotation, warnings)
