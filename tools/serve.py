"""The battle as a service for other engines (Unity), while they are being built: the rules stay
here, in tactics/, and the engine only asks. One JSON object per line on stdin, one answer per
line on stdout (logs go to stderr), so the engine starts this as a child process, no ports.

    .venv/bin/python tools/serve.py

Requests carry an `id` the answer repeats; an answer is {"id", "ok": true, ...} or
{"id", "ok": false, "error"}. The documents are those of tools/export_battle.py (its STATE,
EVENT, action and step), so the engine plays a live battle with the code that plays a recorded one.

    {"cmd": "hello"}                       -> {"format": "wayfarer-serve", "version"}
    {"cmd": "start", "scenario", "seed",   -> {"battle": the export document with the steps
     "heroes": [unit], "enemies": [unit],      (a battle put together on the spot, from units.json
     "biome",                                   keys, instead of a scenario: the world's encounters;
     "board"}                                   biome goes to board.biome for the scenery)
                                               board (optional): a patch of the world's map to fight
                                               on, {"width", "height", "occupied": [{"x", "y"}],
                                               "heroes": {"x", "y"}, "enemies": {"x", "y"}}: the occupied
                                               cells are the board's blocked ones (no one walks through
                                               or onto them); everyone stands in the biggest connected
                                               patch of free cells, so the sides can always reach each
                                               other, each side on the cells nearest its point; and
                                               they stop shots and spells (rules.line_of_sight)
                                               played so far (the enemies' turns before a hero's),
                                               "legal": [action], "result"}
    {"cmd": "act", "action": action}       -> {"steps": [step], "legal", "result"}: the hero's
                                               action, then the enemies' turns up to the next hero's
    {"cmd": "path", "dirs": [dir]}         -> the same, a walk of several moves (from "reach")
    {"cmd": "auto"}                        -> the same, the active hero's whole turn chosen by the
                                               planner (game/battle.py's AI)
    {"cmd": "save", "path"}                -> {"path"}: the battle so far as a log (tactics/replay.py),
                                               to play back with python -m game.battle --replay

`result` is {"winner": -1 | side, "round"}; `legal` is empty once the battle is over. Every answer
with `legal` also has `reach`: the cells the active unit can walk to this turn, [{"x", "y", "path":
[dir], "risky"}] (risky: the way there draws an opportunity blow; a safe way is preferred, then the
one that leaves the most movement), so an engine marks them without knowing the rules. Heroes are
the units without a script (they wait for the engine); scripted units play themselves.
"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tactics import replay  # noqa: E402
from tactics.agents import Planner, ours, scripted_action  # noqa: E402
from tactics.config import build, load  # noqa: E402
import heapq  # noqa: E402

from tactics.core import legal, step  # noqa: E402
from tools.export_battle import action, header, record_step  # noqa: E402

FORMAT, VERSION = "wayfarer-serve", 1


def parse_action(d):
    """An action document (export_battle.action) back into the core's tuple."""
    kind = d["kind"]
    if kind == "move":
        return ("move", d["dir"])
    if kind == "use":
        target = (d["x"], d["y"]) if d.get("x", -1) >= 0 else d["target"]
        return ("use", d["ability"], target) + ((d["ally"],) if d.get("ally", -1) >= 0 else ())
    return (kind,)


def on_map(scenario, board):
    """A battle on a patch of the world's map: the occupied cells (a tree, a fence, water, a house
    on them) are the board's blocked ones. Everyone stands in the biggest connected patch of free
    cells (a walk joins them: steps across, and diagonals never cut a blocked corner), so neither
    side is shut off from the other; each side on the cells nearest its point (nearest first;
    ties by row, then column)."""
    w, h = board["width"], board["height"]
    occupied = {(c["x"], c["y"]) for c in board.get("occupied", [])}
    free = biggest_patch(w, h, occupied)
    for side in ("heroes", "enemies"):
        px, py = board[side]["x"], board[side]["y"]
        near = sorted(free, key=lambda c: ((c[0] - px) ** 2 + (c[1] - py) ** 2, c[1], c[0]))
        team = scenario[side]
        if len(near) < len(team):
            raise ValueError(f"board: no room for the {side}")
        for e, cell in zip(team, near):
            e["at"] = list(cell)
            free.remove(cell)
    scenario["board"] = {"width": w, "height": h, "blocked": sorted(map(list, occupied))}
    scenario["rules"] = {**scenario.get("rules", {}), "line_of_sight": True}   # trees and walls stop shots


def biggest_patch(w, h, occupied):
    """The largest set of free cells joined by steps across (row by row, the first found of equal ones)."""
    seen, best = set(), []
    for y in range(h):
        for x in range(w):
            if (x, y) in occupied or (x, y) in seen:
                continue
            patch, todo = [], [(x, y)]
            seen.add((x, y))
            while todo:
                c = todo.pop()
                patch.append(c)
                for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)):
                    if 0 <= n[0] < w and 0 <= n[1] < h and n not in occupied and n not in seen:
                        seen.add(n)
                        todo.append(n)
            if len(patch) > len(best):
                best = patch
    return sorted(best, key=lambda c: (c[1], c[0]))


class Session:
    """One battle: the core's state, its log, and the planner the heroes' "auto" asks."""

    def __init__(self, scenario, seed=0, heroes=(), enemies=(), board=None):
        self.cfg = load()
        if heroes and enemies:                       # an encounter: a scenario made for it
            scenario = "encounter: " + " + ".join(enemies)
            s = {"heroes": [{"unit": h} for h in heroes], "enemies": [{"unit": e} for e in enemies]}
            if board and board.get("width", 0) > 0:
                on_map(s, board)
            self.cfg.scenarios[scenario] = s
        self.key, self.seed = scenario, seed
        self.b = build(self.cfg, scenario, seed)
        self.ids = [u.id for u in self.b.units]
        self.actions = []
        self.planner = Planner(1, side=0)

    def play(self, a):
        self.actions.append(a)
        self.b, st = record_step(self.b, a, self.ids)
        return st

    def enemies(self):
        """The scripted units' actions until a hero is to move or the battle is over."""
        steps = []
        while self.b.winner is None and self.b.active is not None and not ours(self.b.active):
            a = scripted_action(self.b)
            self.planner.observe(self.b, a)
            steps.append(self.play(a))
        return steps

    def answer(self, steps):
        over = self.b.winner is not None or self.b.active is None
        return {"steps": steps, "legal": [] if over else [action(a) for a in legal(self.b)],
                "reach": [] if over else reach(self.b), "result": self.result()}

    def result(self):
        return {"winner": -1 if self.b.winner is None else self.b.winner, "round": self.b.round}


def reach(b):
    """Where the active unit can walk this turn, by the core's own moves: per cell the best way
    (no opportunity blow if it can be helped, then the most movement left)."""
    uid = b.active.id
    start = b.active.pos
    best = {start: None}
    heap = [(False, -b.mp, 0, b, ())]
    n_pushed = 0
    out = []
    while heap:
        risky, _, _, s, path = heapq.heappop(heap)
        pos = s.unit(uid).pos
        if pos != start:
            if pos in best:
                continue
            best[pos] = path
            out.append({"x": pos[0], "y": pos[1], "path": [a[1] for a in path], "risky": risky})
        for a in legal(s):
            if a[0] != "move":
                continue
            n, events = step(s, a, check=False)
            if n.winner is not None or n.active is None or n.active.id != uid:
                continue                                # a blow that ends the walk: not a place to go
            if n.unit(uid).pos in best:
                continue
            hit = risky or any(e[0] == "opportunity" for e in events)
            n_pushed += 1
            heapq.heappush(heap, (hit, -n.mp, n_pushed, n, path + (a,)))
    return out


def handle(session, req):
    cmd = req.get("cmd")
    if cmd == "hello":
        return session, {"format": FORMAT, "version": VERSION}
    if cmd == "start":
        s = Session(req.get("scenario", ""), req.get("seed", 0), req.get("heroes") or (), req.get("enemies") or (),
                    req.get("board"))
        doc = header(s.cfg, s.key, s.seed, s.b, "live")
        doc["board"]["biome"] = req.get("biome", "")
        out = s.answer(s.enemies())
        doc["steps"] = out.pop("steps")
        doc["result"] = out["result"]
        return s, {"battle": doc, **out}
    if session is None:
        raise ValueError("no battle: send start first")
    if cmd == "act":
        a = parse_action(req["action"])
        if a not in legal(session.b):
            raise ValueError(f"illegal action {a}")
        steps = [session.play(a)]
        return session, session.answer(steps + session.enemies())
    if cmd == "path":
        uid, steps = session.b.active.id, []
        for d in req["dirs"]:
            a = ("move", d)
            if session.b.active is None or session.b.active.id != uid or a not in legal(session.b):
                break                                   # the walk was cut short (a blow, or no way on)
            steps.append(session.play(a))
        return session, session.answer(steps + session.enemies())
    if cmd == "auto":
        steps = []
        if session.b.winner is None and session.b.active is not None:
            for a in session.planner.choose(session.b):
                steps.append(session.play(a))
        return session, session.answer(steps + session.enemies())
    if cmd == "save":
        head = replay.record(session.cfg, session.key, session.seed, source="serve")
        return session, {"path": str(replay.save(req["path"], head, session.actions, session.b))}
    raise ValueError(f"unknown cmd {cmd!r}")


def serve(lines, write):
    session = None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            session, out = handle(session, req)
            out = {"id": rid, "ok": True, **out}
        except Exception as e:  # noqa: BLE001 - every failure goes back to the engine, the server lives on
            traceback.print_exc(file=sys.stderr)
            out = {"id": rid, "ok": False, "error": f"{type(e).__name__}: {e}"}
        write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


def main():
    stdin = open(sys.stdin.fileno(), encoding="utf-8", closefd=False)
    stdout = open(sys.stdout.fileno(), "w", encoding="utf-8", closefd=False)
    sys.stdout = sys.stderr   # a stray print must not break the protocol

    def write(s):
        stdout.write(s + "\n")
        stdout.flush()

    print(f"[serve] {FORMAT} {VERSION} ready", file=sys.stderr, flush=True)
    serve(stdin, write)


if __name__ == "__main__":
    main()
