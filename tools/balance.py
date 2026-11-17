"""Balance runs for tactical skirmishes: heroes by a planner, enemies by script.

    .venv/bin/python tools/balance.py                                  # every scenario, greedy
    .venv/bin/python tools/balance.py knight_rogue_vs_troll -n 50 --depth 2
    .venv/bin/python tools/balance.py --rules hypothesis               # the rules as first imagined
    .venv/bin/python tools/balance.py --rules opportunity=0,guard=defend --set troll.initiative=12

Each seed gives a random placement (heroes left, enemies right, rocks in the middle). Printed per
scenario: hero win rate with a 95% Wilson interval, rounds, deaths, damage dealt and taken by
unit and action, how often each action was used, and how often enemies changed their target.
"""
import argparse
import math
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics.agents import Planner, play_battle  # noqa: E402
from tactics.core import Rules, new_battle  # noqa: E402
from tactics.scenarios import SCENARIOS, placement  # noqa: E402

PRESETS = {
    "default": "",
    "hypothesis": "opportunity=0,backstab=any,guard=defend,dash=0",
}


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def parse_rules(text):
    text = PRESETS.get(text, text)
    kw = {}
    for item in filter(None, text.split(",")):
        k, v = item.split("=")
        default = getattr(Rules(), k)
        kw[k] = bool(int(v)) if isinstance(default, bool) else type(default)(v)
    return Rules(**kw)


def override(units, sets):
    """--set troll.initiative=12,rogue.hp=50: change unit specs for this run."""
    out = []
    for spec, side, pos in units:
        for item in sets:
            kind, rest = item.split(".")
            field, value = rest.split("=")
            if spec.kind == kind:
                spec = replace(spec, **{field: int(value)})
        out.append((spec, side, pos))
    return out


def run(name, n, depth, width, rules, sets, max_rounds):
    wins, rounds = Counter(), []
    deaths, used, dealt, taken, switches = Counter(), Counter(), Counter(), Counter(), []
    for seed in range(n):
        units, blocked, focus = placement(name, seed)
        units = override(units, sets)
        b = new_battle(units, rules=rules, blocked=blocked, focus=focus)
        kind = {u.id: u.spec.kind for u in b.units}
        f, log = play_battle(b, Planner(depth, width), max_rounds)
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
            elif e[0] in ("challenged", "defended", "dashed"):
                used[kind[e[1]], e[0]] += 1
            if e[0] in ("challenged", "turned"):
                sw += 1
        switches.append(sw)

    print(f"\n== {name}  ({n} placements, planner depth {depth})  rules: {rules}"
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
    ap.add_argument("scenarios", nargs="*", default=list(SCENARIOS))
    ap.add_argument("-n", type=int, default=100, help="placements")
    ap.add_argument("--depth", type=int, default=1, help="planner depth in own turns (1 = greedy)")
    ap.add_argument("--width", type=int, default=5)
    ap.add_argument("--rules", default="default", help=f"preset {list(PRESETS)} or k=v,k=v")
    ap.add_argument("--set", default="", help="unit overrides: troll.initiative=12,rogue.hp=50")
    ap.add_argument("--max-rounds", type=int, default=40)
    args = ap.parse_args()
    rules = parse_rules(args.rules)
    sets = [s for s in args.set.split(",") if s]
    for name in args.scenarios:
        run(name, args.n, args.depth, args.width, rules, sets, args.max_rounds)


if __name__ == "__main__":
    main()
