"""Módulo de economia (pilar 3) — entrega 5A.

- /saldo [membro]
- /depositar valor   (carteira → banco, 5% para o Bisbo)
- /sacar valor       (banco → carteira, 5% para o Bisbo)
- /transferir origem valor membro  (5% para o Bisbo; quem recebe ganha
  na mesma conta de onde saiu)
- /extrato           (só o seu, 10 por página)

Valores: 10, 10,50, 10.50, "tudo" ou "metade". O valor digitado é o total
debitado; a taxa sai de dentro dele.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.economy.models import Account
from bisbo.economy.money import EconomyError
from bisbo.economy.service import EconomyService
from bisbo.texts import Texts
from bisbo.ui.economy_embed import (
    build_balance_embed,
    build_economy_error_embed,
    build_move_embed,
    build_statement_embed,
    build_transfer_embed,
)
from bisbo.ui.embeds import warning_embed
from bisbo.ui.paginator import Paginator

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

VALUE_HELP = "Ex.: 10, 10,50, 10.50, tudo ou metade."


class EconomyCog(commands.Cog):
    def __init__(self, bot: BisboBot):
        self.bot = bot

    @property
    def economy(self) -> EconomyService:
        return self.bot.economy

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    async def _send_error(self, interaction: discord.Interaction, error: EconomyError) -> None:
        await interaction.response.send_message(
            embed=build_economy_error_embed(self.texts, error), ephemeral=True
        )

    # --- /saldo -------------------------------------------------------------------

    @app_commands.command(name="saldo", description="Mostra o seu saldo ou o de outro membro.")
    @app_commands.describe(membro="Membro cujo saldo você quer ver (vazio = o seu).")
    async def balance(
        self, interaction: discord.Interaction, membro: discord.Member | None = None
    ) -> None:
        target = membro or interaction.user

        if not self.bot.profiles.can_have_profile(user_id=target.id, is_bot=target.bot):
            await interaction.response.send_message(
                embed=warning_embed(
                    self.texts,
                    self.texts.get("profile.no_profile.description"),
                    title=self.texts.get("profile.no_profile.title"),
                ),
                ephemeral=True,
            )
            return

        await self.bot.profiles.ensure(target.id)
        balance = await self.economy.balance(target.id)
        embed = build_balance_embed(self.texts, target, balance)
        embed.color = await self.bot.person_color(target.id)
        await interaction.response.send_message(embed=embed)

    # --- /depositar e /sacar --------------------------------------------------------------

    @app_commands.command(name="depositar", description="Move CP da carteira para o banco (taxa de 5%).")
    @app_commands.describe(valor=f"Quanto sai da carteira. {VALUE_HELP}")
    async def deposit(self, interaction: discord.Interaction, valor: str) -> None:
        try:
            result = await self.economy.deposit(interaction.user.id, valor)
        except EconomyError as error:
            await self._send_error(interaction, error)
            return

        embed = build_move_embed(self.texts, "deposit", result)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="sacar", description="Move CP do banco para a carteira (taxa de 5%).")
    @app_commands.describe(valor=f"Quanto sai do banco. {VALUE_HELP}")
    async def withdraw(self, interaction: discord.Interaction, valor: str) -> None:
        try:
            result = await self.economy.withdraw(interaction.user.id, valor)
        except EconomyError as error:
            await self._send_error(interaction, error)
            return

        embed = build_move_embed(self.texts, "withdraw", result)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed)

    # --- /transferir --------------------------------------------------------------------

    @app_commands.command(name="transferir", description="Transfere CP para outro membro (taxa de 5%).")
    @app_commands.describe(
        origem="De onde sai o CP (quem recebe ganha no mesmo lugar).",
        valor=f"Total debitado de você. {VALUE_HELP}",
        membro="Quem vai receber.",
    )
    @app_commands.choices(
        origem=[
            app_commands.Choice(name="Carteira", value=Account.WALLET.value),
            app_commands.Choice(name="Banco", value=Account.BANK.value),
        ]
    )
    async def transfer(
        self,
        interaction: discord.Interaction,
        origem: app_commands.Choice[str],
        valor: str,
        membro: discord.Member,
    ) -> None:
        try:
            if membro.bot:
                raise EconomyError("bot_transfer")
            result = await self.economy.transfer(
                interaction.user.id, membro.id, Account(origem.value), valor
            )
        except EconomyError as error:
            await self._send_error(interaction, error)
            return

        embed = build_transfer_embed(self.texts, membro, result)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(
            embed=embed, allowed_mentions=discord.AllowedMentions.none()
        )

    # --- /extrato ------------------------------------------------------------------------

    @app_commands.command(name="extrato", description="Mostra as suas movimentações de CP.")
    async def statement(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        total_pages = await self.economy.statement_pages(user.id)
        color = await self.bot.person_color(user.id)

        async def render(page: int) -> discord.Embed:
            entries = await self.economy.statement_page(user.id, page)
            embed = build_statement_embed(
                self.texts, user, entries, page=page, total_pages=total_pages
            )
            embed.color = color
            return embed

        await Paginator(owner_id=user.id, total_pages=total_pages, render=render).start(
            interaction, ephemeral=True
        )


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(EconomyCog(bot))
