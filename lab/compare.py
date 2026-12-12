"""The table: every player on every scene, next to the exact answer.

    python -m lab.compare rogue_wolf rogue_wolf-backstab knight_wolf
    python -m lab.compare --all --mcts 300,3000 --seeds 5 --out runs/lab/report.md

Per scene: the exact score (if solved), then each player's score (mean and range over its seeds),
how often it won, and how far it is from exact. A player below exact is a weak player; the
scene's worth is the exact line. Then, for scenes named with changes (rogue_wolf-backstab), what
each switched-off ability was worth: the base scene's score minus the changed one's, by the
exact answer and by each player, which shows who can see the mechanic at all.
"""
import argparse
import re
from multiprocessing import Pool
from statistics import mean

from lab import scenes
from lab.players import ppo_runs, row
from lab.score import EPS, summary
from lab.solve import cached


def _job(job):
    name, player, seed = job
    return job, row(scenes.load(name), player, seed)


def measure(names, players, seeds, workers=8, solve=True):
    """{scene: {player: [rows]}}; 'exact' and 'ppo' come from runs/lab/, the rest are played now."""
    jobs = [(n, p, s) for n in names for p in players
            for s in range(seeds if p == "random" or p.startswith("mcts") else 1)]
    out = {n: {} for n in names}
    with Pool(workers) as pool:
        for (n, p, _), r in pool.imap_unordered(_job, jobs):
            out[n].setdefault(p, []).append(r)
    for n in names:
        scene = scenes.load(n)
        runs = ppo_runs(scene)
        if runs:
            out[n]["ppo"] = [{**summary(scene, b), "steps": steps} for _, b, steps in runs]
        e = cached(n, wait=solve)
        out[n]["exact"] = [e] if e else []
    return out


def _cell(rows):
    s = [r["score"] for r in rows]
    spread = f" ({min(s):.3f}..{max(s):.3f})" if max(s) - min(s) > 1e-9 else ""
    return f"{mean(s):.3f}{spread}"


def report(data, order):
    lines = ["| scene | player | runs | score | wins | rounds | below exact |", "|---|---|---|---|---|---|---|"]
    for n, by in data.items():
        exact = by["exact"][0]["score"] if by.get("exact") else None
        for p in order + ["ppo", "exact"]:
            rows = by.get(p)
            if not rows:
                continue
            best = max(r["score"] for r in rows)
            gap = "" if exact is None or p == "exact" else f"{exact - best:.3f}" if exact - best > EPS else "0"
            lines.append(f"| {n} | {p} | {len(rows)} | {_cell(rows)} | {sum(r['win'] for r in rows)}/{len(rows)}"
                         f" | {mean(r['rounds'] for r in rows):.1f} | {gap} |")
    worth = []
    for n, by in data.items():
        base = re.split(r"[-+]", n)[0]
        if n == base or base not in data:
            continue
        cells = []
        for p in ["exact"] + order + ["ppo"]:
            a, c = data[base].get(p), by.get(p)
            cells.append(f"{max(r['score'] for r in a) - max(r['score'] for r in c):+.3f}" if a and c else "")
        worth.append(f"| {base} | {n[len(base):]} | " + " | ".join(cells) + " |")
    if worth:
        head = ["exact"] + order + ["ppo"]
        lines += ["", "What the change costs (base score minus changed score, each player's best run):", "",
                  "| scene | change | " + " | ".join(head) + " |", "|---|---|" + "---|" * len(head)] + worth
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scenes", nargs="*")
    p.add_argument("--all", action="store_true", help="every scene in lab/scenes.json")
    p.add_argument("--mcts", default="300,3000", help="iterations a turn, comma-separated; '' for none")
    p.add_argument("--seeds", type=int, default=3, help="battles per seeded player")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--no-solve", action="store_true", help="don't solve scenes that aren't solved yet")
    p.add_argument("--out", help="also write the table here")
    args = p.parse_args()
    names = list(args.scenes) + (scenes.names() if args.all else [])
    order = ["random", "greedy", "exploit"] + [f"mcts{n}" for n in filter(None, args.mcts.split(","))]
    text = report(measure(names, order, args.seeds, args.workers, not args.no_solve), order)
    print(text)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text + "\n")


if __name__ == "__main__":
    main()
