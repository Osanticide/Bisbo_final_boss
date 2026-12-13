"""Serviço do cassino: jogadas, Jackpot do Bisbo, ranking e visão da casa."""

from __future__ import annotations

import logging
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal

from bisbo.casino import house
from bisbo.casino.games import Coin, DiceBet, Outcome, play_coinflip, play_dice, play_slots
from bisbo.casino.house import Hangover, HouseState
from bisbo.casino.jackpot import day_start, next_draw_after
from bisbo.casino.repository import CasinoRepository, Competitor, PlayerTotals, RankingRow
from bisbo.economy.models import Account, Change, EntryKind
from bisbo.economy.money import CENT, EconomyError, parse_amount
from bisbo.economy.repository import EconomyRepository

log = logging.getLogger(__name__)

GAMES = ("coinflip", "slots", "dice")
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
    bait: dict[str, bool]  # jogo → isca ainda disponível hoje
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

            state = HouseState(
                profit_24h=await self._repo.profit_since(
                    connection, user_id, now - house.HEAT_WINDOW
                ),
                played_today=await self._repo.played_since(
                    connection, user_id, game, day_start(now)
                ),
                hangover=await self._repo.hangover(connection, user_id, game),
            )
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
        today = day_start(now)
        bait = {
            game: not await self._repo.played_since(None, user_id, game, today) for game in GAMES
        }
        hangovers = {
            game: hangover
            for game, hangover in (await self._repo.hangovers(user_id)).items()
            if hangover.active(now)
        }
        return HouseView(
            profit_24h=profit,
            heat=house.heat_factor(profit),
            bait=bait,
            hangovers=hangovers,
            totals=await self._repo.totals(user_id),
        )
