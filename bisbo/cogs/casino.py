"""Cassino (pilar 2 + 3) — entregas 7A, 7B, 7C e 7D.

/cassino coinflip escolha valor
/cassino slots valor
/cassino dice aposta valor
/cassino crash valor          foguete solo: saque antes de explodir
/cassino crashparty           foguete em grupo: 60 s para entrar
/cassino mines minas valor    campo minado de 20 casas
/cassino scratch bilhete      raspadinha (Bronze, Prata, Ouro)
/cassino blackjack valor      21 contra o dealer do Bisbo (7C)
/cassino roulette             roleta em grupo, uma aposta por pessoa (7D)
/cassino roulettemaster       roleta em grupo, uma aposta de cada tipo (7D)
/cassino race                 corrida de caracóis, pote dividido (7D)
/cassino pool                 bolão sobre algo real, pote dividido (7D)
/cassino guide        guia com uma página por tema (só quem usou vê)
/cassino ranking      lucro de cada um no cassino (só quem usou vê)
/jackpot valor        quanto está acumulado e quando é o sorteio (público)
/jackpot concorrentes quem jogou desde o último sorteio (público)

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
from bisbo.casino.live import MINES_OPTIONS, Ticket
from bisbo.casino.tables import ROULETTE, ROULETTE_MASTER, RouletteKind
from bisbo.casino.service import CasinoError, CasinoService, CloseResult, PlayResult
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
from bisbo.ui.casino_tables import (
    PoolButton,
    PoolModal,
    RaceRound,
    RouletteRound,
    build_pool_message,
    refresh_pool_message,
)
from bisbo.ui.casino_views import BlackjackView, CrashView, MinesView, PartyRound, ScratchView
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
        self._party: PartyRound | None = None
        self._tables: dict[str, RouletteRound | RaceRound] = {}  # uma mesa de cada jogo
        super().__init__()

    @property
    def casino(self) -> CasinoService:
        return self.bot.casino

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    async def cog_load(self) -> None:
        # Jogos que ficaram abertos quando o bot desligou: devolve a aposta.
        refunded = await self.casino.refund_open_games(self._note)
        refunded += await self.casino.refund_table_bets(self._note)
        if refunded:
            log.info("%d aposta(s) de jogos abertos devolvida(s).", refunded)
        # Botões dos bolões continuam funcionando depois de reiniciar.
        self.bot.add_dynamic_items(PoolButton)
        self.jackpot_draw.start()

    async def cog_unload(self) -> None:
        self.jackpot_draw.cancel()
        self.bot.remove_dynamic_items(PoolButton)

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

        if result.announce:
            await self._announce(user, result)

    async def _announce(
        self, member: discord.abc.User, result: PlayResult | CloseResult
    ) -> None:
        """Anúncio escandaloso de vitória grande, no canal do cassino."""

        channel = self.bot.casino_channel
        if channel is None:
            return
        content, announce = build_announce(self.texts, member, result)
        announce.color = await self.bot.person_color(member.id)
        try:
            await channel.send(
                content=content,
                embed=announce,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[member]
                ),
            )
        except discord.HTTPException:
            log.warning("Não consegui anunciar a vitória de %s.", member.id)

    async def _open(
        self, interaction: discord.Interaction, game: str, valor: str
    ):
        """Abre um jogo com botões. Devolve None (e avisa) se não deu."""

        try:
            return await self.casino.open_game(
                interaction.user.id, game, valor, note=self._note(game)
            )
        except CasinoError as error:
            await interaction.response.send_message(
                embed=build_casino_error_embed(self.texts, error.key), ephemeral=True
            )
        except EconomyError as error:
            await interaction.response.send_message(
                embed=build_economy_error_embed(self.texts, error), ephemeral=True
            )
        return None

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

    # --- 7B: jogos com botões -----------------------------------------------------------------------

    @app_commands.command(name="crash", description="Foguete: saque antes que ele exploda.")
    @app_commands.describe(valor=VALUE_HELP)
    async def crash(self, interaction: discord.Interaction, valor: str) -> None:
        if not await self._check_channel(interaction):
            return
        game = await self._open(interaction, "crash", valor)
        if game is None:
            return
        view = CrashView(
            self.bot,
            interaction.user,
            game,
            note=self._note("crash"),
            color=await self.bot.person_color(interaction.user.id),
            announce=self._announce,
        )
        await view.start(interaction)

    @app_commands.command(name="crashparty", description="Crash em grupo: 60 segundos para todo mundo entrar.")
    async def crashparty(self, interaction: discord.Interaction) -> None:
        if not await self._check_channel(interaction):
            return
        if self._party is not None:
            await interaction.response.send_message(
                embed=build_casino_error_embed(self.texts, "party_running"), ephemeral=True
            )
            return

        def ended() -> None:
            self._party = None

        self._party = PartyRound(
            self.bot,
            interaction.user,
            note=self._note("crashparty"),
            announce=self._announce,
            on_end=ended,
        )
        await self._party.start(interaction)

    @app_commands.command(name="mines", description="Campo minado: ache diamantes e saque antes da mina.")
    @app_commands.describe(minas="Quantas minas (mais minas, prêmio maior).", valor=VALUE_HELP)
    @app_commands.choices(
        minas=[app_commands.Choice(name=str(n), value=n) for n in MINES_OPTIONS]
    )
    async def mines(
        self, interaction: discord.Interaction, minas: app_commands.Choice[int], valor: str
    ) -> None:
        if not await self._check_channel(interaction):
            return
        game = await self._open(interaction, "mines", valor)
        if game is None:
            return
        view = MinesView(
            self.bot,
            interaction.user,
            game,
            minas.value,
            note=self._note("mines"),
            color=await self.bot.person_color(interaction.user.id),
            announce=self._announce,
        )
        await view.start(interaction)

    @app_commands.command(name="scratch", description="Raspadinha: três símbolos iguais ganham.")
    @app_commands.describe(bilhete="Qual bilhete comprar.")
    @app_commands.choices(
        bilhete=[
            app_commands.Choice(name="Bronze (100 CP)", value=Ticket.BRONZE.value),
            app_commands.Choice(name="Prata (1.000 CP)", value=Ticket.SILVER.value),
            app_commands.Choice(name="Ouro (10.000 CP)", value=Ticket.GOLD.value),
        ]
    )
    async def scratch(
        self, interaction: discord.Interaction, bilhete: app_commands.Choice[str]
    ) -> None:
        if not await self._check_channel(interaction):
            return
        ticket = Ticket(bilhete.value)
        try:
            result = await self.casino.scratch(
                interaction.user.id, ticket, note=self._note("scratch")
            )
        except EconomyError as error:
            await interaction.response.send_message(
                embed=build_economy_error_embed(self.texts, error), ephemeral=True
            )
            return
        view = ScratchView(
            self.bot,
            interaction.user,
            ticket,
            result,
            ticket_name=self.texts.get(f"casino.tickets.{ticket.value}"),
            color=await self.bot.person_color(interaction.user.id),
            announce=self._announce,
        )
        await view.start(interaction)

    @app_commands.command(name="blackjack", description="21 contra o dealer do Bisbo.")
    @app_commands.describe(valor=VALUE_HELP)
    async def blackjack(self, interaction: discord.Interaction, valor: str) -> None:
        if not await self._check_channel(interaction):
            return
        game = await self._open(interaction, "blackjack", valor)
        if game is None:
            return
        view = BlackjackView(
            self.bot,
            interaction.user,
            game,
            note=self._note("blackjack"),
            color=await self.bot.person_color(interaction.user.id),
            announce=self._announce,
        )
        await view.start(interaction)

    # --- 7D: mesas em grupo e bolão -----------------------------------------------------------------

    async def _open_roulette(self, interaction: discord.Interaction, kind: RouletteKind) -> None:
        if not await self._check_channel(interaction):
            return
        if kind.game in self._tables:
            await interaction.response.send_message(
                embed=build_casino_error_embed(self.texts, "table_running"), ephemeral=True
            )
            return

        def ended() -> None:
            self._tables.pop(kind.game, None)

        round_ = RouletteRound(
            self.bot,
            interaction.user,
            kind,
            note=self._note(kind.game),
            announce=self._announce,
            on_end=ended,
        )
        self._tables[kind.game] = round_
        await round_.start(interaction)

    @app_commands.command(name="roulette", description="Roleta em grupo: uma aposta por pessoa.")
    async def roulette(self, interaction: discord.Interaction) -> None:
        await self._open_roulette(interaction, ROULETTE)

    @app_commands.command(
        name="roulettemaster", description="Roleta em grupo: uma aposta de cada tipo, prêmios menores."
    )
    async def roulettemaster(self, interaction: discord.Interaction) -> None:
        await self._open_roulette(interaction, ROULETTE_MASTER)

    @app_commands.command(name="race", description="Corrida de caracóis: quem acerta divide o pote.")
    async def race(self, interaction: discord.Interaction) -> None:
        if not await self._check_channel(interaction):
            return
        if "race" in self._tables:
            await interaction.response.send_message(
                embed=build_casino_error_embed(self.texts, "table_running"), ephemeral=True
            )
            return

        def ended() -> None:
            self._tables.pop("race", None)

        round_ = RaceRound(
            self.bot, interaction.user, note=self._note("race"), announce=self._announce, on_end=ended
        )
        self._tables["race"] = round_
        await round_.start(interaction)

    @app_commands.command(name="pool", description="Cria um bolão sobre algo real (2 a 5 opções).")
    async def pool(self, interaction: discord.Interaction) -> None:
        if not await self._check_channel(interaction):
            return

        async def created(inner: discord.Interaction, pool_id: int) -> None:
            info = await self.casino.pool_info(pool_id)
            embed, view = build_pool_message(self.texts, info)
            embed.color = await self.bot.person_color(inner.user.id)
            await inner.response.send_message(embed=embed, view=view)
            message = await inner.original_response()
            await self.casino.set_pool_message(pool_id, message.channel.id, message.id)

        await interaction.response.send_modal(PoolModal(self.bot, on_created=created))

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
        # Bolões sem resultado há 7 dias: cancela e devolve as apostas.
        try:
            for pool_id in await self.casino.expire_pools(note=self._note("pool")):
                await refresh_pool_message(self.bot, pool_id)
        except Exception:
            log.exception("Falha ao cancelar bolões vencidos.")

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

    # As duas respostas são públicas: todo mundo no canal vê.

    @app_commands.command(name="valor", description="Quanto tem no Jackpot do Bisbo e quando é o sorteio.")
    async def value(self, interaction: discord.Interaction) -> None:
        info = await self.bot.casino.jackpot_info()
        embed = build_jackpot_value_embed(self.bot.texts, info)
        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed)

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
        ).start(interaction, ephemeral=False)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(CasinoCog(bot))
    await bot.add_cog(JackpotCog(bot))
