"""Acesso ao banco do Monster Hunting. Só SQL, sem regras."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from bisbo.hunting.models import Equipment, Hunter

if TYPE_CHECKING:
    import asyncpg


class HuntingRepository:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    # --- ficha -----------------------------------------------------------------------------------

    async def get_hunter(self, user_id: int) -> Hunter | None:
        row = await self._pool.fetchrow("SELECT * FROM hunters WHERE user_id = $1;", user_id)
        return Hunter.from_record(row) if row else None

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[asyncpg.Connection]:
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                yield connection

    async def lock_hunter(self, connection: asyncpg.Connection, user_id: int) -> Hunter | None:
        row = await connection.fetchrow(
            "SELECT * FROM hunters WHERE user_id = $1 FOR UPDATE;", user_id
        )
        return Hunter.from_record(row) if row else None

    async def create_hunter(
        self,
        connection: asyncpg.Connection,
        user_id: int,
        *,
        weapon_key: str,
        armor_key: str,
        region: str,
    ) -> bool:
        """Cria a ficha com o equipamento inicial equipado. False se a ficha já existia."""

        await connection.execute(
            "INSERT INTO profiles (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING;",
            user_id,
        )
        created = await connection.fetchval(
            "INSERT INTO hunters (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING "
            "RETURNING true;",
            user_id,
        )
        if not created:
            return False

        weapon_id = await self.add_equipment(connection, user_id, "weapon", weapon_key, 1)
        armor_id = await self.add_equipment(connection, user_id, "armor", armor_key, 1)
        await connection.execute(
            "UPDATE hunters SET weapon_id = $2, armor_id = $3 WHERE user_id = $1;",
            user_id,
            weapon_id,
            armor_id,
        )
        await connection.execute(
            "INSERT INTO hunter_regions (user_id, region) VALUES ($1, $2);", user_id, region
        )
        return True

    async def delete_hunter(self, user_id: int) -> bool:
        result = await self._pool.execute("DELETE FROM hunters WHERE user_id = $1;", user_id)
        return result.endswith(" 1")

    async def set_progress(
        self, connection: asyncpg.Connection, user_id: int, *, level: int, xp: int
    ) -> None:
        await connection.execute(
            "UPDATE hunters SET level = $2, xp = $3 WHERE user_id = $1;", user_id, level, xp
        )

    async def region_tiers(self, user_id: int) -> dict[str, int]:
        rows = await self._pool.fetch(
            "SELECT region, tier FROM hunter_regions WHERE user_id = $1;", user_id
        )
        return {row["region"]: row["tier"] for row in rows}

    async def set_region_tier(self, user_id: int, region: str, tier: int) -> None:
        await self._pool.execute(
            """
            INSERT INTO hunter_regions (user_id, region, tier) VALUES ($1, $2, $3)
            ON CONFLICT (user_id, region) DO UPDATE SET tier = EXCLUDED.tier;
            """,
            user_id,
            region,
            tier,
        )

    # --- equipamentos ----------------------------------------------------------------------------

    async def add_equipment(
        self, connection: asyncpg.Connection, user_id: int, kind: str, item_key: str, rank: int
    ) -> int:
        return await connection.fetchval(
            """
            INSERT INTO hunter_equipment (user_id, kind, item_key, rank)
            VALUES ($1, $2, $3, $4)
            RETURNING id;
            """,
            user_id,
            kind,
            item_key,
            rank,
        )

    async def get_equipment(
        self, user_id: int, equipment_id: int, connection: asyncpg.Connection | None = None
    ) -> Equipment | None:
        row = await (connection or self._pool).fetchrow(
            "SELECT * FROM hunter_equipment WHERE id = $1 AND user_id = $2;",
            equipment_id,
            user_id,
        )
        return Equipment.from_record(row) if row else None

    async def list_equipment(self, user_id: int) -> list[Equipment]:
        rows = await self._pool.fetch(
            "SELECT * FROM hunter_equipment WHERE user_id = $1 ORDER BY kind DESC, id;",
            user_id,
        )
        return [Equipment.from_record(row) for row in rows]

    async def delete_equipment(
        self, connection: asyncpg.Connection, user_id: int, equipment_id: int
    ) -> None:
        # Se estava equipado, a chave estrangeira deixa o espaço vazio (ON DELETE SET NULL).
        await connection.execute(
            "DELETE FROM hunter_equipment WHERE id = $1 AND user_id = $2;", equipment_id, user_id
        )

    async def equip(self, connection: asyncpg.Connection, user_id: int, equipment: Equipment) -> None:
        column = "weapon_id" if equipment.kind == "weapon" else "armor_id"
        await connection.execute(
            f"UPDATE hunters SET {column} = $2 WHERE user_id = $1;", user_id, equipment.id
        )

    # --- estoque ---------------------------------------------------------------------------------

    async def stock(self, user_id: int) -> dict[str, int]:
        rows = await self._pool.fetch(
            "SELECT item_key, quantity FROM hunter_stock WHERE user_id = $1;", user_id
        )
        return {row["item_key"]: row["quantity"] for row in rows}

    async def add_stock(
        self, connection: asyncpg.Connection, user_id: int, item_key: str, quantity: int
    ) -> int:
        return await connection.fetchval(
            """
            INSERT INTO hunter_stock (user_id, item_key, quantity)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, item_key)
            DO UPDATE SET quantity = hunter_stock.quantity + EXCLUDED.quantity
            RETURNING quantity;
            """,
            user_id,
            item_key,
            quantity,
        )

    async def stock_quantity(self, connection: asyncpg.Connection, user_id: int, item_key: str) -> int:
        value = await connection.fetchval(
            "SELECT quantity FROM hunter_stock WHERE user_id = $1 AND item_key = $2 FOR UPDATE;",
            user_id,
            item_key,
        )
        return value or 0

    async def set_stock(
        self, connection: asyncpg.Connection, user_id: int, item_key: str, quantity: int
    ) -> None:
        if quantity <= 0:
            await connection.execute(
                "DELETE FROM hunter_stock WHERE user_id = $1 AND item_key = $2;", user_id, item_key
            )
            return
        await connection.execute(
            """
            INSERT INTO hunter_stock (user_id, item_key, quantity)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, item_key) DO UPDATE SET quantity = EXCLUDED.quantity;
            """,
            user_id,
            item_key,
            quantity,
        )

    # --- bolsa -----------------------------------------------------------------------------------

    async def bag(self, user_id: int) -> dict[str, int]:
        rows = await self._pool.fetch(
            "SELECT item_key, quantity FROM hunter_bag WHERE user_id = $1;", user_id
        )
        return {row["item_key"]: row["quantity"] for row in rows}

    async def bag_quantity(self, connection: asyncpg.Connection, user_id: int, item_key: str) -> int:
        value = await connection.fetchval(
            "SELECT quantity FROM hunter_bag WHERE user_id = $1 AND item_key = $2;",
            user_id,
            item_key,
        )
        return value or 0

    async def set_bag(
        self, connection: asyncpg.Connection, user_id: int, item_key: str, quantity: int
    ) -> None:
        if quantity <= 0:
            await connection.execute(
                "DELETE FROM hunter_bag WHERE user_id = $1 AND item_key = $2;", user_id, item_key
            )
            return
        await connection.execute(
            """
            INSERT INTO hunter_bag (user_id, item_key, quantity)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, item_key) DO UPDATE SET quantity = EXCLUDED.quantity;
            """,
            user_id,
            item_key,
            quantity,
        )
