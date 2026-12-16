# worldgen: the world generator and its export

For whoever comes here from the Unity project to change **how a world is made** or
**what the export says about it**. The Unity side only reads JSON; this package and
`tools/export.py` are the only places a world comes from.

Python 3.14, no dependencies for generation itself (pygame is only for the viewers).
Run everything from the repository root with the project's venv:

```bash
.venv/bin/python tools/export.py 42                    # -> exports/world_42/{manifest,geometry,entities}.json
.venv/bin/python tools/export.py 42 --out some/dir     # anywhere else (exports/ is git-ignored)
.venv/bin/python tools/export.py 42 --size 180x132     # a bigger world: more regions, not bigger ones
.venv/bin/python tools/export.py 3 --size 180x132 --fat   # bigger regions instead (tower, ruins, swamp stay small),
                                                       # the village laid out like a real one (village.py)
.venv/bin/python tools/view.py 42 --png x.png          # region graph, puzzles, hints (prints NPC hints)
.venv/bin/python tools/explore.py 42 --png x.png       # the full tile map as a picture
.venv/bin/python -m worldgen.catalog                   # the item catalog, by biome and spot
.venv/bin/python -m pytest -q tests/test_worldgen.py tests/test_export.py tests/test_catalog.py
.venv/bin/python -m pytest -q tests                    # everything, ~75 s (a bot plays 300 worlds)
```

Headless pygame needs `SDL_VIDEODRIVER=dummy`.

## One call

```python
from worldgen import generate, solve
world = generate(42)            # generate(seed, width=90, height=66), sizes in cells
solve(world).events             # the walkthrough the checker found
```

`generate` is **deterministic**: one `random.Random(seed)` is passed through every step,
in a fixed order. Never use the global `random`, and remember that an extra `rng` call
anywhere changes every world after that point (same seed, different world). That is fine
when you mean it; say so in the commit, because exported worlds on the Unity side go stale.

## The pipeline (`__init__.py:generate`)

| step | file | what it adds to `World` |
|---|---|---|
| 1 | `regions.py` | `owner` (cell -> region or `WALL`), `regions` (lists of cells) |
| 2 | `graph.py` | `edges` (`tree`, `shortcut`, `closed`), each door's cell; `start`, `finish`, `critical_path` |
| 3 | `biomes.py` | `biomes`; later `names`, `name_parts` |
| 4 | `puzzle.py` | obstacles on edges, `items`, `crafted`, `npcs` with facts, `lock_order` |
| 5 | `verify.py` | nothing: proves the world can be finished (`solve`) |
| 6 | `terrain.py` | `tw`, `th`, `tiles`, `door_tiles`, `spawn`, `goal` |
| 7 | `spots.py` | `spots`: every item hides in a find-spot of its biome (`catalog.SPOTS`), plus 0-2 empty spots per region; **its own random stream**, so it moves nothing else |

It retries up to 20 layouts per seed. `world.py` has the dataclasses and graph helpers;
`rules.py` is the rulebook (items emit messages, obstacles handle them, recipes, stations);
`catalog.py` is a larger stock of items and find-spots that the generator does not use yet.

### Two grids

The generator works on **cells** (90x66 by default); the map is **tiles**, and one cell is
2x2 tiles (180x132). Regions own cells. A wall between regions is a line of whole cells,
and a door is one wall cell, so both are 2 tiles thick. Items and NPCs are placed on cells;
the export gives the top-left tile of that cell. Index = `y * width + x` in both grids,
y grows **down**.

## The export (`tools/export.py`)

The format is documented in the docstring at the top of `tools/export.py`: that docstring
is the specification, keep it true. In short:

- `manifest.json`: which documents make up the world.
- `geometry.json`: tiles, materials (`walkable`), `cellRegion`, regions with biome and names.
- `entities.json`: spawn, goal, doors (with obstacle and `opensFrom`), items (with their `spot`),
  NPCs, find-spots (`spots`, with the item hidden there or `""`).
- `rules.json`: what each item emits, what clears each lock (with the reaction lines), "does
  nothing" lines, recipes with stations, and the checker's walkthrough: enough for another engine
  to play the world by the rules (`tests/test_export.py` replays it from the JSON alone).
- `dialogue.json`: every NPC's greeting, "who are you", "where should I go" and facts (topic and
  answer), the search lines of every spot, and the game's fixed lines; both languages, ready-made
  by `game/text.py`, so the reader never builds a sentence.

Rules of the format, so Unity's `JsonUtility` can read it:

- only objects, arrays, strings, ints and bools; no maps keyed by name, no nulls (`-1` / `""`);
- every document starts with `format`, `version`, `seed`;
- **bump the document's number in `VERSIONS` when its shape changes** (a field renamed,
  removed, or meaning something else; a new optional field does not need it);
- a new kind of data is a new document: add it to `export()`, to `VERSIONS`, and to the
  manifest's `files`. Readers skip kinds they do not know.

Material ids are indices into `terrain.MATERIALS`; the export writes the table into
`geometry.json`, so the Unity side should map by `name`, not by a hard-coded id. Adding a
material at the end is safe; reordering changes every id.

### In the world but not in the export yet

If the Unity side needs any of these, they are already on `World`:

| what | where |
|---|---|
| the four tiles of a door | `world.door_tiles[edge.id]` |
| which regions are next to which | `world.adjacency(("tree", "shortcut"))` |

Names for the player come from `game/text.py` (`Text` = English, `Ukrainian`); the export
asks it for `nameUk`, `obstacleUk`. A new item, obstacle, biome word or NPC kind needs its
Ukrainian forms there, or `tests/test_text.py` fails.

## What must stay true

`tests/test_worldgen.py` checks these on 300 seeds; `tests/test_game.py` plays every world
tile by tile. Run them after any change here.

- **Solvable by construction.** A lock's solution is placed where the player can already
  be with every current lock closed (`puzzle.py`), and `verify.solve` proves it afterwards.
- **No softlocks.** Tools are never used up; sources are unlimited. Ingredients are used up
  by crafting, and a `spent` item (food, gold, a key) by the obstacle it clears, never by a
  wrong use. So a placed item has one purpose: an ingredient never also clears a puzzle, and
  an item fits at most one obstacle.
- No two puzzles in a world share a solution.
- A shortcut opens only from the side reached later (`opensFrom`), so it never skips a puzzle.
- Every puzzle has a hint NPC the player can reach before the puzzle opens.
- Door cells are unique.
- **The tile map agrees with the region graph.** Walkable tiles of different regions meet
  only through door tiles, and every door, item, NPC and the goal can be reached inside its
  region without walking through a door.
- The export changes nothing in the world, and `tests/test_export.py` checks it against
  the world it came from (doors on door tiles, items on walkable tiles, names present).

If you change placement or rules, add a test for the new invariant. If you change the
export's shape, update the docstring, `VERSIONS`, `tests/test_export.py`, and the reader
on the Unity side together.

## Where to change what

| I want to... | look at |
|---|---|
| change region size or count | `regions.py` (`Partitioner(leaf_min=180, leaf_max=420)`, in cells); `generate(width, height)` |
| change how many doors and shortcuts | `graph.py:connect` |
| add a biome | `biomes.py` (`BIOME_WEIGHTS`, `NAME_PARTS`), `terrain.py` (`BORDER`, `PATH`, the painter), `puzzle.py:NPC_KINDS`, `game/text.py:UK_NAME_PARTS`, `game/tileart.py` |
| add an item or an obstacle | `rules.py` (`ITEMS`, `OBSTACLES`, a `Behaviour`), then `game/text.py` and `game/sprites.py`; `catalog.py` has ready rows |
| change how many puzzles, how deep | `puzzle.py` (`MAX_DEPTH`, `BRANCH_LOCK_P`, `GATE_P`), `n_main` in `generate` |
| change what the ground looks like | `terrain.py` (`MATERIALS`, per-biome painting, path carving) |
| put something new into the JSON | `tools/export.py:export` and its docstring |

Larger picture and the design decisions behind all this: `CLAUDE.md` at the repository
root, `game_system/design_notes.md` (Ukrainian).
