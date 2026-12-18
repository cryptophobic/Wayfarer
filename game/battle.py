"""Tactical battle screen: a scenario from tactics/data/ played by you, or watched (planner).

    .venv/bin/python -m game.battle [--scenario knight_rogue_vs_troll] [--seed 0]
                                    [--watch | --ai rogue] [--depth 1 | --mcts 300] [--lang en]
    .venv/bin/python -m game.battle --shot x.png --keys right,square,cross   # headless picture
    .venv/bin/python -m game.battle --arena troll_glade [--stats troll_sacrifice]
                                    [--control troll=human,rogue=agent]
    .venv/bin/python -m game.battle --replay runs/stalls/troll_sacrifice_s0_heroes.json

Units with a `script` (the troll) are played by it; you play the others (--watch: the planner
plays them all; --ai rogue: the planner plays the rogue, you the rest). A demo arena
(tactics/demo/arenas/) is a fixed board with walls and every unit placed; a stat preset
(tactics/demo/stats/) is a set of sweep-style overrides ("troll.hp": 20), so one arena can be
tried with many. --control says who plays whom, on either side: human, agent (the planner, for
that unit's own side) or a script name; by unit kind, or `heroes` / `enemies`.

Every battle played on the screen is logged to runs/battles/ (tactics/replay.py): the setup and
every action. --replay plays a log back (Cross: one action while paused, Circle: pause / go on,
R1: to the end of the round, L1: take over and play on from here; at the end of the log you
take over too). The stall finder logs its battles to runs/stalls/.

Controls (Sony DualSense through SDL's game controller API, or the keyboard):
  D-pad / arrows         move one cell (asks first only if an enemy will hit you as you leave)
  Square, Triangle, L2, R2 / A S D F   abilities 1-4: choose a target with the D-pad, confirm
  L1 / Q                 dash               R1 / E   end the turn
  Cross / Enter          confirm            Circle / Backspace   cancel
  Options / R            reload tactics/data/*.json and restart this battle
  after a battle: Cross / Enter for the next seed
Every action but a plain step asks for confirmation. The rules live in tactics/; this file only
draws and reads buttons; words come from game/text.py (BattleText) and the JSON names.
"""
import argparse
import json
import math
import os
import sys
from collections import deque
from pathlib import Path

import pygame

from game.icons import SIZE as ICON_SIZE, icon
from tactics import replay
from tactics.agents import ALL_GUESSES, Planner, endure, scripted_action
from tactics.mcts import MCTS
from tactics.config import (add_arena, apply_control, apply_params, build, load, load_arena, load_stats,
                            parse_control, parse_params)
from tactics.core import (DIRS, STEPS, damage_factor, dist, free, legal, rear, stance_factor, step, strength,
                          ways)

from .text import BATTLE_LANGUAGES, DEFAULT

W, H = 1280, 720
BOARD_W, BOARD_H = 870, 522
BX, BY = 28, 28

BG = (16, 26, 24)
FRAME = (31, 53, 48)
CELL_A, CELL_B = (58, 90, 76), (51, 81, 66)
ROCK = (125, 125, 112)
TEAM = ((121, 174, 196), (205, 122, 106))
TEAM_DARK = ((42, 74, 92), (96, 44, 36))
INK = (29, 42, 47)
WHITE, GREY, DIM = (236, 240, 236), (160, 172, 166), (96, 110, 104)
HP_C, MOVE_C, GUARD_C = (120, 200, 120), (140, 180, 240), (230, 196, 90)
SPIRIT_C = (190, 150, 230)
WARN = (240, 150, 120)
CAST_C = (250, 130, 60)                            # where a delayed spell will land
SHIELD_C, ATTACK_C = (150, 190, 255), (240, 90, 80)  # stances: defense (shield), attack
BACK_C = (236, 200, 90)                            # an enemy's back: where a blow from behind lands

ABILITY_BUTTONS = ("square", "triangle", "l2", "r2")


def slots(spec):
    """The ability buttons: one per ability, but abilities of one `group` (Rhen's tricks) share
    a button, and the target choice goes through them all: fewer buttons to learn."""
    out = []
    for a in spec.abilities:
        key = a.group or a.name
        for k, group in out:
            if k == key:
                group.append(a)
                break
        else:
            out.append((key, [a]))
    return out[:len(ABILITY_BUTTONS)]
KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
        pygame.K_a: "square", pygame.K_s: "triangle", pygame.K_d: "l2", pygame.K_f: "r2",
        pygame.K_RETURN: "cross", pygame.K_z: "cross", pygame.K_BACKSPACE: "circle",
        pygame.K_x: "circle", pygame.K_q: "l1", pygame.K_e: "r1", pygame.K_r: "start"}
PAD = {pygame.CONTROLLER_BUTTON_DPAD_UP: "up", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
       pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left", pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
       pygame.CONTROLLER_BUTTON_A: "cross", pygame.CONTROLLER_BUTTON_B: "circle",
       pygame.CONTROLLER_BUTTON_X: "square", pygame.CONTROLLER_BUTTON_Y: "triangle",
       pygame.CONTROLLER_BUTTON_LEFTSHOULDER: "l1", pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: "r1",
       pygame.CONTROLLER_BUTTON_START: "start"}
KEYS.update({pygame.K_KP8: "up", pygame.K_KP2: "down", pygame.K_KP4: "left", pygame.K_KP6: "right",
             pygame.K_KP7: "up_left", pygame.K_KP9: "up_right", pygame.K_KP1: "down_left",
             pygame.K_KP3: "down_right"})
TRIGGERS = {pygame.CONTROLLER_AXIS_TRIGGERLEFT: "l2", pygame.CONTROLLER_AXIS_TRIGGERRIGHT: "r2"}
AGENT_STEP = 0.25                                  # seconds between a planner's or script's actions
REPLAY_SPEEDS = (1.0, 0.5, 0.25, 0.15, 0.07, 0.03)  # seconds between the actions of a log played back
REPLAY_SPEED = 3                                   # the default: 0.15 s
PICK_ROWS = 16                                     # logs shown at once in the list of a folder


class BattleScreen:
    def __init__(self, scenario, seed=0, watch=False, ai=(), depth=1, lang=DEFAULT, mcts=0,
                 arena=None, stats=None, control="", endure=False, replay_from=None, log_dir=None,
                 sets="", playlist=(), board=None, once=False):
        """board: an arena made on the spot (the arena file's format) under the name `arena`.
        once: one battle and no next seed: Cross at its end sets `finished` (a fight in the world)."""
        self.board, self.once, self.finished = board, once, False
        self.t = BATTLE_LANGUAGES[lang]()
        self.playlist, self.at, self.picking = list(playlist), 0, None   # logs to browse (--replay DIR)
        if self.playlist:
            replay_from = self.playlist[0]
        self.scenario, self.watch, self.ai = scenario, watch, set(ai)
        self.arena, self.stats, self.control = arena, stats, control
        self.depth, self.mcts, self.endure = depth, mcts, endure
        self.replay_from, self.log_dir, self.sets = replay_from, log_dir, sets
        self.cfg = self.configure()
        self.new(self.reel_seed if replay_from else seed)

    def configure(self):
        """tactics/data/, the arena and the stat preset; then who plays whom (self.agents: unit
        ids the planner plays, each for its own side)."""
        if self.replay_from:                         # a log: its own data, everyone played back
            cfg, self.scenario, self.reel_seed, self.reel, _ = replay.load(self.replay_from)
            self.agents = set()
            return cfg
        cfg, control = load(), []
        if self.stats and not self.arena:           # a preset knows the arena it was made for
            self.arena = load_stats(self.stats).get("arena")
        if self.board:
            cfg, self.scenario, control = add_arena(cfg, self.arena, self.board)
        elif self.arena:
            cfg, self.scenario, control = load_arena(cfg, self.arena, self.stats)
        elif self.stats:
            cfg = apply_params(cfg, load_stats(self.stats)["set"])
        cfg = apply_params(cfg, parse_params(self.sets))  # --set on top of the preset
        kinds = ",".join(f"{k}=agent" for k in sorted(self.ai))
        control = parse_control(",".join(filter(None, (kinds, self.control))), cfg, self.scenario,
                                control)
        cfg, self.agents = apply_control(cfg, self.scenario, control)
        return cfg

    def planner(self, side):
        if side not in self.planners:
            if self.mcts:
                self.planners[side] = MCTS(self.mcts, seed=self.seed, side=side)
            elif self.endure:                        # the stall finder (tools/stalls.py)
                self.planners[side] = Planner(self.depth, side=side, value=endure, guesses=ALL_GUESSES)
            else:
                self.planners[side] = Planner(self.depth, side=side)
        return self.planners[side]

    def new(self, seed):
        self.seed = seed
        self.planners = {}
        self.b = build(self.cfg, self.scenario, seed)
        self.start = self.b                         # who stood at the start, for the log
        self.cell = min(BOARD_W // self.b.width, BOARD_H // self.b.height)
        kinds = [u.spec.kind for u in self.b.units]
        self.label = {}
        for u in self.b.units:                      # "Троль", or "Троль 2" when there are several
            same = [x for x in self.b.units if x.spec.kind == u.spec.kind]
            n = same.index(u) + 1
            self.label[u.id] = self.word(u.spec.kind) + (f" {n}" if kinds.count(u.spec.kind) > 1 else "")
        self.mode, self.prompt, self.target = "idle", None, None
        self.log, self.plan, self.floaters = [], [], []
        self.toast, self.clock, self.timer = None, 0.0, 0.0
        self.pos = {u.id: self.center(u.pos) for u in self.b.units}
        self.actions, self.saved = [], False        # this battle's log
        self.tape = list(self.reel) if self.replay_from else None   # a log being played back
        self.cursor, self.paused = 0, False
        self.speed = getattr(self, "speed", REPLAY_SPEED)   # kept when the log restarts
        if self.tape is not None:
            self.say(self.t.replay_help + (self.t.playlist_help if self.playlist else ""))

    def reload(self):
        try:
            self.cfg = self.configure()
        except (ValueError, KeyError) as err:       # a typo in the JSON: say so, keep playing
            self.say(str(err))
            return
        self.new(self.seed)
        self.say(self.t.reloaded)

    # --- geometry and words --------------------------------------------------------------------
    def center(self, c):
        return BX + c[0] * self.cell + self.cell / 2, BY + c[1] * self.cell + self.cell / 2

    def rect(self, c, inset=3):
        return pygame.Rect(BX + c[0] * self.cell + inset, BY + c[1] * self.cell + inset,
                           self.cell - 2 * inset, self.cell - 2 * inset)

    def word(self, key):
        return self.cfg.word(key, self.t.lang)

    def who(self, uid):
        return self.label.get(uid, "?")

    # --- whose turn ------------------------------------------------------------------------------
    def human_turn(self):
        u = self.b.active
        return (self.tape is None and u is not None and u.spec.script is None and not self.watch
                and u.id not in self.agents)

    def apply(self, actions):
        for a in actions:
            self.b, events = step(self.b, a)
            self.actions.append(a)
            for e in events:
                line = self.t.event(e, self.who, self.word)
                if line:
                    self.log.append(line)
                if e[0] in ("hit", "opportunity"):
                    self.floaters.append([e[3], f"-{e[4]}", self.clock])
        self.mode, self.prompt, self.target = "idle", None, None
        if self.b.winner is not None:
            self.save_log()

    def save_log(self):
        """Write this battle to log_dir (once a battle ends, or when the screen closes)."""
        if not self.log_dir or not self.actions or self.saved or self.tape is not None:
            return None
        self.saved = True
        label = "_".join(filter(None, (self.arena or self.scenario, self.stats)))
        who = {self.label[u.id]: ("agent" if u.id in self.agents or self.watch and u.spec.script is None
                                  else u.spec.script or "human") for u in self.start.units}
        head = replay.record(self.cfg, self.scenario, self.seed, arena=self.arena, stats=self.stats,
                             control=self.control, who=who, replayed_from=self.replay_from)
        return replay.save(Path(self.log_dir) / replay.stamp(label), head, self.actions, self.b)

    # --- playing a log back ----------------------------------------------------------------------
    def play_tape(self, until_round_ends=False):
        r = self.b.round
        while self.tape is not None and self.b.winner is None:
            if self.cursor >= len(self.tape):
                return self.take_over(self.t.tape_end)
            try:
                self.apply([self.tape[self.cursor]])
            except ValueError:                       # the rules changed since it was written
                return self.take_over(self.t.tape_broken.format(self.cursor + 1, len(self.tape)))
            self.cursor += 1
            if not until_round_ends or self.b.round != r:
                return

    # --- a folder of logs: the next one, the one before, a list to pick from --------------------------
    def open_log(self, i):
        """Play the i-th log of the folder from its start; a log that can't be read stays closed."""
        i %= len(self.playlist)
        before = self.replay_from
        self.replay_from = self.playlist[i]
        try:
            self.cfg = self.configure()
        except (ValueError, KeyError, OSError) as e:
            self.replay_from = before
            self.cfg = self.configure()
            return self.say(self.t.log_unreadable.format(Path(self.playlist[i]).name, e))
        self.at, self.picking = i, None
        self.new(self.reel_seed)

    def log_title(self, i):
        """A line for the list: the file's name and how its battle ended."""
        if not hasattr(self, "titles"):
            self.titles = {}
        if i not in self.titles:
            try:
                r = json.loads(Path(self.playlist[i]).read_text(encoding="utf-8")).get("result") or {}
                end = self.t.log_result.format(self.t.won[r["winner"]], r["round"]) if r.get("winner") is not None \
                    else self.t.log_open
            except (ValueError, KeyError, OSError, IndexError, TypeError):
                end = "?"
            self.titles[i] = f"{Path(self.playlist[i]).stem}  ·  {end}"
        return self.titles[i]

    def press_playlist(self, button):
        """Buttons that browse the folder; True if the press was one of them."""
        n = len(self.playlist)
        if self.picking is not None:                 # the list is open
            if button in ("up", "down"):
                self.picking = (self.picking + (1 if button == "down" else -1)) % n
            elif button in ("left", "right"):        # a page at a time
                self.picking = max(0, min(n - 1, self.picking + (PICK_ROWS if button == "right" else -PICK_ROWS)))
            elif button == "cross":
                self.open_log(self.picking)
            elif button in ("circle", "triangle"):
                self.picking = None
            return True
        over = self.b.winner is not None
        if self.tape is None and not over:           # taken over: the buttons are the abilities again
            return False
        if button == "triangle":
            self.picking = self.at
        elif button == "r2" or over and button == "r1":
            self.open_log(self.at + 1)
        elif button == "l2" or over and button == "l1":
            self.open_log(self.at - 1)
        elif over and button == "cross":
            self.open_log(self.at)
        else:
            return False
        return True

    def take_over(self, text):
        """Stop playing the log: from here on the battle is played as usual."""
        self.tape, self.planners = None, {}
        self.say(text)

    def press_tape(self, button):
        if button in ("up", "down"):                 # faster / slower, also after the end
            self.speed = max(0, min(len(REPLAY_SPEEDS) - 1, self.speed + (1 if button == "up" else -1)))
            return self.say(self.t.replay_speed.format(1 / REPLAY_SPEEDS[self.speed]))
        if self.b.winner is not None:
            if button == "cross":
                self.new(self.seed)
        elif button == "circle":
            self.paused = not self.paused
        elif button == "cross":
            if self.paused:
                self.play_tape()
            else:
                self.paused = True
        elif button == "r1":
            self.play_tape(until_round_ends=True)
        elif button == "l1":
            self.take_over(self.t.took_over)

    def say(self, text):
        self.toast = (text, self.clock)

    def chords(self):
        """Whether two directions held together mean a diagonal step (then a single direction
        steps when it is let go, see main)."""
        return self.b.rules.diagonal and self.tape is None

    def provoked(self, direction):
        """Who would hit the active unit if it stepped this way, and how hard."""
        n, events = step(self.b, ("move", direction), check=False)
        return [(self.who(e[1]), e[4]) for e in events if e[0] == "opportunity"]

    # --- input -----------------------------------------------------------------------------------
    def press(self, button):
        if button == "start":
            return self.reload()
        if self.playlist and self.press_playlist(button):
            return
        if self.tape is not None:
            return self.press_tape(button)
        if self.b.winner is not None or self.b.active is None:
            if button == "cross" and self.once:
                self.finished = True
            elif button == "cross":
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
            options, i, origin, when = self.target
            whens = self.whens(options[i])
            if button in ("l1", "r1") and len(whens) > 1:        # a delayed spell: when it lands
                self.target = (options, i, origin, (when + (1 if button == "r1" else -1)) % len(whens))
            elif button in STEPS and isinstance(options[i][2], tuple):  # a cell: the D-pad moves it
                (x, y), (dx, dy) = options[i][2], STEPS[button]
                j = next((k for k, o in enumerate(options) if o[1] == options[i][1]
                          and o[2] == (x + dx, y + dy)), i)
                self.target = (options, j, origin, when)
            elif button in DIRS:
                self.target = (options, (i + (1 if button in ("right", "down") else -1)) % len(options),
                               origin, when)
            elif button in ("cross", origin):
                self.apply([self.aimed()])
            elif button == "circle":
                self.mode, self.target = "idle", None
            return
        u, b = self.b.active, self.b
        if button in STEPS:
            if ("move", button) not in legal(b):
                return
            hits = self.provoked(button)
            if hits:
                self.ask(self.t.ask_provoke(hits), [("move", button)])
            else:
                self.apply([("move", button)])
        elif button in ABILITY_BUTTONS:
            k = ABILITY_BUTTONS.index(button)
            if k >= len(slots(u.spec)):
                return
            if b.acted:
                return self.say(self.t.no_action)
            names = {a.name for a in slots(u.spec)[k][1]}   # a group: choose among them too
            options = [a for a in legal(b) if a[0] == "use" and a[1] in names and len(a) == 3]
            if not options:
                return self.say(self.t.unavailable)
            self.mode, self.target = "target", (options, self.first_aim(options), button, 0)
        elif button == "l1":
            if ("dash",) in legal(b):
                self.ask(self.t.ask_dash(u.spec.move), [("dash",)])
            else:
                self.say(self.t.no_action)
        elif button == "r1":
            self.ask(self.t.ask_end(), [("end",)])

    def first_aim(self, options):
        """Where aiming starts: for a cell ability, the cell of the nearest enemy in range."""
        u = self.b.active
        foes = sorted((dist(u.pos, e.pos), e.id, e.pos) for e in self.b.units if e.side != u.side)
        for _, _, cell in foes:
            for k, o in enumerate(options):
                if o[2] == cell:
                    return k
        return next((k for k, o in enumerate(options) if o[2] == u.pos), 0)

    def spot(self, action):
        """The cell an aimed action points at."""
        return action[2] if isinstance(action[2], tuple) else self.b.unit(action[2]).pos

    def under(self, ab, cell):
        return [x for x in self.b.units if dist(x.pos, cell) <= ab.area]

    def whens(self, action):
        """When a delayed spell may land: as soon as it is ready, or after one of the allies."""
        return [None] + [a[3] for a in legal(self.b) if a[:3] == action and len(a) == 4]

    def aimed(self):
        options, i, _, when = self.target
        after = self.whens(options[i])[when]
        return options[i] if after is None else options[i] + (after,)

    def ask(self, text, actions):
        self.mode, self.prompt = "confirm", (text, actions)

    # --- time ------------------------------------------------------------------------------------
    def update(self, dt, instant=False):
        self.clock += dt
        self.timer -= dt
        while self.tape is not None and not self.paused and (self.timer <= 0 or instant):
            if self.b.winner is not None:
                break
            self.play_tape()
            self.timer = REPLAY_SPEEDS[self.speed]
            if not instant:
                break
        while (self.tape is None and self.b.winner is None and self.b.active is not None and not self.human_turn()
               and (self.timer <= 0 or instant)):
            if not self.plan:
                if self.b.active.spec.script is not None:
                    self.plan = [scripted_action(self.b)]
                    for planner in self.planners.values():
                        planner.observe(self.b, self.plan[0])
                else:
                    self.plan = list(self.planner(self.b.active.side).choose(self.b))
            self.apply([self.plan.pop(0)])
            self.timer = AGENT_STEP
            if not instant:
                break
        k = 1 if instant else min(1.0, dt * 12)
        for u in self.b.units:
            tx, ty = self.center(u.pos)
            x, y = self.pos.get(u.id, (tx, ty))
            self.pos[u.id] = (x + (tx - x) * k, y + (ty - y) * k)
        self.floaters = [f for f in self.floaters if self.clock - f[2] < 1.2]

    # --- drawing ---------------------------------------------------------------------------------
    def draw(self, s, fonts):
        big, mid, small = fonts
        b = self.b
        s.fill(BG)
        pygame.draw.rect(s, FRAME, (BX - 12, BY - 12, b.width * self.cell + 24, b.height * self.cell + 24),
                         border_radius=18)
        for y in range(b.height):
            for x in range(b.width):
                color = ROCK if (x, y) in b.blocked else (CELL_A, CELL_B)[(x + y) % 2]
                pygame.draw.rect(s, color, self.rect((x, y)), border_radius=6)
        if self.human_turn() and self.mode in ("idle", "target"):
            self.draw_backs(s)
        if self.human_turn() and self.mode == "idle":
            self.draw_reach(s)
        self.draw_attention(s)
        self.draw_casts(s)
        if self.mode == "target":
            self.draw_targeting(s, mid)
        for u in b.units:
            self.draw_unit(s, u, mid, b.active is not None and u.id == b.active.id)
        for uid, text, t0 in self.floaters:
            if uid in self.pos:
                x, y = self.pos[uid]
                _text(s, mid, text, (x, y - 34 - 30 * (self.clock - t0)), WARN, center=True)
        self.draw_panel(s, fonts)
        self.draw_log(s, small)
        if self.picking is not None:
            draw_picker(s, small, self)

    def threats(self, cell):
        """Enemies (ready to react) whose reach this cell is in."""
        u = self.b.active
        return {e.id for e in self.b.units if e.side != u.side and e.reaction
                and any(a.plain_melee for a in e.spec.abilities) and dist(e.pos, cell) == 1}

    def draw_reach(self, s):
        """Cells this turn's moves reach: dots, red where every way there draws a hit."""
        b, u = self.b, self.b.active
        seen = {(u.pos, b.mp): 0}                    # (cell, movement left) -> fewest hits
        todo = deque([(u.pos, b.mp, 0)])
        while todo:
            c, mp, hits = todo.popleft()
            for _, n, cost in ways(b, c):
                if cost > mp or not free(b, n):
                    continue
                left = len(self.threats(c) - self.threats(n)) if b.rules.opportunity and not b.slip else 0
                k = (n, mp - cost)
                if hits + left < seen.get(k, 99):
                    seen[k] = hits + left
                    todo.append((n, mp - cost, hits + left))
        best = {}
        for (c, _), h in seen.items():
            best[c] = min(h, best.get(c, 99))
        for c, h in best.items():
            if c != u.pos:
                pygame.draw.circle(s, WARN if h else TEAM[u.side], self.center(c), 5 if h else 4)

    def draw_backs(self, s):
        """When the active unit can strike from behind: each enemy's back (bright) and, if it
        knows the enemy's weak spots, the rear diagonals (pale)."""
        u = self.b.active
        blows = [a for a in u.spec.abilities if a.requires == "behind"]
        if not blows or self.b.rules.behind == "any":
            return
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for e in self.b.units:
            if e.side == u.side or (e.stabbed and all(a.once for a in blows)):
                continue                                 # it has had that blow: its back is no use
            back, diagonals = rear(e)
            cells = [(back, 150)] + ([(c, 70) for c in diagonals] if e.spec.kind in u.spec.knows else [])
            for c, alpha in cells:
                if 0 <= c[0] < self.b.width and 0 <= c[1] < self.b.height and c not in self.b.blocked:
                    pygame.draw.rect(overlay, (*BACK_C, alpha), self.rect(c), border_radius=6)
                    pygame.draw.rect(overlay, (*BACK_C, 220), self.rect(c), 2, border_radius=6)
        s.blit(overlay, (0, 0))

    def draw_attention(self, s):
        """Scripted units' attention: an arrow to whom they look at."""
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for u in self.b.units:
            t = self.b.unit(u.focus) if u.focus is not None else None
            if u.spec.script is None or t is None:
                continue
            a, z = pygame.Vector2(self.pos[u.id]), pygame.Vector2(self.pos[t.id])
            if a == z:
                continue
            d = (z - a).normalize()
            a, z = a + d * 24, z - d * 26
            pygame.draw.line(overlay, (*TEAM[u.side], 170), a, z, 3)
            side = pygame.Vector2(-d.y, d.x)
            pygame.draw.polygon(overlay, (*TEAM[u.side], 210), [z, z - d * 12 + side * 7, z - d * 12 - side * 7])
        s.blit(overlay, (0, 0))

    def draw_casts(self, s):
        """Cells a cast spell will strike at its caster's next turn (and, while aiming one, the
        area around the chosen target)."""
        cells = []
        for u in self.b.units:
            if u.casting:
                name, cell = u.casting
                cells.append((cell, u.spec.ability(name).area, 70))
        if self.mode == "target":
            options, i, _, _ = self.target
            ab = self.b.active.spec.ability(options[i][1])
            if ab.area:
                cells.append((self.spot(options[i]), ab.area, 40))
        if not cells:
            return
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for (cx, cy), r, alpha in cells:
            for x in range(cx - r, cx + r + 1):
                for y in range(cy - r, cy + r + 1):
                    if 0 <= x < self.b.width and 0 <= y < self.b.height:
                        pygame.draw.rect(overlay, (*CAST_C, alpha), self.rect((x, y)), border_radius=6)
                        pygame.draw.rect(overlay, (*CAST_C, 200), self.rect((x, y)), 2, border_radius=6)
        s.blit(overlay, (0, 0))

    def draw_targeting(self, s, font):
        options, i, _, _ = self.target
        u = self.b.active
        a = options[i]
        ab = u.spec.ability(a[1])
        if isinstance(a[2], tuple):                  # a cell: its square is drawn by draw_casts
            overlay = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(overlay, (255, 255, 255, 230), self.rect(a[2]), 3, border_radius=6)
            s.blit(overlay, (0, 0))
            for t in self.under(ab, a[2]):
                self.draw_damage(s, font, u, ab, t)
            return
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for k, a in enumerate(options):
            t = self.b.unit(a[2])
            chosen = k == i
            if chosen:
                pygame.draw.rect(overlay, (255, 255, 255, 80), self.rect(t.pos), border_radius=6)
                if t.id != u.id:
                    pygame.draw.line(overlay, (255, 255, 255, 160), self.pos[u.id], self.pos[t.id], 2)
            pygame.draw.rect(overlay, (255, 255, 255, 230 if chosen else 90), self.rect(t.pos),
                             3 if chosen else 1, border_radius=6)
        s.blit(overlay, (0, 0))
        self.draw_damage(s, font, u, ab, self.b.unit(options[i][2]))

    def draw_damage(self, s, font, u, ab, t):
        if ab.damage:
            factor = 1.0 if ab.target == "cell" else damage_factor(self.b, u, ab, t)
            dmg = int(strength(self.b, ab) * factor * stance_factor(u, ab))
            dmg -= dmg // 2 if t.guarded else 0
            dmg -= dmg // 2 if t.stance == "defense" and dmg > 1 else 0   # behind the shield
            dmg *= ab.hits
            x, y = self.pos[t.id]
            _text(s, font, f"-{dmg}", (x, y - 44), WARN, center=True)

    def draw_unit(self, s, u, font, current):
        x, y = self.pos[u.id]
        r = max(12, int(self.cell * 0.34))
        if current:
            pulse = r + 6 + 2 * abs(((self.clock * 2) % 2) - 1)
            pygame.draw.circle(s, WHITE, (x, y), pulse, 3)
        fx, fy = u.facing                           # where it looks: a wedge on the rim
        n = math.hypot(fx, fy)
        fx, fy = fx / n, fy / n
        tip = (x + fx * (r + 12), y + fy * (r + 12))
        side = (-fy * 10, fx * 10)
        base = (x + fx * (r - 4), y + fy * (r - 4))
        wedge = [tip, (base[0] + side[0], base[1] + side[1]), (base[0] - side[0], base[1] - side[1])]
        pygame.draw.polygon(s, TEAM[u.side], wedge)
        pygame.draw.polygon(s, INK, wedge, 2)
        pygame.draw.circle(s, TEAM[u.side], (x, y), r)
        pic = icon(u.spec.kind, max(1, int(self.cell * 0.9) // ICON_SIZE))
        if pic is not None:                          # its pixel icon, else the first letter
            s.blit(pic, pic.get_rect(center=(int(x), int(y) - 2)))
        else:
            _text(s, font, self.who(u.id)[0], (x, y), INK, center=True, middle=True)
        if u.guarded:
            pygame.draw.circle(s, GUARD_C, (x + r - 2, y - r + 2), 7)
        if u.casting:
            pygame.draw.circle(s, CAST_C, (x - r + 2, y - r + 2), 7)
        if u.held or u.dazed or u.repents:           # sits and listens (filled), or still repents
            pygame.draw.circle(s, SPIRIT_C, (x + r - 2, y + r - 2), 6, 0 if u.held else 2)
        if not u.taunt_open:                         # fell for a challenge: not again till the sword
            pygame.draw.circle(s, DIM, (x - r + 2, y + r - 2), 6, 2)
            pygame.draw.line(s, DIM, (x - r - 2, y + r + 2), (x - r + 6, y + r - 6), 2)
        if u.stance == "defense":                    # a shield on the left, its strength below
            pygame.draw.rect(s, SHIELD_C, (x - r - 10, y - 8, 8, 16), border_radius=3)
        elif u.stance == "attack":
            pygame.draw.polygon(s, ATTACK_C, [(x - r - 12, y), (x - r - 4, y - 7), (x - r - 4, y + 7)])
        _bar(s, (x - r, y + r + 2, 2 * r, 5), u.hp / u.spec.hp, HP_C)
        if u.spec.stances:                           # the blow level: a pip a level, lit as it rises
            n, w = u.spec.levels, 2 * r // max(1, u.spec.levels)
            for k in range(n):
                pygame.draw.rect(s, ATTACK_C if k < u.level else DIM, (x - r + k * w, y - r - 8, w - 2, 4))
        if u.spec.fear:                              # spirit under health, for those who can break
            _bar(s, (x - r, y + r + 8, 2 * r, 4), u.spirit / u.spec.nerve, SPIRIT_C)

    def draw_panel(self, s, fonts):
        big, mid, small = fonts
        t, b = self.t, self.b
        x = BX + b.width * self.cell + 40
        y = BY - 8
        _text(s, big, t.round.format(b.round), (x, y), WHITE)
        u = b.active
        if u is not None and b.winner is None:
            note = t.your_turn if self.human_turn() else t.thinking
            if self.tape is not None:
                note = t.replay_note.format(self.cursor, len(self.tape)) + (t.paused if self.paused else "")
            _text(s, small, note, (x + 190, y + 10), GREY)
        y += 40
        head = " · ".join(filter(None, (self.scenario, self.stats)))
        if self.playlist:                            # which log of the folder this is
            head = f"{self.at + 1}/{len(self.playlist)}  {Path(self.playlist[self.at]).stem}"
        _text(s, small, head[:60], (x, y), DIM)
        y += 20
        r = b.rules
        rules = t.rules_line.format(o=t.yes if r.opportunity else t.no,
                                    u=t.behind_rule[r.behind], d=t.yes if r.dash else t.no)
        if r.diagonal:
            rules += " · " + t.diagonal_rule
        if b.power:
            rules += " · " + t.power.format(b.power)
        for line in _wrap(small, rules, W - x - 14):
            _text(s, small, line, (x, y), DIM)
            y += 20
        y += 10
        if b.winner is not None or u is None:
            return
        _text(s, small, t.queue, (x, y + 2), GREY)
        qx = x + small.size(t.queue)[0] + 18
        for i, uid in enumerate(b.queue):
            q = b.unit(uid)
            pygame.draw.circle(s, TEAM[q.side], (qx, y + 10), 11, 0 if i == 0 else 2)
            _text(s, small, self.who(uid)[0], (qx, y + 10), INK if i == 0 else TEAM[q.side],
                  center=True, middle=True)
            qx += 28
        y += 34
        _text(s, mid, self.who(u.id), (x, y), TEAM[u.side])
        y += 32
        gauges = [(t.hp, u.hp, u.spec.hp, HP_C)]
        if u.spec.fear:
            gauges.append((t.spirit, round(u.spirit, 1), round(u.spec.nerve, 1), SPIRIT_C))
        if u.spec.stances:
            gauges.append((t.level, u.level, u.spec.levels, ATTACK_C))
        for label, value, top, color in gauges + [(t.moves, b.mp / 2, u.spec.move, MOVE_C)]:
            _text(s, small, label, (x, y), GREY)
            _bar(s, (x + 100, y + 4, 140, 8), min(1, value / top), color)
            _text(s, small, f"{value:g}/{top}", (x + 250, y), WHITE)
            y += 22
        status = t.action_used if b.acted else t.action_free
        if u.guarded:
            status += f", {t.guarded}"
        if u.casting:
            status += ", " + t.casting.format(self.word(u.casting[0]))
            if u.cast_left > 1:
                status += " " + t.cast_left.format(u.cast_left - 1)
            if u.cast_after is not None:
                status += " " + t.cast_after.format(self.who(u.cast_after))
        if u.spec.stances:
            status += ", " + t.stances[u.stance]
        if any(a.group == "trick" for a in u.spec.abilities):
            status += ", " + (t.trick_ready if u.trick else t.trick_spent)
        if u.cooling:
            status += ", " + t.cooling.format(
                ", ".join(self.word(a.name) for a in u.spec.abilities if a.cooldown))
        _text(s, small, status, (x, y), GUARD_C if u.guarded else GREY)
        y += 22
        if u.spec.knows:
            known = ", ".join(self.word(k) for k in u.spec.knows)
            _text(s, small, f"{t.knows}: {known}", (x, y), BACK_C)
            y += 22
        y += 8
        for k, (key, group) in enumerate(slots(u.spec)):
            ok = not b.acted and any(o[0] == "use" and o[1] in {a.name for a in group}
                                     for o in legal(b))
            _glyph(s, small, ABILITY_BUTTONS[k], (x + 10, y + 9))
            single = len(group) == 1
            _text(s, small, self.word(key) if single else t.groups.get(key, key), (x + 28, y),
                  WHITE if ok else DIM)
            y += 20
            lines = [] if single else [t.group_notes.get(key, "")]
            lines += [t.describe(a, b.power) if single else f"{self.word(a.name)}: {t.describe(a, b.power)}"
                      for a in group]
            for text in lines:
                for line in _wrap(small, text, W - x - 42):
                    _text(s, small, line, (x + 28, y), GREY if ok else DIM)
                    y += 18
            y += 4
        y += 6
        if self.mode in ("confirm", "target") and self.human_turn():
            if self.mode == "confirm":
                text = self.prompt[0]
            else:
                options, i, _, _ = self.target
                a = self.aimed()
                if isinstance(a[2], tuple):
                    hit = [self.who(x.id) for x in self.under(u.spec.ability(a[1]), a[2])]
                    text = f"{self.word(a[1])}: {t.under.format(', '.join(hit) if hit else t.nobody)}"
                else:
                    text = f"{self.word(a[1])} » {self.who(a[2])}  ({i + 1}/{len(options)})"
                if len(self.whens(a[:3])) > 1:
                    text += ", " + (t.cast_after.format(self.who(a[3])) if len(a) > 3 else t.cast_ready)
            box = pygame.Rect(x - 10, y, W - x - 8, 84)
            pygame.draw.rect(s, FRAME, box, border_radius=10)
            pygame.draw.rect(s, WHITE, box, 2, border_radius=10)
            for j, line in enumerate(_wrap(small, text, box.width - 20)[:2]):
                _text(s, small, line, (x, y + 8 + j * 20), WHITE)
            _glyph(s, small, "cross", (x + 10, y + 64))
            _text(s, small, t.confirm, (x + 26, y + 55), GREY)
            _glyph(s, small, "circle", (x + 150, y + 64))
            _text(s, small, t.cancel, (x + 166, y + 55), GREY)

    def draw_log(self, s, small):
        x, y = BX, BY + self.b.height * self.cell + 18
        if self.b.winner is not None:                # the end of the battle, where the notes go
            won = self.t.won[self.b.winner]
            _text(s, small, won, (x, y), TEAM[self.b.winner])
            _text(s, small, self.t.playlist_end if self.playlist else
                  self.t.back_to_world if self.once else self.t.new_battle,
                  (x + small.size(won)[0] + 24, y), GREY)
        elif self.toast and self.clock - self.toast[1] < 3:
            _text(s, small, self.toast[0][:110], (x, y), WARN)
        y += 26
        lines = self.log[-5:]
        for i, line in enumerate(lines):
            _text(s, small, line, (x, y + i * 21), WHITE if i == len(lines) - 1 else GREY)
        cx = BX + self.b.width * self.cell + 40
        cy = H - len(self.t.controls) * 22 - 14
        for k, (g, label, key) in enumerate(self.t.controls):
            _glyph(s, small, g, (cx + 12, cy + k * 22 + 8))
            _text(s, small, label, (cx + 40, cy + k * 22), GREY)
            _text(s, small, key, (W - 14 - small.size(key)[0], cy + k * 22), DIM)


# --- small drawing helpers ----------------------------------------------------------------------
def draw_picker(s, small, screen):
    """The list of the folder's logs, over the board: the chosen one in white."""
    n, at = len(screen.playlist), screen.picking
    first = max(0, min(n - PICK_ROWS, at - PICK_ROWS // 2))
    box = pygame.Rect(BX + 20, BY + 20, BOARD_W - 140, 60 + PICK_ROWS * 24)
    pygame.draw.rect(s, FRAME, box, border_radius=12)
    pygame.draw.rect(s, WHITE, box, 2, border_radius=12)
    _text(s, small, screen.t.pick_title.format(at + 1, n), (box.x + 16, box.y + 12), GREY)
    for k in range(first, min(n, first + PICK_ROWS)):
        mark = "> " if k == at else "   "
        color = WHITE if k == at else (GUARD_C if k == screen.at else GREY)
        _text(s, small, (mark + screen.log_title(k))[:84], (box.x + 16, box.y + 44 + (k - first) * 24), color)



def _text(s, font, text, pos, color=WHITE, center=False, middle=False):
    img = font.render(text, True, color)
    x, y = pos
    if center:
        x -= img.get_width() / 2
    if middle:
        y -= img.get_height() / 2
    s.blit(img, (x, y))


def _wrap(font, text, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if font.size(trial)[0] > width and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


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
    else:                                          # l1 r1 l2 r2 start
        box = pygame.Rect(0, 0, 30 if kind == "start" else 26, 16)
        box.center = (x + 3, y)
        pygame.draw.rect(s, (190, 196, 192), box, 2, border_radius=5)
        label = "OPT" if kind == "start" else kind.upper()
        _text(s, font, label, box.center, (190, 196, 192), center=True, middle=True)


# --- main -----------------------------------------------------------------------------------------
class Buttons:
    """Keyboard and pad events as the screen's logical buttons: `feed(event, screen)` presses
    them on anything with `press(name)` and `chords()`. Triggers are axes and fire once per
    pull; two directions held together are a diagonal step where the screen takes chords (a
    single direction then steps when it is let go)."""

    def __init__(self):
        from pygame._sdl2 import controller
        controller.init()
        self.controller = controller
        self.pads = [controller.Controller(i) for i in range(controller.get_count())
                     if controller.is_controller(i)]
        self.held = set()                          # triggers pulled
        self.pressed, self.chorded = [], set()     # directions held; those spent on a diagonal

    def clear(self):
        self.pressed.clear()
        self.chorded.clear()

    def down(self, game, name):
        if not game.chords():
            return game.press(name)
        other = next((d for d in self.pressed if (d in ("up", "down")) != (name in ("up", "down"))), None)
        self.pressed.append(name)
        if other:                                  # two at once: a diagonal step
            v, h = (other, name) if other in ("up", "down") else (name, other)
            self.chorded.update((other, name))
            game.press(f"{v}_{h}")

    def up(self, game, name):
        if name not in self.pressed:
            return
        self.pressed.remove(name)
        if name in self.chorded:
            self.chorded.discard(name)
        else:                                      # let go alone: a straight step
            game.press(name)

    def feed(self, e, game):
        if e.type == pygame.KEYDOWN and e.key in KEYS and KEYS[e.key] in DIRS:
            self.down(game, KEYS[e.key])
        elif e.type == pygame.KEYUP and e.key in KEYS and KEYS[e.key] in DIRS:
            self.up(game, KEYS[e.key])
        elif e.type == pygame.KEYDOWN and e.key in KEYS:
            game.press(KEYS[e.key])
        elif e.type == pygame.CONTROLLERDEVICEADDED:
            self.pads.append(self.controller.Controller(e.device_index))
        elif e.type == pygame.CONTROLLERBUTTONDOWN and e.button in PAD and PAD[e.button] in DIRS:
            self.down(game, PAD[e.button])
        elif e.type == pygame.CONTROLLERBUTTONUP and e.button in PAD and PAD[e.button] in DIRS:
            self.up(game, PAD[e.button])
        elif e.type == pygame.CONTROLLERBUTTONDOWN and e.button in PAD:
            game.press(PAD[e.button])
        elif e.type == pygame.CONTROLLERAXISMOTION and e.axis in TRIGGERS:
            name = TRIGGERS[e.axis]
            if e.value > 16000 and name not in self.held:
                self.held.add(name)
                game.press(name)
            elif e.value < 8000:
                self.held.discard(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", help="a scenario from tactics/data/; with no scenario, arena, preset or log "
                                       "named, a menu offers the pairs, their enemies and the numbers")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--watch", action="store_true", help="the planner plays every unscripted unit")
    ap.add_argument("--ai", default="", help="unit kinds the planner plays, e.g. rogue")
    ap.add_argument("--depth", type=int, default=1, help="planner depth (1 = greedy)")
    ap.add_argument("--mcts", type=int, default=0, help="MCTS iterations per turn instead of the planner")
    ap.add_argument("--arena", help="a demo arena from tactics/demo/arenas/ instead of --scenario")
    ap.add_argument("--stats", help="a stat preset from tactics/demo/stats/ (an arena's own by default)")
    ap.add_argument("--control", default="", help="who plays whom: troll=human,rogue=agent,heroes=agent")
    ap.add_argument("--set", default="", help="overrides on top of the preset: wolf.grief=1,wolf.script=steady")
    ap.add_argument("--endure", action="store_true",
                    help="agents play like the stall finder: staying alive is all that counts")
    ap.add_argument("--replay", help="play back a battle log, or browse a folder of them (runs/battles/, "
                                     "tactics/demo/logs/): L2 / R2 the one before / the next, Triangle a list")
    ap.add_argument("--lang", default=DEFAULT)
    ap.add_argument("--shot", help="save a screenshot after --keys and exit (headless)")
    ap.add_argument("--keys", default="", help="buttons to press first, e.g. right,square,cross")
    args = ap.parse_args()
    if args.shot:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Wayfarer: battle")
    fonts = (pygame.font.Font(None, 40), pygame.font.Font(None, 30), pygame.font.Font(None, 24))
    playlist = ()
    if args.replay and Path(args.replay).is_dir():     # a folder of logs to browse
        playlist = sorted(Path(args.replay).glob("*.json"))
        if not playlist:
            sys.exit(f"{args.replay}: no logs (*.json) there")
    log_dir = None if args.shot else replay.RUNS / "battles"
    menu = None
    if not (args.scenario or args.arena or args.stats or args.replay):   # nothing named: ask
        from game.battle_menu import BattleMenu
        game = menu = BattleMenu(args.lang)
        menu.watch = args.watch
    else:
        game = BattleScreen(args.scenario or "knight_rogue_vs_troll", args.seed, args.watch,
                            filter(None, args.ai.split(",")), args.depth, args.lang, args.mcts, args.arena,
                            args.stats, args.control, args.endure, args.replay, log_dir, args.set, playlist)

    def chosen():
        """The battle picked in the menu, once Cross is pressed there (else whatever is on)."""
        if game is not menu or not menu.done:
            return game
        pick, menu.done = menu.done, None
        print(menu.command(), flush=True)
        return BattleScreen("knight_rogue_vs_troll", args.seed, pick["watch"], (), args.depth, args.lang,
                            args.mcts, None, pick["stats"], "", args.endure, None, log_dir, pick["sets"])

    if args.shot:
        game.update(0, instant=True)
        for key in filter(None, args.keys.split(",")):
            game.press(key)
            game = chosen()
            game.update(0, instant=True)
        game.clock = 0.0
        game.draw(screen, fonts)
        pygame.image.save(screen, args.shot)
        return

    pad = Buttons()

    clock = pygame.time.Clock()
    while True:
        dt = clock.tick(60) / 1000
        for e in pygame.event.get():
            leave = (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE
                     or e.type == pygame.CONTROLLERBUTTONDOWN and e.button == pygame.CONTROLLER_BUTTON_BACK)
            if leave and menu and game is not menu:         # from a battle back to the menu
                game.save_log()
                game = menu
                pad.clear()
                continue
            if e.type == pygame.QUIT or leave and e.type == pygame.KEYDOWN:
                game.save_log()
                pygame.quit()
                return
            pad.feed(e, game)
        game = chosen()
        game.update(dt)
        game.draw(screen, fonts)
        pygame.display.flip()


if __name__ == "__main__":
    sys.exit(main())
