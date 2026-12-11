"""Acesso ao banco do inventário de títulos. Só SQL, sem regras."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg


@dataclass(frozen=True, slots=True)
class OwnedTitleRow:
    title_key: str
    source: str
    acquired_at: datetime


class TitleRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def list_owned(self, user_id: int) -> list[OwnedTitleRow]:
        """Títulos da pessoa na ordem em que ela conseguiu."""

        rows = await self._pool.fetch(
            """
            SELECT title_key, source, acquired_at
            FROM owned_titles
            WHERE user_id = $1
            ORDER BY id;
            """,
            user_id,
        )
        return [OwnedTitleRow(r["title_key"], r["source"], r["acquired_at"]) for r in rows]

    async def owned_keys(self, user_id: int) -> set[str]:
        rows = await self._pool.fetch(
            "SELECT title_key FROM owned_titles WHERE user_id = $1;",
            user_id,
        )
        return {row["title_key"] for row in rows}

    async def owns(self, connection: asyncpg.Connection, user_id: int, title_key: str) -> bool:
        return await connection.fetchval(
            "SELECT EXISTS (SELECT 1 FROM owned_titles WHERE user_id = $1 AND title_key = $2);",
            user_id,
            title_key,
        )

    async def add(
        self,
        connection: asyncpg.Connection | asyncpg.Pool,
        user_id: int,
        title_key: str,
        source: str,
    ) -> bool:
        """Põe o título no inventário. Devolve False se a pessoa já tinha."""

        added = await connection.fetchval(
            """
            INSERT INTO owned_titles (user_id, title_key, source)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, title_key) DO NOTHING
            RETURNING id;
            """,
            user_id,
            title_key,
            source,
        )
        return added is not None

    async def add_level_title(self, user_id: int, title_key: str) -> bool:
        return await self.add(self._pool, user_id, title_key, "level")

    async def grant_to_everyone_at_level(self, title_key: str, level: int) -> int:
        """Dá um título de nível a todos que já passaram do nível. Devolve quantos."""

        result = await self._pool.execute(
            """
            INSERT INTO owned_titles (user_id, title_key, source)
            SELECT user_id, $1, 'level'
            FROM profiles
            WHERE level >= $2
            ORDER BY user_id
            ON CONFLICT (user_id, title_key) DO NOTHING;
            """,
            title_key,
            level,
        )
        return int(result.split()[-1])

    async def set_equipped(self, user_id: int, title_key: str | None) -> None:
        await self._pool.execute(
            "UPDATE profiles SET equipped_title = $2, updated_at = now() WHERE user_id = $1;",
            user_id,
            title_key,
        )
