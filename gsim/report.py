"""Runs a team many times and prints the results."""
import csv
import statistics
import textwrap
from collections import defaultdict
from dataclasses import dataclass

from .engine import Sim

ACTION_NAMES = {"C!": "empowered charged", "N": "attack", "C": "charged", "E": "skill", "Q": "burst",
                "J": "jump", "PL": "low plunge", "PH": "high plunge", "swap": "swap"}


@dataclass
class Result:
    team: object
    dps: list                    # one value per run
    abilities: dict              # (character, ability) -> [DPS, hits per run]
    waits: dict                  # (character, action, reason) -> seconds per run
    er_needed: dict              # character -> highest Energy Recharge needed
    rotations: list              # seconds each rotation took, in the first run
    first_rotation: list         # (seconds, character, action)

    @property
    def mean(self):
        return statistics.fmean(self.dps)

    def by_character(self):
        totals = {b.name: 0.0 for b in self.team.builds}
        for (character, _), (dps, _) in self.abilities.items():
            totals[character] += dps
        return totals


def simulate(team, runs=20, random_crits=False, seed=1, whole_rotations=True):
    """Average many fights.

    DPS covers complete rotations only: stopping partway would favour whichever rotation happens
    to end at a good moment. With whole_rotations=False it covers the exact fight duration.
    """
    damage, hits, waits = defaultdict(float), defaultdict(float), defaultdict(float)
    dps, needed, first = [], defaultdict(float), None
    for number in range(runs):
        sim = Sim(team, seed=seed + number, random_crits=random_crits).run()
        first = first or sim
        end, dealt, landed = team.fight.duration, sim.damage, sim.hits
        if whole_rotations and sim.last_whole:
            end, dealt, landed = sim.last_whole
        dps.append(sum(dealt.values()) / end * 60)
        for key, value in dealt.items():
            damage[key] += value / end * 60 / runs
            hits[key] += landed[key] / runs
        for key, frames in sim.waits.items():
            waits[key] += frames / 60 / runs
        for character in sim.characters:
            needed[character.name] = max(needed[character.name], character.er_needed)
    starts = [first.actions[i][0] / 60 for i in first.rotation_starts if i < len(first.actions)]
    second = first.rotation_starts[1] if len(first.rotation_starts) > 1 else None
    return Result(team, dps, {k: (damage[k], hits[k]) for k in damage}, dict(waits), dict(needed),
                  [b - a for a, b in zip(starts, starts[1:])],
                  [(f / 60, c, a) for f, c, a in first.actions[:second]])


def print_report(result):
    team, mean = result.team, result.mean
    print(f"\n{team.name}")
    for warning in team.warnings:
        print(f"  Check: {warning}")
    for build in team.builds:
        if build.notes:
            print(f"  Note: {build.name.title()}: {build.notes}")
    spread = statistics.pstdev(result.dps)
    print(f"\n  Team DPS  {mean:,.0f}" + (
        f"   (fights vary by about {spread:,.0f}, from {min(result.dps):,.0f} "
        f"to {max(result.dps):,.0f})" if spread >= 1 else ""))
    if result.rotations:
        print(f"  Rotation  {statistics.fmean(result.rotations):.1f} s on average "
              f"({len(result.rotations)} complete, from {min(result.rotations):.1f} "
              f"to {max(result.rotations):.1f})")

    print(f"\n  {'':34}{'DPS':>10}{'share':>8}{'hits':>8}")
    for character, total in sorted(result.by_character().items(), key=lambda t: -t[1]):
        print(f"  {character.title():34}{total:>10,.0f}{total / mean:>8.1%}")
        rows = [(a, *v) for (c, a), v in result.abilities.items() if c == character]
        for ability, dps, hits in sorted(rows, key=lambda r: -r[1]):
            print(f"    {ability:32}{dps:>10,.0f}{dps / mean:>8.1%}{hits:>8.1f}")

    print("\n  First rotation")
    line, owner = "", None
    for time, character, action in result.first_rotation:
        if character != owner:
            if line:
                print(line)
            line, owner = f"    {time:5.1f} s  {character.title():8}", character
        line += f" {action}"
    print(line)

    waits = {k: v for k, v in result.waits.items() if v >= 0.05}
    print("\n  Time lost waiting" + ("" if waits else ": none"))
    for (character, action, reason), seconds in sorted(waits.items(), key=lambda t: -t[1]):
        print(f"    {seconds:5.1f} s  {character.title()} {ACTION_NAMES[action]}, {reason}")

    print("\n  Energy Recharge (what each burst needed by the time it was used, worst case)")
    for build in team.builds:
        needed = result.er_needed[build.name]
        text = f"needs {needed:.0%}" if needed else "burst used at most once"
        print(f"    {build.name.title():8} has {build.stats['er']:.0%}, {text}")


def print_stats(team):
    print(f"\n{team.name}: stats before any buffs from combat, sets or passives")
    shown = ("atk", "hp", "def", "em", "cr", "cd", "er")
    print(f"  {'':10}" + "".join(f"{s.upper():>9}" for s in shown) + "   elemental bonus")
    for b in team.builds:
        s = b.stats
        values = [b.base_atk * (1 + s.get("atk%", 0)) + s.get("atk", 0),
                  b.base_hp * (1 + s.get("hp%", 0)) + s.get("hp", 0),
                  b.base_def * (1 + s.get("def%", 0)) + s.get("def", 0), s.get("em", 0)]
        bonuses = ", ".join(f"{k} {v * 100:.1f}" for k, v in s.items()
                            if k.endswith("%") and k not in ("atk%", "hp%", "def%"))
        print(f"  {b.name.title():10}" + "".join(f"{v:>9,.0f}" for v in values)
              + "".join(f"{s[k] * 100:>8.1f}%" for k in ("cr", "cd", "er")) + f"   {bonuses}")


def print_comparison(results):
    base = results[0][1].mean
    print(f"\n  {'':34}{'team DPS':>10}{'change':>9}   time lost waiting")
    for name, result in results:
        change = "" if result is results[0][1] else f"{result.mean / base - 1:+.1%}"
        waited = sum(result.waits.values())
        note = f"{waited:.1f} s, so its rotation or energy needs work" if waited > 10 else f"{waited:.1f} s"
        print(f"  {name:34}{result.mean:>10,.0f}{change:>9}   {note}")


def write_log(team, path, random_crits=False, seed=1):
    """Every hit of one run, with the numbers that went into it, as a CSV file."""
    sim = Sim(team, seed=seed, random_crits=random_crits, log=True).run()
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(sim.log[0]))
        writer.writeheader()
        writer.writerows(sim.log)
    return len(sim.log)


def print_supported(content):
    """Everything a team file can use, by the names to write there."""
    def show(title, names):
        text = textwrap.fill(", ".join(sorted(names)), 100, initial_indent="  ", subsequent_indent="  ")
        print(f"\n{title}\n{text}")
    print("Characters (highest constellation)")
    for name, kit in sorted(content.kits.items()):
        print(f"  {name:12} C{kit.implemented_constellations}   {getattr(kit, 'notes', '')}")
    for kind in ("sword", "claymore", "polearm", "bow", "catalyst"):
        show(kind.title() + "s", [n for n in content.weapons if content.weapon_types[n] == kind])
    show("Artifact sets", set(content.sets) - content.two_piece_only)
    show("Artifact sets, 2 pieces only", content.two_piece_only)
