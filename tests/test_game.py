"""Play every world through the game's own rules, tile by tile."""
from game.state import GameState


def play(w, g=None):
    """A bot that walks everywhere it can (tile flood fill using the game's collision),
    searches every find-spot and picks everything up, crafts in every region it reached, and tries every item on
    every obstacle and every shortcut it stands next to. Returns True if it reaches the goal."""
    g = g or GameState(w)
    tw = w.tw
    while True:
        seen, stack = {w.spawn}, [w.spawn]
        touching = set()                       # barred doors next to reached tiles
        while stack:
            t = stack.pop()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if n in seen:
                    continue
                if g.solid(n):
                    if n in g.door_at and g.barred(g.door_at[n]):
                        touching.add((g.door_at[n].id, g.region_at(t)))
                    continue
                seen.add(n)
                stack.append(n)
        if w.goal in seen:
            return True
        progress = False
        for t in seen & set(g.items_left):
            if t in g.spot_at:
                g.search(t)
            else:
                g.pick_up(t)
            progress = True
        regions = {g.region_at(t) for t in seen}
        made = True
        while made:
            made = False
            for r in regions:
                if g.craft(r)[0]:
                    made = progress = True
        for eid, region in sorted(touching):
            e = w.edges[eid]
            if e.kind == "shortcut" and e.obstacle is None:
                progress |= g.open_shortcut(e, region)[0]
            else:
                for item in list(g.inventory):
                    if g.use(item, e)[0]:
                        progress = True
                        break
        if not progress:
            return False


def test_every_world_can_be_played_to_the_goal(worlds):
    for w in worlds:
        assert play(w), w.seed


def test_wrong_items_do_nothing(worlds):
    """Each puzzle opens only with its intended kind of item (no shared solutions)."""
    for w in worlds[:50]:
        for eid in w.lock_order:
            e = w.edges[eid]
            opener = {name for name, it in w.item_types.items() if it.emits & e.obstacle.handles}
            for name in w.items:
                g = GameState(w)
                if name not in opener:
                    assert not g.use(name, e)[0], (w.seed, name, e.obstacle.name)


def test_a_spent_item_goes_only_with_the_obstacle_it_clears(worlds):
    """Food, gold and keys are used up by the right use, never by a wrong one; tools stay."""
    seen = set()
    for w in worlds[:100]:
        locks = [w.edges[eid] for eid in w.lock_order]
        for e in locks:
            for name in set(w.items) | set(w.crafted):
                it = w.item_types[name]
                g = GameState(w)
                g.inventory = [name]
                ok = g.use(name, e)[0]
                assert ok == bool(it.emits & e.obstacle.handles), (w.seed, name)
                assert g.inventory == ([] if ok and it.spent else [name]), (w.seed, name)
                if ok:
                    seen.add(it.spent)
    assert seen == {True, False}


def test_journal_remembers_every_hint_and_ticks_it_off(worlds):
    """Talk to everyone first, then play: every journal entry ends up done."""
    for w in worlds[:100]:
        g = GameState(w)
        for npc in w.npcs:
            for topic in g.topics(npc):            # ask the obstacle, then the follow-ups
                g.ask(npc, topic.key)
            for topic in g.topics(npc):
                g.ask(npc, topic.key)
        assert len(g.journal) == sum(len(n.facts) for n in w.npcs), w.seed
        assert not any(done for _, _, done in g.journal_entries()), w.seed
        assert play(w, g), w.seed
        assert all(done for _, _, done in g.journal_entries()), w.seed


def test_visiting_reveals_a_region_once():
    from worldgen import generate
    w = generate(3)
    g = GameState(w)
    other = next(r for r in range(len(w.regions)) if r != w.start)
    assert g.visited == {w.start} and not g.visit(w.start)
    assert g.visit(other) and not g.visit(other)


def test_fog_reveals_every_door_from_both_sides(monkeypatch):
    """Walking up to any door, you can see it (and the obstacle in it)."""
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    from game.__main__ import Game
    for seed in range(10):
        game = Game(seed)
        w = game.world
        for eid, ts in w.door_tiles.items():
            e = w.edges[eid]
            for r in (e.a, e.b):
                assert set(ts) <= set(game.region_tiles[r]), (seed, eid, r)
        walkable_in_region = [t for r, ts in game.region_tiles.items() for t in ts]
        assert set(walkable_in_region) >= {t for t in range(len(w.tiles)) if game.state.region_at(t) >= 0}


def test_regions_named_in_answers_go_on_the_map(worlds):
    for w in worlds[:50]:
        g = GameState(w)
        for npc in w.npcs:
            for _ in range(2):                         # twice: follow-ups appear after the obstacle
                for topic in g.topics(npc):
                    g.ask(npc, topic.key)
            named = {f.data[k] for f in npc.facts for k in ("near", "far", "region") if k in f.data}
            assert named | {w.finish} <= g.heard, w.seed
