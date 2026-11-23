"""The overnight sweep's pieces: overrides, goals, picking configs for the strong player."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from sweep import configure, distance, pick_for_b, play  # noqa: E402
from tactics.config import build, load  # noqa: E402


def test_overrides_reach_units_and_abilities():
    cfg = configure(load(), {"troll.hp": 20, "club.damage": 3, "troll.script": "steady"})
    b = build(cfg, "knight_rogue_vs_troll", 0)
    troll = next(u for u in b.units if u.spec.kind == "troll")
    assert troll.hp == 20 and troll.spec.ability("club").damage == 3 and troll.spec.script == "steady"


def test_distance_is_zero_only_when_every_goal_is_met():
    used = {k: 1.0 for k in ("knight.sword", "knight.challenge", "knight.block", "rogue.backstab", "rogue.dagger",
                             "rogue.bow")}
    good = {"win": 0.9, "rounds": 8.0, "costly": 0.3, "used": used}
    assert distance(good) == 0
    assert distance({**good, "win": 1.0}) > 0 and distance({**good, "used": {}}) > 0


def test_picking_spreads_over_script_and_initiative():
    rs = [{"params": {"troll.script": s, "troll.initiative": i}, "win": w, "rounds": 7}
          for s in ("brute", "steady") for i in (8, 12) for w in (0.5, 0.6, 0.95)]
    picked = pick_for_b(rs, 4, ("troll.script", "troll.initiative"))
    assert len(picked) == 4
    assert {(r["params"]["troll.script"], r["params"]["troll.initiative"]) for r in picked} == {
        ("brute", 8), ("brute", 12), ("steady", 8), ("steady", 12)}


def test_play_summarises_battles():
    r = play(({"troll.hp": 4}, "weak", 2, "knight_rogue_vs_troll"))
    assert r["n"] == 2 and 0 <= r["win"] <= 1 and r["rounds"] >= 1


def test_spirit_scenarios_count_wins_without_a_kill():
    r = play(({"calm.calm": 3}, "weak", 2, "monk_knight_vs_brigands"))
    assert r["scenario"] == "monk_knight_vs_brigands" and 0 <= r["spared"] <= 1
    used = {k: 1.0 for k in ("monk.calm", "monk.beckon", "knight.sword", "knight.challenge")}
    good = {"win": 0.9, "rounds": 8.0, "costly": 0.3, "spared": 0.5, "used": used,
            "scenario": "monk_knight_vs_brigands"}
    assert distance(good) == 0 and distance({**good, "spared": 1.0}) > 0
