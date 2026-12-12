"""The skirmish core: queue, movement and action, opportunity attacks, attention, guard; the JSON
config and the planner."""
import json
import random

import pytest

from tactics.agents import Planner, play_battle, scripted_action, turns
from tactics.config import build, load, parse_rules, spec
from tactics.core import Ability, Rules, UnitSpec, facing_to, legal, new_battle, replace, step
from tactics import core
from tactics.script import brute, finisher

CFG = load()
# The rules are tested on fixed numbers, so tuning the JSON (balance) doesn't break them: the small
# ones these tests were written with (the data is in tens now, a sword 20 for 2).
for _k, _a in CFG.abilities.items():
    CFG.abilities[_k] = replace(_a, damage=_a.damage // 10, calm=_a.calm // 10, fade=_a.fade // 10,
                                surge=_a.surge / 10)
for _u in CFG.units.values():
    _u.update({f: _u[f] // 10 for f in ("hp", "grief", "spirit") if f in _u})
MECHANICS = {"knight": {"hp": 8, "stances": False, "abilities": ["sword", "challenge"]}, "rogue": {}, "troll": {"hp": 16, "initiative": 8, "script": "brute"}}
CFG.abilities["club"] = replace(CFG.abilities["club"], damage=2)
# the old challenge (before stances): turn the target, half damage till your turn
CFG.abilities["challenge"] = Ability("challenge", range=3, turns=True, guard=True)
KNIGHT, ROGUE, TROLL = (spec(CFG, k, o) for k, o in MECHANICS.items())


@pytest.fixture(autouse=True)
def small_numbers(monkeypatch):
    """The core's own numbers in the same small units as these tests (in tens in the game)."""
    monkeypatch.setattr(core, "BEHIND", 1)
    monkeypatch.setattr(core, "CALM_FLOOR", 1)


def battle(*placements, rules=Rules(), focus=None, blocked=()):
    return new_battle(list(placements), rules=rules, focus=focus, blocked=blocked)


def plain(kind, hp, initiative, damage=1):
    return UnitSpec(kind, hp, 3, initiative, (Ability("hit", damage),), script="brute")


def test_queue_goes_by_initiative_and_ties_favour_heroes():
    b = battle((KNIGHT, 0, (0, 0)), (ROGUE, 0, (0, 2)), (TROLL, 1, (9, 0)), (plain("slow", 10, 1), 1, (9, 2)))
    assert [b.unit(i).spec.kind for i in b.queue] == ["rogue", "knight", "troll", "slow"]
    b = battle((plain("tie", 10, 10), 1, (9, 0)), (KNIGHT, 0, (0, 0)))
    assert b.active.side == 0


def test_movement_points_and_one_action_and_dash():
    b = battle((ROGUE, 0, (0, 0)), (TROLL, 1, (14, 8)))
    for _ in range(5):
        b, _ = step(b, ("move", "right"))
    assert b.mp == 0 and not any(a[0] == "move" for a in legal(b))
    b, _ = step(b, ("dash",))
    assert b.mp == 10 and b.acted and ("dash",) not in legal(b)           # halves
    assert not any(a[0] == "use" for a in legal(b))


def test_round_ends_after_everyone_has_gone():
    b = battle((KNIGHT, 0, (0, 0)), (TROLL, 1, (14, 8)))
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "troll" and b.round == 1
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "knight" and b.round == 2


def test_leaving_reach_draws_an_opportunity_attack_once_per_round():
    b = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)))
    b, ev = step(b, ("move", "left"))
    assert ("opportunity", 1, "club", 0, 2) in ev
    assert b.unit(1).reaction is False
    b, _ = step(b, ("move", "right"))                      # back in reach, then out again
    b, _ = step(b, ("move", "up"))
    b, ev = step(b, ("move", "up"))
    assert not any(e[0] == "opportunity" for e in ev)
    off = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)), rules=Rules(opportunity=False))
    _, ev = step(off, ("move", "left"))
    assert not any(e[0] == "opportunity" for e in ev)


def test_moving_inside_reach_is_free():
    b = battle((ROGUE, 0, (5, 5)), (TROLL, 1, (6, 5)))
    _, ev = step(b, ("move", "up"))                        # (5, 4) still touches (6, 5)
    assert not any(e[0] == "opportunity" for e in ev)


def test_units_start_facing_whom_they_attend_to():
    b = battle((KNIGHT, 0, (4, 4)), (TROLL, 1, (6, 4)), focus={1: 0})
    assert b.unit(1).facing == (-1, 0) and b.unit(0).facing == (1, 0)
    assert facing_to((0, 0), (3, 1)) == (1, 0) and facing_to((0, 0), (2, 2)) == (1, 1)


def test_facing_follows_steps_targets_and_the_end_of_the_turn():
    b = battle((KNIGHT, 0, (4, 4)), (TROLL, 1, (6, 4)), focus={0: 1, 1: 0})
    b, _ = step(b, ("move", "up"))
    assert b.unit(0).facing == (0, -1)                     # faces the way it stepped
    b, _ = step(b, ("end",))
    assert b.unit(0).facing == (1, 1)                      # and its focus at the end of the turn


def test_backstab_only_from_right_behind_and_it_turns_the_target():
    # the troll at (6, 4) looks left at the knight at (5, 4): its back is (7, 4)
    for cell, ok in (((7, 4), True), ((7, 3), False), ((7, 5), False), ((6, 3), False)):
        b = battle((ROGUE, 0, cell), (KNIGHT, 0, (5, 4)), (TROLL, 1, (6, 4)), focus={2: 1})
        assert (("use", "backstab", 2) in legal(b)) == ok, cell
    b = battle((ROGUE, 0, (7, 4)), (KNIGHT, 0, (5, 4)), (TROLL, 1, (6, 4)), focus={2: 1})
    b, ev = step(b, ("use", "backstab", 2))
    assert ("hit", 0, "backstab", 2, 4) in ev and ("turned", 2, 0) in ev
    assert b.unit(2).focus == 0 and b.unit(2).facing == (1, 0)   # now it looks at the rogue
    anywhere = battle((ROGUE, 0, (6, 3)), (TROLL, 1, (6, 4)), focus={1: 0}, rules=Rules(behind="any"))
    assert ("use", "backstab", 1) in legal(anywhere)


def test_a_backstab_lands_on_each_enemy_once():
    still = UnitSpec("still", 40, 3, 1, (Ability("nip", 1),), script="guard")
    b = battle((ROGUE, 0, (6, 5)), (still, 1, (6, 4)), (still, 1, (9, 4)), focus={1: 0, 2: 0})
    walk = [("move", d) for d in ("right", "up", "up", "left")]          # round it, to its back
    for a in walk + [("use", "backstab", 1)]:
        b, ev = step(b, a)
    assert ("hit", 0, "backstab", 1, 4) in ev and ("wary", 1) in ev and b.unit(1).stabbed
    b, _ = step(b, ("end",))
    while b.active.id != 0:
        b, _ = step(b, scripted_action(b))
    b = replace(b, units=tuple(replace(u, facing=(0, -1)) if u.id == 1 else u for u in b.units))
    assert b.unit(0).pos == (6, 3) and core.rear(b.unit(1))[0] == (6, 5)
    for a in [("move", d) for d in ("right", "down", "down", "left")]:    # behind it once more
        b, _ = step(b, a)
    assert ("use", "backstab", 1) not in legal(b) and ("use", "dagger", 1) in legal(b)
    assert not b.unit(2).stabbed                                         # the other one is fresh


def test_knowing_the_weak_spots_opens_the_rear_diagonals_for_three_quarters():
    sly = spec(CFG, "rogue", {"knows": ["troll"]})
    b = battle((sly, 0, (7, 5)), (KNIGHT, 0, (5, 4)), (TROLL, 1, (6, 4)), focus={2: 1})
    assert ("use", "backstab", 2) in legal(b)
    _, ev = step(b, ("use", "backstab", 2))
    assert ("hit", 0, "backstab", 2, 3) in ev
    side = battle((sly, 0, (6, 5)), (KNIGHT, 0, (5, 4)), (TROLL, 1, (6, 4)), focus={2: 1})
    assert ("use", "backstab", 2) not in legal(side)         # the flank is not the back


def test_challenge_turns_the_target_and_halves_damage_until_the_knights_next_turn():
    b = battle((KNIGHT, 0, (5, 5)), (TROLL, 1, (8, 5)))
    b, ev = step(b, ("use", "challenge", 1))
    assert b.unit(1).focus == 0 and b.unit(0).guarded
    b, _ = step(b, ("end",))
    b, _ = step(b, ("move", "left"))
    b, _ = step(b, ("move", "left"))
    b, ev = step(b, ("use", "club", 0))
    assert ("hit", 1, "club", 0, 1) in ev
    b, _ = step(b, ("end",))
    assert not b.unit(0).guarded                           # wears off at its own turn
    far = battle((KNIGHT, 0, (0, 0)), (TROLL, 1, (8, 5)))
    assert not any(a[1] == "challenge" for a in legal(far) if a[0] == "use")


def test_the_dagger_strikes_twice_and_guard_halves_each_blow():
    b = battle((ROGUE, 0, (5, 4)), (KNIGHT, 0, (0, 0)), (TROLL, 1, (6, 4)))
    _, ev = step(b, ("use", "dagger", 2))
    assert [e for e in ev if e[0] == "hit"] == [("hit", 0, "dagger", 2, 1)] * 2
    weak = spec(CFG, "troll", {"hp": 1})
    b = battle((ROGUE, 0, (5, 4)), (KNIGHT, 0, (0, 0)), (weak, 1, (6, 4)))
    b, ev = step(b, ("use", "dagger", 2))
    assert len([e for e in ev if e[0] == "hit"]) == 1 and b.winner == 0   # no blow at the dead


def test_defend_is_on_yourself():
    knight = spec(CFG, "knight", {"abilities": ["sword", "defend"]})
    b = battle((knight, 0, (0, 0)), (TROLL, 1, (8, 5)))
    assert ("use", "defend", 0) in legal(b)
    b, _ = step(b, ("use", "defend", 0))
    assert b.unit(0).guarded and b.unit(1).focus is None


def test_death_ends_the_battle_and_clears_attention():
    weak = plain("weak", 2, 1)
    b = battle((KNIGHT, 0, (5, 5)), (weak, 1, (6, 5)), (TROLL, 1, (12, 5)), focus={2: 0})
    b, ev = step(b, ("use", "sword", 1))
    assert ("died", 1) in ev and b.winner is None and 1 not in b.queue
    b = battle((KNIGHT, 0, (5, 5)), (weak, 1, (6, 5)))
    b, _ = step(b, ("use", "sword", 1))
    assert b.winner == 0


def test_the_brute_walks_around_rocks_to_its_focus_and_hits():
    b = battle((KNIGHT, 0, (3, 4)), (TROLL, 1, (6, 4)), blocked=[(5, 4)], focus={1: 0})
    b, _ = step(b, ("end",))
    for _ in range(10):
        a = brute(b)
        b, _ = step(b, a)
        if a[0] in ("use", "end"):
            break
    assert a == ("use", "club", 0)


def test_random_play_is_legal_deterministic_and_never_mutates():
    for seed in range(20):
        rng = random.Random(seed)
        b = build(CFG, "knight_rogue_vs_troll", seed)
        for _ in range(300):
            if b.winner is not None:
                break
            a = scripted_action(b) if b.active.spec.script else rng.choice(legal(b))
            snapshot = repr(b)
            n1, e1 = step(b, a)
            n2, e2 = step(b, a)
            assert repr(b) == snapshot and n1 == n2 and e1 == e2
            b = n1


def test_turns_are_distinct_and_end_the_turn():
    b = build(CFG, "knight_rogue_vs_troll", 3)
    ts = turns(b)
    assert len(ts) > 10
    assert all(n.queue[0] != b.queue[0] or n.round != b.round for _, n in ts)


def test_planner_finishes_a_battle():
    f, _ = play_battle(build(CFG, "knight_rogue_vs_troll", 1), Planner(1))
    assert f.winner is not None


def test_every_scenario_builds_with_words_in_both_languages():
    for name in CFG.scenarios:
        b = build(CFG, name, 0)
        assert b.units and b.active is not None
    for key in list(CFG.abilities) + list(CFG.units):
        assert CFG.names[key].get("uk") and CFG.names[key].get("en") and CFG.names[key].get("ru"), key


def test_fixed_positions_and_overrides():
    b = build(CFG, "duel_close", 5)
    assert {u.spec.kind: u.pos for u in b.units} == {"knight": (5, 4), "rogue": (2, 6), "troll": (6, 4)}
    assert b.unit(2).focus == 0
    b = build(CFG, "knight_rogue_vs_troll", 0, rules=parse_rules("opportunity=0,unseen=any"),
              sets=["troll.hp=220"])
    assert b.rules == Rules(opportunity=False, unseen="any") and b.unit(2).hp == 220


def test_config_typos_are_errors(tmp_path):
    for n in ("abilities", "units", "scenarios"):
        (tmp_path / f"{n}.json").write_text((CFG_DIR / f"{n}.json").read_text(encoding="utf-8"), encoding="utf-8")
    units = json.loads((tmp_path / "units.json").read_text(encoding="utf-8"))
    units["troll"]["hitpoints"] = 5
    (tmp_path / "units.json").write_text(json.dumps(units), encoding="utf-8")
    with pytest.raises(ValueError, match="hitpoints"):
        load(tmp_path)
    units["troll"].pop("hitpoints")
    units["troll"]["abilities"] = ["clubb"]
    (tmp_path / "units.json").write_text(json.dumps(units), encoding="utf-8")
    with pytest.raises(ValueError, match="clubb"):
        load(tmp_path)


from tactics.config import DATA as CFG_DIR  # noqa: E402


def test_mcts_is_seeded_and_finishes_a_battle():
    from tactics.mcts import MCTS
    b = build(CFG, "duel_close", 0)
    f1, log1 = play_battle(b, MCTS(30, seed=1))
    f2, log2 = play_battle(b, MCTS(30, seed=1))
    assert f1.winner is not None and log1 == log2


def test_mcts_takes_a_winning_blow():
    """One hit left on the troll: any search worth its name finishes it now."""
    from dataclasses import replace
    from tactics.mcts import MCTS
    b = build(CFG, "duel_close", 0)                        # rogue first, troll next to the knight
    b = replace(b, units=tuple(replace(u, hp=1) if u.spec.kind == "troll" else u for u in b.units))
    path = MCTS(40, seed=0).choose(b)
    after = b
    for a in path:
        after, _ = step(after, a)
    assert after.winner == 0


def test_enemy_guesses_play_like_their_scripts():
    from tactics.script import GUESSES, SCRIPTS
    b = build(CFG, "knight_rogue_vs_troll", 2)
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))                               # the troll's turn
    for g in GUESSES:
        assert SCRIPTS[g](b) in legal(b)
    far = battle((KNIGHT, 0, (0, 4)), (TROLL, 1, (8, 4)), focus={1: 0})
    far, _ = step(far, ("end",))
    for _ in range(3):
        far, _ = step(far, SCRIPTS["steady"](far))
    assert SCRIPTS["steady"](far) == ("end",)              # out of moves, still far: no dash
    assert SCRIPTS["brute"](far) == ("dash",)


def test_a_planner_that_guesses_still_finishes_and_without_guesses_is_unchanged():
    from tactics.script import GUESSES
    b = build(CFG, "duel_close", 0)
    f, _ = play_battle(b, Planner(1, guesses=GUESSES))
    assert f.winner is not None
    assert Planner(1).choose(b) == Planner(1, guesses=None).choose(b)


def test_guesses_that_dont_explain_what_the_enemy_did_drop_out():
    from tactics.agents import Belief, advance
    from tactics.script import SCRIPTS
    # the troll attends to the knight, but the rogue is weaker and in reach: finisher goes for it
    b = battle((KNIGHT, 0, (4, 4)), (ROGUE, 0, (6, 3)), (TROLL, 1, (6, 4)), focus={2: 0})
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "troll"
    assert SCRIPTS["finisher"](b) != SCRIPTS["brute"](b)
    belief = Belief(("brute", "finisher", "steady"))
    sly = spec(CFG, "troll", {"script": "finisher"})
    b = replace(b, units=tuple(replace(u, spec=sly) if u.id == 2 else u for u in b.units))

    class Watch:
        observe = staticmethod(belief.observe)
    advance(b, watch=Watch)
    assert belief.plausible() == ("finisher",)
    stubborn = Planner(1, guesses=("brute", "finisher"), learn=False)
    stubborn.observe(b, SCRIPTS["finisher"](b))
    assert stubborn.guesses == ("brute", "finisher")       # without learning nothing changes


def fearful(kind, hp, fear, initiative=5):
    return UnitSpec(kind, hp, 3, initiative, (Ability("hit", 1),), script="brute", fear=fear, grief=2.0)


def test_without_fear_spirit_never_moves_so_old_battles_stay_the_same():
    b = battle((KNIGHT, 0, (4, 4)), (TROLL, 1, (5, 4)))
    b, ev = step(b, ("use", "sword", 1))
    assert b.unit(1).hp == 14 and b.unit(1).spirit == 16
    assert not any(e[0] == "yielded" for e in ev)


def test_damage_shakes_spirit_by_fear_and_a_broken_unit_yields_and_loses_the_battle():
    b = battle((KNIGHT, 0, (4, 4)), (fearful("wolf", 6, 2.0), 1, (5, 4)))
    b, ev = step(b, ("use", "sword", 1))                    # 2 damage x fear 2: spirit 6 -> 2
    assert b.unit(1).hp == 4 and b.unit(1).spirit == 2
    b = replace(b, queue=(0,), acted=False)                 # the knight again
    b, ev = step(b, ("use", "sword", 1))
    assert ("yielded", 1) in ev and ("died", 1) not in ev
    assert b.winner == 0 and b.unit(1) is None


def test_calm_needs_the_monk_in_front_of_the_target_and_takes_calm_times_fear():
    monk = spec(CFG, "monk")
    brigand = fearful("brigand", 8, 1.5)
    b = battle((monk, 0, (4, 4)), (KNIGHT, 0, (10, 0)), (brigand, 1, (6, 4)), focus={2: 1})
    assert ("use", "calm", 2) not in legal(b)               # it looks at the knight, away from him
    b = replace(b, units=tuple(replace(u, facing=(-1, 0)) if u.id == 2 else u for u in b.units))
    assert ("use", "calm", 2) in legal(b)                   # turned to face him: he is in front
    b, ev = step(b, ("use", "calm", 2))
    assert ("calmed", 0, 2) in ev and b.unit(2).hp == 8 and b.unit(2).spirit == 8 - 3 * 1.5




def test_grief_sets_how_much_a_fallen_ally_shakes():
    for grief, left in ((2.0, 9 - 2 - 2), (1.0, 9 - 1 - 1)):
        b_spec = replace(fearful("b", 9, 1.0), grief=grief)
        b = battle((KNIGHT, 0, (4, 4)), (KNIGHT, 0, (4, 6)),
                   (fearful("a", 1, 1.0), 1, (5, 4)), (b_spec, 1, (6, 4)))
        b, _ = step(b, ("use", "sword", 2))                 # a falls next to b, b is left alone
        assert b.unit(3).spirit == left



def test_with_grief_once_only_the_first_fallen_ally_shakes():
    for once, left in ((False, 9 - 2 - 2), (True, 9 - 2)):
        mourner = replace(fearful("m", 9, 1.0), grief_once=once)
        b = battle((KNIGHT, 0, (4, 4)), (KNIGHT, 0, (8, 8)), (fearful("a", 1, 1.0), 1, (5, 4)),
                   (fearful("c", 1, 0.0), 1, (5, 5)), (mourner, 1, (6, 4)), (fearful("far", 9, 1.0), 1, (14, 0)))
        b, _ = step(b, ("use", "sword", 2))                 # a falls next to the mourner
        b = replace(b, queue=(0,) + b.queue[1:], acted=False)
        b, _ = step(b, ("use", "sword", 3))                 # then c
        assert b.unit(4).spirit == left

def test_parse_params_reads_numbers_and_names():
    from tactics.config import parse_params
    assert parse_params("wolf.grief=1,wolf.script=steady,wolf.fear=0.5") == {
        "wolf.grief": 1, "wolf.script": "steady", "wolf.fear": 0.5}

SERMON = Ability("sermon", target="self", hold=2)
PREACHER = UnitSpec("monk", 5, 3, 11, (SERMON, Ability("calm", range=3, requires="seen", calm=3)))


def test_a_sermon_sits_everyone_near_out_of_one_turn_then_they_go_last():
    wolf = fearful("wolf", 6, 1.0, initiative=14)
    b = battle((PREACHER, 0, (4, 4)), (wolf, 1, (6, 4)), (wolf, 1, (5, 6)), (wolf, 1, (9, 4)))
    b = replace(b, queue=(0, 1, 2, 3), mp=6)
    b, ev = step(b, ("use", "sermon", 0))
    assert [e for e in ev if e[0] == "held"] == [("held", 1, 0), ("held", 2, 0)]   # 3 is too far
    assert b.unit(1).facing == (-1, 0) and b.unit(1).focus == 0
    b, ev = step(b, ("end",))                                # 1 and 2 sit, 3 takes its turn
    assert ("sat", 1) in ev and ("sat", 2) in ev and b.active.id == 3
    b, ev = step(b, ("end",))                                # a new round: the listeners go last
    assert b.round == 2 and b.queue == (3, 0, 1, 2)
    b, _ = step(b, ("end",))
    assert ("use", "sermon", 0) not in legal(b)              # 1 and 2 have heard it, 3 is far
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # round 3: back in their places
    assert b.queue == (1, 2, 3, 0)


def test_a_sermon_is_heard_once_and_a_blow_gets_a_listener_up():
    wolf = fearful("wolf", 6, 1.0, initiative=14)
    b = battle((PREACHER, 0, (4, 4)), (ROGUE, 0, (0, 0)), (wolf, 1, (5, 4)))
    b = replace(b, queue=(0, 1, 2), mp=6)
    b, _ = step(b, ("use", "sermon", 0))
    assert b.unit(2).held and b.unit(2).heard
    b, _ = step(b, ("move", "left"))                         # no bite as the monk walks off
    assert b.unit(0).hp == 5
    b, _ = step(b, ("end",))
    b, ev = step(b, ("use", "bow", 2))                       # the bowman's arrow gets it up
    assert ("woke", 2) in ev and not b.unit(2).held


def test_a_weapons_blow_after_the_repentance_opens_to_a_sermon_again_a_spell_does_not():
    sermon = Ability("sermon", target="self", hold=2, renew=1)
    preacher = UnitSpec("monk", 5, 3, 11, (sermon,))
    archer = UnitSpec("rogue", 3, 5, 15, (BOW, Ability("spark", 1, range=5, magic=True)))
    wolf = UnitSpec("wolf", 20, 3, 14, (Ability("bite", 1),), fear=1.0)
    b = new_battle([(preacher, 0, (4, 4)), (archer, 0, (0, 4)), (wolf, 1, (5, 4))], rules=Rules(opportunity=False))

    def round_of(b, shot=None):                              # the archer, the wolf, the preacher
        out = []
        for action in ((("use", shot, 2),) if shot else ()) + (("end",),):
            b, ev = step(b, action)
            out += ev
        while b.active.id != 0:
            b, ev = step(b, ("end",))
            out += ev
        return b, out

    b, _ = round_of(b)
    b, _ = step(b, ("use", "sermon", 0))
    assert b.unit(2).held and b.unit(2).heard == 2 and b.unit(2).repents == 2
    b, _ = step(b, ("end",))                                 # round 2: an arrow gets it up; it
    b, ev = round_of(b, "bow")                               # repents till the round is over
    assert ("woke", 2) in ev and ("stirred", 2) not in ev and b.unit(2).repents == 1
    assert ("use", "sermon", 0) not in legal(b)
    b, _ = step(b, ("end",))
    b, ev = round_of(b, "spark")                             # round 3: a spell doesn't open it
    assert b.unit(2).repents == 0 and ("stirred", 2) not in ev and b.unit(2).heard == 2
    b, _ = step(b, ("end",))
    b, ev = round_of(b, "bow")                               # round 4: an arrow does
    assert ("stirred", 2) in ev and b.unit(2).heard == 0
    b, ev = step(b, ("use", "sermon", 0))
    assert ("held", 2, 0) in ev
    b, _ = step(b, ("end",))                                 # round 5: it sits its turn out
    b, ev = round_of(b)
    assert ("sat", 2) in ev and b.unit(2).repents == 2
    b, _ = step(b, ("end",))                                 # round 6: last in the order, repenting:
    assert b.queue[-1] == 2 and b.unit(2).repents == 1       # an arrow now opens nothing
    b, ev = round_of(b, "bow")
    assert ("stirred", 2) not in ev and b.unit(2).heard == 2
    b, _ = step(b, ("end",))                                 # the preacher, then the wolf, last
    b, _ = step(b, ("end",))                                 # round 7: over
    assert b.round == 7 and b.unit(2).repents == 0


def test_a_big_beast_may_have_less_spirit_than_body_and_yields_before_it_dies():
    bear = UnitSpec("bear", 12, 4, 12, (Ability("paw", 2),), fear=1.0, spirit=4)
    man = UnitSpec("man", 9, 3, 20, (Ability("hit", 2),))
    b = new_battle([(man, 0, (4, 4)), (bear, 1, (5, 4))])
    assert b.unit(1).spirit == 4 and bear.nerve == 4 and man.nerve == 9
    b, ev = step(b, ("use", "hit", 1))
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("use", "hit", 1))
    assert ("yielded", 1) in ev                              # 12 HP, but its spirit is gone


def test_calm_fades_on_the_same_target_but_never_below_one():
    calm = Ability("calm", range=3, requires="seen", calm=3, fade=1)
    monk = UnitSpec("monk", 5, 3, 11, (calm,))
    wolf = fearful("wolf", 9, 1.0)
    b = battle((monk, 0, (4, 4)), (wolf, 1, (5, 4)), (wolf, 1, (4, 5)))
    b = replace(b, units=tuple(replace(u, facing=facing_to(u.pos, (4, 4))) if u.side else u
                               for u in b.units))
    left = []
    for _ in range(4):
        b = replace(b, queue=(0, 1, 2), acted=False)
        b, _ = step(b, ("use", "calm", 1))
        left.append(b.unit(1).spirit)
    assert left == [6, 4, 3, 2]                              # 3, 2, 1, 1
    b = replace(b, queue=(0, 1, 2), acted=False)
    b, _ = step(b, ("use", "calm", 2))
    assert b.unit(2).spirit == 6                             # the other wolf: a full 3

def test_a_falling_ally_shakes_those_nearby_and_more_if_left_alone():
    b = battle((KNIGHT, 0, (4, 4)), (KNIGHT, 0, (4, 6)),
               (fearful("a", 1, 1.0), 1, (5, 4)), (fearful("b", 9, 1.0), 1, (6, 4)))
    b, ev = step(b, ("use", "sword", 2))                    # a dies next to b, b is left alone vs 2
    assert ("died", 2) in ev and b.unit(3).spirit == 9 - 2 - 2


def test_a_merciful_planner_prefers_breaking_to_killing_but_still_wins():
    from tactics.agents import evaluate
    b = battle((KNIGHT, 0, (4, 4)), (fearful("a", 2, 1.0), 1, (5, 4)), (fearful("b", 9, 0.0), 1, (9, 8)))
    killed, _ = step(b, ("use", "sword", 1))
    assert killed.dead == (1,)
    assert evaluate(killed, mercy=400) == evaluate(killed) - 400
    won = replace(killed, winner=0)
    assert evaluate(won, mercy=400) > evaluate(b, mercy=400)     # a win with a kill beats no win



# --- diagonal steps: 1.5 a step, counted in halves; no cutting a wall's corner ------------------------
DIAG = Rules(diagonal=True)


def test_diagonal_steps_cost_one_and_a_half():
    b = battle((ROGUE, 0, (0, 0)), (TROLL, 1, (14, 8)), rules=DIAG)    # move 5 = 10 halves
    for _ in range(3):
        b, _ = step(b, ("move", "down_right"))
    assert b.unit(0).pos == (3, 3) and b.mp == 1 and b.unit(0).facing == (1, 1)
    assert not any(a[0] == "move" for a in legal(b))         # 1 half left: not even a straight step
    plain_rules = battle((ROGUE, 0, (0, 0)), (TROLL, 1, (14, 8)))
    assert ("move", "down_right") not in legal(plain_rules)  # off unless the rules say so


def test_the_users_table_of_what_is_left_after_moving_five():
    """The user's check (2026-11-25): from a corner, what is left in every cell (in halves)."""
    from tactics.core import ways
    b = battle((ROGUE, 0, (0, 5)), (TROLL, 1, (14, 8)), rules=DIAG)
    left, todo = {(0, 5): 10}, [(0, 5)]
    while todo:
        c = todo.pop()
        for _, n, cost in ways(b, c):
            if 0 <= n[0] <= 5 and 0 <= n[1] <= 5 and left[c] - cost >= 0 and left[c] - cost > left.get(n, -1):
                left[n] = left[c] - cost
                todo.append(n)
    table = [[left.get((x, y)) for x in range(6)] for y in range(6)]
    assert table == [[0, None, None, None, None, None],
                     [2, 1, 0, None, None, None],
                     [4, 3, 2, 1, None, None],
                     [6, 5, 4, 2, 0, None],
                     [8, 7, 5, 3, 1, None],
                     [10, 8, 6, 4, 2, 0]]



def test_with_diagonals_a_range_is_counted_as_a_walk_rounded_down():
    bow = Ability("bow", 1, range=4)
    archer = UnitSpec("rogue", 3, 5, 15, (bow,))
    for rules, far_in_range in ((DIAG, False), (Rules(), True)):
        b = battle((archer, 0, (0, 0)), (TROLL, 1, (4, 4)), (TROLL, 1, (1, 1)), (TROLL, 1, (3, 3)),
                   rules=rules)
        assert (("use", "bow", 1) in legal(b)) == far_in_range   # 4 diagonals: 4 + 2 = 6 > 4
        assert ("use", "bow", 2) in legal(b)                     # a neighbour is still 1
        assert ("use", "bow", 3) in legal(b)                     # 3 diagonals: 3 + 1 = 4

def test_no_cutting_a_walls_corner():
    b = battle((ROGUE, 0, (1, 1)), (TROLL, 1, (14, 8)), rules=DIAG, blocked=[(2, 1)])
    assert ("move", "down_right") not in legal(b) and ("move", "up_right") not in legal(b)
    assert ("move", "down_left") in legal(b)


def test_a_brute_walks_the_diagonal_when_it_is_shorter():
    b = battle((plain("troll", 9, 1), 1, (0, 0)), (ROGUE, 0, (4, 4)), rules=DIAG)
    b = replace(b, queue=(0, 1))
    assert brute(b) == ("move", "down_right")

# --- the mage: area, a delayed cast that can be broken, the strength of the place -----------------

WAVE = Ability("wave", damage=2, range=4, area=1, delay=True, surge=1)
BOLT = Ability("bolt", damage=1, range=4, surge=0.5)
MAGE = UnitSpec("mage", 3, 3, 20, (WAVE, BOLT))
DUMMY = UnitSpec("dummy", 9, 3, 1, (Ability("hit", 1),))


def test_a_wave_with_a_cooldown_rests_a_turn_after_it_lands_not_after_the_cast():
    wave = Ability("wave", damage=2, range=4, area=1, delay=True, cooldown=1)
    mage = UnitSpec("mage", 3, 3, 20, (wave, BOLT))
    b = new_battle([(mage, 0, (0, 0)), (DUMMY, 1, (4, 0)), (KNIGHT, 0, (0, 5))], rules=Rules(opportunity=False))
    b, _ = step(b, ("use", "wave", 1))
    for _ in range(3):                                       # the mage, the knight, the dummy
        b, ev = step(b, ("end",))
    assert ("landed", 0, "wave", (4, 0)) in ev and ("cooling", 0, "wave") in ev
    assert b.unit(0).cooling == 1 and b.unit(1).hp == 7
    assert ("use", "wave", 1) not in legal(b) and ("use", "bolt", 1) in legal(b)   # the rest: a bolt
    for _ in range(3):
        b, _ = step(b, ("end",))
    assert b.unit(0).cooling == 0 and ("use", "wave", 1) in legal(b)
    b, _ = step(b, ("use", "wave", 1, 2))                    # tied to the knight: held a turn, then
    for _ in range(3):                                       # the rest after it lands
        b, _ = step(b, ("end",))
    assert b.unit(0).casting and not any(a[0] == "use" for a in legal(b))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # the knight's turn ends: it lands
    assert ("landed", 0, "wave", (4, 0)) in ev and b.unit(0).cooling == 1
    b, _ = step(b, ("end",))
    assert ("use", "wave", 1) not in legal(b) and ("use", "bolt", 1) in legal(b)


def test_a_long_spell_lands_turns_later_and_its_caster_only_walks_meanwhile():
    typhoon = Ability("typhoon", damage=5, range=4, area=1, delay=3, target="cell")
    mage = UnitSpec("mage", 3, 3, 20, (typhoon, BOLT))
    b = new_battle([(mage, 0, (0, 0)), (DUMMY, 1, (4, 0))], rules=Rules(opportunity=False))
    b, _ = step(b, ("use", "typhoon", (4, 0)))
    assert b.unit(0).cast_left == 3
    for left in (2, 1):                                      # two turns of gathering
        b, _ = step(b, ("end",))
        b, ev = step(b, ("end",))
        assert ("gathers", 0, "typhoon", left) in ev and b.unit(1).hp == 9
        kinds = {a[0] for a in legal(b)}
        assert "move" in kinds and "use" not in kinds and "dash" not in kinds
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # the third turn begins: it lands
    assert ("landed", 0, "typhoon", (4, 0)) in ev and b.unit(1).hp == 4 and not b.unit(0).casting
    assert ("use", "bolt", 1) in legal(b)


def test_a_broken_spell_never_landed_and_costs_no_rest():
    wave = Ability("wave", damage=2, range=4, area=1, delay=True, cooldown=1)
    mage = UnitSpec("mage", 3, 3, 20, (wave, BOLT))
    b = new_battle([(mage, 0, (0, 0)), (DUMMY, 1, (1, 0))], rules=Rules(opportunity=False))
    b, _ = step(b, ("use", "wave", 1))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("use", "hit", 0))
    assert ("interrupted", 0) in ev
    b, _ = step(b, ("end",))
    assert b.unit(0).cooling == 0 and ("use", "wave", 1) in legal(b)


def test_the_place_feeds_spells_with_surge():
    for power, bolt in ((0, 1), (1, 1), (2, 2), (3, 2)):
        b = new_battle([(MAGE, 0, (0, 0)), (DUMMY, 1, (3, 0))], power=power)
        b, ev = step(b, ("use", "bolt", 1))
        assert b.unit(1).hp == 9 - bolt


def test_a_cast_lands_at_the_next_turn_on_the_cell_and_spares_who_stepped_out():
    b = new_battle([(MAGE, 0, (0, 0)), (DUMMY, 1, (4, 4)), (DUMMY, 1, (5, 5)), (KNIGHT, 0, (4, 5))],
                   rules=Rules(opportunity=False), power=1)
    b, ev = step(b, ("use", "wave", 1))
    assert ("cast", 0, "wave", (4, 4)) in ev and b.unit(1).hp == 9      # nothing yet
    b, _ = step(b, ("end",))
    assert b.active.spec.kind == "knight"
    b, _ = step(b, ("end",))
    b, _ = step(b, ("move", "up"))                           # the first dummy walks out of it
    b, _ = step(b, ("move", "up"))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # new round: the mage's turn begins
    assert ("landed", 0, "wave", (4, 4)) in ev and b.active.id == 0 and b.unit(0).casting is None
    assert b.unit(1).hp == 9                                 # stepped out to (4, 2)
    assert b.unit(2).hp == 9 - 3 and b.unit(3).hp == 8 - 3   # the knight is caught too


def test_a_blow_on_the_caster_breaks_the_cast():
    b = new_battle([(MAGE, 0, (0, 0)), (DUMMY, 1, (1, 0))])
    b, _ = step(b, ("use", "wave", 1))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("use", "hit", 0))
    assert ("interrupted", 0) in ev and b.unit(0).casting is None
    b, ev = step(b, ("end",))
    assert not any(e[0] == "landed" for e in ev) and b.unit(1).hp == 9


def test_a_wave_can_take_its_caster_with_it_and_the_battle_goes_on():
    b = new_battle([(MAGE, 0, (0, 0)), (KNIGHT, 0, (0, 8)), (DUMMY, 1, (1, 0))], power=1)
    b, _ = step(b, ("use", "wave", 2))
    b = replace(b, units=tuple(replace(u, pos=(2, 0)) if u.id == 2 else u for u in b.units))
    b, _ = step(b, ("end",))                                 # knight
    b, _ = step(b, ("end",))                                 # the dummy stands still
    b, ev = step(b, ("end",))
    assert ("died", 0) in ev and b.active.spec.kind == "knight" and b.winner is None



# --- a spell tied to an ally: lands at the end of its turn, once ready --------------------------------
FAST = UnitSpec("rogue", 3, 3, 30, (Ability("hit", 1),))      # moves before everyone
QUICK = UnitSpec("dummy", 9, 3, 25, (Ability("hit", 1),))     # ... and this one next


def tied_battle():
    """The rogue (id 1) acts first every round, the dummy next, the mage last."""
    b = new_battle([(MAGE, 0, (0, 0)), (FAST, 0, (4, 0)), (QUICK, 1, (4, 4))],
                   rules=Rules(opportunity=False), power=1)
    b, _ = step(b, ("end",))                                 # round 1: the rogue
    b, _ = step(b, ("end",))                                 # the dummy
    assert b.active.id == 0
    return b


def test_a_spell_tied_to_an_ally_lands_after_its_turn_once_ready_never_sooner():
    b = tied_battle()
    assert ("use", "wave", 2, 1) in legal(b) and ("use", "wave", 2, 2) not in legal(b)
    b, ev = step(b, ("use", "wave", 2, 1))
    assert ("cast", 0, "wave", (4, 4), 1) in ev
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # round 2: the rogue's turn, not ready
    assert not any(e[0] == "landed" for e in ev)
    b, _ = step(b, ("end",))                                 # the dummy
    assert b.active.id == 0 and b.unit(0).cast_ready         # the mage holds it: ready now
    assert [a for a in legal(b) if a[0] == "use"] == []      # and casts nothing else
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))                                # round 3: the rogue's turn ends
    assert ("landed", 0, "wave", (4, 4)) in ev and b.unit(2).hp == 9 - 3
    assert b.active.id == 2                                  # ... before the dummy can move


def test_a_tied_spell_lands_at_once_when_its_ally_falls_after_it_is_ready():
    b = new_battle([(MAGE, 0, (0, 0)), (FAST, 0, (4, 3)), (DUMMY, 1, (4, 4))],
                   rules=Rules(opportunity=False), power=1)   # the rogue, the mage, the dummy
    b, _ = step(b, ("end",))
    b, _ = step(b, ("use", "wave", 2, 1))
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))                                 # the dummy
    b, _ = step(b, ("end",))                                 # round 2: the rogue, not ready
    b, _ = step(b, ("end",))                                 # the mage: ready, held
    b = replace(b, units=tuple(replace(u, hp=1) if u.id == 1 else u for u in b.units))
    b, ev = step(b, ("use", "hit", 1))                       # the dummy kills the rogue
    assert ("died", 1) in ev and ("landed", 0, "wave", (4, 4)) in ev and b.unit(2).hp == 9 - 3


def test_a_tied_spell_whose_ally_falls_before_it_is_ready_lands_as_usual():
    b = tied_battle()
    b, _ = step(b, ("use", "wave", 2, 1))
    b = replace(b, units=tuple(replace(u, hp=1, pos=(4, 3)) if u.id == 1 else u for u in b.units))
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))                                 # round 2: the rogue
    b, ev = step(b, ("use", "hit", 1))
    assert ("died", 1) in ev and b.unit(0).cast_after is None
    b, ev = step(b, ("end",))                                # the mage's turn: it lands
    assert ("landed", 0, "wave", (4, 4)) in ev


def test_a_cell_spell_is_aimed_at_any_cell_in_range_even_an_empty_one():
    wave = replace(WAVE, target="cell")
    mage = UnitSpec("mage", 3, 3, 20, (wave,))
    b = new_battle([(mage, 0, (0, 0)), (DUMMY, 1, (5, 2)), (DUMMY, 1, (6, 6))], power=1)
    assert ("use", "wave", (4, 2)) in legal(b) and ("use", "wave", (5, 2)) not in legal(b)  # range 4
    assert ("use", "wave", (4, 2), 1) not in legal(b)        # tied only to an ally, none here
    b, ev = step(b, ("use", "wave", (4, 2)))
    assert ("cast", 0, "wave", (4, 2)) in ev and b.unit(0).focus is None
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    b, ev = step(b, ("end",))
    assert ("landed", 0, "wave", (4, 2)) in ev
    assert b.unit(1).hp == 9 - 3 and b.unit(2).hp == 9      # on the square's edge, and outside

# --- stances (game_system/tactics/rules/gart_stances.md): the shield halves, the blow level ----------
SWORD = Ability("sword", 20)
BLOCK = Ability("block", target="self", stance="defense")
TAUNT = Ability("challenge", target="self", stance="attack", taunt=2)
GART = UnitSpec("knight", 80, 3, 10, (SWORD, BLOCK, TAUNT), stances=True)
BITER = UnitSpec("biter", 400, 3, 1, (Ability("bite", 20),), script="nearest")
STILL = UnitSpec("still", 400, 3, 1, (Ability("nip", 1),), script="guard")    # never steps away


def stand(b, uid, **kw):
    return replace(b, units=tuple(replace(u, **kw) if u.id == uid else u for u in b.units))


def gart_turn(b, *actions):
    """Gart's actions, his turn's end and the foe's answer; (battle, Gart's events)."""
    events = []
    for a in actions + (("end",),):
        b, ev = step(b, a)
        events += ev
    while b.winner is None and b.active.id != 0:
        b, _ = step(b, scripted_action(b))
    return b, events


def test_the_shield_halves_every_blow_and_never_breaks():
    b = battle((GART, 0, (5, 5)), (BITER, 1, (6, 5)))
    assert b.unit(0).stance is None and b.unit(0).level == 0
    b, _ = step(b, ("use", "block", 0))
    assert b.unit(0).stance == "defense" and ("use", "block", 0) not in legal(b)
    b, _ = step(b, ("end",))
    for hp in (70, 60, 50):                                 # as long as he stands there
        b, ev = step(b, ("use", "bite", 0))
        assert ("blocked", 0, 10) in ev and ("hit", 1, "bite", 0, 10) in ev
        assert b.unit(0).hp == hp and b.unit(0).stance == "defense"
        b, _ = step(b, ("end",))
        b, _ = step(b, ("end",))


def test_blows_grow_by_a_quarter_a_level_up_to_the_third():
    b = battle((GART, 0, (5, 5)), (STILL, 1, (6, 5)))
    dealt = []
    for _ in range(5):
        b, ev = gart_turn(b, ("use", "sword", 1))
        dealt.append(next(e[4] for e in ev if e[0] == "hit"))
    assert dealt == [20, 25, 30, 35, 35]                    # plain, then levels 1, 2, 3, 3
    assert b.unit(0).stance == "attack" and b.unit(0).level == 3


def test_a_blow_from_the_defense_is_plain_and_leaves_no_stance():
    b = battle((GART, 0, (5, 5)), (STILL, 1, (6, 5)))
    b, _ = gart_turn(b, ("use", "block", 0))
    b, ev = gart_turn(b, ("use", "sword", 1))
    assert ("hit", 0, "sword", 1, 20) in ev and ("stance", 0, None) in ev
    assert b.unit(0).stance is None and b.unit(0).level == 0
    b, ev = gart_turn(b, ("use", "sword", 1))               # a plain blow again, into the attack
    assert ("hit", 0, "sword", 1, 20) in ev and b.unit(0).level == 1


def test_the_block_burns_the_level_whole():
    b = stand(battle((GART, 0, (5, 5)), (STILL, 1, (6, 5))), 0, stance="attack", level=3)
    b, ev = step(b, ("use", "block", 0))
    assert ("level", 0, 0) in ev and b.unit(0).stance == "defense" and b.unit(0).level == 0


def test_a_turn_with_no_blow_takes_one_level_off_and_from_the_first_the_stance():
    b = stand(battle((GART, 0, (5, 5)), (STILL, 1, (9, 5))), 0, stance="attack", level=3)
    seen = []
    for _ in range(4):
        b, _ = gart_turn(b)
        seen.append((b.unit(0).stance, b.unit(0).level))
    assert seen == [("attack", 2), ("attack", 1), (None, 0), (None, 0)]


def test_the_challenge_never_touches_the_level():
    def after(stance, level):
        b = stand(battle((GART, 0, (5, 5)), (STILL, 1, (6, 5))), 0, stance=stance, level=level)
        b, _ = gart_turn(b, ("use", "challenge", 0))        # the turn's end takes no level either
        return b.unit(0).stance, b.unit(0).level
    assert after(None, 0) == ("attack", 1) and after("defense", 0) == ("attack", 1)
    assert after("attack", 1) == ("attack", 1) and after("attack", 3) == ("attack", 3)


def test_opportunity_hits_not_from_the_defense_and_always_plain():
    def leave(stance, level=0):
        b = battle((BITER, 1, (5, 5)), (GART, 0, (6, 5)), focus={0: 1})
        b = stand(b, 1, stance=stance, level=level)
        b = replace(b, queue=(0, 1), mp=2 * BITER.move)      # the biter moves
        b, ev = step(b, ("move", "left"), check=False)
        return [e for e in ev if e[0] == "opportunity"], b.unit(1).stance, b.unit(1).level
    assert leave("attack", 3) == ([("opportunity", 1, "sword", 0, 20)], "attack", 3)   # no bonus, no level
    assert leave(None) == ([("opportunity", 1, "sword", 0, 20)], None, 0)
    assert leave("defense")[0] == []


def test_an_opportunity_hit_doesnt_save_the_level():
    b = battle((GART, 0, (6, 5)), (BITER, 1, (5, 5)))
    b = stand(b, 0, stance="attack", level=2)
    b, _ = step(b, ("end",))                                # no blow of his own: one level off
    assert b.unit(0).level == 1
    b = replace(b, mp=2 * BITER.move)
    b, ev = step(b, ("move", "left"), check=False)          # the biter leaves: a hit as it goes
    assert any(e[0] == "opportunity" for e in ev) and b.unit(0).level == 1
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))                                # and again none of his own
    assert b.unit(0).stance is None and b.unit(0).level == 0


def test_the_challenge_turns_every_enemy_near_and_takes_the_attack_stance():
    b = battle((GART, 0, (5, 5)), (BITER, 1, (7, 5)), (BITER, 1, (5, 7)), (BITER, 1, (9, 5)))
    b, ev = step(b, ("use", "challenge", 0))
    assert b.unit(0).stance == "attack"
    assert [u.focus for u in b.units[1:]] == [0, 0, None]   # the third is 4 away


def test_a_raised_shield_halves_a_friends_spell_too():
    b = battle((MAGE, 0, (3, 5)), (GART, 0, (6, 5)), (DUMMY, 1, (7, 5)))
    b = stand(b, 1, stance="defense")
    hp = b.unit(2).hp
    b, _ = step(b, ("use", "wave", 2))
    for _ in range(3):                                      # mage, knight, dummy: the wave lands
        b, _ = step(b, ("end",))
    assert b.unit(2).hp == hp - 2
    assert b.unit(1).hp == 80 - 1 and b.unit(1).stance == "defense"   # half of the wave's 2


# --- Rhen's wait and slip, the challenge that isn't heeded twice (RULES_HISTORY.md §14) -----------
DAGGER = Ability("dagger", 1, hits=2)
BOW = Ability("bow", 1, range=5)
WAIT = Ability("wait", target="self", wait=True, group="trick")
SLIP = Ability("slip", target="self", slip=True, group="trick")
REN = UnitSpec("rogue", 3, 5, 15, (DAGGER, BOW, WAIT, SLIP))


def test_waiting_goes_to_the_end_of_this_round_and_back_to_its_place_the_next():
    b = battle((REN, 0, (1, 1)), (GART, 0, (1, 5)), (BITER, 1, (12, 8)))
    b, ev = step(b, ("use", "wait", 0))
    assert b.active.id == 1 and b.queue == (1, 2, 0) and ("used", 0, "wait", 0) in ev
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    assert b.active.id == 0 and b.mp == 10 and b.round == 1        # his turn, whole, at the end
    assert ("use", "wait", 0) not in legal(b)                      # spent: no blow since
    b, _ = step(b, ("end",))
    assert b.round == 2 and b.active.id == 0                       # first again


def test_waiting_only_before_anything_is_done_and_never_as_the_last_in_the_round():
    b = battle((REN, 0, (1, 1)), (BITER, 1, (12, 8)))
    b, _ = step(b, ("move", "right"))
    assert ("use", "wait", 0) not in legal(b)
    b = battle((BITER, 1, (12, 8)), (REN, 0, (1, 1)))
    b = replace(b, queue=(1,))                                     # the last one left this round
    assert ("use", "wait", 1) not in legal(b)


def test_a_melee_blow_gives_the_trick_back_a_shot_does_not():
    def spent():
        b = battle((REN, 0, (5, 5)), (BITER, 1, (6, 5)))
        return replace(b, units=tuple(replace(u, trick=False) if u.id == 0 else u
                                      for u in b.units))
    b, _ = step(spent(), ("use", "bow", 1))
    assert not b.unit(0).trick
    b, _ = step(spent(), ("use", "dagger", 1))
    assert b.unit(0).trick


def test_a_slip_is_a_dash_with_no_blows_as_he_leaves_and_spends_the_trick():
    def leave(first):
        b = battle((REN, 0, (5, 5)), (BITER, 1, (6, 5)))
        if first:
            b, _ = step(b, first)
        b, ev = step(b, ("move", "left"))
        return b, [e for e in ev if e[0] == "opportunity"]
    b, hits = leave(("use", "slip", 0))
    assert hits == [] and b.mp == 18 and b.acted and not b.unit(0).trick
    assert leave(("dash",))[1] != []                               # a plain dash: they hit
    assert leave(None)[1] != []


def test_one_trick_for_both_wait_and_slip():
    b = battle((REN, 0, (1, 1)), (GART, 0, (1, 5)), (BITER, 1, (12, 8)))
    b, _ = step(b, ("use", "wait", 0))
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    assert b.active.id == 0
    assert ("use", "slip", 0) not in legal(b)                      # spent on the wait


def test_a_challenge_closes_the_enemy_to_challenges_and_only_the_sword_opens_it_again():
    sword = Ability("sword", 2, exposes=True)
    gart = UnitSpec("knight", 8, 3, 10, (sword, BLOCK, TAUNT), stances=True)
    b = battle((gart, 0, (5, 5)), (BITER, 1, (6, 5)), (REN, 0, (7, 5)))
    assert b.unit(1).taunt_open                                     # everyone starts open
    b = replace(b, queue=(0, 1, 2), mp=2 * gart.move)                  # the knight first, for the test
    b, _ = step(b, ("use", "challenge", 0))
    assert b.unit(1).focus == 0 and not b.unit(1).taunt_open
    b = replace(b, units=tuple(replace(u, focus=2) if u.id == 1 else u for u in b.units))
    b = replace(b, acted=False)
    b, ev = step(b, ("use", "challenge", 0))
    assert ("unmoved", 1, 0) in ev and b.unit(1).focus == 2       # closed
    b, _ = step(b, ("end",))
    b, _ = step(b, ("end",))
    b, _ = step(b, ("use", "dagger", 1))                           # Rhen's dagger doesn't open it
    assert not b.unit(1).taunt_open
    b = replace(b, queue=(0,) + tuple(i for i in b.queue if i != 0), acted=False, mp=2 * gart.move)
    b, _ = step(b, ("use", "sword", 1))                            # the sword does
    assert b.unit(1).taunt_open


def test_the_finisher_doesnt_chase_what_it_cant_catch():
    troll = UnitSpec("troll", 20, 3, 12, (Ability("club", 1),), script="finisher")
    knight = UnitSpec("knight", 8, 3, 10, (SWORD,))
    rogue = UnitSpec("rogue", 3, 5, 15, (DAGGER,))
    # it attends to the rogue, far away; the knight is three steps off: it goes for the knight
    b = battle((knight, 0, (5, 4)), (rogue, 0, (14, 8)), (troll, 1, (9, 4)), focus={2: 1})
    b = replace(b, queue=(2, 0, 1), mp=6)
    assert finisher(b) == ("move", "left")
    # nobody in reach this turn: it keeps after the rogue
    b = battle((knight, 0, (0, 0)), (rogue, 0, (14, 8)), (troll, 1, (7, 4)), focus={2: 1})
    b = replace(b, queue=(2, 0, 1), mp=6)
    assert finisher(b) in (("move", "right"), ("move", "down"))


def test_a_rally_moves_allies_near_up_the_next_rounds_queue_only():
    shout = Ability("challenge", target="self", stance="attack", taunt=2, rally=10)
    gart = UnitSpec("knight", 8, 3, 10, (SWORD, shout), stances=True)
    slow = UnitSpec("monk", 5, 3, 1, (DAGGER,))
    far = UnitSpec("mage", 3, 3, 2, (DAGGER,))
    b = battle((gart, 0, (5, 5)), (slow, 0, (5, 6)), (far, 0, (0, 0)), (BITER, 1, (12, 8)))
    assert b.queue == (0, 2, 1, 3)
    b, ev = step(b, ("use", "challenge", 0))
    assert ("rallied", 1, 0, 10) in ev and b.unit(2).rallied == 0
    for _ in range(4):
        b, _ = step(b, ("end",))
    assert b.round == 2 and b.queue == (1, 0, 2, 3)               # the monk goes first
    for _ in range(4):
        b, _ = step(b, ("end",))
    assert b.round == 3 and b.queue == (0, 2, 1, 3)               # one round only


def test_a_shock_to_spirit_from_a_fallen_ally_is_said_aloud():
    wolf = UnitSpec("wolf", 1, 4, 14, (Ability("bite", 1),), script="nearest", fear=1.0)
    b = battle((GART, 0, (5, 5)), (wolf, 1, (6, 5)), (wolf, 1, (7, 5)))
    b = replace(b, queue=(0, 1, 2), mp=2 * GART.move)                 # the knight first, for the test
    b, ev = step(b, ("use", "sword", 1))
    assert ("died", 1) in ev and ("shaken", 2, 1, 20.0, "near") in ev    # grief: 20 by default


def test_line_of_sight_a_blocked_cell_between_stops_a_shot_and_a_spell():
    """Rules(line_of_sight): a blocked cell on the line from the shooter to the target stops a
    bow and a spell on a cell; a line that only grazes a blocked corner, a blow next door, and a
    board without the rule are not stopped."""
    from tactics.core import can_use, clear_line
    archer, wolf, mage = spec(CFG, "bowman"), spec(CFG, "wolf"), spec(CFG, "mage")
    bow, wave = CFG.abilities["bow"], CFG.abilities["fire_wave"]
    wall = [(2, 3)]
    sight = Rules(line_of_sight=True)
    b = new_battle([(archer, 0, (0, 3)), (mage, 0, (0, 5)), (wolf, 1, (4, 3))], rules=sight, blocked=wall)
    shooter, caster, target = b.units
    assert not can_use(b, shooter, bow, target)
    assert can_use(replace(b, rules=Rules()), shooter, bow, target)          # without the rule
    assert not clear_line(b, (0, 3), (4, 3)) and not clear_line(b, (0, 3), (4, 2)) and clear_line(b, (0, 3), (4, 1))
    assert clear_line(b, (1, 2), (3, 4)) is False                           # through the middle of (2, 3)
    assert clear_line(b, (1, 4), (2, 3)) and clear_line(b, (1, 2), (3, 2))  # its own cell; beside it
    assert clear_line(new_battle([(archer, 0, (0, 0)), (wolf, 1, (2, 2))], blocked=[(1, 0)]), (0, 0), (2, 2))   # grazes a corner
    assert can_use(b, caster, wave, (4, 5)) and not can_use(b, caster, wave, (4, 1))


# --- healing: a hurt friend in reach or the healer itself, each once a battle ---------------------

def test_healing_gives_health_back_once_to_each_friend_and_never_above_the_full():
    heal = Ability("heal", target="ally", heal=3, once=True)
    monk = UnitSpec("monk", 9, 3, 12, (heal,))
    friend = UnitSpec("friend", 8, 3, 10, (Ability("hit", 1),))
    b = new_battle([(monk, 0, (0, 0)), (friend, 0, (1, 0)), (DUMMY, 1, (5, 5))], rules=Rules(opportunity=False))
    assert not any(a[0] == "use" for a in legal(b))          # nobody is hurt
    b = replace(b, units=tuple(replace(u, hp=u.hp - (2 if u.id == 1 else 4 if u.id == 0 else 0)) for u in b.units))
    assert ("use", "heal", 0) in legal(b) and ("use", "heal", 1) in legal(b) and ("use", "heal", 2) not in legal(b)
    b, ev = step(b, ("use", "heal", 1))
    assert ("healed", 0, 1, 2) in ev and b.unit(1).hp == 8 and b.unit(1).healed   # not above the full
    for _ in range(3):
        b, _ = step(b, ("end",))
    b = replace(b, units=tuple(replace(u, hp=u.hp - 1) if u.id == 1 else u for u in b.units))
    assert ("use", "heal", 1) not in legal(b)                # the friend has had its healing
    b, ev = step(b, ("use", "heal", 0))                      # the healer itself
    assert ("healed", 0, 0, 3) in ev and b.unit(0).hp == 8
