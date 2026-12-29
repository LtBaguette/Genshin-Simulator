# Genshin-Simulator
Genshin Impact Simulator for DPS in various teams.

**See the results: [ltbaguette.github.io/Genshin-Simulator](https://ltbaguette.github.io/Genshin-Simulator/)**. The website's code is in [frontend/](frontend/).

It plays a fight frame by frame (60 per second) and reports how much damage each character and
ability did. It needs Python 3.11 or newer and nothing else.

```
python -m gsim teams/varka-durin-prune-nicole.toml
```

| Add this | To |
|---|---|
| `--compare` | compare every variant in the team file |
| `--variant "Nicole bursts too"` | run one variant |
| `--random-crits` | roll every crit, to see how much real fights vary |
| `--log hits.csv` | save every hit with the numbers behind it |
| `--stats` | check each character's stats against the game |

`python -m gsim --list` shows everything it supports.

## Supported so far
- **Characters:** Bennett, Collei, Durin (C1), Fischl, Furina (C5), Hu Tao (C5), Jean (C1), Kaeya, Lan Yan,
  Mona (C3), Nicole (C0), Odette, Pingmo (C0, 7.4 beta only), Prune, Sucrose, Varka (C2), Xiangling, Xilonen,
  Xingqiu, Yelan (C0) and Zhongli (C0). Up to C6 unless noted.
- **Weapons and artifact sets:** more than 80 weapons, and more than 50 sets, 20 of them with only their
  2-piece effect
- **Reactions:** all of them, including Stellar and Lunar reactions. Only the Lunar ones have not been
  compared with gcsim, because no Lunar character is included yet
- **Your own** artifacts, buffs, weapons, sets and characters, written as text.
  See [docs/adding-content.md](docs/adding-content.md)

Not simulated: enemy attacks, shield strength, and more than one enemy. Everyone's HP is followed and healing
is included, but without enemy attacks only a character's own skills, such as Hu Tao's, can lower it.
Anything else that is missing stops with an error instead of giving a wrong number. To go on without a
missing weapon or set effect, put `ignore_missing = true` at the top of the team file.

## Making a team
Copy a file in `teams/` and change it. This is a whole team file:

```toml
rotation = ["bennett E Q?", "xiangling E Q? N3"]     # Q? means: only if it is ready

[characters.bennett]
level = 90
constellation = 6
talents = [1, 9, 9]
weapon = { name = "favoniussword", refinement = 3 }
artifacts = { standard = "kqms", sets = { noblesseoblige = 4 }, sands = "er", goblet = "pyro%", circlet = "cr", rolls = { er = 8, cr = 8, cd = 4 } }

[characters.xiangling]
level = 90
constellation = 6
talents = [1, 9, 10]
weapon = { name = "thecatch", refinement = 5 }
artifacts = "equipped"           # your own, see below

[[buffs]]                        # anything the simulator doesn't know, such as food
name = "Food"
stats = { atk = 372, cr = 12 }
```

## Using your own account
Edit the team file, or add a variant and leave the original alone. Use the numbers the game shows.

**Talents** are `[normal, skill, burst]`, without the +3 from constellations:

```toml
talents = [6, 9, 8]
```

**Artifacts:** replace a character's whole `[characters.<name>.artifacts]` block with the real pieces:

```toml
[characters.varka.artifacts]
flower  = { set = "adaycarvedfromrisingwinds", level = 20, main = "hp",     subs = { cr = 10.5, cd = 14.8, "atk%" = 9.9, er = 5.2 } }
plume   = { set = "adaycarvedfromrisingwinds", level = 20, main = "atk",    subs = { cr = 7.0, cd = 21.0, em = 23, def = 19 } }
sands   = { set = "adaycarvedfromrisingwinds", level = 20, main = "atk%",   subs = { cr = 6.6, cd = 13.2, hp = 508, er = 11.0 } }
goblet  = { set = "viridescentvenerer",        level = 20, main = "anemo%", subs = { cr = 3.5, cd = 19.4, "atk%" = 11.1, hp = 239 } }
circlet = { set = "adaycarvedfromrisingwinds", level = 16, main = "cd",     subs = { cr = 9.7, "atk%" = 5.3, atk = 33, em = 19 } }
```

Stats: `hp atk def em` are flat. `hp% atk% def% er cr cd` and `pyro% anemo%` and so on are percentages.
The report warns about pieces that are missing or impossible.

`standard = "kqms"` stands for typical good artifacts instead, following the
[KQM standards](https://kqm.gg): 2 rolls of every substat plus 20 you choose in `rolls`.

**Saved artifacts:** `python -m gsim.artifacts add` asks for an artifact and saves it under a name in
`custom/artifacts.toml`. After that, a name is enough:

```toml
artifacts = ["varka flower", "varka plume", "varka sands", "anemo goblet", "cd circlet"]
```

A scanner's export in the GOOD format can bring in your whole account: save it as `custom/artifacts.json`
and write `artifacts = "equipped"` for what each character wears in the game.

**Unreleased versions:** `version = "7.4 beta 1"` (or `2`, or `3`) at the top of a team file uses the
buffs Hu Tao, Yelan and Zhongli get in that beta, and is needed for Pingmo. They are unofficial and can
still change. Without it, the live game is used.

**Variants** list only what changes:

```toml
[variants."My artifacts"]
characters.varka.talents = [6, 9, 8]
characters.durin.weapon = { refinement = 5 }
```

## Rotations
Each line is a character and their buttons. The list repeats until time runs out.

| Write | Meaning |
|---|---|
| `N` `C` `E` `Q` | Normal Attack, Charged Attack, Skill, Burst |
| `N3` | three Normal Attacks |
| `D` `J` | dash, jump. Mostly to cut an animation short |
| `J PL` `J PH` | jump, then a low or high Plunging Attack. See below |
| `C!` | the empowered Charged Attack only (Varka's Azure Devour) |
| `W30` | wait 30 frames (0.5 s) |
| `Q?` | use it only if it is ready |
| `E \| N` | use the first one that is ready |
| `while sturm:` | repeat the line while Varka is in Sturm und Drang |

DPS is measured over complete rotations, so the fight length doesn't favour one rotation over another.

Without `?`, a character waits until the button is ready. The report shows how long was lost that way.

**Plunging Attacks** need height. A normal jump is too low, except that tall characters can do `PL`. For
everything else, someone has to give the status `high-jump`, as Xianyun's Burst does in the game. She is not
included yet, but a team file can give it: this lasts 16 s after Yelan's Burst.

```toml
[[buffs]]
name = "High jumps"
by = "yelan"
when = "Q"
seconds = 16
status = "high-jump"
to = "team"
```

Then `"hutao while high-jump: N1 C J PH"` plunges as long as it lasts. After such a jump, `PL` or `PH` has to
follow. Only Hu Tao has plunges so far. With other characters they stop with an error.

Optional `[fight]` settings: `duration`, `enemy_level`, `enemy_res`, `swap_delay` and `human_delay`
(frames, for imperfect play), `clear_particles_every` (seconds, or `false` for none), and `plunge_collision`
(`true` if characters also hit the enemy on the way down, which works best on large ones).

## Stellar reactions
They exist only with someone in the party who turns them on, such as Odette. Nobody has to turn
anything on in the team file.

**Stellar-Conduct** (Cryo + Electro) replaces Superconduct and deals no damage itself. It opens a
Polestar Field for 6 s, and triggering it again keeps the field going. The field counts Cryo and Electro
attacks. Every 4 s the count, up to 12, becomes a buff for the next 4 s:

| Counted attacks | Cryo and Electro DMG Bonus | Multiplier on "Stellar-Conduct DMG" |
|---|---|---|
| 0 | 20% | ×1 |
| 1 | 29% | ×1.45 |
| 6 | 34% | ×1.7 |
| 12 | 40% | ×2 |

It also lowers Physical RES by 40%. Only certain talents, such as Odette's, deal Stellar-Conduct DMG.

**Stellar Swirl** (Anemo + Cryo) replaces Cryo Swirl. It hits at once for ×0.75 Anemo damage and leaves a
vortex. After 3 s, or at the sixth Stellar Swirl, the vortex explodes for Cryo damage: ×2, or ×3 after
three or more Stellar Swirls.

Everyone who applied the Cryo or triggered the reaction contributes, each with their own stats:

```
level value (1,447 at 90) × multiplier × (1 + 6 × EM / (EM + 2000) + reaction bonus) × CRIT × enemy RES
```

The game adds 60% of the largest contribution, 30% of the second and 5% of each other one. The
enemy's DEF, ATK and Elemental DMG Bonus don't matter. Elemental Mastery, CRIT, RES shred and "Stellar"
bonuses do.

## Accuracy
Compared with [gcsim](https://gcsim.app) v2.52.1, total DPS of each team:

| Team | Difference |
|---|---|
| Varka, Durin, Prune, Nicole, and all its variants | less than 0.2% |
| Xiangling, Bennett, Xingqiu, Sucrose | less than 1% |
| Hu Tao, Yelan, Fischl, Mona, and all its variants | about 1% or less |
| Hu Tao, Yelan, Xingqiu with Zhongli, Sucrose or Xilonen | less than 1% |
| Hu Tao, Yelan, Mona, Nicole | about 1% or less |
| Hu Tao, Furina, Yelan, Jean | less than 1% |
| Hu Tao, Yelan, Lan Yan with Xingqiu, Zhongli or Nicole | less than 1% |
| Lan Yan alone, with and without Angelos' Heptades | less than 1% at C0, +2% at C6 |
| Hu Tao plunging, alone for 15 s | about 1% or less |
| Varka, Prune, Odette, Kaeya (Stellar Swirl) | +5% |
| Odette, Fischl, Kaeya, Sucrose (Stellar-Conduct) | −5% |

The Stellar teams differ on purpose, where the official texts seem to disagree with gcsim:
- Prune's 30% ATK for Hexerei characters who trigger Swirl also counts for Stellar Swirl here.
- A new Polestar Field starts counting at zero. In gcsim it keeps the count of the last field.
- Odette's weapon raises only her own CRIT DMG in Stellar Swirl, not everyone's.

If gcsim turns out to be right, so are its numbers. To check again, download gcsim and run:

```
python tools/compare_gcsim.py teams/varka-durin-prune-nicole.toml --gcsim path/to/gcsim
python -m unittest
```

Frame timings and some mechanics details follow gcsim's measurements, so a mistake there would be
repeated here.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Planned work is in the [issues](../../issues).

## Updating
The official numbers for every character, weapon and artifact set are in `gsim/data/`. Run
`python tools/fetch_data.py` to update them after a new game version.

Character, weapon and talent numbers come from
[genshin-db](https://github.com/theBowja/genshin-db) (MIT). Genshin Impact belongs to HoYoverse.
