"""The damage formulas, as plain functions. Percentages are fractions here (0.466, not 46.6)."""
import json
from itertools import product
from pathlib import Path

LEVEL_DAMAGE = json.loads((Path(__file__).parent / "data/reaction_levels.json").read_text())

# Reactions with damage of their own: (multiplier, element, internal cooldown group).
TRANSFORMATIVE = {
    "swirl": (0.6, None, "reaction pair"),
    "superconduct": (1.5, "cryo", "reaction pair"),
    "electro-charged": (2.0, "electro", "reaction single"),
    "overload": (2.75, "pyro", "reaction single"),
    "shatter": (3.0, "physical", "reaction pair"),
    "burning": (0.25, "pyro", "burning"),
    "bloom": (2.0, "dendro", "reaction pair"),
    "burgeon": (3.0, "dendro", "reaction pair"),
    "hyperbloom": (3.0, "dendro", "reaction pair"),
}
CATALYZE = {"aggravate": 1.15, "spread": 1.25}

# Stellar and Lunar reactions share one formula. It ignores DEF and DMG Bonus, and it can crit.
DIRECT = {"stellar-conduct": 1.0, "stellar-swirl": 1.0,        # talents that deal this damage
          "lunar-charged": 3.0, "lunar-crystallize": 1.6, "lunar-bloom": 1.0}
TEAM_REACTION = {"stellar-swirl": 1.0, "lunar-charged": 3.0, "lunar-crystallize": 1.6}
TEAM_SHARES = (0.6, 0.3, 0.05, 0.05)       # strongest contributor first
# Stellar-Conduct's Reaction Multiplier by how many Cryo and Electro hits the field recorded.
CONDUCT_MULTIPLIER = (1.0, *(1.40 + 0.05 * hits for hits in range(1, 13)))
CONDUCT_DMG_BONUS = (0.20, *(0.28 + 0.01 * hits for hits in range(1, 13)))


def resistance_multiplier(resistance):
    if resistance < 0:
        return 1 - resistance / 2
    if resistance < 0.75:
        return 1 - resistance
    return 1 / (4 * resistance + 1)


def defense_multiplier(attacker_level, enemy_level, ignored=0.0, reduced=0.0):
    attacker = attacker_level + 100
    return attacker / (attacker + (enemy_level + 100) * (1 - min(reduced, 0.9))
                       * (1 - min(ignored, 1.0)))


def crit_multiplier(rate, damage):
    """Average effect of crits."""
    return 1 + min(max(rate, 0.0), 1.0) * damage


def amplifying_bonus(em):
    return 2.78 * em / (1400 + em)


def transformative_bonus(em):
    return 16 * em / (2000 + em)


def catalyze_bonus(em):
    return 5 * em / (1200 + em)


def stellar_bonus(em):
    """Elemental Mastery's share for Stellar and Lunar reactions."""
    return 6 * em / (2000 + em)


def transformative_damage(name, level, em, bonus):
    return TRANSFORMATIVE[name][0] * LEVEL_DAMAGE[level - 1] * (1 + transformative_bonus(em) + bonus)


def team_reaction_damage(amounts):
    """Combine contributors: 60% of the strongest, 30% of the next, 5% of each other."""
    return sum(share * amount for share, amount in zip(TEAM_SHARES, sorted(amounts, reverse=True)))


def average_team_reaction(contributions):
    """Average over every combination of crits, since a crit can change who counts as strongest.

    contributions: (damage without a crit, CRIT Rate, CRIT DMG) for each character.
    """
    total = 0.0
    for crits in product((False, True), repeat=len(contributions)):
        chance, amounts = 1.0, []
        for crit, (amount, rate, crit_damage) in zip(crits, contributions):
            chance *= rate if crit else 1 - rate
            amounts.append(amount * (1 + crit_damage) if crit else amount)
        if chance:
            total += chance * team_reaction_damage(amounts)
    return total
