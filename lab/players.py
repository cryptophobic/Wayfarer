"""The players a scene is measured with, weakest to strongest; each plays the scene to the end.

    random      any allowed action (seeded): what the scene gives away for nothing
    brute       the game's `brute` script in the heroes' hands: hit the hardest you can reach,
                else walk up. No tactics at all: what lab/race.py forecasts
    drill       the rules the exact lines of plain units follow (lab/drill.py): strike one enemy
                together, never run up to someone you can't strike this turn, back off after a shot
    author      the hero played the way its author means it (lab/author.py): its own list of
                wishes, this turn and the enemies' replies looked at, nothing further
    greedy      the game's Planner(1): the best turn by eye, no looking ahead
    exploit     the game's Planner(2): two turns ahead, knowing the enemy scripts
    mctsN       the game's MCTS with N iterations a turn (seeded)
    ppo         the best battle a trained policy played (runs/lab/<scene>/ppo_seed*.json, lab/train.py)
    exact       the best there is (lab/solve.py), if the scene is small enough

`play(scene, player, seed)` returns the final position; `row(...)` the table row for it.
"""
import json
import random

from lab.engine import MCTS, Planner, advance, legal, script, step
from lab.score import over, summary
from lab.solve import RUNS, cached, play as play_line


def _random(scene, seed):
    rng, b = random.Random(seed), advance(scene.battle, side=0)
    while not over(scene, b):
        b, _ = step(b, rng.choice(legal(b)), check=False)
        b = advance(b, side=0)
    return b


def _agent(scene, agent):
    """As the game's `play_battle`, cut off by the scene's rounds."""
    b = advance(scene.battle, watch=agent, side=0)
    while not over(scene, b):
        for a in agent.choose(b):
            b, _ = step(b, a, check=False)
        b = advance(b, watch=agent, side=0)
    return b


class _Script:
    """A script as a hero's player: one action at a time."""
    side = 0

    def __init__(self, name):
        self.act = script.SCRIPTS[name]

    def observe(self, b, action):
        pass

    def choose(self, b):
        return [self.act(b)]


def _replay(scene, actions):
    """A recorded battle (every action, the enemies' too) played again by today's rules; None if
    the rules have moved on and it no longer fits."""
    b = scene.battle
    try:
        for a in actions:
            b, _ = step(b, tuple(tuple(x) if isinstance(x, list) else x for x in a))
    except ValueError:
        return None
    return b


def ppo_runs(scene, tag="ppo"):
    """[(seed file, final position, steps it took to find)] for every trained policy's best battle."""
    out = []
    for path in sorted((RUNS / scene.name).glob(f"{tag}_seed*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        b = _replay(scene, saved["actions"])
        if b is not None and over(scene, b):
            out.append((path.stem, b, saved["steps"]))
    return out


def play(scene, player, seed=0):
    if player == "random":
        return _random(scene, seed)
    if player == "brute":
        return _agent(scene, _Script("brute"))
    if player == "drill":
        from lab.drill import Drill
        return _agent(scene, Drill())
    if player == "author":
        from lab.author import Author
        return _agent(scene, Author())
    if player == "greedy":
        return _agent(scene, Planner(1))
    if player == "exploit":
        return _agent(scene, Planner(2))
    if player.startswith("mcts"):
        return _agent(scene, MCTS(int(player[4:]), seed=seed))
    if player == "exact":
        r = cached(scene.name, wait=False)
        return play_line(scene, r["line"]) if r else None
    raise ValueError(f"no player {player!r}")


def row(scene, player, seed=0):
    b = play(scene, player, seed)
    return None if b is None else summary(scene, b)
