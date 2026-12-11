"""Categoria "Títulos" da loja do perfil.

Fluxo: lista em páginas → escolhe no menu → "Comprar por X CP? ✅ / ❌"
→ compra → confirmação particular + anúncio público no canal.
"""

from __future__ import annotations

import logging

import discord

from bisbo.catalog import Title
from bisbo.economy.money import format_money
from bisbo.texts import Texts
from bisbo.titles.service import ShopEntry, ShopStatus, TitleError, TitleService
from bisbo.ui.shop import VIEW_TIMEOUT, ShopHome
from bisbo.ui.title_embed import (
    SHOP_PAGE_SIZE,
    build_announce_embed,
    build_confirm_embed,
    build_purchased_embed,
    build_title_error_embed,
    build_title_shop_embed,
    page_count,
    page_slice,
)

log = logging.getLogger(__name__)


class TitleShopCategory:
    emoji = "🎖️"

    def __init__(self, texts: Texts, titles: TitleService):
        self.texts = texts
        self.titles = titles

    def label(self) -> str:
        return self.texts.get("titles.shop.category")

    async def open(self, interaction: discord.Interaction, home: ShopHome) -> None:
        await self.show_list(interaction, home, page=0)

    async def show_list(self, interaction: discord.Interaction, home: ShopHome, page: int) -> None:
        entries = await self.titles.shop_entries(interaction.user.id)
        page = min(page, page_count(len(entries), SHOP_PAGE_SIZE) - 1)
        embed = build_title_shop_embed(self.texts, entries, page)
        embed.color = home.color
        await interaction.response.edit_message(
            embed=embed, view=_TitleListView(self, home, entries, page)
        )


class _TitleListView(discord.ui.View):
    def __init__(self, shop: TitleShopCategory, home: ShopHome, entries: list[ShopEntry], page: int):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.shop = shop
        self.home = home
        self.page = page
        total_pages = page_count(len(entries), SHOP_PAGE_SIZE)
        texts = shop.texts

        buyable = [
            entry.title
            for entry in page_slice(entries, page, SHOP_PAGE_SIZE)
            if entry.status is ShopStatus.BUYABLE
        ]

        if buyable:
            select = discord.ui.Select(
                placeholder=texts.get("titles.shop.select_placeholder"),
                options=[
                    discord.SelectOption(
                        label=title.name, value=title.key, description=format_money(title.price)
                    )
                    for title in buyable
                ],
                row=0,
            )
            select.callback = self._on_select
        else:
            # O Discord exige pelo menos uma opção, mesmo desativado.
            select = discord.ui.Select(
                placeholder=texts.get("titles.shop.select_empty"),
                options=[discord.SelectOption(label="—", value="-")],
                disabled=True,
                row=0,
            )
        self.select = select
        self.add_item(select)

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
        title = self.shop.titles.catalog.get(self.select.values[0])
        if title is None:
            await self.shop.show_list(interaction, self.home, self.page)
            return

        embed = build_confirm_embed(self.shop.texts, title)
        embed.color = self.home.color
        await interaction.response.edit_message(
            embed=embed, view=_ConfirmView(self.shop, self.home, title, self.page)
        )


class _ConfirmView(discord.ui.View):
    def __init__(self, shop: TitleShopCategory, home: ShopHome, title: Title, page: int):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.shop = shop
        self.home = home
        self.item_title = title
        self.page = page
        texts = shop.texts

        confirm = discord.ui.Button(
            label=texts.get("titles.confirm.confirm"), emoji="✅", style=discord.ButtonStyle.success
        )
        confirm.callback = self._on_confirm
        self.add_item(confirm)

        cancel = discord.ui.Button(
            label=texts.get("titles.confirm.cancel"), emoji="❌", style=discord.ButtonStyle.secondary
        )
        cancel.callback = self._on_cancel
        self.add_item(cancel)

    async def _on_cancel(self, interaction: discord.Interaction) -> None:
        await self.shop.show_list(interaction, self.home, self.page)

    async def _on_confirm(self, interaction: discord.Interaction) -> None:
        texts = self.shop.texts
        back_view = _BackToListView(self.shop, self.home, self.page)

        try:
            title = await self.shop.titles.buy(interaction.user.id, self.item_title.key)
        except TitleError as error:
            await interaction.response.edit_message(
                embed=build_title_error_embed(texts, error), view=back_view
            )
            return

        purchased = build_purchased_embed(texts, interaction.user, title)
        purchased.color = self.home.color
        await interaction.response.edit_message(embed=purchased, view=back_view)

        # Anúncio público no canal onde a loja foi aberta.
        if interaction.channel is not None:
            try:
                announce = build_announce_embed(texts, interaction.user, title)
                announce.color = self.home.color
                await interaction.channel.send(
                    embed=announce, allowed_mentions=discord.AllowedMentions.none()
                )
            except discord.HTTPException:
                log.warning("Não consegui anunciar a compra de %s.", interaction.user.id)


class _BackToListView(discord.ui.View):
    """Depois da compra (ou de um erro): voltar para a lista de títulos."""

    def __init__(self, shop: TitleShopCategory, home: ShopHome, page: int):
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
