"""Balance runs for tactical skirmishes: heroes by a planner, enemies by script.

    .venv/bin/python tools/balance.py                                  # every scenario, greedy
    .venv/bin/python tools/balance.py knight_rogue_vs_troll -n 50 --depth 2
    .venv/bin/python tools/balance.py knight_rogue_vs_troll -n 20 --mcts 300   # Monte Carlo tree search
    .venv/bin/python tools/balance.py knight_rogue_vs_troll --depth 2 --guess all  # heroes don't know the enemy's script
    .venv/bin/python tools/balance.py hypothesis                       # the rules as first imagined
    .venv/bin/python tools/balance.py --rules opportunity=0,unseen=any --set troll.initiative=12

Scenarios, units and abilities are JSON in tactics/data/ (tactics/config.py). Each seed gives a
random placement unless the scenario fixes it (heroes left, enemies right, rocks between). Printed per
scenario: hero win rate with a 95% Wilson interval, rounds, deaths, damage dealt and taken by
unit and action, how often each action was used, and how often enemies changed their target.
"""
import argparse
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics.agents import Planner, play_battle  # noqa: E402
from tactics.mcts import MCTS  # noqa: E402
from tactics.script import GUESSES  # noqa: E402
from tactics.config import build, load, parse_rules  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def run(cfg, name, n, depth, width, mcts, guesses, rules, sets, max_rounds):
    wins, rounds = Counter(), []
    deaths, used, dealt, taken, switches = Counter(), Counter(), Counter(), Counter(), []
    for seed in range(n):
        b = build(cfg, name, seed, rules, sets)
        kind = {u.id: u.spec.kind for u in b.units}
        agent = (MCTS(mcts, seed=seed, guesses=guesses) if mcts
                 else Planner(depth, width, guesses=guesses))
        f, log = play_battle(b, agent, max_rounds)
        wins[f.winner] += 1
        rounds.append(f.round)
        sw = 0
        for e in log:
            if e[0] in ("hit", "opportunity"):
                act = e[2] if e[0] == "hit" else "opportunity"
                used[kind[e[1]], act] += 1
                dealt[kind[e[1]], act] += e[4]
                taken[kind[e[3]]] += e[4]
            elif e[0] == "died":
                deaths[kind[e[1]]] += 1
            elif e[0] == "used" and not cfg.abilities[e[2]].damage:
                used[kind[e[1]], e[2]] += 1
            elif e[0] == "dashed":
                used[kind[e[1]], "dash"] += 1
            if e[0] == "turned":
                sw += 1
        switches.append(sw)

    who = f"MCTS {mcts} iterations" if mcts else f"planner depth {depth}"
    who += f", guessing {'/'.join(guesses)}" if guesses else ", knows the scripts"
    print(f"\n== {name}  ({n} placements, {who})  rules: {b.rules}"
          + (f"  set: {','.join(sets)}" if sets else ""))
    lo, hi = wilson(wins[0], n)
    print(f"  heroes win {wins[0] / n:4.0%} [{lo:.0%}-{hi:.0%}]   lose {wins[1] / n:4.0%}"
          f"   unfinished {wins[None] / n:4.0%}")
    rounds.sort()
    print(f"  rounds: avg {sum(rounds) / n:.1f}, median {rounds[n // 2]}, min {rounds[0]}, max {rounds[-1]}")
    print("  deaths per battle: " + ", ".join(f"{k} {v / n:.2f}" for k, v in sorted(deaths.items())))
    print("  damage taken per battle: " + ", ".join(f"{k} {v / n:.0f}" for k, v in sorted(taken.items())))
    print(f"  target switches per battle: {sum(switches) / n:.1f}")
    for (k, act), c in sorted(used.items()):
        dmg = f"  damage {dealt[k, act] / n:6.1f}/battle" if dealt[k, act] else ""
        print(f"  {k:7} {act:12} used {c / n:5.2f}/battle{dmg}")


def main():
    ap = argparse.ArgumentParser()
    cfg = load()
    ap.add_argument("scenarios", nargs="*", default=list(cfg.scenarios))
    ap.add_argument("-n", type=int, default=100, help="placements")
    ap.add_argument("--depth", type=int, default=1, help="planner depth in own turns (1 = greedy)")
    ap.add_argument("--mcts", type=int, default=0, help="use MCTS with this many iterations per turn")
    ap.add_argument("--guess", default="", help=f"heroes don't know enemy scripts: 'all' = {','.join(GUESSES)}, or a list")
    ap.add_argument("--width", type=int, default=5)
    ap.add_argument("--rules", default="", help="on top of the scenario's: opportunity=0,unseen=any,dash=0")
    ap.add_argument("--set", default="", help="unit overrides: troll.initiative=12,rogue.hp=50")
    ap.add_argument("--max-rounds", type=int, default=40)
    args = ap.parse_args()
    rules = parse_rules(args.rules)
    sets = [s for s in args.set.split(",") if s]
    guesses = GUESSES if args.guess == "all" else tuple(g for g in args.guess.split(",") if g) or None
    for name in args.scenarios:
        run(cfg, name, args.n, args.depth, args.width, args.mcts, guesses, rules, sets, args.max_rounds)


if __name__ == "__main__":
    main()
