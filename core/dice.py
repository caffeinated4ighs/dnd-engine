# core/dice.py
# ─────────────────────────────────────────────
# Pure Python dice engine — no LLM involvement
# Pre-rolls a full pool of dice before each turn
# The DM model receives values and INTERPRETS them
# ─────────────────────────────────────────────

import random
import re
from dataclasses import dataclass, field
from typing import Optional


# ── Seed control (for reproducible sessions if needed) ──
def set_seed(seed: int):
    random.seed(seed)


# ── Single die rolls ──────────────────────────

def d4()  -> int: return random.randint(1, 4)
def d6()  -> int: return random.randint(1, 6)
def d8()  -> int: return random.randint(1, 8)
def d10() -> int: return random.randint(1, 10)
def d12() -> int: return random.randint(1, 12)
def d20() -> int: return random.randint(1, 20)
def d100()-> int: return random.randint(1, 100)

def roll(sides: int, count: int = 1) -> list[int]:
    """Roll count dice with given sides. Returns list of individual results."""
    return [random.randint(1, sides) for _ in range(count)]


# ── Advantage / Disadvantage ──────────────────

def d20_advantage() -> tuple[int, int, int]:
    """Returns (roll1, roll2, used_value)."""
    r1, r2 = d20(), d20()
    return r1, r2, max(r1, r2)

def d20_disadvantage() -> tuple[int, int, int]:
    """Returns (roll1, roll2, used_value)."""
    r1, r2 = d20(), d20()
    return r1, r2, min(r1, r2)


# ── Dice notation parser ──────────────────────

def parse_notation(notation: str) -> list[int]:
    """
    Parse standard dice notation and return individual rolls.
    Examples: '2d6', '1d20', '4d4', 'd8'
    """
    notation = notation.strip().lower()
    match = re.fullmatch(r'(\d*)d(\d+)', notation)
    if not match:
        raise ValueError(f"Invalid dice notation: {notation}")
    count = int(match.group(1)) if match.group(1) else 1
    sides = int(match.group(2))
    return roll(sides, count)

def roll_notation(notation: str) -> int:
    """Roll dice notation and return total."""
    return sum(parse_notation(notation))


# ── Pre-rolled Dice Pool ──────────────────────

@dataclass
class DicePool:
    """
    A full pool of pre-rolled dice generated before each LLM call.
    The model receives this pool and picks appropriate values to interpret.
    All rolls are done here — the LLM never generates random numbers.
    """

    # Standard checks and attacks
    d20_rolls:  list[int] = field(default_factory=list)   # 6 d20s — checks, attacks, saves
    d20_adv:    list[tuple] = field(default_factory=list) # 3 advantage pairs (r1, r2, used)
    d20_dis:    list[tuple] = field(default_factory=list) # 3 disadvantage pairs (r1, r2, used)

    # Damage dice
    d4_rolls:   list[int] = field(default_factory=list)
    d6_rolls:   list[int] = field(default_factory=list)
    d8_rolls:   list[int] = field(default_factory=list)
    d10_rolls:  list[int] = field(default_factory=list)
    d12_rolls:  list[int] = field(default_factory=list)

    # Special
    d100_roll:  int = field(default_factory=d100)   # percentile (wild magic, random tables)
    initiative: int = field(default_factory=d20)    # pre-rolled initiative

    def to_prompt_block(self) -> str:
        """
        Format the dice pool for injection into the LLM prompt.
        The model reads this and uses values as needed.
        """
        adv_lines = "\n".join([
            f"  Pair {i+1}: rolled {r1} and {r2} → using {used} (advantage)"
            for i, (r1, r2, used) in enumerate(self.d20_adv)
        ])
        dis_lines = "\n".join([
            f"  Pair {i+1}: rolled {r1} and {r2} → using {used} (disadvantage)"
            for i, (r1, r2, used) in enumerate(self.d20_dis)
        ])

        return f"""
## DICE POOL (pre-rolled — use these values, do not invent new ones)

d20 rolls (for checks, attacks, saves):
  {', '.join(str(r) for r in self.d20_rolls)}

d20 with Advantage (use the higher value shown):
{adv_lines}

d20 with Disadvantage (use the lower value shown):
{dis_lines}

Damage dice available:
  d4:  {', '.join(str(r) for r in self.d4_rolls)}
  d6:  {', '.join(str(r) for r in self.d6_rolls)}
  d8:  {', '.join(str(r) for r in self.d8_rolls)}
  d10: {', '.join(str(r) for r in self.d10_rolls)}
  d12: {', '.join(str(r) for r in self.d12_rolls)}

Percentile (d100): {self.d100_roll}
Initiative (if combat starts): {self.initiative}

INSTRUCTIONS: Pick rolls from this pool as mechanics demand. State which value you used
and for what purpose. Unused rolls are discarded.
""".strip()


def generate_pool() -> DicePool:
    """Generate a fresh dice pool for one turn."""
    return DicePool(
        d20_rolls  = [d20() for _ in range(6)],
        d20_adv    = [d20_advantage() for _ in range(3)],
        d20_dis    = [d20_disadvantage() for _ in range(3)],
        d4_rolls   = [d4()  for _ in range(4)],
        d6_rolls   = [d6()  for _ in range(6)],
        d8_rolls   = [d8()  for _ in range(4)],
        d10_rolls  = [d10() for _ in range(4)],
        d12_rolls  = [d12() for _ in range(3)],
        d100_roll  = d100(),
        initiative = d20()
    )


# ── Ability Score Generation ──────────────────

def roll_ability_score() -> tuple[int, list[int]]:
    """
    Roll 4d6 drop lowest — standard D&D ability score generation.
    Returns (total, [dice used]).
    """
    rolls = [d6() for _ in range(4)]
    total = sum(sorted(rolls)[1:])   # drop lowest
    return total, rolls

def roll_ability_scores() -> dict[str, int]:
    """Generate a full set of 6 ability scores."""
    stats = ["strength", "dexterity", "constitution",
             "intelligence", "wisdom", "charisma"]
    scores = {}
    for stat in stats:
        score, rolls = roll_ability_score()
        scores[stat] = score
        print(f"  {stat.capitalize():14} {score:2d}  (rolled {rolls}, dropped {min(rolls)})")
    return scores


# ── Random Table Roller ───────────────────────

def roll_table(table: list) -> any:
    """Pick a random entry from a list (equal probability)."""
    return random.choice(table)

def roll_weighted_table(table: list[tuple]) -> any:
    """
    Pick from a weighted table.
    table = [(weight, value), ...]
    Example: [(60, "clear"), (30, "overcast"), (10, "storm")]
    """
    weights, values = zip(*table)
    return random.choices(values, weights=weights, k=1)[0]


# ── Quick test ────────────────────────────────

if __name__ == "__main__":
    print("=== Dice Engine Test ===\n")

    print("Single rolls:")
    print(f"  d4={d4()} d6={d6()} d8={d8()} d10={d10()} d12={d12()} d20={d20()} d100={d100()}")

    print("\nAdvantage roll:")
    r1, r2, used = d20_advantage()
    print(f"  Rolled {r1} and {r2}, using {used}")

    print("\nAbility score generation:")
    scores = roll_ability_scores()

    print("\nFull dice pool for one turn:")
    pool = generate_pool()
    print(pool.to_prompt_block())

    print("\nDice notation:")
    print(f"  2d6 = {roll_notation('2d6')}")
    print(f"  4d4 = {roll_notation('4d4')}")
