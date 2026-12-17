"""Battle logs: a battle written down plays back exactly, on its own data, and can be taken over."""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from game.battle import BattleScreen  # noqa: E402
from tactics import replay  # noqa: E402
from tactics.agents import Planner, play_battle  # noqa: E402
from tactics.config import apply_params, build, load, load_arena  # noqa: E402
from tactics.core import range_dist  # noqa: E402


def board(b):
    return [(u.id, u.pos, u.hp, u.stance, u.level, u.focus) for u in b.units], b.winner, b.round


def test_a_logged_battle_plays_back_to_the_same_end(tmp_path):
    cfg, key, _ = load_arena(load(), "troll_glade", "troll_sacrifice")
    actions = []
    end, _ = play_battle(build(cfg, key, 3), Planner(1), 30, actions)
    path = replay.save(tmp_path / "x.json", replay.record(cfg, key, 3, note="test"), actions, end)
    assert board(replay.play(path)) == board(end)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["result"] == {"winner": end.winner, "round": end.round}


def test_a_log_keeps_its_own_numbers_when_the_data_changes(tmp_path):
    cfg, key, _ = load_arena(load(), "troll_glade", "troll_sacrifice")
    actions = []
    end, _ = play_battle(build(cfg, key), Planner(1), 30, actions)
    path = replay.save(tmp_path / "x.json", replay.record(cfg, key, 0), actions, end)
    tuned = apply_params(cfg, {"troll.hp": 99, "sword.damage": 1})
    assert tuned.units["troll"]["hp"] == 99                  # the data moved on ...
    assert board(replay.play(path)) == board(end)            # ... the log didn't


def test_the_screen_logs_a_battle_and_plays_it_back(tmp_path):
    g = BattleScreen("duel_close", 0, lang="uk", watch=True, log_dir=tmp_path)
    while g.b.winner is None and g.b.round < 30:
        g.update(0, instant=True)
    logs = list(tmp_path.glob("*.json"))
    assert g.b.winner is not None and len(logs) == 1
    r = BattleScreen("duel_close", lang="uk", replay_from=logs[0])
    assert not r.human_turn()                                # nobody plays while it rolls
    r.update(0, instant=True)
    assert board(r.b) == board(g.b)


def test_pause_step_and_take_over(tmp_path):
    g = BattleScreen("duel_close", 0, lang="uk", watch=True, log_dir=tmp_path)
    while g.b.winner is None and g.b.round < 30:
        g.update(0, instant=True)
    r = BattleScreen("duel_close", lang="uk", replay_from=next(tmp_path.glob("*.json")))
    r.press("circle")                                        # pause
    r.update(1.0)
    assert r.cursor == 0
    r.press("cross")                                         # one action
    assert r.cursor == 1
    r.press("r1")                                            # the rest of the round
    assert r.b.round == 2 or r.b.winner is not None
    r.press("l1")                                            # take over
    assert r.tape is None
    if r.b.active is not None and r.b.active.spec.script is None:
        assert r.human_turn()


def test_up_and_down_change_the_replay_speed(tmp_path):
    g = BattleScreen("duel_close", 0, lang="uk", watch=True, log_dir=tmp_path)
    while g.b.winner is None and g.b.round < 30:
        g.update(0, instant=True)
    r = BattleScreen("duel_close", lang="uk", replay_from=next(tmp_path.glob("*.json")))
    start = r.speed
    r.press("up")
    assert r.speed == start + 1 and r.cursor == 0             # faster, nothing played
    r.press("down")
    r.press("down")
    assert r.speed == start - 1


def test_a_cell_spell_is_aimed_with_the_d_pad_and_tied_with_l1_r1():
    g = BattleScreen("duel_close", lang="uk", stats="kael_rhen_wolves")
    while g.b.active.spec.kind != "mage":
        g.press("r1")
        g.press("cross")
        g.update(0, instant=True)
    g.press("square")                                        # the fire wave
    start = g.aimed()
    mage = g.b.active                                        # an enemy in range, else his own cell
    near = [e.pos for e in g.b.units if e.side and range_dist(g.b, e.pos, mage.pos) <= 4]
    assert start[2] in (near or [mage.pos])
    g.press("left")
    assert g.aimed()[2] == (start[2][0] - 1, start[2][1])
    g.press("r1")
    a = g.aimed()
    assert len(a) == 4 and g.b.unit(a[3]).spec.kind == "rogue"
    g.press("cross")
    assert any(u.casting and u.cast_after == a[3] for u in g.b.units)


def test_a_folder_of_logs_is_browsed_with_the_pad(tmp_path):
    for seed in (0, 1):                                      # two battles, two logs (a folder each:
        g = BattleScreen("duel_close", seed, lang="uk", watch=True,   # names are stamped to the second)
                         log_dir=tmp_path / str(seed))
        while g.b.winner is None and g.b.round < 30:
            g.update(0, instant=True)
    logs = sorted(tmp_path.rglob("*.json"))
    assert len(logs) == 2
    r = BattleScreen("duel_close", lang="uk", playlist=logs)
    assert r.at == 0 and r.tape is not None
    r.press("r2")                                            # the next log, any time
    assert r.at == 1 and r.cursor == 0
    r.press("l2")
    assert r.at == 0
    r.update(0, instant=True)                                # played to its end
    assert r.b.winner is not None
    r.press("r1")                                            # at the end: R1 the next one
    assert r.at == 1 and r.b.winner is None
    r.press("triangle")                                      # the list
    assert r.picking == 1
    r.press("up")
    r.press("cross")
    assert r.at == 0 and r.picking is None and r.cursor == 0
    r.update(0, instant=True)
    r.press("cross")                                         # at the end: Cross plays it again
    assert r.at == 0 and r.cursor == 0 and r.b.winner is None
