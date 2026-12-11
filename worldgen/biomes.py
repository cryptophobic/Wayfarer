"""Biome per region, and names people can say out loud."""
from collections import deque

BIOME_WEIGHTS = {"meadow": 3, "forest": 3, "hills": 2, "lake": 1.5, "swamp": 1, "ruins": 0.5}

NAME_PARTS = {
    "meadow": (["Sunny", "Windy", "Golden", "Clover", "Quiet", "Poppy", "Long"],
               ["Meadow", "Fields", "Pasture", "Green", "Lea"]),
    "forest": (["Whispering", "Dark", "Old", "Mossy", "Tangled", "Elder", "Owl"],
               ["Woods", "Forest", "Thicket", "Grove", "Wood"]),
    "swamp": (["Reedy", "Misty", "Sour", "Croaking", "Grey"],
              ["Marsh", "Bog", "Fen", "Mire"]),
    "lake": (["Glass", "Mirror", "Silver", "Still", "Cold", "Heron"],
             ["Lake", "Mere", "Pond", "Water"]),
    "hills": (["Windy", "Stony", "Red", "Grey", "Lonely", "Goat"],
              ["Hills", "Downs", "Knolls", "Crags", "Heights"]),
    "ruins": (["Old", "Fallen", "Forgotten", "Broken", "Silent"],
              ["Ruins", "Keep", "Walls", "Abbey"]),
    "village": (["Millbrook", "Ashford", "Thornby", "Elmwick", "Oakhollow"], ["Village"]),
    "tower": (["Star", "Moon", "Sunken", "Crooked"], ["Tower"]),
}


def assign_biomes(world, rng):
    """Start is a village, finish is the tower; others random, unlike their neighbours."""
    n = len(world.regions)
    biomes = [None] * n
    biomes[world.start], biomes[world.finish] = "village", "tower"
    adj = world.adjacency(("tree", "shortcut", "closed"))
    order, seen = [], {world.start}
    q = deque([world.start])
    while q:
        r = q.popleft()
        order.append(r)
        for m, _ in adj[r]:
            if m not in seen:
                seen.add(m)
                q.append(m)
    kinds, weights = list(BIOME_WEIGHTS), list(BIOME_WEIGHTS.values())
    for r in order:
        if biomes[r]:
            continue
        near = {biomes[m] for m, _ in adj[r]}
        for _ in range(6):
            pick = rng.choices(kinds, weights)[0]
            if pick not in near:
                break
        biomes[r] = pick
    world.biomes = biomes


# around a fat world's village: fields, woods for the pigs and firewood, water
VILLAGE_NEIGHBOURS = ["meadow", "forest", "lake", "meadow"]


def assign_biomes_fat(world, rng):
    """As assign_biomes, but swamp and ruins only in the small regions (the ruins next to the
    tower, the swamp the small one farthest from it), and the village's neighbours given to
    farmland, woods and water first."""
    n = len(world.regions)
    biomes = [None] * n
    biomes[world.start], biomes[world.finish] = "village", "tower"
    hops = world.hops_from(world.finish)
    small = sorted((r for r in world.small if r != world.finish), key=lambda r: (hops[r], r))
    if small:
        biomes[small[0]] = "ruins"
    if len(small) > 1:
        biomes[small[-1]] = "swamp"
    adj = world.adjacency(("tree", "shortcut", "closed"))
    wanted = iter(VILLAGE_NEIGHBOURS)
    for m in sorted({m for m, _ in adj[world.start]}):
        if biomes[m] is None and m not in world.small:
            biomes[m] = next(wanted, None)
    order, seen = [], {world.start}
    q = deque([world.start])
    while q:
        r = q.popleft()
        order.append(r)
        for m, _ in adj[r]:
            if m not in seen:
                seen.add(m)
                q.append(m)
    for r in order:
        if biomes[r]:
            continue
        allowed = {k: v * (0.5 if k == "lake" else 1) for k, v in BIOME_WEIGHTS.items()   # a big lake is a lot of water
                   if r in world.small and k != "ruins" or k not in ("swamp", "ruins")}
        kinds, weights = list(allowed), list(allowed.values())
        near = {biomes[m] for m, _ in adj[r]}
        for _ in range(6):
            pick = rng.choices(kinds, weights)[0]
            if pick not in near:
                break
        biomes[r] = pick
    world.biomes = biomes


def name_regions(world, rng):
    """English names, plus the (biome, adjective index, noun index) they came from,
    so the game can build the same name in another language (game/text.py)."""
    used, names, parts = set(), [], []
    for b in world.biomes:
        adjs, nouns = NAME_PARTS[b]
        for _ in range(30):
            adj, noun = rng.choice(adjs), rng.choice(nouns)
            name = f"{adj} {noun}"
            if name not in used:
                break
        used.add(name)
        names.append(name)
        parts.append((b, adjs.index(adj), nouns.index(noun)))
    world.names, world.name_parts = names, parts
