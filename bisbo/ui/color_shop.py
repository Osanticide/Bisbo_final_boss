"""Categoria "Cores" da loja do perfil.

Paleta: lista em páginas → escolhe no menu → confirmação (já na cor) → compra.
Cor livre: botão → formulário (código + nome) → confirmação → compra.
Depois da compra: confirmação particular + anúncio público no canal.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal

import discord

from bisbo.colors.rules import NAME_MAX_LENGTH, ColorError
from bisbo.colors.service import BoughtColor, ColorService, ColorShopEntry, CustomColorRequest
from bisbo.economy.money import format_money
from bisbo.texts import Texts
from bisbo.ui.color_embed import (
    SHOP_PAGE_SIZE,
    build_color_announce_embed,
    build_color_confirm_embed,
    build_color_error_embed,
    build_color_purchased_embed,
    build_color_shop_embed,
    page_count,
    page_slice,
)
from bisbo.ui.shop import VIEW_TIMEOUT, ShopHome

log = logging.getLogger(__name__)

BuyAction = Callable[[], Awaitable[BoughtColor]]


class ColorShopCategory:
    emoji = "🎨"

    def __init__(self, texts: Texts, colors: ColorService):
        self.texts = texts
        self.colors = colors

    def label(self) -> str:
        return self.texts.get("colors.shop.category")

    async def open(self, interaction: discord.Interaction, home: ShopHome) -> None:
        await self.show_list(interaction, home, page=0)

    async def show_list(self, interaction: discord.Interaction, home: ShopHome, page: int) -> None:
        entries = await self.colors.shop_entries(interaction.user.id)
        page = min(page, page_count(len(entries), SHOP_PAGE_SIZE) - 1)
        embed = build_color_shop_embed(self.texts, self.colors.catalog, entries, page, home.color)
        await interaction.response.edit_message(
            embed=embed, view=_ColorListView(self, home, entries, page)
        )

    async def show_confirm(
        self,
        interaction: discord.Interaction,
        home: ShopHome,
        page: int,
        *,
        name: str,
        value: int,
        price: Decimal,
        buy: BuyAction,
    ) -> None:
        await interaction.response.edit_message(
            embed=build_color_confirm_embed(self.texts, name, value, price),
            view=_ConfirmView(self, home, page, buy),
        )


class _ColorListView(discord.ui.View):
    def __init__(
        self, shop: ColorShopCategory, home: ShopHome, entries: list[ColorShopEntry], page: int
    ):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.shop = shop
        self.home = home
        self.page = page
        texts = shop.texts
        catalog = shop.colors.catalog
        total_pages = page_count(len(entries), SHOP_PAGE_SIZE)

        buyable = [e.color for e in page_slice(entries, page, SHOP_PAGE_SIZE) if not e.owned]
        if buyable:
            select = discord.ui.Select(
                placeholder=texts.get("colors.shop.select_placeholder"),
                options=[
                    discord.SelectOption(
                        label=color.name,
                        value=color.key,
                        description=f"#{color.value:06X} · {format_money(catalog.palette_price)}",
                    )
                    for color in buyable
                ],
                row=0,
            )
            select.callback = self._on_select
        else:
            select = discord.ui.Select(
                placeholder=texts.get("colors.shop.select_empty"),
                options=[discord.SelectOption(label="—", value="-")],
                disabled=True,
                row=0,
            )
        self.select = select
        self.add_item(select)

        custom = discord.ui.Button(
            label=texts.get("colors.shop.custom_button"),
            emoji="🖌️",
            style=discord.ButtonStyle.primary,
            row=1,
        )
        custom.callback = self._on_custom
        self.add_item(custom)

        previous = discord.ui.Button(emoji="◀️", style=discord.ButtonStyle.secondary, row=1)
        previous.disabled = page <= 0
        previous.callback = self._go(page - 1)
        self.add_item(previous)

        next_ = discord.ui.Button(emoji="▶️", style=discord.ButtonStyle.secondary, row=1)
        next_.disabled = page >= total_pages - 1
        next_.callback = self._go(page + 1)
        self.add_item(next_)

        back = home.back_button()
        back.row = 1
        self.add_item(back)

    def _go(self, page: int):
        async def callback(interaction: discord.Interaction) -> None:
            await self.shop.show_list(interaction, self.home, page)

        return callback

    async def _on_select(self, interaction: discord.Interaction) -> None:
        color = self.shop.colors.catalog.get(self.select.values[0])
        if color is None:
            await self.shop.show_list(interaction, self.home, self.page)
            return

        user_id = interaction.user.id
        colors = self.shop.colors

        async def buy() -> BoughtColor:
            return await colors.buy_palette(user_id, color.key)

        await self.shop.show_confirm(
            interaction, self.home, self.page,
            name=color.name, value=color.value, price=colors.catalog.palette_price, buy=buy,
        )

    async def _on_custom(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_CustomColorModal(self.shop, self.home, self.page))


class _CustomColorModal(discord.ui.Modal):
    def __init__(self, shop: ColorShopCategory, home: ShopHome, page: int):
        texts = shop.texts
        super().__init__(title=texts.get("colors.custom_modal.title"))
        self.shop = shop
        self.home = home
        self.page = page

        self.code_input = discord.ui.TextInput(
            label=texts.get("colors.custom_modal.code_label"),
            placeholder=texts.get("colors.custom_modal.code_placeholder"),
            min_length=3,
            max_length=7,
        )
        self.name_input = discord.ui.TextInput(
            label=texts.get("colors.custom_modal.name_label"),
            placeholder=texts.get("colors.custom_modal.name_placeholder"),
            max_length=NAME_MAX_LENGTH,
        )
        self.add_item(self.code_input)
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        colors = self.shop.colors
        user_id = interaction.user.id

        try:
            request = await colors.prepare_custom(
                user_id, self.code_input.value, self.name_input.value
            )
        except ColorError as error:
            await interaction.response.edit_message(
                embed=build_color_error_embed(self.shop.texts, error),
                view=_BackToListView(self.shop, self.home, self.page),
            )
            return

        async def buy(request: CustomColorRequest = request) -> BoughtColor:
            return await colors.buy_custom(user_id, request)

        await self.shop.show_confirm(
            interaction, self.home, self.page,
            name=request.name, value=request.value, price=colors.catalog.custom_price, buy=buy,
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.error("Erro no formulário de cor livre de %s.", interaction.user.id, exc_info=error)
        if not interaction.response.is_done():
            await interaction.response.send_message(
                embed=build_color_error_embed(self.shop.texts, ColorError("invalid_hex")),
                ephemeral=True,
            )


class _ConfirmView(discord.ui.View):
    def __init__(self, shop: ColorShopCategory, home: ShopHome, page: int, buy: BuyAction):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.shop = shop
        self.home = home
        self.page = page
        self._buy = buy
        texts = shop.texts

        confirm = discord.ui.Button(
            label=texts.get("colors.confirm.confirm"), emoji="✅", style=discord.ButtonStyle.success
        )
        confirm.callback = self._on_confirm
        self.add_item(confirm)

        cancel = discord.ui.Button(
            label=texts.get("colors.confirm.cancel"), emoji="❌", style=discord.ButtonStyle.secondary
        )
        cancel.callback = self._on_cancel
        self.add_item(cancel)

    async def _on_cancel(self, interaction: discord.Interaction) -> None:
        await self.shop.show_list(interaction, self.home, self.page)

    async def _on_confirm(self, interaction: discord.Interaction) -> None:
        texts = self.shop.texts
        back_view = _BackToListView(self.shop, self.home, self.page)

        try:
            bought = await self._buy()
        except ColorError as error:
            await interaction.response.edit_message(
                embed=build_color_error_embed(texts, error), view=back_view
            )
            return

        await interaction.response.edit_message(
            embed=build_color_purchased_embed(texts, interaction.user, bought.name, bought.value),
            view=back_view,
        )

        # Anúncio público no canal onde a loja foi aberta.
        if interaction.channel is not None:
            try:
                await interaction.channel.send(
                    embed=build_color_announce_embed(
                        texts, interaction.user, bought.name, bought.value
                    ),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                log.warning("Não consegui anunciar a compra de %s.", interaction.user.id)


class _BackToListView(discord.ui.View):
    """Depois da compra (ou de um erro): voltar para a lista de cores."""

    def __init__(self, shop: ColorShopCategory, home: ShopHome, page: int):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.shop = shop
        self.home = home
        self.page = page

        button = discord.ui.Button(
            label=shop.label(), emoji=shop.emoji, style=discord.ButtonStyle.primary
        )
        button.callback = self._back
        self.add_item(button)
        self.add_item(home.back_button())

    async def _back(self, interaction: discord.Interaction) -> None:
        await self.shop.show_list(interaction, self.home, self.page)
