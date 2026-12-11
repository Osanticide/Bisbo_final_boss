"""Acesso ao banco do inventário de cores. Só SQL, sem regras."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg


@dataclass(frozen=True, slots=True)
class OwnedColorRow:
    color_key: str | None
    name: str
    value: int
    source: str


class ColorRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def list_owned(self, user_id: int) -> list[OwnedColorRow]:
        """Cores da pessoa na ordem em que ela comprou."""

        rows = await self._pool.fetch(
            """
            SELECT color_key, name, value, source
            FROM owned_colors
            WHERE user_id = $1
            ORDER BY id;
            """,
            user_id,
        )
        return [OwnedColorRow(r["color_key"], r["name"], r["value"], r["source"]) for r in rows]

    async def owned_values(self, user_id: int) -> set[int]:
        rows = await self._pool.fetch(
            "SELECT value FROM owned_colors WHERE user_id = $1;",
            user_id,
        )
        return {row["value"] for row in rows}

    async def owns_value(
        self, connection: asyncpg.Connection | asyncpg.Pool, user_id: int, value: int
    ) -> bool:
        return await connection.fetchval(
            "SELECT EXISTS (SELECT 1 FROM owned_colors WHERE user_id = $1 AND value = $2);",
            user_id,
            value,
        )

    async def owns_value_now(self, user_id: int, value: int) -> bool:
        return await self.owns_value(self._pool, user_id, value)

    async def add(
        self,
        connection: asyncpg.Connection,
        user_id: int,
        *,
        color_key: str | None,
        name: str,
        value: int,
        source: str,
    ) -> None:
        await connection.execute(
            """
            INSERT INTO owned_colors (user_id, color_key, name, value, source)
            VALUES ($1, $2, $3, $4, $5);
            """,
            user_id,
            color_key,
            name,
            value,
            source,
        )

    async def set_current(self, user_id: int, value: int | None) -> None:
        """Cor em uso no perfil (NULL = cor padrão do bot)."""

        await self._pool.execute(
            "UPDATE profiles SET color = $2, updated_at = now() WHERE user_id = $1;",
            user_id,
            value,
        )
