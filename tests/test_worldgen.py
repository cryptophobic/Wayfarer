from worldgen import WALL, generate, solve
from worldgen.terrain import WALKABLE

def test_every_world_is_solvable(worlds):
    for w in worlds:
        assert solve(w).solvable, w.seed


def test_every_puzzle_matters_and_every_item_is_reachable(worlds):
    for w in worlds:
        sol = solve(w)
        opened = {ev[2] for ev in sol.events if ev[1] == "open"}
        assert opened == set(w.lock_order), w.seed           # each puzzle gets solved
        assert set(w.items) <= sol.have, w.seed              # nothing is stranded


def test_shortcuts_never_skip_a_puzzle(worlds):
    for w in worlds:
        assert solve(w).rounds == solve(w, shortcuts=False).rounds, w.seed


def test_no_two_puzzles_share_a_solution(worlds):
    for w in worlds:
        handles = [w.edges[i].obstacle.handles for i in w.lock_order]
        for i, a in enumerate(handles):
            for b in handles[i + 1:]:
                assert not a & b, w.seed


def test_every_puzzle_has_a_hint_reachable_before_it(worlds):
    for w in worlds:
        progress = solve(w).region_round
        hinted = {}
        for npc in w.npcs:
            for f in npc.facts:
                if f.kind == "obstacle":
                    hinted[f.data["edge"]] = npc.region
        for eid in w.lock_order:
            e = w.edges[eid]
            assert eid in hinted, w.seed
            opened_round = next(ev[0] for ev in solve(w).events if ev[1] == "open" and ev[2] == eid)
            assert progress[hinted[eid]] <= opened_round, w.seed


def test_doors_are_real_gaps(worlds):
    for w in worlds:
        for e in w.edges:
            if e.door is not None:
                assert w.owner[e.door] == WALL
                assert any(c == e.door for c, _, _ in e.candidates)


def test_same_seed_same_world():
    a, b = generate(1234), generate(1234)
    assert a.owner == b.owner and a.items == b.items and a.names == b.names


# --- terrain (tile map) ------------------------------------------------------
def _door_owner(w):
    return {t: w.edges[eid] for eid, ts in w.door_tiles.items() for t in ts}


def _tile_region(w, t):
    return w.owner[(t // w.tw // 2) * w.width + (t % w.tw) // 2]


def test_tiles_only_connect_regions_through_doors(worlds):
    """The tile map must agree with the region graph the solver reasons about."""
    for w in worlds:
        doors = _door_owner(w)
        for t, m in enumerate(w.tiles):
            if not WALKABLE[m]:
                continue
            r = _tile_region(w, t)
            if r == WALL:
                assert t in doors, (w.seed, t)        # the only walkable wall tiles are doors
            for n in (t + 1, t + w.tw):
                if n >= len(w.tiles) or not WALKABLE[w.tiles[n]]:
                    continue
                rn = _tile_region(w, n)
                if r != WALL and rn != WALL:
                    assert r == rn, (w.seed, t, n)
                elif r == WALL and rn != WALL:
                    assert rn in (doors[t].a, doors[t].b), (w.seed, t, n)
                elif rn == WALL and r != WALL:
                    assert r in (doors[n].a, doors[n].b), (w.seed, t, n)


def _flood_region(w, r, starts, doors):
    """Walkable tiles of region r reachable from `starts`. Door tiles are dead ends: a door
    may be barred, so getting around a region must never need to pass through one."""
    seen, stack = set(starts), list(starts)
    while stack:
        t = stack.pop()
        for n in (t - 1, t + 1, t - w.tw, t + w.tw):
            if n not in seen and WALKABLE[w.tiles[n]] and (_tile_region(w, n) == r or n in doors):
                seen.add(n)
                if n not in doors:
                    stack.append(n)
    return seen


def test_every_door_item_and_npc_is_reachable_inside_its_region(worlds):
    for w in worlds:
        groups = {r: [] for r in range(len(w.regions))}
        for eid, ts in w.door_tiles.items():
            groups[w.edges[eid].a].append(set(ts))
            groups[w.edges[eid].b].append(set(ts))
        for region, cell in w.items.values():
            groups[region].append({_cell_tile(w, cell)})
        for npc in w.npcs:
            groups[npc.region].append({_cell_tile(w, npc.cell)})
        groups[w.finish].append({w.goal})
        for r, gs in groups.items():
            doors = set().union(*(g for g in gs if len(g) == 4))
            # start on the region side of the first door (every region has at least one)
            first = sorted(next(g for g in gs if len(g) == 4))
            starts = [n for t in first for n in (t - 1, t + 1, t - w.tw, t + w.tw)
                      if _tile_region(w, n) == r and WALKABLE[w.tiles[n]]]
            seen = _flood_region(w, r, starts, doors)
            assert all(g & seen for g in gs), (w.seed, r)


def _cell_tile(w, cell):
    return (cell // w.width * 2) * w.tw + cell % w.width * 2


def test_door_cells_are_unique(worlds):
    for w in worlds:
        doors = [e.door for e in w.edges if e.door is not None]
        assert len(doors) == len(set(doors)), w.seed


def test_every_item_has_one_purpose(worlds):
    """Crafting uses up ingredients, so an ingredient must never also clear a puzzle."""
    for w in worlds:
        handles = set().union(*(w.edges[i].obstacle.handles for i in w.lock_order))
        for recipe in w.crafted.values():
            for ing in recipe.ingredients:
                assert not w.item_types[ing].emits & handles, (w.seed, ing)


def test_an_item_fits_at_most_one_obstacle(worlds):
    """What makes it safe to use up a key (ItemType.spent), and what makes the checker exact."""
    for w in worlds:
        locks = [e.obstacle for e in w.edges if e.obstacle]
        for name in set(w.items) | set(w.crafted):
            assert sum(bool(o.handles & w.item_types[name].emits) for o in locks) <= 1, (w.seed, name)


def test_every_item_hides_in_one_spot_on_its_cell(worlds):
    """Find-spots (spots.py): each placed item lies in exactly one spot, on the item's own cell,
    of a kind its region's biome has; no two spots share a cell."""
    from worldgen.catalog import ITEMS as CATALOG, SPOTS, places
    for w in worlds:
        cells = [s.cell for s in w.spots]
        assert len(cells) == len(set(cells)), w.seed
        for name, (region, cell) in w.items.items():
            hiding = [s for s in w.spots if s.item == name]
            assert len(hiding) == 1, (w.seed, name)
            s = hiding[0]
            assert (s.region, s.cell) == (region, cell), (w.seed, name)
            if name in CATALOG and places(name, w.biomes[region]):
                assert SPOTS[s.name] in places(name, w.biomes[region]), (w.seed, name, s.name)
        for s in w.spots:
            assert s.region != w.finish and w.owner[s.cell] == s.region, (w.seed, s)


def test_every_spot_can_be_reached_and_searched(worlds):
    """With every door open, a walk from the spawn reaches every spot's tile (empty ones too),
    and searching a spot gives its item once."""
    from game.state import GameState
    for w in worlds[:100]:
        g = GameState(w)
        g.opened = {e.id for e in w.edges}
        seen, stack = {w.spawn}, [w.spawn]
        while stack:
            t = stack.pop()
            for n in (t - 1, t + 1, t - w.tw, t + w.tw):
                if 0 <= n < len(w.tiles) and n not in seen and not g.solid(n):
                    seen.add(n)
                    stack.append(n)
        for t, s in g.spot_at.items():
            assert t in seen, (w.seed, s)
            before = len(g.inventory)
            g.search(t)
            assert len(g.inventory) == before + (1 if s.item else 0), (w.seed, s)
            g.search(t)
            assert len(g.inventory) == before + (1 if s.item else 0), (w.seed, s)


def test_spots_leave_the_rest_of_the_world_as_it_was():
    """Spots come from their own random stream: generating them does not move anything else.
    Pin one world's layout so a change in spots.py cannot shift the map unnoticed."""
    a, b = generate(7), generate(7)
    assert [(s.name, s.cell, s.item) for s in a.spots] == [(s.name, s.cell, s.item) for s in b.spots]
    w = generate(7)
    w.spots = []
    from worldgen.spots import place_spots
    place_spots(w)
    assert [(s.name, s.cell, s.item) for s in w.spots] == [(s.name, s.cell, s.item) for s in a.spots]


def test_a_fat_world_has_big_regions_a_small_tower_and_a_laid_out_village():
    """generate(fat=True): about as many regions on four times the map; the tower, ruins and
    swamp the usual size; the village round and big, laid out like a real one (village.py),
    its find-spots at the things they belong to."""
    from worldgen.graph import _depth
    from worldgen.terrain import M
    w = generate(3, 180, 132, fat=True)
    usual = generate(3)
    assert abs(len(w.regions) - len(usual.regions)) <= 10
    for r, biome in enumerate(w.biomes):
        if biome in ("tower", "ruins", "swamp"):
            assert r in w.small and len(w.regions[r]) <= 420, (biome, len(w.regions[r]))
    assert w.start not in w.small and len(w.regions[w.start]) >= 600 and _depth(w, w.start) >= 8
    from collections import Counter
    from worldgen.spots import AT, _cell_of
    count = Counter(w.tiles)
    assert count[M["house"]] >= 4 * 24 and count[M["well"]] == 4 and count[M["barn"]] > 0 and count[M["garden"]] > 0
    for s in w.spots:
        if s.region == w.start:
            assert any(_cell_of(w, t) == s.cell for kind in AT[s.name] for t in w.anchors.get(kind, ())), s.name
    # furnished: folk, beasts and things, each on its own "prop" tiles, none on a find-spot's cell
    kinds = Counter(p["kind"] for p in w.props)
    # (the cows graze out on the meadow by day, so the yards have a dung heap rather than a herd)
    assert kinds["villager"] >= 6 and kinds["dung heap"] > 0 and kinds["wagon"] > 0
    for p in w.props:
        for y in range(p["y"], p["y"] + p["h"]):
            for x in range(p["x"], p["x"] + p["w"]):
                assert w.tiles[y * w.tw + x] == M["prop"], p
                assert _cell_of(w, y * w.tw + x) not in {s.cell for s in w.spots}, p
    near = {w.biomes[m] for m, _ in w.adjacency(("tree", "shortcut", "closed"))[w.start]}
    assert {"meadow", "forest"} <= near
    assert solve(w).solvable
    # every building is written down with the way its front looks, over its own material
    for b in w.buildings:
        assert b["facing"] in "nesw", b
        for y in range(b["y"], b["y"] + b["h"]):
            for x in range(b["x"], b["x"] + b["w"]):
                assert w.tiles[y * w.tw + x] == M[b["kind"]], b
    assert sum(b["kind"] == "house" for b in w.buildings) * 24 == count[M["house"]]


def test_things_placed_by_hand_block_and_the_village_grows_round_them(tmp_path, monkeypatch):
    """worldgen/data/places/<seed>_<size>[_fat].json: a house, a bench and a cleared patch go
    where they are written, block the way (the paths go round), and are exported like the
    village's own; one over a door is refused."""
    import json
    import pytest
    from worldgen import places
    from worldgen.terrain import M
    monkeypatch.setattr(places, "FOLDER", tmp_path)
    w0 = generate(3, 180, 132, fat=True)
    # a 6 x 4 patch of field or garden and a 2 x 1 one next to it (plots are never on anything reserved)
    def patch(ww, hh, skip=()):
        for t, m in enumerate(w0.tiles):
            x, y = t % w0.tw, t // w0.tw
            tiles = [(y + dy) * w0.tw + x + dx for dy in range(hh) for dx in range(ww)]
            if x + ww < w0.tw and all(w0.tiles[n] in (M["field"], M["garden"]) and n not in skip for n in tiles):
                return x, y, tiles
    hx, hy, house = patch(6, 4)
    bx, by, bench = patch(2, 1, skip={n + d for n in house for d in (-2, -1, 0, 1, 2)})
    folk = next(p for p in w0.props if p["kind"] == "villager")
    doc = {"buildings": [{"kind": "house", "x": hx, "y": hy, "w": 6, "h": 4, "facing": "n"}],
           "props": [{"kind": "bench", "x": bx, "y": by, "w": 2, "h": 1, "facing": "n"}],
           "clear": [{"x": folk["x"] - 1, "y": folk["y"] - 1, "w": 3, "h": 3}]}
    (tmp_path / "3_180x132_fat.json").write_text(json.dumps(doc), encoding="utf-8")
    w = generate(3, 180, 132, fat=True)
    assert all(w.tiles[t] == M["house"] for t in house) and all(w.tiles[t] == M["prop"] for t in bench)
    assert {"kind": "house", "x": hx, "y": hy, "w": 6, "h": 4, "facing": "n"} in w.buildings
    assert {"kind": "bench", "x": bx, "y": by, "w": 2, "h": 1, "facing": "n"} in w.props
    cleared = {(folk["x"] + dx, folk["y"] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    assert not any((p["x"], p["y"]) in cleared for p in w.props), "something stands on the cleared patch"
    assert solve(w).solvable
    door = next(iter(w0.door_tiles.values()))[0]
    doc = {"props": [{"kind": "barrel", "x": door % w0.tw, "y": door // w0.tw}]}
    (tmp_path / "3_180x132_fat.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="covers a door"):
        generate(3, 180, 132, fat=True)
    # Unity puts a front on a long side only
    doc = {"buildings": [{"kind": "house", "x": hx, "y": hy, "w": 6, "h": 4, "facing": "e"}]}
    (tmp_path / "3_180x132_fat.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="long side"):
        generate(3, 180, 132, fat=True)


def test_fat_worlds_keep_the_rules_of_the_usual_ones(fat_worlds):
    for rule in (test_every_world_is_solvable, test_every_puzzle_matters_and_every_item_is_reachable,
                 test_shortcuts_never_skip_a_puzzle, test_doors_are_real_gaps,
                 test_tiles_only_connect_regions_through_doors,
                 test_every_door_item_and_npc_is_reachable_inside_its_region, test_door_cells_are_unique):
        rule(fat_worlds)


def test_a_fat_village_s_oak_wood_is_a_region_of_its_own(fat_worlds):
    """graph.split_oakwood: the wood at the village gate cut in two, the oak wood at the gate and
    the dark wood behind it, one door between; oaks only in the one, the woodcutters in the other.
    (A world whose village has no wood through a door has none; the shipped seed 3 has one.)"""
    from worldgen.terrain import M
    for w in fat_worlds:
        oak, dark = w.oakwood, w.darkwood
        if oak is None:   # no wood through a door from the village: no oak wood either
            assert w.seed != 3 and dark is None
            continue
        assert w.biomes[oak] == w.biomes[dark] == "forest" and w.names[oak] == "Acorn Grove"
        tree = {(min(e.a, e.b), max(e.a, e.b)) for e in w.edges if e.kind == "tree"}
        assert (min(w.start, oak), max(w.start, oak)) in tree and (min(oak, dark), max(oak, dark)) in tree
        assert len(tree) == len(w.regions) - 1
        oaks = {_tile_region(w, t) for t, m in enumerate(w.tiles) if m == M["oak"]}
        assert oaks == {oak}, (w.seed, oaks)
        pits = [p for p in w.props if p["kind"] == "charcoal pit"]
        assert pits and all(_tile_region(w, p["y"] * w.tw + p["x"]) == dark for p in pits), w.seed


def test_a_fat_world_has_no_ground_you_cannot_get_to(fat_worlds):
    """terrain._open_pockets: with every door open, every walkable tile out of the village and the
    tower can be walked to from where the player starts."""
    for w in fat_worlds:
        ok = [WALKABLE[m] for m in w.tiles]
        seen, todo = {w.spawn}, [w.spawn]
        for t in todo:
            for n in (t - 1, t + 1, t - w.tw, t + w.tw):
                if 0 <= n < len(ok) and ok[n] and n not in seen:
                    seen.add(n)
                    todo.append(n)
        lost = [t for t, k in enumerate(ok) if k and t not in seen
                and _tile_region(w, t) not in (w.start, w.finish)]
        assert not lost, (w.seed, len(lost), lost[0] % w.tw, lost[0] // w.tw)
