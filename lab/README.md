# tactics lab

A bench for measuring what a unit, a pair and a mechanic are worth in Wayfarer's tactical battles.

The engine is the game's own `tactics/` package, imported and never copied, so the lab always
plays by the game's current rules and numbers. The lab lived in its own project
(`~/PycharmProjects/tactics`) until 2026-12-12.

Its extra packages (torch, sb3-contrib, gymnasium) are in `requirements-lab.txt`; the game needs
none of them. The exact solver, the forecast, the grid and the author's tactics run without them;
training, the search with a policy and `lab/env.py` need them.

## The idea

A battle against scripted enemies is deterministic, so a scene is a puzzle for one player. Three
things follow:

- a small scene can be **solved exactly** (`lab/solve.py`): the best score and a line that gets it;
- every other player (the game's planners and MCTS, a learned policy) is **measured against that**:
  below the exact score the player is weak, not the mechanic;
- a mechanic's worth is an **ablation**: the scene's score minus the score with the ability
  switched off (`rogue_wolf` vs `rogue_wolf-backstab`), by the exact answer and by each player.
  A mechanic the exact answer values and a weak player doesn't is one that rewards skill.

One score for everyone (`lab/score.py`, the game's own MCTS result): a win is 0.5 + 0.3 x heroes
standing + 0.2 x health left; no win is 0.3 x harm done.

## Commands

```bash
.venv/bin/python -m lab.solve rogue_wolf rogue_wolf-backstab --line   # exact; cached in runs/lab/<scene>/exact.json
.venv/bin/python -m lab.train rogue_wolf --seeds 3                    # MaskablePPO; stops at the exact score
.venv/bin/python -m lab.compare rogue_wolf rogue_wolf-backstab        # the table: every player, every scene
.venv/bin/python -m lab.compare --all --out runs/lab/report.md
.venv/bin/python -m pytest -q tests/test_lab.py
```

## Scenes

`lab/scenes.json`, in the engine's scenario format with every unit placed. A name carries changes:

    rogue_wolf                    the scene as written
    rogue_wolf-backstab           no hero has the backstab
    rogue_wolf+wolf.hp=4          an override (any key the game's --set takes; place.rounds too)

## Files

- `lab/engine.py`: the one place the lab takes the engine from.
- `lab/scenes.py`, `lab/scenes.json`: scenes and their changes.
- `lab/score.py`: the score, and the most a position can still be worth.
- `lab/solve.py`: the exact solver.
- `lab/env.py`: a scene as a Gymnasium environment: one engine action per step, an action mask
  straight from the engine's `legal`, the score as the only reward, given at the end.
- `lab/train.py`: MaskablePPO on a scene; keeps the best whole battle it ever played.
- `lab/players.py`, `lab/compare.py`: the players and the table.
- `lab/data/`: the lab's own plain units (a warrior with nothing but a blow), for building up
  from the simplest battle one mechanic at a time; scenes `duel3`, `duel5`, `duel7`.
- `lab/race.py`: the forecast by arithmetic alone (two clocks, no tactics).
- `lab/team.py`: the same race for squads, with no tactics (who hits whom is still rough for pairs).
- `lab/drill.py`: a hero's player made of the rules the exact lines of plain units follow (one aim
  for the squad, stand out of reach, back off after a shot): player `drill` in `lab/players.py`.
- `lab/grid.py`: a base scene x every combination of changes: forecast, simple players, exact.
- `runs/lab/`: everything measured (not in git); `runs/lab/replays/`: battle logs of the exact
  lines and the author's tactics, for `python -m game.battle --replay`.
