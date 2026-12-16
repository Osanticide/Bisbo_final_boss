"""Motor de turnos do Monster Hunting (sem Discord)."""

from .core import (
    Choice,
    EngineError,
    Loadout,
    can_act,
    choices,
    default_action,
    monster_damage_unit,
    monster_hp,
    new_combat,
    resolve_turn,
)
from .model import Combat, Event, TurnResult

__all__ = [
    "Choice",
    "Combat",
    "EngineError",
    "Event",
    "Loadout",
    "TurnResult",
    "can_act",
    "choices",
    "default_action",
    "monster_damage_unit",
    "monster_hp",
    "new_combat",
    "resolve_turn",
]
