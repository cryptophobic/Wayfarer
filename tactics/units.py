"""Units as data (stats and actions). The numbers are first guesses for agents to test."""
from .core import ActionSpec as A, UnitSpec as U

SPECS = {s.kind: s for s in (
    # the hero from the tempo_system.md examples: Stamina 120, Tempo 50, heavy attack 100
    U("hero", hp=24, stamina=120, tempo=50, poise=8, actions=(
        A("jab", work=30, dmg=3, poise_dmg=2),
        A("heavy", work=100, dmg=10, poise_dmg=6))),
    # slow and strong: its sweep goes beyond its Tempo, so it's telegraphed
    U("knight", hp=30, stamina=120, tempo=70, poise=10, weight=2, actions=(
        A("strike", work=50, dmg=6, poise_dmg=3),
        A("sweep", work=120, area="around", dmg=12, poise_dmg=8))),
    # low Tempo: stings within its Tempo and gives the enemy little time
    U("rogue", hp=16, stamina=80, tempo=30, poise=4, actions=(
        A("sting", work=30, dmg=3, poise_dmg=2),)),
    U("wolf", hp=12, stamina=120, tempo=60, poise=4, actions=(
        A("bite", work=40, dmg=3, poise_dmg=2),
        A("leap", work=110, area="line3", dmg=5, poise_dmg=4))),
)}
