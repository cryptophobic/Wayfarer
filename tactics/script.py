"""Scripted archetypes: simple rules a player can watch and predict (design_notes.md §9).

A unit's `script` names one of SCRIPTS; each takes the battle (with that unit active) and
returns its next action. Scripts are meant to be dumb on purpose for now: first find a battle
that feels good, then teach an enemy (RL) to behave like that depending on circumstances.

- brute: attend to your focus (or the nearest enemy if it has none); hit it with your strongest
  ability if it's in reach; otherwise walk the shortest path towards it, dashing if walking alone
  won't get there. It ignores opportunity attacks.
- nearest: like the brute, but always goes for the nearest enemy, whoever it looks at.
- weakest: hit the weakest enemy in reach, else go for the weakest overall (finishes the wounded).
- finisher: hit the weakest enemy in reach, else go after whom it attends to; but if that one
  can't be reached and struck this turn while someone else can, go for the weakest of those
  instead (it doesn't chase what it can't catch: a slipping rogue doesn't lead it away from the
  knight; RULES_HISTORY.md finding 22).
- steady: the brute that never dashes, so it arrives ready to swing.
- guard: stay put; hit the strongest-hitting enemy in reach (for watchmen and turrets).
- tactician: a hero's rule of thumb, built on effects rather than names (MCTS rollouts use it):
  if an enemy is looking at an ally and you can turn it to yourself, do; else hit the hardest you
  can reach (a blow from behind first, being the strongest), counting calm as a blow of calm x
  the target's fear; else walk like the brute.
"""

import heapq

from tactics.core import aim, can_use, dist, free, heeds, range_dist, ways


def target_of(b, u):
    t = b.unit(u.focus) if u.focus is not None else None
    if t is None or t.side == u.side:
        t = min((e for e in b.units if e.side != u.side), key=lambda e: (dist(u.pos, e.pos), e.id))
    return t


def distances(b, u, t, reach):
    """Movement (in halves, like b.mp) from every cell to a cell within `reach` of t, walking
    around units and walls. Steps are symmetric, so this is searched from the goals outwards."""
    taken = {x.pos for x in b.units if x.id != u.id}
    w, h = b.width, b.height
    tx, ty = t.pos
    goals = [(x, y) for x in range(max(0, tx - reach), min(w, tx + reach + 1))
             for y in range(max(0, ty - reach), min(h, ty + reach + 1))
             if (x, y) not in taken and (x, y) not in b.blocked and range_dist(b, (x, y), t.pos) <= reach]
    d = dict.fromkeys(goals, 0)
    todo = [(0, c) for c in goals]
    while todo:
        k, c = heapq.heappop(todo)
        if k > d[c]:
            continue
        for _, n, cost in ways(b, c):
            if n not in taken and k + cost < d.get(n, 1 << 30):
                d[n] = k + cost
                heapq.heappush(todo, (k + cost, n))
    return d


def _strongest_on(b, u, t):
    usable = [a for a in u.spec.abilities if a.damage and can_use(b, u, a, t)]
    return max(usable, key=lambda a: a.total) if usable else None


def _chase(b, u, t, dash=True):
    """Hit t with the strongest ability in reach, else step towards it (dash if allowed and
    walking alone won't get there)."""
    if not b.acted:
        a = _strongest_on(b, u, t)
        if a:
            return ("use", a.name, aim(a, t))
    reach = max((a.range for a in u.spec.abilities if a.damage), default=1)
    d = distances(b, u, t, reach)
    here = d.get(u.pos)
    if here:
        closer = [(d[n] + cost, cost, k, name) for k, (name, n, cost) in enumerate(ways(b, u.pos))
                  if free(b, n) and d.get(n, 1 << 30) < here]
        steps = [c for c in closer if c[1] <= b.mp]
        if steps:                              # along a shortest way; on a tie straight, then
            return ("move", min(steps)[3])     # up, down, left, right
        if closer and not b.acted and b.rules.dash and dash:
            return ("dash",)
    return ("end",)


def brute(b):
    u = b.active
    return _chase(b, u, target_of(b, u))


def nearest(b):
    u = b.active
    t = min((e for e in b.units if e.side != u.side), key=lambda e: (dist(u.pos, e.pos), e.id))
    return _chase(b, u, t)


def weakest(b):
    """Finish the wounded: the weakest enemy in reach, else go for the weakest overall."""
    u = b.active
    enemies = [e for e in b.units if e.side != u.side]
    if not b.acted:
        hits = [(e.hp, e.id, a, e) for e in enemies for a in [_strongest_on(b, u, e)] if a]
        if hits:
            _, _, a, e = min(hits, key=lambda o: o[:2])
            return ("use", a.name, aim(a, e))
    return _chase(b, u, min(enemies, key=lambda e: (e.hp, e.id)))


def reachable(b, u, t):
    """Whether u can walk (without a dash) into reach of t this turn."""
    reach = max((a.range for a in u.spec.abilities if a.damage), default=1)
    here = distances(b, u, t, reach).get(u.pos)
    return here is not None and here <= b.mp


def finisher(b):
    """Hit the weakest enemy in reach (finish the wounded), else go after whom it attends to,
    unless that one is out of reach this turn and someone else isn't."""
    u = b.active
    if not b.acted:
        hits = [(e.hp, e.id, a, e) for e in b.units if e.side != u.side
                for a in [_strongest_on(b, u, e)] if a]
        if hits:
            _, _, a, e = min(hits, key=lambda o: o[:2])
            return ("use", a.name, aim(a, e))
    t = target_of(b, u)
    if not b.acted and not reachable(b, u, t):
        near = [e for e in b.units if e.side != u.side and e.id != t.id and reachable(b, u, e)]
        if near:
            t = min(near, key=lambda e: (e.hp, e.id))
    return _chase(b, u, t)


def steady(b):
    """The brute that never dashes: it arrives ready to swing."""
    u = b.active
    return _chase(b, u, target_of(b, u), dash=False)


def guard(b):
    u = b.active
    if not b.acted:
        options = [(a.total, -e.id, a, e) for e in b.units if e.side != u.side
                   for a in [_strongest_on(b, u, e)] if a]
        if options:
            _, _, a, e = max(options, key=lambda o: o[:2])
            return ("use", a.name, aim(a, e))
    return ("end",)


def tactician(b):
    u = b.active
    if not b.acted:
        for a in u.spec.abilities:
            if a.turns and not a.damage:
                for e in b.units:
                    if (e.side != u.side and e.focus not in (None, u.id) and b.unit(e.focus)
                            and b.unit(e.focus).side == u.side and can_use(b, u, a, e)):
                        return ("use", a.name, aim(a, e))
            if a.taunt and any(e.side != u.side and dist(e.pos, u.pos) <= a.taunt
                               and e.focus not in (None, u.id) and b.unit(e.focus)
                               and b.unit(e.focus).side == u.side and heeds(e) for e in b.units):
                return ("use", a.name, u.id)
        options = [(a.total, -e.id, a, e) for e in b.units if e.side != u.side
                   for a in [_strongest_on(b, u, e)] if a]
        options += [(a.calm * e.spec.fear, -e.id, a, e) for e in b.units if e.side != u.side
                    for a in u.spec.abilities if a.calm and e.spec.fear and can_use(b, u, a, e)]
        if options:
            _, _, a, e = max(options, key=lambda o: o[:2])
            return ("use", a.name, aim(a, e))
    return brute(b)


SCRIPTS = {"brute": brute, "nearest": nearest, "weakest": weakest, "finisher": finisher,
           "steady": steady, "guard": guard, "tactician": tactician}

# What a hero who doesn't know an enemy's script may expect it to do (agents.Planner, mcts.MCTS).
# Only behaviours that agree with what the player sees: the arrow of attention, and that an enemy
# turns to whoever challenges it (RULES_HISTORY.md, finding 11). `nearest` and `weakest` ignore
# attention, so they stay enemy candidates but not guesses.
GUESSES = ("brute", "finisher", "steady")
