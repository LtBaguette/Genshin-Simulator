"""Finds everything a team can use: what comes with gsim, and your own files in custom/.

Characters, weapons and sets come from Python (gsim/kits, gsim/gear.py) or from TOML files, which
need no programming. A file in custom/ replaces a built-in one with the same name.
"""
import json
import tomllib
from pathlib import Path

from .effects import ELEMENTS, Source, add_effects, check, make_hits
from .engine import Action, Character
from .errors import EffectError

HERE = Path(__file__).parent
CUSTOM = HERE.parent / "custom"
KIT_KEYS = {"constellations", "hexerei", "element", "weapon", "energy", "enables", "levels_at",
            "normal", "charge", "skill", "hold", "burst", "effects", "particle_delay",
            "first_attack_delay", "notes", "base", "plunge"}
ABILITY_KEYS = {"hits", "cancels", "cooldown", "cooldown_from", "cooldown_while", "charges", "extra_charge_at",
                "stamina", "drain", "windup"}
PLUNGES = {"low": "PL", "high": "PH"}
PLUNGE_KEYS = {"normal_jump", "high_jump", "collision", "low", "high"}
CANCELS = {"N": "N", "C": "C", "E": "E", "Q": "Q", "D": "D", "J": "J", "swap": "swap", "other": "*"}


def read_toml(path):
    try:
        return tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as error:
        raise EffectError(f"{path}: {error}") from None


def cancel_table(table, where):
    check(table, set(CANCELS), f"{where} cancels")
    if "other" not in table:
        raise EffectError(f"{where} cancels: 'other' is missing. It is the frame at which any "
                          "button not listed works")
    return {CANCELS[k]: v for k, v in table.items()}


class TomlCharacter(Character):
    """A character described by a TOML file."""
    kit = {}

    def __init__(self, sim, build):
        super().__init__(sim, build)
        self.source = Source(self, self.name)
        kit = self.kit
        self.swings = [self._ability(entry, "normal", f"Normal {i + 1}")
                       for i, entry in enumerate(kit.get("normal", []))]
        self.moves = {key: self._ability(kit[key], tag, name) for key, tag, name in (
            ("charge", "charge", "Charged"), ("skill", "skill", "Skill"), ("hold", "skill", "Skill (hold)"),
            ("burst", "burst", "Burst")) if key in kit}
        plunge = kit.get("plunge", {})
        self.plunges = {key: self._ability(plunge[name], "plunge", f"{name.title()} Plunge")
                        for name, key in PLUNGES.items() if name in plunge}
        self.collision = self._ability({"hits": [{"gauge": 0, **plunge["collision"]}]}, "plunge",
                                       "Plunge Collision") if "collision" in plunge else None
        skill = kit.get("skill", {})
        self.skill_cd.charges = skill.get("charges", 1) + (
            self.constellation >= skill.get("extra_charge_at", 7))

    def start(self):
        add_effects(self.sim, self, self.kit.get("effects", []), self.name)

    def _ability(self, table, tag, name):
        where = f"{self.name} {name}"
        check(table, ABILITY_KEYS, where)
        defaults = {"tag": tag, "name": name}
        if tag in ("normal", "charge", "plunge") and self.weapon_type != "catalyst":
            defaults |= {"element": "physical", "gauge": 1}
        if tag == "normal":
            defaults |= {"icd": "normal", "own_clock": True}
        land = make_hits(Source(self, where), table.get("hits", []), **defaults)
        return table, land, cancel_table(table.get("cancels", {"other": 60}), where)

    def _perform(self, move, kind, speed_up=False):
        table, land, cancels = move
        # Some Charged Attacks skip their first frames when they follow another attack.
        skipped = table.get("windup", 0) if self.sim.state in ("N", "C") else 0
        if skipped:
            cancels = {button: frame - skipped for button, frame in cancels.items()}
        land(earlier=skipped)
        if speed_up:
            cancels = self.sped_up(cancels)
        if "cooldown" in table:
            if table.get("cooldown_from"):
                self.sim.after(table["cooldown_from"], lambda: self._cool_down(table, kind))
            else:
                self._cool_down(table, kind)
        if kind == "Q":
            self.spend_energy(table.get("drain", 5))
        return Action(kind, cancels, min(cancels.values()), max(cancels.values()))

    def _cool_down(self, table, kind):
        seconds = self.source.number(table["cooldown"])[0]
        for status, shorter in table.get("cooldown_while", {}).items():
            if self.has_status(status) or self.has_buff(status):
                seconds = shorter
        cooldown = self.burst_cd if kind == "Q" else self.skill_cd
        cooldown.use(self.sim.now, seconds * 60)

    def attack(self):
        if not self.swings:
            self._missing("Normal Attack")
        return self._perform(self.swings[self.next_combo_hit()], "N", speed_up=True)

    def _move(self, key, kind, missing):
        if key not in self.moves:
            self._missing(missing)
        return self._perform(self.moves[key], kind)

    def charge(self):
        return self._move("charge", "C", "Charged Attack")

    def charge_stamina(self):
        default = {"sword": 20, "claymore": 40, "polearm": 25, "bow": 0, "catalyst": 50}
        return self.kit.get("charge", {}).get("stamina", default[self.weapon_type])

    def plunge(self, kind):
        if self.sim.team.fight.plunge_collision:
            if not self.collision:
                self._missing("the collision hit of a Plunging Attack")
            self.collision[1]()
        return self._perform(self.plunges[kind], "P")

    def skill(self):
        return self._move("skill", "E", "Elemental Skill")

    def hold_skill(self):
        return self._move("hold", "E", "holding the Elemental Skill")

    def burst(self):
        return self._move("burst", "Q", "Elemental Burst")


def jumps(plunge, where):
    """The frame of a normal and of a high jump at which each plunge works."""
    check(plunge, PLUNGE_KEYS, f"{where} plunge")
    found = []
    for jump, allowed in (("normal_jump", {"low"}), ("high_jump", {"low", "high"})):
        table = plunge.get(jump, {})
        check(table, allowed & set(plunge), f"{where} plunge {jump}")
        found.append({PLUNGES[name]: frame for name, frame in table.items()})
    return found


def toml_kit(path, characters):
    """Make a character class from a TOML file."""
    name, kit = path.stem, read_toml(path)
    check(kit, KIT_KEYS, str(path))
    facts = characters.get(name, {})
    element, weapon = kit.get("element", facts.get("element")), kit.get("weapon", facts.get("weapon"))
    if element not in ELEMENTS or not weapon:
        raise EffectError(f"{path}: {name!r} is not a known character, so the file needs "
                          "'element' and 'weapon'")
    skill_at, burst_at = kit.get("levels_at", [3, 5])
    normal_jump, high_jump = jumps(kit.get("plunge", {}), path)
    return type(name.title(), (TomlCharacter,), {
        "name": name, "element": element, "weapon_type": weapon, "kit": kit,
        "energy_cost": kit.get("energy", facts.get("energy", 60)),
        "normal_hits": max(1, len(kit.get("normal", []))),
        "implemented_constellations": kit.get("constellations", 0),
        "skill_constellation": skill_at, "burst_constellation": burst_at,
        "hexerei": kit.get("hexerei", False), "enables": tuple(kit.get("enables", ())),
        "normal_jump": normal_jump, "high_jump": high_jump,
        "particle_delay": kit.get("particle_delay", 100),
        "first_attack_delay": kit.get("first_attack_delay", 0), "notes": kit.get("notes", "")})


def toml_weapon(name, table, facts, path):
    check(table, {"type", "effects", "base_atk", "stats", "like"}, f"{path} {name}")

    def connect(sim, wearer, refinement):
        add_effects(sim, wearer, table.get("effects", []), facts.get("title", name),
                    facts.get("values"), refinement)
    return connect


def toml_set(name, table, facts, path):
    check(table, {"2", "4", "1"}, f"{path} {name}")

    def connect(sim, wearer, pieces):
        for needed in ("1", "2", "4"):
            if pieces >= int(needed):
                add_effects(sim, wearer, table.get(needed, []), f"{facts.get('title', name)} {needed}pc")
    return connect


class Content:
    """Every character, weapon and artifact set that is ready to use."""

    def __init__(self, custom=None):
        from .gear import SETS, WEAPONS, WEAPON_TYPES
        from .kits import KITS

        def read(name):
            return json.loads((HERE / "data" / f"{name}.json").read_text())
        self.character_facts, self.weapon_facts = read("characters"), read("weapons")
        self.set_facts, self.talents = read("artifact_sets"), read("talents")
        self.kits, self.weapons, self.sets = dict(KITS), dict(WEAPONS), dict(SETS)
        self.weapon_types = {name: facts["type"] for name, facts in self.weapon_facts.items()}
        self.weapon_types |= WEAPON_TYPES
        # Numbers for characters and weapons the official data doesn't have.
        self.character_stats = {name: kit.own_stats for name, kit in KITS.items()
                                if hasattr(kit, "own_stats")}
        self.weapon_stats = {}
        self.two_piece_only = set()
        custom = Path(custom) if custom else CUSTOM
        shared = {}                                    # weapons that "like" can point at
        for folder in (HERE / "library", custom):
            for path in sorted((folder / "characters").glob("*.toml")):
                kit = self.kits[path.stem] = toml_kit(path, self.character_facts)
                if "base" in kit.kit:
                    check(kit.kit["base"], {"hp", "atk", "def", "stats"}, f"{path} base")
                    self.character_stats[path.stem] = kit.kit["base"]
                elif path.stem not in self.character_facts:
                    raise EffectError(f"{path}: {path.stem!r} is not a known character, so the file "
                                      "needs base = { hp = ..., atk = ..., def = ... }")
            for path in sorted(folder.glob("weapons*.toml")):
                tables = read_toml(path)
                shared |= tables
                for name, table in tables.items():
                    if "like" in table:                # the same effect as another weapon
                        if "effects" not in shared.get(table["like"], {}):
                            raise EffectError(f"{path} {name}: there is no weapon {table['like']!r} "
                                              "with effects to copy")
                        table = {**table, "effects": shared[table["like"]]["effects"]}
                    self.weapons[name] = toml_weapon(name, table, self.weapon_facts.get(name, {}), path)
                    self.weapon_types[name] = table.get("type", self.weapon_types.get(name))
                    if "base_atk" in table:
                        self.weapon_stats[name] = {"base_atk": table["base_atk"],
                                                   "stats": table.get("stats", {})}
                    elif name not in self.weapon_facts:
                        raise EffectError(f"{path}: {name!r} is not a known weapon, so it needs "
                                          "type, base_atk and stats")
            for path in sorted(folder.glob("sets*.toml")):
                for name, table in read_toml(path).items():
                    (self.two_piece_only.discard if "4" in table else self.two_piece_only.add)(name)
                    self.sets[name] = toml_set(name, table, self.set_facts.get(name, {}), path)
