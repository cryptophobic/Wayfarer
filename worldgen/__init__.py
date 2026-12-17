"""World generation pipeline:

  regions (two conquerors) -> region graph (tree + shortcuts) -> start/finish
  -> biomes -> puzzles placed backward from the finish -> names, hint texts
  -> checker -> tile map (terrain.py) -> find-spots (spots.py, its own random stream).
  Same seed, same world.
"""
import random

from .biomes import assign_biomes, assign_biomes_fat, name_regions
from .graph import connect, find_edges, pick_start_finish, pick_start_finish_fat, split_oakwood
from .puzzle import PuzzleBuilder, fact_text
from .regions import WALL, Partitioner
from .spots import place_spots
from .terrain import build_terrain
from .verify import solve
from .world import World

__all__ = ["generate", "solve", "World", "WALL"]


# A fat world's regions: four times the usual size (as many regions on a map four times as
# big), and two of them cut again into usual-sized ones for the tower, ruins and swamp.
FAT_LEAF = (900, 2100)
FAT_SMALL = 2


def generate(seed, width=90, height=66, fat=False):
    """fat: big regions (so a world four times the area has about as many as the usual one),
    the tower, ruins and swamp kept to the usual size, and the village left empty for its
    layout to be made by hand (only its roads, see terrain.py), with farmland, woods and water
    next to it. fat=False builds exactly the worlds it always did."""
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
            assign_biomes_fat(world, rng)
            if not split_oakwood(world, rng):   # the oak wood at the village gate: a region of its own
                continue
        else:
            pick_start_finish(world, rng)
            assign_biomes(world, rng)
        builder = PuzzleBuilder(world, rng)
        builder.build(n_main=rng.randint(3, 5))
        builder.place_hints(solve(world, shortcuts=False).region_round)
        _orient_shortcuts(world)
        name_regions(world, random.Random(f"names {seed}") if fat else rng)   # (a fat world: see below)
        if solve(world).solvable:
            # a fat world's ground and names draw from streams of their own, so a change to the
            # doors or the puzzles leaves the woods, the waters and what they are called as they were
            build_terrain(world, random.Random(f"terrain {seed}") if fat else rng)
            place_spots(world)
            for npc in world.npcs:   # after the spots: a hint names where an item lies
                for fact in npc.facts:
                    fact.text = fact_text(world, fact)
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
