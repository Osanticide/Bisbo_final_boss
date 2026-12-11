"""Acesso ao banco para a tabela profiles. Só SQL, sem regras."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from bisbo.profiles.models import Profile

if TYPE_CHECKING:
    import asyncpg


class ProfileRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    @asynccontextmanager
    async def lock(self, user_id: int) -> AsyncIterator[tuple[asyncpg.Connection, Profile]]:
        """Abre uma transação com o perfil travado (criando se preciso).

        Enquanto o bloco roda, nenhuma outra operação mexe neste perfil.
        Isso evita perder XP quando duas coisas acontecem ao mesmo tempo.
        """

        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await connection.execute(
                    "INSERT INTO profiles (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING;",
                    user_id,
                )
                row = await connection.fetchrow(
                    "SELECT * FROM profiles WHERE user_id = $1 FOR UPDATE;",
                    user_id,
                )
                yield connection, Profile.from_record(row)

    async def update_progress(
        self,
        connection: asyncpg.Connection,
        user_id: int,
        *,
        level: int,
        xp: int,
        total_messages: int,
        voice_seconds: int,
    ) -> None:
        """Grava nível, XP e estatísticas (use dentro de lock())."""

        await connection.execute(
            """
            UPDATE profiles
            SET level = $2,
                xp = $3,
                total_messages = $4,
                voice_seconds = $5,
                updated_at = now()
            WHERE user_id = $1;
            """,
            user_id,
            level,
            xp,
            total_messages,
            voice_seconds,
        )

    async def get(self, user_id: int) -> Profile | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM profiles WHERE user_id = $1;",
            user_id,
        )
        return Profile.from_record(row) if row else None

    async def ensure(self, user_id: int) -> tuple[Profile, bool]:
        """Busca o perfil, criando se não existir. Devolve (perfil, foi_criado)."""

        row = await self._pool.fetchrow(
            """
            WITH inserted AS (
                INSERT INTO profiles (user_id)
                VALUES ($1)
                ON CONFLICT (user_id) DO NOTHING
                RETURNING *
            )
            SELECT *, TRUE AS created FROM inserted
            UNION ALL
            SELECT *, FALSE AS created FROM profiles WHERE user_id = $1
            LIMIT 1;
            """,
            user_id,
        )
        return Profile.from_record(row), row["created"]

    async def set_bio(self, user_id: int, bio: str) -> None:
        await self._pool.execute(
            """
            INSERT INTO profiles (user_id, bio)
            VALUES ($1, $2)
            ON CONFLICT (user_id) DO UPDATE
            SET bio = EXCLUDED.bio,
                updated_at = now();
            """,
            user_id,
            bio,
        )

    async def mark_joined(self, user_id: int) -> None:
        """Membro entrou (ou voltou) ao servidor: cria ou reativa o perfil."""

        await self._pool.execute(
            """
            INSERT INTO profiles (user_id, in_guild)
            VALUES ($1, TRUE)
            ON CONFLICT (user_id) DO UPDATE
            SET in_guild = TRUE,
                updated_at = now()
            WHERE profiles.in_guild = FALSE;
            """,
            user_id,
        )

    async def mark_left(self, user_id: int) -> None:
        """Membro saiu: o perfil fica guardado, mas marcado como fora."""

        await self._pool.execute(
            """
            UPDATE profiles
            SET in_guild = FALSE,
                updated_at = now()
            WHERE user_id = $1 AND in_guild = TRUE;
            """,
            user_id,
        )

    async def sync_membership(self, present_user_ids: list[int]) -> int:
        """Acerta in_guild de todos os perfis com a lista atual de membros.

        Não cria perfis. Devolve quantos perfis mudaram.
        """

        result = await self._pool.execute(
            """
            UPDATE profiles
            SET in_guild = (user_id = ANY($1::BIGINT[])),
                updated_at = now()
            WHERE in_guild IS DISTINCT FROM (user_id = ANY($1::BIGINT[]));
            """,
            present_user_ids,
        )
        # asyncpg devolve algo como "UPDATE 3".
        return int(result.split()[-1])
