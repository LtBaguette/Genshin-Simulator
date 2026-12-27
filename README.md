# Genshin-Simulator
Genshin Impact Simulator for DPS in various teams.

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

## Supported so far
- **Varka** up to C2, **Durin** up to C1, **Prune** up to C6, **Nicole** C0
- **Weapons:** Gest of the Mighty Wolf, Wolf-Fang, Skyward Atlas, Thrilling Tales of Dragon Slayers
- **Artifact sets:** A Day Carved From Rising Winds, Celestial Gift, Viridescent Venerer,
  Noblesse Oblige, Emblem of Severed Fate, and 2 pieces of Gladiator's Finale
- One enemy, and Pyro Swirl as the only reaction

Anything else stops with an error instead of giving a wrong number.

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
| `C!` | the empowered Charged Attack only (Varka's Azure Devour) |
| `W30` | wait 30 frames (0.5 s) |
| `Q?` | use it only if it is ready |
| `E \| N` | use the first one that is ready |
| `while sturm:` | repeat the line while Varka is in Sturm und Drang |

DPS is measured over complete rotations, so the fight length doesn't favour one rotation over another.

Without `?`, a character waits until the button is ready. The report shows how long was lost that way.

Optional `[fight]` settings: `duration`, `enemy_level`, `enemy_res`, `swap_delay` and `human_delay`
(frames, for imperfect play), and `clear_particles_every` (seconds, or `false` for none).

## Accuracy
Against [gcsim](https://gcsim.app) v2.52.1, this team and all its variants agree within 1% in total and
for each character. To check again, download gcsim and run:

```
python tools/compare_gcsim.py teams/varka-durin-prune-nicole.toml --gcsim path/to/gcsim
python -m unittest
```

Frame timings and some mechanics details follow gcsim's measurements, so a mistake there would be
repeated here.

## Adding characters
The official numbers for every character, weapon and artifact set are already in `gsim/data/`.
Run `python tools/fetch_data.py` to update them after a new game version. Write the kit in
`gsim/kits/`. Weapons and artifact sets go in `gsim/gear.py`.

Character, weapon and talent numbers come from
[genshin-db](https://github.com/theBowja/genshin-db) (MIT). Genshin Impact belongs to HoYoverse.
