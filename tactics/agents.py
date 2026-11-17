"""Players for balance runs and the battle screen. Units with a `script` are played by it
(tactics/script.py), so for the others a battle is a planning problem, not a two-player game: a
planner looks ahead over whole turns of its own side, with the scripts answering in between.

`turns(b)` lists every distinct whole turn of the active unit (DFS over its actions, keeping for
each intermediate state only the visit with the most movement left). `advance(b)` plays scripted
units until an unscripted unit's turn or the end. `Planner(depth, width)` picks the turn whose
outcome after `depth` own turns evaluates best, keeping the `width` best at each level.
"""
from tactics.core import legal, step
from tactics.script import SCRIPTS


def scripted_action(b):
    return SCRIPTS[b.active.spec.script](b)


def turns(b, limit=20000):
    out = {}
    best_mp = {}
    stack = [(b, ())]
    while stack and len(best_mp) < limit:
        s, path = stack.pop()
        for a in legal(s):
            n, _ = step(s, a, check=False)
            if a[0] == "end" or n.active is None or n.active.id != s.active.id:
                out.setdefault(_key(n), (path + (a,), n))
                continue
            k = (n.units, n.acted)
            if best_mp.get(k, -1) >= n.mp:
                continue
            best_mp[k] = n.mp
            stack.append((n, path + (a,)))
    return list(out.values())


def _key(b):
    return (b.units, b.queue, b.round, b.winner)


def advance(b, log=None):
    while b.winner is None and b.active.spec.script is not None:
        b, ev = step(b, scripted_action(b), check=False)
        if log is not None:
            log.extend(ev)
    return b


def evaluate(b, side=0, aggression=1.0):
    if b.winner is not None:
        return (10000 - 10 * b.round) if b.winner == side else -10000
    score = 0.0
    mine = [u for u in b.units if u.side == side]
    theirs = [u for u in b.units if u.side != side]
    for u in mine:
        score += 150 + 100 * u.hp / u.spec.hp
        score -= aggression * min(max(abs(u.pos[0] - e.pos[0]), abs(u.pos[1] - e.pos[1]))
                                  for e in theirs)
    for e in theirs:
        score -= 150 + 300 * e.hp / e.spec.hp
    return score


class Planner:
    def __init__(self, depth=1, width=5, side=0, aggression=1.0):
        self.depth, self.width, self.side, self.aggression = depth, width, side, aggression

    def choose(self, b):
        """The actions of the best whole turn for the active unit."""
        options = [(p, advance(n)) for p, n in turns(b)]
        if self.depth > 1:                      # keep the search affordable: best few by eye first
            options.sort(key=lambda o: evaluate(o[1], self.side, self.aggression), reverse=True)
            options = options[:3 * self.width]
        return max(options, key=lambda o: self._value(o[1], self.depth - 1))[0]

    def _value(self, b, depth):
        if depth == 0 or b.winner is not None:
            return evaluate(b, self.side, self.aggression)
        nexts = [advance(n) for _, n in turns(b)]
        nexts.sort(key=lambda n: evaluate(n, self.side, self.aggression), reverse=True)
        return max(self._value(n, depth - 1) for n in nexts[:self.width])


def play_battle(b, planner, max_rounds=40):
    """Unscripted units by the planner, the rest by script. Returns (final battle, events)."""
    log = []
    b = advance(b, log)
    while b.winner is None and b.round <= max_rounds:
        for a in planner.choose(b):
            b, ev = step(b, a, check=False)
            log.extend(ev)
        b = advance(b, log)
    return b, log
