"""Your own artifacts on Hu Tao: builds the team behind a result on the website and simulates it.

The browser runs this file (see worker.js), and so do the tests. The rotation, talents and fight come from the
team file in teams/, and the characters' builds from results.js, so a team is written down only once.
"""
import copy
import json
import math
from itertools import combinations
from pathlib import Path

from gsim.artifacts import ALLOWED_MAIN_STATS, MAX_ROLL, PIECES, plain
from gsim.build import ELEMENTS, KQMS_ROLL, load, read_team
from gsim.errors import ArtifactError, TeamFileError, UnsupportedMechanic
from gsim.report import simulate

TEAMS = Path(__file__).resolve().parent / "teams"
if not TEAMS.exists():
    TEAMS = Path(__file__).resolve().parent.parent / "teams"
# What the website calls each stat, and what team files call it.
STATS = {"HP": "hp", "ATK": "atk", "DEF": "def", "HP%": "hp%", "ATK%": "atk%", "DEF%": "def%", "EM": "em",
         "ER": "er", "CRIT Rate": "cr", "CRIT DMG": "cd", "Healing": "healing%",
         **{f"{element.title()} DMG": f"{element}%" for element in ELEMENTS}}
LABELS = {stat: label for label, stat in STATS.items()}


def kqms(sets, main, rolls):
    """The artifacts of a build on the website, such as "EM / Pyro DMG / CRIT Rate", "10 CRIT DMG, 6 CRIT Rate"."""
    counts = [roll.split(" ", 1) for roll in rolls.split(", ")]
    return {"standard": "kqms", "sets": {plain(sets.removeprefix("4pc ")): 4},
            **{piece: STATS[stat] for piece, stat in zip(PIECES[2:], main.split(" / "))},
            "rolls": {STATS[stat]: int(count) for count, stat in counts}}


def check_totals(mains, subs):
    """Refuse substat totals that five 5-star artifacts can't have.

    A +20 artifact has 9 rolls on 4 different substats, so at most 6 of them are on the same one. No substat can
    be the piece's main stat. The numbers in the game are rounded, so there is a little room.
    """
    rolls = {}
    for stat, value in subs.items():
        label, unit = LABELS[stat], "%" if stat not in ("hp", "atk", "def", "em") else ""
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ArtifactError(f"{label} must be a number that isn't negative.")
        room, best = 0.25 if unit else 2.5, MAX_ROLL[stat]
        rolls[stat] = count = max(0, math.ceil((value - room) / best)) or int(value > 0)
        if value < 0.7 * best * count - room:
            raise ArtifactError(f"{label.rstrip('%')} {value:g}{unit} isn't possible: one substat roll gives "
                                f"{0.7 * best:.1f}{unit} to {best:.1f}{unit}, and no number of rolls adds up to it.")
    for size in range(1, len(rolls) + 1):
        for group in combinations(rolls, size):
            # The other substats of a piece need at least one roll each.
            free = [min(4, sum(stat != main for stat in group)) for main in mains]
            most, needed = sum(5 + count for count in free if count), sum(rolls[stat] for stat in group)
            if needed <= most:
                continue
            if size == 1:
                stat, unit = group[0], "%" if group[0] not in ("hp", "atk", "def", "em") else ""
                raise ArtifactError(f"{LABELS[stat].rstrip('%')} {subs[stat]:g}{unit} is too high: substats can give "
                                    f"at most {most * MAX_ROLL[stat]:.1f}{unit} with these main stats.")
            names = [LABELS[stat] for stat in group]
            raise ArtifactError(f"{', '.join(names[:-1])} and {names[-1]} are too high together: they need at least "
                                f"{needed} substat rolls, and five artifacts have at most {most} for them.")


def own_artifacts(sets, main, subs):
    """Artifacts from the totals of all five pieces. Returns (artifacts, extra stats) for a team file."""
    mains = ["hp", "atk", *(STATS.get(stat) for stat in main)]
    for piece, stat in zip(PIECES, mains):
        if stat not in ALLOWED_MAIN_STATS[piece]:
            raise ArtifactError(f"{piece.title()}: this main stat isn't possible.")
    if unknown := [label for label in subs if STATS.get(label) not in MAX_ROLL]:
        raise ArtifactError(f"{unknown[0]} isn't a substat.")
    subs = {STATS[label]: value for label, value in subs.items()}
    check_totals(mains, subs)
    pieces = {piece: {"main": stat} for piece, stat in zip(PIECES, mains)}
    for piece in PIECES[:4]:                       # which piece is from another set makes no difference
        pieces[piece]["set"] = plain(sets)
    return pieces, subs


def team_table(setup, row):
    """The team file of a result. `row` has a weapon, a set and either `main` and `rolls` or `own` artifacts."""
    table = copy.deepcopy(load(TEAMS / f"{setup['file']}.toml"))
    table.pop("variants", None)
    hutao = {"cons": setup["c"], **row}
    for name, build in {"hutao": hutao, **setup["others"]}.items():
        character = table["characters"][name]
        weapon, refinement = build["weapon"].rsplit(" R", 1)
        character["constellation"] = build["cons"]
        character["weapon"] = {"name": plain(weapon), "refinement": int(refinement)}
        if "own" in build:
            character["artifacts"], character["extra_stats"] = own_artifacts(build["set"], **build["own"])
        else:
            character["artifacts"] = kqms(build["set"], build["main"], build["rolls"])
    return table


def read_results(path):
    """The data in results.js, for the tests."""
    text = Path(path).read_text()
    return json.loads(text[text.index("{", text.index("const RESULTS")):text.rindex("}") + 1])


def kqms_row(results, row):
    """What `team_table` needs to build the team of a result."""
    return {"weapon": results["weapons"][row["w"]][0], "set": results["sets"][row["a"]], "main": row["m"],
            "rolls": row["r"]}


def own_row(results, row):
    """The same build, but written the way the website sends a visitor's artifacts."""
    build, extra = kqms_row(results, row), {}
    for roll in row["r"].split(", "):
        count, label = roll.split(" ", 1)
        extra[STATS[label]] = int(count)
    subs = {LABELS[stat]: round(value * (2 + extra.get(stat, 0)), 2) for stat, value in KQMS_ROLL.items()}
    return {"weapon": build["weapon"], "set": build["set"], "own": {"main": row["m"].split(" / "), "subs": subs}}


def prepare(setup, row):
    return read_team(team_table(setup, row), setup["file"])


def fights(team, runs, order, seed=1):
    """Yields the DPS of each character in one fight after another. Their average is what `simulate` gives."""
    for number in range(runs):
        each = simulate(team, 1, seed=seed + number).by_character()
        yield [each[name] for name in order]


prepared = {}                                      # the browser's current job, so its team is only read once


def fight(job, number):
    """One fight for the browser: {"dps": [each character]}, or {"error": a message for the visitor}."""
    try:
        if job not in prepared:
            prepared.clear()
            table = json.loads(job)
            prepared[job] = prepare(table["setup"], table["row"]), table["setup"]["order"]
        team, order = prepared[job]
        return json.dumps({"dps": next(fights(team, 1, order, number))})
    except (TeamFileError, UnsupportedMechanic) as error:
        return json.dumps({"error": str(error)})
