"""Mesas em grupo da parte 7D: Roulette, Roulette Master, Race e Pool (bolão).

Roulette e Race: a mesa fica 60 s aberta; as apostas ficam no banco
(casino_table_bets) e voltam se o bot reiniciar no meio.
Pool: fica no banco (casino_pools) e os botões continuam funcionando
depois de um reinício (botões "dinâmicos" com o id do bolão).
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import discord

from bisbo.casino.service import BetOutcome, CasinoError, PoolInfo, Settlement
from bisbo.casino.tables import (
    BET_GROUP,
    POOL_EXPIRY_DAYS,
    RACE_TICK_SECONDS,
    SNAILS,
    TABLE_SECONDS,
    TRACK_LENGTH,
    PoolStatus,
    RouletteBet,
    RouletteKind,
    decode_choice,
    encode_choice,
    parse_pool_options,
    pocket_color,
    race_steps,
    race_winner,
    spin,
)
from bisbo.economy.money import EconomyError, format_money
from bisbo.texts import Texts
from bisbo.ui.casino_embed import (
    ROULETTE_EMOJI,
    build_casino_error_embed,
    relative,
)
from bisbo.ui.economy_embed import build_economy_error_embed

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

_rng = random.SystemRandom()

AMOUNTS = (("100", "100"), ("500", "500"), ("1.000", "1000"), ("10.000", "10000"))
COLOR_EMOJI = {"red": "🔴", "black": "⚫", "green": "🟢"}
BET_EMOJI = ROULETTE_EMOJI
MAX_LINES = 25  # linhas de apostas mostradas no embed

Announcer = Callable[[discord.abc.User, Any], Awaitable[None]]
OnPick = Callable[[discord.Interaction, str], Awaitable[None]]


def _blank(keys: frozenset[str] | tuple[str, ...]) -> dict[str, str]:
    return {k: "" for k in keys}


TABLE_FIELDS = (
    "membro", "nome", "quando", "lista", "numero", "cor", "aposta_tipo", "aposta", "premio",
    "participantes", "pista", "caracol", "pote",
)
POOL_FIELDS = (
    "id", "pergunta", "criador", "membro", "opcoes", "total", "opcao", "aposta", "premio",
    "apostadores", "lista", "vencedora", "quando",
)


def _table(texts: Texts, key: str, **fields: Any) -> str:
    return texts.get(key, **{**_blank(TABLE_FIELDS), **fields})


def _pool_text(texts: Texts, key: str, **fields: Any) -> str:
    return texts.get(key, **{**_blank(POOL_FIELDS), **fields})


def _lines(lines: list[str], empty: str) -> str:
    if not lines:
        return empty
    if len(lines) > MAX_LINES:
        return "\n".join(lines[:MAX_LINES] + [f"… +{len(lines) - MAX_LINES}"])
    return "\n".join(lines)


async def _error(interaction: discord.Interaction, embed: discord.Embed) -> None:
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)


def is_admin(interaction: discord.Interaction) -> bool:
    permissions = getattr(interaction.user, "guild_permissions", None)
    return bool(permissions and permissions.administrator)


# --- Valores (mensagem só de quem clicou) ----------------------------------------------------------


class AmountView(discord.ui.View):
    """Botões 100 / 500 / 1.000 / 10.000 / ALL IN."""

    def __init__(self, texts: Texts, on_pick: OnPick):
        super().__init__(timeout=TABLE_SECONDS + 30)
        self.on_pick = on_pick
        for label, raw in AMOUNTS:
            self.add_item(_AmountButton(label, raw))
        self.add_item(
            _AmountButton(
                texts.get("casino.amount.all_in", aposta_tipo=""),
                "tudo",
                style=discord.ButtonStyle.danger,
            )
        )


class _AmountButton(discord.ui.Button):
    def __init__(self, label: str, raw: str, *, style=discord.ButtonStyle.primary):
        super().__init__(label=label, style=style)
        self.raw = raw

    async def callback(self, interaction: discord.Interaction) -> None:
        view: AmountView = self.view  # type: ignore[assignment]
        view.stop()
        await view.on_pick(interaction, self.raw)


class NumberPickView(discord.ui.View):
    """Dois menus (0–18 e 19–36) e depois os valores."""

    def __init__(self, texts: Texts, on_number: Callable[[discord.Interaction, int], Awaitable[None]]):
        super().__init__(timeout=TABLE_SECONDS + 30)
        self.on_number = on_number
        for low, high, key in ((0, 18, "number_low"), (19, 36, "number_high")):
            select = discord.ui.Select(
                placeholder=texts.get(f"casino.amount.{key}", aposta_tipo=""),
                options=[
                    discord.SelectOption(
                        label=str(n), value=str(n), emoji=COLOR_EMOJI[pocket_color(n)]
                    )
                    for n in range(low, high + 1)
                ],
            )
            select.callback = self._make_callback(select)
            self.add_item(select)

    def _make_callback(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.stop()
            await self.on_number(interaction, int(select.values[0]))

        return callback


# --- Roulette ---------------------------------------------------------------------------------------


@dataclass
class _SeatBet:
    member: discord.abc.User
    choice: str
    bet: Decimal


class RouletteRound:
    def __init__(
        self,
        bot: BisboBot,
        opener: discord.abc.User,
        kind: RouletteKind,
        *,
        note: str,
        announce: Announcer,
        on_end: Callable[[], None],
    ):
        self.bot = bot
        self.texts: Texts = bot.texts
        self.opener = opener
        self.kind = kind
        self.note = note
        self.announce = announce
        self.on_end = on_end
        self.round_key = f"{kind.game}:{uuid.uuid4().hex}"
        self.bets: list[_SeatBet] = []
        self.state = "lobby"
        self.closes_at = datetime.now(UTC) + timedelta(seconds=TABLE_SECONDS)
        self.lock = asyncio.Lock()
        self.message: discord.InteractionMessage | None = None
        self.color = None

    # textos

    def bet_label(self, choice: str) -> str:
        bet, number = decode_choice(choice)
        if bet is RouletteBet.NUMBER:
            emoji = COLOR_EMOJI[pocket_color(number)]
            return f"{emoji} " + _table(self.texts, "casino.roulette.number_label", numero=number)
        return f"{BET_EMOJI[bet]} " + _table(self.texts, f"casino.roulette.bet_{bet.value}")

    def _title(self) -> str:
        return _table(self.texts, f"casino.roulette.title_{self.kind.game}")

    def _lobby_embed(self) -> discord.Embed:
        lines = [
            _table(
                self.texts,
                "casino.roulette.bet_line",
                membro=b.member.mention,
                aposta_tipo=self.bet_label(b.choice),
                aposta=format_money(b.bet),
            )
            for b in self.bets
        ]
        embed = discord.Embed(
            title=self._title(),
            description=_table(
                self.texts,
                f"casino.roulette.lobby_{self.kind.game}",
                membro=self.opener.mention,
                quando=relative(self.closes_at),
                participantes=len(self.bets),
                lista=_lines(lines, _table(self.texts, "casino.roulette.empty")),
            ),
        )
        embed.color = self.color
        embed.set_footer(text=_table(self.texts, "casino.roulette.footer"))
        return embed

    # fluxo

    async def start(self, interaction: discord.Interaction) -> None:
        self.color = await self.bot.person_color(self.opener.id)
        await interaction.response.send_message(embed=self._lobby_embed(), view=RouletteLobbyView(self))
        self.message = await interaction.original_response()
        asyncio.create_task(self._run_safely())

    def _rule_error(self, user_id: int, bet: RouletteBet) -> str | None:
        mine = [b for b in self.bets if b.member.id == user_id]
        if self.kind.one_bet_only:
            return "table_one_bet" if mine else None
        group = BET_GROUP[bet]
        if any(BET_GROUP[decode_choice(b.choice)[0]] is group for b in mine):
            return "table_group_bet"
        return None

    async def choose(self, interaction: discord.Interaction, bet: RouletteBet) -> None:
        if self.state != "lobby":
            await _error(interaction, build_casino_error_embed(self.texts, "table_closed"))
            return
        error = self._rule_error(interaction.user.id, bet)
        if error:
            await _error(interaction, build_casino_error_embed(self.texts, error))
            return

        if bet is RouletteBet.NUMBER:

            async def on_number(inner: discord.Interaction, number: int) -> None:
                await self._ask_amount(inner, encode_choice(bet, number), edit=True)

            await interaction.response.send_message(
                self.texts.get("casino.amount.choose_number", aposta_tipo=""),
                view=NumberPickView(self.texts, on_number),
                ephemeral=True,
            )
            return
        await self._ask_amount(interaction, encode_choice(bet), edit=False)

    async def _ask_amount(self, interaction: discord.Interaction, choice: str, *, edit: bool) -> None:
        async def on_pick(inner: discord.Interaction, raw: str) -> None:
            await self.place(inner, choice, raw)

        content = self.texts.get("casino.amount.choose", aposta_tipo=self.bet_label(choice))
        view = AmountView(self.texts, on_pick)
        if edit:
            await interaction.response.edit_message(content=content, view=view)
        else:
            await interaction.response.send_message(content, view=view, ephemeral=True)

    async def place(self, interaction: discord.Interaction, choice: str, raw: str) -> None:
        user = interaction.user
        async with self.lock:
            if self.state != "lobby":
                await _error(interaction, build_casino_error_embed(self.texts, "table_closed"))
                return
            error = self._rule_error(user.id, decode_choice(choice)[0])
            if error:
                await _error(interaction, build_casino_error_embed(self.texts, error))
                return
            try:
                placed = await self.bot.casino.place_table_bet(
                    round_key=self.round_key,
                    game=self.kind.game,
                    user_id=user.id,
                    choice=choice,
                    raw_bet=raw,
                    note=self.note,
                )
            except EconomyError as error:
                await _error(interaction, build_economy_error_embed(self.texts, error))
                return
            self.bets.append(_SeatBet(user, choice, placed.bet))
        await interaction.response.edit_message(
            content=_table(
                self.texts,
                "casino.roulette.placed",
                aposta_tipo=self.bet_label(choice),
                aposta=format_money(placed.bet),
            ),
            view=None,
        )
        try:
            await self.message.edit(embed=self._lobby_embed())
        except discord.HTTPException:
            pass

    async def _run_safely(self) -> None:
        try:
            await self._run()
        except Exception:
            log.exception("Erro na mesa %s (as apostas voltam no reinício).", self.round_key)
        finally:
            self.on_end()

    async def _run(self) -> None:
        await asyncio.sleep(TABLE_SECONDS)
        async with self.lock:
            self.state = "spinning"
        if not self.bets:
            await self.message.edit(
                embed=discord.Embed(
                    title=self._title(),
                    description=_table(self.texts, "casino.roulette.cancelled"),
                    color=self.color,
                ),
                view=None,
            )
            return

        for _ in range(3):
            fake = spin(_rng)
            embed = discord.Embed(
                title=self._title(),
                description=_table(
                    self.texts,
                    "casino.roulette.spinning",
                    cor=COLOR_EMOJI[pocket_color(fake)],
                    numero=fake,
                ),
                color=self.color,
            )
            await self.message.edit(embed=embed, view=None)
            await asyncio.sleep(1.2)

        pocket = spin(_rng)
        settlement = await self.bot.casino.settle_roulette(
            self.round_key, self.kind, pocket, note=self.note
        )
        members = {b.member.id: b.member for b in self.bets}
        lines = []
        for outcome in settlement.outcomes:
            member = members.get(outcome.user_id)
            mention = member.mention if member else f"<@{outcome.user_id}>"
            key = "win_line" if outcome.payout > 0 else "lose_line"
            lines.append(
                _table(
                    self.texts,
                    f"casino.roulette.{key}",
                    membro=mention,
                    aposta_tipo=self.bet_label(outcome.choice),
                    aposta=format_money(outcome.bet),
                    premio=format_money(outcome.payout),
                )
            )
        embed = discord.Embed(
            title=self._title(),
            description=_table(
                self.texts,
                "casino.roulette.result",
                cor=COLOR_EMOJI[pocket_color(pocket)],
                numero=pocket,
                lista=_lines(lines, ""),
            ),
            color=self.color,
        )
        embed.set_footer(text=_table(self.texts, "casino.roulette.footer"))
        await self.message.edit(embed=embed, view=None)
        await _announce_outcomes(settlement, members, self.announce)


class RouletteLobbyView(discord.ui.View):
    def __init__(self, round_: RouletteRound):
        super().__init__(timeout=TABLE_SECONDS + 30)
        self.round = round_
        for bet in RouletteBet:
            label = _table(round_.texts, f"casino.roulette.bet_{bet.value}")
            style = {
                RouletteBet.RED: discord.ButtonStyle.danger,
                RouletteBet.BLACK: discord.ButtonStyle.secondary,
                RouletteBet.GREEN: discord.ButtonStyle.success,
            }.get(bet, discord.ButtonStyle.primary)
            self.add_item(_RouletteBetButton(bet, label, style))


class _RouletteBetButton(discord.ui.Button):
    def __init__(self, bet: RouletteBet, label: str, style: discord.ButtonStyle):
        super().__init__(label=label, emoji=BET_EMOJI[bet], style=style)
        self.bet = bet

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.round.choose(interaction, self.bet)  # type: ignore[union-attr]


async def _announce_outcomes(
    settlement: Settlement, members: dict[int, discord.abc.User], announce: Announcer
) -> None:
    for outcome in settlement.outcomes:
        member = members.get(outcome.user_id)
        if outcome.announce and member is not None:
            await announce(member, _AnnounceShim(outcome))


@dataclass(frozen=True)
class _AnnounceShim:
    """Adapta um BetOutcome ao formato que o anúncio espera."""

    outcome: BetOutcome

    @property
    def game(self) -> str:
        return self.outcome.game

    @property
    def bet(self) -> Decimal:
        return self.outcome.bet

    @property
    def payout(self) -> Decimal:
        return self.outcome.payout


# --- Race ----------------------------------------------------------------------------------------------


class RaceRound:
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
        self.round_key = f"race:{uuid.uuid4().hex}"
        self.bets: list[_SeatBet] = []
        self.state = "lobby"
        self.closes_at = datetime.now(UTC) + timedelta(seconds=TABLE_SECONDS)
        self.lock = asyncio.Lock()
        self.message: discord.InteractionMessage | None = None
        self.color = None

    def _pot(self) -> Decimal:
        return sum((b.bet for b in self.bets), Decimal("0"))

    def _snail(self, index: int) -> str:
        return _table(self.texts, "casino.race.snail", caracol=SNAILS[index])

    def _title(self) -> str:
        return _table(self.texts, "casino.race.title")

    def _lobby_embed(self) -> discord.Embed:
        lines = [
            _table(
                self.texts,
                "casino.race.bet_line",
                membro=b.member.mention,
                caracol=SNAILS[int(b.choice)],
                aposta=format_money(b.bet),
            )
            for b in self.bets
        ]
        embed = discord.Embed(
            title=self._title(),
            description=_table(
                self.texts,
                "casino.race.lobby",
                membro=self.opener.mention,
                quando=relative(self.closes_at),
                pote=format_money(self._pot()),
                participantes=len(self.bets),
                lista=_lines(lines, _table(self.texts, "casino.race.empty")),
            ),
            color=self.color,
        )
        embed.set_footer(text=_table(self.texts, "casino.race.footer"))
        return embed

    @staticmethod
    def track(positions: list[int]) -> str:
        rows = []
        for snail, position in zip(SNAILS, positions):
            position = min(position, TRACK_LENGTH)
            rows.append(
                f"{snail} " + "▫️" * position + "🐌" + "▫️" * (TRACK_LENGTH - position) + "🏁"
            )
        return "\n".join(rows)

    async def start(self, interaction: discord.Interaction) -> None:
        self.color = await self.bot.person_color(self.opener.id)
        await interaction.response.send_message(embed=self._lobby_embed(), view=RaceLobbyView(self))
        self.message = await interaction.original_response()
        asyncio.create_task(self._run_safely())

    async def choose(self, interaction: discord.Interaction, snail: int) -> None:
        if self.state != "lobby":
            await _error(interaction, build_casino_error_embed(self.texts, "table_closed"))
            return
        if any(b.member.id == interaction.user.id for b in self.bets):
            await _error(interaction, build_casino_error_embed(self.texts, "race_one_bet"))
            return

        async def on_pick(inner: discord.Interaction, raw: str) -> None:
            await self.place(inner, snail, raw)

        await interaction.response.send_message(
            self.texts.get("casino.amount.choose", aposta_tipo=self._snail(snail)),
            view=AmountView(self.texts, on_pick),
            ephemeral=True,
        )

    async def place(self, interaction: discord.Interaction, snail: int, raw: str) -> None:
        user = interaction.user
        async with self.lock:
            if self.state != "lobby":
                await _error(interaction, build_casino_error_embed(self.texts, "table_closed"))
                return
            if any(b.member.id == user.id for b in self.bets):
                await _error(interaction, build_casino_error_embed(self.texts, "race_one_bet"))
                return
            try:
                placed = await self.bot.casino.place_table_bet(
                    round_key=self.round_key,
                    game="race",
                    user_id=user.id,
                    choice=str(snail),
                    raw_bet=raw,
                    note=self.note,
                )
            except EconomyError as error:
                await _error(interaction, build_economy_error_embed(self.texts, error))
                return
            self.bets.append(_SeatBet(user, str(snail), placed.bet))
        await interaction.response.edit_message(
            content=_table(
                self.texts,
                "casino.race.placed",
                caracol=SNAILS[snail],
                aposta=format_money(placed.bet),
            ),
            view=None,
        )
        try:
            await self.message.edit(embed=self._lobby_embed())
        except discord.HTTPException:
            pass

    async def _run_safely(self) -> None:
        try:
            await self._run()
        except Exception:
            log.exception("Erro na corrida %s (as apostas voltam no reinício).", self.round_key)
        finally:
            self.on_end()

    async def _run(self) -> None:
        await asyncio.sleep(TABLE_SECONDS)
        async with self.lock:
            self.state = "running"
        if not self.bets:
            await self.message.edit(
                embed=discord.Embed(
                    title=self._title(),
                    description=_table(self.texts, "casino.race.cancelled"),
                    color=self.color,
                ),
                view=None,
            )
            return

        pot = format_money(self._pot())
        frames = race_steps(_rng)
        winner = race_winner(frames, _rng)
        for frame in frames[:-1]:
            embed = discord.Embed(
                title=self._title(),
                description=_table(
                    self.texts, "casino.race.running", pista=self.track(frame), pote=pot
                ),
                color=self.color,
            )
            await self.message.edit(embed=embed, view=None)
            await asyncio.sleep(RACE_TICK_SECONDS)

        settlement = await self.bot.casino.settle_race(self.round_key, winner, note=self.note)
        members = {b.member.id: b.member for b in self.bets}
        if settlement.to_jackpot > 0 and not any(o.payout > 0 for o in settlement.outcomes):
            summary = _table(self.texts, "casino.race.nobody_won", pote=pot)
        else:
            lines = []
            for outcome in settlement.outcomes:
                member = members.get(outcome.user_id)
                mention = member.mention if member else f"<@{outcome.user_id}>"
                if outcome.payout > 0:
                    lines.append(
                        _table(
                            self.texts,
                            "casino.race.win_line",
                            membro=mention,
                            premio=format_money(outcome.payout),
                        )
                    )
                else:
                    lines.append(
                        _table(
                            self.texts,
                            "casino.race.lose_line",
                            membro=mention,
                            caracol=SNAILS[int(outcome.choice)],
                            aposta=format_money(outcome.bet),
                        )
                    )
            summary = _lines(lines, "")

        embed = discord.Embed(
            title=self._title(),
            description=_table(
                self.texts,
                "casino.race.finished",
                pista=self.track(frames[-1]),
                caracol=SNAILS[winner],
                lista=summary,
            ),
            color=self.color,
        )
        embed.set_footer(text=_table(self.texts, "casino.race.footer"))
        await self.message.edit(embed=embed, view=None)
        await _announce_outcomes(settlement, members, self.announce)


class RaceLobbyView(discord.ui.View):
    def __init__(self, round_: RaceRound):
        super().__init__(timeout=TABLE_SECONDS + 30)
        self.round = round_
        for index, snail in enumerate(SNAILS):
            self.add_item(_SnailButton(index, snail))


class _SnailButton(discord.ui.Button):
    def __init__(self, index: int, emoji: str):
        super().__init__(emoji=emoji, label="🐌", style=discord.ButtonStyle.secondary)
        self.index = index

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.view.round.choose(interaction, self.index)  # type: ignore[union-attr]


# --- Pool ---------------------------------------------------------------------------------------------


class PoolModal(discord.ui.Modal):
    def __init__(self, bot: BisboBot, *, on_created: Callable[[discord.Interaction, int], Awaitable[None]]):
        texts = bot.texts
        super().__init__(title=_pool_text(texts, "casino.pool.modal_title"))
        self.bot = bot
        self.on_created = on_created
        self.question = discord.ui.TextInput(
            label=_pool_text(texts, "casino.pool.question_label"),
            placeholder=_pool_text(texts, "casino.pool.question_placeholder"),
            max_length=200,
        )
        self.options = discord.ui.TextInput(
            label=_pool_text(texts, "casino.pool.options_label"),
            placeholder=_pool_text(texts, "casino.pool.options_placeholder"),
            style=discord.TextStyle.paragraph,
            max_length=400,
        )
        self.add_item(self.question)
        self.add_item(self.options)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            pool_id = await self.bot.casino.create_pool(
                interaction.user.id, self.question.value, parse_pool_options(self.options.value)
            )
        except CasinoError as error:
            await _error(interaction, build_casino_error_embed(self.bot.texts, error.key))
            return
        await self.on_created(interaction, pool_id)


def build_pool_message(
    texts: Texts, info: PoolInfo, settlement: Settlement | None = None
) -> tuple[discord.Embed, discord.ui.View | None]:
    pool = info.pool
    expires = pool.created_at + timedelta(days=POOL_EXPIRY_DAYS)
    option_lines = []
    for index, option in enumerate(pool.options):
        mark = "✅ " if pool.winner_index == index else ""
        option_lines.append(
            mark
            + _pool_text(
                texts,
                "casino.pool.option_line",
                opcao=option,
                total=format_money(info.option_total(index)),
                apostadores=info.option_count(index),
            )
        )

    fields: dict[str, Any] = {
        "id": pool.id,
        "pergunta": pool.question,
        "criador": f"<@{pool.creator_id}>",
        "opcoes": "\n".join(option_lines),
        "total": format_money(info.total),
        "apostadores": len(info.bets),
        "quando": discord.utils.format_dt(expires, "R"),
        "vencedora": pool.options[pool.winner_index] if pool.winner_index is not None else "",
    }

    if pool.status == PoolStatus.RESOLVED:
        winners = [o for o in settlement.outcomes if o.payout > 0] if settlement else []
        if settlement is not None and not winners:
            fields["lista"] = _pool_text(texts, "casino.pool.resolved_nobody", **fields)
        else:
            fields["lista"] = _lines(
                [
                    _pool_text(
                        texts,
                        "casino.pool.win_line",
                        membro=f"<@{o.user_id}>",
                        premio=format_money(o.payout),
                    )
                    for o in winners
                ],
                "",
            )
    description = _pool_text(texts, f"casino.pool.{pool.status}", **fields)
    embed = discord.Embed(title=_pool_text(texts, "casino.pool.title", **fields), description=description)
    embed.set_footer(text=_pool_text(texts, "casino.pool.footer", **fields))

    if pool.status not in (PoolStatus.OPEN, PoolStatus.CLOSED):
        return embed, None

    view = discord.ui.View(timeout=None)
    if pool.status == PoolStatus.OPEN:
        for index, option in enumerate(pool.options):
            view.add_item(
                PoolButton(pool.id, "bet", index, label=option[:80], style=discord.ButtonStyle.primary)
            )
        view.add_item(
            PoolButton(
                pool.id, "close", label=_pool_text(texts, "casino.pool.button_close"),
                style=discord.ButtonStyle.secondary, row=1,
            )
        )
    view.add_item(
        PoolButton(
            pool.id, "result", label=_pool_text(texts, "casino.pool.button_result"),
            style=discord.ButtonStyle.success, row=1,
        )
    )
    view.add_item(
        PoolButton(
            pool.id, "cancel", label=_pool_text(texts, "casino.pool.button_cancel"),
            style=discord.ButtonStyle.danger, row=1,
        )
    )
    return embed, view


async def refresh_pool_message(
    bot: BisboBot, pool_id: int, settlement: Settlement | None = None
) -> None:
    info = await bot.casino.pool_info(pool_id)
    if info is None or info.pool.channel_id is None or info.pool.message_id is None:
        return
    channel = bot.get_channel(info.pool.channel_id)
    if not isinstance(channel, discord.abc.Messageable):
        return
    embed, view = build_pool_message(bot.texts, info, settlement)
    if info.pool.creator_id:
        embed.color = await bot.person_color(info.pool.creator_id)
    try:
        await channel.get_partial_message(info.pool.message_id).edit(embed=embed, view=view)
    except discord.HTTPException:
        log.warning("Não consegui atualizar a mensagem do bolão %s.", pool_id)


class PoolButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"pool:(?P<pool>[0-9]+):(?P<action>bet|close|result|cancel)(?::(?P<option>[0-9]+))?",
):
    """Botão do bolão que continua funcionando depois de reiniciar o bot."""

    def __init__(
        self,
        pool_id: int,
        action: str,
        option: int | None = None,
        *,
        label: str | None = None,
        style: discord.ButtonStyle = discord.ButtonStyle.secondary,
        row: int | None = None,
    ):
        custom_id = f"pool:{pool_id}:{action}" + (f":{option}" if option is not None else "")
        super().__init__(discord.ui.Button(label=label, style=style, custom_id=custom_id, row=row))
        self.pool_id = pool_id
        self.action = action
        self.option = option

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]
    ) -> PoolButton:
        option = match["option"]
        return cls(
            int(match["pool"]),
            match["action"],
            int(option) if option is not None else None,
            label=item.label,
            style=item.style,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        bot: BisboBot = interaction.client  # type: ignore[assignment]
        texts = bot.texts
        note = texts.get("casino.games.pool")
        try:
            if self.action == "bet":
                await self._bet(bot, interaction, note)
            elif self.action == "close":
                await bot.casino.close_pool(
                    self.pool_id, interaction.user.id, is_admin=is_admin(interaction)
                )
                await interaction.response.defer()
                await refresh_pool_message(bot, self.pool_id)
            elif self.action == "result":
                await self._ask_result(bot, interaction, note)
            elif self.action == "cancel":
                await bot.casino.cancel_pool(
                    self.pool_id, interaction.user.id, is_admin=is_admin(interaction), note=note
                )
                await interaction.response.defer()
                await refresh_pool_message(bot, self.pool_id)
        except CasinoError as error:
            await _error(interaction, build_casino_error_embed(texts, error.key))

    async def _bet(self, bot: BisboBot, interaction: discord.Interaction, note: str) -> None:
        info = await bot.casino.pool_info(self.pool_id)
        if info is None or info.pool.status != PoolStatus.OPEN or self.option is None:
            raise CasinoError("pool_not_open")
        if info.pool.creator_id == interaction.user.id:
            raise CasinoError("pool_creator_bet")
        option_name = info.pool.options[self.option]
        pool_id, option = self.pool_id, self.option

        async def on_pick(inner: discord.Interaction, raw: str) -> None:
            try:
                bet = await bot.casino.pool_bet(pool_id, inner.user.id, option, raw, note=note)
            except CasinoError as error:
                await _error(inner, build_casino_error_embed(bot.texts, error.key))
                return
            except EconomyError as error:
                await _error(inner, build_economy_error_embed(bot.texts, error))
                return
            await inner.response.edit_message(
                content=_pool_text(
                    bot.texts, "casino.pool.placed", opcao=option_name, aposta=format_money(bet)
                ),
                view=None,
            )
            await refresh_pool_message(bot, pool_id)

        await interaction.response.send_message(
            bot.texts.get("casino.amount.choose", aposta_tipo=option_name),
            view=AmountView(bot.texts, on_pick),
            ephemeral=True,
        )

    async def _ask_result(self, bot: BisboBot, interaction: discord.Interaction, note: str) -> None:
        info = await bot.casino.pool_info(self.pool_id)
        if info is None or info.pool.status not in (PoolStatus.OPEN, PoolStatus.CLOSED):
            raise CasinoError("pool_finished")
        if info.pool.creator_id != interaction.user.id and not is_admin(interaction):
            raise CasinoError("pool_not_owner")

        select = discord.ui.Select(
            placeholder=_pool_text(bot.texts, "casino.pool.result_placeholder"),
            options=[
                discord.SelectOption(label=option[:100], value=str(index))
                for index, option in enumerate(info.pool.options)
            ],
        )
        pool_id = self.pool_id

        async def chosen(inner: discord.Interaction) -> None:
            try:
                settlement = await bot.casino.resolve_pool(
                    pool_id,
                    inner.user.id,
                    int(select.values[0]),
                    is_admin=is_admin(inner),
                    note=note,
                )
            except CasinoError as error:
                await _error(inner, build_casino_error_embed(bot.texts, error.key))
                return
            await inner.response.edit_message(content="✅", view=None)
            await refresh_pool_message(bot, pool_id, settlement)
            cog = bot.get_cog("CasinoCog")
            if cog is not None:
                members = {}
                for outcome in settlement.outcomes:
                    if outcome.announce and inner.guild is not None:
                        member = inner.guild.get_member(outcome.user_id)
                        if member is not None:
                            members[outcome.user_id] = member
                await _announce_outcomes(settlement, members, cog._announce)  # type: ignore[attr-defined]

        select.callback = chosen
        view = discord.ui.View(timeout=120)
        view.add_item(select)
        await interaction.response.send_message(
            _pool_text(bot.texts, "casino.pool.result_placeholder"), view=view, ephemeral=True
        )
