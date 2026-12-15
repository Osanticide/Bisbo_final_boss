"""Serviço do Monster Hunting: junta o catálogo, as regras e o banco.

Entrega MH1: ficha do caçador, inventário, equipar e bolsa, mais os comandos
de teste do dono do bot. A caçada (motor de combate) chega na MH2.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.models import (
    ArmorInfo,
    BagLine,
    Equipment,
    Hunter,
    HunterSheet,
    StockLine,
    WeaponInfo,
)
from bisbo.hunting.repository import HuntingRepository

log = logging.getLogger(__name__)


class HuntingError(Exception):
    """Erro esperado. key é o texto em hunting.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


@dataclass(frozen=True, slots=True)
class EquipmentLine:
    """Um equipamento com o que as listas precisam (o texto é montado na interface)."""

    equipment: Equipment
    name: str
    type_name: str | None  # tipo da arma; None para armadura
    tier: int
    rank: int
    starter: bool
    equipped: bool = False


@dataclass(frozen=True, slots=True)
class StockChoice:
    key: str
    name: str
    is_item: bool
    monster: str = ""
    game_rank: str = ""
    level: int = 0


class HuntingService:
    def __init__(self, catalog: HuntingCatalog, repository: HuntingRepository):
        self.catalog = catalog
        self._repository = repository

    # --- ficha -----------------------------------------------------------------------------------

    async def get_hunter(self, user_id: int) -> Hunter | None:
        return await self._repository.get_hunter(user_id)

    async def require_hunter(self, user_id: int) -> Hunter:
        hunter = await self._repository.get_hunter(user_id)
        if hunter is None:
            raise HuntingError("no_hunter")
        return hunter

    async def create(self, user_id: int, type_key: str) -> HunterSheet:
        if type_key not in self.catalog.weapon_types:
            raise HuntingError("unknown_weapon_type")

        async with self._repository.transaction() as connection:
            created = await self._repository.create_hunter(
                connection,
                user_id,
                weapon_key=self.catalog.starter_weapon(type_key).key,
                armor_key=self.catalog.starter_armor().key,
                region=rules.REGION_WILDS,
            )
        if not created:
            raise HuntingError("already_hunter")

        log.info("Caçador criado: %s (%s)", user_id, type_key)
        return await self.sheet(user_id)

    async def sheet(self, user_id: int) -> HunterSheet:
        hunter = await self.require_hunter(user_id)
        equipment = {e.id: e for e in await self._repository.list_equipment(user_id)}
        stock = await self._repository.stock(user_id)

        weapon = self.weapon_info(equipment.get(hunter.weapon_id)) if hunter.weapon_id else None
        armor = self.armor_info(equipment.get(hunter.armor_id)) if hunter.armor_id else None

        armor_hp = armor.hp if armor else 0
        weapon_hp = self.catalog.weapon_types[weapon.type_key].hp_percent if weapon else 0
        defense = armor.defense if armor else 0

        return HunterSheet(
            hunter=hunter,
            xp_needed=rules.xp_required(hunter.level),
            weapon=weapon,
            armor=armor,
            max_hp=rules.hunter_max_hp(armor_hp, weapon_hp),
            defense_percent=int(round(rules.defense_reduction(defense) * 100)),
            region_tiers=await self._repository.region_tiers(user_id),
            equipment_count=len(equipment),
            material_count=sum(q for k, q in stock.items() if k in self.catalog.materials),
        )

    def weapon_info(self, equipment: Equipment | None) -> WeaponInfo | None:
        if equipment is None or equipment.kind != "weapon":
            return None
        line = self.catalog.weapons.get(equipment.item_key)
        if line is None:
            return None
        weapon_type = self.catalog.weapon_types[line.type_key]
        return WeaponInfo(
            equipment_id=equipment.id,
            name=line.name_for(equipment.rank),
            type_key=line.type_key,
            type_name=weapon_type.name,
            type_short=weapon_type.short,
            tier=line.tier,
            rank=equipment.rank,
            attribute=line.attribute,
            damage=rules.weapon_damage(line.tier, equipment.rank, starter=line.is_starter),
            starter=line.is_starter,
        )

    def armor_info(self, equipment: Equipment | None) -> ArmorInfo | None:
        if equipment is None or equipment.kind != "armor":
            return None
        line = self.catalog.armors.get(equipment.item_key)
        if line is None:
            return None
        stats = rules.armor_stats(line.tier, equipment.rank, starter=line.is_starter)
        return ArmorInfo(
            equipment_id=equipment.id,
            name=line.name,
            tier=line.tier,
            rank=equipment.rank,
            hp=stats.hp,
            defense=stats.defense,
            resists=line.resists,
            weak=line.weak,
            starter=line.is_starter,
        )

    # --- inventário ------------------------------------------------------------------------------

    def describe_equipment(self, equipment: Equipment, *, equipped: bool = False) -> EquipmentLine:
        if equipment.kind == "weapon":
            line = self.catalog.weapons.get(equipment.item_key)
            if line is not None:
                return EquipmentLine(
                    equipment, line.name_for(equipment.rank),
                    self.catalog.weapon_types[line.type_key].name,
                    line.tier, equipment.rank, line.is_starter, equipped,
                )
        else:
            line = self.catalog.armors.get(equipment.item_key)
            if line is not None:
                return EquipmentLine(
                    equipment, line.name, None, line.tier, equipment.rank, line.is_starter, equipped
                )
        # Item que saiu do catálogo (não deveria acontecer: identificadores não somem).
        return EquipmentLine(equipment, equipment.item_key, None, 1, equipment.rank, False, equipped)

    async def equipment_lines(self, user_id: int) -> list[EquipmentLine]:
        hunter = await self.require_hunter(user_id)
        equipped = {hunter.weapon_id, hunter.armor_id}
        return [
            self.describe_equipment(equipment, equipped=equipment.id in equipped)
            for equipment in await self._repository.list_equipment(user_id)
        ]

    async def stock_lines(self, user_id: int, *, materials: bool) -> list[StockLine]:
        await self.require_hunter(user_id)
        stock = await self._repository.stock(user_id)
        lines = []
        if materials:
            for key, quantity in stock.items():
                material = self.catalog.materials.get(key)
                if material is None:
                    continue
                monster = self.catalog.monsters.get(material.monster)
                lines.append(
                    StockLine(
                        key, material.name, quantity,
                        monster.name if monster else material.monster,
                        material.game_rank, material.level,
                    )
                )
            order = list(self.catalog.materials)
        else:
            for key, quantity in stock.items():
                item = self.catalog.items.get(key)
                if item is not None:
                    lines.append(StockLine(key, item.name, quantity))
            order = list(self.catalog.items)
        lines.sort(key=lambda line: order.index(line.key))
        return lines

    # --- equipar ---------------------------------------------------------------------------------

    async def equip(self, user_id: int, equipment_id: int) -> EquipmentLine:
        async with self._repository.transaction() as connection:
            hunter = await self._repository.lock_hunter(connection, user_id)
            if hunter is None:
                raise HuntingError("no_hunter")
            equipment = await self._repository.get_equipment(user_id, equipment_id)
            if equipment is None:
                raise HuntingError("unknown_equipment")
            line = self.describe_equipment(equipment, equipped=True)
            if equipment.id in (hunter.weapon_id, hunter.armor_id):
                raise HuntingError("already_equipped", nome=line.name)
            await self._repository.equip(connection, user_id, equipment)
        return line

    async def equip_choices(self, user_id: int) -> list[EquipmentLine]:
        """O que a pessoa tem e ainda não está equipado (para as sugestões do /hunter equip)."""

        hunter = await self._repository.get_hunter(user_id)
        if hunter is None:
            return []
        return [
            self.describe_equipment(equipment)
            for equipment in await self._repository.list_equipment(user_id)
            if equipment.id not in (hunter.weapon_id, hunter.armor_id)
        ]

    # --- bolsa -----------------------------------------------------------------------------------

    async def bag_lines(self, user_id: int) -> list[BagLine]:
        await self.require_hunter(user_id)
        bag = await self._repository.bag(user_id)
        stock = await self._repository.stock(user_id)
        return [
            BagLine(item.key, item.name, bag.get(item.key, 0), item.bag_limit, stock.get(item.key, 0))
            for item in self.catalog.items.values()
            if item.active or bag.get(item.key)
        ]

    async def bag_add(self, user_id: int, item_key: str, amount: int) -> BagLine:
        item = self._bag_item(item_key)
        if amount < 1:
            raise HuntingError("invalid_quantity")

        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            current = await self._repository.bag_quantity(connection, user_id, item.key)
            if current >= item.bag_limit:
                raise HuntingError("bag_full", nome=item.name, limite=item.bag_limit)
            new = rules.bag_add(current, amount, item.bag_limit)
            await self._repository.set_bag(connection, user_id, item.key, new)

        stock = await self._repository.stock(user_id)
        return BagLine(item.key, item.name, new, item.bag_limit, stock.get(item.key, 0))

    async def bag_remove(self, user_id: int, item_key: str, amount: int | None) -> BagLine:
        item = self._bag_item(item_key)
        if amount is not None and amount < 1:
            raise HuntingError("invalid_quantity")

        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            current = await self._repository.bag_quantity(connection, user_id, item.key)
            if current <= 0:
                raise HuntingError("not_in_bag", nome=item.name)
            new = rules.bag_remove(current, amount)
            await self._repository.set_bag(connection, user_id, item.key, new)

        stock = await self._repository.stock(user_id)
        return BagLine(item.key, item.name, new, item.bag_limit, stock.get(item.key, 0))

    def _bag_item(self, item_key: str):
        item = self.catalog.items.get(item_key)
        if item is None:
            raise HuntingError("unknown_item")
        if not item.active:
            raise HuntingError("inactive_item", nome=item.name)
        return item

    def bag_items(self):
        return [item for item in self.catalog.items.values() if item.active]

    # --- comandos de teste (só o dono do bot) ----------------------------------------------------

    def stock_choices(self) -> list[StockChoice]:
        """Itens e materiais do catálogo, para o /hunter test give-item."""

        choices = [StockChoice(item.key, item.name, True) for item in self.catalog.items.values()]
        for material in self.catalog.materials.values():
            monster = self.catalog.monsters.get(material.monster)
            choices.append(
                StockChoice(
                    material.key, material.name, False,
                    monster.name if monster else material.monster,
                    material.game_rank, material.level,
                )
            )
        return choices

    def equipment_catalog(self) -> list[tuple[str, str, str | None, int]]:
        """(escolha, nome, tipo da arma ou None, tier) de toda arma e armadura do catálogo."""

        out: list[tuple[str, str, str | None, int]] = []
        for weapon in self.catalog.weapons.values():
            out.append(
                (f"weapon:{weapon.key}", weapon.names[0],
                 self.catalog.weapon_types[weapon.type_key].short, weapon.tier)
            )
        for armor in self.catalog.armors.values():
            out.append((f"armor:{armor.key}", armor.name, None, armor.tier))
        return out

    async def give_stock(self, user_id: int, item_key: str, amount: int) -> tuple[str, int]:
        if not self.catalog.is_stock_key(item_key):
            raise HuntingError("unknown_item")
        if amount < 1:
            raise HuntingError("invalid_quantity")
        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            total = await self._repository.add_stock(connection, user_id, item_key, amount)
        return self.catalog.stock_name(item_key), total

    async def give_equipment(self, user_id: int, choice: str, rank: int) -> str:
        kind, _, key = choice.partition(":")
        if kind == "weapon" and key in self.catalog.weapons:
            line = self.catalog.weapons[key]
        elif kind == "armor" and key in self.catalog.armors:
            line = self.catalog.armors[key]
        else:
            raise HuntingError("unknown_equipment")
        rank = max(1, min(rank, line.max_rank))

        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            await self._repository.add_equipment(connection, user_id, kind, key, rank)
        return self.catalog.equipment_name(kind, key, rank)

    async def set_level(self, user_id: int, level: int) -> None:
        if level < 1:
            raise HuntingError("invalid_level")
        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            await self._repository.set_progress(connection, user_id, level=level, xp=0)

    async def reset(self, user_id: int) -> None:
        if not await self._repository.delete_hunter(user_id):
            raise HuntingError("member_no_hunter")
        log.info("Ficha de caçador apagada (comando de teste): %s", user_id)
