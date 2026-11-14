# Wayfarer: Design Notes (brainstorm)

**Status:** ideas to think about later, not decisions. This collects the discussion that
followed `lore_concepts.md` (the priest's-perspective concept). Where an idea is only a
proposal, it says so.

---

## 1. Pillars

- **The truth is fixed; the evidence is procedural.** The metaphysics, the factions, what is
  being exhausted and how the endings work are the same in every run. Each seed changes
  where things are, who knows what, which fragments of evidence turn up, and the mission.
- **Knowledge is the progression** (Outer Wilds, Return of the Obra Dinn, Heaven's Vault).
  What carries between runs is understanding of the world's rules, not memorised locations.
  That suits procedural worlds better than fixed ones.
- **Every world is provable.** The existing guarantee (solvable by construction, with a
  checker) extends to the new systems: each archetype can finish its mission, the final
  argument is winnable from each side, and blindness never causes a softlock.
- **Tactical, in the style of Fallout 1/2 and BG3.** Real-time exploration, turn-based
  encounters on the same tile map.

## 2. The world's secret (proposal, open)

`lore_concepts.md` §9 asks what is being exhausted. One answer to react to:

- The world's **vitality flows like water**, through springs and rivers (the Empty Cup).
- **Magic draws** vitality straight out: fast, spectacular, and it burns the source (the
  Stone of Pure Flame).
- **The Church binds** the flow with seals: order, harvests, roads, predictability. A bound
  spring stops moving and slowly dies (the Silver Seal's "resisting" sound).
- **Deadlock:** both draw on the same finite flow. One drinks it and the other dams it; every
  compromise only splits a shrinking supply. The deadlock comes from the world's rules, not
  from stubbornness (Act IV).
- **Third path:** give back. Unseal springs, stop drawing. It costs the Church's stability and
  magic's power: a real loss, not a happy button.
- **The monk's origin (optional):** his remote home kept the old practice of giving back,
  without knowing what it was.

Why it's attractive: each part is a **rule the game can simulate** (a vitality value per
region, springs, seals, drawing), so the secret ending can be checked mechanically.

## 3. Protagonists: archetypes, lenses, blindness

**Archetypes aren't fixed.** These are examples: monk, mage, mercenary, merchant. Others could
follow (scholar, peasant, Church inspector...).

| Example | Motivation | Temptation / arc |
|---|---|---|
| Monk | fine with the quest; nothing to gain | the cleanest observer and the blindest; his arc is losing his contentment |
| Mage | a better life | a Church licence (join the system that dams the flow), or power by drawing (it burns the land) |
| Mercenary | doubts the moral choices | paid by whichever side hires them; from "whose orders?" to their own judgement |
| Bankrupt merchant | money | the most profitable trade is selling exhaustion (flame stones, sealed-water rights) |

**Characteristics are lenses**: ways of reading the world.

| Lens | Sees |
|---|---|
| Faith | doctrine, rites, Church history, what seals mean |
| Arcana | the flow, drawing, residue of spells |
| Ledger | money, who profits, contracts, prices |
| Steel | violence, fear, lies, what people hide |

**Blindness, three strengths:**
1. **Misreading (default).** Everyone sees the object; each lens reads it differently. All
   readings are true and none is complete. Example, a sealed dry spring:
   - Monk: "Blessed and sealed by the Church; the water was impure."
   - Mage: "The seal is damming the flow. There's pressure under it, and it's dying."
   - Merchant: "The seal has the abbey's mark. The mill pays rent to the abbey."
   - Mercenary: "The villagers won't look at it. Someone was hurt over this."
   - A lens you lack can leave a hint: *"There's something about this seal you can't quite name."*
2. **Hidden evidence.** Some clues are invisible without the lens: the mage feels a drained
   place, the mercenary finds a hidden grave. Use sparingly.
3. **Hidden world (user's idea).** Blindness can hide *parts of the world*: paths, doors or
   even regions that exist only for a lens. Fog of war already hides unvisited regions; a lens
   gate could hide places you'll never reach this run. This is where the parallel travellers
   part ways (§4).

**Knowledge becomes perception.** Reaching a conclusion ("seals stop the flow") lets you see a
weak version of that lens for the rest of the run: "once you understand, you start to see".

**Lenses as on/off vs levels:** start with on/off plus "knowledge becomes perception"; add
levels (0–3) only if needed.

## 4. The other wayfarers

The other archetypes **travel the same world at the same time**, as simulated rivals and companions.

- **They appear Dark Souls style**: summoned or met at certain places (shared sites like the
  same ruins, archive or troubled village), not as a full simulation walking the map.
- **You can travel together for a while**: share a lens ("Mage, what do you make of this
  seal?") and fight side by side. **At some point the roads split**: a path only one of you
  can perceive or take. They can't follow you, and you can't follow them. Your blindness
  hides part of the world from you.
- **Sharing is a trade-off**: a companion who travels with you sees your evidence too, which
  makes them stronger in the final argument.
- **Competing**: race them to a source, or they take what you wanted.
- This answers "playing alone, then suddenly a team": the party forms gradually, out of
  relationships built during the run.

## 5. Evidence

- **Lore is facts**, the same `Fact` system NPCs already use, plus new kinds: testimony,
  document, observation, rumour. The journal already records them.
- **Factions disagree**: different NPCs give conflicting versions of the same fact (unreliable
  interpretations, `lore_concepts.md` §8).
- **Conclusions** form a deduction board: a conclusion needs, for example, 3 of 5 supporting
  facts. Reaching one unlocks topics, lens perception and arguments.
- **Each truth has evidence for several lenses**, so any archetype can reach it by its own
  route. This answers "I have to play every archetype": you replay for a new route, not
  because you're locked out.
- **Codex across runs**: conclusions persist; perception doesn't. A monk after a mage run
  *knows* seals dam the flow and can ask about it, but must still find evidence his own way.

## 6. Impacting the world

- **Several ways through every obstacle**, one per lens or ability: feed the troll, curse it
  (mage), scare it (mercenary), pay it (merchant). The rules engine supports this: an
  archetype's abilities *emit* messages (mercenary HIT/FEAR, merchant GOLD, monk AUTHORITY).
  The checker would prove solvability per archetype, and must handle "either A or B".
- **Visible cost on the map**: drawing makes a region wither (grass to dirt, water to mud);
  sealing makes it orderly and still. The player watches the map change because of them.
- **NPCs remember** which way you used, and their answers change.

## 7. The final arc

1. **The party gathers** (the wayfarers you met, travelled with, or competed with) and
   **challenges something together**: a tactical battle.
2. **Then the allies turn on each other** (Japanese and Korean RPG style). Whoever collected
   the evidence that convinces is right. Violence is open: maybe it's fought out only against
   non-intelligent things, or the argument itself is the battle (below).
3. **The argument as a tactical battle** (proposal; Disco Elysium and Ace Attorney as
   references): evidence pieces are your actions; each opposing claim is a target; a piece
   beats a claim only if it actually contradicts it. One decisive piece beats ten weak ones.
   Companions add their evidence and lens.
4. **The game asks**: *"Is this what you truly wanted to happen? Are you sure you're right,
   that you're not missing something?"*
5. **When you lose, the losses are concrete**: opponents play evidence you never saw ("The
   merchant puts a ledger on the table. *Where did she get that?*"). Each piece goes into the
   codex as **rumoured evidence** with a hint of its source, so the next run starts with a goal.
6. **Tie**: choose the ending, or walk away and collect more.
7. **Secret finale**: you have an answer for everything, and can fix the world (the third path).
8. **Endings are reports.** The monk was sent to report; each archetype writes its own
   document (to the abbey, to creditors, a mage's diary) from the journal and its actions.

## 8. Replay: problems and answers

| Problem | Answer |
|---|---|
| Obliged to play every archetype | companions lend their lens; every truth has evidence for several lenses; lenses grow during a run |
| Alone all game, then a sudden team finale | the party forms gradually: parallel travellers, travelling together, splits, rivalry |
| Only losers replay; boring after catharsis | losing shows concrete missed evidence; winning reveals an unforeseen consequence (Hades, Outer Wilds); plan an end (about 5–10 runs to the third path), after which replay is for builds, challenges and new worlds |

Runs are short (30–40 min) with different missions per seed (report on a magician, find a
missing inspector, recover a seal, deliver a letter); the tower becomes one destination of many.

## 9. Tactical combat (the current focus)

- **Exploration stays real-time; encounters switch to turns** on the same tile map (Fallout,
  BG3). Trees and rocks are cover; water and walls block.
- **Action points** (Fallout): move, attack, use, ability.
- **Environmental combat comes from the rules engine**: abilities and items emit messages and
  terrain behaviours handle them. A fire spell burns a bramble the way the torch does; a
  bucket of water puts out a bonfire; an axe fells a tree into cover. That interaction is
  BG3's best feature, and `emits`/`handles` already describes it.
- **First slice**: one character against 2–3 enemies, with move, attack and one ability, on a
  real region. Then companions, then the argument battle.

## 10. Balancing with agents (the duelab approach)

The user's diploma project (`~/PycharmProjects/duelab`, reference only) trains agents for a
1D duel and uses them to find exploits and dead options in the rules. What carries over:

- **Pure deterministic core**: `step(state, action) -> (state, events)`, integer maths, the
  RNG inside the state. Training, replays, tests and analysis pages all depend on it.
- **Enemies are data** (like duelab's BotSpec): stats, attacks, behaviours and the parameters
  of one parametric policy. A new creature is a data entry, not code.
- **Exploit hunting drives rule changes.** Agents found duelab's jab lock, stamina-debt
  attacks, the backstab loop and the dominant armoured heavy; each became a rule change in
  `RULES_HISTORY.md`. Tactics are full of cheese (endless kiting, one dominant item, terrain
  abuse), so Wayfarer keeps its own `RULES_HISTORY.md` from the first combat rule.
- **Honest opponents**: enemies try to win under fair limits; no scripted "worthy losers".
- **Analysis pages generated from the core**: creature x archetype win rates, ability x enemy
  effectiveness, damage per AP. Tests fail when they're stale.
- **Statistics**: several seeds, confidence intervals, held-out creatures. Hit rolls make
  turn-based results noisy, so this matters more than in the duel.

What's different in turn-based play:

- **Search first, RL second.** With cheap state copies, a reference player can search
  (greedy lookahead, expectimax over rolls, MCTS) with no training. RL (MaskablePPO) comes in
  where search is too shallow to find long-term cheese.
- **Observations are harder** than duelab's fixed vector: a grid, terrain, several units.
  Another reason to start with search.
- **Action masks come for free**: AP, range and line of sight define what's legal.
- **The human limit is information, not reaction time**: the agent sees only what the player
  sees (fog, hidden stats, lens blindness), or it finds exploits no human could.

**Encounter checker (the best fit).** The solver already knows what the player carries when
they reach each region (`region_round` and the walkthrough). The generator places an
encounter, then the reference agent fights it with exactly that inventory and archetype. Each
encounter is provably winnable and its difficulty is *measured* ("wolves in Тихий луг: 85% for
a monk with a stick at round 2"). Target win rates falling with depth give a difficulty curve
by construction. The same runs check archetype parity, that non-violent answers are neither
dominant nor useless, and that no single item answers everything.

## 11. Tactical core: a sketch (proposal)

A new package `tactics/`, pure Python with no pygame, like `GameState`.

**State** (`Battle`, a dataclass that's cheap to copy):
- `grid`: a crop of `world.tiles` around the encounter, plus cover and blocking per tile read
  from `MATERIALS` (tree and rock: full cover; bush: half cover and concealment; water and
  walls: block movement; water doesn't block sight).
- `units`: id, side, kind, tile, hp, ap, status (calm, asleep, fleeing, scared), and the
  behaviours it's built from.
- `order` and `active`: initiative order and whose turn it is.
- `rng`: one integer (e.g. splitmix64), so copying and saving the state is trivial. Not
  `random.Random`, and never the global one.

**Actions** (one at a time, by the active unit):
- `Move(path)`: 1 AP per tile, 4-directional (diagonals are an open question).
- `Attack(target, attack)`: AP cost, range, hit chance in integer percent = base − cover −
  distance penalty; damage is an integer range.
- `Use(item, target)`: the item's `emits` go to the target unit or tile through `rules.send`,
  the same path as obstacles. FIRE on a bush burns it (cover is gone), WATER on a bonfire puts
  it out, FOOD to a Hungry wolf calms it, FEAR makes a Fearful boar flee, MUSIC puts a Sleepy
  giant to sleep.
- `Ability(id, target)`: archetype abilities, which also emit messages (§6).
- `EndTurn`.

`legal(state)` lists the legal actions (the action mask). `step(state, action)` returns the
new state and events (`moved`, `hit`, `missed`, `calmed`, `burned`, `fled`, `downed`), which
the UI animates and `text.py` turns into lines.

**Creatures as data** (entries next to `rules.py`):

```python
"wolf": dict(hp=8, ap=6, defence=0, sight=8,
             attacks=[dict(name="bite", ap=3, range=1, hit=70, dmg=(2, 4))],
             behaviours=["Hungry", "Fearful"],          # FOOD calms it, FEAR makes it flee
             policy=dict(aggression=0.8, preferred_range=1, flee_hp=3, pack=True)),
```

**Enemy AI**: one parametric policy shared by every creature (approach, keep range, flank to
beat cover, retreat under `flee_hp`, stick to the pack), tuned through `policy` parameters, as
in duelab. Later, an RL policy can replace it for some creatures.

**Starting and ending a battle**: exploration stays real-time. When a hostile creature sees
the player (sight radius plus line of sight), the game switches to turns on the crop around
the trigger, with everyone at their current tiles. The battle ends when no hostile is left
able to fight (downed, calmed, asleep or fled). Defeat means you wake in the village with
everything you carried, so the no-softlock rule holds. The first slice has no consumables
(no potions, no ammo), so the checker stays exact.

**Tools**: `tools/balance.py` runs N battles per (creature group, archetype, inventory) with
the reference agent and prints win rates with confidence intervals; an HTML page comes later.
Tests: determinism (same seed and actions give the same events), every action in `legal` is
accepted by `step`, and every placed encounter beats its target win rate.

## 12. Guarantees to extend

- Solvable per archetype (blindness costs understanding, never progress on the mission).
- Every encounter is winnable with what the player carries when they reach it, at a measured
  win rate (§10); defeat never loses items.
- The final argument is winnable from each side; the secret finale is reachable across runs.
- No softlocks: if consumables arrive (ammo, potions), the checker must search game states.

## 13. Open questions

1. What is exhausted: vitality, springs and seals (§2), or something else?
2. Does knowledge persist between runs (codex), or does each run stand alone?
3. Is this the Wayfarer setting, or does it become Oren?
4. Violence: who can be fought? Only non-intelligent things, or anyone? Is the final fight
   between allies lethal?
5. Is the argument its own battle, or a simpler evidence comparison?
6. Does a motivation have its own ending (the merchant gets rich, or doesn't), separate from
   the world ending?
7. How much of the parallel travellers is simulated, and how much is scripted appearances?
8. Hit rolls (Fallout) or deterministic damage with visible outcomes (Into the Breach)?
   Deterministic damage makes search and balancing much easier.
9. Grid: 4-directional movement, or diagonals (and at what cost)? One unit per tile?
10. Does a battle happen on a crop of the region, or on the whole region?
