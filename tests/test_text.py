"""The Ukrainian text covers everything a world can contain, and no English leaks through."""
import re

from game.state import GameState
from game.text import Ukrainian
from worldgen.rules import OBSTACLES, Unlockable, send

ALLOWED_LATIN = {"Space", "Q", "E", "C", "M", "Enter"}


def _no_english(line):
    words = set(re.findall(r"[A-Za-z]+", line))
    assert words <= ALLOWED_LATIN, (line, words - ALLOWED_LATIN)


def test_every_line_of_every_world_has_ukrainian_words(worlds):
    for w in worlds:
        t = Ukrainian(w)
        names = [t.region(r) for r in range(len(w.regions))]
        assert len(set(names)) == len(names), (w.seed, names)        # still unique
        lines = names + [t.region(r, c) for r in range(len(w.regions)) for c in ("gen", "loc")]
        lines += [t.intro(), t.won()]
        for npc in w.npcs:
            lines += GameState(w).talk(npc)
        for name in w.item_types:
            lines += [t.item(name), t.found(name)]
        for name, recipe in w.crafted.items():
            lines += [t.made(name, recipe.ingredients)]
            if recipe.station:
                lines.append(t.need_station(name, recipe.station))
        for eid in w.lock_order:
            o = w.edges[eid].obstacle
            opener = next(n for n, it in w.item_types.items() if send(o, it.emits))
            lines += [t.blocks(o), t.blocks(o, False), t.reaction(send(o, w.item_types[opener].emits), o)]
            lines += [t.no_effect(n, o) for n in w.items]
        for line in lines:
            _no_english(line)


def test_every_obstacle_and_behaviour_is_translated():
    from game.text import UK_OBSTACLES, UK_REACTIONS
    assert {o.name for o in OBSTACLES} | {"locked gate"} == set(UK_OBSTACLES)
    behaviours = {b.__name__ for o in OBSTACLES for b in o.behaviours} | {Unlockable.__name__}
    assert behaviours == set(UK_REACTIONS)
