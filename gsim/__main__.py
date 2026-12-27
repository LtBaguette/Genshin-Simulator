"""Command line: python -m gsim teams/<team>.toml"""
import argparse
import sys

from .build import load_team, variants
from .content import Content
from .errors import TeamFileError, UnsupportedMechanic
from .report import print_comparison, print_report, print_stats, print_supported, simulate, write_log


def main():
    parser = argparse.ArgumentParser(prog="python -m gsim", description="Simulate a team's DPS.")
    parser.add_argument("team", nargs="?", help="team file, such as teams/varka-durin-prune-nicole.toml")
    parser.add_argument("--variant", help="use one of the file's [variants]")
    parser.add_argument("--compare", action="store_true", help="compare every variant in the file")
    parser.add_argument("--runs", type=int, default=20, help="how many fights to average (20)")
    parser.add_argument("--random-crits", action="store_true",
                        help="roll each crit instead of using the average, to see real spread")
    parser.add_argument("--stats", action="store_true", help="only show each character's stats")
    parser.add_argument("--log", metavar="FILE.csv", help="also save every hit of one fight")
    parser.add_argument("--list", action="store_true", help="list every supported character, weapon and set")
    options = parser.parse_args()
    if not options.list and not options.team:
        parser.error("give a team file, such as teams/varka-durin-prune-nicole.toml")
    if options.runs < 1:
        parser.error("--runs must be at least 1")
    try:
        if options.list:
            print_supported(Content())
            return
        team = load_team(options.team, options.variant)
        if options.stats:
            print_stats(team)
        elif options.compare:
            results = [("as written", simulate(team, options.runs, options.random_crits))]
            for name in variants(options.team):
                other = load_team(options.team, name)
                results.append((name, simulate(other, options.runs, options.random_crits)))
            print_comparison(results)
        else:
            print_report(simulate(team, options.runs, options.random_crits))
            if options.log:
                count = write_log(team, options.log, options.random_crits)
                print(f"\n  Saved {count} hits to {options.log}")
    except (TeamFileError, UnsupportedMechanic) as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
