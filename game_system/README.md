# Wayfarer

A top-down adventure whose worlds are generated: organic regions, nested
item puzzles placed backward from the finish, and people who know the hints.
Every world is solvable by construction, and a checker proves it.

```
.venv/bin/python -m game [seed] [--lang en] # play (in Ukrainian; --lang en for English)
.venv/bin/python tools/view.py [seed]      # N new world, <-/-> seeds, S save PNG, P print hints
.venv/bin/python tools/explore.py [seed]   # scrollable tile map: arrows/WASD/drag, M overview, Tab labels
.venv/bin/python -m pytest -q tests        # 300 seeds: solvable, hints in time, shortcuts fair
```

## Pipeline (`worldgen/`)

| Step | File | What |
|---|---|---|
| 1 | `regions.py` | Two-conqueror recursive division (from `adventure`) carves organic regions |
| 2 | `graph.py` | Region graph: random spanning tree of doors + long-range shortcuts |
| 3 | `graph.py` | Start and finish = the two ends of the longest walk |
| 4 | `biomes.py` | Biome per region (start = village, finish = tower), names |
| 5 | `puzzle.py` | Lock edges from the finish backward; place each solution where it's reachable with all current locks closed; items may get their own side puzzle (nesting); hint NPCs |
| 6 | `verify.py` | Simulates an all-knowing player round by round; also produces the walkthrough |
| 7 | `terrain.py` | Tile map: biome materials from noise, borders, doors, 2-wide paths carved to every door, item and person |

## Rules (`worldgen/rules.py`)

Items **emit** messages, obstacles are built from **behaviours** that handle them
(`torch` emits FIRE; `bramble` = Burnable + Cuttable). Generator, checker and
(later) the game all read this one table, so they can't disagree.

Design rules:
- Tools are never used up; a `spent` item (food, gold, a key) goes only with the one obstacle it
  clears; sources are unlimited (a bucket refills at any water), so no softlocks.
- No two puzzles in a world share a solution.
- A shortcut opens only from the side you reach later.
- Every puzzle has a hint-giver you can reach before it opens.
