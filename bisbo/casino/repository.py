"""Acesso ao banco do cassino. Só SQL, sem regras."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.casino.house import Hangover
from bisbo.casino.tide import Phase, Tide

if TYPE_CHECKING:
    import asyncpg


@dataclass(frozen=True, slots=True)
class JackpotRow:
    amount: Decimal
    period_start: datetime


@dataclass(frozen=True, slots=True)
class RankingRow:
    user_id: int
    profit: Decimal
    plays: int


@dataclass(frozen=True, slots=True)
class Competitor:
    user_id: int
    plays: int


@dataclass(frozen=True, slots=True)
class OpenGameRow:
    id: int
    user_id: int
    game: str
    bet: Decimal


@dataclass(frozen=True, slots=True)
class TableBetRow:
    id: int
    round_key: str
    user_id: int
    game: str
    choice: str
    bet: Decimal


@dataclass(frozen=True, slots=True)
class PoolRow:
    id: int
    creator_id: int
    question: str
    options: list[str]
    status: str
    winner_index: int | None
    channel_id: int | None
    message_id: int | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PoolBetRow:
    id: int
    pool_id: int
    user_id: int
    option_index: int
    bet: Decimal


@dataclass(frozen=True, slots=True)
class PlayerTotals:
    profit: Decimal
    bet: Decimal
    plays: int


class CasinoRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    def _db(self, connection):
        return connection if connection is not None else self._pool

    # --- estado escondido (dentro da transação da jogada) --------------------------------

    async def profit_since(self, connection, user_id: int, since: datetime) -> Decimal:
        return await self._db(connection).fetchval(
            """
            SELECT COALESCE(SUM(payout - bet), 0) FROM casino_plays
            WHERE user_id = $1 AND created_at >= $2;
            """,
            user_id,
            since,
        )

    async def played_since(self, connection, user_id: int, game: str, since: datetime) -> bool:
        return await self._db(connection).fetchval(
            """
            SELECT EXISTS (
                SELECT 1 FROM casino_plays
                WHERE user_id = $1 AND game = $2 AND created_at >= $3
            );
            """,
            user_id,
            game,
            since,
        )

    async def hangover(self, connection, user_id: int, game: str) -> Hangover | None:
        row = await self._db(connection).fetchrow(
            "SELECT remaining, expires_at FROM casino_hangover WHERE user_id = $1 AND game = $2;",
            user_id,
            game,
        )
        return Hangover(row["remaining"], row["expires_at"]) if row else None

    async def hangovers(self, user_id: int) -> dict[str, Hangover]:
        rows = await self._pool.fetch(
            "SELECT game, remaining, expires_at FROM casino_hangover WHERE user_id = $1;",
            user_id,
        )
        return {row["game"]: Hangover(row["remaining"], row["expires_at"]) for row in rows}

    async def set_hangover(
        self, connection: asyncpg.Connection, user_id: int, game: str, hangover: Hangover | None
    ) -> None:
        if hangover is None:
            await connection.execute(
                "DELETE FROM casino_hangover WHERE user_id = $1 AND game = $2;", user_id, game
            )
            return
        await connection.execute(
            """
            INSERT INTO casino_hangover (user_id, game, remaining, expires_at)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (user_id, game)
            DO UPDATE SET remaining = EXCLUDED.remaining, expires_at = EXCLUDED.expires_at;
            """,
            user_id,
            game,
            hangover.remaining,
            hangover.expires_at,
        )

    # --- jogadas -------------------------------------------------------------------------------

    async def record_play(
        self,
        connection: asyncpg.Connection,
        *,
        user_id: int,
        game: str,
        bet: Decimal,
        payout: Decimal,
        now: datetime,
    ) -> None:
        await connection.execute(
            """
            INSERT INTO casino_plays (user_id, game, bet, payout, created_at)
            VALUES ($1, $2, $3, $4, $5);
            """,
            user_id,
            game,
            bet,
            payout,
            now,
        )

    async def totals(self, user_id: int) -> PlayerTotals:
        row = await self._pool.fetchrow(
            """
            SELECT COALESCE(SUM(payout - bet), 0) AS profit,
                   COALESCE(SUM(bet), 0) AS bet,
                   count(*) AS plays
            FROM casino_plays WHERE user_id = $1;
            """,
            user_id,
        )
        return PlayerTotals(row["profit"], row["bet"], row["plays"])

    async def count_ranking(self) -> int:
        return await self._pool.fetchval(
            """
            SELECT count(DISTINCT c.user_id)
            FROM casino_plays c JOIN profiles p ON p.user_id = c.user_id
            WHERE p.in_guild;
            """
        )

    async def ranking(self, *, limit: int, offset: int) -> list[RankingRow]:
        rows = await self._pool.fetch(
            """
            SELECT c.user_id, SUM(c.payout - c.bet) AS profit, count(*) AS plays
            FROM casino_plays c JOIN profiles p ON p.user_id = c.user_id
            WHERE p.in_guild
            GROUP BY c.user_id
            ORDER BY profit DESC, c.user_id
            LIMIT $1 OFFSET $2;
            """,
            limit,
            offset,
        )
        return [RankingRow(row["user_id"], row["profit"], row["plays"]) for row in rows]

    # --- jackpot ---------------------------------------------------------------------------------

    async def jackpot(self, connection=None, *, for_update: bool = False) -> JackpotRow:
        lock = " FOR UPDATE" if for_update else ""
        row = await self._db(connection).fetchrow(
            f"SELECT amount, period_start FROM casino_jackpot WHERE id = 1{lock};"
        )
        return JackpotRow(row["amount"], row["period_start"])

    async def add_to_jackpot(self, connection: asyncpg.Connection, amount: Decimal) -> None:
        await connection.execute(
            "UPDATE casino_jackpot SET amount = amount + $1 WHERE id = 1;", amount
        )

    async def competitors(
        self, since: datetime, until: datetime | None = None, connection=None
    ) -> list[Competitor]:
        """Quem jogou entre since e until (until None = até agora)."""

        rows = await self._db(connection).fetch(
            """
            SELECT c.user_id, count(*) AS plays
            FROM casino_plays c JOIN profiles p ON p.user_id = c.user_id
            WHERE c.created_at >= $1 AND ($2::TIMESTAMPTZ IS NULL OR c.created_at < $2)
              AND p.in_guild
            GROUP BY c.user_id
            ORDER BY plays DESC, c.user_id;
            """,
            since,
            until,
        )
        return [Competitor(row["user_id"], row["plays"]) for row in rows]

    async def finish_draw(
        self,
        connection: asyncpg.Connection,
        *,
        scheduled_for: datetime,
        winner_id: int | None,
        amount: Decimal,
        competitors: int,
    ) -> None:
        """Fecha a semana: zera o jackpot (se houve ganhador) e começa a próxima."""

        if winner_id is not None:
            await connection.execute(
                "UPDATE casino_jackpot SET amount = amount - $1 WHERE id = 1;", amount
            )
        await connection.execute(
            "UPDATE casino_jackpot SET period_start = $1 WHERE id = 1;", scheduled_for
        )
        await connection.execute(
            """
            INSERT INTO casino_jackpot_draws (scheduled_for, winner_id, amount, competitors)
            VALUES ($1, $2, $3, $4);
            """,
            scheduled_for,
            winner_id,
            amount,
            competitors,
        )

    # --- maré e fôlego (escondidos) --------------------------------------------------------------

    async def tide(self, connection, user_id: int) -> Tide | None:
        row = await self._db(connection).fetchrow(
            "SELECT * FROM casino_tide WHERE user_id = $1;", user_id
        )
        if row is None:
            return None
        return Tide(
            phase=Phase(row["phase"]),
            phase_plays=row["phase_plays"],
            phase_target=row["phase_target"],
            session_profit=row["session_profit"],
            peak_profit=row["peak_profit"],
            last_play_at=row["last_play_at"],
            day=row["day"],
            sessions_today=row["sessions_today"],
        )

    async def save_tide(self, connection: asyncpg.Connection, user_id: int, tide: Tide) -> None:
        await connection.execute(
            """
            INSERT INTO casino_tide (
                user_id, phase, phase_plays, phase_target, session_profit, peak_profit,
                last_play_at, day, sessions_today
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT (user_id) DO UPDATE SET
                phase = EXCLUDED.phase,
                phase_plays = EXCLUDED.phase_plays,
                phase_target = EXCLUDED.phase_target,
                session_profit = EXCLUDED.session_profit,
                peak_profit = EXCLUDED.peak_profit,
                last_play_at = EXCLUDED.last_play_at,
                day = EXCLUDED.day,
                sessions_today = EXCLUDED.sessions_today;
            """,
            user_id,
            tide.phase.value,
            tide.phase_plays,
            tide.phase_target,
            tide.session_profit,
            tide.peak_profit,
            tide.last_play_at,
            tide.day,
            tide.sessions_today,
        )

    async def recent_payouts(
        self, connection, user_id: int, game: str, limit: int = 20
    ) -> list[Decimal]:
        """Prêmios das últimas jogadas deste jogo, da mais nova para a mais velha."""

        rows = await self._db(connection).fetch(
            """
            SELECT payout FROM casino_plays
            WHERE user_id = $1 AND game = $2
            ORDER BY id DESC LIMIT $3;
            """,
            user_id,
            game,
            limit,
        )
        return [row["payout"] for row in rows]

    # --- jogos abertos (7B) ------------------------------------------------------------------

    async def open_game_of(self, connection, user_id: int) -> OpenGameRow | None:
        row = await self._db(connection).fetchrow(
            "SELECT id, user_id, game, bet FROM casino_open_games WHERE user_id = $1;", user_id
        )
        return OpenGameRow(row["id"], row["user_id"], row["game"], row["bet"]) if row else None

    async def insert_open_game(
        self, connection: asyncpg.Connection, user_id: int, game: str, bet: Decimal, now: datetime
    ) -> int:
        return await connection.fetchval(
            """
            INSERT INTO casino_open_games (user_id, game, bet, created_at)
            VALUES ($1, $2, $3, $4) RETURNING id;
            """,
            user_id,
            game,
            bet,
            now,
        )

    async def take_open_game(
        self, connection: asyncpg.Connection, game_id: int
    ) -> OpenGameRow | None:
        """Apaga e devolve o jogo aberto (None = já foi fechado)."""

        row = await connection.fetchrow(
            "DELETE FROM casino_open_games WHERE id = $1 RETURNING id, user_id, game, bet;",
            game_id,
        )
        return OpenGameRow(row["id"], row["user_id"], row["game"], row["bet"]) if row else None

    async def raise_open_game_bet(
        self, connection: asyncpg.Connection, game_id: int, extra: Decimal
    ) -> Decimal | None:
        """Aumenta a aposta de um jogo aberto (Dobrar). None = jogo já fechado."""

        return await connection.fetchval(
            "UPDATE casino_open_games SET bet = bet + $2 WHERE id = $1 RETURNING bet;",
            game_id,
            extra,
        )

    async def all_open_games(self) -> list[OpenGameRow]:
        rows = await self._pool.fetch(
            "SELECT id, user_id, game, bet FROM casino_open_games ORDER BY id;"
        )
        return [OpenGameRow(r["id"], r["user_id"], r["game"], r["bet"]) for r in rows]

    # --- mesas em grupo (7D) -----------------------------------------------------------------

    async def insert_table_bet(
        self,
        connection: asyncpg.Connection,
        *,
        round_key: str,
        user_id: int,
        game: str,
        choice: str,
        bet: Decimal,
        now: datetime,
    ) -> int:
        return await connection.fetchval(
            """
            INSERT INTO casino_table_bets (round_key, user_id, game, choice, bet, created_at)
            VALUES ($1, $2, $3, $4, $5, $6) RETURNING id;
            """,
            round_key,
            user_id,
            game,
            choice,
            bet,
            now,
        )

    async def table_bets(self, round_key: str, connection=None) -> list[TableBetRow]:
        rows = await self._db(connection).fetch(
            """
            SELECT id, round_key, user_id, game, choice, bet FROM casino_table_bets
            WHERE round_key = $1 ORDER BY id;
            """,
            round_key,
        )
        return [_table_bet(r) for r in rows]

    async def take_table_bets(
        self, connection: asyncpg.Connection, round_key: str
    ) -> list[TableBetRow]:
        rows = await connection.fetch(
            """
            DELETE FROM casino_table_bets WHERE round_key = $1
            RETURNING id, round_key, user_id, game, choice, bet;
            """,
            round_key,
        )
        return sorted((_table_bet(r) for r in rows), key=lambda b: b.id)

    async def all_table_bets(self) -> list[TableBetRow]:
        rows = await self._pool.fetch(
            "SELECT id, round_key, user_id, game, choice, bet FROM casino_table_bets ORDER BY id;"
        )
        return [_table_bet(r) for r in rows]

    async def take_table_bet(
        self, connection: asyncpg.Connection, bet_id: int
    ) -> TableBetRow | None:
        row = await connection.fetchrow(
            """
            DELETE FROM casino_table_bets WHERE id = $1
            RETURNING id, round_key, user_id, game, choice, bet;
            """,
            bet_id,
        )
        return _table_bet(row) if row else None

    # --- bolões (7D) ---------------------------------------------------------------------------

    async def insert_pool(
        self, connection, *, creator_id: int, question: str, options: list[str], now: datetime
    ) -> int:
        return await self._db(connection).fetchval(
            """
            INSERT INTO casino_pools (creator_id, question, options, created_at)
            VALUES ($1, $2, $3, $4) RETURNING id;
            """,
            creator_id,
            question,
            options,
            now,
        )

    async def set_pool_message(self, pool_id: int, channel_id: int, message_id: int) -> None:
        await self._pool.execute(
            "UPDATE casino_pools SET channel_id = $2, message_id = $3 WHERE id = $1;",
            pool_id,
            channel_id,
            message_id,
        )

    async def pool(self, pool_id: int, connection=None, *, for_update: bool = False) -> PoolRow | None:
        lock = " FOR UPDATE" if for_update else ""
        row = await self._db(connection).fetchrow(
            f"SELECT * FROM casino_pools WHERE id = $1{lock};", pool_id
        )
        return _pool(row) if row else None

    async def set_pool_status(
        self,
        connection: asyncpg.Connection,
        pool_id: int,
        status: str,
        *,
        winner_index: int | None = None,
        finished_at: datetime | None = None,
    ) -> None:
        await connection.execute(
            """
            UPDATE casino_pools SET status = $2, winner_index = $3, finished_at = $4
            WHERE id = $1;
            """,
            pool_id,
            status,
            winner_index,
            finished_at,
        )

    async def expired_pools(self, before: datetime) -> list[PoolRow]:
        rows = await self._pool.fetch(
            """
            SELECT * FROM casino_pools
            WHERE status IN ('open', 'closed') AND created_at < $1 ORDER BY id;
            """,
            before,
        )
        return [_pool(r) for r in rows]

    async def pool_bets(self, pool_id: int, connection=None) -> list[PoolBetRow]:
        rows = await self._db(connection).fetch(
            """
            SELECT id, pool_id, user_id, option_index, bet FROM casino_pool_bets
            WHERE pool_id = $1 ORDER BY id;
            """,
            pool_id,
        )
        return [_pool_bet(r) for r in rows]

    async def pool_bet_of(self, connection, pool_id: int, user_id: int) -> PoolBetRow | None:
        row = await self._db(connection).fetchrow(
            """
            SELECT id, pool_id, user_id, option_index, bet FROM casino_pool_bets
            WHERE pool_id = $1 AND user_id = $2;
            """,
            pool_id,
            user_id,
        )
        return _pool_bet(row) if row else None

    async def insert_pool_bet(
        self,
        connection: asyncpg.Connection,
        *,
        pool_id: int,
        user_id: int,
        option_index: int,
        bet: Decimal,
        now: datetime,
    ) -> None:
        await connection.execute(
            """
            INSERT INTO casino_pool_bets (pool_id, user_id, option_index, bet, created_at)
            VALUES ($1, $2, $3, $4, $5);
            """,
            pool_id,
            user_id,
            option_index,
            bet,
            now,
        )

    async def lock_profiles(self, connection: asyncpg.Connection, user_ids: list[int]) -> None:
        """Trava perfis na ordem dos ids (mesma ordem do EconomyRepository.lock)."""

        await connection.execute(
            """
            SELECT 1 FROM profiles WHERE user_id = ANY($1::BIGINT[])
            ORDER BY user_id FOR UPDATE;
            """,
            sorted(set(user_ids)),
        )

    async def lock_profile(self, connection: asyncpg.Connection, user_id: int) -> None:
        await connection.execute(
            "SELECT 1 FROM profiles WHERE user_id = $1 FOR UPDATE;", user_id
        )

    def acquire(self):
        return self._pool.acquire()


def _table_bet(row) -> TableBetRow:
    return TableBetRow(
        row["id"], row["round_key"], row["user_id"], row["game"], row["choice"], row["bet"]
    )


def _pool(row) -> PoolRow:
    return PoolRow(
        id=row["id"],
        creator_id=row["creator_id"],
        question=row["question"],
        options=list(row["options"]),
        status=row["status"],
        winner_index=row["winner_index"],
        channel_id=row["channel_id"],
        message_id=row["message_id"],
        created_at=row["created_at"],
    )


def _pool_bet(row) -> PoolBetRow:
    return PoolBetRow(row["id"], row["pool_id"], row["user_id"], row["option_index"], row["bet"])
