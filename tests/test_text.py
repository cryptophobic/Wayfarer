"""The Ukrainian text covers everything a world can contain, and no English leaks through."""
import re

from game.state import GameState
from game.text import Ukrainian
from worldgen.rules import OBSTACLES, Unlockable, send

ALLOWED_LATIN = {"Space", "Q", "E", "C", "M", "J", "Up", "Down", "Esc", "Enter"}  # key names


def _no_english(line):
    words = set(re.findall(r"[A-Za-z]+", line))
    assert words <= ALLOWED_LATIN, (line, words - ALLOWED_LATIN)


def _talk_through(g, npc):
    """Ask every topic until no new ones appear; return all labels and answers."""
    lines, done = [], set()
    while True:
        new = [t for t in g.topics(npc) if t.key not in done]
        if not new:
            return lines
        for topic in new:
            done.add(topic.key)
            lines += [topic.label] + g.ask(npc, topic.key)


def test_talking_reaches_every_fact(worlds):
    """Every fact an NPC knows can be asked about, in every language."""
    for w in worlds:
        for lang in ("uk", "en", "ru"):
            g = GameState(w, lang)
            for npc in w.npcs:
                _talk_through(g, npc)
                i = w.npcs.index(npc)
                assert {(i, ("fact", k)) for k in range(len(npc.facts))} <= g.asked, (w.seed, npc.name)
                assert all(t.asked for t in g.topics(npc)), (w.seed, npc.name)


def test_directions_point_the_right_way(worlds):
    """'Where should I go?' names a neighbour one step closer to the finish."""
    for w in worlds:
        g = GameState(w)
        hops = w.hops_from(w.finish)
        for npc in w.npcs:
            compass, n, nxt = g.way(npc.region)
            assert n == hops[npc.region] and hops[nxt] == n - 1, w.seed


def test_every_line_of_every_world_has_ukrainian_words(worlds):
    for w in worlds:
        t = Ukrainian(w)
        names = [t.region(r) for r in range(len(w.regions))]
        assert len(set(names)) == len(names), (w.seed, names)        # still unique
        lines = names + [t.region(r, c) for r in range(len(w.regions)) for c in ("gen", "loc")]
        lines += [t.intro(), t.won(), t.controls, t.new_world, t.title, t.seed,
                  t.journal, t.journal_empty, t.journal_updated, t.journal_keys]
        g = GameState(w)
        for npc in w.npcs:
            lines += [t.npc(npc), t.greeting(npc)] + _talk_through(g, npc)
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


def test_every_line_of_every_world_has_russian_words(worlds):
    """The same for Russian: every line, every case of every region name, no English."""
    from game.text import Russian
    for w in worlds:
        t = Russian(w)
        names = [t.region(r) for r in range(len(w.regions))]
        assert len(set(names)) == len(names), (w.seed, names)        # still unique
        lines = names + [t.region(r, c) for r in range(len(w.regions)) for c in ("acc", "gen", "loc")]
        lines += [t.in_region(r) for r in range(len(w.regions))]
        lines += [t.intro(), t.won(), t.controls, t.new_world, t.title, t.seed,
                  t.journal, t.journal_empty, t.journal_updated, t.journal_keys]
        g = GameState(w, "ru")
        for npc in w.npcs:
            lines += [t.npc(npc), t.greeting(npc)] + _talk_through(g, npc)
        for name in w.item_types:
            lines += [t.item(name), t.found(name)]
        for s in w.spots:
            lines += [t.spot(s), t.nothing_in(s)] + ([t.found_in(s, s.item)] if s.item else [])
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
            assert not re.search(r"[іїєґ']", line), line                # no Ukrainian letters slipped in


def test_every_russian_table_matches_the_ukrainian_one():
    from game.text import (RU_ITEMS, RU_KINDS, RU_NAMES, RU_OBSTACLES, RU_REACTIONS, RU_SPOTS, RU_STATIONS,
                           UK_ITEMS, UK_KINDS, UK_NAMES, UK_OBSTACLES, UK_REACTIONS, UK_STATIONS)
    from worldgen.catalog import SPOTS
    assert set(RU_ITEMS) == set(UK_ITEMS) and set(RU_OBSTACLES) == set(UK_OBSTACLES)
    assert set(RU_REACTIONS) == set(UK_REACTIONS) and set(RU_STATIONS) == set(UK_STATIONS)
    assert set(RU_KINDS) == set(UK_KINDS) and set(RU_NAMES) == set(UK_NAMES)
    assert set(RU_SPOTS) == set(SPOTS)


def test_the_party_texts_are_translated():
    """Every hero's role and ability texts have English and Russian made from the hero files as
    they are now (tools/party_text.json; translate there when a hero file changes)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import export_party
    stale = []
    doc = export_party.export(stale)
    assert not stale, stale
    for h in doc["heroes"]:
        assert h["nameRu"] and h["roleEn"] and h["roleRu"], h["kind"]
        for a in h["abilities"]:
            assert a["nameRu"] and a["whatRu"] and a["whenRu"] and a["whatEn"] and a["whenEn"], a["key"]
