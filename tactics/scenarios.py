"""Scenarios for balance runs: teams, starting attention, and seeded random placements."""
import random

from tactics.units import KNIGHT, ROGUE, TROLL

# name -> (heroes, enemies, {enemy index in team: hero index it starts attending to})
SCENARIOS = {
    "knight_rogue_vs_troll": ([KNIGHT, ROGUE], [TROLL], {0: 0}),
    "knight_vs_troll": ([KNIGHT], [TROLL], {0: 0}),
    "rogue_vs_troll": ([ROGUE], [TROLL], {0: 0}),
}


def placement(name, seed, width=15, height=9):
    """(placements, blocked, focus) for new_battle: heroes on the left, enemies on the right,
    a few rocks in the middle."""
    heroes, enemies, focus = SCENARIOS[name]
    rng = random.Random(seed)
    left = [(x, y) for x in range(0, 3) for y in range(height)]
    right = [(x, y) for x in range(width - 3, width) for y in range(height)]
    units = ([(s, 0, p) for s, p in zip(heroes, rng.sample(left, len(heroes)))]
             + [(s, 1, p) for s, p in zip(enemies, rng.sample(right, len(enemies)))])
    middle = [(x, y) for x in range(4, width - 4) for y in range(height)]
    blocked = rng.sample(middle, rng.randint(3, 8))
    n = len(heroes)
    return units, blocked, {n + e: h for e, h in focus.items()}
