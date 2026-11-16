"""The tactical core against the examples and rules in tempo_system.md."""
import random

import pytest

from tactics.core import ActionSpec as A, UnitSpec as U, legal, new_battle, step
from tactics.units import SPECS

HERO = SPECS["hero"]                     # Stamina 120, Tempo 50, jab 30, heavy 100
DUMMY = U("dummy", hp=99, stamina=0, tempo=0, poise=99)          # waits without giving time
E40 = U("e40", hp=99, stamina=40, tempo=40, poise=99)            # gives 40 when it waits
E30 = U("e30", hp=99, stamina=30, tempo=30, poise=99)


def play(b, *actions):
    events = []
    for a in actions:
        b, ev = step(b, a)
        events += ev
    return b, events


def pending_left(b, uid):
    p = b.unit(uid).pending
    return None if p is None else p.left


def kinds(events, *names):
    return [e for e in events if e[0] in names]


# --- §3.2, §5.1: move 2 cells and start a heavy attack --------------------------------------
def heavy_started():
    # hero 0 at (1,4); enemies 1 and 2 (Tempo 40 each) at (4,4) and (10,4)
    b = new_battle([(HERO, 0, (1, 4)), (E40, 1, (4, 4)), (E40, 1, (10, 4))])
    return play(b, ("activate", 0), ("move", (1, 0)), ("move", (1, 0)), ("attack", "heavy", 1))


def test_stamina_limits_what_can_start():
    b = new_battle([(HERO, 0, (1, 4)), (E40, 1, (5, 4))])
    b, _ = play(b, ("activate", 0), ("move", (1, 0)), ("move", (1, 0)), ("move", (1, 0)))
    assert ("attack", "heavy", 1) not in legal(b)        # 120 - 30 spent = 90 < 100
    assert ("attack", "jab", 1) in legal(b)


def test_heavy_attack_goes_pending_with_70_left():
    b, ev = heavy_started()
    assert pending_left(b, 0) == 70                      # 20 moving + 30 of the attack
    assert b.side == 1 and b.active is None              # Tempo used up: activation and phase end


def test_enemy_activations_move_it_on_and_it_lands_after_the_second():
    b, _ = heavy_started()
    b, ev = play(b, ("wait", 1))
    assert pending_left(b, 0) == 30                      # 70 - 40
    assert not kinds(ev, "hit")
    b, ev = play(b, ("wait", 2))
    assert pending_left(b, 0) is None
    assert ("hit", 0, 1, "heavy", 10, 6) in ev
    assert ev.index(("activation_end", 2)) < ev.index(("hit", 0, 1, "heavy", 10, 6))


# --- §3.2: available Stamina = base - Tempo spent in this activation ----------------------
def test_stamina_formula_after_finishing_pending_work():
    spec = U("s", hp=20, stamina=100, tempo=50, poise=9, actions=(
        A("big", work=90), A("sixty", work=60), A("seventy", work=70)))
    b = new_battle([(spec, 0, (1, 1)), (DUMMY, 1, (2, 1))])
    b, _ = play(b, ("activate", 0), ("attack", "big", 1))
    assert pending_left(b, 0) == 40
    b, _ = play(b, ("wait", 1))                          # Tempo 0: nothing moves on
    b, ev = play(b, ("activate", 0))
    assert ("hit", 0, 1, "big", 0, 0) in ev              # 40 of 50 Tempo finish it at once
    assert b.unit(0).spent == 40
    assert ("attack", "sixty", 1) in legal(b)            # 100 - 40 = 60
    assert ("attack", "seventy", 1) not in legal(b)
    b, _ = play(b, ("attack", "sixty", 1))
    assert pending_left(b, 0) == 50                      # 10 now, 50 pending


def test_own_tempo_resolves_at_once_and_the_rest_can_be_used():
    b = new_battle([(HERO, 0, (1, 4)), (E40, 1, (2, 4))])
    b, ev = play(b, ("activate", 0), ("attack", "jab", 1))
    assert ("hit", 0, 1, "jab", 3, 2) in ev and b.active == 0
    b, _ = play(b, ("move", (0, 1)), ("move", (0, 1)))   # 30 + 20 = 50
    assert b.unit(0).cell == (1, 6) and b.side == 1


# --- §5.2: time isn't banked; allies don't move each other on -------------------------------
def test_time_is_not_banked():
    b = new_battle([(HERO, 0, (1, 4)), (HERO, 1, (2, 4))])
    b, _ = play(b, ("wait", 0))                          # 50 Tempo for nothing: no pending yet
    b, _ = play(b, ("activate", 1), ("attack", "heavy", 0))
    assert pending_left(b, 1) == 50


def test_allies_do_not_move_each_other_on():
    b = new_battle([(HERO, 0, (1, 4)), (HERO, 0, (1, 2)), (E40, 1, (2, 4))])
    b, _ = play(b, ("activate", 0), ("attack", "heavy", 2))
    assert pending_left(b, 0) == 50
    b, _ = play(b, ("wait", 1))
    assert pending_left(b, 0) == 50


# --- §5.2: sting and get out; the zone is fixed; allies in it get hit ----------------------------
def test_sting_and_get_out_of_a_telegraphed_sweep():
    knight = SPECS["knight"]                             # sweep 120, Tempo 70 -> 50 pending
    b = new_battle([(knight, 0, (5, 4)), (E30, 0, (4, 3)),
                    (HERO, 1, (6, 4)), (HERO, 1, (5, 5))], first=0)
    b, _ = play(b, ("activate", 0), ("area", "sweep", None))
    assert pending_left(b, 0) == 50
    b, _ = play(b, ("pass", 1))                          # ally stays in the zone
    # hero 2 jabs (resolves now, before the sweep) and steps out; its Tempo finishes the sweep
    b, ev = play(b, ("activate", 2), ("attack", "jab", 0), ("move", (1, 0)), ("move", (1, 0)))
    hits = kinds(ev, "hit")
    assert hits[0] == ("hit", 2, 0, "jab", 3, 2)         # the one whose activation it is hits first
    assert b.unit(2).cell == (8, 4) and b.unit(2).hp == HERO.hp
    assert ("hit", 0, 3, "sweep", 12, 8) in hits         # hero 3 never left the zone
    assert ("hit", 0, 1, "sweep", 12, 8) in hits         # nor did the knight's ally


# --- §7: stagger interrupts, costs the next activation, then Poise recovers ----------------
def test_stagger_interrupts_and_costs_the_next_activation():
    knight = SPECS["knight"]
    basher = U("basher", hp=20, stamina=100, tempo=50, poise=9, actions=(
        A("bash", work=40, dmg=1, poise_dmg=10),))
    b = new_battle([(knight, 0, (5, 4)), (basher, 1, (6, 4))])
    b, _ = play(b, ("activate", 0), ("area", "sweep", None))
    b, ev = play(b, ("activate", 1), ("attack", "bash", 0))
    assert ("interrupted", 0, "sweep") in ev and ("staggered", 0) in ev
    b, ev = play(b, ("done",))
    assert not [e for e in ev if e[0] == "hit" and e[3] == "sweep"]
    assert ("skipped", 0) in ev and b.side == 1          # the knight's phase passes with no time
    b, ev = play(b, ("wait", 1))
    assert b.side == 0 and b.unit(0).poise == knight.poise
    assert ("activate", 0) in legal(b)


# --- §4: Act, Wait, Pass ---------------------------------------------------------------------
def test_turns_go_by_initiative():
    quick = U("quick", hp=9, stamina=60, tempo=60, poise=9)
    eager = U("eager", hp=9, stamina=20, tempo=20, poise=9, initiative=99)
    b = new_battle([(HERO, 0, (1, 1)), (quick, 0, (1, 3)), (eager, 0, (1, 5)), (HERO, 1, (9, 1))])
    assert legal(b)[0] == ("activate", 2)                # Initiative 99 beats Tempo 60 and 50
    b, _ = play(b, ("pass", 2))
    assert legal(b)[0] == ("activate", 1)                # then Tempo 60
    b, _ = play(b, ("pass", 1))
    assert legal(b)[0] == ("activate", 0)


def test_the_last_in_line_may_pass_only_if_someone_went():
    b = new_battle([(HERO, 0, (1, 1)), (HERO, 0, (1, 3)), (HERO, 1, (2, 1))])
    b, _ = play(b, ("pass", 0))
    assert ("pass", 1) not in legal(b)                   # nobody went: its Tempo must move time
    assert ("wait", 1) in legal(b)

    b = new_battle([(HERO, 0, (1, 1)), (HERO, 0, (1, 3)), (HERO, 1, (2, 1))])
    b, _ = play(b, ("wait", 0))
    assert ("pass", 1) in legal(b)                       # someone went: it may end for free
    b, ev = play(b, ("pass", 1))
    assert b.side == 1 and not kinds(ev, "progressed")


def test_pass_gives_no_time_but_wait_gives_full_tempo():
    b = new_battle([(HERO, 0, (1, 4)), (HERO, 1, (2, 4)), (HERO, 1, (2, 6))])
    b, _ = play(b, ("activate", 0), ("attack", "heavy", 1))
    assert pending_left(b, 0) == 50
    b, _ = play(b, ("pass", 1))
    assert pending_left(b, 0) == 50
    b, ev = play(b, ("wait", 2))
    assert ("hit", 0, 1, "heavy", 10, 6) in ev


def test_a_committed_unit_cannot_wait_or_pass_it_must_carry_on():
    b = new_battle([(HERO, 0, (1, 4)), (HERO, 0, (1, 2)), (DUMMY, 1, (2, 4))])
    b, _ = play(b, ("activate", 0), ("attack", "heavy", 2), ("wait", 1), ("wait", 2))
    assert pending_left(b, 0) == 50
    assert legal(b) == [("activate", 0)]                 # its turn: no Wait, no Pass
    b, ev = play(b, ("activate", 0))
    assert ("hit", 0, 2, "heavy", 10, 6) in ev           # its Tempo goes on the attack


def test_melee_and_line_attacks_go_diagonal_movement_does_not():
    b = new_battle([(SPECS["wolf"], 0, (5, 4)), (HERO, 1, (6, 5))])
    b, _ = play(b, ("activate", 0))
    assert ("attack", "bite", 1) in legal(b)
    assert ("area", "leap", (1, 1)) in legal(b)
    assert {a[1] for a in legal(b) if a[0] == "move"} == {(1, 0), (-1, 0), (0, 1), (0, -1)}


# --- §6.1: one step can go pending; the unit stays put and stops if the cell is taken -----------
def test_pending_step_stays_put_and_stops_if_taken():
    walker = U("walker", hp=10, stamina=100, tempo=45, poise=9)
    b = new_battle([(walker, 0, (0, 0)), (E40, 1, (6, 1))])
    b, _ = play(b, ("activate", 0), *[("move", (1, 0))] * 5)
    assert b.unit(0).cell == (4, 0) and pending_left(b, 0) == 5
    assert b.at((4, 0)).id == 0
    b, ev = play(b, ("activate", 1), ("move", (0, -1)), ("move", (-1, 0)))   # E40 takes (5, 0)
    assert not kinds(ev, "stopped")                      # the step lands when E40's activation ends
    b, ev = play(b, ("done",))
    assert ("stopped", 0, (5, 0)) in ev and b.unit(0).cell == (4, 0)


# --- whole battles ------------------------------------------------------------------------------
def test_kill_ends_the_battle():
    weak = U("weak", hp=3, stamina=0, tempo=0, poise=9)
    b = new_battle([(HERO, 0, (1, 1)), (weak, 1, (2, 1))])
    b, ev = play(b, ("activate", 0), ("attack", "jab", 1))
    assert ("won", 0) in ev and legal(b) == []


def random_battle(seed, steps=3000):
    rng = random.Random(seed)
    b = new_battle([(SPECS["knight"], 0, (2, 4)), (SPECS["rogue"], 0, (2, 2)),
                    (SPECS["wolf"], 1, (9, 4)), (SPECS["hero"], 1, (9, 6))],
                   blocked={(6, 4), (6, 5), (7, 2)})
    log = []
    for _ in range(steps):
        options = legal(b)
        if not options:
            break
        before = b
        snapshot = [(u.cell, u.hp, u.pending) for u in before.units]
        b, ev = step(b, rng.choice(options))
        assert snapshot == [(u.cell, u.hp, u.pending) for u in before.units]   # step never mutates
        log += ev
    return b, log


@pytest.mark.parametrize("seed", range(30))
def test_random_play_is_legal_and_deterministic(seed):
    b1, log1 = random_battle(seed)
    b2, log2 = random_battle(seed)
    assert log1 == log2
    for u in b1.units:
        assert 0 <= u.hp <= u.spec.hp and 0 <= u.poise <= u.spec.poise
        assert u.spent <= u.spec.tempo
    cells = [u.cell for u in b1.units if u.alive]
    assert len(cells) == len(set(cells))
