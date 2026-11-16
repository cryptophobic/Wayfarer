"""Turn-based tactical combat (tempo_system.md). Pure logic, no pygame."""
from .core import (ActionSpec, Battle, Pending, Unit, UnitSpec, legal, new_battle, step)  # noqa: F401
