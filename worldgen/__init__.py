"""World generation pipeline:

  regions (two conquerors) -> region graph (tree + shortcuts) -> start/finish
  -> biomes -> puzzles placed backward from the finish -> names, hint texts
  -> checker -> tile map (terrain.py) -> find-spots (spots.py, its own random stream).
  Same seed, same world.
"""
import random

from .biomes import assign_biomes, name_regions
from .graph import connect, find_edges, pick_start_finish
from .puzzle import PuzzleBuilder, fact_text
from .regions import WALL, Partitioner
from .spots import place_spots
from .terrain import build_terrain
from .verify import solve
from .world import World

__all__ = ["generate", "solve", "World", "WALL"]


def generate(seed, width=90, height=66):
    rng = random.Random(seed)
    for _ in range(20):
        owner, regions = Partitioner(width, height, rng).run()
        world = World(seed, width, height, owner, regions, find_edges(owner, width, height))
        if len(regions) < 6 or not connect(world, rng):
            continue
        pick_start_finish(world, rng)
        assign_biomes(world, rng)
        builder = PuzzleBuilder(world, rng)
        builder.build(n_main=rng.randint(3, 5))
        builder.place_hints(solve(world, shortcuts=False).region_round)
        _orient_shortcuts(world)
        name_regions(world, rng)
        if solve(world).solvable:
            build_terrain(world, rng)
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
