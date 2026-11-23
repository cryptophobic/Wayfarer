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
.venv/bin/python tools/export.py 42 [--out DIR]     # world for Unity: DIR/{manifest,geometry,entities}.json (format in the tool's docstring; exports/ is git-ignored)
.venv/bin/python tools/voice.py 42 --models gemma3:12b <other>   # NPC lines in character by a local LLM (Ollama), checked for lost / invented / moved names -> runs/voice/world_42_uk.md
.venv/bin/python -m game [seed] [--lang en]    # play (Ukrainian by default): arrows/WASD walk, Space talk/use/open, Q/E item, C craft, M map
.venv/bin/python -m game 42 --shot x.png [--at-lock | --at-npc] [--keys space,down,space]  # headless screenshot; warp to the first puzzle or its hint NPC, then press keys
.venv/bin/python -m game.battle [--scenario knight_rogue_vs_troll] [--seed 0] [--watch | --ai rogue] [--depth 1 | --mcts 300]  # tactical battle: DualSense or keyboard; R / Options reloads tactics/data/
.venv/bin/python -m game.battle --scenario duel_close --shot x.png --keys right,triangle   # headless battle screenshot
.venv/bin/python -m game.battle --stats troll_sacrifice [--arena troll_glade] [--control troll=human,heroes=agent]  # demo arena + stat preset; anyone played by human / agent / script
.venv/bin/python tools/balance.py [scenario ...] -n 100 [--depth 2 | --mcts 300] [--guess all] [--rules opportunity=0,unseen=any] [--set troll.hp=200]  # tactical balance runs
caffeinate -i .venv/bin/python tools/sweep.py --preset night2 --out runs/night2   # overnight sweep (resumable); --preset smoke for a 1-minute check
caffeinate -ims .venv/bin/python tools/sweep.py --preset spirit --out runs/spirit  # the monk scenario; goals add 30-70% of wins without a kill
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
- `icons.py`: 32x32 pixel icons of the battle units (strokes of palette letters plus an automatic outline; `python -m game.icons x.png` for a sheet), drawn by `game/battle.py` over the team disc.
- `sprites.py` / `tileart.py`: everything is drawn in code (tiles 16 px, obstacles 32 px so they fill a 2x2 door). `tools/explore.py` is the map viewer with labels.

`rules.py` is the single rulebook. Items **emit** messages (`torch` → FIRE, LIGHT); obstacles are built from **Behaviour** classes that **handle** messages (`bramble thicket` = Burnable + Cuttable). Recipes have ingredients and an optional station (`water` = lake/swamp biomes, `oven` = village). The generator, the checker and (later) the game must all read this same table.

`world.py`: dataclasses (`World`, `Edge`, `Npc`, `Fact`) and graph helpers (`adjacency`, `tree_path`, `hops_from`, `interior_cells`).

## Tactical combat: `tactics/` (step 7, in progress)

Design: `design_notes.md` §9 (combat is part of the world: lenses are the stats, battles on the world map, a companion most of the way). Rule decisions and agent findings: `RULES_HISTORY.md` (Ukrainian); §10 is the plan for enemies: body / temperament / guise ("troll" = heavy body + furious temperament), RL reward = winning (shared, dominant) + a smaller temperament bonus for *how* to win (no enemy throws a fight; checked against one trained to win only), balance stays algorithmic. The earlier Tempo system is set aside: its spec is `tempo_system.md`, its code was deleted (last in commit 700bc5d). The user's battle hypotheses live in `hypothesis/` (intuitive numbers, not binding).

- `core.py`: pure and deterministic, frozen dataclasses, no pygame, no randomness yet. `new_battle(placements, rules, width, height, blocked, focus)`, `legal(b)`, `step(b, action) -> (new battle, events)`; `step` never mutates its input (it uses a fast `replace` that copies `__dict__`; `UnitSpec` compares by identity, so hashing states stays cheap). One shared queue per round by Initiative (ties: heroes, then id). A turn has movement points (orthogonal steps) and one action: `("use", ability, target)` or `("dash",)`; `("move", dir)`, `("end",)`. An `Ability` is data with a few effects: `damage`, `hits` (blows per use, guard halves each), `range` (Chebyshev; 1 = melee in 8 directions), `target` enemy/self, `requires: "unseen"` (target's `focus` is on someone else) or `"behind"` (only from the cell right behind the target; with the target's kind in the user's `knows`, also from the rear diagonals for `weak_spot` x damage), `turns` (target's attention goes to the user), `guard` (half damage until the user's next turn), `area` (everyone within R of the target's cell, allies and the user too), `delay` (cast now on the target's cell, lands at the start of the user's next turn; `Unit.casting`; a blow that hurts the caster breaks it), `surge` (+S damage per point of `Battle.power`, the strength of the place: scenario key `power`, sweep/balance `place.power`; `core.strength`). `stance` defense/attack and a unit `shield` (stances, RULES_HISTORY §13; the knight, Gart): the shield soaks damage only in defense (a friend's spell too), a break leaves no stance and an empty shield, only a melee blow makes it whole (`core.mends`: any blow, an opportunity hit too, whatever it did; not the challenge, nothing from afar); blows off the attack stance are half, opportunity hits only from attack; `taunt` R turns every enemy near to the user (the new challenge). The mage (`fire_wave`: delayed 3x3, `lightning`: a bolt like the bow) is the first user; `agents.pending` counts a cast spell as 0.6 of its damage so planners keep casts among their options. **Spirit** (design_notes.md §15): a second gauge, full at HP, falling by the unit's `fear` (0 = never breaks, the default, so old scenarios are unchanged) x damage taken, +1 for a blow from behind, 2 when an ally within 2 falls, 2 more when left alone against two or more, and `calm` (an ability effect; `requires: "seen"` = the target must be looking at the user). At 0 the unit yields (`("yielded", id)`, removed like a death), so a battle can be won without a kill. Agents and MCTS count an enemy by `agents.standing` (min of HP and spirit). `Battle.dead` keeps the side of every unit that died; `Planner(mercy=...)` (sweep agent `pacifist`) pays for each kill, so it measures whether a bloodless win is reachable when the player looks for one. Findings: RULES_HISTORY §11 (at fear 1.0 every bloodless win comes from calm: peace is the monk's job, by design). Scenarios `monk_knight_vs_brigands` / `monk_knight_vs_wolves`: a monk who never strikes (calm, beckon, defend). `Rules`: `opportunity` (leaving an enemy's reach draws one hit from its strongest plain melee ability, one reaction per round), `unseen` ("attention" or "any"), `behind` ("facing" or "any"), `dash`. **Facing** (one of 8, `RING`): a step faces its way, an ability faces its target, the end of a turn faces the focus; between its turns a unit keeps looking that way unless turned (`turns` also turns the face); opportunity hits don't turn. `facing_to`, `rear(unit)`, `damage_factor`. A unit attends to whom it last used an ability on, or who turned it; cleared when that unit dies. Units with a `script` are played by `script.py`.
- `data/*.json` + `config.py`: **abilities, units (archetypes) and scenarios are JSON** (small numbers, in "hits": sword 2, club 1, bow 1, dagger 1 twice (`hits: 2`), backstab 4; HP knight 6, rogue 3, troll 26 (`finisher`, Initiative 12: the night3 pick, RULES_HISTORY finding 15); tests pin the old numbers in `MECHANICS` so tuning the JSON never breaks rule tests) so the user can tweak and try them. `load()` validates (unknown keys, abilities, scripts are errors), `spec(cfg, unit, overrides)`, `build(cfg, scenario, seed, rules, sets)` (fixed `at` positions or seeded random: heroes left, enemies right, rocks between), `parse_rules`. Unit and ability names for the player live in the JSON (`name: {uk, en}`), an exception to the text.py rule; tests check both languages are there.
- `script.py`: `SCRIPTS` for enemy archetypes, dumb on purpose for now (the plan: find a battle that feels good, then train an enemy with RL to behave like that depending on circumstances). `brute`: hit the focus (or nearest) with the strongest ability in reach, else walk the shortest path to it, dash if walking won't reach. `nearest`, `weakest`, `finisher` (weakest in reach, else its focus), `steady` (never dashes): other simple behaviours; `GUESSES` (brute, finisher, steady) are the ones that respect attention, used as the heroes' guesses. `guard`: stay put, hit whoever is in reach. `tactician`: a hero rule of thumb on effects (turn an enemy away from an ally, else hit hardest), used in MCTS rollouts.
- `agents.py`: `turns(b)` lists every distinct whole turn (DFS, keeps the visit with the most movement left); `advance(b)` plays scripted units; `Planner(depth, width)` looks ahead over unscripted units' turns (depth 1 = greedy, still sees the scripts' answers before its next turn); `evaluate`; `play_battle(b, planner)`. With `guesses` (`--guess all`) a planner doesn't know the enemy script: it scores each turn under every guessed script (one hypothesis per line of play) as `blend` x worst + rest x average; MCTS samples a guess per expansion and per rollout. Guesses narrow down from what the agent sees (`Belief`: `play_battle` / `advance(watch=agent)` call `agent.observe(b, action)` for every scripted action; only the guesses with the fewest misses stay; `learn=False` for the old behaviour). Without guesses agents know the scripts exactly and exploit their holes.
- `mcts.py`: `MCTS(iterations, seed)`, same `choose(b)` as `Planner`: UCT over whole turns (enemy answers played on expansion), progressive widening ordered by `evaluate` (ordering only, never a score), rollouts where everyone plays `brute` and heroes sometimes a random action, result in [0, 1] from win, survivors, health and damage done; the tree is reused between turns. Seeded, so battles replay. About 5 s per battle at 300 iterations.
- `demo/`: fixed arenas (`arenas/*.json`: board, walls, every unit placed; `control` per entry) and stat presets (`stats/*.json`: `arena` + `set` of sweep-style overrides, from the findings: good / interesting / bad). `config.load_arena`, `load_stats`, `apply_params` (the sweep's overrides), `apply_control` / `parse_control` (human, agent or a script for any unit; human and agent units lose their script). A planner plays its own `side`: `agents.advance(side=...)`; a foe with no script is imagined as `brute` (`agents.FALLBACK`). Catalog in Ukrainian: `game_system/tactics/presets.md`.
- `tools/balance.py`: scenarios × placements; hero win rate (Wilson), rounds, deaths, damage dealt/taken per unit and action, action use, target switches. `--rules k=v,...` on top of the scenario's rules, `--set troll.initiative=12` to change specs.
- `tools/sweep.py`: the stage-2 sweep. A grid of overrides (`troll.hp`, `club.damage`, `troll.script`, ...) on `knight_rogue_vs_troll`; stage A weak player (greedy, guessing) on every config, B strong honest player (depth 2, guessing) on configs picked from A, C exploit finder and MCTS on the best of B. Goals (B): win 80-95%, 6-10 rounds, a teammate lost in 20-50% of wins, every hero ability used; `distance` measures the miss. `--recheck DIR --out D -n 100` replays a run's candidates (strong-player numbers met) with every agent. Multiprocess, appends JSONL per config so a stopped run resumes; writes `<out>/report.md`. `runs/` is git-ignored.
- `game/battle.py` (BattleScreen): a scenario on the board drawn in code (units as circles with initials and a wedge where they look, HP bars, guard marker, enemies' backs lit for a unit with a blow from behind (rear diagonals paler, if it knows their weak spots), an arrow for each scripted unit's attention, reachable cells with red dots where every path draws an opportunity hit, targeting preview with the damage). You play the unscripted units (`--watch`: the planner plays them; `--ai rogue`: just that one). Logical buttons: DualSense via SDL's game controller API (D-pad move; Square/Triangle/L2/R2 abilities 1-4; L1 dash; R1 end turn; Cross confirm; Circle cancel; Options reload the JSON) or the keyboard (arrows, A S D F, Q, E, Enter, Backspace, R). **Everything but a plain step asks for confirmation**; a step that draws an opportunity hit asks too. Strings: `BattleText` / `UkrainianBattle` in `game/text.py`.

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
7. **Tactical combat** (`tactics/`): skirmish core (shared Initiative queue, move + action), abilities/units/scenarios as JSON, scripted enemies, planner agents, battle screen done; first findings on knight + rogue vs troll in `RULES_HISTORY.md` §3; next: play and tune scenarios, then RL enemies that behave like the scripted ones that felt good.

Known gaps:
- About 16% of puzzles fall back to a `locked gate`, because there are only ~10 obstacle types. Adding item/obstacle pairs to `rules.py` reduces this.
- Region borders are smoother than in the original `adventure` (where the second conqueror used a different strategy).

## Conventions

- Talk with the user and write design docs (`design_notes.md`, `RULES_HISTORY.md`, `hypothesis/`) in Ukrainian; code, comments, commit messages and this file stay in English.
- Keep it simple and readable; this is a fun project, not an engine. Use plain functions and dataclasses, and no Protocol for every class.
- Use dataclasses for data, keep the rules as data in `rules.py`, and keep randomness seeded.
- Show visual changes by rendering a PNG headlessly (`tools/view.py --png`) and looking at it.
