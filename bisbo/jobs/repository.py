"""Acesso ao banco do trabalho. Só SQL, sem regras."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg

@dataclass(frozen=True, slots=True)
class JobProgressRow:
    job_key: str
    level: int
    xp: int
    total_works: int
    total_earned: Decimal


@dataclass(frozen=True, slots=True)
class ContractRow:
    id: int
    job_key: str
    hired_at: datetime
    ended_at: datetime | None
    works: int
    earned: Decimal


def _contract(row) -> ContractRow:
    return ContractRow(
        row["id"], row["job_key"], row["hired_at"], row["ended_at"], row["works"], row["earned"]
    )


def _progress(row) -> JobProgressRow:
    return JobProgressRow(
        row["job_key"], row["level"], row["xp"], row["total_works"], row["total_earned"]
    )


class JobRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    def _db(self, connection):
        return connection if connection is not None else self._pool

    # --- leitura ----------------------------------------------------------------------

    async def active_contract(self, user_id: int, connection=None) -> ContractRow | None:
        row = await self._db(connection).fetchrow(
            "SELECT * FROM job_contracts WHERE user_id = $1 AND ended_at IS NULL;",
            user_id,
        )
        return _contract(row) if row else None

    async def progress(self, user_id: int, job_key: str, connection=None) -> JobProgressRow:
        row = await self._db(connection).fetchrow(
            "SELECT * FROM job_progress WHERE user_id = $1 AND job_key = $2;",
            user_id,
            job_key,
        )
        if row is None:
            return JobProgressRow(job_key, 1, 0, 0, Decimal("0.00"))
        return _progress(row)

    async def all_progress(self, user_id: int) -> dict[str, JobProgressRow]:
        rows = await self._pool.fetch("SELECT * FROM job_progress WHERE user_id = $1;", user_id)
        return {row["job_key"]: _progress(row) for row in rows}

    async def last_work_at(self, user_id: int, connection=None) -> datetime | None:
        return await self._db(connection).fetchval(
            "SELECT last_work_at FROM profiles WHERE user_id = $1;",
            user_id,
        )

    async def count_contracts(self, user_id: int) -> int:
        return await self._pool.fetchval(
            "SELECT count(*) FROM job_contracts WHERE user_id = $1;",
            user_id,
        )

    async def contracts(self, user_id: int, *, limit: int, offset: int) -> list[ContractRow]:
        rows = await self._pool.fetch(
            """
            SELECT * FROM job_contracts
            WHERE user_id = $1
            ORDER BY id DESC
            LIMIT $2 OFFSET $3;
            """,
            user_id,
            limit,
            offset,
        )
        return [_contract(row) for row in rows]

    # --- escrita (use dentro de uma transação com o perfil travado) ------------------------

    async def start_contract(
        self, connection: asyncpg.Connection, user_id: int, job_key: str, now: datetime
    ) -> None:
        await connection.execute(
            """
            INSERT INTO job_progress (user_id, job_key) VALUES ($1, $2)
            ON CONFLICT (user_id, job_key) DO NOTHING;
            """,
            user_id,
            job_key,
        )
        await connection.execute(
            "INSERT INTO job_contracts (user_id, job_key, hired_at) VALUES ($1, $2, $3);",
            user_id,
            job_key,
            now,
        )

    async def end_contract(
        self, connection: asyncpg.Connection, contract_id: int, now: datetime
    ) -> None:
        await connection.execute(
            "UPDATE job_contracts SET ended_at = $2 WHERE id = $1;",
            contract_id,
            now,
        )

    async def record_work(
        self,
        connection: asyncpg.Connection,
        *,
        user_id: int,
        job_key: str,
        contract_id: int,
        level: int,
        xp: int,
        pay: Decimal,
        now: datetime,
    ) -> None:
        await connection.execute(
            """
            UPDATE job_progress
            SET level = $3,
                xp = $4,
                total_works = total_works + 1,
                total_earned = total_earned + $5
            WHERE user_id = $1 AND job_key = $2;
            """,
            user_id,
            job_key,
            level,
            xp,
            pay,
        )
        await connection.execute(
            "UPDATE job_contracts SET works = works + 1, earned = earned + $2 WHERE id = $1;",
            contract_id,
            pay,
        )
        await connection.execute(
            "UPDATE profiles SET last_work_at = $2, updated_at = now() WHERE user_id = $1;",
            user_id,
            now,
        )
