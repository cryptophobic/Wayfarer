"""A grid of scenes: one base scene with every combination of some changes, each one forecast
(lab/race.py), played by the simple players and solved exactly, all in one file.

    python -m lab.grid duels duel3,duel5,duel7 warrior.hp=4,6,8 raider.hp=4,6,8 raider.script=brute,steady

Rows go to runs/lab/grids/<name>.jsonl as they are done (a run that was cut short picks up where it
stopped), the summary to runs/lab/grids/<name>.md. Unlike lab/solve.py this keeps no folder per
scene: a grid is thousands of them.
"""
import argparse
import itertools
import json
import time
from multiprocessing import Pool

from lab import scenes
from lab.players import row
from lab.race import forecast, report
from lab.score import summary
from lab.solve import RUNS, TooBig, play, solve

GRIDS = RUNS / "grids"


def names(bases, axes):
    """Every scene name: each base with one value of each axis ("key=a,b,c")."""
    keys = [a.split("=")[0] for a in axes]
    values = [a.split("=")[1].split(",") for a in axes]
    return [base + "".join(f"+{k}={v}" for k, v in zip(keys, combo))
            for base in bases for combo in itertools.product(*values)]


def _one(job):
    name, limit = job
    scene = scenes.load(name)
    t = time.time()
    try:
        _, line, n = solve(scene, limit)
        exact = {**summary(scene, play(scene, line)), "positions": n,
                 "line": [[list(a) for a in turn] for turn in line]}
    except TooBig:
        exact = None
    try:
        floor, guess = forecast(scene, False), forecast(scene)
    except ValueError:                               # not a duel: the race has no forecast yet
        floor = guess = None
    return {"scene": name, "floor": floor, "forecast": guess, "brute": row(scene, "brute"),
            "greedy": row(scene, "greedy"), "drill": row(scene, "drill"), "exact": exact, "seconds": round(time.time() - t, 1)}


def run(name, scene_names, workers=4, limit=30_000):
    """Every row of the grid, the ones already in the file not played again."""
    GRIDS.mkdir(parents=True, exist_ok=True)
    path = GRIDS / f"{name}.jsonl"
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["scene"]] = r
    todo = [(n, limit) for n in scene_names if n not in done]
    with Pool(workers) as pool, open(path, "a", encoding="utf-8") as out:
        for i, r in enumerate(pool.imap_unordered(_one, todo), 1):
            done[r["scene"]] = r
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            out.flush()
            if i % 25 == 0 or i == len(todo):
                print(f"{i}/{len(todo)}", flush=True)
    return [done[n] for n in scene_names if n in done]


def rows(name):
    return [json.loads(line) for line in (GRIDS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("name")
    p.add_argument("bases", help="base scenes, comma separated")
    p.add_argument("axes", nargs="*", help="key=v1,v2,...")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--limit", type=int, default=30_000, help="positions before a scene counts as too big")
    args = p.parse_args()
    got = run(args.name, names(args.bases.split(","), args.axes), args.workers, args.limit)
    if all(r["forecast"] for r in got):
        text = report([(r["scene"], r.get("floor", r["forecast"]), r["forecast"], r["brute"], r["greedy"], r["exact"])
                       for r in got])
    else:
        text = "\n".join(["| scene | brute | greedy | exact |", "|---|---|---|---|"] + [
            f"| {r['scene']} | {r['brute']['score']:.3f} | {r['greedy']['score']:.3f} |"
            f" {r['exact']['score'] if r['exact'] else ''} |" for r in got])
    (GRIDS / f"{args.name}.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"too big to solve: {sum(r['exact'] is None for r in got)}/{len(got)}")


if __name__ == "__main__":
    main()
