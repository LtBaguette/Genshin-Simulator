# Contributing
Bug reports, team requests and pull requests are welcome. The [open issues](../../issues) list what is planned.

## Pull requests
1. Fork the repo and make a branch.
2. Make your change, and run `python -m unittest`. It needs Python 3.11 or newer and nothing else.
3. Open a pull request to `main` and say where new numbers come from.

Every pull request is reviewed by the owner before it is merged. Two checks run on it: the tests, which have to
pass, and **DPS changes**, a table of every team whose result changes. Open that check's summary and explain
in the pull request why those numbers should move. For a big change, open an issue first.

## Rules
- **Don't copy or translate gcsim code.** This repo is MIT and gcsim is AGPL. Using its measured frame counts,
  and comparing results with it, is fine.
- **Never give a silently wrong number.** Anything that isn't simulated must stop with `UnsupportedMechanic`,
  or be written in the character's `notes` if it is small.
- **Compare with gcsim** after changing the engine, a character, a weapon or a set:
  `python tools/compare_gcsim.py teams/<team>.toml --gcsim path/to/gcsim`. Explain differences over 5%.
- **Beta content** needs a `version` in the team file, and guesses have to be marked as guesses.

## Where things go
Characters, weapons and sets are TOML files in `gsim/library/` when possible.
[docs/adding-content.md](docs/adding-content.md) explains them. The ones that need Python are in `gsim/kits/` and
`gsim/gear.py`. Each team is one file in `teams/`.
