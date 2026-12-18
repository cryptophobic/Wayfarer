"""Minimal NES-style tiles, drawn in code (no image files). One tile per material, no layers."""
import random

import pygame

from worldgen.terrain import MATERIALS

TILE = 16

GRASS, GRASS_D = (128, 208, 16), (88, 168, 0)
DIRT, DIRT_D = (228, 180, 112), (200, 148, 84)
SAND, SAND_D = (248, 224, 160), (228, 196, 128)
WATER, WATER_L = (56, 120, 232), (120, 176, 248)
STONE, STONE_D, STONE_L = (140, 140, 140), (88, 88, 88), (188, 188, 188)
TREE, TREE_D, TRUNK = (0, 136, 0), (0, 80, 0), (136, 72, 24)
MUD, MUD_D = (120, 112, 56), (88, 80, 40)
WOOD, WOOD_D = (184, 120, 56), (120, 72, 24)
BLACK, RED, ROOF = (0, 0, 0), (200, 48, 32), (176, 56, 40)
CAVE, CAVE_D, CAVE_L = (104, 92, 88), (52, 46, 56), (128, 116, 108)
ASH, GRAVEL = (112, 108, 104), (156, 148, 136)
# ground that is a colour and flecks of one or two others
GROUND = {
    "tall grass": ((104, 184, 16), [(64, 136, 0), (160, 216, 64)]),
    "dry grass": ((196, 188, 96), [(164, 152, 64), (220, 212, 136)]),
    "barren": ((168, 148, 116), [(132, 112, 84), (192, 176, 148)]),
    "peat": ((76, 60, 44), [(48, 36, 28), (104, 84, 56)]),
    "ash": (ASH, [(72, 68, 68), (148, 144, 140)]),
    "gravel": (GRAVEL, [(116, 108, 100), (188, 180, 168)]),
    "scree": ((132, 128, 120), [(92, 88, 84), (168, 164, 156)]),
    "heather": ((132, 152, 72), [(168, 88, 176), (124, 64, 140)]),
    "fern": ((72, 168, 40), [(24, 112, 24), (112, 200, 72)]),
    "moss": ((96, 148, 72), [(64, 112, 48), (136, 180, 96)]),
    "field": ((216, 184, 72), [(180, 144, 48)]),
    "hayfield": ((188, 196, 88), [(152, 160, 56)]),
    "garden": ((120, 88, 48), [(72, 152, 40)]),
}


def _speckle(s, color, n, seed, size=1):
    rng = random.Random(seed)
    for _ in range(n):
        s.fill(color, (rng.randrange(TILE - size + 1), rng.randrange(TILE - size + 1), size, size))


def _draw(name):
    s = pygame.Surface((TILE, TILE))
    T = TILE
    if name == "grass":
        s.fill(GRASS)
        _speckle(s, GRASS_D, 6, 1)
    elif name == "flowers":
        s.fill(GRASS)
        _speckle(s, GRASS_D, 4, 2)
        for x, y, c in ((3, 4, (248, 248, 248)), (10, 9, (248, 216, 0)), (5, 12, (248, 120, 160))):
            s.fill(c, (x, y, 2, 2))
    elif name in ("dirt", "door"):
        s.fill(DIRT)
        _speckle(s, DIRT_D, 5, 3)
    elif name == "sand":
        s.fill(SAND)
        _speckle(s, SAND_D, 5, 4)
    elif name == "floor":
        s.fill(STONE)
        pygame.draw.line(s, STONE_D, (0, T // 2), (T, T // 2))
        pygame.draw.line(s, STONE_D, (T // 2, 0), (T // 2, T // 2))
        pygame.draw.line(s, STONE_D, (2, T // 2), (2, T))
        pygame.draw.line(s, STONE_D, (0, 0), (T, 0))
    elif name == "boards":
        s.fill(WOOD)
        for y in (0, 5, 10):
            pygame.draw.line(s, WOOD_D, (0, y), (T, y))
    elif name == "mud":
        s.fill(MUD)
        _speckle(s, MUD_D, 7, 5, 2)
    elif name == "reeds":
        s.fill(MUD)
        for x in (2, 6, 10, 13):
            pygame.draw.line(s, (96, 160, 32), (x, T - 1), (x + 1, 4 + x % 5))
    elif name == "water":
        s.fill(WATER)
        for y, x in ((4, 2), (11, 8)):
            pygame.draw.line(s, WATER_L, (x, y), (x + 5, y))
    elif name in ("tree", "pine", "dead tree", "oak"):
        s.fill(GRASS if name != "dead tree" else MUD)
        s.fill(TRUNK, (6, 11, 4, 5))
        if name == "oak":   # broader and darker than a common tree
            pygame.draw.circle(s, TREE_D, (8, 7), 8)
            pygame.draw.circle(s, (24, 112, 0), (6, 6), 4)
            pygame.draw.circle(s, (24, 112, 0), (11, 7), 4)
        elif name == "tree":
            pygame.draw.circle(s, TREE_D, (8, 7), 7)
            pygame.draw.circle(s, TREE, (7, 6), 5)
        elif name == "pine":
            pygame.draw.polygon(s, TREE_D, [(8, 0), (15, 12), (1, 12)])
            pygame.draw.polygon(s, TREE, [(8, 2), (12, 9), (4, 9)])
        else:
            pygame.draw.line(s, (72, 56, 32), (8, 12), (8, 2), 2)
            pygame.draw.line(s, (72, 56, 32), (8, 6), (3, 2), 2)
            pygame.draw.line(s, (72, 56, 32), (8, 5), (13, 3), 2)
    elif name == "bush":
        s.fill(GRASS)
        pygame.draw.circle(s, TREE_D, (8, 9), 7)
        pygame.draw.circle(s, TREE, (6, 7), 3)
        pygame.draw.circle(s, TREE, (11, 9), 3)
    elif name in ("rock", "rubble"):
        s.fill(GRASS if name == "rock" else STONE)
        if name == "rock":
            pygame.draw.ellipse(s, STONE_D, (1, 3, 14, 12))
            pygame.draw.ellipse(s, STONE, (2, 3, 11, 9))
            s.fill(STONE_L, (4, 5, 3, 2))
        else:
            for x, y in ((2, 3), (8, 8), (4, 10)):
                s.fill(STONE_D, (x, y, 5, 4))
                s.fill(STONE_L, (x, y, 4, 2))
    elif name in ("stone wall", "tower"):
        base = STONE if name == "stone wall" else (120, 104, 168)
        dark = STONE_D if name == "stone wall" else (72, 56, 120)
        s.fill(base)
        for y in range(0, T, 4):
            pygame.draw.line(s, dark, (0, y), (T, y))
            off = 0 if y % 8 else 4
            for x in range(off, T, 8):
                pygame.draw.line(s, dark, (x, y), (x, y + 3))
    elif name == "tower door":
        s.fill((120, 104, 168))
        s.fill(BLACK, (3, 2, 10, 14))
        pygame.draw.circle(s, BLACK, (8, 4), 5)
    elif name == "fence":
        s.fill(GRASS)
        for x in (2, 12):
            s.fill(WOOD_D, (x, 3, 3, 12))
        s.fill(WOOD, (0, 6, T, 2))
        s.fill(WOOD, (0, 11, T, 2))
    elif name == "house":
        s.fill(ROOF)
        for y in range(0, T, 4):
            pygame.draw.line(s, (120, 32, 24), (0, y), (T, y))
    elif name == "cave floor":
        s.fill(CAVE)
        _speckle(s, CAVE_D, 6, 7)
        _speckle(s, CAVE_L, 3, 8)
    elif name in ("cave wall", "cave mouth", "ladder"):
        s.fill(CAVE_D)
        _speckle(s, (30, 26, 34), 8, 9, 2)
        _speckle(s, (74, 66, 78), 4, 10, 2)
        if name == "cave mouth":                       # a black arch in the rock
            s.fill(BLACK, (3, 5, 10, 11))
            pygame.draw.circle(s, BLACK, (8, 6), 5)
            pygame.draw.arc(s, STONE_L, (2, 0, 12, 12), 0, 3.15, 1)
        elif name == "ladder":                          # the way back up
            for x in (4, 11):
                s.fill(WOOD, (x, 0, 2, T))
            for y in (2, 6, 10, 14):
                s.fill(WOOD_D, (4, y, 9, 1))
    elif name == "hatch":                               # a trapdoor under the leaves
        s.fill(GRASS)
        s.fill(WOOD_D, (2, 3, 12, 11))
        s.fill(WOOD, (3, 4, 10, 9))
        for x in (6, 9):
            pygame.draw.line(s, WOOD_D, (x, 4), (x, 12))
        s.fill(STONE_D, (11, 8, 2, 2))
        for x, y in ((1, 2), (11, 1), (0, 11), (12, 12)):
            pygame.draw.circle(s, TREE_D, (x + 1, y + 1), 3)
    elif name in GROUND:                                # the lands' ground: a colour and its flecks
        base, flecks = GROUND[name]
        s.fill(base)
        for i, c in enumerate(flecks):
            _speckle(s, c, 7, 20 + i + len(name), 1 + (name in ("gravel", "scree") and i == 0))
        if name in ("tall grass", "fern", "heather"):   # blades
            for x in (1, 5, 9, 13):
                pygame.draw.line(s, flecks[0], (x, T - 2 - x % 3), (x + 1, 5 + x % 4))
        elif name in ("field", "hayfield", "garden"):   # furrows
            for y in (2, 6, 10, 14):
                s.fill(flecks[0], (0, y, T, 1))
    elif name in ("fruit tree", "burnt tree", "stump"):
        s.fill({"fruit tree": GRASS, "burnt tree": ASH, "stump": MUD}[name])
        if name == "fruit tree":
            s.fill(TRUNK, (7, 10, 2, 6))
            pygame.draw.circle(s, (56, 160, 24), (8, 7), 6)
            for x, y in ((5, 5), (10, 6), (7, 9), (11, 9)):
                s.fill(RED, (x, y, 2, 2))
        elif name == "burnt tree":
            pygame.draw.line(s, BLACK, (8, 15), (8, 2), 3)
            pygame.draw.line(s, BLACK, (8, 7), (3, 3), 2)
            pygame.draw.line(s, BLACK, (8, 6), (13, 2), 2)
        else:
            pygame.draw.ellipse(s, WOOD_D, (4, 7, 8, 7))
            pygame.draw.ellipse(s, WOOD, (5, 7, 6, 4))
    elif name in ("cliff", "cut stone", "dungeon wall", "standing stone", "grave"):
        if name == "cliff":
            s.fill((96, 88, 92))
            for y in (0, 5, 10):
                pygame.draw.line(s, (60, 54, 60), (0, y + 4), (T, y), 1)
                pygame.draw.line(s, (132, 124, 124), (0, y + 2), (T, y - 2), 1)
        elif name == "cut stone":
            s.fill(GRAVEL)
            s.fill((168, 164, 156), (1, 2, 14, 12))
            pygame.draw.rect(s, (100, 96, 92), (1, 2, 14, 12), 1)
            pygame.draw.line(s, (100, 96, 92), (8, 2), (8, 13))
        elif name == "dungeon wall":
            s.fill((84, 80, 96))
            for y in (0, 5, 10):
                s.fill((48, 44, 60), (0, y + 4, T, 1))
                for x in ((0, 8) if y != 5 else (4, 12)):
                    s.fill((48, 44, 60), (x, y, 1, 4))
        elif name == "standing stone":
            s.fill(GRASS)
            pygame.draw.polygon(s, STONE_D, [(5, 15), (4, 4), (8, 0), (12, 4), (11, 15)])
            pygame.draw.polygon(s, STONE, [(6, 14), (6, 5), (8, 2), (9, 5), (9, 14)])
        else:
            s.fill((132, 148, 80))
            pygame.draw.ellipse(s, DIRT_D, (2, 8, 12, 7))
            s.fill(WOOD_D, (7, 1, 2, 9))
            s.fill(WOOD_D, (4, 3, 8, 2))
    elif name in ("palisade", "tent", "wreck", "spring", "haystack", "well", "prop"):
        if name == "palisade":
            s.fill(DIRT)
            for x in (0, 4, 8, 12):
                s.fill(WOOD, (x, 2, 3, 14))
                s.fill(WOOD_D, (x + 2, 2, 1, 14))
                pygame.draw.polygon(s, WOOD, [(x, 2), (x + 1, 0), (x + 3, 2)])
        elif name == "tent":
            s.fill(DIRT)
            pygame.draw.polygon(s, (216, 208, 176), [(8, 1), (15, 14), (1, 14)])
            pygame.draw.polygon(s, (120, 104, 72), [(8, 6), (10, 14), (6, 14)])
        elif name == "wreck":
            s.fill((132, 148, 80))
            pygame.draw.circle(s, WOOD_D, (5, 10), 4, 1)
            pygame.draw.line(s, WOOD_D, (3, 4), (14, 12), 2)
            pygame.draw.line(s, WOOD, (9, 3), (13, 8), 2)
        elif name == "spring":
            s.fill(GRASS)
            pygame.draw.circle(s, STONE_D, (8, 8), 7)
            pygame.draw.circle(s, WATER, (8, 8), 5)
            pygame.draw.circle(s, WATER_L, (7, 7), 2)
        elif name == "haystack":
            s.fill(GRASS)
            pygame.draw.ellipse(s, (200, 168, 56), (1, 3, 14, 13))
            pygame.draw.ellipse(s, (232, 204, 96), (3, 3, 9, 7))
        elif name == "well":
            s.fill(DIRT)
            pygame.draw.circle(s, STONE_D, (8, 8), 6)
            pygame.draw.circle(s, WATER, (8, 8), 3)
        else:
            s.fill(DIRT)
            s.fill(WOOD_D, (3, 4, 10, 9))
            s.fill(WOOD, (4, 5, 8, 3))
    elif name in ("barn", "byre", "shed", "smithy"):
        s.fill({"barn": (152, 72, 40), "byre": (136, 104, 64), "shed": (160, 124, 72), "smithy": (88, 84, 92)}[name])
        for y in (3, 8, 13):
            s.fill(BLACK, (0, y, T, 1))
    elif name in ("dungeon floor", "cellar door", "stairs down", "mine entrance"):
        if name == "dungeon floor":
            s.fill((124, 120, 128))
            pygame.draw.rect(s, (100, 96, 108), (0, 0, T, T), 1)
        elif name == "cellar door":
            s.fill(ROOF)
            s.fill(WOOD_D, (2, 4, 12, 12))
            s.fill(WOOD, (3, 5, 10, 10))
            pygame.draw.line(s, WOOD_D, (8, 5), (8, 14))
            s.fill(STONE_D, (6, 9, 1, 2))
            s.fill(STONE_D, (9, 9, 1, 2))
        elif name == "stairs down":
            s.fill(STONE)
            for i in range(4):
                s.fill((112 - i * 26, 112 - i * 26, 116 - i * 26), (2 + i, 2 + i * 3, 12 - i * 2, 14 - i * 3))
        else:
            s.fill((96, 88, 92))
            s.fill(BLACK, (3, 5, 10, 11))
            s.fill(WOOD, (2, 3, 12, 2))
            s.fill(WOOD, (2, 3, 2, 13))
            s.fill(WOOD, (12, 3, 2, 13))
    else:
        s.fill((255, 0, 255))
    return s


def make_tiles():
    return [_draw(m.name) for m in MATERIALS]


def render_map(world, tiles=None, scale=TILE):
    """The whole tile map as one surface (2880x2112 px at 16 px per tile)."""
    tiles = tiles or make_tiles()
    if scale != TILE:
        tiles = [pygame.transform.scale(t, (scale, scale)) for t in tiles]
    surf = pygame.Surface((world.tw * scale, world.th * scale))
    tw = world.tw
    for t, m in enumerate(world.tiles):
        surf.blit(tiles[m], (t % tw * scale, t // tw * scale))
    return surf
