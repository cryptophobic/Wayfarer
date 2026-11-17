"""Unit specs as data. First guesses from hypothesis/knight_rouge_vs_troll.md, to be tested by agents."""
from tactics.core import Attack, UnitSpec

KNIGHT = UnitSpec("knight", hp=100, move=3, initiative=10, guard=True,
                  attacks=(Attack("sword", 18),))
ROGUE = UnitSpec("rogue", hp=45, move=5, initiative=15,
                 attacks=(Attack("bow", 8, range=5), Attack("backstab", 32, backstab=True)))
TROLL = UnitSpec("troll", hp=160, move=3, initiative=8,
                 attacks=(Attack("club", 22),))

SPECS = {s.kind: s for s in (KNIGHT, ROGUE, TROLL)}
