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
class EquipmentLine:
    """Um equipamento (ou um grupo de iguais) com tudo o que as telas mostram.

    O texto em português é montado na interface; aqui só ficam os dados.
    """

    equipment: Equipment  # o primeiro do grupo (é o que se equipa ou remove)
    count: int  # quantos iguais (mesmo item e rank) a pessoa tem neste grupo
    name: str  # nome do jogo, em inglês
    monster: str  # nome do monstro para mostrar entre parênteses ("" = não mostra)
    emoji: str  # emoji do monstro no Discord ("" = sem emoji)
    type_name: str | None  # tipo da arma; None para armadura
    type_short: str
    tier: int
    rank: int
    starter: bool
    equipped: bool
    damage: int = 0  # arma
    attribute: str = ""  # arma
    hp: int = 0  # armadura
    defense: int = 0  # armadura
    type_key: str = ""  # arma: chave do tipo (para o ícone)

    @property
    def is_weapon(self) -> bool:
        return self.type_name is not None


@dataclass(frozen=True, slots=True)
class WeaponInfo:
    equipment_id: int
    name: str
    monster: str
    emoji: str
    type_key: str
    type_name: str
    type_short: str
    style: str  # Bloqueio, Esquiva ou Equilibrado
    tier: int
    rank: int
    attribute: str
    damage: int  # o "Poder" da ficha: dano de um golpe de 100%, antes do fator da arma
    starter: bool


@dataclass(frozen=True, slots=True)
class ArmorInfo:
    equipment_id: int
    name: str
    monster: str
    emoji: str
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
    bag: tuple["BagLine", ...] = ()  # só os itens que estão na bolsa
    history: "HuntTotals | None" = None  # contagem das caçadas (None: nenhuma ainda)


@dataclass(frozen=True, slots=True)
class HuntTotals:
    """Resumo do histórico para a ficha: total, vitórias e o monstro mais caçado."""

    hunts: int
    victories: int
    top_monster: str  # nome do monstro com mais vitórias ("" se nenhuma vitória)
    top_victories: int
    top_emoji: str = ""


@dataclass(frozen=True, slots=True)
class EquipResult:
    """O que mudou ao equipar: a linha do equipamento e a ficha antes e depois."""

    line: EquipmentLine
    before: HunterSheet
    after: HunterSheet


@dataclass(frozen=True, slots=True)
class StockLine:
    key: str
    name: str
    quantity: int
    monster: str = ""  # só materiais
    game_rank: str = ""
    level: int = 0
    emoji: str = ""


@dataclass(frozen=True, slots=True)
class BagLine:
    key: str
    name: str
    wanted: int
    limit: int
    in_stock: int
