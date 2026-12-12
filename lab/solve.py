"""The exact answer for a small scene: the best score the heroes can get, and a line that gets it.

Enemies are deterministic scripts and nothing in the engine is random, so a scene is a puzzle for
one player, not a game: a search over the heroes' whole turns with the enemies' replies already
played. That makes small scenes solvable outright, and a solved scene is what every other player
(a planner, MCTS, a learned policy) is measured against: below the exact score the player is
weak, not the mechanic.

Depth-first with a table of positions already searched and cuts that keep the answer exact
(lab/score.py `bound`: nothing heals, so a position is worth at most a win with the heroes as
they are now): a turn that can't beat the best found so far, anywhere up the line, is dropped,
and a position stops being searched once a turn reaches its bound. A scene that still takes
more than `--limit` positions is reported as too big; its best known score is then whatever
the strongest player found.

    python -m lab.solve rogue_wolf rogue_wolf-backstab        # cached in runs/lab/<scene>/exact.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

from lab import scenes
from lab.engine import advance, legal, step
from lab.engine import core

replace = core.replace
from lab.score import bound, over, result, summary

RUNS = Path(__file__).resolve().parent.parent / "runs" / "lab"


class TooBig(Exception):
    pass


def turns(b):
    """Every distinct whole turn of the active unit: [(actions, the position after it)]. Unlike
    the game's planners' (tactics/agents.py `turns`) a cell ability is tried on every cell."""
    out, best_mp, me = {}, {}, b.active.id
    stack = [(b, ())]
    while stack:
        s, path = stack.pop()
        for a in legal(s):
            n, _ = step(s, a, check=False)
            if a[0] == "end" or n.active is None or n.active.id != me or n.round != s.round:
                out.setdefault((n.units, n.queue, n.round, n.winner), (path + (a,), n))
                continue
            k = (n.units, n.acted, n.slip)
            if best_mp.get(k, -1) >= n.mp:
                continue
            best_mp[k] = n.mp
            stack.append((n, path + (a,)))
    return list(out.values())


def _asks(b):
    """Whether any enemy has an ability that asks where a hero looks or whom it attends to (a
    blow from behind, a calm, a strike on the unwary)."""
    return any(a.requires in ("behind", "seen", "unseen")
               for u in b.units if u.side != 0 for a in u.spec.abilities)


def canon(b, asks):
    """A position without what can't matter from here on: the round (kept apart, see `solve`),
    and where a hero looks or whom it attends to when no enemy asks."""
    if asks:
        return b.units, b.queue
    return tuple(replace(u, facing=(0, 1), focus=None) if u.side == 0 and u.spec.script is None else u
                 for u in b.units), b.queue


def solve(scene, limit=200_000):
    """(score, [the heroes' turns, each a tuple of actions], positions searched).

    The table holds, per position and rounds left, what is known of its value: [at least, at
    most]. More rounds never hurt (harm done doesn't undo itself and a win stays a win), so what
    was found with fewer rounds left is a floor and with more a ceiling. `value(b, alpha)` is
    exact when it comes out above alpha; otherwise it only says "not above alpha", which is all
    the caller needs to drop the turn."""
    table, count, replies = {}, [0], {}
    asks = _asks(scene.battle)

    def options(b):
        """The positions the heroes' next turn can lead to, the enemies' replies played: one per
        position that differs in something that matters, each reply worked out once (the scripts
        don't look at the round, so the same position in a later round gets the same reply)."""
        out, seen = [], set()
        for path, n in turns(b):
            key = canon(n, asks)
            if key in seen:
                continue
            seen.add(key)
            hit = replies.get(key)
            if hit is None:
                after = advance(n, side=0)
                hit = (after, after.round - n.round)
                if len(replies) < 400_000:
                    replies[key] = hit
            out.append((path, replace(hit[0], round=n.round + hit[1])))
        return out

    def value(b, alpha):
        if over(scene, b):
            return result(scene, b)
        left = scene.rounds - b.round
        known = table.setdefault(canon(b, asks), {})
        lo = max((v[0] for r, v in known.items() if r <= left), default=-1.0)
        top = min(min((v[1] for r, v in known.items() if r >= left), default=1.0), bound(scene, b))
        if lo >= top:
            return lo
        if top <= alpha:
            return alpha
        count[0] += 1
        if count[0] > limit:
            raise TooBig(f"{scene.name}: more than {limit} positions")
        nexts = [n for _, n in options(b)]
        nexts.sort(key=lambda n: (bound(scene, n), result(scene, n)), reverse=True)
        best = alpha
        for n in nexts:
            if bound(scene, n) <= best:
                break                                    # sorted: none of the rest can do better
            v = value(n, best)
            if v > best:
                best = v
                if best >= top:
                    break
        if best > alpha:
            known[left] = (best, best)
            return best
        known[left] = (known.get(left, (-1.0, 1.0))[0], alpha)
        return alpha

    limit_before = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limit_before, 20000))
    try:
        start = advance(scene.battle, side=0)
        score = value(start, -1.0)
        line, b = [], start
        while not over(scene, b):                        # the table is warm: find a turn that keeps the score
            for path, n in options(b):
                if bound(scene, n) >= score - 1e-12 and value(n, score - 1e-9) >= score - 1e-12:
                    line.append(path)
                    b = n
                    break
            else:
                raise AssertionError(f"{scene.name}: no turn keeps the score {score}")
    finally:
        sys.setrecursionlimit(limit_before)
    return score, line, count[0]


def play(scene, line):
    """The position a line of turns ends in."""
    b = advance(scene.battle, side=0)
    for path in line:
        for a in path:
            b, _ = step(b, a)
        b = advance(b, side=0)
    return b


def _jsonable(line):
    return [[list(a) for a in path] for path in line]


def _actions(raw):
    return [tuple(tuple(tuple(x) if isinstance(x, list) else x for x in a) for a in path) for path in raw]


def cached(name, limit=200_000, fresh=False, wait=True):
    """The exact answer for a scene, from runs/lab/<scene>/exact.json if it was solved for this very
    starting position, else solved now and saved (wait=False: else None). None if the scene is
    too big."""
    scene = scenes.load(name)
    path = RUNS / name / "exact.json"
    stamp = repr(scene.battle) + f" rounds={scene.rounds}"
    if path.exists() and not fresh:
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("position") == stamp:
            return {**old, "line": _actions(old["line"])} if old.get("solved") else None
    if not wait:
        return None
    t = time.time()
    try:
        score, line, n = solve(scene, limit)
        out = {"solved": True, **summary(scene, play(scene, line)), "positions": n,
               "seconds": round(time.time() - t, 1), "line": _jsonable(line)}
    except TooBig:
        out = {"solved": False, "positions": limit, "seconds": round(time.time() - t, 1)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**out, "position": stamp}, ensure_ascii=False), encoding="utf-8")
    return {**out, "line": line} if out["solved"] else None


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scenes", nargs="+")
    p.add_argument("--limit", type=int, default=200_000, help="give up after this many positions")
    p.add_argument("--fresh", action="store_true", help="solve again even if cached")
    p.add_argument("--line", action="store_true", help="print the winning line")
    args = p.parse_args()
    for name in args.scenes:
        r = cached(name, args.limit, args.fresh)
        if r is None:
            print(f"{name}: too big (over {args.limit} positions)")
            continue
        print(f"{name}: score {r['score']}  win {r['win']}  rounds {r['rounds']}  standing {r['standing']}"
              f"  hp {r['hp']}  ({r['positions']} positions, {r['seconds']} s)")
        if args.line:
            for i, path in enumerate(r["line"], 1):
                print(f"  {i}. " + " ".join("/".join(map(str, a)) for a in path))


if __name__ == "__main__":
    main()
