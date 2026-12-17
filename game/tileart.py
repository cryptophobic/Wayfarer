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
