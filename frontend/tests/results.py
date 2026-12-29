"""Simulate the website's results again and list the ones that changed: python frontend/tests/results.py

This checks one result of every setup. Add --all for every result, which takes a few minutes. The results with a
changed support ("note") can't be chosen on the own-artifacts page, so they are left out.
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SITE), str(SITE.parent)]
import custom  # noqa: E402

RESULTS = custom.read_results(SITE / "results.js")


def again(row):
    setup = RESULTS["setups"][row["s"]]
    runs = setup.get("fights", 40)
    each = list(custom.fights(custom.prepare(setup, custom.own_row(RESULTS, row)), runs, setup["order"]))
    return round(sum(map(sum, each)) / runs), [round(sum(dps) / runs) for dps in zip(*each)]


def main():
    rows = [row for row in RESULTS["rows"] if "note" not in row]
    if "--all" not in sys.argv:
        rows = list({row["s"]: row for row in rows}.values())
    changed = 0
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 1) * 3 // 4)) as pool:
        for row, (dps, each) in zip(rows, pool.map(again, rows)):
            if (dps, each) != (row["dps"], row["d"]):
                changed += 1
                print(f"{row['s']}, {RESULTS['weapons'][row['w']][0]}, {RESULTS['sets'][row['a']]}: "
                      f"{row['dps']:,} on the website, {dps:,} now")
    print(f"{len(rows) - changed} of {len(rows)} results are the same")
    sys.exit(changed > 0)


if __name__ == "__main__":
    main()
