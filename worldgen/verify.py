"""The checker: simulate an all-knowing player until nothing new happens.

Each round: walk everywhere you can, pick up everything you see, craft whatever
you can, clear every obstacle you now have a message for. Repeat. Tools are never
used up; a `spent` item goes with the obstacle it clears. Because an item fits
at most one obstacle in a world (tests/test_worldgen.py), there is never a choice
of where to spend it, so this simple fixpoint is exact: if it can't reach the
finish, no player can. If an item ever fits two, this must become a search over
game states.
"""
from collections import deque
from dataclasses import dataclass, field

from .rules import STATIONS


@dataclass
class Solution:
    solvable: bool
    rounds: int
    region_round: dict              # region -> round it was first reached
    events: list = field(default_factory=list)  # (round, kind, details...)
    have: set = field(default_factory=set)      # everything ever held, spent items too


def solve(world, shortcuts=True):
    types = world.item_types
    adj = world.adjacency(("tree", "shortcut", "stairs") if shortcuts else ("tree", "stairs"))
    have, spent, opened, events = set(), set(), set(), []
    reached = {world.start: 0}
    rnd = 0
    while True:
        # 1. walk
        q = deque(reached)
        while q:
            r = q.popleft()
            for n, e in adj[r]:
                if n in reached:
                    continue
                if e.kind == "shortcut":
                    ok = e.opens_from in reached
                else:
                    ok = e.obstacle is None or e.id in opened
                if ok:
                    reached[n] = rnd
                    q.append(n)
        # 2. pick up
        for name, (region, _) in world.items.items():
            if region in reached and name not in have:
                have.add(name)
                events.append((rnd, "get", name, region))
        # 3. craft
        crafted = True
        while crafted:
            crafted = False
            for name, recipe in world.crafted.items():
                if name in have or not all(i in have for i in recipe.ingredients):
                    continue
                if recipe.station and not any(world.biomes[r] in STATIONS[recipe.station] for r in reached):
                    continue
                have.add(name)
                events.append((rnd, "craft", name, recipe))
                crafted = True
        # 4. clear obstacles
        progress = False
        for e in world.edges:
            if e.obstacle and e.id not in opened and (e.a in reached or e.b in reached):
                used = sorted(h for h in have - spent if types[h].emits & e.obstacle.handles)
                if used:
                    opened.add(e.id)
                    if all(types[h].spent for h in used):      # a tool that fits saves the rest
                        spent.add(used[0])
                    events.append((rnd, "open", e.id, used))
                    progress = True
        if not progress:
            break
        rnd += 1
    return Solution(world.finish in reached, rnd, reached, events, have)
