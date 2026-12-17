"""The item catalog (worldgen/catalog.py) hangs together and agrees with the rulebook."""
import re

from game.text import UK_ITEMS
from worldgen import catalog, rules
from worldgen.biomes import BIOME_WEIGHTS


def test_the_rulebook_items_are_in_the_catalog_unchanged():
    for name, it in rules.ITEMS.items():
        c = catalog.ITEMS[name]
        assert c.emits == it.emits and c.spent == it.spent, name
        assert it.recipe is None or c.recipe == it.recipe, name
        assert c.uk == UK_ITEMS[name], name
    for station, biomes in rules.STATIONS.items():
        assert catalog.STATIONS[station] == biomes


def test_biomes_are_the_generators():
    assert set(catalog.BIOMES) == set(BIOME_WEIGHTS) | {"village"}
    for s in catalog.SPOTS.values():
        assert s.biomes and s.biomes <= set(catalog.BIOMES), s.name


def test_every_item_can_be_had():
    assert len(catalog.ITEMS) >= 100
    for it in catalog.ITEMS.values():
        assert set(it.found) <= set(catalog.SPOTS), it.name
        assert len(set(it.found)) == len(it.found), it.name
        assert it.emits <= set(catalog.MESSAGES), it.name
        if it.recipe:
            assert set(it.recipe.ingredients) <= set(catalog.ITEMS), it.name
            assert it.name not in it.recipe.ingredients
            assert it.recipe.station is None or it.recipe.station in catalog.STATIONS, it.name
            assert it.found or it.recipe.always, it.name
        else:
            assert it.found, it.name
        assert it.emits or any(it.name in o.recipe.ingredients for o in catalog.ITEMS.values() if o.recipe), \
            f"{it.name} does nothing and goes into nothing"


def test_every_message_and_spot_is_used_and_every_biome_is_stocked():
    for m in catalog.MESSAGES:
        assert catalog.providers(m), m
    used = {s for it in catalog.ITEMS.values() for s in it.found}
    assert used == set(catalog.SPOTS)
    for biome in catalog.BIOMES:
        assert len(catalog.found_in(biome)) >= 25, biome
        assert len(catalog.spots_of(biome)) >= 6, biome
    # the user's example: a rope lies in a boat on a lake, in a shed in a village
    assert [s.name for s in catalog.places("rope", "lake")] == ["boat"]
    assert "shed" in [s.name for s in catalog.places("rope", "village")]


def test_every_word_has_a_ukrainian_form():
    words = [w for it in catalog.ITEMS.values() for w in it.uk]
    words += [w for s in catalog.SPOTS.values() for w in (s.uk, s.uk_where)]
    for it in catalog.ITEMS.values():
        assert len(it.uk) == 3, it.name
    for w in words:
        assert w and not re.search(r"[A-Za-z|]", w), w
    names = [it.uk[0] for it in catalog.ITEMS.values()]
    assert len(set(names)) == len(names)
