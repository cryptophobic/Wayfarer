"""The stall finder: can either side drag a battle out forever? (RULES_HISTORY.md §13-14)

    .venv/bin/python tools/stalls.py                       # every demo preset and scenario, both sides
    .venv/bin/python tools/stalls.py --only troll_sacrifice --side heroes
    .venv/bin/python tools/stalls.py --scenarios knight_rogue_vs_troll -n 10 --rounds 40

A planner that only wants to stay on its feet (`agents.endure`: a win still beats anything,
harm done is a tie-break) plays one side, two turns ahead:
  heroes   it plays the heroes; the enemies keep their scripts;
  enemies  it plays the enemies; the heroes play the `tactician` rule of thumb.
A battle still going after --rounds is a stall: the report shows who stood, how they ended up and
what the stalling side kept doing in its last rounds. Every battle is logged to --out
(runs/stalls/ by default; tactics/replay.py), so a stall can be watched with
`python -m game.battle --replay <log>`. Every new mechanic is worth a run: the
stall from switching stances was found by chance, this looks for them on purpose.
"""
import argparse
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics.agents import ALL_GUESSES, Planner, endure, play_battle  # noqa: E402
from tactics import replay  # noqa: E402
from tactics.config import DEMO, apply_control, build, load, load_arena, load_stats  # noqa: E402

SCENARIOS = ("knight_rogue_vs_troll", "knight_mage_vs_wolves", "knight_mage_vs_troll",
             "monk_knight_vs_brigands")


def battle(task):
    """One battle: (label, seed, side) -> a summary dict."""
    label, seed, side, rounds, out = task
    cfg = load()
    if label.startswith("preset:"):
        name = label.split(":", 1)[1]
        cfg, key, control = load_arena(cfg, load_stats(name)["arena"], name)
    else:
        key, control = label, []
    s = cfg.scenarios[key]
    n_heroes, n = len(s["heroes"]), len(s["heroes"]) + len(s["enemies"])
    if side == "enemies":                       # heroes by rule of thumb, enemies by the finder
        control = ["tactician"] * n_heroes + ["agent"] * (n - n_heroes)
    cfg, _ = apply_control(cfg, key, control)
    planner = Planner(2, side=1 if side == "enemies" else 0, value=endure,
                      guesses=ALL_GUESSES if side == "heroes" else None)
    b = build(cfg, key, seed)
    kind = {u.id: u.spec.kind for u in b.units}
    mine = 1 if side == "enemies" else 0
    actions = []
    f, log = play_battle(b, planner, rounds, actions)
    path = replay.save(Path(out) / f"{label.split(':')[-1]}_s{seed}_{side}.json",
                       replay.record(cfg, key, seed, finder=side, label=label), actions, f)
    turns, now = [], Counter()                  # what the stalling side did, turn by turn
    for e in log:
        if e[0] in ("used", "dashed") and b.unit(e[1]).side == mine:
            now[f"{kind[e[1]]}.{e[2] if e[0] == 'used' else 'dash'}"] += 1
        if e[0] == "ended" and b.unit(e[1]).side == mine:
            turns.append(now)
            now = Counter()
    n_mine = sum(1 for u in b.units if u.side == mine)
    tail = sum(turns[-5 * n_mine:], Counter())  # its last five rounds
    return {"label": label, "seed": seed, "side": side, "winner": f.winner, "round": f.round,
            "log": str(path),
            "stood": [(u.spec.kind, u.hp, u.shield, u.stance) for u in f.units],
            "tail": dict(tail)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one preset (tactics/demo/stats) or scenario")
    ap.add_argument("--scenarios", nargs="*", default=SCENARIOS)
    ap.add_argument("--side", choices=("heroes", "enemies", "both"), default="both")
    ap.add_argument("-n", type=int, default=5, help="seeds for random scenarios (presets are fixed)")
    ap.add_argument("--rounds", type=int, default=40)
    ap.add_argument("--out", default=str(replay.RUNS / "stalls"), help="where the battle logs go")
    args = ap.parse_args()
    presets = sorted(p.stem for p in (DEMO / "stats").glob("*.json"))
    labels = [(f"preset:{p}", 1) for p in presets] + [(s, args.n) for s in args.scenarios]
    if args.only:
        labels = [(lb, n) for lb, n in labels if lb.split(":")[-1] == args.only]
    sides = ("heroes", "enemies") if args.side == "both" else (args.side,)
    tasks = [(lb, seed, side, args.rounds, args.out) for lb, n in labels for seed in range(n) for side in sides]
    with Pool() as pool:
        results = pool.map(battle, tasks)
    stalls = [r for r in results if r["winner"] is None]
    print(f"{len(tasks)} battles, {len(stalls)} still going after {args.rounds} rounds\n")
    for r in results:
        verdict = {None: "STALL", 0: "heroes win", 1: "enemies win"}[r["winner"]]
        line = f"{r['label']:30} seed {r['seed']}  finder: {r['side']:8} {verdict:12} round {r['round']}"
        if r["winner"] is None:
            line += (f"\n    stood: {r['stood']}\n    last rounds: {r['tail']}"
                     f"\n    watch: .venv/bin/python -m game.battle --replay {r['log']}")
        print(line)


if __name__ == "__main__":
    main()
