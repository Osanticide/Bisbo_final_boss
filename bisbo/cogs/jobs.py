"""Módulo de trabalho (pilar 3) — entrega 6.

/trabalho lista      empregos, seu nível em cada um e quanto pagam
/trabalho info       como o trabalho funciona
/trabalho entrar     entra num emprego (precisa estar desempregado)
/trabalho sair       sai do emprego (depois de 24 horas)
/trabalho carteira   histórico de empregos (um por página)
/trabalhar           trabalha (a cada 4 horas) — comando solto, fora do grupo
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.jobs.service import JobError, JobService
from bisbo.texts import Texts
from bisbo.ui.job_embed import (
    build_history_embed,
    build_info_embed,
    build_job_error_embed,
    build_join_embed,
    build_list_embed,
    build_quit_embed,
    build_work_embed,
    list_page_count,
)
from bisbo.ui.paginator import Paginator

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)


class JobsCog(
    commands.GroupCog,
    group_name="trabalho",
    group_description="Empregos, salário e carteira de trabalho.",
):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        super().__init__()

    @property
    def jobs(self) -> JobService:
        return self.bot.jobs

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    async def _send_error(self, interaction: discord.Interaction, error: JobError) -> None:
        await interaction.response.send_message(
            embed=build_job_error_embed(self.texts, error), ephemeral=True
        )

    async def _send(
        self, interaction: discord.Interaction, embed: discord.Embed, *, ephemeral: bool = False
    ) -> None:
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed, ephemeral=ephemeral)

    # --- consulta ------------------------------------------------------------------------

    @app_commands.command(name="lista", description="Mostra os empregos e quanto cada um paga para você.")
    async def list_jobs(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        listings = await self.jobs.listing(user.id)
        color = await self.bot.person_color(user.id)

        async def render(page: int) -> discord.Embed:
            embed = build_list_embed(self.texts, listings, page=page)
            embed.color = color
            return embed

        await Paginator(
            owner_id=user.id, total_pages=list_page_count(len(listings)), render=render
        ).start(interaction, ephemeral=True)

    @app_commands.command(name="info", description="Explica como o trabalho funciona.")
    async def info(self, interaction: discord.Interaction) -> None:
        await self._send(interaction, build_info_embed(self.texts), ephemeral=True)

    # --- entrar e sair -------------------------------------------------------------------

    @app_commands.command(name="entrar", description="Entra num emprego.")
    @app_commands.describe(emprego="O emprego que você quer.")
    async def join(self, interaction: discord.Interaction, emprego: str) -> None:
        try:
            status = await self.jobs.join(interaction.user.id, emprego)
        except JobError as error:
            await self._send_error(interaction, error)
            return
        await self._send(interaction, build_join_embed(self.texts, status))

    @join.autocomplete("emprego")
    async def join_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        typed = current.casefold()
        return [
            app_commands.Choice(name=f"{job.emoji} {job.name}", value=job.key)
            for job in self.jobs.catalog.active()
            if typed in job.name.casefold() or typed in job.key
        ][:25]

    @app_commands.command(name="sair", description="Sai do emprego atual (depois de 24 horas).")
    async def quit(self, interaction: discord.Interaction) -> None:
        try:
            status = await self.jobs.quit(interaction.user.id)
        except JobError as error:
            await self._send_error(interaction, error)
            return
        await self._send(interaction, build_quit_embed(self.texts, status))

    # --- carteira de trabalho ----------------------------------------------------------------

    @app_commands.command(name="carteira", description="Mostra o seu histórico de empregos.")
    async def history(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        color = await self.bot.person_color(user.id)
        _, _, total = await self.jobs.history(user.id, 0)

        async def render(page: int) -> discord.Embed:
            contract, progress, count = await self.jobs.history(user.id, page)
            job = self.jobs.catalog.get(contract.job_key) if contract else None
            fallback = contract.job_key if contract else ""
            embed = build_history_embed(
                self.texts,
                user,
                contract,
                progress,
                job.name if job else fallback,
                job.emoji if job else "",
                page=page,
                total_pages=count,
            )
            embed.color = color
            return embed

        await Paginator(owner_id=user.id, total_pages=total, render=render).start(
            interaction, ephemeral=True
        )


class WorkCog(commands.Cog):
    """/trabalhar fica fora do grupo /trabalho, para ser mais rápido de digitar."""

    def __init__(self, bot: BisboBot):
        self.bot = bot

    @app_commands.command(name="trabalhar", description="Trabalha no seu emprego (a cada 4 horas).")
    async def work(self, interaction: discord.Interaction) -> None:
        texts = self.bot.texts
        try:
            result = await self.bot.jobs.work(interaction.user.id)
        except JobError as error:
            await interaction.response.send_message(
                embed=build_job_error_embed(texts, error), ephemeral=True
            )
            return

        embed = build_work_embed(texts, result)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed)
        # Aviso de nível social no canal onde o comando foi usado.
        await self.bot.handle_level_up(
            interaction.user.id,
            result.social,
            member=interaction.user,
            channel=interaction.channel,
        )


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(JobsCog(bot))
    await bot.add_cog(WorkCog(bot))
