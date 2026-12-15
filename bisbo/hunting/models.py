"""Estruturas de dados do Monster Hunting."""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Hunter:
    user_id: int
    level: int
    xp: int
    weapon_id: int | None
    armor_id: int | None
    created_at: datetime

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> Hunter:
        return cls(**{field.name: record[field.name] for field in fields(cls)})


@dataclass(frozen=True, slots=True)
class Equipment:
    id: int
    user_id: int
    kind: str  # weapon ou armor
    item_key: str
    rank: int
    obtained_at: datetime

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> Equipment:
        return cls(**{field.name: record[field.name] for field in fields(cls)})


@dataclass(frozen=True, slots=True)
class WeaponInfo:
    equipment_id: int
    name: str
    type_key: str
    type_name: str
    type_short: str
    tier: int
    rank: int
    attribute: str
    damage: int
    starter: bool


@dataclass(frozen=True, slots=True)
class ArmorInfo:
    equipment_id: int
    name: str
    tier: int
    rank: int
    hp: int
    defense: int
    resists: tuple[str, ...]
    weak: tuple[str, ...]
    starter: bool


@dataclass(frozen=True, slots=True)
class HunterSheet:
    """Tudo o que a ficha (/hunter profile view) mostra."""

    hunter: Hunter
    xp_needed: int
    weapon: WeaponInfo | None
    armor: ArmorInfo | None
    max_hp: int
    defense_percent: int
    region_tiers: dict[str, int]
    equipment_count: int
    material_count: int


@dataclass(frozen=True, slots=True)
class StockLine:
    key: str
    name: str
    quantity: int
    monster: str = ""  # só materiais
    game_rank: str = ""
    level: int = 0


@dataclass(frozen=True, slots=True)
class BagLine:
    key: str
    name: str
    wanted: int
    limit: int
    in_stock: int
