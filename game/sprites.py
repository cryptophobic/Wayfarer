"""Sprites drawn in code: the player, people, item icons, obstacles (2x2 tiles, they fill a door)."""
import pygame

from .tileart import TILE

K = (0, 0, 0)
SKIN, HAIR = (248, 200, 160), (120, 64, 16)
GREEN, GREEN_D = (0, 168, 0), (0, 96, 0)
WOOD, WOOD_D, METAL, METAL_D = (184, 120, 56), (120, 72, 24), (200, 200, 216), (120, 120, 136)
FIRE, FIRE_L = (232, 72, 0), (248, 200, 0)
STONE, STONE_D = (140, 140, 140), (88, 88, 88)
NPC_COLORS = [(216, 40, 0), (0, 88, 248), (248, 120, 248), (172, 124, 0), (104, 68, 252), (0, 168, 168)]


def _surf(w=TILE, h=TILE):
    return pygame.Surface((w, h), pygame.SRCALPHA)


def person(tunic, facing=(0, 1), hat=None):
    s = _surf()
    s.fill(tunic, (4, 7, 8, 7))                  # body
    s.fill(SKIN, (5, 1, 6, 6))                   # head
    s.fill(HAIR if hat is None else hat, (4, 0, 8, 3))
    fx, fy = facing
    if fy >= 0 and fx == 0:                      # face the viewer: eyes
        s.fill(K, (6, 3, 1, 2))
        s.fill(K, (9, 3, 1, 2))
    elif fx:                                     # side view: one eye
        s.fill(K, (8 + 2 * fx, 3, 1, 2))
    else:                                        # back of the head
        s.fill(HAIR if hat is None else hat, (5, 1, 6, 4))
    s.fill(K, (5, 14, 2, 2))                     # feet
    s.fill(K, (9, 14, 2, 2))
    return s


def player_frames():
    hat = (0, 120, 0)
    return {d: person(GREEN, d, hat) for d in ((0, 1), (0, -1), (1, 0), (-1, 0))}


def npc_sprite(npc):
    return person(NPC_COLORS[sum(map(ord, npc.kind)) % len(NPC_COLORS)])   # not hash(): it's salted per run


# --- items ---------------------------------------------------------------------
def item_icon(name):
    s = _surf()
    if name == "axe":
        pygame.draw.line(s, WOOD_D, (4, 14), (11, 3), 2)
        pygame.draw.polygon(s, METAL, [(9, 1), (15, 3), (13, 8)])
    elif name == "sword":
        pygame.draw.line(s, METAL, (4, 12), (13, 3), 2)
        pygame.draw.line(s, WOOD_D, (3, 9), (7, 13), 2)
    elif name in ("torch", "stick"):
        pygame.draw.line(s, WOOD_D, (8, 15), (8, 5), 3)
        if name == "torch":
            pygame.draw.circle(s, FIRE, (8, 4), 4)
            pygame.draw.circle(s, FIRE_L, (8, 5), 2)
    elif name == "lantern":
        s.fill(METAL_D, (4, 4, 8, 11))
        s.fill(FIRE_L, (6, 6, 4, 7))
        pygame.draw.arc(s, METAL_D, (5, 0, 6, 8), 0, 3.14, 1)
    elif name in ("bucket", "bucket of water"):
        pygame.draw.polygon(s, METAL_D, [(2, 5), (14, 5), (12, 15), (4, 15)])
        if name == "bucket of water":
            s.fill((56, 120, 232), (3, 5, 10, 3))
        pygame.draw.arc(s, METAL_D, (3, 0, 10, 10), 0, 3.14, 1)
    elif name in ("bread", "flour"):
        if name == "bread":
            pygame.draw.ellipse(s, (200, 128, 40), (1, 5, 14, 9))
            pygame.draw.line(s, (240, 200, 120), (5, 7), (7, 11))
            pygame.draw.line(s, (240, 200, 120), (9, 7), (11, 11))
        else:
            pygame.draw.ellipse(s, (240, 232, 216), (2, 3, 12, 12))
            s.fill(WOOD_D, (6, 2, 4, 2))
    elif name == "apple":
        pygame.draw.circle(s, (216, 40, 0), (8, 9), 6)
        s.fill(GREEN, (8, 1, 3, 3))
    elif name == "shovel":
        pygame.draw.line(s, WOOD_D, (8, 0), (8, 9), 2)
        pygame.draw.polygon(s, METAL, [(4, 9), (12, 9), (8, 15)])
    elif name == "rope":
        pygame.draw.circle(s, WOOD, (8, 8), 6, 2)
        pygame.draw.circle(s, WOOD, (8, 8), 3, 1)
    elif name == "flute":
        pygame.draw.line(s, WOOD, (2, 13), (14, 3), 3)
        for x, y in ((6, 10), (9, 7), (12, 5)):
            s.fill(K, (x, y, 1, 1))
    elif name == "purse of gold":
        pygame.draw.circle(s, WOOD, (8, 10), 6)
        s.fill((248, 216, 0), (6, 8, 4, 4))
        s.fill(WOOD_D, (6, 2, 4, 3))
    elif name == "rag":
        pygame.draw.polygon(s, (216, 208, 184), [(2, 4), (14, 2), (12, 14), (3, 12)])
    elif name.startswith("key"):
        pygame.draw.circle(s, (248, 216, 0), (5, 8), 4, 2)
        pygame.draw.line(s, (248, 216, 0), (8, 8), (15, 8), 2)
        s.fill((248, 216, 0), (12, 9, 2, 3))
    else:
        pygame.draw.polygon(s, (248, 184, 0), [(8, 1), (15, 8), (8, 15), (1, 8)])
    return s


def spot_icon(searched=False):
    """A find-spot (a boat, a shed, a hollow tree...): one sign for all of them, a little
    chest with a question mark; opened and empty once searched."""
    s = _surf()
    s.fill(WOOD_D, (2, 6, 12, 9))
    s.fill(WOOD, (3, 7, 10, 7))
    if searched:
        s.fill(K, (4, 7, 8, 3))                           # the open lid shows it empty
        s.fill(WOOD_D, (2, 2, 12, 3))
    else:
        s.fill(WOOD_D, (2, 4, 12, 3))
        s.fill((248, 216, 0), (7, 8, 2, 2))               # a clasp
        pygame.draw.line(s, (248, 248, 248), (12, 0), (14, 2), 1)   # a glint: worth a look
    return s


# --- obstacles (32x32: they fill a 2x2 door) ---------------------------------------
def obstacle_sprite(name):
    S = 2 * TILE
    s = _surf(S, S)
    if name == "fallen tree":
        pygame.draw.rect(s, WOOD_D, (0, 10, S, 14), border_radius=6)
        pygame.draw.rect(s, WOOD, (0, 12, S, 8), border_radius=4)
        pygame.draw.circle(s, (232, 200, 140), (S - 6, 17), 5)
        pygame.draw.circle(s, GREEN_D, (6, 8), 6)
    elif name == "bramble thicket":
        for x, y in ((8, 9), (22, 8), (6, 22), (16, 16), (25, 23)):
            pygame.draw.circle(s, (64, 96, 32), (x, y), 8)
        for x, y in ((5, 5), (20, 12), (12, 24), (27, 20), (15, 4)):
            pygame.draw.line(s, (120, 40, 80), (x, y), (x + 4, y + 3), 2)
    elif name == "giant cobweb":
        c = (S // 2, S // 2)
        for a in range(0, 360, 45):
            v = pygame.Vector2(16, 0).rotate(a)
            pygame.draw.line(s, (232, 232, 232), c, (c[0] + v.x, c[1] + v.y))
        for r in (5, 10, 15):
            pygame.draw.circle(s, (232, 232, 232), c, r, 1)
    elif name == "dark tunnel":
        s.fill(STONE_D)
        pygame.draw.ellipse(s, K, (3, 4, S - 6, S))
    elif name == "roaring bonfire":
        s.fill(WOOD_D, (4, 24, 24, 6))
        pygame.draw.polygon(s, FIRE, [(4, 26), (10, 6), (16, 14), (21, 2), (28, 26)])
        pygame.draw.polygon(s, FIRE_L, [(10, 26), (14, 14), (18, 18), (22, 26)])
    elif name == "hungry troll":
        pygame.draw.ellipse(s, (96, 136, 64), (4, 8, 24, 24))
        pygame.draw.circle(s, (120, 168, 80), (16, 9), 8)
        s.fill(K, (12, 7, 2, 2))
        s.fill(K, (18, 7, 2, 2))
        s.fill((152, 40, 40), (13, 12, 6, 2))
    elif name == "rockfall":
        for x, y, r in ((9, 22, 9), (23, 21, 8), (16, 10, 8), (5, 9, 5), (27, 8, 5)):
            pygame.draw.circle(s, STONE_D, (x, y), r)
            pygame.draw.circle(s, STONE, (x - 1, y - 1), r - 2)
    elif name == "sheer cliff":
        s.fill((136, 96, 48))
        for y in range(4, S, 8):
            pygame.draw.line(s, (88, 56, 24), (0, y), (S, y + 2), 2)
    elif name == "sleeping giant":
        pygame.draw.ellipse(s, (88, 72, 168), (0, 10, S, 20))
        pygame.draw.circle(s, SKIN, (7, 14), 7)
        s.fill(K, (4, 13, 4, 1))
        for x, y in ((18, 2), (23, 0), (28, 2)):
            pygame.draw.line(s, (252, 252, 252), (x, y), (x + 3, y))
    elif name == "greedy guard":
        guard = person((136, 136, 160), hat=METAL_D)
        s.blit(pygame.transform.scale(guard, (S, S)), (0, 0))
        pygame.draw.line(s, METAL, (29, 2), (29, 30), 2)
    elif name == "locked gate":
        for x in range(2, S, 6):
            s.fill(METAL_D, (x, 0, 3, S))
        s.fill(METAL_D, (0, 4, S, 3))
        s.fill((248, 216, 0), (12, 14, 8, 8))
        s.fill(K, (15, 17, 2, 3))
    elif name == "barred gate":                 # a shortcut, opened only from one side
        s.fill(WOOD, (0, 0, S, S))
        for x in range(0, S, 8):
            pygame.draw.line(s, WOOD_D, (x, 0), (x, S))
        s.fill(WOOD_D, (0, 13, S, 6))
    else:
        s.fill((255, 0, 255))
    return s
