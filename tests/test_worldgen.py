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
