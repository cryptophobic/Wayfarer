"""Players for balance runs and the battle screen. Units with a `script` are played by it
(tactics/script.py), so for the others a battle is a planning problem, not a two-player game: a
planner looks ahead over whole turns of its own side, with the scripts answering in between.

`turns(b)` lists every distinct whole turn of the active unit (DFS over its actions, keeping for
each intermediate state only the visit with the most movement left). `advance(b)` plays scripted
units until an unscripted unit's turn or the end. `Planner(depth, width)` picks the turn whose
outcome after `depth` own turns evaluates best, keeping the `width` best at each level.

Not knowing the enemy's script (RULES_HISTORY.md §6, stage 1): with `guesses` (script names, e.g.
script.GUESSES) the planner doesn't use the enemies' real scripts in its head. It looks at every
candidate turn under each guess (keeping the same guess down that line: one hypothesis of how
the enemy behaves) and scores it `blend` x the worst guess + (1 - blend) x the average. The real
enemies still play their own scripts. Without guesses it knows the scripts exactly, which lets
it exploit a particular script's holes.

Guesses narrow down from what the agent sees (RULES_HISTORY.md §10, `learn=True`): `play_battle`
shows the agent every action of a scripted unit (`observe`), and a `Belief` counts, per guess,
how often that script would have done something else. Only the guesses with the fewest misses
stay in play, so after the troll walks past the knight who challenged it, "it follows a
challenge" stops being believed. If the real script isn't among the guesses, the closest ones
stay. One belief for all enemies for now (a battle has one enemy kind).
"""
from tactics.core import dist, legal, step, strength
from tactics.script import SCRIPTS


FALLBACK = "brute"                        # how a planner imagines a foe that has no script


def scripted_action(b, guess=None):
    """The active scripted unit's action: by its own script, or by `guess` if given (a unit with
    no script, a human's or another agent's, is imagined as FALLBACK)."""
    return SCRIPTS[guess or b.active.spec.script or FALLBACK](b)


def ours(u, side=None):
    """Whether a planner for `side` chooses this unit's turns: unscripted and, if a side is
    given, on that side. The rest are played by their scripts (or imagined, see FALLBACK)."""
    return u.spec.script is None and (side is None or u.side == side)


def worth(b, a):
    """Planners aim a cell ability only at a cell an enemy stands on: every cell in range is legal,
    but trying them all would multiply the turns by ~80 (luring is left to the player for now)."""
    if a[0] != "use" or not isinstance(a[2], tuple):
        return True
    u = b.active
    return any(e.side != u.side and e.pos == a[2] for e in b.units)


def turns(b, limit=20000):
    out = {}
    best_mp = {}
    stack = [(b, ())]
    while stack and len(best_mp) < limit:
        s, path = stack.pop()
        for a in legal(s):
            if not worth(s, a):
                continue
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


def advance(b, log=None, guess=None, watch=None, side=None, actions=None):
    """Play scripted units until one of `ours` is to move; `watch` (an agent) sees each action;
    `actions` (a list) gets every action played, for a battle log (tactics/replay.py)."""
    while b.winner is None and not ours(b.active, side):
        a = scripted_action(b, guess)
        if watch is not None:
            watch.observe(b, a)
        if actions is not None:
            actions.append(a)
        b, ev = step(b, a, check=False)
        if log is not None:
            log.extend(ev)
    return b


def evaluate(b, side=0, aggression=1.0, mercy=0.0):
    """How good the position is for `side`. mercy: what each enemy killed (rather than broken)
    costs, for a player who wants to spare them; a win still outweighs any number of kills."""
    kills = mercy * sum(1 for s in b.dead if s != side)
    if b.winner is not None:
        return (10000 - 10 * b.round - kills) if b.winner == side else -10000
    score = -kills
    mine = [u for u in b.units if u.side == side]
    theirs = [u for u in b.units if u.side != side]
    due = pending(b)
    body = lambda units: sum(u.spec.hp for u in units) / len(units)   # what a blow is measured by
    for u in mine:
        score += 150 + 100 * max(0, u.hp - due.get(u.id, 0)) / u.spec.hp
        score += 300 * momentum(u) / body(theirs)
        score -= aggression * min(max(abs(u.pos[0] - e.pos[0]), abs(u.pos[1] - e.pos[1]))
                                  for e in theirs)
    for e in theirs:
        score -= 150 + 300 * max(0, standing(e) - due.get(e.id, 0)) / e.spec.hp
        score -= 100 * momentum(e) / body(mine)
    return score


ALL_GUESSES = ("brute", "steady", "finisher", "nearest", "weakest")   # every script a planner may guess


def endure(b, side=0, aggression=0.0, mercy=0.0):
    """The stall finder's view: staying on its feet is all that counts; a win still beats
    anything, harm done to the foe is a small tie-break. A player who plays like this and can't
    be beaten, but doesn't win either, has found a stall (tools/stalls.py)."""
    if b.winner is not None:
        return 10000 if b.winner == side else -10000
    due = pending(b)
    score = 0.0
    for u in b.units:
        if u.side == side:
            score += 1000 + 300 * max(0, u.hp - due.get(u.id, 0)) / u.spec.hp
        else:
            score -= 30 * max(0, standing(u) - due.get(u.id, 0)) / u.spec.hp
    return score


def momentum(u):
    """What the blow level of a unit with stances adds to its next blow: damage as good as dealt,
    so a planner keeps its level like it keeps its health (the shield needs no such count: what
    it saves shows in the health left after the enemies' answers)."""
    if not u.level:
        return 0.0
    blow = max((a.total for a in u.spec.abilities if a.plain_melee), default=0)
    return blow * u.spec.bonus * u.level


LANDS = 0.6                              # how likely a cast spell is counted to land


def pending(b):
    """Damage each unit can expect from spells already cast (they land at their caster's next
    turn on whoever is still in the area, unless the caster is hit), so a cast looks as good as
    about LANDS x a blow and the planner keeps it among its options."""
    due = {}
    for c in b.units:
        if c.casting:
            name, cell = c.casting
            a = c.spec.ability(name)
            for u in b.units:
                if dist(u.pos, cell) <= a.area:
                    due[u.id] = due.get(u.id, 0) + LANDS * strength(b, a) * a.hits
    return due


def standing(u):
    """How far a unit is from leaving the battle: its health, or its spirit if that is lower
    (a unit that can break is beaten by either)."""
    return min(u.hp, u.spirit) if u.spec.fear else u.hp


class Belief:
    """Which guessed scripts still explain what the enemies were seen doing."""

    def __init__(self, guesses):
        self.misses = dict.fromkeys(guesses, 0)

    def observe(self, b, action):
        for g in self.misses:
            if SCRIPTS[g](b) != action:
                self.misses[g] += 1

    def plausible(self):
        least = min(self.misses.values())
        return tuple(g for g, m in self.misses.items() if m == least)


class Planner:
    def __init__(self, depth=1, width=5, side=0, aggression=1.0, guesses=None, blend=0.5,
                 learn=True, mercy=0.0, value=None):
        self.depth, self.width, self.side, self.aggression = depth, width, side, aggression
        self.value = value or evaluate              # endure: the stall finder
        self.mercy = mercy
        self.blend = blend
        self.belief = Belief(guesses) if guesses else None
        self.learn = learn

    @property
    def guesses(self):
        """The enemy scripts this planner imagines: (None,) = the real ones."""
        if self.belief is None:
            return (None,)
        return self.belief.plausible() if self.learn else tuple(self.belief.misses)

    def observe(self, b, action):
        if self.belief is not None:
            self.belief.observe(b, action)

    def choose(self, b):
        """The actions of the best whole turn for the active unit."""
        options = turns(b)
        if self.depth > 1:                      # keep the search affordable: best few by eye first
            options.sort(key=lambda o: sum(self._eval(advance(o[1], guess=g, side=self.side)) for g in self.guesses),
                         reverse=True)
            options = options[:3 * self.width]
        return max(options, key=lambda o: self._score(o[1]))[0]

    def _score(self, n):
        values = [self._value(advance(n, guess=g, side=self.side), self.depth - 1, g) for g in self.guesses]
        return self.blend * min(values) + (1 - self.blend) * sum(values) / len(values)

    def _value(self, b, depth, guess):
        if depth == 0 or b.winner is not None:
            return self._eval(b)
        nexts = [advance(n, guess=guess, side=self.side) for _, n in turns(b)]
        nexts.sort(key=self._eval, reverse=True)
        return max(self._value(n, depth - 1, guess) for n in nexts[:self.width])

    def _eval(self, b):
        return self.value(b, self.side, self.aggression, self.mercy)


def play_battle(b, planner, max_rounds=40, actions=None):
    """Unscripted units by the planner, the rest by script. Returns (final battle, events);
    `actions` (a list) gets every action, for a battle log."""
    log = []
    b = advance(b, log, watch=planner, side=planner.side, actions=actions)
    while b.winner is None and b.round <= max_rounds:
        for a in planner.choose(b):
            if actions is not None:
                actions.append(a)
            b, ev = step(b, a, check=False)
            log.extend(ev)
        b = advance(b, log, watch=planner, side=planner.side, actions=actions)
    return b, log
