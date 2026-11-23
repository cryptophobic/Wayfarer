"""Pixel icons for the battle units, 32x32, drawn in code like every other picture of the game.

Each icon is a list of strokes (row, first column, pixels): one letter per pixel from PALETTE,
'.' leaves what is under it. Strokes are drawn in order, so a shield or a sword goes over the
body. A dark outline is added around the whole figure afterwards (`OUTLINE`).

    icon("knight")            -> a 32x32 pygame Surface with alpha
    icon("knight", scale=2)   -> 64x64, nearest-neighbour (pixels stay square)
    .venv/bin/python -m game.icons sheet.png   # every icon side by side, x6
"""
import sys

import pygame

SIZE = 32
OUTLINE = (24, 20, 28)
PALETTE = {
    "s": (236, 182, 136), "S": (196, 134, 96),           # skin, its shade
    "e": (34, 26, 34),                                     # eyes, a wolf's nose
    "h": (72, 46, 32), "H": (118, 78, 50),                 # dark hair, stubble
    "a": (210, 168, 96), "A": (164, 122, 64),              # sandy hair, rope
    "m": (152, 158, 170), "M": (104, 108, 122),            # mail, grey cloth
    "l": (124, 84, 52), "L": (84, 54, 34),                 # leather, wood
    "x": (204, 210, 218), "w": (244, 244, 236),            # steel, a glint
    "y": (226, 184, 72),                                   # gold, brass
    "r": (178, 52, 50), "R": (112, 30, 34),                # red cloth
    "g": (78, 112, 64), "G": (46, 74, 42),                 # hood green
    "u": (138, 96, 62), "U": (96, 64, 42),                 # a monk's robe
    "b": (58, 70, 156), "B": (34, 40, 98),                 # a mage's robe
    "o": (250, 140, 40), "f": (255, 224, 96),              # flame
    "t": (116, 146, 92), "T": (76, 102, 62),               # troll
    "c": (146, 146, 156), "C": (92, 92, 106), "n": (198, 198, 204),   # wolf
}

ICONS = {
    # Гарт: short dark hair, stubble, mail, a round shield and a sword
    "knight": [
        (2, 12, "hhhhhhhh"), (3, 11, "hhhhhhhhhh"), (4, 10, "hhhhhhhhhhhh"), (5, 10, "hhhhhhhhhhhh"),
        (6, 10, "hhsssssssshh"), (7, 10, "hssHHssHHssh"), (8, 10, "sssessssesss"),
        (9, 10, "sssessssesss"), (10, 10, "ssssssSsssss"), (11, 10, "sHsHHSSHHsHs"),
        (12, 11, "HHHHHHHHHH"), (13, 13, "ssssss"),
        (14, 9, "mmmmmmmmmmmmmm"), (15, 8, "mmmmmmmmmmmmmmmm"),
        *[(r, 7, "MmmmmmmMmmMmmmmmmM") for r in range(16, 22)],
        (22, 7, "ss.mmmmmmmmmmmm.ss"), (23, 10, "LLLLLyyLLLLL"), (24, 10, "mmmmmmmmmmmm"),
        *[(r, 10, "lllll..lllll") for r in range(25, 28)], (28, 10, "LLLLL..LLLLL"),
        (29, 9, "LLLLLL..LLLLLL"),
        # the shield
        (15, 4, "xxxxx"), (16, 3, "xlllllx"), (17, 2, "xlllLlllx"), (18, 2, "xlllLlllx"),
        (19, 2, "xllxxxllx"), (20, 2, "xLLxwxLLx"), (21, 2, "xllxxxllx"), (22, 2, "xlllLlllx"),
        (23, 2, "xlllLlllx"), (24, 3, "xlllllx"), (25, 4, "xxxxx"),
        # the sword
        *[(r, 25, "wx") for r in range(7, 20)], (20, 23, "yyyyyy"), (21, 25, "LL"), (22, 25, "LL"),
        (23, 25, "yy"),
    ],
    # Рен: a green hood, a red scarf over the mouth, a sly squint, a dagger
    "rogue": [
        (2, 12, "GGGGGGGG"), (3, 11, "GggggggggG"), (4, 10, "GggggggggggG"),
        (5, 9, "GggggggggggggG"), (6, 9, "GgghhhhhhhhggG"), (7, 9, "GgHssssssssHgG"),
        (8, 9, "GgsssssssssSgG"), (9, 9, "GgseessseeSsgG"), (10, 9, "GgssssSSssssgG"),
        (11, 9, "GgrrrrrrrrrrgG"), (12, 10, "GRrrrrrrrrRG"), (13, 11, "RrrrrrrrrR"),
        (14, 9, "GGllllllllllGG"), (15, 8, "GGllllllllllllGG"),
        *[(r, 8, "GgllLllllllLllgG") for r in range(16, 22)],
        (22, 8, "ssllllllllllllss"), (23, 9, "LLLLyLLLLLLLLL"), (24, 10, "llllllllllll"),
        *[(r, 10, "LLLLL..LLLLL") for r in range(25, 29)], (29, 9, "LLLLLL..LLLLLL"),
        (24, 11, "yy"), (25, 11, "yy"),                   # the purse he still keeps
        # the dagger
        (17, 28, "w"), (18, 27, "x"), (19, 26, "x"), (20, 25, "x"), (21, 24, "y"), (21, 26, "y"),
    ],
    # Елі: sandy hair, a brown robe, a rope belt, hands together
    "monk": [
        (2, 12, "aaaaaaaa"), (3, 11, "aaaaaaaaaa"), (4, 10, "aaaaaaaaaaaa"), (5, 10, "aAaaaaaaaaAa"),
        (6, 10, "asssssssssaa"), (7, 10, "ssssssssssss"), (8, 10, "sssessssesss"),
        (9, 10, "sssessssesss"), (10, 10, "ssssssSsssss"), (11, 10, "sssssSSSssss"),
        (12, 11, "ssssssssss"), (13, 13, "ssssss"),
        (14, 9, "UuuuuuuuuuuuuU"), (15, 8, "UuuuuuuuuuuuuuuU"),
        *[(r, 7, "UuuuuuuUuuUuuuuuuU") for r in range(16, 23)],
        *[(r, 8, "UuuuuuuUuuUuuuuU") for r in range(23, 28)], (28, 7, "UuuuuuuuuuuuuuuuuU"),
        (29, 10, "LLL......LLL"),
        (18, 14, "ssss"), (19, 14, "ssss"), (20, 15, "SS"),     # hands
        (21, 9, "AAAAAAAAAAAAAA"), (22, 18, "A"), (23, 18, "A"), (24, 18, "A"),   # rope belt
    ],
    # Каел: dark hair going grey, a beard, a blue court robe with gold, a flame in his hand
    "mage": [
        (2, 12, "hhhhhhhh"), (3, 11, "hhmhhhhhhh"), (4, 10, "hhhhhhmhhhhh"), (5, 10, "hmhhhhhhhhhh"),
        (6, 10, "hhsssssssshh"), (7, 10, "hssHHssHHssh"), (8, 10, "hssessssessh"),
        (9, 10, "ssssssSsssss"), (10, 10, "sshhhhhhhhss"), (11, 10, "shhhhSShhhhs"),
        (12, 11, "hhhhmhhhhh"),
        (14, 9, "BbbbbbyybbbbbB"), (15, 8, "BbbbbbbyybbbbbbB"),
        *[(r, 7, "BbbbbbbbyybbbbbbbB") for r in range(16, 22)],
        (22, 7, "ssbbbbbbyybbbbbbbB"),
        *[(r, 8, "BbbbbbbyybbbbbbB") for r in range(23, 28)], (28, 7, "BbbbbbbbyybbbbbbbB"),
        (29, 10, "LLL......LLL"),
        (13, 14, "hhhh"),                                   # the beard over the collar
        *[(r, 23, "Bbb") for r in range(16, 22)], (15, 24, "ss"), (14, 24, "ss"),   # raised arm
        (8, 25, "o"), (9, 24, "ofo"), (10, 23, "ofwfo"), (11, 23, "offfo"), (12, 24, "ooo"),
    ],
    # Троль: a huge grey-green body, a small head with tusks, a loincloth, a club
    "troll": [
        (3, 12, "TTTTTTTT"), (4, 11, "TttttttttT"), (5, 10, "TttttttttttT"), (6, 10, "ttTTTttTTTtt"),
        (7, 10, "tttrtttttrtt"), (8, 10, "ttttttTTtttt"), (9, 10, "tTttttttttTt"),
        (10, 10, "ttwTTTTTTwtt"), (11, 11, "tttttttttt"),
        (12, 6, "tttttttttttttttttttt"), (13, 5, "tttttttttttttttttttttt"),
        *[(r, 4, "TtttttTttttttttttTtttttT") for r in range(14, 21)],
        (21, 4, "tttt.LLLLLLLLLLLLLL.tttt"), (22, 5, "ttt.LLLLLLLLLLLLLL.ttt"),
        (23, 9, "LllllllllllllL"), *[(r, 10, "tttTt..tTttt") for r in range(24, 29)],
        (29, 9, "TTTTTT..TTTTTT"),
        # the club
        (5, 26, "LLL"), (6, 25, "LlllL"), (7, 25, "LlLlL"), (8, 25, "LlllL"), (9, 26, "LlL"),
        *[(r, 26, "lL") for r in range(10, 22)],
    ],
    # Вовк: side view, facing right
    "wolf": [
        (8, 21, "C..C"), (9, 21, "CcCc"), (10, 20, "cccccc"), (11, 20, "cccecccc"),
        (12, 19, "ccccccccccce"), (13, 19, "cccccnnnn"),
        (9, 3, "C"), (10, 3, "Cc"), (11, 4, "Ccc"), (12, 5, "Cccc"),
        (13, 6, "CCCCCCCCCCCCC"), (14, 5, "cCCCCCCCCCCCCCCcccnn"), (15, 5, "ccccccccccccccccccn"),
        (16, 5, "ccccccccccccccccccc"), (17, 5, "cccccccccccccccccc"), (18, 5, "cnnnnnnnnnnnnnnnnc"),
        *[(r, 6, "cc.cc......cc.cc") for r in range(19, 24)], (24, 5, "CCC.CCC....CCC.CCC"),
    ],
    # Грабіжник: a red bandana, a cloth over the face, a rough jerkin, a nail-studded club
    "brigand": [
        (2, 12, "rrrrrrrr"), (3, 11, "rrrrrrrrrr"), (4, 10, "rRrrrrrrrrRr"), (4, 8, "rr"), (5, 7, "rr"),
        (5, 10, "hhhhhhhhhhhh"), (6, 10, "hssssssssssh"), (7, 10, "ssHHsssHHsss"),
        (8, 10, "sssessssesss"), (9, 10, "ssssssSsssss"), (10, 10, "MMMMMMMMMMMM"),
        (11, 10, "MmMMMMMMMMmM"), (12, 11, "MMMMMMMMMM"), (13, 13, "ssssss"),
        (14, 9, "llllllllllllll"), (15, 8, "llllLllllllLllll"),
        *[(r, 7, "lllLllllllllllLlll") for r in range(16, 22)],
        (22, 7, "ss.llllllllllll.ss"), (23, 9, "LLLLLLyLLLLLLL"),
        *[(r, 10, "MMMMM..MMMMM") for r in range(24, 29)], (29, 9, "LLLLLL..LLLLLL"),
        (17, 12, "LL"), (19, 18, "LL"),                     # patches
        # the club over his shoulder
        (21, 25, "L"), (20, 26, "L"), (19, 26, "L"), (18, 27, "L"), (17, 27, "L"),
        (16, 27, "lL"), (15, 27, "lLl"), (14, 27, "xlL"), (13, 27, "lLx"), (12, 28, "l"),
    ],
}


def pixels(kind):
    """{(x, y): color} of an icon, outline included."""
    out = {}
    for row, col, stroke in ICONS[kind]:
        for i, ch in enumerate(stroke):
            if ch != ".":
                out[(col + i, row)] = PALETTE[ch]
    edge = {(x + dx, y + dy) for (x, y) in out for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    for p in edge - set(out):
        if 0 <= p[0] < SIZE and 0 <= p[1] < SIZE:
            out[p] = OUTLINE
    return out


_cache = {}


def icon(kind, scale=1):
    """The icon as a Surface (SIZE*scale square, transparent around), or None for an unknown kind."""
    if kind not in ICONS:
        return None
    key = (kind, scale)
    if key not in _cache:
        s = pygame.Surface((SIZE, SIZE), pygame.SRCALPHA)
        for p, c in pixels(kind).items():
            s.set_at(p, c)
        _cache[key] = pygame.transform.scale(s, (SIZE * scale, SIZE * scale)) if scale != 1 else s
    return _cache[key]


def sheet(path, scale=6):
    pygame.init()
    kinds = list(ICONS)
    pad = 8
    out = pygame.Surface((len(kinds) * (SIZE * scale + pad) + pad, SIZE * scale + 2 * pad))
    out.fill((236, 232, 218))
    for i, k in enumerate(kinds):
        out.blit(icon(k, scale), (pad + i * (SIZE * scale + pad), pad))
    pygame.image.save(out, path)


if __name__ == "__main__":
    sheet(sys.argv[1] if len(sys.argv) > 1 else "icons.png")
