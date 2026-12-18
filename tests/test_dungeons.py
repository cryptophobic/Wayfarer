"""Dungeons under a world (worldgen/dungeons.py) and the fights in them (game/encounter.py)."""
from collections import deque

import pytest

from game.encounter import arena
from game.state import GameState
from game.text import LANGUAGES
from tactics.agents import Planner, play_battle
from tactics.config import add_arena, build, load
from worldgen import WALL, generate, solve
from worldgen.dungeons import sheet_of
from worldgen.terrain import MATERIALS, WALKABLE

SEEDS = range(40)


@pytest.fixture(scope="module")
def pairs():
    return [(generate(s), generate(s, dungeons=True)) for s in SEEDS]


def walk(g, start, stairs=True, stop=()):
    """Every tile the player can get to from `start` in the game: steps, and the ways down.
    `stop`: tiles the walk never enters (a den's doorway: stepping there is a fight)."""
    tw = g.w.tw
    seen, q = {start}, deque([start])
    while q:
        t = q.popleft()
        for n in (t - 1, t + 1, t - tw, t + tw):
            land = g.stairs(n) if stairs else None
            for m in (n, land):
                if m is not None and m not in seen and m not in stop and not g.solid(m):
                    seen.add(m)
                    q.append(m)
    return seen


def test_the_world_above_stays_as_it_was(pairs):
    """Only the ways down are new on the surface, each in place of a tile that blocked already;
    the puzzles, their order and the walkthrough's regions are the same."""
    for plain, w in pairs:
        n = len(plain.tiles)
        changed = [t for t in range(n) if plain.tiles[t] != w.tiles[t]]
        above = [t for t in w.stairs if t < n]
        assert sorted(changed) == sorted(above), w.seed
        assert all(not WALKABLE[plain.tiles[t]] and not WALKABLE[w.tiles[t]] for t in above), w.seed
        assert w.owner[:len(plain.owner)] == plain.owner and w.lock_order == plain.lock_order
        assert [(e.a, e.b, e.kind) for e in w.edges[:len(plain.edges)]] == [(e.a, e.b, e.kind) for e in plain.edges]
        before, after = solve(plain), solve(w)
        assert after.solvable, w.seed
        assert {r: after.region_round[r] for r in before.region_round} == before.region_round, w.seed


def test_every_world_gets_a_cave_and_a_passage(pairs):
    for _, w in pairs:
        assert sorted(d.kind for d in w.dungeons) == ["cave", "tunnel"], w.seed
        assert len(w.foes) == 1 and len(w.stairs) == 6, w.seed
        tunnel = next(d for d in w.dungeons if d.kind == "tunnel")
        a, b = [e.a for e in w.edges if e.kind == "stairs" and e.b == tunnel.region]
        rounds = solve(w).region_round
        assert a != b and rounds[a] == rounds[b], w.seed      # a passage skips no puzzle
        assert w.hops_from(a)[b] >= 3, w.seed


def test_a_way_down_blocks_and_leads_to_free_ground_on_another_sheet(pairs):
    for _, w in pairs:
        g = GameState(w)
        for t, land in w.stairs.items():
            assert not WALKABLE[w.tiles[t]] and not g.solid(land), w.seed
            assert MATERIALS[w.tiles[t]].name in ("cave mouth", "hatch", "ladder"), w.seed
            assert sheet_of(w, t) != sheet_of(w, land), w.seed
            assert g.region_at(land) != WALL, w.seed
        for d in w.dungeons:                                 # each way goes both ways
            for above, below in d.ways:
                for one, other in ((above, below), (below, above)):
                    land = w.stairs[one]
                    assert abs(land % w.tw - other % w.tw) + abs(land // w.tw - other // w.tw) == 1, w.seed


def test_dungeons_are_reached_only_by_their_ways_and_hold_their_finds(pairs):
    for _, w in pairs:
        g = GameState(w)
        g.opened = {e.id for e in w.edges}
        surface = walk(g, w.spawn, stairs=False)
        assert all(sheet_of(w, t) == w.sheets[0] for t in surface), w.seed
        g.beat(0)
        everywhere = walk(g, w.spawn)
        for d in w.dungeons:
            floor = {t for t in range(len(w.tiles)) if g.region_at(t) == d.region and WALKABLE[w.tiles[t]]}
            assert floor and floor <= everywhere, w.seed
            x, y, bw, bh = d.sheet
            assert all(x <= t % w.tw < x + bw and y <= t // w.tw < y + bh for t in floor), w.seed
        for name in ("gem", "old coin"):
            region, cell = w.items[name]
            assert w.biomes[region] in ("cave", "tunnel") and w.spot_of(name).cell == cell, w.seed
            assert not w.item_types[name].emits, w.seed


def test_the_pack_guards_its_chest_until_it_is_beaten(pairs):
    for _, w in pairs:
        g, pack = GameState(w), w.foes[0]
        chest = g.cell_tile(w.items["gem"][1])
        held = walk(g, pack.retreat, stairs=False, stop=pack.trigger)
        assert chest not in held and all(g.solid(t) for t in pack.tiles), w.seed
        assert set(pack.trigger) <= walk(g, pack.retreat, stairs=False), w.seed   # you can walk into the fight
        assert not set(pack.tiles) & set(pack.trigger), w.seed
        assert g.ambush(pack.trigger[0]) == 0
        assert pack.retreat in held and g.ambush(pack.retreat) is None
        g.beat(0)
        assert g.ambush(pack.trigger[0]) is None and not g.foes()
        assert chest in walk(g, pack.retreat, stairs=False), w.seed
        assert g.search(chest), w.seed


def test_the_den_is_a_battle_any_pair_can_start(pairs):
    cfg = load()
    for _, w in pairs[:10]:
        pack = w.foes[0]
        for pair in (("knight", "rogue"), ("monk", "mage")):
            a = arena(w, pack, pair)
            c, key, _ = add_arena(cfg, "den", a)             # raises if a unit is on a wall or another
            b = build(c, key)
            assert len(b.units) == 2 + len(pack.kinds), w.seed
            walls = {tuple(x) for x in a["board"]["blocked"]}
            x0, y0, _, _ = pack.box
            for x in range(a["board"]["width"]):             # the board is the map, tile for tile
                for y in range(a["board"]["height"]):
                    assert ((x, y) in walls) == (not WALKABLE[w.tiles[(y0 + y) * w.tw + x0 + x]])
    w = pairs[0][1]
    c, key, _ = add_arena(cfg, "den", arena(w, w.foes[0], ("knight", "rogue")))
    end, _ = play_battle(build(c, key), Planner(1))             # and it plays to an end
    assert end.winner is not None


def test_dungeons_have_their_words_in_every_language(pairs):
    _, w = pairs[0]
    for lang in LANGUAGES:
        g = GameState(w, lang)
        t = g.text
        for d in w.dungeons:
            assert t.region(d.region)
        for line in (t.went_down(), t.came_up(), t.fight_won(), t.fight_lost(), t.fight_fled()):
            assert line
        g.beat(0)
        for name in ("gem", "old coin"):
            assert t.item(name) and g.search(g.cell_tile(w.items[name][1])), (lang, name)
    names = [GameState(w, "uk").text.region(r) for r in range(len(w.regions))]
    assert len(set(names)) == len(names)


def test_same_seed_same_dungeons():
    a, b = generate(7, dungeons=True), generate(7, dungeons=True)
    assert a.tiles == b.tiles and a.stairs == b.stairs and a.items == b.items
    assert a.foes[0].tiles == b.foes[0].tiles


def test_a_world_with_dungeons_is_played_to_the_goal(pairs):
    from tests.test_game import play
    for _, w in pairs[:15]:
        assert play(w), w.seed
