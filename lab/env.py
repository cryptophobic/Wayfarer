"""A scene as a Gymnasium environment for a learning agent (MaskablePPO, lab/train.py).

One agent plays every unscripted hero, one engine action at a time (a step, a dash, an ability,
the end of the turn); the scripted units answer inside `step`. The reward is the battle's score
(lab/score.py), given once, when it ends: nothing along the way tells the agent how to play.

Actions are a fixed list made for the scene (`Actions`): the 8 steps, dash, end, and every
ability any hero has with every target it could ever have: an enemy by its id, the user itself,
or for a cell ability a cell relative to the user (and, for a delayed one, whose turn it waits
for). `action_masks()` marks the ones the engine allows right now, so the agent never has to
learn the rules, only what is worth doing.

The observation is a flat vector: a block per unit (in id order, zeros once it is gone) and a
few numbers about the turn. What a block holds is in `_unit`; positions are given both on the
board and relative to the unit whose turn it is, with the plain geometry the rules ask about
(is the active unit behind it, does it look at the active unit).
"""
import gymnasium as gym
import numpy as np

from lab.engine import STEPS, advance, core, legal, step
from lab.score import over, promise, result

UNIT = 38                                  # numbers per unit, without the per-unit one-hots
TURN = 5
STEP_CAP = 4000                            # engine actions per battle; never reached by the rules


class Actions:
    """The scene's action list and the two ways across: engine action <-> index."""

    def __init__(self, battle):
        heroes = [u for u in battle.units if u.side == 0 and u.spec.script is None]
        enemies = [u.id for u in battle.units if u.side != 0]
        keys = [("move", d) for d in STEPS] + [("dash",), ("end",)]
        self.abilities = {}
        for u in heroes:
            for a in u.spec.abilities:
                self.abilities.setdefault(a.name, a)
        for a in self.abilities.values():
            if a.target == "cell":
                r = a.range
                for dy in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        keys.append(("use", a.name, (dx, dy)))
                        if a.delay:
                            keys += [("use", a.name, (dx, dy), h.id) for h in heroes]
            elif a.target == "self":
                keys.append(("use", a.name, None))
            else:
                keys += [("use", a.name, e) for e in enemies]
        self.keys = keys
        self.index = {k: i for i, k in enumerate(keys)}

    def __len__(self):
        return len(self.keys)

    def key(self, b, action):
        """An engine action as it is named in the list."""
        if action[0] != "use":
            return action
        a, u = self.abilities[action[1]], b.active
        if a.target == "self":
            return ("use", a.name, None)
        if a.target == "cell":
            return ("use", a.name, (action[2][0] - u.pos[0], action[2][1] - u.pos[1])) + action[3:]
        return action

    def engine(self, b, i):
        """The engine action the list's i-th entry means in this position."""
        k = self.keys[i]
        if k[0] != "use":
            return k
        a, u = self.abilities[k[1]], b.active
        if a.target == "self":
            return ("use", a.name, u.id)
        if a.target == "cell":
            return ("use", a.name, (u.pos[0] + k[2][0], u.pos[1] + k[2][1])) + k[3:]
        return k

    def mask(self, b):
        m = np.zeros(len(self.keys), dtype=bool)
        for a in legal(b):
            m[self.index[self.key(b, a)]] = True
        return m


class BattleEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, scene, lesson=(), revisit=0.0, keep=20000, shape=0.0, gamma=0.995):
        """Training battles don't all have to begin at the scene's start; the score that counts
        always does (only a battle begun there is called a battle, see `step`).
        lesson: positions to begin from as well (half of the battles not begun from `revisit`):
        the positions of a battle somebody won, say, so that a long line is learned from its end
        backwards (lab/train.py --lesson).
        revisit: how often a battle begins at a position this environment has already been in
        (any of the last `keep` distinct ones, equally likely). A policy that has settled on one
        line keeps meeting only that line's positions; begun from everywhere it has ever been, it
        learns what those other positions are worth, and a better line shows itself from its end
        backwards.
        shape: > 0 pays the learner along the way for what the spells already cast promise
        (lab/score.py `promise`), x this: each step it gets gamma x the promise after - the
        promise before, so walking an enemy into a waiting wave pays at once and walking it out
        costs the same. Paid as a difference of a function of the position, this moves reward
        earlier without changing which line is best (potential-based shaping); the score reported
        in `info` is never shaped."""
        self.scene = scene
        self.revisit, self.keep = revisit, keep
        self.shape, self.gamma = shape, gamma
        self.seen, self.seen_keys = [], set()
        self.opening = []                                # what the enemies do before the first hero
        self.start = advance(scene.battle, side=0, actions=self.opening)
        self.lesson = list(lesson)
        self.actions = Actions(scene.battle)
        self.slots = len(scene.battle.units)
        self.action_space = gym.spaces.Discrete(len(self.actions))
        size = self.slots * (UNIT + 2 * self.slots) + TURN + len(STEPS)
        self.observation_space = gym.spaces.Box(-1.0, 1.0, (size,), np.float32)
        self.b = self.start
        self.steps = 0
        self.played = []
        self.whole = True

    # --- gymnasium --------------------------------------------------------------------------
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if self.seen and self.np_random.random() < self.revisit:
            self.b = self.seen[int(self.np_random.integers(len(self.seen)))]
        elif self.lesson and self.np_random.random() < 0.5:
            self.b = self.lesson[int(self.np_random.integers(len(self.lesson)))]
        else:
            self.b = self.start
        self.whole = self.b is self.start                # a battle of the scene itself
        self.steps, self.played = 0, list(self.opening) if self.whole else []
        return self._obs(), {}

    def step(self, i):
        action = self.actions.engine(self.b, int(i))
        before = promise(self.scene, self.b) if self.shape else 0.0
        self.played.append(action)
        self.b, _ = step(self.b, action)
        self.b = advance(self.b, side=0, actions=self.played)
        self.steps += 1
        done = over(self.scene, self.b)
        if self.revisit and not done:
            self._remember()
        cut = not done and self.steps >= STEP_CAP
        score = result(self.scene, self.b) if done or cut else 0.0
        reward = score
        if self.shape:
            after = 0.0 if done or cut else promise(self.scene, self.b)
            reward += self.shape * (self.gamma * after - before)
        info = {}
        if (done or cut) and self.whole:                 # a whole battle: its score and how it went
            info = {"score": score, "battle": list(self.played)}
        return self._obs(), reward, done, cut, info

    def _remember(self):
        b = self.b
        key = (b.units, b.queue, b.round, b.mp, b.acted, b.slip)
        if key in self.seen_keys:
            return
        if len(self.seen) >= self.keep:                  # full: a new one takes a random one's place
            i = int(self.np_random.integers(len(self.seen)))
            old = self.seen[i]
            self.seen_keys.discard((old.units, old.queue, old.round, old.mp, old.acted, old.slip))
            self.seen[i] = b
        else:
            self.seen.append(b)
        self.seen_keys.add(key)

    def action_masks(self):
        if over(self.scene, self.b):
            return np.ones(len(self.actions), dtype=bool)
        return self.actions.mask(self.b)

    # --- the observation ----------------------------------------------------------------------
    def _obs(self):
        b, n = self.b, self.slots
        out = np.zeros(self.observation_space.shape, np.float32)
        me = b.active
        if me is None:                                   # over: nothing to look at
            return out
        w, h = max(1, b.width - 1), max(1, b.height - 1)
        span = max(b.width, b.height)
        block = UNIT + 2 * n
        for u in b.units:
            o = u.id * block
            out[o:o + UNIT] = self._unit(b, u, me, w, h, span)
            if u.focus is not None:
                out[o + UNIT + u.focus] = 1.0
            if u.cast_after is not None:
                out[o + UNIT + n + u.cast_after] = 1.0
        t = n * block
        full = core.full_move(me)
        out[t:t + TURN] = (b.mp / (2 * full), float(b.acted), float(b.slip),
                           b.round / self.scene.rounds, 1.0)
        free = {d for d, cell, cost in core.ways(b, me.pos) if cost <= b.mp and core.free(b, cell)}
        out[t + TURN:] = [d in free for d in STEPS]
        return np.clip(out, -1.0, 1.0)

    @staticmethod
    def _unit(b, u, me, w, h, span):
        s = u.spec
        dx, dy = u.pos[0] - me.pos[0], u.pos[1] - me.pos[1]
        back, diagonals = core.rear(u)
        order = b.queue.index(u.id) if u.id in b.queue else -1
        cast = u.casting[1] if u.casting else None
        return (
            1.0,                                         # still in the battle
            float(u.id == me.id),
            float(u.side == 0),
            u.pos[0] / w, u.pos[1] / h,
            dx / span, dy / span, core.dist(u.pos, me.pos) / span,
            core.range_dist(b, me.pos, u.pos) / span,
            u.hp / s.hp, u.hp / 100,
            u.spirit / s.nerve if s.fear else 1.0, float(bool(s.fear)),
            u.facing[0], u.facing[1],
            float(me.pos == back), float(me.pos in diagonals), float(core.sees(u, me.pos)),
            float(order >= 0), (order + 1) / len(b.units),
            float(u.guarded), float(u.reaction),
            float(u.stance == "defense"), float(u.stance == "attack"),
            u.level / s.levels if s.stances else 0.0,
            float(u.trick), float(u.taunt_open), float(u.held), float(u.dazed),
            float(u.heard > 0), float(u.repents > 0), min(u.calmed, 3) / 3,
            float(u.struck), float(u.cooling > 0),
            float(cast is not None), float(u.cast_ready),      # a spell held: where it lands,
            (cast[0] - me.pos[0]) / span if cast else 0.0,     # from the active unit
            (cast[1] - me.pos[1]) / span if cast else 0.0,
        )
