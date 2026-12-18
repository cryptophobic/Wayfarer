"""The six lands of acts 1-3 (generate(seed, land=...)): which kinds of region a land is made of,
how each is painted and what it is called. The recipe is data: worldgen/data/lands.json (its
`_about` explains the notation); design: game_system/wayfarer_regions.md.

A kind is a variation of one of the eight base biomes. `world.biomes` keeps the base, which is
all the rules ask about (stations, obstacles, who lives where, find-spots, the fat world's
layouts); `world.kinds` says what the region really is (peat_bog, quarry...), and only the
painter (terrain.py) and the names read it. A world with no land has no kinds and is made
exactly as before.
"""
import json
from collections import deque
from pathlib import Path

from . import biomes as _biomes

DATA = json.loads((Path(__file__).parent / "data" / "lands.json").read_text(encoding="utf-8"))
KINDS, LANDS = DATA["kinds"], DATA["lands"]
VILLAGE_NEIGHBOURS = ["meadow", "forest", "lake", "meadow"]   # bases wanted next to the settlement


def base(kind):
    return KINDS[kind]["base"]


def name_key(land, kind):
    """The key of a land's kind in the name tables (biomes.NAME_PARTS and game/text.py)."""
    return f"{land}:{kind}"


def name_parts(land, kind):
    """(adjectives, nouns) a region of this kind is called by in this land; a settlement takes
    a village's proper names."""
    k = KINDS[kind]
    adjs = _biomes.NAME_PARTS["village"][0] if k.get("settlement") else LANDS[land]["adjectives"]
    return adjs, k["names"]


for _land in LANDS:
    for _kind in KINDS:
        _biomes.NAME_PARTS[name_key(_land, _kind)] = name_parts(_land, _kind)


def kind_for(land, biome):
    """The land's own kind of a base biome (the heaviest; the plain one if it has none)."""
    own = [(-w, k) for k, w in LANDS[land]["biomes"].items() if base(k) == biome and not KINDS[k].get("small")]
    return min(own)[1] if own else biome


def assign_land(world, rng, land):
    """Every region's kind, drawn from the land's own (and world.biomes: each kind's base). The
    settlement at the start, the tower at the finish; the kinds marked `small` go to a fat
    world's small regions, once each, away from the tower when they can; the settlement's
    neighbours are farmland, woods and water first, if the land has such; the rest by weight,
    no two neighbours alike when that can be helped."""
    L = LANDS[land]
    kinds = [None] * len(world.regions)
    kinds[world.start], kinds[world.finish] = L["start"], "tower"
    adj = world.adjacency(("tree", "shortcut", "closed"))
    hops = world.hops_from(world.finish)
    weights = dict(L["biomes"])
    rare = [k for k in weights if KINDS[k].get("small")]
    if world.small:
        near_tower = {m for m, _ in adj[world.finish]}
        free = sorted((r for r in world.small if kinds[r] is None), key=lambda r: (r in near_tower, hops[r], r))
        for r, k in zip(free, rare):
            kinds[r] = k
        for k in rare:
            del weights[k]
    else:                                       # no small regions: now and then among the others
        for k in rare:
            weights[k] = 0.5
    wanted = iter(VILLAGE_NEIGHBOURS)
    for m in sorted({m for m, _ in adj[world.start]}):
        if kinds[m] is None and m not in world.small:
            k = kind_for(land, next(wanted, ""))
            kinds[m] = k if k in weights else None
    order, seen, q = [], {world.start}, deque([world.start])
    while q:
        r = q.popleft()
        order.append(r)
        for m, _ in adj[r]:
            if m not in seen:
                seen.add(m)
                q.append(m)
    names = sorted(weights)
    for r in order:
        if kinds[r]:
            continue
        ws = [weights[k] * (0.5 if world.fat and base(k) == "lake" and r not in world.small else 1) for k in names]
        near = {kinds[m] for m, _ in adj[r]}
        for _ in range(6):
            pick = rng.choices(names, ws)[0]
            if pick not in near:
                break
        kinds[r] = pick
    world.land, world.kinds = land, kinds
    world.biomes = [base(k) for k in kinds]


def settle_kinds(world):
    """After the puzzles and the oak wood: a region whose biome was changed (a lake made for a
    recipe), or that is new (the wood behind the oaks), takes the land's kind of that biome."""
    if not world.land:
        return
    kinds = world.kinds + [None] * (len(world.regions) - len(world.kinds))
    for r, biome in enumerate(world.biomes):
        if kinds[r] is None or base(kinds[r]) != biome:
            kinds[r] = kind_for(world.land, biome)
    oak = _biomes.oakwood_region(world)
    if oak is not None:
        kinds[oak] = "oakwood"                  # terrain._oakwood paints it, whatever the land
    world.kinds = kinds


def name_land(world, rng):
    """Names: one of the land's adjectives and one of the kind's nouns, no name twice."""
    used, names, parts = set(), [], []
    for kind in world.kinds:
        adjs, nouns = name_parts(world.land, kind)
        combos = [(a, n) for a in range(len(adjs)) for n in range(len(nouns))]
        rng.shuffle(combos)
        a, n = next(((a, n) for a, n in combos if f"{adjs[a]} {nouns[n]}" not in used), combos[0])
        used.add(f"{adjs[a]} {nouns[n]}")
        names.append(f"{adjs[a]} {nouns[n]}")
        parts.append((name_key(world.land, kind), a, n))
    oak = _biomes.oakwood_region(world)
    if oak is not None:
        names[oak], parts[oak] = "Acorn Grove", ("oakwood", 0, 0)
    world.names, world.name_parts = names, parts
