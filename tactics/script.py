"""Scripted enemies: simple rules a player can watch and predict (design_notes.md §9).

The brute: attend to your focus (or the nearest enemy if it has none or it died); hit it if it's
in reach; otherwise walk the shortest path towards it, dashing if walking alone won't get there.
It ignores opportunity attacks (that's what makes holding it in place matter).
"""
from collections import deque

from tactics.core import DIRS, dist, free


def target_of(b, u):
    t = b.unit(u.focus) if u.focus is not None else None
    if t is None or t.side == u.side:
        enemies = [e for e in b.units if e.side != u.side]
        t = min(enemies, key=lambda e: (dist(u.pos, e.pos), e.id))
    return t


def distances(b, u, t, reach):
    """Steps from every cell to a cell within `reach` of t, walking around units and walls."""
    goals = [(x, y) for x in range(b.width) for y in range(b.height)
             if dist((x, y), t.pos) <= reach and ((x, y) == u.pos or free(b, (x, y)))]
    d = {g: 0 for g in goals}
    todo = deque(goals)
    while todo:
        c = todo.popleft()
        for dx, dy in DIRS.values():
            n = (c[0] + dx, c[1] + dy)
            if n not in d and (n == u.pos or free(b, n)):
                d[n] = d[c] + 1
                todo.append(n)
    return d


def brute(b):
    """The next action for the active scripted unit."""
    u = b.active
    t = target_of(b, u)
    if not b.acted:
        hits = [a for a in u.spec.attacks if dist(u.pos, t.pos) <= a.range and not a.backstab]
        if hits:
            return ("attack", max(hits, key=lambda a: a.damage).name, t.id)
    reach = max(a.range for a in u.spec.attacks)
    d = distances(b, u, t, reach)
    here = d.get(u.pos)
    if here and b.mp > 0:
        for name, (dx, dy) in DIRS.items():
            n = (u.pos[0] + dx, u.pos[1] + dy)
            if free(b, n) and d.get(n, 99) < here:
                return ("move", name)
    if here and b.mp == 0 and not b.acted and b.rules.dash:
        return ("dash",)
    return ("end",)
