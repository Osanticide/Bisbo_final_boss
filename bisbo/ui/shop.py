"""Loja do perfil: tela inicial com um botão por categoria.

Cada categoria (títulos agora, cores na 5C, outros cosméticos depois) é um
objeto com label, emoji e open(). Para criar uma categoria nova, basta
escrever a classe dela e colocá-la na lista ao abrir a loja.
"""

from __future__ import annotations

from typing import Protocol

import discord

from bisbo.texts import Texts
from bisbo.ui.embeds import footer_text

VIEW_TIMEOUT = 300


class ShopCategory(Protocol):
    emoji: str

    def label(self) -> str: ...

    async def open(self, interaction: discord.Interaction, home: ShopHome) -> None: ...


class ShopHome:
    def __init__(self, texts: Texts, categories: list[ShopCategory], color: discord.Color):
        self.texts = texts
        self._categories = categories
        # Cor de perfil de quem abriu a loja (regra do bot).
        self.color = color

    def embed(self) -> discord.Embed:
        embed = discord.Embed(
            title=self.texts.get("shop.home.title"),
            description=self.texts.get("shop.home.description"),
            color=self.color,
        )
        embed.set_footer(text=footer_text(self.texts, self.texts.get("shop.home.footer")))
        return embed

    def view(self) -> discord.ui.View:
        view = discord.ui.View(timeout=VIEW_TIMEOUT)
        for category in self._categories:
            button = discord.ui.Button(
                label=category.label(), emoji=category.emoji, style=discord.ButtonStyle.primary
            )
            button.callback = self._opener(category)
            view.add_item(button)
        return view

    def back_button(self) -> discord.ui.Button:
        """Botão 'Voltar' para as categorias usarem."""

        button = discord.ui.Button(
            label=self.texts.get("shop.home.back"), emoji="🏠", style=discord.ButtonStyle.secondary
        )
        button.callback = self.show
        return button

    async def start(self, interaction: discord.Interaction) -> None:
        """Abre a loja (só quem usou o comando vê)."""

        await interaction.response.send_message(embed=self.embed(), view=self.view(), ephemeral=True)

    async def show(self, interaction: discord.Interaction) -> None:
        """Volta para a tela inicial."""

        await interaction.response.edit_message(embed=self.embed(), view=self.view())

    def _opener(self, category: ShopCategory):
        async def callback(interaction: discord.Interaction) -> None:
            await category.open(interaction, self)

        return callback
