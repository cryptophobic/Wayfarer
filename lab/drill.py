"""The drill: a hero's player made of the few rules the exact lines of plain units follow.

Not a search: one look at the board, like a script. It stands for the exact answer where a scene
is too big to solve, and it is the zero a new ability is measured from: what a squad gets from
its numbers alone, played well.

- one aim for the squad, so the blows fall together and an enemy stops striking sooner: first
  an enemy this hero's blow fells now, then the one most of the squad can strike this turn, then
  the one with the least health left (a tie: the first listed);
- strike it if it can be struck this turn, from here or after the shortest walk (of equal
  walks, to the cell where the fewest enemies can strike back); if it can't be, strike any
  other that can;
- when no one can be struck this turn, or after a shot: stand where no enemy can walk up and
  strike on its next turn, and of such cells the one nearest to the aim, so the enemy spends
  its turn on the way and the next blow is the hero's (a dash there is fine: nothing is struck
  this turn anyway). If there is no such cell, an archer goes as far from the enemies as it
  can, a warrior stays where it is;
- never step away from a blade next to it: that costs a blow;
- a warrior with an archer in the squad is in no hurry: the archer's shots cost nothing, so the
  warrior doesn't walk into the enemies' reach for a blow of its own while it can stand out of
  it, except to fell an enemy and step back out. Once an enemy is next to it, it fights.
"""
from lab.engine import core, script
from lab.race import _far


class Drill:
    side = 0

    def observe(self, b, action):
        pass

    def choose(self, b):
        return [act(b)]


def act(b):
    u = b.active
    blows = [a for a in u.spec.abilities if a.damage]
    hit = max((a.total for a in blows), default=0)
    friends = [h for h in b.units if h.side == u.side]
    enemies = sorted((e for e in b.units if e.side != u.side),
                     key=lambda e: (e.hp > hit, -sum(_in_reach(b, h, e) for h in friends), e.hp, e.id))
    walk = lambda e, cell: _far(e.pos, cell, b.rules.diagonal)
    threat = lambda cell, but=None: any(walk(e, cell) <= 2 * e.spec.move for e in enemies if e is not but)
    targets = enemies
    if (not b.acted and blows and all(a.range == 1 for a in blows)
            and any(a.range > 1 and a.damage for h in friends for a in h.spec.abilities)
            and all(core.dist(u.pos, e.pos) > 1 for e in enemies)):
        # a friend strikes from afar, so time is on the squad's side: don't walk into the
        # enemies' blows for a blow of its own, unless it fells one and leaves no one in reach
        cost, _ = _reach(b, u, b.mp + (2 * u.spec.move if b.rules.dash else 0))
        if any(not threat(c) for c in cost):
            near, _ = _reach(b, u, b.mp)
            targets = [t for t in enemies if t.hp <= hit and any(
                core.dist(c, t.pos) == 1 and all(core.dist(c, e.pos) > 1 for e in enemies if e is not t)
                and any(not threat(q, t) and _step(c, q, b.rules.diagonal) <= b.mp - near[c] for q in cost)
                for c in near)]
    if not b.acted and blows:
        reach = max(a.range for a in blows)
        near, first = _reach(b, u, b.mp)
        blades = [e for e in enemies if core.dist(u.pos, e.pos) <= 1]
        if blades:                                           # next to a blade: only steps that stay next to it
            near = {c: k for c, k in near.items() if all(core.dist(c, e.pos) <= 1 for e in blades)}
        exposed = lambda c: sum(walk(e, c) <= 2 * e.spec.move for e in enemies)
        for t in targets:
            cells = [c for c in near if core.range_dist(b, c, t.pos) <= reach
                     and (c != u.pos or script._strongest_on(b, u, t))]
            if cells:                                        # the nearest; of those, the least exposed
                c = min(cells, key=lambda c: (near[c], exposed(c), c))
                if c == u.pos:
                    a = script._strongest_on(b, u, t)
                    return ("use", a.name, core.aim(a, t))
                return ("move", first[c][0])
    if any(core.dist(u.pos, e.pos) <= 1 for e in enemies):    # next to a blade: stay
        return ("end",)
    budget = b.mp + (2 * u.spec.move if not b.acted and b.rules.dash else 0)
    cost, first = _reach(b, u, budget)
    safe = [c for c in cost if not threat(c)]
    aim = enemies[0]
    if safe:
        goal = min(safe, key=lambda c: (walk(aim, c), cost[c], c))
    elif any(a.range > 1 for a in blows):
        goal = max(cost, key=lambda c: (min(walk(e, c) for e in enemies), -cost[c], c))
    else:
        goal = u.pos
    if goal == u.pos:
        return ("end",)
    name, price = first[goal]
    return ("move", name) if price <= b.mp else ("dash",)


def _reach(b, u, budget):
    """{cell: movement to get there} within the budget, and {cell: (first step, its cost)}."""
    cost, first, todo = {u.pos: 0}, {}, [u.pos]
    while todo:
        c = min(todo, key=cost.get)
        todo.remove(c)
        for name, n, price in core.ways(b, c):
            k = cost[c] + price
            if core.free(b, n) and k <= budget and k < cost.get(n, 1 << 30):
                cost[n] = k
                first[n] = first[c] if c != u.pos else (name, price)
                if n not in todo:
                    todo.append(n)
    return cost, first


def _in_reach(b, h, e):
    """Whether hero h could strike enemy e on a turn of its own from where it stands: a walk
    brings it within reach of its longest blow."""
    reach = max((a.range for a in h.spec.abilities if a.damage), default=0)
    if not reach:
        return False
    d = script.distances(b, h, e, reach).get(h.pos)
    return d is not None and d <= 2 * h.spec.move


def _step(a, c, diagonal):
    """The walk from cell a to cell c on an open field, in halves of a movement point."""
    dx, dy = abs(a[0] - c[0]), abs(a[1] - c[1])
    return 3 * min(dx, dy) + 2 * abs(dx - dy) if diagonal else 2 * (dx + dy)
