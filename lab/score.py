"""What a finished battle is worth to the heroes: one number in [0, 1], the same for every player
the lab compares (the reward of the learning agent, the value the exact solver maximises, the
column in the tables). It is the game's own MCTS result (tactics/mcts.py `_result`):

    a win    0.5 + 0.3 x heroes still standing + 0.2 x their health left
    no win   0.3 x the harm done to the enemies (of their health or spirit, whichever is lower)

so any win beats any loss, a clean win is 1.0, and losing while fighting beats losing while
running. A battle that is still going when the scene's rounds are over counts as no win.
"""
from lab.engine import core, standing


EPS = 1e-3                               # scores closer than this are the same score (a table rounds)


def over(scene, b):
    return b.winner is not None or b.round > scene.rounds


def result(scene, b):
    start = scene.battle
    heroes0 = [u for u in start.units if u.side == 0]
    if b.winner == 0:
        alive = [u for u in b.units if u.side == 0]
        hp = sum(u.hp for u in alive) / sum(u.hp for u in heroes0)
        return 0.5 + 0.3 * len(alive) / len(heroes0) + 0.2 * min(1.0, hp)
    foe0 = sum(standing(u) for u in start.units if u.side != 0)
    foe = sum(standing(u) for u in b.units if u.side != 0)
    return 0.3 * (foe0 - foe) / foe0 if foe0 else 0.0


def bound(scene, b):
    """The most the heroes can still get from here: nothing heals and nobody comes back, so a win
    with everyone who stands now at the health they have now."""
    heroes0 = [u for u in scene.battle.units if u.side == 0]
    alive = [u for u in b.units if u.side == 0]
    if not alive or (b.winner is not None and b.winner != 0):
        return 0.3
    hp = sum(u.hp for u in alive) / sum(u.hp for u in heroes0)
    return 0.5 + 0.3 * len(alive) / len(heroes0) + 0.2 * min(1.0, hp)


def summary(scene, b):
    """The row of a table: the score and what it is made of."""
    heroes0 = [u for u in scene.battle.units if u.side == 0]
    alive = [u for u in b.units if u.side == 0]
    return {"score": round(result(scene, b), 4), "win": b.winner == 0, "rounds": min(b.round, scene.rounds),
            "standing": f"{len(alive)}/{len(heroes0)}",
            "hp": f"{sum(u.hp for u in alive)}/{sum(u.hp for u in heroes0)}"}


def promise(scene, b):
    """What the spells already cast would do if they landed now, on the scale of the score: for
    every spell held, the harm to each enemy in its area (as `result` counts harm: of the enemies'
    health or spirit at the start) minus the same for heroes in it (of the heroes' health). A wave
    over an empty cell promises nothing; it starts to once someone walks in. Used only to shape a
    learner's reward (lab/env.py `shape`), never as a score."""
    start = scene.battle
    foe0 = sum(standing(u) for u in start.units if u.side != 0)
    hero0 = sum(u.hp for u in start.units if u.side == 0)
    total = 0.0
    for c in b.units:
        if not c.casting:
            continue
        name, cell = c.casting
        a = c.spec.ability(name)
        blow = core.strength(b, a) * a.hits
        for u in b.units:
            if core.dist(u.pos, cell) <= a.area:
                if u.side != 0:
                    total += min(blow, standing(u)) / foe0
                else:
                    total -= min(blow, u.hp) / hero0
    return 0.3 * total
