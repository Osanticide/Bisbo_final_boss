"""Acesso ao banco dos rewards. Só SQL, sem regras."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from bisbo.rewards.rules import RewardKind

if TYPE_CHECKING:
    import asyncpg

# Coluna de cada recompensa (só valores fixos, nunca texto vindo de fora).
_COLUMNS = {
    RewardKind.DAILY: "daily_reward_at",
    RewardKind.WEEKLY: "weekly_reward_at",
    RewardKind.MONTHLY: "monthly_reward_at",
}


class RewardRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def last_claims(self, user_id: int, connection=None) -> dict[RewardKind, datetime | None]:
        db = connection if connection is not None else self._pool
        row = await db.fetchrow(
            """
            SELECT daily_reward_at, weekly_reward_at, monthly_reward_at
            FROM profiles WHERE user_id = $1;
            """,
            user_id,
        )
        if row is None:
            return {kind: None for kind in RewardKind}
        return {kind: row[column] for kind, column in _COLUMNS.items()}

    async def social_level(self, connection: asyncpg.Connection, user_id: int) -> int:
        return await connection.fetchval("SELECT level FROM profiles WHERE user_id = $1;", user_id)

    async def mark_claimed(
        self, connection: asyncpg.Connection, user_id: int, kind: RewardKind, now: datetime
    ) -> None:
        column = _COLUMNS[kind]
        await connection.execute(
            f"UPDATE profiles SET {column} = $2, updated_at = now() WHERE user_id = $1;",
            user_id,
            now,
        )
