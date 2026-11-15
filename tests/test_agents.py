"""Search agents for balance runs: macros are real activations, agents beat random play."""
from tactics.agents import GreedyAgent, RandomAgent, SearchAgent, evaluate, macros, play_battle
from tactics.core import new_battle, step
from tactics.units import SPECS


UNITS = [(SPECS["knight"], 0, (2, 4)), (SPECS["rogue"], 0, (2, 2)),
         (SPECS["wolf"], 1, (11, 4)), (SPECS["hero"], 1, (11, 6))]


def battle(first=0):
    return new_battle(UNITS, blocked={(7, 4), (7, 5)}, first=first)


def test_macros_replay_to_their_states_and_end_the_activation():
    b = battle()
    ms = macros(b)
    assert len(ms) > 10
    for acts, state in ms:
        s = b
        for a in acts:
            s, _ = step(s, a)                     # every action is legal when replayed
        assert s.active is None and s.units == state.units


def test_evaluation_is_antisymmetric_without_aggression():
    b = battle()
    for _, s in macros(b)[:20]:
        assert abs(evaluate(s, 0, 0) + evaluate(s, 1, 0)) < 1e-9


def test_agents_beat_random_play():
    for agent in (GreedyAgent(), SearchAgent(depth=2, width=3)):
        for first in (0, 1):
            f, _ = play_battle(battle(first), {0: agent, 1: RandomAgent(seed=first)})
            assert f.winner == 0
