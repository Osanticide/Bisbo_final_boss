"""Cassino (pilar 2 + 3) — entrega 7A.

/cassino coinflip escolha valor
/cassino slots valor
/cassino dice aposta valor
/cassino guide        guia com uma página por tema (só quem usou vê)
/cassino ranking      lucro de cada um no cassino (só quem usou vê)
/jackpot valor        quanto está acumulado e quando é o sorteio
/jackpot concorrentes quem jogou desde o último sorteio

Os jogos só funcionam no canal do cassino (CASINO_CHANNEL_ID no .env).
O sorteio do Jackpot do Bisbo roda sozinho: toda segunda às 12h (Brasília).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bisbo.casino.games import Coin, DiceBet
from bisbo.casino.service import CasinoService, PlayResult
from bisbo.economy.money import EconomyError
from bisbo.texts import Texts
from bisbo.ui.casino_embed import (
    GUIDE_PAGES,
    build_announce,
    build_casino_error_embed,
    build_competitors_embed,
    build_draw_announce,
    build_guide_embed,
    build_jackpot_value_embed,
    build_play_embed,
    build_ranking_embed,
    competitor_pages,
    game_name,
)
from bisbo.ui.economy_embed import build_economy_error_embed
from bisbo.ui.paginator import Paginator

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

VALUE_HELP = "Quanto apostar da carteira: 100, 100,50, tudo ou metade."


class CasinoCog(
    commands.GroupCog,
    group_name="cassino",
    group_description="Cassino do Bisbo: jogos, guia e ranking.",
):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        super().__init__()

    @property
    def casino(self) -> CasinoService:
        return self.bot.casino

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    async def cog_load(self) -> None:
        self.jackpot_draw.start()

    async def cog_unload(self) -> None:
        self.jackpot_draw.cancel()

    # --- auxiliares ------------------------------------------------------------------------------

    def _channel_mention(self) -> str:
        channel_id = self.bot.config.casino_channel_id
        return f"<#{channel_id}>" if channel_id else "#cassino"

    async def _check_channel(self, interaction: discord.Interaction) -> bool:
        channel_id = self.bot.config.casino_channel_id
        if channel_id is None:
            embed = build_casino_error_embed(self.texts, "no_channel")
        elif interaction.channel_id != channel_id:
            embed = build_casino_error_embed(
                self.texts, "wrong_channel", canal=self._channel_mention()
            )
        else:
            return True
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return False

    async def _run(
        self,
        interaction: discord.Interaction,
        play: Callable[[], Awaitable[PlayResult]],
        *,
        choice: str = "",
    ) -> None:
        if not await self._check_channel(interaction):
            return
        try:
            result = await play()
        except EconomyError as error:
            await interaction.response.send_message(
                embed=build_economy_error_embed(self.texts, error), ephemeral=True
            )
            return

        user = interaction.user
        color = await self.bot.person_color(user.id)
        embed = build_play_embed(self.texts, user, result, choice=choice)
        embed.color = color
        await interaction.response.send_message(embed=embed)

        if result.announce and interaction.channel is not None:
            content, announce = build_announce(self.texts, user, result)
            announce.color = color
            try:
                await interaction.channel.send(
                    content=content,
                    embed=announce,
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False, roles=False, users=[user]
                    ),
                )
            except discord.HTTPException:
                log.warning("Não consegui anunciar a vitória de %s.", user.id)

    def _note(self, game: str) -> str:
        return game_name(self.texts, game)

    # --- jogos -----------------------------------------------------------------------------------

    @app_commands.command(name="coinflip", description="Cara ou coroa: acertou, dobra a aposta.")
    @app_commands.describe(escolha="Cara ou coroa.", valor=VALUE_HELP)
    @app_commands.choices(
        escolha=[
            app_commands.Choice(name="Cara", value=Coin.HEADS.value),
            app_commands.Choice(name="Coroa", value=Coin.TAILS.value),
        ]
    )
    async def coinflip(
        self, interaction: discord.Interaction, escolha: app_commands.Choice[str], valor: str
    ) -> None:
        coin = Coin(escolha.value)
        await self._run(
            interaction,
            lambda: self.casino.coinflip(
                interaction.user.id, coin, valor, note=self._note("coinflip")
            ),
            choice=self.texts.get(f"casino.coin.{coin.value}"),
        )

    @app_commands.command(name="slots", description="Gira os três rolos do caça-níqueis.")
    @app_commands.describe(valor=VALUE_HELP)
    async def slots(self, interaction: discord.Interaction, valor: str) -> None:
        await self._run(
            interaction,
            lambda: self.casino.slots(interaction.user.id, valor, note=self._note("slots")),
        )

    @app_commands.command(name="dice", description="Joga dois dados: aposte na soma ou na dupla.")
    @app_commands.describe(aposta="No que apostar.", valor=VALUE_HELP)
    @app_commands.choices(
        aposta=[
            app_commands.Choice(name="Acima de 7", value=DiceBet.HIGH.value),
            app_commands.Choice(name="Abaixo de 7", value=DiceBet.LOW.value),
            app_commands.Choice(name="Exatamente 7", value=DiceBet.SEVEN.value),
            app_commands.Choice(name="Dupla (dados iguais)", value=DiceBet.DOUBLE.value),
        ]
    )
    async def dice(
        self, interaction: discord.Interaction, aposta: app_commands.Choice[str], valor: str
    ) -> None:
        bet = DiceBet(aposta.value)
        await self._run(
            interaction,
            lambda: self.casino.dice(interaction.user.id, bet, valor, note=self._note("dice")),
            choice=self.texts.get(f"casino.dice_bets.{bet.value}"),
        )

    # --- guia e ranking ----------------------------------------------------------------------------

    @app_commands.command(name="guide", description="Guia do cassino: jogos, prêmios e jackpot.")
    async def guide(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        color = await self.bot.person_color(user.id)
        channel = self._channel_mention()

        async def render(page: int) -> discord.Embed:
            embed = build_guide_embed(self.texts, page, channel)
            embed.color = color
            return embed

        await Paginator(owner_id=user.id, total_pages=len(GUIDE_PAGES), render=render).start(
            interaction, ephemeral=True
        )

    @app_commands.command(name="ranking", description="Quem mais lucrou (e perdeu) no cassino.")
    async def ranking(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        color = await self.bot.person_color(user.id)
        total_pages = await self.casino.ranking_pages()

        async def render(page: int) -> discord.Embed:
            rows = await self.casino.ranking_page(page)
            embed = build_ranking_embed(self.texts, rows, page=page, total_pages=total_pages)
            embed.color = color
            return embed

        await Paginator(owner_id=user.id, total_pages=total_pages, render=render).start(
            interaction, ephemeral=True
        )

    # --- sorteio do jackpot ------------------------------------------------------------------------

    @tasks.loop(minutes=1)
    async def jackpot_draw(self) -> None:
        try:
            draw = await self.casino.run_due_draw()
        except Exception:
            log.exception("Falha no sorteio do Jackpot do Bisbo.")
            return
        if draw is None:
            return
        if draw.winner_id is None and draw.carried <= 0:
            return  # ninguém jogou e não tem nada acumulado: nada a anunciar

        channel = self.bot.casino_channel
        if channel is None:
            log.warning("Sorteio feito, mas não há canal do cassino para anunciar.")
            return

        winner = None
        if draw.winner_id is not None:
            winner = channel.guild.get_member(draw.winner_id)
            if winner is None:
                try:
                    winner = await self.bot.fetch_user(draw.winner_id)
                except discord.HTTPException:
                    winner = None

        content, embed = build_draw_announce(self.texts, draw, winner)
        if winner is not None:
            embed.color = await self.bot.person_color(winner.id)
        try:
            await channel.send(
                content=content,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[winner] if winner else []
                ),
            )
        except discord.HTTPException:
            log.warning("Não consegui anunciar o sorteio do jackpot.")

    @jackpot_draw.before_loop
    async def _before_draw(self) -> None:
        await self.bot.wait_until_ready()


class JackpotCog(
    commands.GroupCog,
    group_name="jackpot",
    group_description="Jackpot do Bisbo: sorteado toda segunda às 12h.",
):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        super().__init__()

    @app_commands.command(name="valor", description="Quanto tem no Jackpot do Bisbo e quando é o sorteio.")
    async def value(self, interaction: discord.Interaction) -> None:
        info = await self.bot.casino.jackpot_info()
        embed = build_jackpot_value_embed(self.bot.texts, info)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="concorrentes", description="Quem está concorrendo ao jackpot desta semana.")
    async def competitors(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        info = await self.bot.casino.jackpot_info()
        color = await self.bot.person_color(user.id)

        async def render(page: int) -> discord.Embed:
            embed = build_competitors_embed(self.bot.texts, info.competitors, page=page)
            embed.color = color
            return embed

        await Paginator(
            owner_id=user.id, total_pages=competitor_pages(info.competitors), render=render
        ).start(interaction, ephemeral=True)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(CasinoCog(bot))
    await bot.add_cog(JackpotCog(bot))
