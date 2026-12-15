"""Serviço do cassino: jogadas, Jackpot do Bisbo, ranking e visão da casa."""

from __future__ import annotations

import logging
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from bisbo.casino import house
from bisbo.casino.games import Coin, DiceBet, Outcome, play_coinflip, play_dice, play_slots
from bisbo.casino import tide as tides
from bisbo.casino.house import Hangover, HouseState
from bisbo.casino.tide import TIDE_GAMES, Tide
from bisbo.casino.jackpot import next_draw_after
from bisbo.casino.live import TICKETS, Ticket, play_scratch
from bisbo.casino.tables import (
    POOL_EXPIRY_DAYS,
    POOL_MAX_OPTIONS,
    POOL_MIN_OPTIONS,
    POOL_OPTION_MAX,
    POOL_QUESTION_MAX,
    PoolStatus,
    RouletteKind,
    decode_choice,
    roulette_wins,
    split_pot,
)
from bisbo.casino.repository import (
    CasinoRepository,
    Competitor,
    PlayerTotals,
    PoolBetRow,
    PoolRow,
    RankingRow,
    TableBetRow,
)
from bisbo.economy.models import Account, Change, EntryKind
from bisbo.economy.money import CENT, EconomyError, parse_amount
from bisbo.economy.repository import EconomyRepository

log = logging.getLogger(__name__)

GAMES = (
    "coinflip", "slots", "dice", "crash", "crashparty", "mines", "scratch", "blackjack",
    "roulette", "roulettemaster", "race", "pool",
)
# Jogos solo (com regras pessoais), na ordem em que o admin vê.
SOLO_GAMES = ("coinflip", "slots", "dice", "crash", "mines", "scratch", "blackjack")
RANKING_PAGE_SIZE = 10
COMPETITORS_PAGE_SIZE = 15

Game = Callable[[float, random.Random], Outcome]


@dataclass(frozen=True, slots=True)
class PlayResult:
    game: str
    bet: Decimal
    payout: Decimal
    outcome: Outcome
    wallet_after: Decimal
    jackpot_share: Decimal
    announce: bool

    @property
    def net(self) -> Decimal:
        return self.payout - self.bet


class CasinoError(Exception):
    """Erro esperado no cassino. key é o texto em casino.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


@dataclass(frozen=True, slots=True)
class OpenGame:
    """Jogo com botões em andamento (Crash, Crash em grupo, Mines)."""

    id: int
    user_id: int
    game: str
    bet: Decimal
    factor: float  # fator de sorte da casa (1 no Crash em grupo)
    wallet_after: Decimal


@dataclass(frozen=True, slots=True)
class CloseResult:
    game: str
    bet: Decimal
    payout: Decimal
    multiplier: Decimal
    wallet_after: Decimal
    jackpot_share: Decimal
    announce: bool

    @property
    def net(self) -> Decimal:
        return self.payout - self.bet


@dataclass(frozen=True, slots=True)
class TableBet:
    """Aposta feita numa mesa (Roulette, Roulette Master, Race)."""

    id: int
    user_id: int
    choice: str
    bet: Decimal
    wallet_after: Decimal


@dataclass(frozen=True, slots=True)
class BetOutcome:
    """Resultado de uma aposta de mesa ou bolão."""

    user_id: int
    game: str
    choice: str
    bet: Decimal
    payout: Decimal
    announce: bool


@dataclass(frozen=True, slots=True)
class Settlement:
    outcomes: list[BetOutcome]
    to_jackpot: Decimal  # tudo o que foi para o jackpot nesta rodada
    to_house: Decimal  # tudo o que foi para o Bisbo


@dataclass(frozen=True, slots=True)
class PoolInfo:
    pool: PoolRow
    bets: list[PoolBetRow]

    @property
    def total(self) -> Decimal:
        return sum((b.bet for b in self.bets), Decimal("0"))

    def option_total(self, index: int) -> Decimal:
        return sum((b.bet for b in self.bets if b.option_index == index), Decimal("0"))

    def option_count(self, index: int) -> int:
        return sum(1 for b in self.bets if b.option_index == index)


@dataclass(frozen=True, slots=True)
class JackpotInfo:
    amount: Decimal
    period_start: datetime
    next_draw: datetime
    competitors: list[Competitor]


@dataclass(frozen=True, slots=True)
class DrawResult:
    scheduled_for: datetime
    winner_id: int | None
    amount: Decimal  # o que o ganhador levou (0 se ninguém)
    carried: Decimal  # o que continua acumulado (se ninguém ganhou)
    competitors: int
    next_draw: datetime


@dataclass(frozen=True, slots=True)
class HouseView:
    """O que o /admin cassino mostra (só leitura)."""

    profit_24h: Decimal
    heat: float
    tide: Tide | None  # None = nunca jogou (ou a sessão já acabou: ver tide_active)
    tide_active: bool  # a sessão ainda está valendo?
    streaks: dict[str, int]  # jogo → derrotas seguidas (só os que têm alguma)
    hangovers: dict[str, Hangover]
    totals: PlayerTotals


class CasinoService:
    def __init__(
        self,
        repository: CasinoRepository,
        economy: EconomyRepository,
        *,
        bot_user_id: int,
        rng: random.Random | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._repo = repository
        self._economy = economy
        self.bot_user_id = bot_user_id
        self._rng = rng or random.SystemRandom()
        self._clock = clock

    # --- jogos ---------------------------------------------------------------------------------

    async def coinflip(self, user_id: int, choice: Coin, raw_bet: str, *, note: str) -> PlayResult:
        return await self._play(
            user_id, "coinflip", raw_bet, lambda f, rng: play_coinflip(choice, f, rng), note
        )

    async def slots(self, user_id: int, raw_bet: str, *, note: str) -> PlayResult:
        return await self._play(user_id, "slots", raw_bet, play_slots, note)

    async def dice(self, user_id: int, bet: DiceBet, raw_bet: str, *, note: str) -> PlayResult:
        return await self._play(
            user_id, "dice", raw_bet, lambda f, rng: play_dice(bet, f, rng), note
        )

    async def _house_state(
        self, connection, user_id: int, game: str, now: datetime
    ) -> tuple[HouseState, Tide | None]:
        """O que a casa sabe da pessoa antes da jogada (e a maré já atualizada)."""

        tide = None
        loss_streak = 0
        if game in TIDE_GAMES:
            tide = tides.start_play(await self._repo.tide(connection, user_id), now, self._rng)
            loss_streak = tides.count_loss_streak(
                await self._repo.recent_payouts(connection, user_id, game)
            )
        state = HouseState(
            profit_24h=await self._repo.profit_since(connection, user_id, now - house.HEAT_WINDOW),
            phase=tide.phase if tide is not None else None,
            loss_streak=loss_streak,
            hangover=await self._repo.hangover(connection, user_id, game),
        )
        return state, tide

    async def scratch(self, user_id: int, ticket: Ticket, *, note: str) -> PlayResult:
        """Raspadinha: o resultado sai na compra; os botões só revelam as casas."""

        top = TICKETS[ticket].prizes[0].symbol

        def run(factor: float, rng: random.Random) -> Outcome:
            card = play_scratch(ticket, factor, rng)
            if card.prize is not None:
                label = card.prize.symbol
            elif card.cells.count(top) == 2:
                label = "near_miss"
            else:
                label = "loss"
            return Outcome(card.multiplier, card.cells, label)

        price = TICKETS[ticket].price
        return await self._play(user_id, "scratch", f"{price:f}", run, note)

    async def _play(
        self, user_id: int, game: str, raw_bet: str, run: Game, note: str
    ) -> PlayResult:
        """note: nome do jogo para o extrato."""

        now = self._clock()

        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            wallet = balances[user_id].wallet
            try:
                bet = parse_amount(raw_bet, wallet)
            except EconomyError as error:
                error.fields.setdefault("conta", Account.WALLET)
                error.fields.setdefault("saldo", wallet)
                raise
            if bet > wallet:
                raise EconomyError("insufficient", valor=bet, saldo=wallet, conta=Account.WALLET)

            state, tide = await self._house_state(connection, user_id, game, now)
            luck = house.luck_for(game, state, now)
            outcome = run(luck.factor, self._rng)

            payout = (bet * outcome.multiplier).quantize(CENT, rounding=ROUND_DOWN)
            net = payout - bet
            jackpot_share, house_share = house.split_loss(-net)

            operation = uuid.uuid4()
            changes = []
            if net != 0:
                changes.append(
                    Change(user_id, Account.WALLET, net, EntryKind.CASINO, operation, note=note)
                )
            if house_share > 0:
                changes.append(
                    Change(
                        self.bot_user_id, Account.WALLET, house_share, EntryKind.CASINO_HOUSE,
                        operation, counterparty_id=user_id, note=note,
                    )
                )
            await self._economy.apply(connection, changes)
            if jackpot_share > 0:
                await self._repo.add_to_jackpot(connection, jackpot_share)

            await self._repo.record_play(
                connection, user_id=user_id, game=game, bet=bet, payout=payout, now=now
            )
            if tide is not None:
                await self._repo.save_tide(
                    connection, user_id, tides.after_play(tide, net, now, self._rng)
                )
            await self._repo.set_hangover(
                connection,
                user_id,
                game,
                house.next_hangover(game, state.hangover, outcome.multiplier, now),
            )

        return PlayResult(
            game=game,
            bet=bet,
            payout=payout,
            outcome=outcome,
            wallet_after=wallet + net,
            jackpot_share=jackpot_share,
            announce=house.should_announce(bet, payout),
        )

    # --- jogos com botões (7B) ---------------------------------------------------------------------

    async def open_game(self, user_id: int, game: str, raw_bet: str, *, note: str) -> OpenGame:
        """Tira a aposta da carteira e guarda o jogo aberto."""

        now = self._clock()
        async with self._economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            if await self._repo.open_game_of(connection, user_id) is not None:
                raise CasinoError("already_open")

            wallet = balances[user_id].wallet
            try:
                bet = parse_amount(raw_bet, wallet)
            except EconomyError as error:
                error.fields.setdefault("conta", Account.WALLET)
                error.fields.setdefault("saldo", wallet)
                raise
            if bet > wallet:
                raise EconomyError("insufficient", valor=bet, saldo=wallet, conta=Account.WALLET)

            state, tide = await self._house_state(connection, user_id, game, now)
            luck = house.luck_for(game, state, now)

            await self._economy.apply(
                connection,
                [Change(user_id, Account.WALLET, -bet, EntryKind.CASINO, uuid.uuid4(), note=note)],
            )
            game_id = await self._repo.insert_open_game(connection, user_id, game, bet, now)
            if tide is not None:
                # A sessão (e a fase) já conta a partir do começo do jogo.
                await self._repo.save_tide(connection, user_id, tide)

        return OpenGame(
            id=game_id,
            user_id=user_id,
            game=game,
            bet=bet,
            factor=luck.factor,
            wallet_after=wallet - bet,
        )

    async def raise_bet(self, game: OpenGame, *, note: str) -> OpenGame | None:
        """Dobrar: tira mais uma aposta igual da carteira.
        None = o jogo já tinha sido fechado."""

        async with self._economy.lock([game.user_id]) as (connection, balances):
            wallet = balances[game.user_id].wallet
            if game.bet > wallet:
                raise EconomyError(
                    "insufficient", valor=game.bet, saldo=wallet, conta=Account.WALLET
                )
            new_bet = await self._repo.raise_open_game_bet(connection, game.id, game.bet)
            if new_bet is None:
                return None
            await self._economy.apply(
                connection,
                [
                    Change(
                        game.user_id, Account.WALLET, -game.bet, EntryKind.CASINO, uuid.uuid4(),
                        note=note,
                    )
                ],
            )
        return replace(game, bet=new_bet, wallet_after=wallet - game.bet)

    async def close_game(
        self, game: OpenGame, multiplier: Decimal, *, note: str
    ) -> CloseResult | None:
        """Fecha o jogo pagando aposta × multiplicador (0 = perdeu).
        None = o jogo já tinha sido fechado (clique duplo, tempo esgotado...)."""

        now = self._clock()
        async with self._economy.lock([game.user_id, self.bot_user_id]) as (connection, balances):
            row = await self._repo.take_open_game(connection, game.id)
            if row is None:
                return None

            payout = (row.bet * multiplier).quantize(CENT, rounding=ROUND_DOWN)
            jackpot_share, house_share = house.split_loss(row.bet - payout)

            operation = uuid.uuid4()
            changes = []
            if payout > 0:
                changes.append(
                    Change(game.user_id, Account.WALLET, payout, EntryKind.CASINO, operation, note=note)
                )
            if house_share > 0:
                changes.append(
                    Change(
                        self.bot_user_id, Account.WALLET, house_share, EntryKind.CASINO_HOUSE,
                        operation, counterparty_id=game.user_id, note=note,
                    )
                )
            await self._economy.apply(connection, changes)
            if jackpot_share > 0:
                await self._repo.add_to_jackpot(connection, jackpot_share)

            await self._repo.record_play(
                connection, user_id=game.user_id, game=row.game, bet=row.bet, payout=payout, now=now
            )
            if row.game in TIDE_GAMES:
                current_tide = tides.start_play(
                    await self._repo.tide(connection, game.user_id), now, self._rng
                )
                await self._repo.save_tide(
                    connection,
                    game.user_id,
                    tides.after_play(current_tide, payout - row.bet, now, self._rng),
                )
            if row.game in house.HANGOVER:
                current = await self._repo.hangover(connection, game.user_id, row.game)
                await self._repo.set_hangover(
                    connection,
                    game.user_id,
                    row.game,
                    house.next_hangover(row.game, current, multiplier, now),
                )
            wallet_after = balances[game.user_id].wallet + payout

        return CloseResult(
            game=row.game,
            bet=row.bet,
            payout=payout,
            multiplier=multiplier,
            wallet_after=wallet_after,
            jackpot_share=jackpot_share,
            announce=house.should_announce(row.bet, payout),
        )

    async def refund_open_games(self, note_for: Callable[[str], str]) -> int:
        """Devolve a aposta de todo jogo que ficou aberto (bot reiniciou)."""

        refunded = 0
        for game in await self._repo.all_open_games():
            async with self._economy.lock([game.user_id]) as (connection, _):
                row = await self._repo.take_open_game(connection, game.id)
                if row is None:
                    continue
                await self._economy.apply(
                    connection,
                    [
                        Change(
                            row.user_id, Account.WALLET, row.bet, EntryKind.CASINO_REFUND,
                            uuid.uuid4(), note=note_for(row.game),
                        )
                    ],
                )
            refunded += 1
            log.info("Aposta devolvida: %s (%s, %s CP).", row.user_id, row.game, row.bet)
        return refunded

    # --- mesas em grupo (7D) ------------------------------------------------------------------

    async def place_table_bet(
        self, *, round_key: str, game: str, user_id: int, choice: str, raw_bet: str, note: str
    ) -> TableBet:
        """Tira a aposta da carteira e guarda na mesa."""

        now = self._clock()
        async with self._economy.lock([user_id]) as (connection, balances):
            wallet = balances[user_id].wallet
            bet = self._parse_bet(raw_bet, wallet)
            await self._economy.apply(
                connection,
                [Change(user_id, Account.WALLET, -bet, EntryKind.CASINO, uuid.uuid4(), note=note)],
            )
            bet_id = await self._repo.insert_table_bet(
                connection,
                round_key=round_key,
                user_id=user_id,
                game=game,
                choice=choice,
                bet=bet,
                now=now,
            )
        return TableBet(bet_id, user_id, choice, bet, wallet - bet)

    async def settle_roulette(
        self, round_key: str, kind: RouletteKind, pocket: int, *, note: str
    ) -> Settlement:
        """Paga a rodada da roleta: cada aposta contra a casa (pagamento fixo)."""

        def payouts(rows: list[TableBetRow]) -> tuple[dict[int, Decimal], Decimal, Decimal]:
            result: dict[int, Decimal] = {}
            house_loss = Decimal("0")
            for row in rows:
                bet, number = decode_choice(row.choice)
                won = roulette_wins(bet, number, pocket)
                payout = (
                    (row.bet * kind.payouts[bet]).quantize(CENT, rounding=ROUND_DOWN)
                    if won
                    else Decimal("0.00")
                )
                result[row.id] = payout
                house_loss += max(row.bet - payout, Decimal("0"))
            return result, house_loss, Decimal("0.00")

        return await self._settle_table(round_key, payouts, note=note)

    async def settle_race(self, round_key: str, winner: int, *, note: str) -> Settlement:
        """Paga a corrida: quem apostou no vencedor divide o pote (menos 10% da casa)."""

        def payouts(rows: list[TableBetRow]) -> tuple[dict[int, Decimal], Decimal, Decimal]:
            split = split_pot(
                {row.id: row.bet for row in rows},
                {row.id for row in rows if int(row.choice) == winner},
            )
            result = {row.id: split.payouts.get(row.id, Decimal("0.00")) for row in rows}
            return result, split.house, split.to_jackpot

        return await self._settle_table(round_key, payouts, note=note)

    async def _settle_table(self, round_key: str, compute, *, note: str) -> Settlement:
        bets = await self._repo.table_bets(round_key)
        if not bets:
            return Settlement([], Decimal("0.00"), Decimal("0.00"))

        users = sorted({b.user_id for b in bets})
        async with self._economy.lock([*users, self.bot_user_id]) as (connection, _):
            rows = await self._repo.take_table_bets(connection, round_key)
            if not rows:
                return Settlement([], Decimal("0.00"), Decimal("0.00"))
            payouts, house_loss, direct_jackpot = compute(rows)
            return await self._pay(connection, rows, payouts, house_loss, direct_jackpot, note)

    async def _pay(
        self,
        connection,
        rows: list[TableBetRow] | list[PoolBetRow],
        payouts: dict[int, Decimal],
        house_loss: Decimal,
        direct_jackpot: Decimal,
        note: str,
        *,
        game: str | None = None,
    ) -> Settlement:
        """Credita prêmios, manda a parte da casa (15% jackpot / 85% Bisbo) e
        o que for direto para o jackpot. As apostas já saíram das carteiras."""

        now = self._clock()
        jackpot_share, house_share = house.split_loss(house_loss)
        operation = uuid.uuid4()
        changes = [
            Change(row.user_id, Account.WALLET, payouts[row.id], EntryKind.CASINO, operation, note=note)
            for row in rows
            if payouts[row.id] > 0
        ]
        if house_share > 0:
            changes.append(
                Change(
                    self.bot_user_id, Account.WALLET, house_share, EntryKind.CASINO_HOUSE,
                    operation, note=note,
                )
            )
        await self._economy.apply(connection, changes)
        to_jackpot = jackpot_share + direct_jackpot
        if to_jackpot > 0:
            await self._repo.add_to_jackpot(connection, to_jackpot)

        outcomes = []
        for row in rows:
            row_game = game or row.game  # type: ignore[union-attr]
            choice = getattr(row, "choice", None) or str(getattr(row, "option_index", ""))
            payout = payouts[row.id]
            await self._repo.record_play(
                connection, user_id=row.user_id, game=row_game, bet=row.bet, payout=payout, now=now
            )
            outcomes.append(
                BetOutcome(
                    user_id=row.user_id,
                    game=row_game,
                    choice=choice,
                    bet=row.bet,
                    payout=payout,
                    announce=house.should_announce(row.bet, payout),
                )
            )
        return Settlement(outcomes, to_jackpot, house_share)

    async def refund_table_bets(self, note_for: Callable[[str], str]) -> int:
        """Devolve apostas de mesas que ficaram abertas (bot reiniciou)."""

        refunded = 0
        for bet in await self._repo.all_table_bets():
            async with self._economy.lock([bet.user_id]) as (connection, _):
                row = await self._repo.take_table_bet(connection, bet.id)
                if row is None:
                    continue
                await self._economy.apply(
                    connection,
                    [
                        Change(
                            row.user_id, Account.WALLET, row.bet, EntryKind.CASINO_REFUND,
                            uuid.uuid4(), note=note_for(row.game),
                        )
                    ],
                )
            refunded += 1
        return refunded

    def _parse_bet(self, raw_bet: str, wallet: Decimal) -> Decimal:
        try:
            bet = parse_amount(raw_bet, wallet)
        except EconomyError as error:
            error.fields.setdefault("conta", Account.WALLET)
            error.fields.setdefault("saldo", wallet)
            raise
        if bet > wallet:
            raise EconomyError("insufficient", valor=bet, saldo=wallet, conta=Account.WALLET)
        return bet

    # --- bolões (7D) ----------------------------------------------------------------------------

    async def create_pool(self, creator_id: int, question: str, options: list[str]) -> int:
        question = question.strip()
        if not question or len(question) > POOL_QUESTION_MAX:
            raise CasinoError("pool_question")
        if not POOL_MIN_OPTIONS <= len(options) <= POOL_MAX_OPTIONS:
            raise CasinoError("pool_options")
        if any(len(option) > POOL_OPTION_MAX for option in options):
            raise CasinoError("pool_option_size")
        if len({option.casefold() for option in options}) != len(options):
            raise CasinoError("pool_options_repeated")
        async with self._economy.lock([creator_id]) as (connection, _):
            return await self._repo.insert_pool(
                connection,
                creator_id=creator_id,
                question=question,
                options=options,
                now=self._clock(),
            )

    async def set_pool_message(self, pool_id: int, channel_id: int, message_id: int) -> None:
        await self._repo.set_pool_message(pool_id, channel_id, message_id)

    async def pool_info(self, pool_id: int) -> PoolInfo | None:
        pool = await self._repo.pool(pool_id)
        if pool is None:
            return None
        return PoolInfo(pool, await self._repo.pool_bets(pool_id))

    async def pool_bet(
        self, pool_id: int, user_id: int, option_index: int, raw_bet: str, *, note: str
    ) -> Decimal:
        now = self._clock()
        async with self._economy.lock([user_id]) as (connection, balances):
            pool = await self._repo.pool(pool_id, connection, for_update=True)
            if pool is None or pool.status != PoolStatus.OPEN:
                raise CasinoError("pool_not_open")
            if pool.creator_id == user_id:
                raise CasinoError("pool_creator_bet")
            if not 0 <= option_index < len(pool.options):
                raise CasinoError("pool_not_open")
            if await self._repo.pool_bet_of(connection, pool_id, user_id) is not None:
                raise CasinoError("pool_already_bet")

            wallet = balances[user_id].wallet
            bet = self._parse_bet(raw_bet, wallet)
            await self._economy.apply(
                connection,
                [Change(user_id, Account.WALLET, -bet, EntryKind.CASINO, uuid.uuid4(), note=note)],
            )
            await self._repo.insert_pool_bet(
                connection,
                pool_id=pool_id,
                user_id=user_id,
                option_index=option_index,
                bet=bet,
                now=now,
            )
        return bet

    @staticmethod
    def _check_pool_actor(pool: PoolRow, actor_id: int, is_admin: bool) -> None:
        if actor_id != pool.creator_id and not is_admin:
            raise CasinoError("pool_not_owner")

    async def close_pool(self, pool_id: int, actor_id: int, *, is_admin: bool) -> None:
        async with self._repo.acquire() as connection:
            async with connection.transaction():
                pool = await self._repo.pool(pool_id, connection, for_update=True)
                if pool is None or pool.status != PoolStatus.OPEN:
                    raise CasinoError("pool_not_open")
                self._check_pool_actor(pool, actor_id, is_admin)
                await self._repo.set_pool_status(connection, pool_id, PoolStatus.CLOSED)

    async def resolve_pool(
        self, pool_id: int, actor_id: int, winner_index: int, *, is_admin: bool, note: str
    ) -> Settlement:
        bets = await self._repo.pool_bets(pool_id)
        users = sorted({b.user_id for b in bets})
        async with self._economy.lock([*users, self.bot_user_id]) as (connection, _):
            pool = await self._repo.pool(pool_id, connection, for_update=True)
            if pool is None or pool.status not in (PoolStatus.OPEN, PoolStatus.CLOSED):
                raise CasinoError("pool_finished")
            self._check_pool_actor(pool, actor_id, is_admin)
            if not 0 <= winner_index < len(pool.options):
                raise CasinoError("pool_finished")

            rows = await self._repo.pool_bets(pool_id, connection)
            split = split_pot(
                {row.id: row.bet for row in rows},
                {row.id for row in rows if row.option_index == winner_index},
            )
            payouts = {row.id: split.payouts.get(row.id, Decimal("0.00")) for row in rows}
            settlement = await self._pay(
                connection, rows, payouts, split.house, split.to_jackpot, note, game="pool"
            )
            await self._repo.set_pool_status(
                connection,
                pool_id,
                PoolStatus.RESOLVED,
                winner_index=winner_index,
                finished_at=self._clock(),
            )
        return settlement

    async def cancel_pool(
        self,
        pool_id: int,
        actor_id: int | None,
        *,
        is_admin: bool,
        note: str,
    ) -> list[PoolBetRow]:
        """Cancela e devolve todas as apostas. actor_id None = o próprio bot (prazo)."""

        bets = await self._repo.pool_bets(pool_id)
        users = sorted({b.user_id for b in bets})
        async with self._economy.lock(users) as (connection, _):
            pool = await self._repo.pool(pool_id, connection, for_update=True)
            if pool is None or pool.status not in (PoolStatus.OPEN, PoolStatus.CLOSED):
                raise CasinoError("pool_finished")
            if actor_id is not None and not is_admin:
                raise CasinoError("pool_not_admin")

            rows = await self._repo.pool_bets(pool_id, connection)
            operation = uuid.uuid4()
            await self._economy.apply(
                connection,
                [
                    Change(row.user_id, Account.WALLET, row.bet, EntryKind.CASINO_REFUND, operation, note=note)
                    for row in rows
                ],
            )
            await self._repo.set_pool_status(
                connection, pool_id, PoolStatus.CANCELLED, finished_at=self._clock()
            )
        return rows

    async def expire_pools(self, *, note: str) -> list[int]:
        """Cancela bolões sem resultado há mais de 7 dias. Devolve os ids."""

        limit = self._clock() - timedelta(days=POOL_EXPIRY_DAYS)
        expired = []
        for pool in await self._repo.expired_pools(limit):
            try:
                await self.cancel_pool(pool.id, None, is_admin=True, note=note)
            except CasinoError:
                continue
            expired.append(pool.id)
        return expired

    # --- jackpot -------------------------------------------------------------------------------

    async def jackpot_info(self) -> JackpotInfo:
        row = await self._repo.jackpot()
        return JackpotInfo(
            amount=row.amount,
            period_start=row.period_start,
            next_draw=next_draw_after(row.period_start),
            competitors=await self._repo.competitors(row.period_start),
        )

    async def run_due_draw(self) -> DrawResult | None:
        """Faz o sorteio se já passou da hora (None = ainda não é hora)."""

        now = self._clock()
        row = await self._repo.jackpot()
        scheduled = next_draw_after(row.period_start)
        if now < scheduled:
            return None

        # Concorre quem jogou na semana que está fechando.
        competitors = await self._repo.competitors(row.period_start, scheduled)
        winner_id = self._rng.choice(competitors).user_id if competitors else None

        async with self._repo.acquire() as connection:
            async with connection.transaction():
                # Mesma ordem das jogadas (perfil antes do jackpot): sem travas cruzadas.
                if winner_id is not None:
                    await self._repo.lock_profile(connection, winner_id)
                current = await self._repo.jackpot(connection, for_update=True)
                if current.period_start != row.period_start:
                    return None  # alguém já fez este sorteio

                if winner_id is not None and current.amount <= 0:
                    winner_id = None  # nada para entregar
                prize = current.amount if winner_id is not None else Decimal("0.00")

                if winner_id is not None:
                    await self._economy.apply(
                        connection,
                        [
                            Change(
                                winner_id, Account.WALLET, prize, EntryKind.JACKPOT,
                                uuid.uuid4(), note=None,
                            )
                        ],
                    )
                await self._repo.finish_draw(
                    connection,
                    scheduled_for=scheduled,
                    winner_id=winner_id,
                    amount=prize,
                    competitors=len(competitors),
                )

        log.info(
            "Sorteio do jackpot (%s): ganhador %s, %s CP, %d concorrente(s).",
            scheduled, winner_id, prize, len(competitors),
        )
        return DrawResult(
            scheduled_for=scheduled,
            winner_id=winner_id,
            amount=prize,
            carried=current.amount - prize,
            competitors=len(competitors),
            next_draw=next_draw_after(scheduled),
        )

    # --- ranking e visão da casa -----------------------------------------------------------------

    async def ranking_pages(self) -> int:
        total = await self._repo.count_ranking()
        return max(1, -(-total // RANKING_PAGE_SIZE))

    async def ranking_page(self, page: int) -> list[RankingRow]:
        return await self._repo.ranking(
            limit=RANKING_PAGE_SIZE, offset=page * RANKING_PAGE_SIZE
        )

    async def house_view(self, user_id: int) -> HouseView:
        now = self._clock()
        profit = await self._repo.profit_since(None, user_id, now - house.HEAT_WINDOW)
        tide = await self._repo.tide(None, user_id)
        streaks = {}
        for game in SOLO_GAMES:
            count = tides.count_loss_streak(await self._repo.recent_payouts(None, user_id, game))
            if count:
                streaks[game] = count
        hangovers = {
            game: hangover
            for game, hangover in (await self._repo.hangovers(user_id)).items()
            if hangover.active(now)
        }
        return HouseView(
            profit_24h=profit,
            heat=house.heat_factor(profit),
            tide=tide,
            tide_active=tide is not None and not tides.session_ended(tide, now),
            streaks=streaks,
            hangovers=hangovers,
            totals=await self._repo.totals(user_id),
        )
