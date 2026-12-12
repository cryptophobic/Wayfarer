"""The one place the lab takes the game's engine from.

The engine is the `tactics` package of this project (pure and deterministic: `legal(b)`,
`step(b, a)`, scripted enemies). The lab imports it and never copies it, so it always measures
the rules and the numbers as they are in the game.
"""
from tactics import config, core, script  # noqa: F401
from tactics.agents import Planner, advance, standing  # noqa: F401
from tactics.core import STEPS, legal, step  # noqa: F401
from tactics.mcts import MCTS  # noqa: F401
