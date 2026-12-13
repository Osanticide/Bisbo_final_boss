"""Acesso ao banco do cassino. Só SQL, sem regras."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.casino.house import Hangover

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

    async def lock_profile(self, connection: asyncpg.Connection, user_id: int) -> None:
        await connection.execute(
            "SELECT 1 FROM profiles WHERE user_id = $1 FOR UPDATE;", user_id
        )

    def acquire(self):
        return self._pool.acquire()
