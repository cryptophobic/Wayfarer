"""Scripted archetypes: simple rules a player can watch and predict (design_notes.md §9).

A unit's `script` names one of SCRIPTS; each takes the battle (with that unit active) and
returns its next action. Scripts are meant to be dumb on purpose for now: first find a battle
that feels good, then teach an enemy (RL) to behave like that depending on circumstances.

- brute: attend to your focus (or the nearest enemy if it has none); hit it with your strongest
  ability if it's in reach; otherwise walk the shortest path towards it, dashing if walking alone
  won't get there. It ignores opportunity attacks.
- guard: stay put; hit the strongest-hitting enemy in reach (for watchmen and turrets).
"""
from collections import deque

from tactics.core import DIRS, can_use, dist, free


def target_of(b, u):
    t = b.unit(u.focus) if u.focus is not None else None
    if t is None or t.side == u.side:
        t = min((e for e in b.units if e.side != u.side), key=lambda e: (dist(u.pos, e.pos), e.id))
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


def _strongest_on(b, u, t):
    usable = [a for a in u.spec.abilities if a.damage and can_use(b, u, a, t)]
    return max(usable, key=lambda a: a.damage) if usable else None


def brute(b):
    u = b.active
    t = target_of(b, u)
    if not b.acted:
        a = _strongest_on(b, u, t)
        if a:
            return ("use", a.name, t.id)
    reach = max((a.range for a in u.spec.abilities if a.damage), default=1)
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


def guard(b):
    u = b.active
    if not b.acted:
        options = [(a.damage, -e.id, a, e) for e in b.units if e.side != u.side
                   for a in [_strongest_on(b, u, e)] if a]
        if options:
            _, _, a, e = max(options, key=lambda o: o[:2])
            return ("use", a.name, e.id)
    return ("end",)


SCRIPTS = {"brute": brute, "guard": guard}
