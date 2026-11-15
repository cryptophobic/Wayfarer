"""The battle screen: translations, confirmation rules, and a full agent-vs-agent battle drawn."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from game.battle import BattleScreen, H, W  # noqa: E402
from game.text import BATTLE_LANGUAGES  # noqa: E402
from tactics.scenarios import SCENARIOS  # noqa: E402
from tactics.units import SPECS  # noqa: E402


def all_specs():
    seen = {s.kind: s for s in SPECS.values()}
    for a, b in SCENARIOS.values():
        seen.update({s.kind: s for s in a + b})
    return seen.values()


def test_every_unit_and_action_has_ukrainian_words():
    uk = BATTLE_LANGUAGES["uk"]
    for spec in all_specs():
        assert spec.kind in uk.kinds, spec.kind
        for a in spec.actions:
            assert a.name in uk.actions, a.name


def screen():
    return BattleScreen("mirror_knight_rogue", 3, {0}, "greedy", 0, "uk")


def test_moving_needs_no_confirmation_everything_else_does():
    g = screen()
    u = g.current()
    g.press("right")
    assert g.b.active == u.id and g.mode == "idle"            # moved at once
    g.press("r1")
    assert g.mode == "confirm" and g.b.active == u.id         # end activation: asks first
    g.press("circle")
    assert g.mode == "idle" and g.b.active == u.id            # cancelled, nothing happened
    g.press("r1")
    g.press("cross")
    assert g.b.active is None                                 # confirmed

    g = screen()
    g.press("l1")
    assert g.mode == "confirm" and g.b.unit(g.current().id).done is False
    g.press("cross")
    assert g.mode == "idle"


def test_an_attack_is_aimed_then_confirmed():
    from tactics.core import new_battle
    g = screen()
    knight = SPECS["knight"]
    g.b = new_battle([(knight, 0, (5, 4)), (SPECS["rogue"], 1, (6, 4)), (SPECS["rogue"], 1, (6, 5))])
    g.num = {0: 1, 1: 1, 2: 2}
    g.press("square")
    assert g.mode == "target" and g.b.active is None          # nothing happens while aiming
    first = g.target[1][g.target[2]]
    g.press("right")
    assert g.target[1][g.target[2]] != first                  # D-pad picks another target
    g.press("cross")
    assert g.mode == "idle" and any("удар" in line for line in g.log)


def test_agents_fight_to_the_end_on_screen():
    pygame.init()
    surface = pygame.display.set_mode((W, H))
    fonts = (pygame.font.Font(None, 40), pygame.font.Font(None, 30), pygame.font.Font(None, 24))
    g = BattleScreen("roster_4v4", 1, set(), "greedy", 0, "uk")
    for _ in range(3000):
        g.update(0.3)
        g.draw(surface, fonts)
        if g.b.winner is not None:
            break
    assert g.b.winner is not None
    assert g.log[-1] == BATTLE_LANGUAGES["uk"]().won(g.b.winner)
