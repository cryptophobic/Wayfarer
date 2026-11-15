"""Tactical battle screen: the tactics/ core on a 15x9 board, a human against an agent.

    .venv/bin/python -m game.battle [--scenario roster_4v4] [--seed 0] [--agent search|greedy]
                                    [--first a|b] [--watch | --hotseat] [--lang en]
    .venv/bin/python -m game.battle --shot x.png --keys right,square,cross   # headless picture

Controls (Sony DualSense through SDL's game controller API, or the keyboard):
  D-pad / arrows          move one cell (no confirmation)
  Square, Triangle / A S  attack 1, 2 (L2, R2 / D F for 3, 4): choose a target, then confirm
  L1 / Q                  pass initiative          (asks for confirmation)
  R1 / E                  wait, or end the activation (asks for confirmation)
  Cross / Enter, Z        confirm                  Circle / Backspace, X: cancel
Every action but movement asks for confirmation. The first move or attack activates the unit
whose turn it is. The rules live in tactics/core.py; this file only draws and reads buttons, and
every word the player reads comes from game/text.py (BattleText).
"""
import argparse
import os
import sys

import pygame

from tactics.agents import GreedyAgent, SearchAgent
from tactics.core import MOVE_COST, area_cells, in_line, legal, new_battle, step
from tactics.scenarios import SCENARIOS, placement

from .text import BATTLE_LANGUAGES, DEFAULT

W, H = 1280, 720
CELL = 58
COLS, ROWS = 15, 9
BX, BY = 28, 28                                   # top-left of the first cell
PX = BX + COLS * CELL + 28                        # panel left edge

BG = (16, 26, 24)
FRAME = (31, 53, 48)
CELL_A, CELL_B = (58, 90, 76), (51, 81, 66)
OBSTACLE = (125, 125, 112)
TEAM = ((121, 174, 196), (205, 122, 106))
TEAM_DARK = ((42, 74, 92), (96, 44, 36))
INK = (29, 42, 47)
WHITE, GREY, DIM = (236, 240, 236), (160, 172, 166), (96, 110, 104)
HP_C, POISE_C, TEMPO_C = (120, 200, 120), (230, 196, 90), (140, 180, 240)
WARN = (240, 150, 120)

ATTACK_BUTTONS = ("square", "triangle", "l2", "r2")
DIR_OF = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
        pygame.K_a: "square", pygame.K_s: "triangle", pygame.K_d: "l2", pygame.K_f: "r2",
        pygame.K_RETURN: "cross", pygame.K_z: "cross", pygame.K_BACKSPACE: "circle",
        pygame.K_x: "circle", pygame.K_q: "l1", pygame.K_e: "r1"}
PAD = {pygame.CONTROLLER_BUTTON_DPAD_UP: "up", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
       pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left", pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
       pygame.CONTROLLER_BUTTON_A: "cross", pygame.CONTROLLER_BUTTON_B: "circle",
       pygame.CONTROLLER_BUTTON_X: "square", pygame.CONTROLLER_BUTTON_Y: "triangle",
       pygame.CONTROLLER_BUTTON_LEFTSHOULDER: "l1", pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: "r1",
       pygame.CONTROLLER_BUTTON_START: "start"}
TRIGGERS = {pygame.CONTROLLER_AXIS_TRIGGERLEFT: "l2", pygame.CONTROLLER_AXIS_TRIGGERRIGHT: "r2"}
AGENTS = {"search": lambda: SearchAgent(depth=2, width=4), "greedy": lambda: GreedyAgent()}
AGENT_STEP = 0.28                                 # seconds between an agent's actions


def cell_center(c):
    return BX + c[0] * CELL + CELL / 2, BY + c[1] * CELL + CELL / 2


def cell_rect(c, inset=3):
    return pygame.Rect(BX + c[0] * CELL + inset, BY + c[1] * CELL + inset, CELL - 2 * inset, CELL - 2 * inset)


class BattleScreen:
    def __init__(self, scenario, seed, humans, agent, first, lang):
        self.t = BATTLE_LANGUAGES[lang]()
        self.scenario, self.humans, self.agent_name, self.first = scenario, humans, agent, first
        self.new(seed)

    def new(self, seed):
        self.seed = seed
        units, blocked = placement(*SCENARIOS[self.scenario], seed)
        self.b = new_battle(units, blocked=blocked, first=self.first)
        self.num, count = {}, [0, 0]
        for u in self.b.units:                    # numbers within each team, as on the board
            count[u.side] += 1
            self.num[u.id] = count[u.side]
        self.agents = {side: AGENTS[self.agent_name]() for side in (0, 1) if side not in self.humans}
        self.mode, self.prompt, self.target = "idle", None, None
        self.log, self.queue, self.floaters = [], [], []
        self.toast, self.clock, self.agent_timer = None, 0.0, 0.0
        self.pos = {u.id: cell_center(u.cell) for u in self.b.units}

    # --- rules glue ----------------------------------------------------------------------------
    def who(self, uid):
        return self.t.unit(self.b.unit(uid).side, self.num[uid])

    def current(self):
        b = self.b
        if b.winner is not None:
            return None
        return b.unit(b.active) if b.active is not None else in_line(b)[0]

    def human_turn(self):
        return self.b.winner is None and self.b.side in self.humans

    def simulate(self, actions):
        s = self.b
        for a in actions:
            if a not in legal(s):
                return None
            s, _ = step(s, a, check=False)
        return s

    def apply(self, actions):
        for a in actions:
            self.b, events = step(self.b, a)
            for e in events:
                line = self.t.event(e, self.who)
                if line:
                    self.log.append(line)
                if e[0] == "hit":
                    self.floaters.append([e[2], f"-{e[4]}", self.clock])
        self.mode, self.prompt, self.target = "idle", None, None

    def say(self, text):
        self.toast = (text, self.clock)

    # --- input -------------------------------------------------------------------------------------
    def press(self, button):
        if self.b.winner is not None:
            if button in ("cross", "start"):
                self.new(self.seed + 1)
            return
        if not self.human_turn():
            return
        if self.mode == "confirm":
            if button == "cross":
                self.apply(self.prompt[1])
            elif button == "circle":
                self.mode, self.prompt = "idle", None
            return
        if self.mode == "target":
            prefix, options, i, origin = self.target
            if button in DIR_OF:
                step_ = 1 if button in ("right", "down") else -1
                self.target = (prefix, options, (i + step_) % len(options), origin)
            elif button in ("cross", origin):
                self.apply(prefix + [options[i]])
            elif button == "circle":
                self.mode, self.target = "idle", None
            return
        self.press_idle(button)

    def press_idle(self, button):
        b, u = self.b, self.current()
        active = b.active is not None
        prefix = [] if active else [("activate", u.id)]
        busy = not active and u.pending is not None
        tempo = u.spec.tempo
        if button in DIR_OF:
            if busy:
                return self.say(self.t.must_carry_on)
            seq = prefix + [("move", DIR_OF[button])]
            if self.simulate(seq) is not None:
                self.apply(seq)
        elif button in ATTACK_BUTTONS:
            k = ATTACK_BUTTONS.index(button)
            if k >= len(u.spec.actions):
                return
            if busy:
                return self.say(self.t.must_carry_on)
            base = self.simulate(prefix)
            name = u.spec.actions[k].name
            options = [a for a in legal(base) if a[0] in ("attack", "area") and a[1] == name] if base else []
            if not options:
                return self.say(self.t.unavailable)
            self.mode, self.target = "target", (prefix, options, 0, button)
        elif button == "l1" and not active:
            if ("pass", u.id) in legal(b):
                self.ask(self.t.ask_pass(), [("pass", u.id)])
            else:
                self.say(self.t.must_carry_on if busy else self.t.cannot_pass_last)
        elif button == "r1":
            if active:
                self.ask(self.t.ask_done(tempo), [("done",)])
            elif busy:
                self.ask(self.t.ask_continue(u.pending.name), [("activate", u.id)])
            else:
                self.ask(self.t.ask_wait(tempo), [("wait", u.id)])
        elif button == "cross" and busy:
            self.ask(self.t.ask_continue(u.pending.name), [("activate", u.id)])

    def ask(self, text, actions):
        self.mode, self.prompt = "confirm", (text, actions)

    # --- time ----------------------------------------------------------------------------------------
    def update(self, dt, instant=False):
        self.clock += dt
        if self.b.winner is None and not self.human_turn():
            self.agent_timer -= dt
            while self.agent_timer <= 0 or instant:
                if not self.queue:
                    self.queue = list(self.agents[self.b.side].choose(self.b))
                self.apply([self.queue.pop(0)])
                self.agent_timer += AGENT_STEP
                if self.b.winner is not None or self.human_turn() and not self.queue:
                    break
                if not instant:
                    break
        k = 1 if instant else min(1.0, dt * 12)
        for u in self.b.units:
            tx, ty = cell_center(u.cell)
            x, y = self.pos[u.id]
            self.pos[u.id] = (x + (tx - x) * k, y + (ty - y) * k)
        self.floaters = [f for f in self.floaters if self.clock - f[2] < 1.2]

    # --- drawing ----------------------------------------------------------------------------------------
    def draw(self, s, fonts):
        big, mid, small = fonts
        s.fill(BG)
        pygame.draw.rect(s, FRAME, (BX - 12, BY - 12, COLS * CELL + 24, ROWS * CELL + 24), border_radius=18)
        for y in range(ROWS):
            for x in range(COLS):
                color = OBSTACLE if (x, y) in self.b.blocked else (CELL_A, CELL_B)[(x + y) % 2]
                pygame.draw.rect(s, color, cell_rect((x, y)), border_radius=6)
        if self.human_turn() and self.mode == "idle":
            self.draw_reach(s)
        for u in self.b.units:
            if u.alive and u.pending is not None:
                self.draw_pending(s, u, small)
        if self.mode == "target":
            self.draw_targeting(s)
        cur = self.current()
        for u in self.b.units:
            if u.alive:
                self.draw_unit(s, u, mid, cur is not None and u.id == cur.id)
        for uid, text, t0 in self.floaters:
            x, y = self.pos[uid]
            _text(s, mid, text, (x, y - 34 - 30 * (self.clock - t0)), WARN, center=True)
        self.draw_panel(s, fonts)
        self.draw_log(s, small)
        if self.b.winner is not None:
            box = pygame.Rect(0, 0, 520, 130)
            box.center = (BX + COLS * CELL / 2, BY + ROWS * CELL / 2)
            pygame.draw.rect(s, FRAME, box, border_radius=16)
            pygame.draw.rect(s, TEAM[self.b.winner], box, 3, border_radius=16)
            _text(s, big, self.t.won(self.b.winner), (box.centerx, box.y + 30), TEAM[self.b.winner], center=True)
            _text(s, small, self.t.new_battle, (box.centerx, box.y + 84), GREY, center=True)

    def draw_reach(self, s):
        u = self.current()
        if u is None or (self.b.active is None and u.pending is not None) or u.pending is not None:
            return
        spent = u.spent if self.b.active is not None else 0
        steps = min(u.spec.tempo - spent, u.spec.stamina - spent) // MOVE_COST
        seen, frontier = {u.cell: 0}, [u.cell]
        while frontier:
            c = frontier.pop(0)
            if seen[c] == steps:
                continue
            for d in DIR_OF.values():
                n = (c[0] + d[0], c[1] + d[1])
                if n not in seen and self.b.free(n):
                    seen[n] = seen[c] + 1
                    frontier.append(n)
        for c, k in seen.items():
            if k:
                pygame.draw.circle(s, TEAM[u.side], cell_center(c), 4)

    def draw_pending(self, s, u, font):
        p, color = u.pending, TEAM[u.side]
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        if p.kind == "area":
            for c in p.cells:
                pygame.draw.rect(overlay, (*color, 90), cell_rect(c), border_radius=6)
                pygame.draw.rect(overlay, (*color, 230), cell_rect(c), 2, border_radius=6)
        elif p.kind == "attack":
            t = self.b.unit(p.target)
            pygame.draw.line(overlay, (*color, 200), self.pos[u.id], self.pos[t.id], 3)
            pygame.draw.rect(overlay, (*color, 230), cell_rect(t.cell), 3, border_radius=6)
        else:
            pygame.draw.line(overlay, (*color, 200), self.pos[u.id], cell_center(p.target), 3)
            pygame.draw.rect(overlay, (*color, 200), cell_rect(p.target, 10), 2, border_radius=6)
        s.blit(overlay, (0, 0))
        x, y = self.pos[u.id]
        pill = pygame.Rect(0, 0, 34, 18)
        pill.center = (x + 22, y - 22)
        pygame.draw.rect(s, TEAM_DARK[u.side], pill, border_radius=9)
        _text(s, font, str(p.left), pill.center, WHITE, center=True, middle=True)

    def draw_targeting(self, s):
        prefix, options, i, _ = self.target
        u = self.current()
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for k, a in enumerate(options):
            chosen = k == i
            if a[0] == "attack":
                cells = [self.b.unit(a[2]).cell]
            else:
                shape = u.spec.action(a[1]).area
                cells = area_cells(self.b, shape, u.cell, a[2])
            for c in cells:
                if chosen:
                    pygame.draw.rect(overlay, (255, 255, 255, 80), cell_rect(c), border_radius=6)
                pygame.draw.rect(overlay, (255, 255, 255, 230 if chosen else 90), cell_rect(c),
                                 3 if chosen else 1, border_radius=6)
        s.blit(overlay, (0, 0))

    def draw_unit(self, s, u, font, current):
        x, y = self.pos[u.id]
        if current:
            pulse = 26 + 2 * abs(((self.clock * 2) % 2) - 1)
            pygame.draw.circle(s, WHITE, (x, y), pulse, 3)
        pygame.draw.circle(s, TEAM[u.side], (x, y), 20)
        _text(s, font, str(self.num[u.id]), (x, y), INK, center=True, middle=True)
        if u.staggered or u.recover:
            pygame.draw.circle(s, POISE_C, (x - 18, y - 18), 7)
            _text(s, font, "!", (x - 18, y - 18), INK, center=True, middle=True)
        _bar(s, (x - 20, y + 22, 40, 4), u.hp / u.spec.hp, HP_C)
        _bar(s, (x - 20, y + 27, 40, 3), u.poise / u.spec.poise, POISE_C)

    def draw_panel(self, s, fonts):
        big, mid, small = fonts
        t, b = self.t, self.b
        x, y = PX, BY - 8
        if b.winner is None:
            _text(s, big, t.phase(b.side), (x, y), TEAM[b.side])
            if not self.human_turn():
                _text(s, small, t.thinking, (x + 250, y + 10), GREY)
        y += 44
        if b.winner is not None:
            return
        line = in_line(b)
        _text(s, small, t.queue, (x, y + 2), GREY)
        qx = x + small.size(t.queue)[0] + 18
        for u in line:
            pygame.draw.circle(s, TEAM[u.side], (qx, y + 10), 11)
            _text(s, small, str(self.num[u.id]), (qx, y + 10), INK, center=True, middle=True)
            qx += 28
        y += 34
        u = self.current()
        if u is None:
            return
        _text(s, mid, f"{self.who(u.id)} — {t.kind(u.spec.kind)}", (x, y), TEAM[u.side])
        y += 32
        spent = u.spent if b.active is not None else 0
        for label, value, top, color in ((t.hp, u.hp, u.spec.hp, HP_C),
                                         (t.poise, u.poise, u.spec.poise, POISE_C),
                                         (t.tempo, u.spec.tempo - spent, u.spec.tempo, TEMPO_C)):
            _text(s, small, label, (x, y), GREY)
            _bar(s, (x + 120, y + 4, 140, 8), value / top, color)
            _text(s, small, f"{value}/{top}", (x + 270, y), WHITE)
            y += 22
        _text(s, small, f"{t.stamina}: {u.spec.stamina - spent}    {t.initiative}: {u.spec.init}",
              (x, y), GREY)
        y += 30
        left_now = u.spec.tempo - spent
        for k, a in enumerate(u.spec.actions[:4]):
            ok = a.work <= u.spec.stamina - spent and u.pending is None
            _glyph(s, small, ATTACK_BUTTONS[k], (x + 10, y + 9))
            _text(s, small, f"{t.action(a.name)}  {t.cost(a.work, left_now)}", (x + 28, y),
                  WHITE if ok else DIM)
            y += 24
        if u.pending is not None:
            _text(s, small, t.pending(u.pending.name, u.pending.left), (x, y), POISE_C)
            y += 24
        y += 8
        _text(s, small, t.gives_time(u.spec.tempo), (x, y), TEMPO_C)
        y += 22
        for o in b.units:
            if o.alive and o.side != u.side and o.pending is not None:
                line = f"{self.who(o.id)}: {t.action(o.pending.name)} ({o.pending.left})"
                if u.spec.tempo >= o.pending.left:
                    line += f" — {t.finishes}"
                _text(s, small, line, (x, y), WARN if u.spec.tempo >= o.pending.left else GREY)
                y += 22
        y += 10
        if self.mode in ("confirm", "target") and self.human_turn():
            if self.mode == "confirm":
                text = self.prompt[0]
            else:
                prefix, options, i, _ = self.target
                a = options[i]
                aim = self.who(a[2]) if a[0] == "attack" else ""
                text = f"{t.action(a[1])} {aim}".strip() + f"  ({i + 1}/{len(options)})"
            box = pygame.Rect(x - 10, y, W - x - 8, 74)
            pygame.draw.rect(s, FRAME, box, border_radius=10)
            pygame.draw.rect(s, WHITE, box, 2, border_radius=10)
            _text(s, small, text, (x, y + 10), WHITE)
            _glyph(s, small, "cross", (x + 10, y + 50))
            _text(s, small, t.confirm, (x + 26, y + 41), GREY)
            _glyph(s, small, "circle", (x + 150, y + 50))
            _text(s, small, t.cancel, (x + 166, y + 41), GREY)
        if self.toast and self.clock - self.toast[1] < 2.5:
            _text(s, small, self.toast[0], (BX, BY + ROWS * CELL + 18), WARN)

    def draw_log(self, s, small):
        x, y = BX, BY + ROWS * CELL + 44
        for i, line in enumerate(self.log[-5:]):
            _text(s, small, line, (x, y + i * 21), WHITE if i == len(self.log[-5:]) - 1 else GREY)
        cx, cy = PX, H - len(self.t.controls) * 22 - 14
        for k, (g, label, key) in enumerate(self.t.controls):
            _glyph(s, small, g, (cx + 12, cy + k * 22 + 8))
            _text(s, small, label, (cx + 36, cy + k * 22), GREY)
            _text(s, small, key, (W - 14 - small.size(key)[0], cy + k * 22), DIM)


# --- small drawing helpers ------------------------------------------------------------------------
def _text(s, font, text, pos, color=WHITE, center=False, middle=False):
    img = font.render(text, True, color)
    x, y = pos
    if center:
        x -= img.get_width() / 2
    if middle:
        y -= img.get_height() / 2
    s.blit(img, (x, y))


def _bar(s, rect, frac, color):
    x, y, w, h = rect
    pygame.draw.rect(s, (20, 30, 28), (x, y, w, h), border_radius=2)
    if frac > 0:
        pygame.draw.rect(s, color, (x, y, max(1, round(w * frac)), h), border_radius=2)


def _glyph(s, font, kind, center, r=8):
    x, y = center
    if kind == "cross":
        c = (124, 178, 232)
        pygame.draw.line(s, c, (x - r + 2, y - r + 2), (x + r - 2, y + r - 2), 3)
        pygame.draw.line(s, c, (x - r + 2, y + r - 2), (x + r - 2, y - r + 2), 3)
    elif kind == "circle":
        pygame.draw.circle(s, (232, 110, 110), (x, y), r - 1, 3)
    elif kind == "square":
        pygame.draw.rect(s, (226, 140, 200), (x - r + 1, y - r + 1, 2 * r - 2, 2 * r - 2), 3)
    elif kind == "triangle":
        pygame.draw.polygon(s, (80, 200, 170), [(x, y - r), (x + r, y + r - 2), (x - r, y + r - 2)], 3)
    elif kind == "dpad":
        c = (190, 196, 192)
        pygame.draw.rect(s, c, (x - 3, y - r, 6, 2 * r))
        pygame.draw.rect(s, c, (x - r, y - 3, 2 * r, 6))
    else:                                         # l1 r1 l2 r2
        box = pygame.Rect(0, 0, 26, 16)
        box.center = (x + 3, y)
        pygame.draw.rect(s, (190, 196, 192), box, 2, border_radius=5)
        _text(s, font, kind.upper(), box.center, (190, 196, 192), center=True, middle=True)


# --- main -----------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="roster_4v4", choices=SCENARIOS)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--agent", default="search", choices=AGENTS)
    ap.add_argument("--first", default="a", choices=("a", "b"))
    ap.add_argument("--watch", action="store_true", help="agents play both sides")
    ap.add_argument("--hotseat", action="store_true", help="humans play both sides")
    ap.add_argument("--lang", default=DEFAULT)
    ap.add_argument("--shot", help="save a screenshot after --keys and exit (headless)")
    ap.add_argument("--keys", default="", help="buttons to press first, e.g. right,square,cross")
    args = ap.parse_args()
    if args.shot:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    humans = set() if args.watch else {0, 1} if args.hotseat else {0}

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Wayfarer: battle")
    fonts = (pygame.font.Font(None, 40), pygame.font.Font(None, 30), pygame.font.Font(None, 24))
    game = BattleScreen(args.scenario, args.seed, humans, args.agent, "ab".index(args.first), args.lang)

    if args.shot:
        for key in filter(None, args.keys.split(",")):
            game.update(0, instant=True)
            game.press(key)
        game.update(0.5, instant=not game.human_turn() and not args.watch)
        game.clock = 0.0
        game.update(0, instant=True)
        game.draw(screen, fonts)
        pygame.image.save(screen, args.shot)
        return

    from pygame._sdl2 import controller
    controller.init()
    pads = [controller.Controller(i) for i in range(controller.get_count()) if controller.is_controller(i)]
    held = set()                                  # triggers are axes: fire once per pull
    clock = pygame.time.Clock()
    while True:
        dt = clock.tick(60) / 1000
        for e in pygame.event.get():
            if e.type == pygame.QUIT or e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN and e.key in KEYS:
                game.press(KEYS[e.key])
            elif e.type == pygame.CONTROLLERDEVICEADDED:
                pads.append(controller.Controller(e.device_index))
            elif e.type == pygame.CONTROLLERBUTTONDOWN and e.button in PAD:
                game.press(PAD[e.button])
            elif e.type == pygame.CONTROLLERAXISMOTION and e.axis in TRIGGERS:
                name = TRIGGERS[e.axis]
                if e.value > 16000 and name not in held:
                    held.add(name)
                    game.press(name)
                elif e.value < 8000:
                    held.discard(name)
        game.update(dt)
        game.draw(screen, fonts)
        pygame.display.flip()


if __name__ == "__main__":
    sys.exit(main())
