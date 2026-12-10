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


def test_the_menu_offers_pairs_enemies_and_numbers_and_starts_the_battle_they_name():
    from game.battle_menu import BattleMenu
    m = BattleMenu("uk")
    assert m.preset() == "gart_rhen_wolves" and m.sets() == ""
    for _ in range(5):                                       # the last pair: Eli and Kael
        m.press("right")
    m.press("down")
    m.press("right")                                         # the next enemies: two watchmen
    assert m.preset() == "eli_kael_guards"
    keys = [k for kind, k in m.rows() if kind == "number"]
    assert keys[0] == "thunderstorm.cooldown" and "watchman.hp" in keys and "wolf.hp" not in keys
    m.at = m.rows().index(("number", "thunderstorm.cooldown"))
    m.press("left")                                          # the wave's rest off
    m.at = m.rows().index(("number", "watchman.fear"))
    m.press("left")
    assert m.sets() == "thunderstorm.cooldown=0,watchman.fear=0.9"
    assert m.command() == "python -m game.battle --stats eli_kael_guards --set thunderstorm.cooldown=0,watchman.fear=0.9"
    m.press("cross")
    g = BattleScreen("knight_rogue_vs_troll", lang="uk", stats=m.done["stats"], sets=m.done["sets"])
    wave = next(a for u in g.b.units for a in u.spec.abilities if a.name == "thunderstorm")
    assert wave.cooldown == 0 and all(u.spec.fear == 0.9 for u in g.b.units if u.spec.kind == "watchman")
    m.press("triangle")                                      # the numbers as they were
    assert m.sets() == ""
    for name in m.others[1:]:                                # every other preset can be shown too
        m.other = m.others.index(name)
        assert m.numbers() and m.value(("other", None))[1] == name
