"""A night with the hero pairs: every pair preset against several agents, every battle logged.

    caffeinate -ims .venv/bin/python tools/pairs.py --out runs/pairs_night        # resumable
    .venv/bin/python tools/pairs.py --out runs/pairs_smoke --smoke                # a minute's check
    .venv/bin/python tools/pairs.py --out runs/pairs_night --report               # the report again

The pair presets (RULES_HISTORY decision 29: one pack for all six pairs) are fixed arenas, so a
planner plays each of them the same way every time; only MCTS varies with its seed. The agents:
  greedy    Planner(1): the weak player;
  exploit   Planner(2) that knows the enemy scripts: looks for holes in them;
  pacifist  Planner(1) that pays for every kill: is a bloodless win within reach;
  endure    Planner(2) that only wants to stay standing (the stall finder): a battle still going
            after --rounds is a stall;
  mctsN     MCTS with N iterations a turn, one battle per seed: the search most likely to stumble
            on a line nobody planned.
None of them plans a lure or a combo on purpose (finding 25), so read their losses as "no obvious
play wins", not as "the pair is weak". What the night is for: holes (a win with no harm done, a
stall, an ability nobody ever uses) and unexpected lines; every battle is in <out>/logs/ for
`python -m game.battle --replay`.

Appends one JSON line per battle to <out>/battles.jsonl (a stopped run resumes), then writes
<out>/report.md.
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics import replay  # noqa: E402
from tactics.agents import Planner, endure, play_battle  # noqa: E402
from tactics.config import apply_params, build, load, load_arena, load_stats, parse_params  # noqa: E402
from tactics.mcts import MCTS  # noqa: E402

PAIRS = ("gart_rhen_wolves", "gart_eli_wolves", "gart_kael_wolves", "rhen_eli_wolves",
         "kael_rhen_wolves", "eli_kael_wolves", "gart_kael_wolves_open", "gart_kael_wolves_five")
NIGHT = (("greedy", 1), ("exploit", 1), ("pacifist", 1), ("endure", 1),     # ~30 CPU-hours in all:
         ("mcts300", 30), ("mcts1000", 20), ("mcts3000", 12), ("mcts10000", 3))   # a night on 8 workers
SMOKE = (("greedy", 1), ("mcts30", 1))
QUICK = (("greedy", 1), ("pacifist", 1), ("mcts300", 4))
MEDIUM = (("greedy", 1), ("exploit", 1), ("pacifist", 1), ("endure", 1),   # a short night for new presets
          ("mcts300", 10), ("mcts1000", 8), ("mcts3000", 4))


def agent(name, seed):
    if name == "greedy":
        return Planner(1)
    if name == "exploit":
        return Planner(2)
    if name == "pacifist":
        return Planner(1, mercy=400)
    if name == "endure":
        return Planner(2, value=endure)
    return MCTS(int(name[4:]), seed=seed)


def battle(task):
    """One battle: (preset, agent name, seed, rounds, out) -> a summary dict."""
    preset, name, seed, rounds, out, sets = task
    cfg, key, _ = load_arena(load(), load_stats(preset)["arena"], preset)
    cfg = apply_params(cfg, parse_params(sets))             # --set on top of the preset
    b = build(cfg, key, seed)
    start = {u.id: u for u in b.units}
    actions, t0 = [], time.time()
    end, log = play_battle(b, agent(name, seed), rounds, actions)
    path = replay.save(Path(out) / "logs" / f"{preset}_{name}_s{seed}.json",
                       replay.record(cfg, key, seed, preset=preset, agent=name), actions, end)
    kind = lambda uid: start[uid].spec.kind
    used, taken = Counter(), Counter()
    for e in log:
        if e[0] == "used" and start[e[1]].side == 0:
            used[f"{kind(e[1])}.{e[2]}"] += 1
        elif e[0] == "dashed" and start[e[1]].side == 0:
            used[f"{kind(e[1])}.dash"] += 1
        elif e[0] in ("hit", "opportunity") and start[e[3]].side == 0:
            taken[kind(e[3])] += e[4]
    heroes = [u for u in start.values() if u.side == 0]
    alive = {u.spec.kind: u.hp for u in end.units if u.side == 0}
    return {"preset": preset, "agent": name, "seed": seed, "winner": end.winner, "round": end.round,
            "alive": alive, "fallen": [u.spec.kind for u in heroes if u.spec.kind not in alive],
            "taken": dict(taken), "used": dict(used),
            "killed": sum(1 for s in end.dead if s == 1),
            "yielded": sum(1 for e in log if e[0] == "yielded" and start[e[1]].side == 1),
            "enemies": sum(1 for u in start.values() if u.side == 1),
            "abilities": sorted(f"{u.spec.kind}.{a.name}" for u in heroes for a in u.spec.abilities),
            "seconds": round(time.time() - t0, 1), "log": str(path)}


def report(rows, rounds):
    out = ["# The hero pairs against the shared pack: a night of agents", "",
           "Agents don't plan lures or combos (finding 25): a loss means no obvious play wins, not",
           "that the pair is weak. Look for holes: wins with no harm done, stalls, unused abilities.",
           ""]
    by = defaultdict(list)
    for r in rows:
        by[r["preset"], r["agent"]].append(r)
    out += ["## Results", "",
            "| pair | agent | battles | wins | rounds | a hero fell (of wins) | harm taken | killed / yielded |",
            "|---|---|---|---|---|---|---|---|"]
    for (preset, name), rs in sorted(by.items()):
        wins = [r for r in rs if r["winner"] == 0]
        harm = sum(sum(r["taken"].values()) for r in rs) / len(rs)
        out.append(f"| {preset} | {name} | {len(rs)} | {len(wins)} | "
                   f"{sum(r['round'] for r in rs) / len(rs):.1f} | "
                   f"{sum(1 for r in wins if r['fallen'])}/{len(wins)} | {harm:.1f} | "
                   f"{sum(r['killed'] for r in rs)} / {sum(r['yielded'] for r in rs)} |")
    stalls = [r for r in rows if r["winner"] is None and r["round"] > rounds]
    clean = [r for r in rows if r["winner"] == 0 and not sum(r["taken"].values())]
    quick = sorted((r for r in rows if r["winner"] == 0), key=lambda r: r["round"])[:10]
    for title, picked in (("Stalls (still going after the round limit)", stalls),
                          ("Wins with no harm done to the heroes", clean),
                          ("The quickest wins", quick)):
        out += ["", f"## {title}", ""]
        out += [f"- {r['preset']}, {r['agent']} s{r['seed']}: round {r['round']}, alive {r['alive']}, "
                f"used {r['used']} — `{r['log']}`" for r in picked] or ["none"]
    out += ["", "## Abilities the agents never used, by pair", ""]
    for preset in sorted({r["preset"] for r in rows}):
        rs = [r for r in rows if r["preset"] == preset]
        used = {k for r in rs for k in r["used"]}
        never = [a for a in rs[0]["abilities"] if a not in used]
        out.append(f"- {preset}: {', '.join(never) or 'all used'}")
    out += ["", "## How often each ability was used (per battle, all agents)", ""]
    for preset in sorted({r["preset"] for r in rows}):
        rs = [r for r in rows if r["preset"] == preset]
        total = Counter()
        for r in rs:
            total.update(r["used"])
        out.append(f"- {preset}: " + ", ".join(f"{k} {v / len(rs):.1f}" for k, v in sorted(total.items())))
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true", help="two cheap agents, to check the tool")
    ap.add_argument("--only", default="", help="presets, comma-separated (the wolf pairs by default)")
    ap.add_argument("--set", default="", help="overrides on top of every preset: fire_wave.cooldown=1 (one\n"
                    "set per --out: a resumed run doesn't know what the done battles were played with)")
    ap.add_argument("--medium", action="store_true", help="the four planners and MCTS 300 x 10, 1000 x 8, 3000 x 4")
    ap.add_argument("--quick", action="store_true", help="greedy, pacifist and MCTS 300 x 4: minutes")
    ap.add_argument("--rounds", type=int, default=30)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--report", action="store_true", help="only write the report from what is done")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    done_path = out / "battles.jsonl"
    rows = [json.loads(line) for line in done_path.read_text(encoding="utf-8").splitlines()] if done_path.exists() else []
    if not args.report:
        done = {(r["preset"], r["agent"], r["seed"]) for r in rows}
        presets = args.only.split(",") if args.only else list(PAIRS)     # any preset by name
        tasks = [(p, name, seed, args.rounds, str(out), args.set)  # cheap agents first
                 for name, n in (SMOKE if args.smoke else QUICK if args.quick else MEDIUM if args.medium else NIGHT) for seed in range(n) for p in presets
                 if (p, name, seed) not in done]
        print(f"{len(tasks)} battles to play, {len(done)} done", flush=True)
        with Pool(args.workers) as pool, done_path.open("a", encoding="utf-8") as f:
            for k, r in enumerate(pool.imap_unordered(battle, tasks), 1):
                rows.append(r)
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                print(f"[{k}/{len(tasks)}] {r['preset']} {r['agent']} s{r['seed']}: winner {r['winner']}, "
                      f"round {r['round']}, {r['seconds']}s", flush=True)
                (out / "report.md").write_text(report(rows, args.rounds), encoding="utf-8")
    (out / "report.md").write_text(report(rows, args.rounds), encoding="utf-8")
    print(out / "report.md")


if __name__ == "__main__":
    main()
