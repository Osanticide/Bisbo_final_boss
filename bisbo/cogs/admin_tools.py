"""Ferramentas do dono — TEMPORÁRIO.

/admin dar-cp existe só para testar a loja enquanto ninguém ganha CP.
Sai quando a ferramenta CLI (parte 6) estiver pronta.

Só aparece para quem tem Administrador no servidor, e só funciona para o
dono do bot (dono do app no Developer Portal).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.economy.money import EconomyError, format_money
from bisbo.ui.economy_embed import build_economy_error_embed
from bisbo.ui.embeds import success_embed, warning_embed

if TYPE_CHECKING:
    from bisbo.bot import BisboBot


class AdminToolsCog(commands.Cog):
    admin = app_commands.Group(
        name="admin",
        description="Ferramentas do dono do bot (temporárias).",
        default_permissions=discord.Permissions(administrator=True),
        guild_only=True,
    )

    def __init__(self, bot: BisboBot):
        self.bot = bot

    @admin.command(name="dar-cp", description="[Temporário] Dá CP na carteira de um membro.")
    @app_commands.describe(membro="Quem recebe.", valor="Quanto CP (ex.: 1000 ou 1000,50).")
    async def give_cp(
        self, interaction: discord.Interaction, membro: discord.Member, valor: str
    ) -> None:
        texts = self.bot.texts

        if not await self.bot.is_owner(interaction.user):
            await interaction.response.send_message(
                embed=warning_embed(texts, texts.get("economy.admin.not_owner")),
                ephemeral=True,
            )
            return

        if not self.bot.profiles.can_have_profile(user_id=membro.id, is_bot=membro.bot):
            await interaction.response.send_message(
                embed=warning_embed(texts, texts.get("profile.no_profile.description")),
                ephemeral=True,
            )
            return

        try:
            amount = await self.bot.economy.grant(membro.id, valor)
        except EconomyError as error:
            await interaction.response.send_message(
                embed=build_economy_error_embed(texts, error), ephemeral=True
            )
            return

        fields = {"membro": membro.mention, "nome": membro.display_name, "valor": format_money(amount)}
        await interaction.response.send_message(
            embed=success_embed(
                texts.get("economy.admin.grant_title", **fields),
                texts.get("economy.admin.grant_description", **fields),
            ),
            ephemeral=True,
        )


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(AdminToolsCog(bot))
