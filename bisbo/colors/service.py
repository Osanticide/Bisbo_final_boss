"""Serviço de cores: inventário, escolher a cor e comprar (paleta e cor livre)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal

from bisbo.catalog import ColorCatalog, PaletteColor
from bisbo.colors.repository import ColorRepository
from bisbo.colors.rules import ColorError, format_hex, normalize_color_name, parse_hex
from bisbo.economy.money import EconomyError
from bisbo.economy.purchase import purchase_changes
from bisbo.economy.repository import EconomyRepository

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OwnedColor:
    number: int  # posição na lista (ordem em que comprou)
    name: str
    value: int
    is_custom: bool


@dataclass(frozen=True, slots=True)
class ColorShopEntry:
    color: PaletteColor
    owned: bool


@dataclass(frozen=True, slots=True)
class CustomColorRequest:
    """Cor livre já validada, esperando a confirmação da compra."""

    value: int
    name: str


@dataclass(frozen=True, slots=True)
class BoughtColor:
    name: str
    value: int
    price: Decimal


class ColorService:
    def __init__(
        self,
        catalog: ColorCatalog,
        colors: ColorRepository,
        economy: EconomyRepository,
        bot_user_id: int,
    ):
        self.catalog = catalog
        self._colors = colors
        self._economy = economy
        self.bot_user_id = bot_user_id

    # --- inventário ----------------------------------------------------------------

    async def owned(self, user_id: int) -> list[OwnedColor]:
        rows = await self._colors.list_owned(user_id)
        return [
            OwnedColor(
                number=index, name=row.name, value=row.value, is_custom=row.color_key is None
            )
            for index, row in enumerate(rows, start=1)
        ]

    async def equip(self, user_id: int, number: int) -> OwnedColor | None:
        """Usa a cor de número N da lista. 0 volta para a cor padrão (devolve None)."""

        if number == 0:
            await self._colors.set_current(user_id, None)
            return None

        owned = await self.owned(user_id)
        if number < 1 or number > len(owned):
            raise ColorError("invalid_number", numero=number)

        color = owned[number - 1]
        await self._colors.set_current(user_id, color.value)
        return color

    # --- loja ---------------------------------------------------------------------------

    async def shop_entries(self, user_id: int) -> list[ColorShopEntry]:
        owned = await self._colors.owned_values(user_id)
        return [
            ColorShopEntry(color, owned=color.value in owned)
            for color in self.catalog.shop_colors()
        ]

    async def prepare_custom(self, user_id: int, raw_code: str, raw_name: str) -> CustomColorRequest:
        """Valida o que a pessoa digitou no formulário, antes da confirmação."""

        value = parse_hex(raw_code)
        name = normalize_color_name(raw_name)

        if await self._colors.owns_value_now(user_id, value):
            raise ColorError("already_owned", codigo=format_hex(value))

        return CustomColorRequest(value=value, name=name)

    async def buy_palette(self, user_id: int, color_key: str) -> BoughtColor:
        color = self.catalog.get(color_key)
        if color is None or not color.in_shop:
            raise ColorError("not_for_sale")

        return await self._buy(
            user_id,
            color_key=color.key,
            name=color.name,
            value=color.value,
            price=self.catalog.palette_price,
            source="palette",
        )

    async def buy_custom(self, user_id: int, request: CustomColorRequest) -> BoughtColor:
        return await self._buy(
            user_id,
            color_key=None,
            name=request.name,
            value=request.value,
            price=self.catalog.custom_price,
            source="custom",
        )

    async def _buy(
        self,
        user_id: int,
        *,
        color_key: str | None,
        name: str,
        value: int,
        price: Decimal,
        source: str,
    ) -> BoughtColor:
        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            # Conferido de novo aqui dentro: a pessoa pode ter comprado a mesma
            # cor em outra janela enquanto esta confirmação estava aberta.
            if await self._colors.owns_value(connection, user_id, value):
                raise ColorError("already_owned", codigo=format_hex(value))

            balance = balances[user_id]
            note = f"{name} {format_hex(value)}"
            try:
                changes = purchase_changes(
                    buyer_id=user_id,
                    bot_user_id=self.bot_user_id,
                    balance=balance,
                    price=price,
                    note=note,
                )
            except EconomyError:
                raise ColorError(
                    "insufficient", preco=price, carteira=balance.wallet, banco=balance.bank
                ) from None

            await self._economy.apply(connection, changes)
            await self._colors.add(
                connection, user_id, color_key=color_key, name=name, value=value, source=source
            )

        log.info("%s comprou a cor %s (%s).", user_id, name, format_hex(value))
        return BoughtColor(name=name, value=value, price=price)
