"""Play every world through the game's own rules, tile by tile."""
from game.state import GameState


def play(w):
    """A bot that walks everywhere it can (tile flood fill using the game's collision),
    picks everything up, crafts in every region it reached, and tries every item on
    every obstacle and every shortcut it stands next to. Returns True if it reaches the goal."""
    g = GameState(w)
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
