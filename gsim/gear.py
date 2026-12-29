"""Weapons and artifact sets.

Each function receives the simulation and the wearer, and sets up the buffs. Stats printed on the
weapon itself are already in the wearer's base stats.
"""
from .engine import FOREVER, Hit, TALENT_TAGS

WEAPONS, WEAPON_TYPES, SETS = {}, {}, {}


def weapon(name, weapon_type):
    def register(function):
        WEAPONS[name], WEAPON_TYPES[name] = function, weapon_type
        return function
    return register


def artifact_set(name):
    def register(function):
        SETS[name] = function
        return function
    return register


# --- weapons -------------------------------------------------------------------------------

@weapon("gestofthemightywolf", "claymore")
def gest_of_the_mighty_wolf(sim, wearer, refinement):
    per_stack = 0.055 + 0.02 * refinement
    stacks = 0

    def bonus():
        stats = {"dmg%": per_stack * stacks}
        if sim.hexerei_active:
            stats["cd"] = per_stack * stacks
        return stats

    def gain(count):
        nonlocal stacks
        if sim.active is not wearer:
            return
        stacks = min(4, count + (stacks if wearer.has_buff("Four Winds' Hymn") else 0))
        wearer.buff("Four Winds' Hymn", 4 * 60, bonus, hitlag=False)

    def on_damage(hit):
        if hit.owner is wearer and hit.tag == "normal":
            gain(1)

    def on_action(character, kind):
        if character is wearer and kind in "EC":
            gain(2)

    wearer.buff("Gest ATK SPD", FOREVER,
                lambda: {"speed": 0.10} if sim.state == "N" else None)
    sim.on("damage", on_damage)
    sim.on("action", on_action)


@weapon("wolffang", "sword")
def wolf_fang(sim, wearer, refinement):
    wearer.buff("Wolf-Fang", FOREVER, {"dmg%": 0.12 + 0.04 * refinement},
                applies=lambda hit: hit.tag in ("skill", "burst"))
    stacks = {"skill": 0, "burst": 0}

    def on_damage(hit):
        tag = hit.tag
        if hit.owner is not wearer or tag not in stacks or sim.active is not wearer:
            return
        if not wearer.once_every(f"Wolf-Fang {tag} wait", 6):
            return
        name = f"Wolf-Fang {tag}"
        stacks[tag] = min(4, 1 + (stacks[tag] if wearer.has_buff(name) else 0))
        wearer.buff(name, 10 * 60, lambda: {"cr": (0.015 + 0.005 * refinement) * stacks[tag]},
                    applies=lambda other: other.tag == tag)
    sim.on("damage", on_damage)


@weapon("skywardatlas", "catalyst")
def skyward_atlas(sim, wearer, refinement):
    bonus = 0.09 + 0.03 * refinement
    wearer.buff("Skyward Atlas", FOREVER, {
        e + "%": bonus for e in ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro")})

    def on_damage(hit):
        if hit.owner is not wearer or hit.tag != "normal" or sim.active is not wearer:
            return
        if wearer.has_status("Skyward Atlas wait") or sim.rng.random() < 0.5:
            return
        wearer.set_status("Skyward Atlas wait", 30 * 60)
        stats = wearer.snapshot()
        for number in range(1, 7):
            sim.hit(Hit(wearer, "Skyward Atlas", "physical", 1.2 + 0.4 * refinement, stats=stats),
                    number * 147 + 10)
    sim.on("damage", on_damage)


@weapon("thrillingtalesofdragonslayers", "catalyst")
def thrilling_tales(sim, wearer, refinement):
    # In practice the 20 s cooldown needs about 21 s from one swap to the next, unless the wearer
    # is already on the field when the 20 s end.
    def on_swap(previous, current):
        waiting = wearer.statuses.get("Thrilling Tales wait")
        if current is wearer and waiting and waiting[0] - sim.now < 60:
            waiting[0] = 0
        if previous is wearer and wearer.once_every("Thrilling Tales wait", 21 * 60):
            current.buff("Thrilling Tales", 10 * 60, {"atk%": 0.18 + 0.06 * refinement})
    sim.on("swap", on_swap)


@weapon("angelosheptades", "catalyst")
def angelos_heptades(sim, wearer, refinement):
    """After the wearer creates a shield, whoever is on the field deals more DMG, from the wearer's ATK.
    With Hexerei: Secret Rite, Hexerei characters off the field get half of it."""
    light = "Pathfinder's Light"

    def bonus(character):
        if not wearer.has_status(light):
            return None
        share = 1.0 if character is sim.active else 0.5 if character.hexerei and sim.hexerei_active else 0.0
        atk = wearer.total("atk", conversions=False)
        return {"dmg%": share * min(0.18 + 0.08 * refinement, (0.07 + 0.03 * refinement) * atk / 1000)}

    def on_shield(owner):
        if owner is not wearer:
            return
        wearer.set_status(light, 20 * 60)
        if wearer.once_every("Guide's Contentment wait", 14 * 60):
            wearer.gain_energy(13 + refinement)

    wearer.buff("Angelos' Heptades", FOREVER, {"atk%": 0.09 + 0.03 * refinement})
    for each in sim.characters:
        each.buff(light, FOREVER, lambda c=each: bonus(c), applies=lambda hit: True, converted=True)
    sim.on("shield", on_shield)


@weapon("balladofthefjords", "polearm")
def ballad_of_the_fjords(sim, wearer, refinement):
    def bonus():
        return {"em": 90 + 30 * refinement} if len({c.element for c in sim.characters}) >= 3 else None
    wearer.buff("Ballad of the Fjords", FOREVER, bonus)


@weapon("staffofhoma", "polearm")
def staff_of_homa(sim, wearer, refinement):
    def attack():
        low = wearer.hp_share < 0.5
        share = 0.006 + 0.002 * refinement + (0.008 + 0.002 * refinement if low else 0.0)
        return {"atk": share * wearer.total("hp", conversions=False)}
    wearer.buff("Reckless Cinnabar", FOREVER, {"hp%": 0.15 + 0.05 * refinement})
    wearer.buff("Reckless Cinnabar ATK", FOREVER, attack, converted=True)


# --- artifact sets -------------------------------------------------------------------------

@artifact_set("adaycarvedfromrisingwinds")
def a_day_carved_from_rising_winds(sim, wearer, pieces):
    if pieces >= 2:
        wearer.buff("A Day Carved 2pc", FOREVER, {"atk%": 0.18})
    if pieces >= 4:
        stats = {"atk%": 0.25, **({"cr": 0.20} if wearer.hexerei else {})}

        def on_damage(hit):
            if hit.owner is wearer and hit.tag in TALENT_TAGS and hit.tag != "plunge":
                wearer.buff("Pastoral Winds", 6 * 60, stats)
        sim.on("damage", on_damage)


@artifact_set("viridescentvenerer")
def viridescent_venerer(sim, wearer, pieces):
    if pieces >= 2:
        wearer.buff("Viridescent 2pc", FOREVER, {"anemo%": 0.15})
    if pieces >= 4:
        wearer.buff("Viridescent 4pc", FOREVER, {"swirl%": 0.60, "stellar-swirl%": 0.20})

        def on_swirl(hit, element):
            if hit.owner is wearer and sim.active is wearer:
                sim.enemy.lower_res(f"Viridescent {element}", element, 0.40, 10 * 60)
        sim.on("swirl", on_swirl)


@artifact_set("noblesseoblige")
def noblesse_oblige(sim, wearer, pieces):
    if pieces >= 2:
        wearer.buff("Noblesse 2pc", FOREVER, {"dmg%": 0.20}, applies=lambda h: h.tag == "burst")
    if pieces >= 4:
        def on_action(character, kind):
            if character is wearer and kind == "Q":
                for each in sim.characters:
                    each.buff("Noblesse 4pc", 12 * 60, {"atk%": 0.20})
        sim.on("action", on_action)


@artifact_set("emblemofseveredfate")
def emblem_of_severed_fate(sim, wearer, pieces):
    if pieces >= 2:
        wearer.buff("Emblem 2pc", FOREVER, {"er": 0.20})
    if pieces >= 4:
        wearer.buff("Emblem 4pc", FOREVER,
                    lambda: {"dmg%": min(0.75, 0.25 * wearer.stat("er", conversions=False))},
                    applies=lambda h: h.tag == "burst")


@artifact_set("empyreansojourn")
def empyrean_sojourn(sim, wearer, pieces):
    """The Enlightened part does nothing in the live game, where nobody is Enlightened yet."""
    if pieces >= 2:
        wearer.buff("Empyrean Sojourn 2pc", FOREVER, {"er": 0.20})
    if pieces < 4:
        return
    wearer.buff("Empyrean Sojourn 4pc", FOREVER, {"dmg%": 0.25},
                applies=lambda hit: hit.tag in ("skill", "burst"))
    elements = {f"{e}%": 0.30 for e in ("pyro", "hydro", "electro", "cryo", "anemo", "geo", "dendro")}

    def on_damage(hit):
        if hit.owner is wearer and hit.tag in ("skill", "burst"):
            for each in sim.characters:
                if each.enlightened:
                    each.buff("Empyrean Sojourn (Enlightened)", 10 * 60, elements)
    sim.on("damage", on_damage)


@artifact_set("celestialgift")
def celestial_gift(sim, wearer, pieces):
    """Using a Skill gives everyone Elemental DMG Bonus for the wearer's element. With Hexerei:
    Secret Rite it is stronger and also covers the active character's element."""
    if pieces >= 2:
        wearer.buff("Celestial Gift 2pc", FOREVER, {"er": 0.20})
    if pieces < 4 or not wearer.hexerei:
        return

    def covered(element):
        return any(c.has_status("Light's Guidance") and c.element == element for c in sim.characters)

    def active_element_bonus():
        element = sim.active.element
        if wearer.has_status("Light's Guidance") and not covered(element):
            return {element + "%": 0.40}
        return None

    def on_action(character, kind):
        if character is not wearer or kind != "E":
            return
        wearer.set_status("Light's Guidance", 20 * 60)
        amount = 0.40 if sim.hexerei_active else 0.20
        for each in sim.characters:
            each.buff(f"Celestial Gift {wearer.element}", 20 * 60, {wearer.element + "%": amount})
            if sim.hexerei_active:
                each.buff("Celestial Gift (active element)", 20 * 60, active_element_bonus)
    sim.on("action", on_action)


REACTING = {"vaporize": ("pyro", "hydro"), "melt": ("pyro", "cryo"), "overload": ("pyro", "electro"),
            "superconduct": ("cryo", "electro"), "stellar-conduct": ("cryo", "electro"),
            "electro-charged": ("hydro", "electro"), "lunar-charged": ("hydro", "electro"),
            "freeze": ("hydro", "cryo"), "burning": ("dendro", "pyro"), "bloom": ("dendro", "hydro"),
            "lunar-bloom": ("dendro", "hydro"), "hyperbloom": ("dendro", "electro"),
            "burgeon": ("dendro", "pyro"), "quicken": ("dendro", "electro"),
            "aggravate": ("dendro", "electro"), "spread": ("dendro",), "lunar-crystallize": ("geo", "hydro")}


@artifact_set("scrolloftheheroofcindercity")
def scroll_of_the_hero_of_cinder_city(sim, wearer, pieces):
    """The wearer's reactions raise the team's DMG of both elements, more in Nightsoul's Blessing."""
    if pieces >= 2:
        sim.on("nightsoul burst", lambda: wearer.gain_energy(6))
    if pieces < 4:
        return

    def reacted(owner, elements):
        if owner is not wearer or wearer.element not in elements:
            return
        for each in sim.characters:
            for element in elements:
                each.buff(f"Cinder City {element}", 15 * 60, {element + "%": 0.12})
                if wearer.has_status("nightsoul"):
                    each.buff(f"Cinder City {element} (Nightsoul)", 20 * 60, {element + "%": 0.28})
    sim.on("reaction", lambda name, hit: reacted(hit.owner, REACTING.get(name, ())))
    sim.on("core", lambda name, owner: reacted(owner, REACTING[name]))
    sim.on("swirl", lambda hit, element: reacted(hit.owner, ("anemo", element)))
    sim.on("crystallize", lambda hit, element: reacted(hit.owner, ("geo", element)))
