"""The skirmish core: queue, movement and action, opportunity attacks, attention, guard."""
import random

from tactics.agents import Planner, play_battle, turns
from tactics.core import Attack, Rules, UnitSpec, legal, new_battle, step
from tactics.scenarios import placement
from tactics.script import brute
from tactics.units import KNIGHT, ROGUE, TROLL


def battle(*placements, rules=Rules(), focus=None, blocked=()):
    return new_battle(list(placements), rules=rules, focus=focus, blocked=blocked)


def test_queue_goes_by_initiative_and_ties_favour_heroes():
    slow = UnitSpec("slow", 10, 3, 8, (Attack("hit", 1),))
    b = battle((KNIGHT, 0, (0, 0)), (ROGUE, 0, (0, 2)), (TROLL, 1, (9, 0)), (slow, 1, (9, 2)))
    assert [b.unit(i).spec.kind for i in b.queue] == ["rogue", "knight", "troll", "slow"]
    tie = UnitSpec("tie", 10, 3, 10, (Attack("hit", 1),))
    b = battle((tie, 1, (9, 0)), (KNIGHT, 0, (0, 0)))
    assert b.active.side == 0


def test_movement_points_and_one_action_and_dash():
    b = battle((ROGUE, 0, (0, 0)), (TROLL, 1, (14, 8)))
    for _ in range(5):
        b, _ = step(b, ("move", "right"))
    assert b.mp == 0 and not any(a[0] == "move" for a in legal(b))
    b, _ = step(b, ("dash",))
    assert b.mp == 5 and b.acted and ("dash",) not in legal(b)
    assert not any(a[0] == "attack" for a in legal(b))


def test_round_ends_after_everyone_has_gone():
    b = battle((KNIGHT, 0, (0, 0)), (TROLL, 1, (14, 8)))
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "troll" and b.round == 1
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "knight" and b.round == 2


def test_leaving_reach_draws_an_opportunity_attack_once_per_round():
    b = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)))
    b, ev = step(b, ("move", "left"))
    assert ("opportunity", 1, "club", 0, 22) in ev
    assert b.unit(1).reaction is False
    b, ev = step(b, ("move", "right"))                     # back in reach, then out again
    b, ev = step(b, ("move", "up"))
    b, ev = step(b, ("move", "up"))
    assert not any(e[0] == "opportunity" for e in ev)
    off = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)), rules=Rules(opportunity=False))
    _, ev = step(off, ("move", "left"))
    assert not any(e[0] == "opportunity" for e in ev)


def test_moving_inside_reach_is_free():
    b = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)))
    _, ev = step(b, ("move", "up"))                        # (5, 4) still touches (6, 5)
    assert not any(e[0] == "opportunity" for e in ev)


def test_backstab_needs_the_target_looking_elsewhere_and_turns_it():
    b = battle((ROGUE, 0, (5, 5)), (KNIGHT, 0, (7, 5)), (TROLL, 1, (6, 5)), focus={2: 1})
    assert ("attack", "backstab", 2) in legal(b)
    b, ev = step(b, ("attack", "backstab", 2))
    assert ("turned", 2, 0) in ev and b.unit(2).focus == 0 and b.unit(2).hp == 160 - 32
    looking = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)), focus={1: 0})
    assert ("attack", "backstab", 1) not in legal(looking)
    anyway = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)), focus={1: 0}, rules=Rules(backstab="any"))
    assert ("attack", "backstab", 1) in legal(anyway)


def test_challenge_turns_the_target_and_halves_damage_until_the_knights_next_turn():
    b = battle((KNIGHT, 0, (5, 5)), (TROLL, 1, (8, 5)), focus={1: None})
    b, ev = step(b, ("challenge", 1))
    assert b.unit(1).focus == 0 and b.unit(0).guarded
    b, _ = step(b, ("end",))
    b, _ = step(b, ("move", "left"))
    b, _ = step(b, ("move", "left"))
    b, ev = step(b, ("attack", "club", 0))
    assert ("hit", 1, "club", 0, 11) in ev
    b, _ = step(b, ("end",))
    assert not b.unit(0).guarded                           # wears off at its own turn
    far = battle((KNIGHT, 0, (0, 0)), (TROLL, 1, (8, 5)))
    assert not any(a[0] == "challenge" for a in legal(far))
    defend = battle((KNIGHT, 0, (0, 0)), (TROLL, 1, (8, 5)), rules=Rules(guard="defend"))
    assert ("defend",) in legal(defend)


def test_death_ends_the_battle_and_clears_attention():
    weak = UnitSpec("weak", 5, 3, 1, (Attack("hit", 1),))
    b = battle((KNIGHT, 0, (5, 5)), (weak, 1, (6, 5)), (TROLL, 1, (12, 5)), focus={2: 0})
    b, ev = step(b, ("attack", "sword", 1))
    assert ("died", 1) in ev and b.winner is None and 1 not in b.queue
    b = battle((KNIGHT, 0, (5, 5)), (weak, 1, (6, 5)))
    b, _ = step(b, ("attack", "sword", 1))
    assert b.winner == 0


def test_the_brute_walks_around_rocks_to_its_focus_and_hits():
    b = battle((KNIGHT, 0, (3, 4)), (TROLL, 1, (6, 4)), blocked=[(5, 4)], focus={1: 0})
    b, _ = step(b, ("end",))
    for _ in range(10):
        a = brute(b)
        b, ev = step(b, a)
        if a[0] in ("attack", "end"):
            break
    assert a == ("attack", "club", 0)


def test_random_play_is_legal_deterministic_and_never_mutates():
    for seed in range(20):
        rng = random.Random(seed)
        units, blocked, focus = placement("knight_rogue_vs_troll", seed)
        b = new_battle(units, blocked=blocked, focus=focus)
        for _ in range(300):
            if b.winner is not None:
                break
            a = rng.choice(legal(b)) if b.active.side == 0 else brute(b)
            snapshot = repr(b)
            n1, e1 = step(b, a)
            n2, e2 = step(b, a)
            assert repr(b) == snapshot and n1 == n2 and e1 == e2
            b = n1


def test_turns_are_distinct_and_end_the_turn():
    units, blocked, focus = placement("knight_rogue_vs_troll", 3)
    b = new_battle(units, blocked=blocked, focus=focus)
    ts = turns(b)
    assert len(ts) > 10
    assert all(n.queue[0] != b.queue[0] or n.round != b.round for _, n in ts)


def test_planner_finishes_a_battle():
    units, blocked, focus = placement("knight_rogue_vs_troll", 1)
    f, log = play_battle(new_battle(units, blocked=blocked, focus=focus), Planner(1))
    assert f.winner is not None
