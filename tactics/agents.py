"""Reference players for balance runs (design_notes.md §10): search, no training.

A decision is a whole activation (a "macro"): `macros(b)` lists every distinct way the unit
whose turn it is can finish its activation (activate + any sequence of moves and actions +
done, or wait, or pass), with the state each one leads to. Agents pick a macro:

- RandomAgent: any macro.
- GreedyAgent: the best macro by `evaluate` right after it (the other side's pending work
  that it finished has already resolved by then, so threats are priced in).
- SearchAgent: minimax over macros, `depth` macros deep, keeping the `width` best at each
  level after the first. Both sides use the same evaluation (zero-sum).

The battle is deterministic and fully visible, so agents see the whole state; there's no fog
inside an arena yet.
"""
import random

from .core import distance, legal, step

WIN = 1_000_000


# --- macros ---------------------------------------------------------------------------------
def _key(b):
    return (b.side, b.active, b.winner,
            tuple((u.cell, u.hp, u.poise, u.pending, u.done, u.spent, u.staggered, u.recover)
                  for u in b.units))


def macros(b, limit=4000):
    """[(actions, state)] for the unit whose turn it is, one entry per distinct outcome."""
    out, seen = [], set()
    for a in legal(b):
        nb, _ = step(b, a, check=False)
        if nb.active is None or nb.winner is not None:
            out.append(([a], nb))
            continue
        stack = [([a], nb)]
        while stack and len(seen) < limit:
            acts, s = stack.pop()
            for x in legal(s):
                ns, _ = step(s, x, check=False)
                k = _key(ns)
                if k in seen:
                    continue
                seen.add(k)
                if ns.active is None or ns.winner is not None:
                    out.append((acts + [x], ns))
                else:
                    stack.append((acts + [x], ns))
    return out


# --- evaluation -------------------------------------------------------------------------------
def _threat(b, u):
    """Damage u's pending action would deal to each side if it resolved now, and how close it is."""
    p = u.pending
    if p is None or p.kind == "move":
        return {}, 0.0
    a = u.spec.action(p.name)
    if p.kind == "attack":
        t = b.unit(p.target)
        victims = [t] if t.alive and distance(u.cell, t.cell) <= a.range else []
    else:
        victims = [t for t in b.units if t.alive and t.id != u.id and t.cell in p.cells]
    dmg = {}
    for t in victims:
        dmg[t.side] = dmg.get(t.side, 0) + min(a.dmg, t.hp)
    return dmg, 1 - p.left / a.work


def evaluate(b, me, aggression=1.0):
    """Score of the battle for side `me`. Everything but `aggression` is antisymmetric (the other
    side's score is minus it). Aggression is a policy parameter: a cost for *my* distance to the
    nearest enemy. Without it, approaching costs both sides equally, so nobody steps into reach
    (whoever does gets hit first) and the battle stalls."""
    if b.winner is not None:
        return WIN - b.phase if b.winner == me else -WIN + b.phase
    score = 0.0
    for side, sign in ((me, 1), (1 - me, -1)):
        team = [u for u in b.units if u.side == side]
        maxhp = sum(u.spec.hp for u in team)
        hp = sum(u.hp for u in team if u.alive)
        s = 100 * hp / maxhp + 30 * sum(u.alive for u in team)
        for u in team:                                   # lost Poise, staggered
            if u.alive:
                s -= 3 * (1 - u.poise / u.spec.poise) + 8 * u.staggered
        for o in b.units:                                # pending threats against this side
            if o.alive and o.side != side:
                dmg, urgency = _threat(b, o)
                s -= 100 * dmg.get(side, 0) / maxhp * (0.5 + 0.5 * urgency)
        score += sign * s
    enemies = [o for o in b.units if o.alive and o.side != me]
    for u in b.units:
        if u.alive and u.side == me:
            score -= aggression * min(distance(u.cell, o.cell) for o in enemies)
    return score


# --- agents -------------------------------------------------------------------------------------
class RandomAgent:
    def __init__(self, seed=0):
        self.rng = random.Random(seed)

    def choose(self, b):
        return self.rng.choice(macros(b))[0]


class GreedyAgent:
    def __init__(self, aggression=1.0):
        self.aggression = aggression

    def choose(self, b):
        me = b.side
        return max(macros(b), key=lambda m: evaluate(m[1], me, self.aggression))[0]


class SearchAgent:
    def __init__(self, depth=2, width=6, aggression=1.0):
        self.depth, self.width, self.aggression = depth, width, aggression

    def choose(self, b):
        me = b.side
        ms = macros(b)
        ms.sort(key=lambda m: evaluate(m[1], me, self.aggression), reverse=True)
        best, best_v = ms[0][0], -float("inf")
        for acts, s in ms[:self.width * 2]:
            v = self._value(s, me, self.depth - 1, best_v, float("inf"))
            if v > best_v:
                best, best_v = acts, v
        return best

    def _value(self, b, me, depth, alpha, beta):
        if depth == 0 or b.winner is not None:
            return evaluate(b, me, self.aggression)
        maximize = b.side == me
        ms = macros(b)
        ms.sort(key=lambda m: evaluate(m[1], me, self.aggression), reverse=maximize)
        v = -float("inf") if maximize else float("inf")
        for _, s in ms[:self.width]:
            x = self._value(s, me, depth - 1, alpha, beta)
            if maximize:
                v, alpha = max(v, x), max(alpha, x)
            else:
                v, beta = min(v, x), min(beta, x)
            if alpha >= beta:
                break
        return v


def play_battle(b, agents, max_phases=200):
    """Run a battle: agents = {side: agent}. Returns (final battle, events)."""
    log = []
    while b.winner is None and b.phase <= max_phases:
        for a in agents[b.side].choose(b):
            b, ev = step(b, a)
            log += ev
    return b, log
