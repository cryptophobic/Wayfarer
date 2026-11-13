# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

**Wayfarer**: a top-down adventure game with procedurally generated worlds. A
hobby project, vibe-coded for fun, in Python 3.14 + pygame-ce. The world is
split into organic regions joined by small doors. Item puzzles are placed
backward from the finish, NPCs know the hints, and every generated world is
**solvable by construction**, with a checker that proves it.

Ideas come from two earlier projects by the user (reference only, don't import from them):
- `~/PycharmProjects/adventure`: the two-conqueror region generator and the design notes (`README.md`, `adventure_project_summary.md`).
- `~/PycharmProjects/OrenPrototype`: actors built from behaviours that react to messages. Keep the idea and drop the machinery (promise broker, command pipeline, retries, a Protocol per class).

## Commands

```bash
.venv/bin/python tools/view.py [seed]          # debug viewer: N new, <-/-> seed, S save PNG, P print hints, Esc quit
.venv/bin/python tools/view.py 42 --png x.png  # headless render (+ prints NPC hints)
.venv/bin/python tools/explore.py [seed]       # scrollable tile map: arrows/WASD/drag, Shift fast, M overview, Tab labels, N / [ ] seeds
.venv/bin/python tools/explore.py 42 --png x.png  # full tile map, 2880x2112
.venv/bin/python -m pytest -q tests            # 300 seeds, ~70 s
```

The venv is `.venv` (pygame-ce, pytest). For headless pygame set `SDL_VIDEODRIVER=dummy`.

## Architecture: `worldgen/` (step 1, done)

The pipeline is in `worldgen/__init__.py:generate(seed)`. It is deterministic: everything uses one `random.Random(seed)`, so never use the global `random`. It retries up to 20 times if a layout is unusable.

1. `regions.py` (Partitioner): two-conqueror recursive division on a coarse grid (default 90x66 cells; **1 cell = 2x2 game tiles**, so walls and doors are 2 tiles thick). Conquerors grow by weighted frontier sampling (a Fenwick tree); a claimed cell splits its budget among its empty neighbours. A cell contested by both sides becomes `WALL`. It recurses until regions are 180–420 cells. No doors are made here.
2. `graph.py`: `find_edges` lists every wall cell with two different regions on opposite sides (door candidates); `connect` builds a random spanning tree (`kind='tree'`) plus long-range shortcuts (`kind='shortcut'`); `pick_start_finish` uses a double sweep to get the longest walk.
3. `biomes.py`: start = village, finish = tower; other regions get a random biome that differs from their neighbours. Names are generated last, because puzzles may turn a region into a lake.
4. `puzzle.py` (PuzzleBuilder): locks critical-path edges, finish side first. **Invariant:** a lock's solution is placed in `reachable(start, all current locks closed)`, so the solution order is the reverse of insertion order. A placed item may get its own branch lock (nesting, `MAX_DEPTH`). Hint NPCs are placed in `place_hints()` *after* all locks exist, in regions reachable before their puzzle opens.
5. `verify.py` (`solve`): a fixpoint simulation of an all-knowing player: walk, pick up, craft, clear obstacles, repeat. It is exact because nothing is ever used up. It returns `region_round` and `events` (the walkthrough).
6. `debug_render.py`: the picture used by `tools/view.py`.
7. `terrain.py` (TerrainBuilder, step 2): the tile map (`world.tw x world.th`, `world.tiles[t]` = index into `MATERIALS`). Interiors are painted per biome from two value-noise fields (lakes by distance from the shore); wall tiles take the `BORDER` material of the region on their side; door cells become 2x2 `door` tiles (and any side touching a third region is sealed); then, per region, Dijkstra carves 2-wide paths from a hub to every door, item, NPC and the tower entrance (`world.goal`), replacing blockers (water becomes boards). Village houses go only off-path and away from reserved tiles. It runs last in `generate()`, on the same rng.

`game/tileart.py`: procedural 16 px NES-style tiles, one per material (`render_map`). `tools/explore.py` draws obstacles, items, NPCs and names on top as entities.

`rules.py` is the single rulebook. Items **emit** messages (`torch` → FIRE, LIGHT); obstacles are built from **Behaviour** classes that **handle** messages (`bramble thicket` = Burnable + Cuttable). Recipes have ingredients and an optional station (`water` = lake/swamp biomes, `oven` = village). The generator, the checker and (later) the game must all read this same table.

`world.py`: dataclasses (`World`, `Edge`, `Npc`, `Fact`) and graph helpers (`adjacency`, `tree_path`, `hops_from`, `interior_cells`).

## Design rules (decided with the user; don't break them silently)

- **No softlocks:** tools are never used up and sources are unlimited (a bucket refills at any water). If consumables are ever added, the checker must switch to a search over game states.
- No two puzzles in a world share a solution (no obstacle's `handles` overlaps another's, or the `emits` of an item already placed).
- A shortcut opens only from the side reached later (`_orient_shortcuts`), so it can never skip a puzzle.
- Every puzzle has a hint NPC reachable before the puzzle opens.
- Door cells are unique (where four regions meet, two edges could otherwise share one gap).
- The tile map must agree with the region graph: walkable tiles of different regions meet only through door tiles, and every door, item, NPC and the goal is reachable inside its region.
- Tests in `tests/test_worldgen.py` check all of the above. Run them after any change to `worldgen/`. If you change rules or placement, add a test for the new invariant.

## Decisions for the game (steps 2–4, not built yet)

- **Top-down, smooth scrolling.** Region borders are curved and don't line up with the screen edge. The whole world is generated up front, so you can see past a border before it opens.
- **Look:** minimal NES/Zelda-style tiles, one tile per cell, **no layers**, no autotiling.
- **Messaging is for discrete verbs only** (use, give, talk, open), sent and handled immediately. Movement and collision are plain code; per-frame messaging is what tangled OrenPrototype.
- **Dialogue:** an NPC is `kind + home region + facts` (e.g. "a peasant who lives in Mill Meadow and knows X and Y"). The player picks topics (goals / directions / obstacles) from a popup. Facts already have template sentences (`fact_text`). An LLM may later only *rephrase* facts in character, never invent new ones; cache its output per (npc, fact) so the game works offline.

## Roadmap

1. ~~World brain: regions, graph, puzzles, checker, debug view~~ (done)
2. ~~Biome interiors: tile map, carved paths, minimal tiles, scrollable viewer~~ (done)
3. **Playable (next)**: walk with smooth scrolling and tile collision, pick up, inventory, use (messages to behaviours), obstacles clearing.
4. Talk: NPC topic popup from facts; templates first, LLM rephrasing later.

Known gaps:
- About 16% of puzzles fall back to a `locked gate`, because there are only ~10 obstacle types. Adding item/obstacle pairs to `rules.py` reduces this.
- Region borders are smoother than in the original `adventure` (where the second conqueror used a different strategy).

## Conventions

- Keep it simple and readable; this is a fun project, not an engine. Use plain functions and dataclasses, and no Protocol for every class.
- Use dataclasses for data, keep the rules as data in `rules.py`, and keep randomness seeded.
- Show visual changes by rendering a PNG headlessly (`tools/view.py --png`) and looking at it.
