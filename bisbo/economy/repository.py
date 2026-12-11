"""Acesso ao banco da economia: saldos e extrato. Só SQL, sem regras."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.economy.models import Account, Balance, Change, LedgerEntry

if TYPE_CHECKING:
    import asyncpg

# Coluna de cada conta (só valores fixos, nunca texto vindo de fora).
_COLUMNS = {Account.WALLET: "wallet", Account.BANK: "bank"}


class EconomyRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def get_balance(self, user_id: int) -> Balance:
        row = await self._pool.fetchrow(
            "SELECT wallet, bank FROM profiles WHERE user_id = $1;",
            user_id,
        )
        if row is None:
            return Balance(Decimal("0.00"), Decimal("0.00"))
        return Balance(row["wallet"], row["bank"])

    @asynccontextmanager
    async def lock(
        self, user_ids: Iterable[int]
    ) -> AsyncIterator[tuple[asyncpg.Connection, dict[int, Balance]]]:
        """Transação com os saldos travados (cria os perfis se preciso).

        Trava sempre em ordem de ID para duas operações simultâneas
        nunca ficarem esperando uma pela outra.
        """

        ids = sorted(set(user_ids))

        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await connection.executemany(
                    "INSERT INTO profiles (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING;",
                    [(user_id,) for user_id in ids],
                )
                rows = await connection.fetch(
                    """
                    SELECT user_id, wallet, bank
                    FROM profiles
                    WHERE user_id = ANY($1::BIGINT[])
                    ORDER BY user_id
                    FOR UPDATE;
                    """,
                    ids,
                )
                balances = {row["user_id"]: Balance(row["wallet"], row["bank"]) for row in rows}
                yield connection, balances

    async def apply(self, connection: asyncpg.Connection, changes: Iterable[Change]) -> None:
        """Aplica as mudanças de saldo e grava o extrato (use dentro de lock())."""

        for change in changes:
            column = _COLUMNS[change.account]
            balance_after = await connection.fetchval(
                f"""
                UPDATE profiles
                SET {column} = {column} + $2,
                    updated_at = now()
                WHERE user_id = $1
                RETURNING {column};
                """,
                change.user_id,
                change.amount,
            )
            await connection.execute(
                """
                INSERT INTO ledger_entries
                    (user_id, account, amount, balance_after, kind,
                     counterparty_id, fee, operation_id, note)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9);
                """,
                change.user_id,
                change.account.value,
                change.amount,
                balance_after,
                change.kind.value,
                change.counterparty_id,
                change.fee,
                change.operation_id,
                change.note,
            )

    async def count_entries(self, user_id: int) -> int:
        return await self._pool.fetchval(
            "SELECT count(*) FROM ledger_entries WHERE user_id = $1;",
            user_id,
        )

    async def fetch_entries(self, user_id: int, *, limit: int, offset: int) -> list[LedgerEntry]:
        rows = await self._pool.fetch(
            """
            SELECT *
            FROM ledger_entries
            WHERE user_id = $1
            ORDER BY created_at DESC, id DESC
            LIMIT $2 OFFSET $3;
            """,
            user_id,
            limit,
            offset,
        )
        return [LedgerEntry.from_record(row) for row in rows]
