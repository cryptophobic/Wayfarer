"""Balance runs for the tactical core (design_notes.md §10): agents fight scenario after scenario.

    .venv/bin/python tools/balance.py                    # every scenario, greedy agents, 100 seeds
    .venv/bin/python tools/balance.py slow_heavy -n 200 --agent search

Each seed gives a random placement (side A on the left, B on the right) and a few obstacles in
the middle, and is played twice: A first, then B first. Printed per scenario: win rates with a
95% Wilson interval, draws (phase cap), average phases, and for every action how often it was
started, landed, missed and was interrupted (a telegraph that never lands is a dead button).
"""
import argparse
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics.agents import GreedyAgent, RandomAgent, SearchAgent, play_battle  # noqa: E402
from tactics.core import new_battle  # noqa: E402
from tactics.scenarios import SCENARIOS, placement  # noqa: E402

AGENTS = {
    "greedy": lambda: GreedyAgent(),
    "search": lambda: SearchAgent(depth=2, width=4),
    "random": lambda: RandomAgent(),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def run(name, n, agent_a, agent_b, max_phases):
    team_a, team_b = SCENARIOS[name]
    results = {0: Counter(), 1: Counter()}               # by first side: winner counts
    phases = []
    usage = defaultdict(Counter)                         # (side, action) -> started/landed/...
    for seed in range(n):
        units, blocked = placement(team_a, team_b, seed)
        for first in (0, 1):
            b = new_battle(units, blocked=blocked, first=first)
            side_of = {u.id: u.side for u in b.units}
            f, log = play_battle(b, {0: AGENTS[agent_a](), 1: AGENTS[agent_b]()}, max_phases)
            results[first][f.winner] += 1
            phases.append(f.phase)
            landed = set()
            for e in log:
                if e[0] == "started" and e[2] != "move":
                    usage[side_of[e[1]], e[2]]["started"] += 1
                elif e[0] == "hit":
                    usage[side_of[e[1]], e[3]]["hits"] += 1
                    landed.add((e[1], e[3], len(landed)))
                elif e[0] == "missed":
                    usage[side_of[e[1]], e[2]]["missed"] += 1
                elif e[0] == "interrupted":
                    usage[side_of[e[1]], e[2]]["interrupted"] += 1

    kinds = lambda team: "+".join(s.kind for s in team)
    print(f"\n== {name}: A = {kinds(team_a)} ({agent_a})  vs  B = {kinds(team_b)} ({agent_b}),"
          f" {n} placements x 2")
    for first in (0, 1):
        r = results[first]
        total = sum(r.values())
        lo, hi = wilson(r[0], total)
        print(f"  {'A' if first == 0 else 'B'} first: A wins {r[0] / total:5.0%} [{lo:.0%}-{hi:.0%}]"
              f"   B wins {r[1] / total:5.0%}   draws {r[None] / total:4.0%}")
    print(f"  phases: avg {sum(phases) / len(phases):.1f}, max {max(phases)}")
    for (side, act), c in sorted(usage.items()):
        print(f"  {'AB'[side]} {act:8} started {c['started']:5}  hits {c['hits']:5}"
              f"  missed {c['missed']:4}  interrupted {c['interrupted']:4}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenarios", nargs="*", default=list(SCENARIOS))
    ap.add_argument("-n", type=int, default=100, help="placements (each played twice)")
    ap.add_argument("--agent", default="greedy", choices=AGENTS, help="agent for both sides")
    ap.add_argument("--vs", choices=AGENTS, help="agent for side B (default: same as --agent)")
    ap.add_argument("--max-phases", type=int, default=200)
    args = ap.parse_args()
    for name in args.scenarios:
        run(name, args.n, args.agent, args.vs or args.agent, args.max_phases)


if __name__ == "__main__":
    main()
