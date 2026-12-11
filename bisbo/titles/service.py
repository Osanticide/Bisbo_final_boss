"""Serviço de títulos: inventário, títulos por nível, equipar e comprar."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum

from bisbo.catalog import Title, TitleCatalog
from bisbo.economy.money import EconomyError
from bisbo.economy.purchase import purchase_changes
from bisbo.economy.repository import EconomyRepository
from bisbo.titles.repository import TitleRepository

log = logging.getLogger(__name__)


class TitleError(Exception):
    """Erro esperado com títulos. key é o texto em titles.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


class ShopStatus(StrEnum):
    BUYABLE = "buyable"
    OWNED = "owned"
    LOCKED = "locked"


@dataclass(frozen=True, slots=True)
class OwnedTitle:
    number: int  # posição na lista (ordem em que conseguiu)
    key: str
    title: Title | None  # None se o título foi apagado do catálogo


@dataclass(frozen=True, slots=True)
class ShopEntry:
    title: Title
    status: ShopStatus


class TitleService:
    def __init__(
        self,
        catalog: TitleCatalog,
        titles: TitleRepository,
        economy: EconomyRepository,
        bot_user_id: int,
    ):
        self.catalog = catalog
        self._titles = titles
        self._economy = economy
        self.bot_user_id = bot_user_id

    # --- inventário ----------------------------------------------------------------

    async def owned(self, user_id: int) -> list[OwnedTitle]:
        rows = await self._titles.list_owned(user_id)
        return [
            OwnedTitle(number=index, key=row.title_key, title=self.catalog.get(row.title_key))
            for index, row in enumerate(rows, start=1)
        ]

    async def equip(self, user_id: int, number: int) -> Title | None:
        """Equipa o título de número N da lista. 0 tira o título (devolve None)."""

        if number == 0:
            await self._titles.set_equipped(user_id, None)
            return None

        owned = await self.owned(user_id)
        if number < 1 or number > len(owned):
            raise TitleError("invalid_number", numero=number)

        entry = owned[number - 1]
        if entry.title is None:
            raise TitleError("title_gone")

        await self._titles.set_equipped(user_id, entry.key)
        return entry.title

    # --- títulos por nível -------------------------------------------------------------

    async def grant_level_titles(self, user_id: int, level: int) -> list[Title]:
        """Dá os títulos de nível que faltam. Devolve só os novos."""

        granted = []
        for title in self.catalog.unlocked_by(level):
            if await self._titles.add_level_title(user_id, title.key):
                granted.append(title)
        return granted

    async def grant_all_level_titles(self) -> int:
        """Retroativo, ao ligar: todos recebem os títulos dos níveis que já passaram."""

        total = 0
        for title in self.catalog.level_titles():
            total += await self._titles.grant_to_everyone_at_level(title.key, title.level)
        if total:
            log.info("%d título(s) de nível entregue(s) retroativamente.", total)
        return total

    # --- loja ---------------------------------------------------------------------------

    async def shop_entries(self, user_id: int) -> list[ShopEntry]:
        owned = await self._titles.owned_keys(user_id)
        entries = []
        for title in self.catalog.shop_titles():
            if title.key in owned:
                status = ShopStatus.OWNED
            elif title.is_level_title:
                status = ShopStatus.LOCKED
            else:
                status = ShopStatus.BUYABLE
            entries.append(ShopEntry(title, status))
        return entries

    async def buy(self, user_id: int, title_key: str) -> Title:
        """Compra um título. O CP vai para a carteira do Bisbo.

        Pagamento: carteira; se não der, banco; se não der, os dois juntos.
        """

        title = self.catalog.get(title_key)
        if title is None or title.price is None or not title.in_shop:
            raise TitleError("not_for_sale")

        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            if await self._titles.owns(connection, user_id, title.key):
                raise TitleError("already_owned")

            balance = balances[user_id]
            try:
                changes = purchase_changes(
                    buyer_id=user_id,
                    bot_user_id=self.bot_user_id,
                    balance=balance,
                    price=title.price,
                    note=title.name,
                )
            except EconomyError:
                raise TitleError(
                    "insufficient", preco=title.price, carteira=balance.wallet, banco=balance.bank
                ) from None

            await self._economy.apply(connection, changes)
            await self._titles.add(connection, user_id, title.key, "purchase")

        log.info("%s comprou o título %s.", user_id, title.key)
        return title
