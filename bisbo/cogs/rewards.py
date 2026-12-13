"""Rewards (pilar 3) — entrega 6. Nomes em inglês, como no Bisbo.

/reward daily    5 a 500 CP (reset à meia-noite de Brasília)
/reward weekly   200 a 1.000 CP (reset no domingo)
/reward monthly  1.000 a 15.000 CP (reset no dia 1)
/reward info     o que já pode resgatar
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.rewards.rules import RewardKind
from bisbo.rewards.service import RewardError, RewardService
from bisbo.texts import Texts
from bisbo.ui.reward_embed import (
    build_claim_embed,
    build_info_embed,
    build_reward_error_embed,
    reward_name,
)

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)


class RewardsCog(
    commands.GroupCog,
    group_name="reward",
    group_description="Recompensas diária, semanal e mensal.",
):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        super().__init__()

    @property
    def rewards(self) -> RewardService:
        return self.bot.rewards

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    async def _claim(self, interaction: discord.Interaction, kind: RewardKind) -> None:
        user = interaction.user
        try:
            result = await self.rewards.claim(user.id, kind, note=reward_name(self.texts, kind))
        except RewardError as error:
            await interaction.response.send_message(
                embed=build_reward_error_embed(self.texts, error), ephemeral=True
            )
            return

        embed = build_claim_embed(self.texts, user, result)
        embed.color = await self.bot.person_color(user.id)
        await interaction.response.send_message(embed=embed)
        await self.bot.handle_level_up(
            user.id, result.social, member=user, channel=interaction.channel
        )

    @app_commands.command(name="daily", description="Resgata a recompensa diária.")
    async def daily(self, interaction: discord.Interaction) -> None:
        await self._claim(interaction, RewardKind.DAILY)

    @app_commands.command(name="weekly", description="Resgata a recompensa semanal.")
    async def weekly(self, interaction: discord.Interaction) -> None:
        await self._claim(interaction, RewardKind.WEEKLY)

    @app_commands.command(name="monthly", description="Resgata a recompensa mensal.")
    async def monthly(self, interaction: discord.Interaction) -> None:
        await self._claim(interaction, RewardKind.MONTHLY)

    @app_commands.command(name="info", description="Mostra quais recompensas você já pode resgatar.")
    async def info(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        states = await self.rewards.states(user.id)
        profile = await self.bot.profiles.ensure(user.id)
        embed = build_info_embed(self.texts, states, profile.level)
        embed.color = await self.bot.person_color(user.id)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(RewardsCog(bot))
