"""/camp: o acampamento do Monster Hunting (forja, loja de itens, venda ao bot e Loja do bot).

Só no canal de caçada e nas threads dele, como o /hunter. A tela é só de quem usou.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.hunting.service import HuntingError
from bisbo.ui import camp_text as ct
from bisbo.ui.camp_views import CampView, banner_file, error_text
from bisbo.ui.embeds import error_embed, warning_embed

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)


class CampCog(commands.Cog):
    def __init__(self, bot: BisboBot):
        self.bot = bot

    @property
    def texts(self):
        return self.bot.texts

    async def _guard(self, interaction: discord.Interaction) -> bool:
        """Só no canal de caçada e nas threads dele."""

        channel_id = self.bot.config.hunt_channel_id
        if channel_id is None:
            text = self.texts.get("hunting.channel.unset")
        elif interaction.channel_id == channel_id or getattr(interaction.channel, "parent_id", None) == channel_id:
            return True
        else:
            text = self.texts.get("hunting.channel.wrong", canal=f"<#{channel_id}>")
        await interaction.response.send_message(
            embed=warning_embed(self.texts, text, title=self.texts.get("camp.errors.title")), ephemeral=True
        )
        return False

    @app_commands.command(name="camp", description="Monster Hunting: o acampamento (forja, lojas e venda ao bot).")
    async def camp(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            sheet = await self.bot.hunting.sheet(user_id)
        except HuntingError as error:
            await interaction.response.send_message(
                embed=error_embed(self.texts, error_text(self.texts, error), title=self.texts.get("camp.errors.title")),
                ephemeral=True,
            )
            return

        file = banner_file()
        view = CampView(
            self.texts,
            user_id,
            await self.bot.person_color(user_id),
            self.bot.camp,
            self.bot.hunting,
            self.bot.hunting.emojis,
            header=ct.menu_header(self.texts, sheet),
            balance=await self.bot.camp.balance(user_id),
            has_banner=file is not None,
        )
        kwargs = {"file": file} if file else {}
        await interaction.response.send_message(view=view, ephemeral=True, **kwargs)
        view.message = await interaction.original_response()


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(CampCog(bot))
