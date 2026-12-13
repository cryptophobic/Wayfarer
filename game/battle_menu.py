"""The start menu of the battle screen (`python -m game.battle` with nothing named): pick a hero
pair and whom they fight, or any other stat preset, who plays the heroes, and the numbers to try.

Every number shown is what the preset plays with (tactics/data/ plus the preset's own `set`);
Left / Right change it and the changed ones become the battle's `--set`. The line at the bottom
is the command that starts the same battle without the menu.

Buttons: Up / Down a row, Left / Right the value, L1 / R1 a page, Triangle the numbers back to
their defaults, Cross start. In the battle, Esc or the pad's Share comes back here.
"""
import pygame

from game.battle import BG, DIM, FRAME, GREY, GUARD_C, H, W, WHITE, _text, _wrap
from tactics.config import DEMO, build, load, load_arena, load_stats
from tactics.script import SCRIPTS

from .text import BATTLE_LANGUAGES, DEFAULT

PAIRS = (("gart_rhen", ("knight", "rogue")), ("gart_eli", ("knight", "monk")),
         ("gart_kael", ("knight", "mage")), ("rhen_eli", ("rogue", "monk")),
         ("kael_rhen", ("mage", "rogue")), ("eli_kael", ("monk", "mage")))
FOES = ("wolves", "wolves_open", "wolves_five", "wolves_bear", "guards", "robbers", "brigands", "wolves_four", "yardstick", "wolves_split")   # the order offered
UNIT_FIELDS = ("hp", "spirit", "move", "initiative", "levels", "bonus", "fear", "grief", "script")
STANCE_FIELDS = ("levels", "bonus")                # only for a unit with stances
TENS = {"hp", "spirit", "grief", "damage", "calm", "fade"}   # numbers kept in tens: a press is 10
ABILITY_FIELDS = ("damage", "hits", "range", "area", "calm", "fade", "hold", "renew", "taunt", "cooldown")
FLOATS = {"fear", "surge", "bonus"}
SCRIPT_CHOICE = tuple(k for k in SCRIPTS if k != "tactician")
ROWS = 17                                          # rows of the list on the screen at once


class BattleMenu:
    def __init__(self, lang=DEFAULT):
        self.t = BATTLE_LANGUAGES[lang]()
        self.cfg = load()
        names = sorted(p.stem for p in (DEMO / "stats").glob("*.json"))
        self.foes = {pair: [f for f in FOES if f"{pair}_{f}" in names] for pair, _ in PAIRS}
        paired = {f"{pair}_{f}" for pair, fs in self.foes.items() for f in fs}
        self.others = [None] + [n for n in names if n not in paired]
        self.pair, self.foe, self.other, self.watch = 0, {pair: 0 for pair, _ in PAIRS}, 0, False
        self.changed = {}                          # 'unit.field' / 'ability.field' -> the value to try
        self.at, self.done, self._numbers = 0, None, {}

    # --- what is chosen ----------------------------------------------------------------------------
    def preset(self):
        if self.others[self.other]:
            return self.others[self.other]
        pair = PAIRS[self.pair][0]
        return f"{pair}_{self.foes[pair][self.foe[pair]]}"

    def battle(self):
        """The chosen preset as it would start: (cfg, the battle)."""
        name = self.preset()
        if name not in self._numbers:
            cfg, key, _ = load_arena(load(), load_stats(name)["arena"], name)
            b = build(cfg, key)
            numbers, seen = [("place.power", b.power, self.t.menu_place)], set()
            for u in sorted(b.units, key=lambda u: (u.side, u.id)):
                spec = u.spec
                if spec.kind in seen:
                    continue
                seen.add(spec.kind)
                for f in UNIT_FIELDS:
                    v = getattr(spec, f)
                    shown = spec.stances if f in STANCE_FIELDS else (
                        f in ("hp", "move", "initiative") or v and u.side)
                    if shown:
                        numbers.append((f"{spec.kind}.{f}", v, cfg.word(spec.kind, self.t.lang)))
                for a in spec.abilities:
                    if a.name in seen:
                        continue
                    seen.add(a.name)
                    for f in ABILITY_FIELDS:
                        v = getattr(a, f)
                        if f == "hits" and v == 1 or f == "range" and a.target == "self":
                            continue                       # nothing to tune there
                        if v or f == "cooldown" and a.delay or f == "renew" and a.hold:
                            numbers.append((f"{a.name}.{f}", v, cfg.word(a.name, self.t.lang)))
            numbers.sort(key=lambda n: not n[0].endswith((".cooldown", ".renew")))   # the rules being tried on top
            self._numbers[name] = (cfg, b, numbers)
        return self._numbers[name]

    def numbers(self):
        return self.battle()[2]

    def sets(self):
        """The changed numbers of this battle as a --set string."""
        defaults = {k: v for k, v, _ in self.numbers()}
        return ",".join(f"{k}={v}" for k, v in self.changed.items() if k in defaults and v != defaults[k])

    def command(self):
        bits = ["python -m game.battle", f"--stats {self.preset()}"]
        if self.sets():
            bits.append(f"--set {self.sets()}")
        if self.watch:
            bits.append("--watch")
        return " ".join(bits)

    def rows(self):
        """[(kind, key)]: the four choices, then the numbers."""
        return [("pair", None), ("foe", None), ("other", None), ("plays", None)] + \
               [("number", k) for k, _, _ in self.numbers()]

    # --- buttons -----------------------------------------------------------------------------------
    def press(self, button):
        rows = self.rows()
        if button in ("up", "down"):
            self.at = (self.at + (1 if button == "down" else -1)) % len(rows)
        elif button in ("l1", "r1"):
            self.at = max(0, min(len(rows) - 1, self.at + (ROWS if button == "r1" else -ROWS)))
        elif button in ("left", "right"):
            self.turn(rows[self.at], 1 if button == "right" else -1)
            self.at = min(self.at, len(self.rows()) - 1)
        elif button == "triangle":
            self.changed = {}
        elif button == "cross":
            self.done = {"stats": self.preset(), "sets": self.sets(), "watch": self.watch}

    def turn(self, row, d):
        kind, key = row
        pair = PAIRS[self.pair][0]
        if kind == "pair":
            self.pair, self.other = (self.pair + d) % len(PAIRS), 0
        elif kind == "foe":
            self.foe[pair], self.other = (self.foe[pair] + d) % len(self.foes[pair]), 0
        elif kind == "other":
            self.other = (self.other + d) % len(self.others)
        elif kind == "plays":
            self.watch = not self.watch
        else:
            default = next(v for k, v, _ in self.numbers() if k == key)
            v, field = self.changed.get(key, default), key.split(".")[1]
            if field == "script":
                v = SCRIPT_CHOICE[(SCRIPT_CHOICE.index(v) + d) % len(SCRIPT_CHOICE)]
            elif field in FLOATS or key == "place.power" and isinstance(default, float):
                step = 0.05 if field == "bonus" else 0.1
                v = max(0.0, round(v + d * step, 2))
            else:
                step = 10 if field in TENS else 1
                v = max(step if field in ("hp", "move", "levels") else 0, v + d * step)
            self.changed[key] = v

    # the main loop treats the menu like a battle screen
    def update(self, dt, instant=False):
        pass

    def chords(self):
        return False

    def save_log(self):
        pass

    # --- drawing -----------------------------------------------------------------------------------
    def value(self, row):
        """(label, value, changed, live) of a row."""
        kind, key = row
        t, pair = self.t, PAIRS[self.pair][0]
        paired = not self.others[self.other]
        if kind == "pair":
            return t.menu_pair, t.menu_and.join(self.cfg.word(k, t.lang) for k in PAIRS[self.pair][1]), False, paired
        if kind == "foe":
            f = self.foes[pair][self.foe[pair]]
            return t.menu_foe, t.menu_foes.get(f, f), False, paired
        if kind == "other":
            return t.menu_other, self.others[self.other] or t.menu_none, False, True
        if kind == "plays":
            return t.menu_plays, t.menu_agent if self.watch else t.menu_you, False, True
        default, title = next((v, w) for k, v, w in self.numbers() if k == key)
        v = self.changed.get(key, default)
        text = f"{v}" if v == default else f"{v}   {t.menu_was.format(default)}"
        return f"{title} · {key}", text, v != default, True

    def draw(self, s, fonts):
        big, font, small = fonts
        t, rows = self.t, self.rows()
        s.fill(BG)
        _text(s, big, t.menu_title, (40, 28))
        _text(s, small, t.menu_help, (40, 72), GREY)
        box = pygame.Rect(28, 108, 760, 30 + (ROWS + 1) * 28)
        pygame.draw.rect(s, FRAME, box, border_radius=12)
        first = max(0, min(len(rows) - ROWS, self.at - ROWS // 2))
        for k in range(first, min(len(rows), first + ROWS)):
            label, value, changed, live = self.value(rows[k])
            y = box.y + 18 + (k - first) * 28 + (10 if k >= 4 else 0)
            here = k == self.at
            color = (GUARD_C if changed else WHITE if here else GREY) if live else DIM
            _text(s, small, ("> " if here else "   ") + label, (box.x + 16, y), WHITE if here and live else color)
            _text(s, small, ("<  " + value + "  >") if here else value, (box.x + 430, y), color)
        if len(rows) > ROWS:
            _text(s, small, t.menu_more.format(first + 1, min(len(rows), first + ROWS), len(rows)),
                  (box.x + 16, box.bottom - 26), DIM)
        # the battle that is chosen
        x, y = box.right + 28, box.y + 8
        _text(s, font, self.preset(), (x, y))
        y += 40
        cfg, b, _ = self.battle()
        for side in (0, 1):
            kinds = [u.spec.kind for u in b.units if u.side == side]
            for kind in dict.fromkeys(kinds):
                spec = next(u.spec for u in b.units if u.spec.kind == kind)
                n = kinds.count(kind)
                line = cfg.word(kind, t.lang) + (f" × {n}" if n > 1 else "")
                _text(s, small, line, (x, y), WHITE if side == 0 else GUARD_C)
                _text(s, small, t.menu_unit.format(spec.hp, spec.move, spec.initiative), (x + 150, y), GREY)
                y += 26
            y += 10
        _text(s, small, t.menu_command, (x, y + 8), DIM)
        for k, line in enumerate(_wrap(small, self.command(), W - x - 28)):
            _text(s, small, line, (x, y + 34 + k * 24), GREY)
        _text(s, small, t.menu_keys, (40, H - 40), DIM)
