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
.venv/bin/python -m game [seed] [--lang en]    # play (Ukrainian by default): arrows/WASD walk, Space talk/use/open, Q/E item, C craft, M map
.venv/bin/python -m game 42 --shot x.png [--at-lock | --at-npc] [--keys space,down,space]  # headless screenshot; warp to the first puzzle or its hint NPC, then press keys
.venv/bin/python -m game.battle [--scenario roster_4v4] [--agent search|greedy] [--watch|--hotseat]  # tactical battle: DualSense or keyboard
.venv/bin/python -m game.battle --shot x.png --keys right,square,cross   # headless battle screenshot
.venv/bin/python tools/balance.py [scenario ...] -n 100 [--agent greedy|search]  # tactical balance runs
.venv/bin/python -m pytest -q tests            # 300 seeds, ~75 s (includes a bot playing every world)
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

## The game: `game/` (step 3)

- `state.py` (GameState): the rules with **no pygame**, so tests can play them. Verbs are plain calls that return text: `pick_up`, `use(item, edge)` (sends the item's `emits` to the obstacle via `rules.send`; the first behaviour that handles one clears it and gives its `reaction`), `open_shortcut(edge, region)` (only from `opens_from`), `craft(region)` (needs the station's biome; **uses up ingredients**). Talking (step 4) is `topics(npc)` (who / way / one per fact / bye; the item and recipe questions appear once you've asked about that NPC's obstacle; asked topics are remembered in `asked`) and `ask(npc, key)`, which returns the answer lines. `way(region)` gives the compass direction to the finish, the number of hops, and the next region along the tree path. Movement asks only `solid(t)`: non-walkable tiles, NPC tiles, and doors that are still barred.
- `__main__.py` (Game): the pygame loop. The world is drawn at 384x256 and scaled x3. The player's hitbox is 10x8 px with axis-separated collision and a corner nudge. The camera eases toward the player. A toast or dialogue box sits above the inventory bar, and the region name shows as a banner on entry. M opens the world map. Talking opens a popup (NPC name, greeting, topic menu: Up/Down, Space, Esc). J opens the journal: every fact you've been told, grouped by who told you, greyed out once it's done (`GameState.journal`, `journal_entries`, `fact_done`). Fog: `Game.fog_map` starts black, and `reveal(region)` copies that region's tiles (`region_tiles`: its own tiles plus the wall and door tiles around it) from the full map; `GameState.visited` says which regions you've been in. Esc closes whatever is open (`wants_escape`) and quits only when nothing is.
- `text.py`: **every line the player reads** (`Text` = English, `Ukrainian`; `LANGUAGES`, default `uk`). Code keeps English identifiers (item and obstacle names are keys in `rules.py`). Ukrainian stores nouns with their cases (nom/acc/gen/loc) and gender. Region names are a hard-stem adjective stem plus a noun, built from `world.name_parts` (indices into `biomes.NAME_PARTS`, so `UK_NAME_PARTS` must stay index-aligned). Reactions use the present tense so verbs needn't agree with gender. `GameState` gets its text object from `lang`; never put player-facing strings in `state.py` or `__main__.py`. The debug tools (`tools/`) stay in English.
- `sprites.py` / `tileart.py`: everything is drawn in code (tiles 16 px, obstacles 32 px so they fill a 2x2 door). `tools/explore.py` is the map viewer with labels.

`rules.py` is the single rulebook. Items **emit** messages (`torch` → FIRE, LIGHT); obstacles are built from **Behaviour** classes that **handle** messages (`bramble thicket` = Burnable + Cuttable). Recipes have ingredients and an optional station (`water` = lake/swamp biomes, `oven` = village). The generator, the checker and (later) the game must all read this same table.

`world.py`: dataclasses (`World`, `Edge`, `Npc`, `Fact`) and graph helpers (`adjacency`, `tree_path`, `hops_from`, `interior_cells`).

## Tactical combat: `tactics/` (step 7, in progress)

The current code implements the Tempo system in `tempo_system.md` (Ukrainian, the user's spec), which is **set aside for Wayfarer** and kept only as a description for a possible separate game (too chess-like after calm exploration). New rules are being decided in `RULES_HISTORY.md` §1–2 (shared Initiative queue, separate move and action); the core will be rewritten for them. `design_notes.md` §10–11 has the plan (balancing with agents, as in `~/PycharmProjects/duelab`).

- `core.py`: pure and deterministic, no pygame, no randomness yet. `new_battle(placements, first=side)`, `legal(b)`, `step(b, action) -> (new battle, events)`; `step` never mutates its input (search agents rely on it). Actions are tuples: `activate/wait/pass` for the unit whose turn it is (turns go by Initiative, which defaults to Tempo; `in_line(b)`), `move/attack/area/done` inside an activation.
- Timing: own Tempo resolves at once; when an activation ends, the other side's pending work moves on by the actor's full Tempo and finished actions resolve then, in start order. Allies never move each other on; time isn't banked. A unit with pending work can't Wait or Pass: it must be activated and carry on. A passer is out for the phase; the last in line may pass for free only if someone on its side has gone, otherwise its Tempo moves time (it must Act or Wait). Movement is 4-directional; melee and line attacks go in 8 directions. Available Stamina = base − Tempo spent this activation. One step at most goes pending; the unit stays put and stops if its cell is taken. Area hits everyone in its fixed cells except the attacker. Stagger cancels pending work and costs the next activation (minimal version, `tempo_system.md` §7).
- `units.py`: unit specs as data (first guesses, to be tested by agents).
- `agents.py`: reference players for balance runs. `macros(b)` lists every distinct whole activation (DFS over actions, deduplicated by state); `GreedyAgent` picks the best by `evaluate` right after it, `SearchAgent` runs minimax over macros (depth 2, width 4). `evaluate` is antisymmetric except the `aggression` policy parameter (without it nobody steps into reach and battles stall). `play_battle(b, {side: agent})`.
- `tools/balance.py`: scenarios × random placements, both sides first; win rates with Wilson intervals and per-action started/hits/missed/interrupted. Findings and rule changes go into `RULES_HISTORY.md` (Ukrainian).
- `tests/test_tactics.py`: every example in `tempo_system.md` as a test, plus random play (legal, deterministic, never mutates).
- `scenarios.py`: teams for balance runs and the battle screen, `placement(team_a, team_b, seed)`.
- `game/battle.py` (BattleScreen): the 15x9 board drawn in code (teams as numbered circles, HP and Poise bars, reachable cells, pending actions as zones/lines with the work left, targeting preview), a human against an agent (`--watch`, `--hotseat`). Input goes through logical buttons: a DualSense via SDL's game controller API (D-pad move; Square/Triangle, L2/R2 attacks 1-4; L1 pass initiative; R1 wait or end the activation; Cross confirm; Circle cancel) or the keyboard (arrows, A S D F, Q, E, Enter, Backspace). **Every action but movement asks for confirmation**; the first move or attack activates the unit whose turn it is. Strings are `BattleText` / `UkrainianBattle` in `game/text.py` (unit kinds and action names must be in both; `tests/test_battle_screen.py` checks).

## Design rules (decided with the user; don't break them silently)

- **No softlocks:** tools are never used up and sources are unlimited (a bucket refills at any water). If consumables are ever added, the checker must switch to a search over game states.
- No two puzzles in a world share a solution (no obstacle's `handles` overlaps another's, or the `emits` of an item already placed).
- A shortcut opens only from the side reached later (`_orient_shortcuts`), so it can never skip a puzzle.
- Every puzzle has a hint NPC reachable before the puzzle opens.
- Door cells are unique (where four regions meet, two edges could otherwise share one gap).
- The tile map must agree with the region graph: walkable tiles of different regions meet only through door tiles, and every door, item, NPC and the goal is reachable inside its region **without passing through any door** (a door may be barred; carving never routes through one).
- Every placed item has one purpose: an ingredient never also clears a puzzle (that's what makes using up ingredients safe).
- Every player-facing word has a Ukrainian form: adding an item, obstacle, behaviour, biome name part, NPC kind or first name means adding it to the tables in `game/text.py` (`tests/test_text.py` fails otherwise, and also checks that Ukrainian region names stay unique).
- Talking can reach every fact an NPC knows (in both languages), and "where should I go?" always names a neighbour one hop closer to the finish (`tests/test_text.py`).
- `tests/test_game.py` plays every world through `GameState` at tile level (flood fill with the game's own collision); if the game and the checker ever disagree, it fails.
- Tests in `tests/test_worldgen.py` check all of the above. Run them after any change to `worldgen/`. If you change rules or placement, add a test for the new invariant.

## Decisions for the game

- **Top-down, smooth scrolling.** Region borders are curved and don't line up with the screen edge. The whole world is generated up front.
- **Fog of war (changed by the user; it replaces "you can see past a border before it opens"):** a region stays black, in the game and on the M map, until the player first steps into it. Its surrounding walls and doors are revealed with it, so you always see the obstacle you're standing at. Items and NPCs on unrevealed tiles aren't drawn. The map labels visited regions in white, and regions someone has named in an answer in grey, at their real position (`GameState.heard`: an obstacle's two sides, an item's region, and the next region and the tower from "where should I go?").
- **Look:** minimal NES/Zelda-style tiles, one tile per cell, **no layers**, no autotiling.
- **Messaging is for discrete verbs only** (use, give, talk, open), sent and handled immediately. Movement and collision are plain code; per-frame messaging is what tangled OrenPrototype.
- **Language:** the game speaks Ukrainian by default (English with `--lang en`). An LLM rephrasing facts must do it per language, and the cache key becomes (npc, fact, lang).
- **Dialogue:** an NPC is `kind + home region + facts` (e.g. "a peasant who lives in Mill Meadow and knows X and Y"). The player picks topics (goals / directions / obstacles) from a popup. Facts already have template sentences (`fact_text`). An LLM may later only *rephrase* facts in character, never invent new ones; cache its output per (npc, fact) so the game works offline.

## Roadmap

1. ~~World brain: regions, graph, puzzles, checker, debug view~~ (done)
2. ~~Biome interiors: tile map, carved paths, minimal tiles, scrollable viewer~~ (done)
3. ~~Playable: walking, collision, pick up, inventory, use/craft, obstacles, one-way gates, win~~ (done)
4. ~~Talk: NPC topic popup from facts (template sentences), directions to the tower~~ (done)
5. ~~Journal of what you've heard; fog of war~~ (done)
6. Later ideas: LLM rephrasing of facts in character (per language, cached per (npc, fact, lang), never new facts); sound.
7. **Tactical combat** (`tactics/`, `tempo_system.md`): core and search agents done, first balance findings in `RULES_HISTORY.md`; battle screen done (`game/battle.py`); next: decide on the findings.

Known gaps:
- About 16% of puzzles fall back to a `locked gate`, because there are only ~10 obstacle types. Adding item/obstacle pairs to `rules.py` reduces this.
- Region borders are smoother than in the original `adventure` (where the second conqueror used a different strategy).

## Conventions

- Talk with the user and write design docs (`design_notes.md`, `tempo_system.md`) in Ukrainian; code, comments, commit messages and this file stay in English.
- Keep it simple and readable; this is a fun project, not an engine. Use plain functions and dataclasses, and no Protocol for every class.
- Use dataclasses for data, keep the rules as data in `rules.py`, and keep randomness seeded.
- Show visual changes by rendering a PNG headlessly (`tools/view.py --png`) and looking at it.
