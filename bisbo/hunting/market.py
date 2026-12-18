"""Mercado entre caçadores (MH3.5a), no /camp.

- Anunciar: material ou equipamento (nem equipado nem inicial). O item sai do inventário
  e o preço é o que o bot define na hora: 2× o que ele pagaria. Até 10 anúncios ativos.
- Comprar: os anúncios do mesmo item aparecem juntos; a compra pega do mais antigo e pode
  ser parcial. Ninguém compra de si mesmo. O comprador paga pelo plano da loja; cada
  vendedor recebe 90% da parte dele e os 10% vão para o Bisbo.
- O anúncio vence em 7 dias e o item volta para o inventário. O vendedor pode tirar antes.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.economy.models import Account, Change, EntryKind
from bisbo.economy.money import EconomyError, plan_payment
from bisbo.hunting import rules
from bisbo.hunting.camp import CampService, SellLine, _check_quantity
from bisbo.hunting.service import HuntingError

if TYPE_CHECKING:
    from bisbo.economy.repository import EconomyRepository
    from bisbo.hunting.repository import HuntingRepository

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MarketGroup:
    """Um item à venda no mercado: todos os anúncios dele (menos os seus), juntos."""

    key: str  # "<kind>:<item>:<rank>:<preço>"
    kind: str
    item_key: str
    rank: int
    level: int
    name: str
    monster_key: str
    type_key: str
    unit_price: Decimal
    available: int
    sellers: tuple[tuple[int, int], ...]  # (vendedor, quantidade), do anúncio mais antigo ao mais novo


@dataclass(frozen=True, slots=True)
class MyListing:
    id: int
    kind: str
    item_key: str
    rank: int
    level: int
    name: str
    monster_key: str
    type_key: str
    unit_price: Decimal
    quantity: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class MarketSale:
    """A parte de um vendedor numa compra (para o aviso por mensagem direta)."""

    seller_id: int
    quantity: int
    received: Decimal  # já sem a taxa
    fee: Decimal  # os 10% do Bisbo


@dataclass(frozen=True, slots=True)
class MarketPurchase:
    name: str
    quantity: int
    total: Decimal
    sales: tuple[MarketSale, ...]


@dataclass(frozen=True, slots=True)
class ListingResult:
    name: str
    quantity: int
    unit_price: Decimal
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ReturnedListing:
    """Anúncio que venceu (ou foi tirado): o item voltou para o vendedor."""

    seller_id: int
    name: str
    quantity: int


class MarketService:
    def __init__(
        self,
        camp: CampService,
        repository: HuntingRepository,
        economy: EconomyRepository,
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.camp = camp
        self.catalog = camp.catalog
        self._repository = repository
        self._economy = economy
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    @property
    def bot_user_id(self) -> int:
        return self.camp.bot_user_id

    # --- descrição dos itens -------------------------------------------------------------------

    def _describe(self, kind: str, item_key: str, rank: int) -> tuple[str, str, int, str] | None:
        """(nome, monstro, nível do material, tipo da arma), ou None se o item sumiu do catálogo."""

        if kind == "material":
            material = self.catalog.materials.get(item_key)
            if material is None:
                return None
            return material.name, material.monster, material.level, ""
        source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
        line = source.get(item_key)
        if line is None:
            return None
        name = line.name_for(rank) if kind == "weapon" else line.name
        return name, line.monster, 0, line.type_key if kind == "weapon" else ""

    def base_market_price(self, kind: str, item_key: str, rank: int) -> Decimal:
        """Preço de anúncio sem oferta e demanda (2× o preço base do bot), para o histórico."""

        if kind == "material":
            material = self.catalog.materials[item_key]
            return rules.market_price(rules.material_price(material.tier, material.level))
        source = self.catalog.weapons if kind == "weapon" else self.catalog.armors
        return rules.market_price(rules.equipment_sale_price(source[item_key].tier, rank))

    @staticmethod
    def listing_price(line: SellLine) -> Decimal:
        """Preço de um anúncio: 2× o que o bot pagaria pelo item."""

        return rules.market_price(line.unit_price)

    # --- comprar ---------------------------------------------------------------------------------

    async def groups(self, user_id: int, tab: str) -> list[MarketGroup]:
        """O que está à venda (menos os anúncios do próprio caçador). tab: materials ou equipment."""

        await self.camp.hunting.require_hunter(user_id)
        grouped: dict[tuple[str, str, int, Decimal], list] = {}
        for row in await self._repository.active_listings(self._clock()):
            if row["seller_id"] == user_id or (row["kind"] == "material") != (tab == "materials"):
                continue
            key = (row["kind"], row["item_key"], row["rank"], Decimal(row["unit_price"]))
            grouped.setdefault(key, []).append(row)

        out = []
        for (kind, item_key, rank, price), rows in grouped.items():
            described = self._describe(kind, item_key, rank)
            if described is None:
                continue
            name, monster, level, type_key = described
            sellers: dict[int, int] = {}
            for row in rows:  # já vêm do mais antigo ao mais novo
                sellers[row["seller_id"]] = sellers.get(row["seller_id"], 0) + row["quantity"]
            out.append(
                MarketGroup(
                    key=f"{kind}:{item_key}:{rank}:{price}", kind=kind, item_key=item_key, rank=rank, level=level,
                    name=name, monster_key=monster, type_key=type_key, unit_price=price,
                    available=sum(r["quantity"] for r in rows), sellers=tuple(sellers.items()),
                )
            )
        if tab == "materials":
            return sorted(out, key=lambda g: (self.catalog.materials[g.item_key].tier, g.monster_key, g.level, g.name))
        return sorted(out, key=lambda g: (g.kind != "weapon", -g.unit_price, g.name))

    async def buy(self, user_id: int, key: str, quantity: int) -> MarketPurchase:
        """Compra quantity de um item, do anúncio mais antigo ao mais novo. Tudo ou nada."""

        _check_quantity(quantity)
        try:
            kind, item_key, rank_text, price_text = key.split(":")
            rank, price = int(rank_text), Decimal(price_text)
        except ValueError:
            raise HuntingError("market_gone") from None
        described = self._describe(kind, item_key, rank) if kind in ("material", "weapon", "armor") else None
        if described is None:
            raise HuntingError("market_gone")
        name = described[0]
        note = f"{quantity}× {name}" if kind == "material" else f"{quantity}× {name} (rank {rank})"
        now = self._clock()

        # Quem vende (para travar os saldos de todos juntos); confere de novo dentro da trava.
        sellers = sorted(
            {
                r["seller_id"] for r in await self._repository.active_listings(now)
                if (r["kind"], r["item_key"], r["rank"], Decimal(r["unit_price"])) == (kind, item_key, rank, price)
                and r["seller_id"] != user_id
            }
        )
        async with self._economy.lock([user_id, self.bot_user_id, *sellers]) as (connection, balances):
            if await self._repository.lock_hunter(connection, user_id) is None:
                raise HuntingError("no_hunter")
            rows = await self._repository.lock_listings(
                connection, kind=kind, item_key=item_key, rank=rank, unit_price=price, exclude_seller=user_id, now=now
            )
            rows = [r for r in rows if r["seller_id"] in sellers]  # um vendedor novo no meio do caminho fica fora
            if sum(r["quantity"] for r in rows) < quantity:
                raise HuntingError("market_not_enough", nome=name, tem=sum(r["quantity"] for r in rows))

            total = price * quantity
            balance = balances[user_id]
            try:
                from_wallet, _from_bank = plan_payment(balance.wallet, balance.bank, total)
            except EconomyError:
                raise HuntingError("forge_no_cp", preco=total, faltam=total - balance.total) from None

            # Tira dos anúncios e soma a parte de cada vendedor.
            portions: dict[int, int] = {}
            left = quantity
            for row in rows:
                if left <= 0:
                    break
                use = min(row["quantity"], left)
                await self._repository.set_listing_quantity(connection, row["id"], row["quantity"] - use)
                portions[row["seller_id"]] = portions.get(row["seller_id"], 0) + use
                left -= use

            operation = uuid.uuid4()
            changes: list[Change] = []
            sales: list[MarketSale] = []
            wallet_left = from_wallet
            for seller_id, units in portions.items():
                part = price * units
                from_w = min(wallet_left, part)
                wallet_left -= from_w
                seller_note = f"{units}× {name}" if kind == "material" else f"{units}× {name} (rank {rank})"
                for account, amount in ((Account.WALLET, from_w), (Account.BANK, part - from_w)):
                    if amount > 0:
                        changes.append(
                            Change(user_id, account, -amount, EntryKind.MARKET_BUY, operation,
                                   counterparty_id=seller_id, note=seller_note)
                        )
                fee = rules.market_fee(part)
                changes.append(
                    Change(seller_id, Account.WALLET, part - fee, EntryKind.MARKET_SALE, operation,
                           counterparty_id=user_id, fee=fee, note=seller_note)
                )
                if fee > 0:
                    changes.append(
                        Change(self.bot_user_id, Account.WALLET, fee, EntryKind.MARKET_FEE, operation,
                               counterparty_id=seller_id, note=seller_note)
                    )
                sales.append(MarketSale(seller_id, units, part - fee, fee))
            await self._economy.apply(connection, changes)
            await self.camp.record_move(
                connection, kind=kind, item_key=item_key, rank=rank, side="demand", source="market",
                user_id=user_id, quantity=quantity,
            )

            if kind == "material":
                await self._repository.add_stock(connection, user_id, item_key, quantity)
            else:
                for _ in range(quantity):
                    await self._repository.add_equipment(connection, user_id, kind, item_key, rank)

        log.info("%s comprou %s no mercado por %s.", user_id, note, total)
        return MarketPurchase(name, quantity, total, tuple(sales))

    # --- anunciar --------------------------------------------------------------------------------

    async def listable(self, user_id: int, tab: str) -> list[SellLine]:
        """O que dá para anunciar (as mesmas regras da venda ao bot)."""

        return await self.camp.sell_lines(user_id, tab)

    async def create_listing(self, user_id: int, sell_key: str, quantity: int) -> ListingResult:
        """Anuncia: o item sai do inventário agora, ao preço de 2× o que o bot pagaria."""

        _check_quantity(quantity)
        await self.camp.refresh_factors()
        now = self._clock()
        expires_at = now + timedelta(days=rules.MARKET_DAYS)
        async with self._repository.transaction() as connection:
            hunter = await self._repository.lock_hunter(connection, user_id)
            if hunter is None:
                raise HuntingError("no_hunter")
            if await self._repository.count_listings(connection, user_id, now) >= rules.MARKET_MAX_LISTINGS:
                raise HuntingError("market_full", maximo=rules.MARKET_MAX_LISTINGS)

            camp = self.camp
            if sell_key in self.catalog.materials:
                have = await self._repository.stock_quantity(connection, user_id, sell_key)
                line = camp._material_line(sell_key, have)
                if line is None or have < quantity:
                    raise HuntingError("camp_not_enough", nome=self.catalog.materials[sell_key].name, tem=have)
                await self._repository.set_stock(connection, user_id, sell_key, have - quantity)
            else:
                sellable = camp._sellable(
                    await self._repository.list_equipment(user_id), hunter.weapon_id, hunter.armor_id
                )
                line = next((s for s in camp._equipment_lines(sellable) if s.key == sell_key), None)
                if line is None:
                    raise HuntingError("camp_cannot_sell")
                if line.have < quantity:
                    raise HuntingError("camp_not_enough", nome=line.name, tem=line.have)
                group = [e for e in sellable if (e.kind, e.item_key, e.rank) == (line.kind, line.item_key, line.rank)]
                for e in sorted(group, key=lambda e: -e.id)[:quantity]:
                    await self._repository.delete_equipment(connection, user_id, e.id)

            price = self.listing_price(line)
            await self.camp.record_move(
                connection, kind=line.kind, item_key=line.item_key, rank=line.rank, side="supply", source="listing",
                user_id=user_id, quantity=quantity,
            )
            await self._repository.add_listing(
                connection, seller_id=user_id, kind=line.kind, item_key=line.item_key, rank=line.rank,
                unit_price=price, quantity=quantity, expires_at=expires_at,
            )
        log.info("%s anunciou %s× %s a %s cada.", user_id, quantity, line.name, price)
        return ListingResult(line.name, quantity, price, expires_at)

    # --- meus anúncios, tirar e vencer -----------------------------------------------------------

    async def my_listings(self, user_id: int) -> list[MyListing]:
        await self.camp.hunting.require_hunter(user_id)
        out = []
        for row in await self._repository.seller_listings(user_id, self._clock()):
            described = self._describe(row["kind"], row["item_key"], row["rank"])
            if described is None:
                continue
            name, monster, level, type_key = described
            out.append(
                MyListing(
                    id=row["id"], kind=row["kind"], item_key=row["item_key"], rank=row["rank"], level=level,
                    name=name, monster_key=monster, type_key=type_key, unit_price=Decimal(row["unit_price"]),
                    quantity=row["quantity"], expires_at=row["expires_at"],
                )
            )
        return out

    async def _give_back(self, connection, row) -> ReturnedListing:
        """Devolve o item do anúncio ao vendedor e apaga o anúncio (dentro de uma transação)."""

        await self._repository.set_listing_quantity(connection, row["id"], 0)
        described = self._describe(row["kind"], row["item_key"], row["rank"])
        name = described[0] if described else row["item_key"]
        if described is not None and await self._repository.lock_hunter(connection, row["seller_id"]) is not None:
            if row["kind"] == "material":
                await self._repository.add_stock(connection, row["seller_id"], row["item_key"], row["quantity"])
            else:
                for _ in range(row["quantity"]):
                    await self._repository.add_equipment(
                        connection, row["seller_id"], row["kind"], row["item_key"], row["rank"]
                    )
        return ReturnedListing(row["seller_id"], name, row["quantity"])

    async def cancel(self, user_id: int, listing_id: int) -> ReturnedListing:
        """O vendedor tira o anúncio: o item volta para o inventário."""

        async with self._repository.transaction() as connection:
            row = await self._repository.lock_listing(connection, listing_id)
            if row is None or row["seller_id"] != user_id:
                raise HuntingError("market_gone")
            returned = await self._give_back(connection, row)
            # Tirar desfaz a oferta do anúncio (vencer não: o item ficou sem comprador de verdade).
            await self.camp.record_move(
                connection, kind=row["kind"], item_key=row["item_key"], rank=row["rank"], side="supply",
                source="listing_cancel", user_id=user_id, quantity=-row["quantity"],
            )
        log.info("%s tirou do mercado %s× %s.", user_id, returned.quantity, returned.name)
        return returned

    async def expire(self) -> list[ReturnedListing]:
        """Devolve os anúncios vencidos (chamado de minuto em minuto pela manutenção)."""

        now = self._clock()
        returned = []
        for listing_id in await self._repository.expired_listing_ids(now):
            async with self._repository.transaction() as connection:
                row = await self._repository.lock_listing(connection, listing_id)
                if row is None or row["expires_at"] > now:  # alguém comprou ou tirou antes
                    continue
                returned.append(await self._give_back(connection, row))
        if returned:
            log.info("Anúncios vencidos devolvidos: %d.", len(returned))
        return returned
