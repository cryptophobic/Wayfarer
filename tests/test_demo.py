"""Demo arenas, stat presets and who plays whom (tactics/demo/, game.battle --arena/--stats/--control)."""
import json
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from game.battle import BattleScreen  # noqa: E402
from tactics.agents import Planner, play_battle  # noqa: E402
from tactics.config import (DEMO, apply_control, build, load, load_arena, load_stats,  # noqa: E402
                            parse_control)

ARENAS = sorted(p.stem for p in (DEMO / "arenas").glob("*.json"))
PRESETS = sorted(p.stem for p in (DEMO / "stats").glob("*.json"))


@pytest.mark.parametrize("name", ARENAS)
def test_every_arena_places_every_unit_where_it_says(name):
    cfg, key, _ = load_arena(load(), name)
    raw = json.loads((DEMO / "arenas" / f"{name}.json").read_text(encoding="utf-8"))
    b = build(cfg, key, seed=7)
    assert [u.pos for u in b.units] == [tuple(e["at"]) for e in raw["heroes"] + raw["enemies"]]
    assert b.blocked == frozenset(tuple(c) for c in raw["board"]["blocked"])
    again = build(cfg, key, seed=1)                      # nothing in an arena is random
    assert [(u.pos, u.facing, u.focus) for u in again.units] == [(u.pos, u.facing, u.focus) for u in b.units]
    assert again.blocked == b.blocked


@pytest.mark.parametrize("name", PRESETS)
def test_every_preset_names_its_arena_and_applies(name):
    preset = load_stats(name)
    cfg, key, _ = load_arena(load(), preset["arena"], name)
    b = build(cfg, key)
    for k, v in preset["set"].items():
        unit, field = k.split(".")
        if k == "place.power":
            assert b.power == v
        elif k == "place.enemies":
            assert sum(u.side for u in b.units) == v
        elif unit in cfg.units:
            assert all(getattr(u.spec, field) == v for u in b.units if u.spec.kind == unit)
        else:
            assert getattr(cfg.abilities[unit], field) == v


def test_an_arena_refuses_a_unit_on_a_wall(tmp_path):
    for d in ("arenas", "stats"):
        (tmp_path / d).mkdir()
    (tmp_path / "arenas" / "bad.json").write_text(json.dumps({
        "board": {"width": 5, "height": 5, "blocked": [[2, 2]]},
        "heroes": [{"unit": "knight", "at": [2, 2]}], "enemies": [{"unit": "troll", "at": [4, 4]}]}))
    with pytest.raises(ValueError, match="on a wall"):
        load_arena(load(), "bad", demo=tmp_path)


def test_control_takes_scripts_away_and_names_agents():
    cfg, key, control = load_arena(load(), "troll_glade")
    control = parse_control("troll=human,rogue=agent", cfg, key, control)
    cfg, agents = apply_control(cfg, key, control)
    b = build(cfg, key)
    troll = next(u for u in b.units if u.spec.kind == "troll")
    rogue = next(u for u in b.units if u.spec.kind == "rogue")
    assert troll.spec.script is None and agents == {rogue.id}
    cfg2, _ = apply_control(load_arena(load(), "troll_glade")[0], key, [None, "nearest", None])
    assert next(u for u in build(cfg2, key).units if u.spec.kind == "rogue").spec.script == "nearest"
    with pytest.raises(ValueError):
        parse_control("dragon=human", cfg, key)


def test_a_planner_plays_the_enemy_side_against_scripted_heroes():
    cfg, key, _ = load_arena(load(), "troll_glade", "troll_sacrifice")
    cfg, _ = apply_control(cfg, key, ["brute", "brute", "agent"])
    f, _ = play_battle(build(cfg, key), Planner(1, side=1), 30)
    assert f.winner is not None


def test_the_screen_lets_a_human_play_the_troll_and_the_planner_the_heroes():
    g = BattleScreen("knight_rogue_vs_troll", 0, lang="uk", arena="troll_glade",
                     stats="troll_sacrifice", control="troll=human,heroes=agent")
    g.update(0, instant=True)                       # the heroes play until the troll's turn
    assert g.b.active.spec.kind == "troll" and g.human_turn()
    assert g.b.units[2].spec.hp == 230


def test_the_screen_takes_overrides_on_top_of_a_preset():
    g = BattleScreen("duel_close", lang="uk", stats="eli_kael_wolves", sets="wolf.grief=1,wolf.script=steady")
    wolves = [u for u in g.b.units if u.spec.kind == "wolf"]
    assert wolves and all(w.spec.grief == 1 and w.spec.script == "steady" for w in wolves)
