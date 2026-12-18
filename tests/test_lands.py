"""The six lands (worldgen/lands.py, data/lands.json): generate(seed, land=...)."""
import json

import pytest

import tests.test_worldgen as rules_of_a_world
from game.encounter import arena
from game.state import GameState
from game.text import LANGUAGES
from tactics.config import add_arena, build, load
from tests.test_game import play
from tools.export import export
from worldgen import WALL, generate, solve
from worldgen.dungeons import KINDS as DUNGEONS
from worldgen.lands import KINDS, LANDS, base
from worldgen.terrain import M, WALKABLE

SEEDS = range(1, 7)
BASES = {"meadow", "forest", "hills", "lake", "swamp", "ruins", "village", "tower"}


@pytest.fixture(scope="module")
def lands():
    return {land: [generate(s, land=land) for s in SEEDS] for land in LANDS}


@pytest.fixture(scope="module")
def fat_lands():
    return {land: generate(3, 180, 132, fat=True, dungeons=True, land=land) for land in LANDS}


def test_the_recipe_names_only_what_exists():
    for name, k in KINDS.items():
        assert k["base"] in BASES and k["names"], name
        used = [r["is"] for r in k.get("paint", [])] + list(k.get("shore", [])) + [k.get("border", "grass")]
        used += [m for m in k.get("path") or [] if m]
        assert all(m in M for m in used), (name, [m for m in used if m not in M])
        assert not WALKABLE[M[k["border"]]] if "border" in k else True, name
        if "paint" in k:
            assert set(k["paint"][-1]) == {"is"}, name          # the last rule always fits
    for land, L in LANDS.items():
        assert KINDS[L["start"]]["base"] == "village" and len(L["adjectives"]) >= 8, land
        assert all(k in KINDS and base(k) not in ("village", "tower") for k in L["biomes"]), land
        assert all(d["kind"] in DUNGEONS for d in L["dungeons"]) and len(L["dungeons"]) >= 2, land
    units = load().units
    assert all(u in units for K in DUNGEONS.values() for u in K.get("pack", ()))
    assert all(u in units for L in LANDS.values() for d in L["dungeons"] for u in d.get("pack", ()))


def test_a_land_is_made_of_its_own_kinds(lands):
    for land, worlds in lands.items():
        L = LANDS[land]
        seen = set()
        for w in worlds:
            assert w.land == land and len(w.kinds) == len(w.regions), w.seed
            assert w.kinds[w.start] == L["start"] and w.kinds[w.finish] == "tower", w.seed
            assert w.biomes == [base(k) for k in w.kinds], w.seed      # the rules see the base
            for r, k in enumerate(w.kinds):
                if r not in (w.start, w.finish):
                    assert k in L["biomes"] or k == base(k), (land, w.seed, k)   # its own, or a plain one made for a recipe
            seen |= set(w.kinds)
        assert set(L["biomes"]) <= seen, (land, set(L["biomes"]) - seen)


def test_a_land_keeps_the_rules_of_every_world(lands):
    worlds = [w for ws in lands.values() for w in ws]
    for check in ("test_every_world_is_solvable", "test_every_puzzle_matters_and_every_item_is_reachable",
                  "test_shortcuts_never_skip_a_puzzle", "test_no_two_puzzles_share_a_solution",
                  "test_every_puzzle_has_a_hint_reachable_before_it", "test_doors_are_real_gaps",
                  "test_tiles_only_connect_regions_through_doors",
                  "test_every_door_item_and_npc_is_reachable_inside_its_region", "test_door_cells_are_unique",
                  "test_every_item_has_one_purpose", "test_an_item_fits_at_most_one_obstacle",
                  "test_every_item_hides_in_one_spot_on_its_cell", "test_every_spot_can_be_reached_and_searched"):
        getattr(rules_of_a_world, check)(worlds)
    for w in worlds:
        assert play(w), (w.land, w.seed)


def test_a_land_names_every_region_once_in_every_language(lands, fat_lands):
    for w in [w for ws in lands.values() for w in ws] + list(fat_lands.values()):
        for lang, T in LANGUAGES.items():
            t = T(w)
            names = [t.region(r) for r in range(len(w.regions))]
            assert all(names) and len(set(names)) == len(names), (w.land, w.seed, lang, names)
            if lang != "en":
                assert all(t.region(r, c) for r in range(len(w.regions)) for c in ("gen", "loc"))
                assert not any(ch.isascii() and ch.isalpha() for n in names for ch in n), (lang, names)


def test_a_land_without_a_name_is_the_world_it_always_was():
    a, b = generate(5), generate(5, land=None)
    assert a.tiles == b.tiles and a.names == b.names and not a.land and not a.kinds
    assert generate(5, land="marshes").tiles != a.tiles


def test_a_big_land_has_its_dungeons_and_plays_to_the_goal(fat_lands):
    cfg = load()
    for land, w in fat_lands.items():
        want = sorted(d["kind"] for d in LANDS[land]["dungeons"])
        assert sorted(d.kind for d in w.dungeons) == want, land
        assert solve(w).solvable and play(w), land
        assert len({w.names[d.region] for d in w.dungeons}) == len(w.dungeons), land
        g = GameState(w)
        for d in w.dungeons:
            assert w.biomes[d.region] == d.kind and w.kinds[d.region] == d.kind
            x, y, bw, bh = d.sheet
            assert x >= 0 and x + bw <= w.tw and y >= w.sheets[0][3] and y + bh <= w.th, (land, d)
            for above, below in d.ways:
                assert not WALKABLE[w.tiles[above]] and not WALKABLE[w.tiles[below]]
                assert not g.solid(w.stairs[above]) and not g.solid(w.stairs[below]), (land, d.kind)
        sheets = [d.sheet for d in w.dungeons]
        for i, a in enumerate(sheets):                      # no two dungeons share a tile of the band
            for b in sheets[i + 1:]:
                assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0], (land, a, b)
        for i, pack in enumerate(w.foes):
            c, key, _ = add_arena(cfg, f"{land}_{i}", arena(w, pack, LANDS[land]["pair"]))
            assert len(build(c, key).units) == 2 + len(pack.kinds), land
        finds = [n for n, t in w.item_types.items() if n in w.items and w.biomes[w.items[n][0]] in DUNGEONS]
        assert len(finds) == len(w.dungeons) and all(not w.item_types[n].emits for n in finds), land
        for lang, T in LANGUAGES.items():
            assert all(T(w).item(n) for n in finds), (land, lang)


def test_a_land_is_exported_with_its_kinds_and_its_dungeons(fat_lands):
    w = fat_lands["marshes"]
    docs = export(w)
    json.dumps(docs)
    g, d = docs["geometry"], docs["dungeons"]
    assert g["land"] == "marshes" and len(g["tiles"]) == g["tileWidth"] * g["tileHeight"]
    assert len(g["cellRegion"]) == g["cellWidth"] * g["cellHeight"]
    assert [r["kind"] for r in g["regions"]] == w.kinds and [r["biome"] for r in g["regions"]] == w.biomes
    assert {"kind": "dungeons", "path": "dungeons.json"} in docs["manifest"]["files"]
    assert d["surface"] == {"x": 0, "y": 0, "w": w.tw, "h": w.sheets[0][3]}
    assert sum(len(x["ways"]) for x in d["dungeons"]) == len(w.stairs) // 2
    for x in d["dungeons"]:
        s = x["sheet"]
        for way in x["ways"]:
            assert way["y"] < d["surface"]["h"] <= way["footY"]
            assert s["x"] <= way["toX"] < s["x"] + s["w"] and s["y"] <= way["toY"] < s["y"] + s["h"]
            assert w.owner[(way["upY"] // 2) * w.width + way["upX"] // 2] not in (WALL, x["region"])
    assert all(door["kind"] in ("tree", "shortcut") for door in docs["entities"]["doors"])
    plain = export(generate(5))
    assert "dungeons" not in plain and plain["geometry"]["land"] == ""
    assert all(r["kind"] == r["biome"] for r in plain["geometry"]["regions"])
