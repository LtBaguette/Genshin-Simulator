"""Download the official numbers for every character, weapon and artifact set into gsim/data/.

They come from genshin-db (MIT licence): https://github.com/theBowja/genshin-db
Run it again after a game update:
    python tools/fetch_data.py
"""
import gzip
import json
import re
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/theBowja/genshin-db-dist/main/data/gzips/english-{}.min.json.gzip"
OUT = Path(__file__).resolve().parent.parent / "gsim" / "data"
WEAPON_TYPES = {"WEAPON_SWORD_ONE_HAND": "sword", "WEAPON_CLAYMORE": "claymore",
                "WEAPON_POLE": "polearm", "WEAPON_BOW": "bow", "WEAPON_CATALYST": "catalyst"}


DASH_FRAMES = {"BODY_BOY": 21, "BODY_LOLI": 21, "BODY_MALE": 19, "BODY_LADY": 22, "BODY_GIRL": 20}
JUMP_FRAMES = {"BODY_BOY": 31, "BODY_LOLI": 29, "BODY_MALE": 28, "BODY_LADY": 32, "BODY_GIRL": 31}
# Frame of a dash at which a jump works.
DASH_JUMP_FRAMES = {"BODY_BOY": 2, "BODY_LOLI": 4, "BODY_MALE": 3, "BODY_LADY": 3, "BODY_GIRL": 4}


def download(kind):
    request = urllib.request.Request(SOURCE.format(kind), headers={"User-Agent": "gsim-fetch"})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = json.loads(gzip.decompress(response.read()))
    return raw["data"]["English"][kind], raw["stats"].get(kind), raw["curve"].get(kind)


def growth(stats):
    """Base values, growth curve names and ascension bonuses of one character or weapon."""
    return {"base": stats["base"], "curve": {k: v for k, v in stats["curve"].items() if v},
            "specialized": stats.get("specialized"), "promotion": stats["promotion"]}


def curve_table(curves):
    names = sorted(curves["90"])
    return {n: [curves[str(level)][n] for level in range(1, 101) if str(level) in curves]
            for n in names}


def talent_table(text, numbers):
    out = {}
    for key, short in (("combat1", "normal"), ("combat2", "skill"), ("combat3", "burst")):
        out[short] = {"name": text[key]["name"], "labels": text[key]["attributes"]["labels"],
                      "params": {k.removeprefix("param"): v for k, v in numbers[key].items()}}
    return out


def energy_cost(talents):
    for label in talents["burst"]["labels"]:
        if match := re.search(r"Energy Cost\|\{param(\d+)", label):
            return round(talents["burst"]["params"][match[1]][0])
    return 0


def write(name, data):
    (OUT / name).write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {name}: {len(data)} entries")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    text, stats, curves = download("characters")
    talent_text, talent_numbers, _ = download("talents")
    characters, talents = {}, {}
    for name in talent_text:
        base = "aether" if name.startswith("traveler") else name
        talents[name] = talent_table(talent_text[name], talent_numbers[name])
        element = (name.removeprefix("traveler") if name.startswith("traveler")
                   else text[base]["elementType"].removeprefix("ELEMENT_").lower())
        body = text[base]["bodyType"]
        characters[name] = {"title": talent_text[name]["name"], "element": element,
                            "weapon": WEAPON_TYPES[text[base]["weaponType"]],
                            "energy": energy_cost(talents[name]),
                            "dash": DASH_FRAMES.get(body, 20), "jump": JUMP_FRAMES.get(body, 31),
                            "dash_jump": DASH_JUMP_FRAMES.get(body, 4), **growth(stats[base])}
    write("characters.json", characters)
    write("talents.json", talents)
    write("character_curves.json", curve_table(curves))

    text, stats, curves = download("weapons")
    weapons = {}
    for name, entry in text.items():
        values = [entry[f"r{r}"]["values"] for r in range(1, 6) if f"r{r}" in entry]
        weapons[name] = {"title": entry["name"], "type": WEAPON_TYPES[entry["weaponType"]],
                         "effect": entry.get("r1", {}).get("description", ""),
                         "values": values, **growth(stats[name])}
    write("weapons.json", weapons)
    write("weapon_curves.json", curve_table(curves))

    text, _, _ = download("artifacts")
    write("artifact_sets.json", {name: {
        "title": entry["name"], "1": entry.get("effect1Pc", ""), "2": entry.get("effect2Pc", ""),
        "4": entry.get("effect4Pc", "")} for name, entry in text.items()})


if __name__ == "__main__":
    main()
