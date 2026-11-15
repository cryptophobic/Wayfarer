"""Battle scenarios: teams of unit specs and random placements, shared by tools/balance.py and
the battle screen (game/battle.py)."""
import random

from .core import ActionSpec as A, UnitSpec as U
from .units import SPECS

# --- experimental units (only for these runs; real ones live in tactics/units.py) -------------
FAST = U("fast", hp=20, stamina=100, tempo=70, poise=6, actions=(A("cut", work=35, dmg=3, poise_dmg=2),))
SLOW = U("slow", hp=20, stamina=100, tempo=35, poise=6, actions=(A("cut", work=35, dmg=3, poise_dmg=2),))
SLOW_HEAVY = U("slow_heavy", hp=20, stamina=100, tempo=35, poise=6, actions=(
    A("cut", work=35, dmg=3, poise_dmg=2),
    A("crush", work=90, dmg=12, poise_dmg=6)))
SLOW_SWEEP = U("slow_sweep", hp=20, stamina=100, tempo=35, poise=6, actions=(
    A("cut", work=35, dmg=3, poise_dmg=2),
    A("sweep", work=90, area="around", dmg=9, poise_dmg=6)))

S = SPECS
SCENARIOS = {
    # Without telegraphs, does higher Tempo simply win?
    "tempo_1v1": ([FAST], [SLOW]),
    "tempo_2v2": ([FAST, FAST], [SLOW, SLOW]),
    # A slow unit with a heavy single-target blow: does it ever land against a fast one?
    "slow_heavy": ([FAST], [SLOW_HEAVY]),
    # The same with an area sweep (fixed cells around it)
    "slow_sweep": ([FAST, FAST], [SLOW_SWEEP]),
    # the current roster
    "knight_rogue_vs_wolf_hero": ([S["knight"], S["rogue"]], [S["wolf"], S["hero"]]),
    "knight_vs_2_rogues": ([S["knight"]], [S["rogue"], S["rogue"]]),
    # mirrors: the only difference is who goes first
    "mirror_hero": ([S["hero"]], [S["hero"]]),
    "mirror_fast_2v2": ([FAST, FAST], [FAST, FAST]),
    "mirror_knight_rogue": ([S["knight"], S["rogue"]], [S["knight"], S["rogue"]]),
    "roster_4v4": ([S["knight"], S["hero"], S["rogue"], S["wolf"]],
                   [S["knight"], S["hero"], S["rogue"], S["wolf"]]),
}


def placement(team_a, team_b, seed, width=15, height=9):
    rng = random.Random(seed)
    taken = set()

    def spot(cols):
        while True:
            c = (rng.choice(cols), rng.randrange(height))
            if c not in taken:
                taken.add(c)
                return c

    units = [(s, 0, spot(range(0, 3))) for s in team_a] + [(s, 1, spot(range(12, 15))) for s in team_b]
    blocked = {spot(range(5, 10)) for _ in range(rng.randrange(0, 7))}
    return units, blocked
