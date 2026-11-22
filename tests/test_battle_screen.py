"""The battle screen: confirmation rules, targeting, and a watched battle drawn to the end."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from game.battle import BattleScreen, H, W  # noqa: E402
from game.text import BATTLE_LANGUAGES  # noqa: E402


def screen(**kw):
    g = BattleScreen("duel_close", 0, lang="uk", **kw)
    g.update(0, instant=True)
    return g


def test_a_plain_step_needs_no_confirmation_dash_and_end_do():
    g = screen()
    assert g.b.active.spec.kind == "rogue"
    g.press("up")
    assert g.b.active.pos == (2, 5) and g.mode == "idle"
    g.press("l1")
    assert g.mode == "confirm" and not g.b.acted
    g.press("circle")
    assert g.mode == "idle" and not g.b.acted
    g.press("r1")
    g.press("cross")
    g.update(0, instant=True)                      # the troll's turn
    assert g.b.active.spec.kind == "knight"


def test_leaving_reach_asks_first():
    g = screen()
    # the rogue goes first, then the troll; then the knight, who stands next to the troll
    g.press("r1")
    g.press("cross")
    g.update(0, instant=True)
    g.press("left")
    assert g.mode == "confirm" and g.b.active.pos == (5, 4)
    g.press("cross")
    assert g.b.active.pos == (4, 4) and any("навздогін" in line for line in g.log)


def test_an_ability_is_aimed_then_confirmed():
    from tactics.core import replace
    g = screen()                                   # the troll at (6, 4) looks at the knight: back (7, 4)
    g.b = replace(g.b, units=tuple(replace(u, pos=(4, 6)) if u.spec.kind == "rogue" else u
                                   for u in g.b.units))
    g.press("triangle")
    assert g.mode == "idle" and g.toast                  # not behind it yet: nothing to aim at
    for k in ("right", "right", "up", "right", "up"):
        g.press(k)                                 # round the troll's side to (7, 4)
    assert g.b.active.pos == (7, 4)
    g.press("triangle")
    assert g.mode == "target" and not g.b.acted
    g.press("cross")
    assert g.b.acted and any("удар у спину" in line for line in g.log)
    assert g.b.unit(2).focus == 1                  # the troll turned to the rogue


def test_reload_keeps_the_battle_going():
    g = screen()
    g.press("up")
    g.press("start")
    assert g.b.active.pos == (2, 6) and g.log == []


def test_watching_draws_a_battle_to_the_end():
    pygame.init()
    surface = pygame.display.set_mode((W, H))
    fonts = (pygame.font.Font(None, 40), pygame.font.Font(None, 30), pygame.font.Font(None, 24))
    g = BattleScreen("knight_rogue_vs_troll", 1, watch=True, lang="uk")
    for _ in range(2000):
        g.update(0.3)
        g.draw(surface, fonts)
        if g.b.winner is not None:
            break
    assert g.b.winner is not None
    assert BATTLE_LANGUAGES["uk"].won[g.b.winner]
