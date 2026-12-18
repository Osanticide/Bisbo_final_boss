"""Serviço do Monster Hunting: junta o catálogo, as regras e o banco.

Entrega MH1: ficha do caçador, inventário, equipar e bolsa, mais os comandos
de teste do dono do bot. A caçada (motor de combate) chega na MH2.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog, Item
from bisbo.hunting.emojis import EmojiSet
from bisbo.hunting.models import (
    HuntTotals,
    ArmorInfo,
    BagLine,
    Equipment,
    EquipmentLine,
    EquipResult,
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
        # Emoji de cada monstro no Discord (chave do monstro -> "<:mh_x:123>").
        # Preenchido pelo bot ao ligar; vazio, as telas simplesmente não mostram emoji.
        self.emojis = EmojiSet()  # preenchida ao ligar (bisbo/hunting/emojis.py)

    # --- nomes -----------------------------------------------------------------------------------

    def _monster_name(self, key: str) -> str:
        monster = self.catalog.monsters.get(key)
        return monster.name if monster else ""

    def weapon_monster_label(self, monster_key: str) -> str:
        """Armas de monstro sempre mostram o monstro entre parênteses."""

        return self._monster_name(monster_key)

    def armor_monster_label(self, monster_key: str, armor_name: str) -> str:
        """Armaduras só mostram o monstro quando o nome não traz o nome inteiro dele."""

        name = self._monster_name(monster_key)
        return "" if not name or name.lower() in armor_name.lower() else name

    def emoji_for(self, monster_key: str, region: str = rules.REGION_WILDS) -> str:
        """Emoji do monstro na região (equipamento e materiais de hoje são todos do Wilds)."""

        return self.emojis.monster(monster_key, region)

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
            bag=tuple(await self._bag_from(user_id, stock)),
            history=await self._history(user_id),
        )

    async def _history(self, user_id: int) -> HuntTotals | None:
        hunts, wins, top, top_wins = await self._repository.hunt_totals(user_id)
        if not hunts:
            return None
        return HuntTotals(hunts, wins, self._monster_name(top), top_wins, self.emoji_for(top) if top else "")

    async def _bag_from(self, user_id: int, stock: dict[str, int]) -> list[BagLine]:
        bag = await self._repository.bag(user_id)
        return [
            BagLine(item.key, item.name, bag[item.key], item.bag_limit, stock.get(item.key, 0))
            for item in self.catalog.items.values()
            if bag.get(item.key)
        ]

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
            monster=self.weapon_monster_label(line.monster),
            emoji=self.emoji_for(line.monster),
            type_key=line.type_key,
            type_name=weapon_type.name,
            type_short=weapon_type.short,
            style=weapon_type.style,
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
            monster=self.armor_monster_label(line.monster, line.name),
            emoji=self.emoji_for(line.monster),
            tier=line.tier,
            rank=equipment.rank,
            hp=stats.hp,
            defense=stats.defense,
            resists=line.resists,
            weak=line.weak,
            starter=line.is_starter,
        )

    # --- inventário ------------------------------------------------------------------------------

    def describe_equipment(
        self, equipment: Equipment, *, equipped: bool = False, count: int = 1
    ) -> EquipmentLine:
        if equipment.kind == "weapon":
            info = self.weapon_info(equipment)
            if info is not None:
                return EquipmentLine(
                    equipment=equipment, count=count, name=info.name, monster=info.monster,
                    emoji=info.emoji, type_name=info.type_name, type_short=info.type_short,
                    tier=info.tier, rank=info.rank, starter=info.starter, equipped=equipped,
                    damage=info.damage, attribute=info.attribute, type_key=info.type_key,
                )
        else:
            info = self.armor_info(equipment)
            if info is not None:
                return EquipmentLine(
                    equipment=equipment, count=count, name=info.name, monster=info.monster,
                    emoji=info.emoji, type_name=None, type_short="", tier=info.tier,
                    rank=info.rank, starter=info.starter, equipped=equipped, hp=info.hp,
                    defense=info.defense,
                )
        # Item que saiu do catálogo (não deveria acontecer: identificadores não somem).
        return EquipmentLine(
            equipment=equipment, count=count, name=equipment.item_key, monster="", emoji="",
            type_name=None, type_short="", tier=1, rank=equipment.rank, starter=False,
            equipped=equipped,
        )

    def _grouped(self, equipment: list[Equipment], equipped_ids: set[int | None]) -> list[EquipmentLine]:
        """Agrupa iguais (mesmo item e rank) e ordena: equipados, depois armas e armaduras
        do mais forte para o mais fraco. O equipado nunca entra num grupo."""

        equipped: list[EquipmentLine] = []
        groups: dict[tuple[str, str, int], list[Equipment]] = {}
        for item in sorted(equipment, key=lambda e: e.id):
            if item.id in equipped_ids:
                equipped.append(self.describe_equipment(item, equipped=True))
            else:
                groups.setdefault((item.kind, item.item_key, item.rank), []).append(item)

        rest = [self.describe_equipment(items[0], count=len(items)) for items in groups.values()]
        equipped.sort(key=lambda line: not line.is_weapon)
        rest.sort(
            key=lambda line: (
                not line.is_weapon,
                -(line.damage if line.is_weapon else line.hp),
                line.name,
            )
        )
        return equipped + rest

    async def equipment_lines(self, user_id: int) -> list[EquipmentLine]:
        hunter = await self.require_hunter(user_id)
        equipment = await self._repository.list_equipment(user_id)
        return self._grouped(equipment, {hunter.weapon_id, hunter.armor_id})

    async def stock_lines(self, user_id: int, *, materials: bool) -> list[StockLine]:
        await self.require_hunter(user_id)
        stock = await self._repository.stock(user_id)
        lines = []
        if materials:
            for key, quantity in stock.items():
                material = self.catalog.materials.get(key)
                if material is None:
                    continue
                lines.append(
                    StockLine(
                        key, material.name, quantity, self._monster_name(material.monster),
                        material.game_rank, material.level, self.emoji_for(material.monster),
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

    async def equip(self, user_id: int, equipment_id: int) -> EquipResult:
        before = await self.sheet(user_id)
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
        return EquipResult(line=line, before=before, after=await self.sheet(user_id))

    async def equip_choices(self, user_id: int) -> list[EquipmentLine]:
        """O que a pessoa tem e ainda não está equipado, agrupado e ordenado."""

        hunter = await self._repository.get_hunter(user_id)
        if hunter is None:
            return []
        equipped = {hunter.weapon_id, hunter.armor_id}
        equipment = [e for e in await self._repository.list_equipment(user_id) if e.id not in equipped]
        return self._grouped(equipment, set())

    # --- bolsa -----------------------------------------------------------------------------------

    async def bag_lines(self, user_id: int, *, only_filled: bool = True) -> list[BagLine]:
        """A bolsa. only_filled=True: só o que está nela; False: todos os itens da bolsa."""

        await self.require_hunter(user_id)
        bag = await self._repository.bag(user_id)
        stock = await self._repository.stock(user_id)
        return [
            BagLine(item.key, item.name, bag.get(item.key, 0), item.bag_limit, stock.get(item.key, 0))
            for item in self.catalog.items.values()
            if (bag.get(item.key) if only_filled else (item.active or bag.get(item.key)))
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

        return await self._bag_line(user_id, item, new)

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

        return await self._bag_line(user_id, item, new)

    async def bag_set(self, user_id: int, item_key: str, quantity: int) -> BagLine:
        """Define a quantidade na bolsa de uma vez (painel da bolsa), entre 0 e o limite."""

        item = self._bag_item(item_key)
        new = max(0, min(quantity, item.bag_limit))
        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            await self._repository.set_bag(connection, user_id, item.key, new)
        return await self._bag_line(user_id, item, new)

    async def _bag_line(self, user_id: int, item: Item, quantity: int) -> BagLine:
        stock = await self._repository.stock(user_id)
        return BagLine(item.key, item.name, quantity, item.bag_limit, stock.get(item.key, 0))

    def _bag_item(self, item_key: str) -> Item:
        item = self.catalog.items.get(item_key)
        if item is None:
            raise HuntingError("unknown_item")
        if not item.active:
            raise HuntingError("inactive_item", nome=item.name)
        return item

    def bag_items(self) -> list[Item]:
        return [item for item in self.catalog.items.values() if item.active]

    # --- comandos de teste (só o dono do bot) ----------------------------------------------------

    def stock_choices(self) -> list[StockChoice]:
        """Itens e materiais do catálogo, para o /hunter test give-item."""

        choices = [StockChoice(item.key, item.name, True) for item in self.catalog.items.values()]
        for material in self.catalog.materials.values():
            choices.append(
                StockChoice(
                    material.key, material.name, False,
                    self._monster_name(material.monster), material.game_rank, material.level,
                )
            )
        return choices

    async def owned_stock_choices(self, user_id: int) -> list[tuple[StockChoice, int]]:
        """Materiais e itens que a pessoa tem (para o /hunter test remove-item)."""

        stock = await self._repository.stock(user_id)
        return [(choice, stock[choice.key]) for choice in self.stock_choices() if choice.key in stock]

    def equipment_catalog(self) -> list[tuple[str, str, str, str | None, int]]:
        """(escolha, nome, monstro, tipo da arma ou None, tier) de toda arma e armadura."""

        out: list[tuple[str, str, str, str | None, int]] = []
        for weapon in self.catalog.weapons.values():
            out.append(
                (f"weapon:{weapon.key}", weapon.names[0], self.weapon_monster_label(weapon.monster),
                 self.catalog.weapon_types[weapon.type_key].short, weapon.tier)
            )
        for armor in self.catalog.armors.values():
            out.append(
                (f"armor:{armor.key}", armor.name,
                 self.armor_monster_label(armor.monster, armor.name), None, armor.tier)
            )
        return out

    async def owned_equipment(self, user_id: int) -> list[EquipmentLine]:
        """Tudo o que a pessoa tem, agrupado (para o /hunter test remove-equipment)."""

        hunter = await self._repository.get_hunter(user_id)
        if hunter is None:
            return []
        equipment = await self._repository.list_equipment(user_id)
        return self._grouped(equipment, {hunter.weapon_id, hunter.armor_id})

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

    async def take_stock(
        self, user_id: int, item_key: str, amount: int | None
    ) -> tuple[str, int, int]:
        """Tira do estoque (None tira tudo). Devolve (nome, quanto saiu, quanto sobrou)."""

        if not self.catalog.is_stock_key(item_key):
            raise HuntingError("unknown_item")
        if amount is not None and amount < 1:
            raise HuntingError("invalid_quantity")
        name = self.catalog.stock_name(item_key)
        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            current = await self._repository.stock_quantity(connection, user_id, item_key)
            if current <= 0:
                raise HuntingError("not_in_stock", nome=name)
            removed = current if amount is None else min(amount, current)
            await self._repository.set_stock(connection, user_id, item_key, current - removed)
        return name, removed, current - removed

    async def give_equipment(self, user_id: int, choice: str, rank: int) -> EquipmentLine:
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
            equipment_id = await self._repository.add_equipment(connection, user_id, kind, key, rank)
            equipment = await self._repository.get_equipment(user_id, equipment_id, connection)
        if equipment is None:
            raise HuntingError("unknown_equipment")
        return self.describe_equipment(equipment)

    async def take_equipment(self, user_id: int, equipment_id: int) -> EquipmentLine:
        """Apaga um equipamento. Se estava equipado, a pessoa fica sem ele."""

        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            equipment = await self._repository.get_equipment(user_id, equipment_id)
            if equipment is None:
                raise HuntingError("unknown_equipment")
            line = self.describe_equipment(equipment)
            await self._repository.delete_equipment(connection, user_id, equipment_id)
        return line

    async def set_level(self, user_id: int, level: int) -> None:
        if level < 1:
            raise HuntingError("invalid_level")
        async with self._repository.transaction() as connection:
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("member_no_hunter")
            await self._repository.set_progress(connection, user_id, level=level, xp=0)

    async def set_tier(self, user_id: int, region: str, tier: int) -> None:
        """Comando de teste: libera um tier (a missão de promoção chega no MH4)."""

        if await self._repository.get_hunter(user_id) is None:
            raise HuntingError("member_no_hunter")
        if not 1 <= tier <= rules.TEMPERED_TIER:
            raise HuntingError("invalid_tier")
        await self._repository.set_region_tier(user_id, region, tier)

    async def region_tiers(self, user_id: int) -> dict[str, int]:
        return await self._repository.region_tiers(user_id)

    async def trial_badges(self, user_id: int) -> list[int]:
        """Hunter Trials completadas pelo menos uma vez (as insígnias), em ordem."""

        try:
            return sorted(await self._repository.trial_records(user_id))
        except Exception:  # noqa: BLE001 - a ficha e o perfil não quebram por causa das insígnias
            return []

    async def loadout(self, user_id: int):
        """O que o caçador leva para a caçada: equipamento equipado e a bolsa reabastecida."""

        from .engine import Loadout

        hunter = await self.require_hunter(user_id)
        equipment = {e.id: e for e in await self._repository.list_equipment(user_id)}
        weapon_eq = equipment.get(hunter.weapon_id) if hunter.weapon_id else None
        armor_eq = equipment.get(hunter.armor_id) if hunter.armor_id else None
        if weapon_eq is None or armor_eq is None:
            raise HuntingError("no_gear")
        weapon = self.catalog.weapons[weapon_eq.item_key]
        armor = self.catalog.armors[armor_eq.item_key]
        stock = await self._repository.stock(user_id)
        bag = rules.bag_loadout(await self._repository.bag(user_id), stock)
        return Loadout(
            weapon_type=weapon.type_key,
            weapon_tier=weapon.tier,
            weapon_rank=weapon_eq.rank,
            weapon_starter=weapon.is_starter,
            attribute=weapon.attribute,
            armor_tier=armor.tier,
            armor_rank=armor_eq.rank,
            armor_starter=armor.is_starter,
            armor_resists=armor.resists,
            armor_weak=armor.weak,
            bag=bag,
            weapon_extra=weapon.extra,
        )

    async def reset(self, user_id: int) -> None:
        if not await self._repository.delete_hunter(user_id):
            raise HuntingError("member_no_hunter")
        log.info("Ficha de caçador apagada (comando de teste): %s", user_id)
