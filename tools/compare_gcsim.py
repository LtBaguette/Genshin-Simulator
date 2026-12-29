"""Run the same team in gcsim (https://gcsim.app) and show both results side by side.

Download the gcsim program for your system first, then:
    python tools/compare_gcsim.py teams/<team>.toml --gcsim path/to/gcsim
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gsim.build import load_team                    # noqa: E402
from gsim.report import simulate                    # noqa: E402

ACTIONS = {"N": "attack", "C": "charge", "C!": "charge", "E": "skill", "Eh": "skill[hold=1]", "Q": "burst",
           "D": "dash"}
NAMES = {"healing%": "heal"}             # stats that gcsim calls something else
STATUSES = {("varka", "sturm"): "sturm-und-drang"}


def ready(name, kind):
    # Varka's empowered Charged Attack spends the same charges as his Skill.
    return f".{name}.{'skill' if kind == 'C!' else ACTIONS[kind].partition("[")[0]}.ready"


def group_lines(name, actions):
    lines, previous = [], None
    for kind, optional in actions:
        previous, last = kind, previous
        if kind[0] == "W":                             # gcsim's wait would cut a dash short
            lines.append(f"{'delay' if last == 'D' else 'wait'}({kind[1:]});")
            continue
        line = f"{name} {ACTIONS[kind]};"
        lines.append(f"if {ready(name, kind)} {{ {line} }}" if optional else line)
    return " ".join(lines)


def export(team, iterations):
    fight, out = team.fight, []
    out.append(f"options iteration={iterations} duration={fight.duration / 60:g} "
               f"swap_delay={fight.swap_delay};")
    for b in team.builds:
        start_hp = getattr(team.content.kits[b.name], "start_hp", 1)
        out.append(f"{b.name} char lvl={b.level}/{max(b.level, 90)} cons={b.constellation} "
                   f"talent={','.join(map(str, b.talents))}"
                   + (f" +params=[start_hp%={start_hp * 100:g}]" if start_hp < 1 else "") + ";")
        out.append(f'{b.name} add weapon="{b.weapon}" refine={b.refinement} lvl={b.weapon_level}/90;')
        out += [f'{b.name} add set="{s}" count={n};' for s, n in b.sets.items()]
        stats = " ".join(f"{NAMES.get(k, k)}={v:.6g}" for k, v in b.artifact_stats.items())
        if stats:
            out.append(f"{b.name} add stats {stats};")
    resistances = " ".join(f"{e}={r:g}" for e, r in fight.enemy_res.items())
    out.append(f"target lvl={fight.enemy_level} {resistances} radius=2 pos=0,2.4;")
    if fight.clear_particles:
        out.append("energy every interval={},{} amount=1;".format(*fight.clear_particles))
    out.append(f"active {team.rotation.first_character};\nwhile 1 {{")
    for name, status, groups in team.rotation.lines:
        body = group_lines(name, groups[-1])
        for actions in reversed(groups[:-1]):
            condition = ready(name, actions[0][0])
            body = f"if {condition} {{ {group_lines(name, actions)} }} else {{ {body} }}"
        if status:
            body = f"while .{name}.status.{STATUSES[name, status]} > 0 {{ {body} }}"
        out.append("  " + body)
    return "\n".join(out + ["}"]) + "\n"


def run_gcsim(program, config):
    with tempfile.TemporaryDirectory() as folder:
        source, result = Path(folder, "config.txt"), Path(folder, "result.json")
        source.write_text(config)
        done = subprocess.run([program, "-c", source, "-out", result], capture_output=True, text=True)
        if done.returncode or not result.exists():
            sys.exit(f"gcsim failed:\n{done.stdout}{done.stderr}")
        return json.loads(result.read_text())


def main():
    parser = argparse.ArgumentParser(description="Compare a team with gcsim.")
    parser.add_argument("team")
    parser.add_argument("--variant")
    parser.add_argument("--gcsim", default="gcsim", help="path to the gcsim program")
    parser.add_argument("--runs", type=int, default=60)
    parser.add_argument("--details", action="store_true", help="list every ability in both")
    options = parser.parse_args()
    team = load_team(options.team, options.variant)
    if team.version != "live":
        sys.exit(f"gcsim only has the live game, but this team uses {team.version}")
    data = run_gcsim(options.gcsim, export(team, 1000))
    ours, stats = simulate(team, options.runs, whole_rotations=False), data["statistics"]
    names = [b.name for b in team.builds]
    theirs = {n: s.get("mean", 0) for n, s in zip(names, stats["character_dps"])}

    if team.buffs:
        print("Note: gcsim gets no [[buffs]] from the team file, so the gap includes them.")
    print(f"{'':12}{'gsim':>10}{'gcsim':>10}{'gap':>8}")
    rows = [(n, v, theirs[n]) for n, v in ours.by_character().items()]
    for name, a, b in rows + [("team", ours.mean, stats["dps"]["mean"])]:
        print(f"{name:12}{a:>10,.0f}{b:>10,.0f}{a / b - 1 if b else 0:>+8.1%}")
    if options.details:
        for index, name in enumerate(names):
            print(f"\n{name}: gsim")
            for (who, ability), (dps, hits) in sorted(ours.abilities.items(), key=lambda t: -t[1][0]):
                if who == name:
                    print(f"  {dps:>9,.0f} {hits:>7.1f} hits  {ability}")
            print(f"{name}: gcsim")
            sources = stats["source_dps"][index]["sources"]
            for ability, value in sorted(sources.items(), key=lambda t: -t[1].get("mean", 0)):
                print(f"  {value.get('mean', 0):>9,.0f}               {ability}")


if __name__ == "__main__":
    main()
