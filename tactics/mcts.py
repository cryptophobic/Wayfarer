"""Monte Carlo tree search for the unscripted side (RULES_HISTORY.md §5-6, stage 1).

Instead of scoring a position with hand-picked weights, imagine many continuations to the end of
the battle and prefer the turn after which the heroes win more often and lose less.

- Tree nodes are positions where an unscripted unit is to move; edges are whole turns (`turns`),
  with the scripted enemies' answers already played (`advance`). Enemies are deterministic
  scripts, so an edge always leads to the same position.
- Selection by UCT: the average result plus a bonus for children tried rarely. Many turns are
  possible (often 50-200), so a node only considers its best few by a quick look (`evaluate`
  right after the turn) at first and widens as it gets visits (progressive widening); the quick
  look only orders the candidates, it never scores a result. The enemies' answer is played only
  when a candidate becomes a child.
- The tree is kept between turns: the next decision is usually a node already in it.
- Rollouts: enemies play their own scripts; heroes play `tactician` (turn an enemy away from an
  ally, else hit the hardest, else walk), with a chance of a random action instead, until the
  battle ends or `horizon` rounds pass. With plain `brute` heroes the rollouts never challenge, so
  the search couldn't see what a challenge is worth.
- The result of a rollout is in [0, 1]: a win is worth 0.5 plus up to 0.3 for heroes still
  standing and 0.2 for their health; a loss or an unfinished battle is worth up to 0.3 for
  damage done to the enemies (so losing while fighting beats losing while running).
- The move is the most visited child of the root. Seeded, so a battle replays the same way.
- With `guesses` (script names) it doesn't know the enemies' scripts: each expansion and each
  rollout picks one guess at random for how the enemies behave. The tree is then only reused if
  the real enemies did what that branch assumed.
"""
import math
import random

from tactics.agents import advance, evaluate, turns
from tactics.core import legal, step
from tactics.script import SCRIPTS, tactician


class Node:
    __slots__ = ("b", "path", "children", "pending", "visits", "total")

    def __init__(self, b, path=()):
        self.b, self.path = b, path
        self.children, self.pending = [], None
        self.visits, self.total = 0, 0.0


class MCTS:
    def __init__(self, iterations=300, c=0.7, widen=2.0, horizon=20, explore=0.2, seed=0, side=0,
                 guesses=None):
        self.iterations, self.c, self.widen = iterations, c, widen
        self.horizon, self.explore, self.side = horizon, explore, side
        self.guesses = tuple(guesses) if guesses else None
        self.rng = random.Random(seed)

    def choose(self, b):
        root = self._reuse(b) or Node(b)
        self.start = b                                    # for the result: who stood at the start
        for _ in range(max(0, self.iterations - root.visits)):
            node, trail = root, [root]
            while True:                                   # select, expanding when there's room
                if node.b.winner is not None:
                    break
                child = self._expand(node)
                if child is not None:
                    trail.append(child)
                    node = child
                    break
                node = max(node.children, key=lambda ch: self._uct(node, ch))
                trail.append(node)
            value = self._rollout(node.b)
            for n in trail:
                n.visits += 1
                n.total += value
        best = max(root.children, key=lambda ch: (ch.visits, ch.total))
        self.tree = best
        return best.path

    def _reuse(self, b):
        old = getattr(self, "tree", None)
        if old is not None and old.b == b:
            old.path = ()
            return old
        return None

    def _uct(self, parent, ch):
        return ch.total / ch.visits + self.c * math.sqrt(math.log(parent.visits) / ch.visits)

    def _expand(self, node):
        if node.pending is None:
            options = turns(node.b)
            options.sort(key=lambda o: evaluate(o[1], self.side), reverse=True)
            node.pending = options
        room = 1 + int(self.widen * math.sqrt(node.visits))
        if node.pending and len(node.children) < room:
            path, nb = node.pending.pop(0)
            child = Node(advance(nb, guess=self._guess()), path)
            node.children.append(child)
            return child
        if not node.children:                             # nothing to try: a leaf
            return node
        return None

    def _guess(self):
        return self.rng.choice(self.guesses) if self.guesses else None

    def _rollout(self, b):
        stop = b.round + self.horizon
        rng = self.rng
        guess = self._guess()
        while b.winner is None and b.round < stop:
            u = b.active
            if u.spec.script is not None:
                a = SCRIPTS[guess or u.spec.script](b)
            elif rng.random() < self.explore:
                a = rng.choice(legal(b))
            else:
                a = tactician(b)
            b, _ = step(b, a, check=False)
        return self._result(b)

    def _result(self, b):
        heroes0 = [u for u in self.start.units if u.side == self.side]
        enemies0 = [u for u in self.start.units if u.side != self.side]
        foe_hp0 = sum(u.hp for u in enemies0)
        foe_hp = sum(u.hp for u in b.units if u.side != self.side)
        damage = (foe_hp0 - foe_hp) / foe_hp0 if foe_hp0 else 1.0
        if b.winner == self.side:
            alive = [u for u in b.units if u.side == self.side]
            hp = sum(u.hp for u in alive) / sum(u.hp for u in heroes0)
            return 0.5 + 0.3 * len(alive) / len(heroes0) + 0.2 * min(1.0, hp)
        return 0.3 * damage
