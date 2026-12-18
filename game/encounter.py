"""A fight met in the world: foes that hold a place (worldgen/dungeons.py: Pack) are fought on
the tactical board (game/battle.py), cut out of the very tiles they stand on: one tile is one
cell, whatever blocks a step on the map blocks it in the battle.

Before the fight the player picks who goes in: one of the six hero pairs (PartyPick). The
battle then runs in the battle screen's own window size and the game's window comes back
after it. `fight` returns "won", "lost" or "fled" (Esc, or Circle at the pick).
"""
import pygame

from tactics import replay
from tactics.config import load
from worldgen.terrain import WALKABLE

from .battle import BG, DIM, FRAME, GREY, GUARD_C, TEAM, WHITE, Buttons, BattleScreen, H, W, _text
from .battle_menu import PAIRS
from .text import BATTLE_LANGUAGES, DEFAULT


def arena(world, pack, pair):
    """The pack's place as an arena (the format of tactics/demo/arenas/): the heroes of `pair`
    (two unit kinds) stand where the party walked in, the foes where they lie."""
    x0, y0, bw, bh = pack.box

    def cell(t):
        return [t % world.tw - x0, t // world.tw - y0]

    blocked = [[x, y] for y in range(bh) for x in range(bw)
               if not WALKABLE[world.tiles[(y0 + y) * world.tw + x0 + x]]]
    door = sorted(pack.trigger, key=lambda t: (t % world.tw, t // world.tw))   # the side they came from first
    return {"about": "a fight in the world, cut out of its map",
            "rules": {"diagonal": True},
            "board": {"width": bw, "height": bh, "blocked": blocked},
            "heroes": [{"unit": u, "at": cell(t)} for u, t in zip(pair, door)],
            "enemies": [{"unit": u, "at": cell(t)} for u, t in zip(pack.kinds, pack.tiles)]}


class PartyPick:
    """Who goes in: Up / Down a pair, Cross fight, Circle fall back."""

    def __init__(self, pack, lang=DEFAULT, at=0):
        self.t = BATTLE_LANGUAGES[lang]()
        self.lang, self.pack, self.at, self.done = lang, pack, at, None
        self.names = load().names

    def chords(self):
        return False

    def name(self, unit):
        return self.names.get(unit, {}).get(self.lang, unit)

    def press(self, button):
        if button in ("up", "down"):
            self.at = (self.at + (1 if button == "down" else -1)) % len(PAIRS)
        elif button == "cross":
            self.done = PAIRS[self.at][1]
        elif button == "circle":
            self.done = ()

    def update(self, dt, instant=False):
        pass

    def draw(self, s, fonts):
        big, mid, small = fonts
        s.fill(BG)
        _text(s, big, self.t.party_title, (60, 50), WHITE)
        foes = {}
        for k in self.pack.kinds:
            foes[k] = foes.get(k, 0) + 1
        against = ", ".join(f"{self.name(k)} x{n}" if n > 1 else self.name(k) for k, n in foes.items())
        _text(s, mid, self.t.party_against.format(against), (60, 104), TEAM[1])
        for i, (_, pair) in enumerate(PAIRS):
            y = 180 + i * 56
            on = i == self.at
            box = pygame.Rect(60, y - 10, 520, 46)
            pygame.draw.rect(s, FRAME if on else DIM, box, 0 if on else 1, 6)
            _text(s, mid, self.t.menu_and.join(self.name(u) for u in pair), (84, y + 3), GUARD_C if on else WHITE)
        _text(s, small, self.t.party_help, (60, H - 50), GREY)


def fight(world, pack, lang=DEFAULT, window=None, keys=(), shot=None):
    """Pick a pair and fight the pack. Returns "won", "lost" or "fled". `window`: the size to
    give the display back. `keys` (button names) are pressed first; with `shot` the screen is
    then saved there and the fight left as it stands (headless)."""
    lang = lang if lang in BATTLE_LANGUAGES else DEFAULT
    screen = pygame.display.set_mode((W, H))
    fonts = (pygame.font.Font(None, 40), pygame.font.Font(None, 30), pygame.font.Font(None, 24))
    game = pick = PartyPick(pack, lang)
    result = None

    def advance():
        """The pick made: into the battle. The battle over and acknowledged: the result."""
        nonlocal game, result
        if game is pick and pick.done is not None:
            if not pick.done:
                result = "fled"
                return
            name = f"world_{world.seed}_{world.biomes[pack.region]}"
            game = BattleScreen("", world.seed, lang=lang, arena=name, board=arena(world, pack, pick.done),
                                once=True, log_dir=None if shot else replay.RUNS / "battles")
        elif game is not pick and game.finished:
            game.save_log()
            result = "won" if game.b.winner == 0 else "lost"

    try:
        for key in keys:
            game.update(0, instant=True)
            game.press(key)
            advance()
        if shot:
            game.update(0, instant=True)
            game.clock = 0.0
            game.draw(screen, fonts)
            pygame.image.save(screen, shot)
            return result or "fled"
        pad, clock = Buttons(), pygame.time.Clock()
        while result is None:
            dt = clock.tick(60) / 1000
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.event.post(pygame.event.Event(pygame.QUIT))   # the game's own loop closes
                    result = "fled"
                elif (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE
                      or e.type == pygame.CONTROLLERBUTTONDOWN and e.button == pygame.CONTROLLER_BUTTON_BACK):
                    result = "fled"
                else:
                    pad.feed(e, game)
                    advance()
                if result:
                    break
            if result is None:
                game.update(dt)
                game.draw(screen, fonts)
                pygame.display.flip()
        if game is not pick:
            game.save_log()
        return result
    finally:
        if window:
            pygame.display.set_mode(window)
