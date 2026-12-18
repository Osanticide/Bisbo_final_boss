"""O /camp: forja, loja de itens, venda ao bot e Loja do bot.

A forja fabrica armas e armaduras de monstros já caçados (CP + materiais) e faz o upgrade
no lugar: o mesmo equipamento sobe de rank e continua equipado.

Forja e loja de itens pagam pelo plano da loja (carteira; senão banco; senão os dois) e o CP
vai para a carteira do Bisbo. A venda ao bot cria o CP na hora, na carteira de quem vende,
e o que foi vendido entra no estoque da Loja do bot, que revende por 3× o que pagou e zera
toda segunda à 0h (Brasília). Cada uma tem o seu tipo no extrato.
Tudo numa transação só: CP, estoque e equipamento.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.economy.models import Account, Balance, Change, EntryKind
from bisbo.economy.money import EconomyError, plan_payment
from bisbo.economy.purchase import purchase_changes
from bisbo.hunting import rules
from bisbo.hunting.catalog import ArmorLine, Material, WeaponLine
from bisbo.hunting.models import Equipment
from bisbo.hunting.service import HuntingError, HuntingService

if TYPE_CHECKING:  # só para as anotações (o asyncpg não precisa existir nos testes)
    from bisbo.economy.repository import EconomyRepository
    from bisbo.hunting.repository import HuntingRepository

log = logging.getLogger(__name__)

KINDS = ("weapon", "armor")
MAX_RANK = 3
MAX_QUANTITY = 99  # máximo por compra ou venda numa vez


@dataclass(frozen=True, slots=True)
class ForgeMonster:
    """Um monstro que já dá para usar na forja (com vitória ou material guardado)."""

    key: str
    name: str
    emoji: str
    tier: int  # o menor tier em que aparece (ordem do menu)
    game_ranks: tuple[str, ...]  # baixo e/ou alto


@dataclass(frozen=True, slots=True)
class MaterialNeed:
    key: str
    name: str
    level: int
    need: int
    have: int

    @property
    def ok(self) -> bool:
        return self.have >= self.need

    @property
    def missing(self) -> int:
        return max(0, self.need - self.have)


@dataclass(frozen=True, slots=True)
class ForgePlan:
    """Tudo o que o cartão da forja mostra para uma ação (fabricar um rank ou fazer o upgrade)."""

    kind: str  # weapon ou armor
    line_key: str
    upgrade: bool
    rank: int  # rank que vai sair
    name: str  # nome no rank novo
    old_name: str  # upgrade: nome no rank atual ("" ao fabricar)
    monster_key: str
    game_rank: str
    tier: int
    type_key: str  # "" na armadura
    attribute: str  # arma: elemento ou status
    resists: tuple[str, ...]  # armadura
    weak: tuple[str, ...]
    equipment_id: int | None  # upgrade: o equipamento que sobe
    equipped: bool  # upgrade: se ele está equipado
    before: tuple[int, ...]  # arma: (poder,); armadura: (vida, defesa). Vazio = nada para comparar
    after: tuple[int, ...]
    materials: tuple[MaterialNeed, ...]
    cost: Decimal
    balance: Balance
    from_wallet: Decimal
    from_bank: Decimal
    modes: tuple[str, ...]  # ações possíveis para esta linha: "1", "2", "3", "upgrade"
    zero_materials: tuple[MaterialNeed, ...] = ()  # upgrade: o mesmo rank do zero, para comparar
    zero_cost: Decimal = Decimal(0)

    @property
    def mode(self) -> str:
        return "upgrade" if self.upgrade else str(self.rank)

    @property
    def enough_cp(self) -> bool:
        return self.balance.total >= self.cost

    @property
    def missing_cp(self) -> Decimal:
        return max(Decimal(0), self.cost - self.balance.total)

    @property
    def enough_materials(self) -> bool:
        return all(m.ok for m in self.materials)

    @property
    def can_forge(self) -> bool:
        return self.enough_cp and self.enough_materials


@dataclass(frozen=True, slots=True)
class ForgeEntry:
    """Uma opção do menu de itens: a ação sugerida para a linha (upgrade se tiver, senão o rank 1)."""

    plan: ForgePlan


@dataclass(frozen=True, slots=True)
class ForgeResult:
    plan: ForgePlan
    equipment_id: int


@dataclass(frozen=True, slots=True)
class ShopLine:
    """Um item da loja de itens."""

    key: str
    name: str
    price: Decimal
    have: int
    bag_limit: int


@dataclass(frozen=True, slots=True)
class SellLine:
    """Algo que dá para vender ao bot: um material, ou um grupo de equipamentos iguais."""

    key: str  # material: a chave dele; equipamento: "weapon:<item>:<rank>" ou "armor:<item>:<rank>"
    kind: str  # material, weapon ou armor
    item_key: str
    rank: int  # equipamento; 0 no material
    level: int  # material: 1, 2 ou 3; 0 no equipamento
    name: str
    monster_key: str
    type_key: str  # arma
    unit_price: Decimal
    have: int


@dataclass(frozen=True, slots=True)
class TradeResult:
    """Compra na loja ou venda ao bot que deu certo."""

    name: str
    quantity: int
    total: Decimal
    have_after: int  # quanto ficou (estoque do item, do material ou do grupo de equipamentos)


@dataclass(frozen=True, slots=True)
class BotShopLine:
    """Um item à venda na Loja do bot: o que caçadores venderam a ele nesta semana."""

    key: str  # "<kind>:<item>:<rank>:<preço pago>"
    kind: str  # material, weapon ou armor
    item_key: str
    rank: int  # equipamento; 0 no material
    level: int  # material; 0 no equipamento
    name: str
    monster_key: str
    type_key: str
    unit_paid: Decimal
    unit_price: Decimal  # 3× o que o bot pagou
    available: int


def _check_quantity(quantity: int) -> None:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise HuntingError("camp_bad_quantity", maximo=MAX_QUANTITY)


class CampService:
    def __init__(
        self,
        hunting: HuntingService,
        repository: HuntingRepository,
        economy: EconomyRepository,
        *,
        bot_user_id: int,
        clock: Callable[[], datetime] | None = None,
    ):
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._factors: dict[tuple[str, str, int], Decimal] = {}
        self.hunting = hunting
        self.catalog = hunting.catalog
        self._repository = repository
        self._economy = economy
        self.bot_user_id = bot_user_id
        # monstro, rank do jogo e nível -> material
        self._materials: dict[tuple[str, str, int], Material] = {
            (m.monster, m.game_rank, m.level): m for m in self.catalog.materials.values()
        }

    # --- saldo ----------------------------------------------------------------------------------

    async def balance(self, user_id: int) -> Balance:
        return await self._economy.get_balance(user_id)

    # --- forja: o que aparece -------------------------------------------------------------------

    def _line(self, kind: str, line_key: str) -> WeaponLine | ArmorLine:
        source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
        line = source.get(line_key)
        if line is None or line.is_starter or not line.active or not line.monster:
            raise HuntingError("forge_unknown")
        return line

    async def forge_monsters(self, user_id: int) -> list[ForgeMonster]:
        """Monstros com vitória ou com material guardado, em ordem de tier e nome."""

        await self.hunting.require_hunter(user_id)
        ranks: dict[str, set[str]] = {}
        for monster, tiers in (await self._repository.hunted_tiers(user_id)).items():
            ranks.setdefault(monster, set()).update(rules.hunt_rank(t) for t in tiers)
        for key, quantity in (await self._repository.stock(user_id)).items():
            material = self.catalog.materials.get(key)
            if material and quantity > 0:
                ranks.setdefault(material.monster, set()).add(material.game_rank)

        out = []
        for key, game_ranks in ranks.items():
            monster = self.catalog.monsters.get(key)
            if monster is None:
                continue
            available = tuple(r for r in ("baixo", "alto") if r in game_ranks and self._has_gear(key, r))
            if not available:
                continue
            tiers = [t for t in (monster.tier_low, monster.tier_high) if t]
            out.append(ForgeMonster(key, monster.name, self.hunting.emoji_for(key), min(tiers or [0]), available))
        return sorted(out, key=lambda m: (m.tier, m.name))

    def _has_gear(self, monster: str, game_rank: str) -> bool:
        return any(self._lines(monster, game_rank, kind) for kind in KINDS)

    def _lines(self, monster: str, game_rank: str, kind: str) -> list[WeaponLine | ArmorLine]:
        if kind == "weapon":
            lines = [
                w for w in self.catalog.weapons.values()
                if w.monster == monster and w.game_rank == game_rank and w.active and not w.is_starter
            ]
            order = {k: i for i, k in enumerate(self.catalog.weapon_types)}
            return sorted(lines, key=lambda w: order.get(w.type_key, 99))
        return [
            a for a in self.catalog.armors.values()
            if a.monster == monster and a.game_rank == game_rank and a.active and not a.is_starter
        ]

    async def forge_entries(self, user_id: int, monster: str, game_rank: str, kind: str) -> list[ForgeEntry]:
        """Uma opção por arma (ou a armadura) do monstro naquele rank do jogo."""

        context = await self._context(user_id)
        return [
            ForgeEntry(self._plan(context, kind, line, self._default_mode(context, kind, line)))
            for line in self._lines(monster, game_rank, kind)
        ]

    async def forge_plan(self, user_id: int, kind: str, line_key: str, mode: str | None = None) -> ForgePlan:
        line = self._line(kind, line_key)
        context = await self._context(user_id)
        if mode is None or mode not in self._modes(context, kind, line):
            mode = self._default_mode(context, kind, line)
        return self._plan(context, kind, line, mode)

    # --- forja: cálculo ---------------------------------------------------------------------------

    async def _context(self, user_id: int) -> _Context:
        hunter = await self.hunting.require_hunter(user_id)
        return _Context(
            equipment=await self._repository.list_equipment(user_id),
            stock=await self._repository.stock(user_id),
            balance=await self._economy.get_balance(user_id),
            weapon_id=hunter.weapon_id,
            armor_id=hunter.armor_id,
        )

    @staticmethod
    def _upgrade_target(context: _Context, kind: str, line_key: str) -> Equipment | None:
        """O que sobe no upgrade: o equipado, se for desta linha; senão o de rank mais alto abaixo do 3."""

        copies = [e for e in context.equipment if e.kind == kind and e.item_key == line_key and e.rank < MAX_RANK]
        if not copies:
            return None
        equipped = context.weapon_id if kind == "weapon" else context.armor_id
        return next((e for e in copies if e.id == equipped), None) or max(copies, key=lambda e: (e.rank, -e.id))

    def _modes(self, context: _Context, kind: str, line) -> tuple[str, ...]:
        modes = ["1", "2", "3"]
        if self._upgrade_target(context, kind, line.key) is not None:
            modes.append("upgrade")
        return tuple(modes)

    def _default_mode(self, context: _Context, kind: str, line) -> str:
        return "upgrade" if self._upgrade_target(context, kind, line.key) is not None else "1"

    def _needs(self, context: _Context, line, kind: str, rank: int, upgrade: bool) -> tuple[MaterialNeed, ...]:
        needs = []
        for level, quantity in sorted(rules.forge_recipe(kind, rank, upgrade=upgrade).items(), reverse=True):
            material = self._materials.get((line.monster, line.game_rank, level))
            if material is None:  # catálogo sem o material: a receita não fecha
                raise HuntingError("forge_unknown")
            needs.append(MaterialNeed(material.key, material.name, level, quantity, context.stock.get(material.key, 0)))
        return tuple(needs)

    def _stats(self, kind: str, tier: int, rank: int, *, starter: bool = False) -> tuple[int, ...]:
        if kind == "weapon":
            return (rules.weapon_damage(tier, rank, starter=starter),)
        stats = rules.armor_stats(tier, rank, starter=starter)
        return (stats.hp, stats.defense)

    def _equipped_stats(self, context: _Context, kind: str) -> tuple[int, ...]:
        equipped_id = context.weapon_id if kind == "weapon" else context.armor_id
        current = next((e for e in context.equipment if e.id == equipped_id), None)
        if current is None:
            return ()
        source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
        line = source.get(current.item_key)
        if line is None:
            return ()
        return self._stats(kind, line.tier, current.rank, starter=line.is_starter)

    def _plan(self, context: _Context, kind: str, line, mode: str) -> ForgePlan:
        upgrade = mode == "upgrade"
        target = self._upgrade_target(context, kind, line.key) if upgrade else None
        if upgrade and target is None:
            raise HuntingError("forge_nothing_to_upgrade")
        rank = target.rank + 1 if target else int(mode)
        cost = rules.forge_cost(line.tier, rank, upgrade=upgrade)
        try:
            from_wallet, from_bank = plan_payment(context.balance.wallet, context.balance.bank, cost)
        except EconomyError:
            from_wallet = from_bank = Decimal(0)

        is_weapon = kind == "weapon"
        return ForgePlan(
            kind=kind,
            line_key=line.key,
            upgrade=upgrade,
            rank=rank,
            name=line.name_for(rank) if is_weapon else line.name,
            old_name=(line.name_for(target.rank) if is_weapon else line.name) if target else "",
            monster_key=line.monster,
            game_rank=line.game_rank,
            tier=line.tier,
            type_key=line.type_key if is_weapon else "",
            attribute=line.attribute if is_weapon else "",
            resists=() if is_weapon else line.resists,
            weak=() if is_weapon else line.weak,
            equipment_id=target.id if target else None,
            equipped=bool(target) and target.id == (context.weapon_id if is_weapon else context.armor_id),
            before=self._stats(kind, line.tier, target.rank) if target else self._equipped_stats(context, kind),
            after=self._stats(kind, line.tier, rank),
            materials=self._needs(context, line, kind, rank, upgrade),
            cost=cost,
            balance=context.balance,
            from_wallet=from_wallet,
            from_bank=from_bank,
            modes=self._modes(context, kind, line),
            zero_materials=self._needs(context, line, kind, rank, False) if upgrade else (),
            zero_cost=rules.crafting_cost(line.tier, rank) if upgrade else Decimal(0),
        )

    # --- forja: fazer ---------------------------------------------------------------------------

    async def forge(self, user_id: int, kind: str, line_key: str, mode: str) -> ForgeResult:
        """Fabrica (mode "1", "2" ou "3") ou faz o upgrade (mode "upgrade"). Tudo ou nada."""

        if kind not in KINDS or mode not in ("1", "2", "3", "upgrade"):
            raise HuntingError("forge_unknown")
        line = self._line(kind, line_key)

        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            hunter = await self._repository.lock_hunter(connection, user_id)
            if hunter is None:
                raise HuntingError("no_hunter")
            stock = {
                m.key: await self._repository.stock_quantity(connection, user_id, m.key)
                for level in (1, 2, 3)
                if (m := self._materials.get((line.monster, line.game_rank, level)))
            }
            context = _Context(
                equipment=await self._repository.list_equipment(user_id),
                stock=stock,
                balance=balances[user_id],
                weapon_id=hunter.weapon_id,
                armor_id=hunter.armor_id,
            )
            plan = self._plan(context, kind, line, mode)
            missing = next((m for m in plan.materials if not m.ok), None)
            if missing is not None:
                raise HuntingError("forge_no_materials", nome=missing.name, faltam=missing.missing)

            note = plan.name if not plan.upgrade else f"{plan.old_name} → {plan.name}"
            try:
                changes = purchase_changes(
                    buyer_id=user_id,
                    bot_user_id=self.bot_user_id,
                    balance=plan.balance,
                    price=plan.cost,
                    note=note,
                    kind=EntryKind.FORGE,
                    income_kind=EntryKind.FORGE_INCOME,
                )
            except EconomyError:
                raise HuntingError("forge_no_cp", preco=plan.cost, faltam=plan.missing_cp) from None

            await self._economy.apply(connection, changes)
            for need in plan.materials:
                await self._repository.set_stock(connection, user_id, need.key, need.have - need.need)
            if plan.upgrade:
                assert plan.equipment_id is not None
                await self._repository.set_equipment_rank(connection, user_id, plan.equipment_id, plan.rank)
                equipment_id = plan.equipment_id
            else:
                equipment_id = await self._repository.add_equipment(connection, user_id, kind, line.key, plan.rank)

        log.info("%s forjou %s %s rank %s (%s).", user_id, kind, line.key, plan.rank, "upgrade" if plan.upgrade else "do zero")
        return ForgeResult(plan, equipment_id)


    # --- loja de itens ---------------------------------------------------------------------------

    async def shop_lines(self, user_id: int) -> list[ShopLine]:
        await self.hunting.require_hunter(user_id)
        stock = await self._repository.stock(user_id)
        return [
            ShopLine(item.key, item.name, Decimal(item.price), stock.get(item.key, 0), item.bag_limit)
            for item in self.catalog.items.values()
            if item.active and item.price > 0
        ]

    async def buy_item(self, user_id: int, item_key: str, quantity: int) -> TradeResult:
        """Compra na loja de itens. A loja vende sempre; o limite é só o da bolsa na caçada."""

        _check_quantity(quantity)
        item = self.catalog.items.get(item_key)
        if item is None or not item.active or item.price <= 0:
            raise HuntingError("unknown_item")
        total = Decimal(item.price) * quantity
        note = f"{quantity}× {item.name}"

        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            balance = balances[user_id]
            try:
                changes = purchase_changes(
                    buyer_id=user_id,
                    bot_user_id=self.bot_user_id,
                    balance=balance,
                    price=total,
                    note=note,
                    kind=EntryKind.CAMP_SHOP,
                    income_kind=EntryKind.CAMP_SHOP_INCOME,
                )
            except EconomyError:
                raise HuntingError("forge_no_cp", preco=total, faltam=total - balance.total) from None
            await self._economy.apply(connection, changes)
            have = await self._repository.add_stock(connection, user_id, item.key, quantity)

        log.info("%s comprou %s na loja do acampamento.", user_id, note)
        return TradeResult(item.name, quantity, total, have)

    # --- venda ao bot ----------------------------------------------------------------------------

    def _material_line(self, key: str, have: int) -> SellLine | None:
        material = self.catalog.materials.get(key)
        if material is None or have <= 0:
            return None
        return SellLine(
            key=key, kind="material", item_key=key, rank=0, level=material.level, name=material.name,
            monster_key=material.monster, type_key="",
            unit_price=rules.priced(
                rules.material_price(material.tier, material.level), self._factor("material", key, 0)
            ),
            have=have,
        )

    @staticmethod
    def _sellable(equipment: list[Equipment], weapon_id: int | None, armor_id: int | None) -> list[Equipment]:
        """Equipamento que dá para vender: nem equipado nem inicial."""

        return [
            e for e in equipment
            if e.id not in (weapon_id, armor_id) and not e.item_key.startswith("inicial")
        ]

    def _equipment_lines(self, sellable: list[Equipment]) -> list[SellLine]:
        groups: dict[tuple[str, str, int], int] = {}
        for e in sellable:
            groups[(e.kind, e.item_key, e.rank)] = groups.get((e.kind, e.item_key, e.rank), 0) + 1
        out = []
        for (kind, item_key, rank), count in groups.items():
            source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
            line = source.get(item_key)
            if line is None or line.is_starter:
                continue
            out.append(
                SellLine(
                    key=f"{kind}:{item_key}:{rank}", kind=kind, item_key=item_key, rank=rank, level=0,
                    name=line.name_for(rank) if kind == "weapon" else line.name, monster_key=line.monster,
                    type_key=line.type_key if kind == "weapon" else "",
                    unit_price=rules.priced(rules.equipment_sale_price(line.tier, rank), self._factor(kind, item_key, rank)),
                    have=count,
                )
            )
        return sorted(out, key=lambda s: (s.kind != "weapon", -s.unit_price, s.name))

    def _factor(self, kind: str, item_key: str, rank: int) -> Decimal:
        """Fator de oferta e demanda do item (1,00 sem registro). Ver prices.py."""

        return Decimal(self._factors.get((kind, item_key, rank), 1))

    async def refresh_factors(self) -> None:
        self._factors = await self._repository.price_factors()

    async def record_move(
        self, connection, *, kind: str, item_key: str, rank: int, side: str, source: str, user_id: int, quantity: int
    ) -> None:
        """Guarda uma compra ou venda para a oferta e demanda (na mesma transação)."""

        await self._repository.add_price_move(
            connection, kind=kind, item_key=item_key, rank=rank, side=side, source=source, user_id=user_id,
            quantity=quantity,
        )

    async def sell_lines(self, user_id: int, tab: str) -> list[SellLine]:
        """tab materials: os materiais guardados; equipment: armas e armaduras que dá para vender."""

        await self.refresh_factors()
        hunter = await self.hunting.require_hunter(user_id)
        if tab == "materials":
            stock = await self._repository.stock(user_id)
            lines = [line for key, have in stock.items() if (line := self._material_line(key, have))]
            order = lambda s: (self.catalog.materials[s.key].tier, s.monster_key, s.level, s.name)
            return sorted(lines, key=order)
        equipment = await self._repository.list_equipment(user_id)
        return self._equipment_lines(self._sellable(equipment, hunter.weapon_id, hunter.armor_id))

    async def sell(self, user_id: int, sell_key: str, quantity: int) -> TradeResult:
        """Vende ao bot. O CP é criado na carteira; o que foi vendido vai para a Loja do bot."""

        _check_quantity(quantity)
        await self.refresh_factors()
        async with self._economy.lock([user_id]) as (connection, _balances):
            hunter = await self._repository.lock_hunter(connection, user_id)
            if hunter is None:
                raise HuntingError("no_hunter")

            if sell_key in self.catalog.materials:
                have = await self._repository.stock_quantity(connection, user_id, sell_key)
                line = self._material_line(sell_key, have)
                if line is None or have < quantity:
                    raise HuntingError("camp_not_enough", nome=self.catalog.materials[sell_key].name, tem=have)
                await self._repository.set_stock(connection, user_id, sell_key, have - quantity)
            else:
                sellable = self._sellable(await self._repository.list_equipment(user_id), hunter.weapon_id, hunter.armor_id)
                line = next((s for s in self._equipment_lines(sellable) if s.key == sell_key), None)
                if line is None:
                    raise HuntingError("camp_cannot_sell")
                if line.have < quantity:
                    raise HuntingError("camp_not_enough", nome=line.name, tem=line.have)
                group = [e for e in sellable if (e.kind, e.item_key, e.rank) == (line.kind, line.item_key, line.rank)]
                for e in sorted(group, key=lambda e: -e.id)[:quantity]:  # os mais novos primeiro
                    await self._repository.delete_equipment(connection, user_id, e.id)

            total = line.unit_price * quantity
            note = f"{quantity}× {line.name}" if line.kind == "material" else f"{quantity}× {line.name} (rank {line.rank})"
            await self._economy.apply(
                connection,
                [
                    Change(
                        user_id, Account.WALLET, total, EntryKind.CAMP_SALE, uuid.uuid4(),
                        counterparty_id=self.bot_user_id, note=note,
                    )
                ],
            )
            await self.record_move(
                connection, kind=line.kind, item_key=line.item_key, rank=line.rank, side="supply",
                source="bot_sale", user_id=user_id, quantity=quantity,
            )
            await self._repository.add_bot_stock(
                connection, kind=line.kind, item_key=line.item_key, rank=line.rank, unit_paid=line.unit_price,
                quantity=quantity, seller_id=user_id,
            )

        log.info("%s vendeu %s ao bot por %s.", user_id, note, total)
        return TradeResult(line.name, quantity, total, line.have - quantity)


    # --- Loja do bot ----------------------------------------------------------------------------

    def bot_shop_reset(self) -> datetime:
        """Quando o estoque zera de novo (segunda à 0h de Brasília)."""

        return rules.bot_shop_week(self._clock())[1]

    def _bot_line(self, kind: str, item_key: str, rank: int, unit_paid: Decimal, available: int) -> BotShopLine | None:
        if kind == "material":
            material = self.catalog.materials.get(item_key)
            if material is None:
                return None
            name, monster, level, type_key = material.name, material.monster, material.level, ""
        else:
            source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
            line = source.get(item_key)
            if line is None:
                return None
            name = line.name_for(rank) if kind == "weapon" else line.name
            monster, level, type_key = line.monster, 0, line.type_key if kind == "weapon" else ""
        return BotShopLine(
            key=f"{kind}:{item_key}:{rank}:{unit_paid}", kind=kind, item_key=item_key, rank=rank, level=level,
            name=name, monster_key=monster, type_key=type_key, unit_paid=unit_paid,
            unit_price=rules.bot_shop_price(unit_paid), available=available,
        )

    async def bot_shop_lines(self, user_id: int, tab: str) -> list[BotShopLine]:
        """tab materials ou equipment. Apaga antes o estoque de semanas passadas."""

        await self.hunting.require_hunter(user_id)
        since = rules.bot_shop_week(self._clock())[0]
        await self._repository.purge_bot_stock(since)
        lines = []
        for row in await self._repository.bot_stock_totals(since):
            if (row["kind"] == "material") != (tab == "materials"):
                continue
            line = self._bot_line(row["kind"], row["item_key"], row["rank"], Decimal(row["unit_paid"]), row["quantity"])
            if line is not None and line.available > 0:
                lines.append(line)
        if tab == "materials":
            return sorted(lines, key=lambda s: (self.catalog.materials[s.item_key].tier, s.monster_key, s.level, s.name))
        return sorted(lines, key=lambda s: (s.kind != "weapon", -s.unit_price, s.name))

    async def bot_shop_buy(self, user_id: int, key: str, quantity: int) -> TradeResult:
        """Compra da Loja do bot. Paga pelo plano da loja; o CP vai para o Bisbo."""

        _check_quantity(quantity)
        try:
            kind, item_key, rank_text, paid_text = key.split(":")
            rank, unit_paid = int(rank_text), Decimal(paid_text)
        except ValueError:
            raise HuntingError("bot_shop_gone") from None
        line = self._bot_line(kind, item_key, rank, unit_paid, quantity)
        if line is None or kind not in ("material", *KINDS):
            raise HuntingError("bot_shop_gone")
        since = rules.bot_shop_week(self._clock())[0]
        total = line.unit_price * quantity
        note = f"{quantity}× {line.name}" if kind == "material" else f"{quantity}× {line.name} (rank {rank})"

        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            balance = balances[user_id]
            # Erro daqui em diante desfaz a transação inteira, estoque tirado incluído.
            taken = await self._repository.take_bot_stock(
                connection, kind=kind, item_key=item_key, rank=rank, unit_paid=unit_paid, quantity=quantity, since=since
            )
            if taken < quantity:  # alguém comprou antes, ou a semana virou
                raise HuntingError("bot_shop_not_enough", nome=line.name, tem=taken)
            if balance.total < total:
                raise HuntingError("forge_no_cp", preco=total, faltam=total - balance.total)
            changes = purchase_changes(
                buyer_id=user_id,
                bot_user_id=self.bot_user_id,
                balance=balance,
                price=total,
                note=note,
                kind=EntryKind.BOT_SHOP,
                income_kind=EntryKind.BOT_SHOP_INCOME,
            )
            await self._economy.apply(connection, changes)
            await self.record_move(
                connection, kind=kind, item_key=item_key, rank=rank, side="demand", source="bot_shop",
                user_id=user_id, quantity=quantity,
            )
            if kind == "material":
                have = await self._repository.add_stock(connection, user_id, item_key, quantity)
            else:
                for _ in range(quantity):
                    await self._repository.add_equipment(connection, user_id, kind, item_key, rank)
                have = quantity

        log.info("%s comprou %s na Loja do bot por %s.", user_id, note, total)
        return TradeResult(line.name, quantity, total, have)


@dataclass(frozen=True, slots=True)
class _Context:
    """O que o cálculo da forja precisa saber do caçador naquele momento."""

    equipment: list[Equipment]
    stock: dict[str, int]
    balance: Balance
    weapon_id: int | None
    armor_id: int | None
