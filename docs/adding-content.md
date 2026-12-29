# Adding buffs, weapons, artifact sets and characters

Everything here is plain text in TOML files. No programming is needed. Use the numbers the game
shows, so 20% is `20`. Times are in seconds, or in frames (60 per second) when written like `"73f"`.

| You want to add | Write it in |
|---|---|
| a buff for one team, such as food | `[[buffs]]` in the team file |
| your own artifacts | `custom/artifacts.toml`, or run `python -m gsim.artifacts add` |
| a weapon | `custom/weapons.toml` |
| an artifact set | `custom/sets.toml` |
| a character | `custom/characters/<name>.toml` |

Files in `custom/` replace built-in ones with the same name. The built-in files in `gsim/library/`
use the same settings and are good examples.

All names are the English ones in lower case without spaces or signs: `mistsplitterreforged`. If an
effect is missing, the error message shows its official text, which you can translate with the
settings below.

## Effects

Buffs, weapons, sets and characters all use the same settings. An effect says **when** it happens,
**who** gets it and **what** it does. A team file could have these:

```toml
# team
# Food: always on, for the whole team.
[[buffs]]
name = "ATK and CRIT Rate food"
stats = { atk = 372, cr = 12 }

# 25% Pyro DMG for whoever is on the field, for 8 s after Bennett's Burst.
[[buffs]]
name = "Example support"
by = "bennett"
when = "Q"
to = "active"
seconds = 8
stats = { "pyro%" = 25 }

# A buff that grows with a stat: 0.1% DMG for each point of Bennett's EM, at most 40%.
[[buffs]]
name = "Shared Elemental Mastery"
by = "bennett"
to = "team"
stats = { "dmg%" = 0.1 }
of = "em"
up_to = 40

# 30% less Pyro and Cryo RES on the enemy.
[[buffs]]
name = "Resistance shred"
res = { pyro = 30, cryo = 30 }

# More damage from Stellar reactions.
[[buffs]]
name = "Stellar support"
stats = { "stellar%" = 20, "stellar-swirl base%" = 10, "stellar-conduct elevation" = 5 }
```

In a team file an effect belongs to everyone (`by = "anyone"`, `to = "team"`) unless it says otherwise.
If it depends on one character, such as their EM or being on the field, name them with `by`.
On a weapon, set or character it belongs to the wearer (`by = "self"`, `to = "self"`).

### When

| Setting | Meaning |
|---|---|
| `when` | What starts it. One trigger or a list. Without it, the effect is always on |
| `by` | Who has to do that: `"self"`, `"active"`, `"others"`, `"anyone"` or a character's name |
| `while` | Conditions that must be true. One or a list |
| `cooldown` | It can't start again for this long |
| `chance` | Chance in percent. `crits_only = true` for "on a CRIT hit" |
| `needs` | Happens only on every n-th trigger. `rest` is the cooldown after that |

Triggers:
- `"E"` `"Q"` `"N"` `"C"` `"D"` `"J"` `"P"`: using the Skill, Burst, Normal Attack, Charged Attack, Dash, jump
  or Plunging Attack
- `"attacking"`: keeps triggering while Normal Attacks go on, like Xingqiu's rain swords
- `"hit"`, `"normal hit"`, `"charge hit"`, `"plunge hit"`, `"skill hit"`, `"burst hit"`, `"elemental hit"`,
  `"stellar hit"`: dealing damage
- `"swap in"`, `"swap out"`, `"start"` (of the fight)
- `"hp up"`, `"hp down"`: gaining or losing HP. `"healed"`, `"heals"`: being healed or healing someone, also at
  full HP
- `"reaction"` for any reaction, or a name: `vaporize melt overload superconduct electro-charged freeze shatter
  swirl crystallize burning bloom hyperbloom burgeon quicken aggravate spread stellar-conduct stellar-swirl
  lunar-charged lunar-crystallize lunar-bloom`
- `"pyro swirl"` and so on: swirling that element

Conditions: `"on field"`, `"off field"`, `"shielded"`, `"hexerei"`, `"energy full"`, `"energy empty"`,
`"energy 40"` (at least 40), `"hp above 70"`, `"hp below 50"`, `"skill ready"`, `"melee"`, `"ranged"`, `"enemy pyro"` (affected by that element),
`"enemy frozen"`, `"enemy quicken"`, `"enemy burning"`, `"enemy superconducted"`, or the name of another effect
in the same list. Put `not ` in front of any of them for the opposite.

### Who and what

| Setting | Meaning |
|---|---|
| `to` | `"self"`, `"team"`, `"others"`, `"active"`, `"hexerei"`, an element, `"reacted element"` or a name |
| `to_while` | Only those of `to` whose own HP fits: `"hp below 50"` or `"hp above 70"`. Checked at each repeat |
| `stats` | The bonus. All stats are listed below |
| `only` | Counts only for these attacks: `"normal"`, `"charge"`, `"plunge"`, `"skill"`, `"burst"` |
| `elements` | Counts only for attacks of these elements |
| `seconds` | How long it lasts. Without it, forever |
| `stacks` | How many times it can stack. `separate = true` if each stack has its own time |
| `at_max` | Extra stats at full stacks |
| `of`, `per`, `over`, `up_to` | Multiplies the bonus by a stat: for each `per` points of `of` above `over`, at most `up_to` |
| `on_field` | `true`: counts only while its receiver is on the field |
| `res`, `def` | Lowers the enemy's RES (`{ pyro = 20 }`, or `all`) or DEF |
| `energy`, `particles` | Gives Energy, or creates particles |
| `heal`, `drain` | Gives or takes HP. See below |
| `infuse` | Turns Normal and Charged Attacks into this element |
| `shield = true` | Counts as shielded for `seconds`. Its strength is not simulated |
| `reduce_cooldown`, `reset_skill` | Takes seconds off the Skill cooldown, or ends it |
| `status` | Does nothing itself. Gives other effects a name to use in `while`. `"high-jump"` makes jumps high enough for every plunge |
| `hits` | Deals damage. See below |
| `delay`, `every`, `times` | Starts later, and repeats |

`of` can also be `"base atk"`, `"energy cost"`, `"team energy cost"`, `"same element"` or `"other elements"`
(how many other party members have the same or another element).

**Stats**
- Flat: `hp atk def em`, and `"flat dmg"`, which is added to an attack's damage
- Percent: `hp% atk% def% er cr cd dmg% speed` (Normal ATK SPD), `cdr` (cooldown reduction), `healing%`
  (Healing Bonus), `healing received%`, `stamina%`, `ignore def%`
- DMG Bonus: `pyro%` and the other elements, `physical%`, `all elements%`, `own element%`
- Reaction DMG Bonus: the reaction's name, as in `vaporize%`, `overload%` or `stellar-swirl%`
- `base%` and `elevation` multiply the damage separately. For Stellar and Lunar reactions, write the
  reaction or the family in front: `"stellar base%"`, `"lunar-charged elevation"`

A name with a `%` or a space needs quotes: `"atk%" = 20`.

### HP

Everyone starts with full HP, except Hu Tao, who starts at 50%. Enemies don't attack, so HP only goes down
when an effect or a skill takes it.

```toml
# hp
# Bennett's Skill costs him 20% of his current HP and gives him 30% ATK.
[[buffs]]
name = "Blood price"
by = "bennett"
when = "E"
to = "self"
seconds = 10
drain = { percent = 20, of = "their current hp" }
stats = { "atk%" = 30 }

# 4 s later he heals everyone with 90% HP or less, by 5% of his Max HP + 800.
[[buffs]]
name = "Second wind"
by = "bennett"
when = "E"
delay = 4
to_while = "not hp above 90"
heal = { percent = 5, of = "hp", flat = 800 }

# 10% CRIT Rate each time his HP changes, up to twice.
[[buffs]]
name = "Restless"
by = "bennett"
when = ["hp up", "hp down"]
to = "self"
seconds = 5
stacks = 2
stats = { cr = 10 }
```

`heal` and `drain` are `percent` of something, plus `flat` HP. `of` is a stat of the character with the effect
(`"hp"` for Max HP, `"atk"`, `"def"`, `"em"`), or `"their hp"` or `"their current hp"` for whoever is healed or
drained. Without it, `heal` uses `"hp"` and `drain` uses `"their hp"`. Healing Bonus is added to `heal` and
nothing goes above Max HP. Taking someone's last HP stops with an error.

`"hp below 50"` is less than 50%, and `"not hp above 50"` is 50% or less. HP stays the same percentage when Max HP
changes. An effect that heals or drains because HP changed needs a `cooldown`, or it would never stop.

### Hits

```toml
# custom/weapons.toml
[myfirstsword]
type = "sword"
base_atk = 608
stats = { cd = 66.2 }
effects = [
    # Refinement 1 to 5
    { name = "Edge", stats = { "atk%" = [20, 25, 30, 35, 40] } },
    # A Skill hit deals 180% ATK more, once every 8 s
    { name = "Echo", when = "skill hit", cooldown = 8, hits = [{ element = "physical", percent = 180 }] },
]

# A weapon from the game. Its numbers are known already, so {0} is the first value in its official
# text and changes with refinement.
[summitshaper]
effects = [
    { name = "Golden Majesty", when = "hit", cooldown = 0.3, stacks = 5, seconds = 8, stats = { "atk%" = "{1}" } },
    { name = "Golden Majesty (shielded)", when = "hit", while = "shielded", cooldown = 0.3, stacks = 5, seconds = 8, stats = { "atk%" = "{1}" } },
]
```

| Setting | Meaning |
|---|---|
| `percent` | Damage in percent of ATK. `of = "hp"` for another stat |
| `talent` | A character's official number: `3` is row 3 of the talent. Rows are in `gsim/data/talents.json` |
| `element` | Otherwise the character's own. `"absorbed"` for the element an Anemo skill absorbed |
| `gauge` | How much of the element it applies, in units (U). 0 for none |
| `at` | Frame at which it lands |
| `icd` | A name. Hits with the same name share the standard internal cooldown (every third hit, or 2.5 s) |
| `icd_group` | Another cooldown: `{ seconds = 3, applies = [1, 0, 0] }` |
| `particles` | Particles it creates. `2.25` means 2, and sometimes 3 |
| `single` | `true`: hits one target, so it can't touch Dendro Cores |
| `deals` | Makes it Stellar or Lunar damage: `"stellar-conduct"`, `"stellar-swirl"`, `"lunar-charged"`, … |
| `c`, `before_c` | Only from, or only below, this constellation. Works on effects too |

## Artifact sets

```toml
# custom/sets.toml
[myfirstset]
2 = [{ stats = { "atk%" = 18 } }]
4 = [{ when = "E", seconds = 10, only = ["normal", "charge"], stats = { "dmg%" = 30 } }]
```

## Your own artifacts

`python -m gsim.artifacts add` asks a few questions and writes this file for you. By hand:

```toml
# custom/artifacts.toml
["lucky goblet"]
piece = "goblet"
set = "crimsonwitchofflames"
level = 20
main = "pyro%"
subs = { cr = 10.5, cd = 14.8, "atk%" = 9.9, er = 5.2 }
on = "bennett"                   # who wears it, if anyone

["old flower"]
piece = "flower"
set = "crimsonwitchofflames"
rarity = 4
level = 16
main = "hp"
subs = { cr = 3.1, em = 19 }

[loadouts]
"bennett damage" = ["lucky goblet", "old flower"]
```

A team file can then use them in four ways:

```toml
# artifacts
artifacts = ["lucky goblet", "old flower"]                      # by name
artifacts = "bennett damage"                                    # a loadout
artifacts = "equipped"                                          # all that say on = "bennett"
artifacts = { goblet = "lucky goblet", sands = { main = "er", set = "noblesseoblige" } }    # mixed
```

To bring in your whole account, export it from an artifact scanner in the GOOD format (most of them
offer it) and save it as `custom/artifacts.json`. Then use `artifacts = "equipped"`.

## Characters

The official stats and talent numbers of every character are included. What is missing is the kit:
what each button does, and on which frame. The [KQM library](https://library.keqingmains.com) lists frame
counts and gauges. A file looks like this:

```toml
# custom/characters/newbie.toml
# The first five settings are only needed for someone who isn't in the game's data.
element = "cryo"
weapon = "sword"
energy = 60
base = { hp = 12000, atk = 300, def = 700, stats = { cd = 38.4 } }       # at your level
constellations = 1               # how many this file covers

# One line for each Normal Attack in the string. "cancels" is the frame at which another button works.
normal = [
    { hits = [{ at = 12, percent = 90 }], cancels = { E = 12, Q = 12, swap = 12, other = 24 } },
    { hits = [{ at = 15, percent = 110 }], cancels = { E = 15, Q = 15, swap = 15, other = 40 } },
]

[charge]
hits = [{ at = 20, percent = 160 }]
cancels = { other = 50 }

# Only for characters who plunge. The two jumps say on which frame of a jump each plunge works.
[plunge]
normal_jump = { low = 20 }       # only tall characters can do this
high_jump = { low = 5, high = 9 }        # with the status "high-jump"
low = { hits = [{ at = 44, percent = 220 }], cancels = { swap = 60, other = 75 } }
high = { hits = [{ at = 45, percent = 275 }], cancels = { swap = 60, other = 75 } }
collision = { at = 38, percent = 110 }   # only with plunge_collision = true in [fight]

[skill]
cooldown = 12
hits = [{ name = "Ice Slash", at = 18, percent = 280, gauge = 1, particles = 3 }]
cancels = { swap = 30, other = 38 }

[burst]
cooldown = 15
hits = [{ name = "Ice Storm", at = 40, percent = 420, gauge = 2 }]
cancels = { swap = 55, other = 60 }

# Hits once a second for 10 s after the Burst, even from off the field.
[[effects]]
name = "Snowfall"
when = "Q"
delay = "60f"
every = 1
times = 10
hits = [{ percent = 60, tag = "burst", gauge = 1, icd = "snowfall" }]

[[effects]]
name = "C1"
c = 1
when = "Q"
to = "team"
seconds = 10
stats = { "cryo%" = 15 }
```

For a character from the game, use `talent = 1` in place of `percent = 280`, so talent levels work.
In `cancels`, `J` is the frame at which a jump works. Without it, the one for `D` counts. More settings:

| Setting | Meaning |
|---|---|
| `hold` | Like `skill`, for holding the button (`Eh` in a rotation) |
| `charges`, `extra_charge_at` | Skill charges, and the constellation that adds one |
| `cooldown_from` | Frame at which the cooldown starts |
| `drain` | Frame at which the Burst uses up its Energy |
| `levels_at` | Constellations that raise the Skill and the Burst by 3. `[3, 5]` if not given |
| `hexerei` | `true` for Hexerei characters |
| `enables` | `["stellar"]` if their presence turns on Stellar reactions. Also `"lunar-charged"`, `"lunar-bloom"`, `"lunar-crystallize"` |
| `notes` | Shown in every report. Say here what is left out |

Kits that need more than this can be written in Python. See `gsim/kits/` for examples.
They use `healer.heal(target, amount)` and `character.lose_hp(amount)`, and can follow everyone's HP with
`sim.on("hp", ...)` and `sim.on("heal", ...)`.
[gcsim](https://gcsim.app) is a good check: `python tools/compare_gcsim.py <team> --gcsim <program>`.
