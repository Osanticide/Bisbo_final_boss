"""Botões e andamento dos jogos da 7B: Crash, Crash Party, Mines e Scratch.

Cada jogo aberto guarda a aposta no banco (casino_open_games) até acabar.
Se o bot reiniciar no meio, a aposta é devolvida quando ele ligar.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

import discord

from bisbo.casino.blackjack import BlackjackHand
from bisbo.casino.live import (
    CRASH_TICK_SECONDS,
    MINES_COLUMNS,
    TICKETS,
    CellState,
    MinesBoard,
    Ticket,
    crash_multiplier_at,
    crash_point,
    crash_seconds_to,
)
from bisbo.casino.service import CasinoError, CloseResult, OpenGame, PlayResult
from bisbo.economy.money import EconomyError, format_money
from bisbo.texts import Texts
from bisbo.ui.casino_embed import (
    MINES_EMOJI,
    PartyPlayer,
    build_blackjack_embed,
    build_casino_error_embed,
    build_crash_embed,
    build_mines_embed,
    build_party_cancelled_embed,
    build_party_flight_embed,
    build_party_lobby_embed,
    build_play_embed,
    build_scratch_embed,
)
from bisbo.ui.economy_embed import build_economy_error_embed

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

_rng = random.SystemRandom()

ABANDON_SECONDS = 120  # Mines e Scratch: 2 minutos sem clicar
PARTY_LOBBY_SECONDS = 60
PARTY_AMOUNTS = (("100", "100"), ("500", "500"), ("1.000", "1000"), ("10.000", "10000"))

# Anuncia vitória grande: (membro, resultado) → mensagem no canal.
Announcer = Callable[[discord.abc.User, CloseResult | PlayResult], Awaitable[None]]


async def _ephemeral_error(interaction: discord.Interaction, embed: discord.Embed) -> None:
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)


def _disable_all(view: discord.ui.View) -> None:
    for item in view.children:
        if isinstance(item, discord.ui.Button):
            item.disabled = True


# --- Crash solo -----------------------------------------------------------------------------------


class CrashView(discord.ui.View):
    def __init__(
        self,
        bot: BisboBot,
        member: discord.abc.User,
        game: OpenGame,
        *,
        note: str,
        color: discord.Colour | int | None,
        announce: Announcer,
    ):
        super().__init__(timeout=None)
        self.bot = bot
        self.texts: Texts = bot.texts
        self.member = member
        self.game = game
        self.note = note
        self.color = color
        self.announce = announce
        self.point = crash_point(game.factor, _rng)
        self.explode_after = crash_seconds_to(self.point)
        self.started = time.monotonic()
        self.finished = False
        self.lock = asyncio.Lock()
        self.message: discord.InteractionMessage | None = None
        self.cashout.label = self.texts.get("casino.crash.button_cashout")

    def _elapsed(self) -> float:
        return time.monotonic() - self.started

    def _embed(self, multiplier: Decimal, result: CloseResult | None = None) -> discord.Embed:
        embed = build_crash_embed(
            self.texts,
            self.member,
            bet=self.game.bet,
            multiplier=multiplier,
            point=self.point,
            result=result,
            finished=self.finished,
        )
        embed.color = self.color
        return embed

    async def start(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._embed(Decimal("1.00")), view=self)
        self.message = await interaction.original_response()
        asyncio.create_task(self._fly_safely())

    async def _fly_safely(self) -> None:
        try:
            await self._fly()
        except Exception:
            log.exception("Erro no voo do Crash de %s (a aposta volta no reinício).", self.member.id)

    async def _fly(self) -> None:
        while True:
            elapsed = self._elapsed()
            if elapsed >= self.explode_after:
                await self._finish(Decimal("0"))
                return
            await asyncio.sleep(min(CRASH_TICK_SECONDS, self.explode_after - elapsed))
            async with self.lock:
                if self.finished:
                    return
                multiplier = crash_multiplier_at(self._elapsed())
                if multiplier >= self.point:
                    continue  # a explosão é tratada no começo do laço
                try:
                    await self.message.edit(embed=self._embed(multiplier), view=self)
                except discord.HTTPException:
                    pass

    async def _finish(self, multiplier: Decimal, interaction: discord.Interaction | None = None) -> None:
        async with self.lock:
            if self.finished:
                return
            self.finished = True
            self.stop()
        result = await self.bot.casino.close_game(self.game, multiplier, note=self.note)
        _disable_all(self)
        shown = multiplier if multiplier > 0 else self.point
        embed = self._embed(shown, result)
        try:
            if interaction is not None:
                await interaction.response.edit_message(embed=embed, view=self)
            else:
                await self.message.edit(embed=embed, view=self)
        except discord.HTTPException:
            pass
        if result is not None and result.announce:
            await self.announce(self.member, result)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.member.id:
            await _ephemeral_error(
                interaction, build_casino_error_embed(self.texts, "not_yours")
            )
            return False
        return True

    @discord.ui.button(style=discord.ButtonStyle.success, emoji="💰")
    async def cashout(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        multiplier = crash_multiplier_at(self._elapsed())
        if multiplier >= self.point:
            await interaction.response.defer()
            await self._finish(Decimal("0"))
            return
        await self._finish(multiplier, interaction)


# --- Crash Party --------------------------------------------------------------------------------------


class PartyRound:
    """Uma rodada de Crash em grupo: 60 s de entrada, depois o mesmo foguete para todos."""

    def __init__(
        self,
        bot: BisboBot,
        opener: discord.abc.User,
        *,
        note: str,
        announce: Announcer,
        on_end: Callable[[], None],
    ):
        self.bot = bot
        self.texts: Texts = bot.texts
        self.opener = opener
        self.note = note
        self.announce = announce
        self.on_end = on_end
        self.players: dict[int, PartyPlayer] = {}
        self.games: dict[int, OpenGame] = {}
        self.state = "lobby"  # lobby → flight → done
        self.closes_at = datetime.now(UTC) + timedelta(seconds=PARTY_LOBBY_SECONDS)
        self.point = crash_point(1.0, _rng)  # sem regras pessoais
        self.explode_after = crash_seconds_to(self.point)
        self.started = 0.0
        self.lock = asyncio.Lock()
        self.message: discord.InteractionMessage | None = None
        self.color = None

    async def start(self, interaction: discord.Interaction) -> None:
        self.color = await self.bot.person_color(self.opener.id)
        await interaction.response.send_message(
            embed=self._lobby_embed(), view=PartyLobbyView(self)
        )
        self.message = await interaction.original_response()
        asyncio.create_task(self._run_safely())

    async def _run_safely(self) -> None:
        try:
            await self._run()
        except Exception:
            log.exception("Erro na rodada de Crash Party (as apostas voltam no reinício).")
        finally:
            self.on_end()

    def _lobby_embed(self) -> discord.Embed:
        embed = build_party_lobby_embed(
            self.texts, self.opener, list(self.players.values()), self.closes_at
        )
        embed.color = self.color
        return embed

    def _flight_embed(self, multiplier: Decimal, *, exploded: bool) -> discord.Embed:
        embed = build_party_flight_embed(
            self.texts,
            self.opener,
            list(self.players.values()),
            multiplier=multiplier,
            point=self.point,
            exploded=exploded,
        )
        embed.color = self.color
        return embed

    async def join(self, interaction: discord.Interaction, raw_bet: str) -> None:
        user = interaction.user
        async with self.lock:
            if self.state != "lobby":
                await _ephemeral_error(
                    interaction, build_casino_error_embed(self.texts, "party_closed")
                )
                return
            if user.id in self.players:
                await _ephemeral_error(
                    interaction, build_casino_error_embed(self.texts, "party_joined")
                )
                return
            try:
                game = await self.bot.casino.open_game(user.id, "crashparty", raw_bet, note=self.note)
            except CasinoError as error:
                await _ephemeral_error(interaction, build_casino_error_embed(self.texts, error.key))
                return
            except EconomyError as error:
                await _ephemeral_error(interaction, build_economy_error_embed(self.texts, error))
                return
            self.games[user.id] = game
            self.players[user.id] = PartyPlayer(member=user, bet=game.bet)

        await interaction.response.send_message(
            self.texts.get(
                "casino.party.joined",
                membro=user.mention, nome=user.display_name, quando="", lista="",
                multiplicador="", explosao="", aposta=format_money(game.bet), premio="",
                participantes=len(self.players),
            ),
            ephemeral=True,
        )
        try:
            await self.message.edit(embed=self._lobby_embed())
        except discord.HTTPException:
            pass

    async def _run(self) -> None:
        await asyncio.sleep(PARTY_LOBBY_SECONDS)
        async with self.lock:
            if not self.players:
                self.state = "done"
                self.on_end()
                try:
                    await self.message.edit(
                        embed=build_party_cancelled_embed(self.texts, self.opener), view=None
                    )
                except discord.HTTPException:
                    pass
                return
            self.state = "flight"
            self.started = time.monotonic()
            self.flight_view = PartyFlightView(self)
            try:
                await self.message.edit(
                    embed=self._flight_embed(Decimal("1.00"), exploded=False),
                    view=self.flight_view,
                )
            except discord.HTTPException:
                pass

        while True:
            elapsed = time.monotonic() - self.started
            if elapsed >= self.explode_after:
                break
            await asyncio.sleep(min(CRASH_TICK_SECONDS, self.explode_after - elapsed))
            async with self.lock:
                multiplier = crash_multiplier_at(time.monotonic() - self.started)
                if multiplier >= self.point:
                    continue  # a explosão é tratada no começo do laço
                try:
                    await self.message.edit(
                        embed=self._flight_embed(multiplier, exploded=False),
                        view=self.flight_view,
                    )
                except discord.HTTPException:
                    pass

        await self._explode()

    async def _explode(self) -> None:
        async with self.lock:
            self.state = "done"
            losers = [uid for uid, p in self.players.items() if p.cashed_at is None]
            for uid in losers:
                await self.bot.casino.close_game(self.games[uid], Decimal("0"), note=self.note)
                self.players[uid].lost = True
            self.flight_view.stop()
            _disable_all(self.flight_view)
            try:
                await self.message.edit(
                    embed=self._flight_embed(self.point, exploded=True), view=self.flight_view
                )
            except discord.HTTPException:
                pass
        self.on_end()

    async def cashout(self, interaction: discord.Interaction) -> None:
        user = interaction.user
        async with self.lock:
            player = self.players.get(user.id)
            if self.state != "flight" or player is None or player.cashed_at is not None or player.lost:
                key = "party_not_in" if player is None else "party_closed"
                await _ephemeral_error(interaction, build_casino_error_embed(self.texts, key))
                return
            multiplier = crash_multiplier_at(time.monotonic() - self.started)
            if multiplier >= self.point:
                await interaction.response.defer()
                return  # tarde demais: a explosão já vai ser mostrada
            result = await self.bot.casino.close_game(self.games[user.id], multiplier, note=self.note)
            if result is None:
                await interaction.response.defer()
                return
            player.cashed_at = multiplier
            player.payout = result.payout
            await interaction.response.edit_message(
                embed=self._flight_embed(multiplier, exploded=False), view=self.flight_view
            )
        if result.announce:
            await self.announce(user, result)


class PartyLobbyView(discord.ui.View):
    def __init__(self, round_: PartyRound):
        super().__init__(timeout=PARTY_LOBBY_SECONDS + 30)
        self.round = round_
        for label, raw in PARTY_AMOUNTS:
            self.add_item(_PartyJoinButton(label, raw))
        self.add_item(
            _PartyJoinButton(round_.texts.get("casino.party.button_all_in", **_blank_party()), "tudo",
                             style=discord.ButtonStyle.danger)
        )


def _blank_party() -> dict[str, str]:
    return {k: "" for k in (
        "membro", "nome", "quando", "lista", "multiplicador", "explosao", "aposta", "premio",
        "participantes",
    )}


class _PartyJoinButton(discord.ui.Button):
    def __init__(self, label: str, raw: str, *, style=discord.ButtonStyle.primary):
        super().__init__(label=label, style=style)
        self.raw = raw

    async def callback(self, interaction: discord.Interaction) -> None:
        view: PartyLobbyView = self.view  # type: ignore[assignment]
        await view.round.join(interaction, self.raw)


class PartyFlightView(discord.ui.View):
    def __init__(self, round_: PartyRound):
        super().__init__(timeout=None)
        self.round = round_
        self.cashout.label = round_.texts.get("casino.party.button_cashout", **_blank_party())

    @discord.ui.button(style=discord.ButtonStyle.success, emoji="💰")
    async def cashout(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self.round.cashout(interaction)


# --- Mines ------------------------------------------------------------------------------------------


class MinesView(discord.ui.View):
    def __init__(
        self,
        bot: BisboBot,
        member: discord.abc.User,
        game: OpenGame,
        mines: int,
        *,
        note: str,
        color: discord.Colour | int | None,
        announce: Announcer,
    ):
        super().__init__(timeout=ABANDON_SECONDS)
        self.bot = bot
        self.texts: Texts = bot.texts
        self.member = member
        self.game = game
        self.note = note
        self.color = color
        self.announce = announce
        self.board = MinesBoard(mines=mines, factor=game.factor)
        self.finished = False
        self.lock = asyncio.Lock()
        self.message: discord.Message | discord.InteractionMessage | None = None

        for index in range(len(self.board.cells)):
            self.add_item(_MineCell(index, row=index // MINES_COLUMNS))
        self.cashout_button = _MinesCashout(self.texts.get("casino.mines.button_cashout", **_blank_mines()))
        self.add_item(self.cashout_button)
        self._refresh()

    def _refresh(self) -> None:
        for item in self.children:
            if isinstance(item, _MineCell):
                cell = self.board.cells[item.index]
                if cell is CellState.HIDDEN:
                    item.emoji = "❔"
                    item.style = discord.ButtonStyle.secondary
                    item.disabled = self.finished
                else:
                    item.emoji = MINES_EMOJI[cell]
                    item.style = (
                        discord.ButtonStyle.success if cell is CellState.DIAMOND
                        else discord.ButtonStyle.danger
                    )
                    item.disabled = True
        self.cashout_button.disabled = self.finished or self.board.found == 0

    def _embed(self, result: CloseResult | None = None, *, abandoned: bool = False) -> discord.Embed:
        embed = build_mines_embed(
            self.texts, self.member, self.board, bet=self.game.bet, result=result, abandoned=abandoned
        )
        embed.color = self.color
        return embed

    async def start(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._embed(), view=self)
        self.message = await interaction.original_response()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.member.id:
            await _ephemeral_error(interaction, build_casino_error_embed(self.texts, "not_yours"))
            return False
        return True

    async def click(self, interaction: discord.Interaction, index: int) -> None:
        async with self.lock:
            if self.finished:
                await interaction.response.defer()
                return
            self.message = interaction.message or self.message
            safe = self.board.reveal(index, _rng)
            if safe and not self.board.finished:
                self._refresh()
                await interaction.response.edit_message(embed=self._embed(), view=self)
                return
        # Explodiu (0) ou achou todos os diamantes (saque automático).
        await self._finish(self.board.multiplier if safe else Decimal("0"), interaction)

    async def cash(self, interaction: discord.Interaction) -> None:
        if self.board.found == 0 or self.board.exploded:
            await interaction.response.defer()
            return
        await self._finish(self.board.multiplier, interaction)

    async def _finish(
        self,
        multiplier: Decimal,
        interaction: discord.Interaction | None = None,
        *,
        abandoned: bool = False,
    ) -> None:
        async with self.lock:
            if self.finished:
                if interaction is not None and not interaction.response.is_done():
                    await interaction.response.defer()
                return
            self.finished = True
            self.stop()
            if self.board.exploded:
                multiplier = Decimal("0")  # pisou na mina: nenhum saque vale depois disso
        result = await self.bot.casino.close_game(self.game, multiplier, note=self.note)
        self.board.show_mines(_rng)
        self._refresh()
        embed = self._embed(result, abandoned=abandoned)
        try:
            if interaction is not None:
                await interaction.response.edit_message(embed=embed, view=self)
            elif self.message is not None:
                await self.message.edit(embed=embed, view=self)
        except discord.HTTPException:
            pass
        if result is not None and result.announce:
            await self.announce(self.member, result)

    async def on_timeout(self) -> None:
        await self._finish(Decimal("0"), abandoned=True)


def _blank_mines() -> dict[str, str]:
    return {k: "" for k in (
        "membro", "nome", "minas", "encontrados", "aposta", "premio", "multiplicador", "proximo",
        "carteira", "parte_jackpot",
    )}


class _MineCell(discord.ui.Button):
    def __init__(self, index: int, *, row: int):
        super().__init__(emoji="❔", style=discord.ButtonStyle.secondary, row=row)
        self.index = index

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.click(interaction, self.index)  # type: ignore[union-attr]


class _MinesCashout(discord.ui.Button):
    def __init__(self, label: str):
        super().__init__(label=label, emoji="💰", style=discord.ButtonStyle.success, row=4)

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.cash(interaction)  # type: ignore[union-attr]


# --- Scratch -------------------------------------------------------------------------------------------


class ScratchView(discord.ui.View):
    """O prêmio já foi pago na compra; os botões só revelam as casas."""

    def __init__(
        self,
        bot: BisboBot,
        member: discord.abc.User,
        ticket: Ticket,
        result: PlayResult,
        *,
        ticket_name: str,
        color: discord.Colour | int | None,
        announce: Announcer,
    ):
        super().__init__(timeout=ABANDON_SECONDS)
        self.bot = bot
        self.texts: Texts = bot.texts
        self.member = member
        self.ticket = ticket
        self.result = result
        self.ticket_name = ticket_name
        self.color = color
        self.announce = announce
        self.revealed = [False] * len(result.outcome.display)
        self.done = False
        self.lock = asyncio.Lock()
        self.message: discord.Message | discord.InteractionMessage | None = None

        for index in range(len(self.revealed)):
            self.add_item(_ScratchCell(index, row=index // 3))
        self.add_item(_ScratchAll(self.texts.get(
            "casino.scratch.button_all", membro="", nome="", bilhete="", aposta=""
        )))

    def _refresh(self) -> None:
        for item in self.children:
            if isinstance(item, _ScratchCell):
                if self.revealed[item.index]:
                    item.emoji = self.result.outcome.display[item.index]
                    item.disabled = True
                    item.style = discord.ButtonStyle.primary
            elif isinstance(item, _ScratchAll):
                item.disabled = self.done

    def _scratching_embed(self) -> discord.Embed:
        embed = build_scratch_embed(self.texts, self.member, self.ticket)
        embed.color = self.color
        return embed

    def _final_embed(self) -> discord.Embed:
        embed = build_play_embed(self.texts, self.member, self.result, choice=self.ticket_name)
        embed.color = self.color
        return embed

    async def start(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._scratching_embed(), view=self)
        self.message = await interaction.original_response()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.member.id:
            await _ephemeral_error(interaction, build_casino_error_embed(self.texts, "not_yours"))
            return False
        return True

    async def reveal(self, interaction: discord.Interaction | None, indexes: list[int]) -> None:
        async with self.lock:
            if self.done:
                if interaction is not None:
                    await interaction.response.defer()
                return
            if interaction is not None:
                self.message = interaction.message or self.message
            for index in indexes:
                self.revealed[index] = True
            finished = all(self.revealed)
            if finished:
                self.done = True
                self.stop()
            self._refresh()
            embed = self._final_embed() if finished else self._scratching_embed()
            try:
                if interaction is not None:
                    await interaction.response.edit_message(embed=embed, view=self)
                elif self.message is not None:
                    await self.message.edit(embed=embed, view=self)
            except discord.HTTPException:
                pass
        if finished and self.result.announce:
            await self.announce(self.member, self.result)

    async def on_timeout(self) -> None:
        # Largou o bilhete: o bot raspa o resto (o prêmio já está pago).
        await self.reveal(None, list(range(len(self.revealed))))


class _ScratchCell(discord.ui.Button):
    def __init__(self, index: int, *, row: int):
        super().__init__(emoji="🟨", style=discord.ButtonStyle.secondary, row=row)
        self.index = index

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.reveal(interaction, [self.index])  # type: ignore[union-attr]


class _ScratchAll(discord.ui.Button):
    def __init__(self, label: str):
        super().__init__(label=label, emoji="🪙", style=discord.ButtonStyle.success, row=3)

    async def callback(self, interaction: discord.Interaction) -> None:
        view: ScratchView = self.view  # type: ignore[assignment]
        await view.reveal(interaction, list(range(len(view.revealed))))


# --- Blackjack (7C) ----------------------------------------------------------------------------------


class BlackjackView(discord.ui.View):
    def __init__(
        self,
        bot: BisboBot,
        member: discord.abc.User,
        game: OpenGame,
        *,
        note: str,
        color: discord.Colour | int | None,
        announce: Announcer,
    ):
        super().__init__(timeout=ABANDON_SECONDS)
        self.bot = bot
        self.texts: Texts = bot.texts
        self.member = member
        self.game = game
        self.note = note
        self.color = color
        self.announce = announce
        self.hand = BlackjackHand(factor=game.factor, rng=_rng)
        self.hand.deal()
        self.finished = False
        self.lock = asyncio.Lock()
        self.message: discord.Message | discord.InteractionMessage | None = None

        blank = {k: "" for k in (
            "membro", "nome", "aposta", "premio", "carteira", "parte_jackpot", "cartas", "valor",
        )}
        self.hit_button.label = self.texts.get("casino.blackjack.button_hit", **blank)
        self.stand_button.label = self.texts.get("casino.blackjack.button_stand", **blank)
        self.double_button.label = self.texts.get("casino.blackjack.button_double", **blank)
        self._refresh()

    def _can_double(self) -> bool:
        # Precisa ter na carteira outra aposta igual.
        return self.hand.can_double and self.game.wallet_after >= self.game.bet

    def _refresh(self) -> None:
        self.double_button.disabled = not self._can_double()
        if self.finished:
            _disable_all(self)

    def _embed(self, result: CloseResult | None = None, *, abandoned: bool = False) -> discord.Embed:
        embed = build_blackjack_embed(
            self.texts,
            self.member,
            self.hand,
            bet=self.game.bet,
            can_double=self._can_double(),
            result=result,
            abandoned=abandoned,
        )
        embed.color = self.color
        return embed

    async def start(self, interaction: discord.Interaction) -> None:
        if self.hand.finished:
            # 21 de cara (de alguém): a mão acaba na hora.
            self.finished = True
            self.stop()
            result = await self.bot.casino.close_game(
                self.game, self.hand.multiplier, note=self.note
            )
            await interaction.response.send_message(embed=self._embed(result))
            if result is not None and result.announce:
                await self.announce(self.member, result)
            return
        await interaction.response.send_message(embed=self._embed(), view=self)
        self.message = await interaction.original_response()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.member.id:
            await _ephemeral_error(interaction, build_casino_error_embed(self.texts, "not_yours"))
            return False
        return True

    async def _act(self, interaction: discord.Interaction, action: str) -> None:
        async with self.lock:
            if self.finished:
                await interaction.response.defer()
                return
            self.message = interaction.message or self.message

            if action == "double":
                try:
                    raised = await self.bot.casino.raise_bet(self.game, note=self.note)
                except EconomyError as error:
                    await _ephemeral_error(interaction, build_economy_error_embed(self.texts, error))
                    return
                if raised is None:
                    await interaction.response.defer()
                    return
                self.game = raised
                self.hand.double()
            elif action == "hit":
                self.hand.hit()
            else:
                self.hand.stand()

            if not self.hand.finished:
                self._refresh()
                await interaction.response.edit_message(embed=self._embed(), view=self)
                return

            self.finished = True
            self.stop()
            result = await self.bot.casino.close_game(
                self.game, self.hand.multiplier, note=self.note
            )
            self._refresh()
            await interaction.response.edit_message(embed=self._embed(result), view=self)
        if result is not None and result.announce:
            await self.announce(self.member, result)

    @discord.ui.button(emoji="🃏", style=discord.ButtonStyle.primary)
    async def hit_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._act(interaction, "hit")

    @discord.ui.button(emoji="✋", style=discord.ButtonStyle.secondary)
    async def stand_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._act(interaction, "stand")

    @discord.ui.button(emoji="💰", style=discord.ButtonStyle.success)
    async def double_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._act(interaction, "double")

    async def on_timeout(self) -> None:
        async with self.lock:
            if self.finished:
                return
            self.finished = True
        result = await self.bot.casino.close_game(self.game, Decimal("0"), note=self.note)
        self._refresh()
        if self.message is not None:
            try:
                await self.message.edit(embed=self._embed(result, abandoned=True), view=self)
            except discord.HTTPException:
                pass


def ticket_price(ticket: Ticket) -> Decimal:
    return TICKETS[ticket].price
