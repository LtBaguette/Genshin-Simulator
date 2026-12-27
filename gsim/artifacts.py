"""Artifacts: stats of a piece, checks for impossible ones, and your saved collection.

    python -m gsim.artifacts add       save a new artifact, answering a few questions
    python -m gsim.artifacts list      show the saved ones

Saved artifacts live in custom/artifacts.toml. A custom/artifacts.json exported by a scanner or by
Genshin Optimizer (the "GOOD" format) is read as well.
"""
import json
import re
import sys
import tomllib
from pathlib import Path

from .errors import ArtifactError

PIECES = ("flower", "plume", "sands", "goblet", "circlet")
ELEMENT_BONUSES = tuple(e + "%" for e in (
    "pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro", "physical"))

# Main stats at +0 and at the highest level. They grow by the same amount each level.
MAIN_STATS = {
    "hp": (717, 4780), "atk": (47, 311), "hp%": (7.0, 46.6), "atk%": (7.0, 46.6),
    "def%": (8.7, 58.3), "em": (28, 186.5), "er": (7.8, 51.8), "cr": (4.7, 31.1),
    "cd": (9.3, 62.2), "healing%": (5.4, 35.9), "physical%": (8.7, 58.3),
    **{e: (7.0, 46.6) for e in ELEMENT_BONUSES if e != "physical%"},
}
FOUR_STAR_MAIN_STATS = {
    "hp": (645, 3571), "atk": (42, 232), "hp%": (6.3, 34.8), "atk%": (6.3, 34.8),
    "def%": (7.9, 43.5), "em": (25.2, 139.3), "er": (7.0, 38.7), "cr": (4.2, 23.2),
    "cd": (8.4, 46.4), "healing%": (4.8, 26.8), "physical%": (7.9, 43.5),
    **{e: (6.3, 34.8) for e in ELEMENT_BONUSES if e != "physical%"},
}
ALLOWED_MAIN_STATS = {
    "flower": {"hp"}, "plume": {"atk"},
    "sands": {"hp%", "atk%", "def%", "em", "er"},
    "goblet": {"hp%", "atk%", "def%", "em", *ELEMENT_BONUSES},
    "circlet": {"hp%", "atk%", "def%", "em", "cr", "cd", "healing%"},
}
# The largest single 5-star substat roll. 4-star rolls are 80% of it.
MAX_ROLL = {"hp": 298.75, "atk": 19.45, "def": 23.15, "hp%": 5.83, "atk%": 5.83, "def%": 7.29,
            "em": 23.31, "er": 6.48, "cr": 3.89, "cd": 7.77}
PIECE_KEYS = {"piece", "set", "level", "rarity", "main", "main_value", "subs", "note", "on"}
CUSTOM = Path(__file__).parent.parent / "custom"


def main_stat_value(main, level, rarity=5):
    table, highest = (MAIN_STATS, 20) if rarity == 5 else (FOUR_STAR_MAIN_STATS, 16)
    low, high = table[main]
    return low + (high - low) * level / highest


def check_piece(artifact, piece, where):
    """Raise ArtifactError for mistakes, and return warnings about unlikely numbers."""
    warnings = []
    if unknown := set(artifact) - PIECE_KEYS:
        raise ArtifactError(f"{where}: unknown setting {', '.join(sorted(unknown))}. "
                            f"Allowed: {', '.join(sorted(PIECE_KEYS))}")
    if artifact.get("piece", piece) != piece:
        raise ArtifactError(f"{where}: this artifact is a {artifact['piece']}, not a {piece}")
    main, rarity = artifact.get("main"), artifact.get("rarity", 5)
    level, highest = artifact.get("level", 20 if rarity == 5 else 16), 20 if rarity == 5 else 16
    if rarity not in (4, 5):
        raise ArtifactError(f"{where}: rarity must be 4 or 5")
    if main not in ALLOWED_MAIN_STATS[piece]:
        raise ArtifactError(f"{where}: main stat {main!r} is not possible here. "
                            f"Allowed: {', '.join(sorted(ALLOWED_MAIN_STATS[piece]))}")
    if not 0 <= level <= highest:
        raise ArtifactError(f"{where}: level must be 0 to {highest}")
    subs = artifact.get("subs", {})
    if unknown := set(subs) - set(MAX_ROLL):
        raise ArtifactError(f"{where} subs: unknown setting {', '.join(sorted(unknown))}. "
                            f"Allowed: {', '.join(sorted(MAX_ROLL))}")
    rolls = 0
    for stat, value in subs.items():
        needed = value / (MAX_ROLL[stat] * (1 if rarity == 5 else 0.8))
        rolls += max(1, needed)
        if needed > (6.02 if rarity == 5 else 5.02):
            warnings.append(f"{where}: {stat} {value} is more than one substat can reach")
        if stat == main:
            warnings.append(f"{where}: {stat} is both the main stat and a substat")
    if len(subs) > 4:
        warnings.append(f"{where}: {len(subs)} substats, but artifacts have at most 4")
    if rolls > (4 if rarity == 5 else 3) + level // 4 + 0.05:
        warnings.append(f"{where}: these substats need more rolls than a +{level} artifact has")
    return warnings


# --- the saved collection -----------------------------------------------------------------------

GOOD_STATS = {"hp": "hp", "atk": "atk", "def": "def", "hp_": "hp%", "atk_": "atk%", "def_": "def%",
              "eleMas": "em", "enerRech_": "er", "critRate_": "cr", "critDMG_": "cd", "heal_": "healing%",
              **{e.rstrip("%") + "_dmg_": e for e in ELEMENT_BONUSES}}


def plain(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def read_good(path):
    """Artifacts exported in the GOOD format, named like "varka-flower" when someone wears them."""
    try:
        data = json.loads(Path(path).read_text())
        entries, found, loose = data["artifacts"], {}, 0
        for entry in entries:
            if entry["rarity"] < 4:
                continue
            piece, wearer = entry["slotKey"], plain(entry.get("location") or "")
            if wearer:
                name = f"{wearer}-{piece}"
            else:
                loose += 1
                name = f"{plain(entry['setKey'])}-{piece}-{loose}"
            found[name] = {
                "piece": piece, "set": plain(entry["setKey"]), "level": entry["level"],
                "rarity": entry["rarity"], "main": GOOD_STATS[entry["mainStatKey"]],
                "subs": {GOOD_STATS[s["key"]]: s["value"] for s in entry["substats"] if s.get("key")},
                **({"on": wearer} if wearer else {})}
        return found
    except (KeyError, TypeError, ValueError) as error:
        raise ArtifactError(f"{path}: this does not look like a GOOD export ({error!r})") from None


class Collection:
    """Saved artifacts, by name."""

    def __init__(self, folder=CUSTOM):
        self.pieces, self.loadouts = {}, {}
        folder = Path(folder)
        if (path := folder / "artifacts.json").exists():
            self.pieces.update(read_good(path))
        if (path := folder / "artifacts.toml").exists():
            try:
                table = tomllib.loads(path.read_text())
            except tomllib.TOMLDecodeError as error:
                raise ArtifactError(f"{path}: {error}") from None
            self.loadouts = table.pop("loadouts", {})
            self.pieces.update(table)
        for name, piece in self.pieces.items():
            if piece.get("piece") not in PIECES:
                raise ArtifactError(f"saved artifact {name!r}: 'piece' must be one of {', '.join(PIECES)}")

    def piece(self, name, where):
        if name not in self.pieces:
            raise ArtifactError(f"{where}: no saved artifact {name!r}. Saved: "
                                f"{', '.join(sorted(self.pieces)) or 'none yet'}")
        return self.pieces[name]

    def resolve(self, given, character, where):
        """Turn names into pieces. `given` is a table of pieces, a list of saved names, the name of
        a loadout, or "equipped"."""
        if given == "equipped":
            given = [n for n, piece in self.pieces.items() if piece.get("on") == character]
            if not given:
                raise ArtifactError(f"{where}: no saved artifact is marked as worn by {character} "
                                    f"(on = \"{character}\")")
        elif isinstance(given, str):
            if given not in self.loadouts:
                raise ArtifactError(f"{where}: no loadout {given!r}. Saved: "
                                    f"{', '.join(sorted(self.loadouts)) or 'none yet'}")
            given = self.loadouts[given]
        if isinstance(given, list):
            table = {}
            for name in given:
                piece = self.piece(name, where)
                if piece["piece"] in table:
                    raise ArtifactError(f"{where}: two {piece['piece']} artifacts")
                table[piece["piece"]] = name
            given = table
        used = [value for value in given.values() if isinstance(value, str) and value in self.pieces]
        return ({k: self.piece(v, f"{where} {k}") if k in PIECES and isinstance(v, str) else v
                 for k, v in given.items()} if "standard" not in given else given), used


# --- adding one from the command line --------------------------------------------------------------

def ask(question, read, hint=""):
    while True:
        answer = input(f"{question}{f' ({hint})' if hint else ''}: ").strip()
        try:
            return read(answer)
        except ValueError as error:
            print(f"  {error}")


def one_of(options):
    def read(answer):
        if answer.lower() in options:
            return answer.lower()
        close = [o for o in options if plain(answer) and plain(answer) in plain(o)]
        if len(close) == 1:
            return close[0]
        raise ValueError(f"Choose one of: {', '.join(close or sorted(options))}")
    return read


def read_subs(answer):
    subs = {}
    for part in filter(None, (p.strip() for p in answer.split(","))):
        stat, _, value = part.replace("=", " ").partition(" ")
        if stat not in MAX_ROLL:
            raise ValueError(f"{stat!r} is not a substat. Use {', '.join(MAX_ROLL)}")
        try:
            subs[stat] = float(value.strip().rstrip("%"))
        except ValueError:
            raise ValueError(f"can't read a number in {part!r}") from None
    return subs


def to_toml(name, piece):
    subs = ", ".join(f'"{s}" = {v:g}' if "%" in s else f"{s} = {v:g}" for s, v in piece["subs"].items())
    lines = [f"[{json.dumps(name)}]"]
    lines += [f"{key} = {json.dumps(piece[key])}" for key in
              ("piece", "set", "rarity", "level", "main", "on") if key in piece]
    return "\n".join(lines + [f"subs = {{ {subs} }}"]) + "\n"


def add_piece(path):
    from .content import Content
    sets = Content().set_facts
    titles = {plain(facts["title"]): key for key, facts in sets.items()}
    folder = path.parent
    saved = Collection(folder).pieces
    piece = {"piece": ask("Which piece", one_of(PIECES), ", ".join(PIECES))}
    piece["set"] = titles.get(chosen := ask("Which set", one_of(set(titles)), "part of the name is enough"),
                              chosen)
    piece["rarity"] = ask("Stars", lambda a: int(one_of(("4", "5"))(a or "5")), "Enter for 5")
    highest = 20 if piece["rarity"] == 5 else 16
    piece["level"] = ask("Level", lambda a: int(a or highest), f"Enter for {highest}")
    mains = ALLOWED_MAIN_STATS[piece["piece"]]
    piece["main"] = next(iter(mains)) if len(mains) == 1 else ask(
        "Main stat", lambda a: a if a in mains else one_of(mains)(a), ", ".join(sorted(mains)))
    piece["subs"] = ask("Substats", read_subs, "like: cr 10.5, cd 14.8, atk% 9.9, er 5.2")

    def new_name(answer):
        if not answer or answer in saved or answer == "loadouts":
            raise ValueError("That name is already used." if answer else "It needs a name.")
        return answer
    name = ask("A name for it", new_name, "such as varka flower")
    for warning in check_piece(piece, piece["piece"], name):
        print(f"  Check: {warning}")
    folder.mkdir(exist_ok=True)
    with open(path, "a") as file:
        file.write("\n" + to_toml(name, piece))
    print(f"Saved to {path}. Use it in a team file with {piece['piece']} = {json.dumps(name)}")


def list_pieces(folder):
    collection = Collection(folder)
    for name, piece in collection.pieces.items():
        subs = ", ".join(f"{s} {v:g}" for s, v in piece.get("subs", {}).items())
        print(f"{name:28} {piece['piece']:8} {piece.get('set', ''):28} +{piece.get('level', 20):<3}"
              f"{piece['main']:7} {subs}")
        for warning in check_piece(piece, piece["piece"], name):
            print(f"  Check: {warning}")
    for name, pieces in collection.loadouts.items():
        print(f"loadout {name}: {', '.join(pieces)}")
    if not collection.pieces:
        print("No saved artifacts yet. Add one with: python -m gsim.artifacts add")


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    try:
        if command == "add":
            add_piece(CUSTOM / "artifacts.toml")
        elif command == "list":
            list_pieces(CUSTOM)
        else:
            sys.exit("Use: python -m gsim.artifacts add   or   python -m gsim.artifacts list")
    except ArtifactError as error:
        sys.exit(f"Error: {error}")
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nNothing was saved.")


if __name__ == "__main__":
    main()
