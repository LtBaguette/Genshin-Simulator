"""How the team DPS of every shipped team changes between two versions of the simulator.

Run it in the folder of the old version, then in the folder of the new one:

    python tools/dps_table.py --save old.json
    python tools/dps_table.py --against old.json

The same seeds are used, so a change that doesn't affect the results shows no differences at all.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, os.getcwd())
from gsim.build import load_team, variants  # noqa: E402
from gsim.errors import TeamFileError, UnsupportedMechanic  # noqa: E402
from gsim.report import simulate  # noqa: E402

RUNS = 5


def measure(job):
    path, variant = job
    try:
        return simulate(load_team(path, variant), RUNS).mean
    except (TeamFileError, UnsupportedMechanic) as error:
        return f"Error: {error}"


def every_team():
    jobs = [(str(path), variant) for path in sorted(Path("teams").glob("**/*.toml"))
            for variant in (None, *variants(path))]
    with ProcessPoolExecutor() as pool:
        return {f"{Path(path).stem}{', ' + variant if variant else ''}": dps
                for (path, variant), dps in zip(jobs, pool.map(measure, jobs))}


def show(dps):
    return "–" if dps is None else f"{dps:,.0f}" if isinstance(dps, (int, float)) else "error"


def table(old, new):
    rows = []
    for name in sorted({*old, *new}):
        before, after = old.get(name), new.get(name)
        if before == after:
            continue
        numbers = all(isinstance(dps, (int, float)) for dps in (before, after))
        change = f"{after / before - 1:+.1%}" if numbers else "new" if before is None else "removed" if after is None else ""
        rows.append(f"| {name.replace('|', '/')} | {show(before)} | {show(after)} | {change} |")
    if not rows:
        return f"## DPS changes\nNone. All {len(new)} results are the same as before."
    return "\n".join(["## DPS changes", f"{len(rows)} of {len({*old, *new})} results differ.", "",
                      "| Team | Before | After | Change |", "|---|---:|---:|---:|", *rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--save", metavar="FILE.json", help="save the results of this version")
    group.add_argument("--against", metavar="FILE.json", help="compare this version with saved results")
    options = parser.parse_args()
    results = every_team()
    if options.save:
        Path(options.save).write_text(json.dumps(results))
    else:
        print(table(json.loads(Path(options.against).read_text()), results))


if __name__ == "__main__":
    main()
