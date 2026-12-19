"""World generation pipeline:

  regions (two conquerors) -> region graph (tree + shortcuts) -> start/finish
  -> biomes -> puzzles placed backward from the finish -> names, hint texts
  -> checker -> tile map (terrain.py) -> find-spots (spots.py, its own random stream)
  -> dungeons, if asked for (dungeons.py, its own random stream).
  Same seed, same world.
"""
import random

from .biomes import assign_biomes, assign_biomes_fat, name_regions
from .dungeons import add_dungeons
from .lands import assign_land, name_land, settle_kinds
from .graph import connect, find_edges, pick_start_finish, pick_start_finish_fat, split_oakwood
from .puzzle import PuzzleBuilder, fact_text
from .regions import WALL, Partitioner
from .dressing import dress
from .places import spots_by_hand
from .spots import place_spots
from .terrain import build_terrain
from .verify import solve
from .world import World

__all__ = ["generate", "solve", "World", "WALL"]


# A fat world's regions: four times the usual size (as many regions on a map four times as
# big), and two of them cut again into usual-sized ones for the tower, ruins and swamp.
FAT_LEAF = (900, 2100)
FAT_SMALL = 2


def generate(seed, width=90, height=66, fat=False, dungeons=False, land=None):
    """fat: big regions (so a world four times the area has about as many as the usual one),
    the tower, ruins and swamp kept to the usual size, and the village left empty for its
    layout to be made by hand (only its roads, see terrain.py), with farmland, woods and water
    next to it. fat=False builds exactly the worlds it always did. dungeons: a cave and a
    smugglers' passage under the world (dungeons.py), in rows added below the map; the map
    itself stays as it is but for the few tiles that become the ways down. land: one of the six
    lands (lands.py): its own kinds of region, its names and its dungeons; None = the world of
    the eight biomes, as ever."""
    rng = random.Random(seed)
    for _ in range(20):
        if fat:
            part = Partitioner(width, height, rng, *FAT_LEAF, small=FAT_SMALL)
        else:
            part = Partitioner(width, height, rng)
        owner, regions = part.run()
        world = World(seed, width, height, owner, regions, find_edges(owner, width, height))
        world.fat, world.small = fat, part.small
        if len(regions) < 6 or not connect(world, rng):
            continue
        if fat:
            if len(world.small) < 3:
                continue
            pick_start_finish_fat(world, rng)
            if land:
                assign_land(world, rng, land)
            else:
                assign_biomes_fat(world, rng)
            if not split_oakwood(world, rng):   # the oak wood at the village gate: a region of its own
                continue
        else:
            pick_start_finish(world, rng)
            if land:
                assign_land(world, rng, land)
            else:
                assign_biomes(world, rng)
        builder = PuzzleBuilder(world, rng)
        builder.build(n_main=rng.randint(3, 5))
        builder.place_hints(solve(world, shortcuts=False).region_round)
        _orient_shortcuts(world)
        if land:
            settle_kinds(world)
            name_land(world, random.Random(f"names {seed}"))
        else:
            name_regions(world, random.Random(f"names {seed}") if fat else rng)   # (a fat world: see below)
        if solve(world).solvable:
            # a fat world's ground and names draw from streams of their own, so a change to the
            # doors or the puzzles leaves the woods, the waters and what they are called as they were
            build_terrain(world, random.Random(f"terrain {seed}") if fat else rng)
            place_spots(world)
            if fat and not land:
                spots_by_hand(world)
            dress(world)
            for npc in world.npcs:   # after the spots: a hint names where an item lies
                for fact in npc.facts:
                    fact.text = fact_text(world, fact)
            if dungeons:
                add_dungeons(world)
            return world
    raise RuntimeError(f"seed {seed}: could not build a solvable world")


def _orient_shortcuts(world):
    """A shortcut opens only from the side you reach later, so it can never skip a puzzle."""
    progress = solve(world, shortcuts=False).region_round
    hops = world.hops_from(world.start)
    for e in world.edges:
        if e.kind == "shortcut":
            key = lambda r: (progress.get(r, 99), hops[r])  # noqa: E731
            e.opens_from = max(e.a, e.b, key=key)
