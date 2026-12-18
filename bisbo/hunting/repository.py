"""Acesso ao banco do Monster Hunting. Só SQL, sem regras."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from bisbo.hunting.models import Equipment, Hunter

if TYPE_CHECKING:
    from decimal import Decimal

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

    async def set_region_tier(
        self, user_id: int, region: str, tier: int, connection: asyncpg.Connection | None = None
    ) -> None:
        await (connection or self._pool).execute(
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

    async def set_equipment_rank(
        self, connection: asyncpg.Connection, user_id: int, equipment_id: int, rank: int
    ) -> None:
        """Upgrade no lugar: o mesmo equipamento (e o mesmo id, então continua equipado) sobe de rank."""

        await connection.execute(
            "UPDATE hunter_equipment SET rank = $3 WHERE id = $1 AND user_id = $2;", equipment_id, user_id, rank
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

    # --- caçadas (MH2c) --------------------------------------------------------------------------
    # O estado da luta vai em JSONB; o pool não tem codec de JSON, então vai e volta como texto.

    async def save_hunt(
        self, user_id: int, state: dict[str, Any], *, paused: bool, connection: asyncpg.Connection | None = None
    ) -> None:
        await (connection or self._pool).execute(
            """
            INSERT INTO hunts (user_id, state, paused, paused_at)
            VALUES ($1, $2::jsonb, $3, CASE WHEN $3 THEN now() END)
            ON CONFLICT (user_id) DO UPDATE SET
                state = EXCLUDED.state,
                paused = EXCLUDED.paused,
                paused_at = CASE WHEN EXCLUDED.paused THEN COALESCE(hunts.paused_at, now()) END,
                updated_at = now();
            """,
            user_id,
            json.dumps(state),
            paused,
        )

    async def delete_hunt(self, connection: asyncpg.Connection, user_id: int) -> None:
        await connection.execute("DELETE FROM hunts WHERE user_id = $1;", user_id)

    async def active_hunts(self) -> list[dict[str, Any]]:
        rows = await self._pool.fetch("SELECT user_id, state FROM hunts ORDER BY started_at;")
        return [json.loads(row["state"]) for row in rows]

    async def expired_hunts(self, hours: int) -> list[int]:
        rows = await self._pool.fetch(
            "SELECT user_id FROM hunts WHERE paused AND paused_at < now() - make_interval(hours => $1);",
            hours,
        )
        return [row["user_id"] for row in rows]

    async def knowledge(self, user_id: int, monster_key: str) -> set[str]:
        rows = await self._pool.fetch(
            "SELECT element FROM hunt_knowledge WHERE user_id = $1 AND monster_key = $2;",
            user_id,
            monster_key,
        )
        return {row["element"] for row in rows}

    async def add_knowledge(
        self, connection: asyncpg.Connection, user_id: int, monster_key: str, element: str
    ) -> None:
        await connection.execute(
            "INSERT INTO hunt_knowledge (user_id, monster_key, element) VALUES ($1, $2, $3) "
            "ON CONFLICT DO NOTHING;",
            user_id,
            monster_key,
            element,
        )

    async def recent_stars(self, user_id: int) -> list[int]:
        value = await self._pool.fetchval("SELECT recent_stars FROM hunters WHERE user_id = $1;", user_id)
        return list(value or [])

    async def set_recent_stars(self, user_id: int, stars: list[int]) -> None:
        await self._pool.execute(
            "UPDATE hunters SET recent_stars = $2::smallint[] WHERE user_id = $1;", user_id, stars
        )

    async def hunt_compact(self, user_id: int) -> bool:
        return bool(await self._pool.fetchval("SELECT hunt_compact FROM hunters WHERE user_id = $1;", user_id))

    async def set_hunt_compact(self, user_id: int, compact: bool) -> None:
        await self._pool.execute("UPDATE hunters SET hunt_compact = $2 WHERE user_id = $1;", user_id, compact)

    async def cooldown_until(self, user_id: int) -> datetime | None:
        return await self._pool.fetchval(
            "SELECT hunt_cooldown_until FROM hunters WHERE user_id = $1;", user_id
        )

    async def set_cooldown(self, connection: asyncpg.Connection, user_id: int, until: datetime | None) -> None:
        await connection.execute(
            "UPDATE hunters SET hunt_cooldown_until = $2 WHERE user_id = $1;", user_id, until
        )

    async def add_history(self, connection: asyncpg.Connection, record: dict[str, Any]) -> None:
        await connection.execute(
            """
            INSERT INTO hunt_history (
                user_id, region, tier, monster_key, map_key, stars, level, weapon_type, result,
                turns, drops, items_used, hunter_xp, social_xp, started_at, promotion, trial
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12::jsonb, $13, $14, $15, $16, $17);
            """,
            record["user_id"],
            record["region"],
            record["tier"],
            record["monster_key"],
            record["map_key"],
            record["stars"],
            record["level"],
            record["weapon_type"],
            record["result"],
            record["turns"],
            json.dumps(record["drops"]),
            json.dumps(record["items_used"]),
            record["hunter_xp"],
            record["social_xp"],
            record["started_at"],
            record.get("promotion", False),
            record.get("trial"),
        )
        victory = record["result"] == "vitoria"
        await connection.execute(
            """
            INSERT INTO hunt_weapon_counts (user_id, weapon_type, victories, defeats) VALUES ($1, $2, $3, $4)
            ON CONFLICT (user_id, weapon_type) DO UPDATE SET
                victories = hunt_weapon_counts.victories + EXCLUDED.victories,
                defeats = hunt_weapon_counts.defeats + EXCLUDED.defeats;
            """,
            record["user_id"],
            record["weapon_type"],
            int(victory),
            int(not victory),
        )
        await connection.execute(
            """
            INSERT INTO hunt_counts (user_id, region, monster_key, tier, victories, defeats)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (user_id, region, monster_key, tier) DO UPDATE SET
                victories = hunt_counts.victories + EXCLUDED.victories,
                defeats = hunt_counts.defeats + EXCLUDED.defeats;
            """,
            record["user_id"],
            record["region"],
            record["monster_key"],
            record["tier"],
            1 if victory else 0,
            0 if victory else 1,
        )

    async def hunt_totals(self, user_id: int) -> tuple[int, int, str, int]:
        """(caçadas, vitórias, monstro mais vencido, vitórias nele), somando regiões e tiers."""

        row = await self._pool.fetchrow(
            "SELECT COALESCE(SUM(victories + defeats), 0) AS hunts, COALESCE(SUM(victories), 0) AS wins "
            "FROM hunt_counts WHERE user_id = $1;",
            user_id,
        )
        top = await self._pool.fetchrow(
            "SELECT monster_key, SUM(victories) AS wins FROM hunt_counts WHERE user_id = $1 "
            "GROUP BY monster_key HAVING SUM(victories) > 0 ORDER BY wins DESC, monster_key LIMIT 1;",
            user_id,
        )
        return (
            int(row["hunts"]),
            int(row["wins"]),
            top["monster_key"] if top else "",
            int(top["wins"]) if top else 0,
        )

    # --- emojis ----------------------------------------------------------------------------------

    async def emoji_hashes(self) -> dict[str, str]:
        rows = await self._pool.fetch("SELECT name, sha256 FROM bot_emoji_hashes;")
        return {row["name"]: row["sha256"] for row in rows}

    async def save_emoji_hashes(self, hashes: dict[str, str]) -> None:
        if not hashes:
            return
        await self._pool.executemany(
            """
            INSERT INTO bot_emoji_hashes (name, sha256) VALUES ($1, $2)
            ON CONFLICT (name) DO UPDATE SET sha256 = EXCLUDED.sha256, updated_at = now();
            """,
            list(hashes.items()),
        )

    # --- oferta e demanda e histórico de preços -------------------------------------------------

    async def add_price_move(
        self,
        connection: asyncpg.Connection,
        *,
        kind: str,
        item_key: str,
        rank: int,
        side: str,
        source: str,
        user_id: int,
        quantity: int,
    ) -> None:
        await connection.execute(
            """
            INSERT INTO price_moves (kind, item_key, rank, side, source, user_id, quantity)
            VALUES ($1, $2, $3, $4, $5, $6, $7);
            """,
            kind,
            item_key,
            rank,
            side,
            source,
            user_id,
            quantity,
        )

    async def price_factors(self) -> dict[tuple[str, str, int], Decimal]:
        rows = await self._pool.fetch("SELECT kind, item_key, rank, factor FROM price_factors;")
        return {(r["kind"], r["item_key"], r["rank"]): r["factor"] for r in rows}

    async def price_moves_since(self, since: datetime) -> list[asyncpg.Record]:
        """Soma por item, lado e caçador desde since (para o recálculo do dia)."""

        return await self._pool.fetch(
            """
            SELECT kind, item_key, rank, side, user_id, SUM(quantity)::int AS quantity
            FROM price_moves WHERE created_at >= $1
            GROUP BY kind, item_key, rank, side, user_id;
            """,
            since,
        )

    async def price_run_done(self, day: date) -> bool:
        return await self._pool.fetchval("SELECT EXISTS (SELECT 1 FROM price_runs WHERE day = $1);", day)

    async def save_price_run(self, day: date, factors: dict[tuple[str, str, int], Decimal], purge_before: datetime) -> None:
        """Grava os fatores do dia, o histórico e marca o dia como feito (tudo junto)."""

        async with self.transaction() as connection:
            inserted = await connection.fetchval(
                "INSERT INTO price_runs (day) VALUES ($1) ON CONFLICT DO NOTHING RETURNING day;", day
            )
            if inserted is None:  # outro processo já fez o dia
                return
            rows = [(k, i, r, f) for (k, i, r), f in factors.items()]
            await connection.executemany(
                """
                INSERT INTO price_factors (kind, item_key, rank, factor) VALUES ($1, $2, $3, $4)
                ON CONFLICT (kind, item_key, rank) DO UPDATE SET factor = EXCLUDED.factor, updated_at = now();
                """,
                rows,
            )
            await connection.executemany(
                """
                INSERT INTO price_history (kind, item_key, rank, day, factor) VALUES ($1, $2, $3, $5, $4)
                ON CONFLICT (kind, item_key, rank, day) DO UPDATE SET factor = EXCLUDED.factor;
                """,
                [(k, i, r, f, day) for k, i, r, f in rows],
            )
            await connection.execute("DELETE FROM price_moves WHERE created_at < $1;", purge_before)

    async def price_history(self, kind: str, item_key: str, rank: int, since: date) -> list[asyncpg.Record]:
        return await self._pool.fetch(
            """
            SELECT day, factor FROM price_history
            WHERE kind = $1 AND item_key = $2 AND rank = $3 AND day >= $4 ORDER BY day;
            """,
            kind,
            item_key,
            rank,
            since,
        )

    async def market_volume(self, kind: str, item_key: str, rank: int, since: datetime) -> list[asyncpg.Record]:
        """Unidades negociadas no mercado por dia (horário de Brasília)."""

        return await self._pool.fetch(
            """
            SELECT (created_at AT TIME ZONE 'America/Sao_Paulo')::date AS day, SUM(quantity)::int AS quantity
            FROM price_moves
            WHERE kind = $1 AND item_key = $2 AND rank = $3 AND source = 'market' AND created_at >= $4
            GROUP BY 1 ORDER BY 1;
            """,
            kind,
            item_key,
            rank,
            since,
        )

    # --- mercado entre caçadores ---------------------------------------------------------------

    async def add_listing(
        self,
        connection: asyncpg.Connection,
        *,
        seller_id: int,
        kind: str,
        item_key: str,
        rank: int,
        unit_price: Decimal,
        quantity: int,
        expires_at: datetime,
    ) -> int:
        return await connection.fetchval(
            """
            INSERT INTO market_listings (seller_id, kind, item_key, rank, unit_price, quantity, expires_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id;
            """,
            seller_id,
            kind,
            item_key,
            rank,
            unit_price,
            quantity,
            expires_at,
        )

    async def count_listings(self, connection: asyncpg.Connection, seller_id: int, now: datetime) -> int:
        return await connection.fetchval(
            "SELECT count(*) FROM market_listings WHERE seller_id = $1 AND expires_at > $2;", seller_id, now
        )

    async def active_listings(self, now: datetime) -> list[asyncpg.Record]:
        return await self._pool.fetch(
            "SELECT * FROM market_listings WHERE expires_at > $1 ORDER BY created_at, id;", now
        )

    async def seller_listings(self, seller_id: int, now: datetime) -> list[asyncpg.Record]:
        return await self._pool.fetch(
            "SELECT * FROM market_listings WHERE seller_id = $1 AND expires_at > $2 ORDER BY created_at, id;",
            seller_id,
            now,
        )

    async def lock_listings(
        self,
        connection: asyncpg.Connection,
        *,
        kind: str,
        item_key: str,
        rank: int,
        unit_price: Decimal,
        exclude_seller: int,
        now: datetime,
    ) -> list[asyncpg.Record]:
        """Anúncios ativos de um item (sem os do comprador), do mais antigo ao mais novo, travados."""

        return await connection.fetch(
            """
            SELECT * FROM market_listings
            WHERE kind = $1 AND item_key = $2 AND rank = $3 AND unit_price = $4
              AND seller_id <> $5 AND expires_at > $6
            ORDER BY created_at, id
            FOR UPDATE;
            """,
            kind,
            item_key,
            rank,
            unit_price,
            exclude_seller,
            now,
        )

    async def lock_listing(self, connection: asyncpg.Connection, listing_id: int) -> asyncpg.Record | None:
        return await connection.fetchrow("SELECT * FROM market_listings WHERE id = $1 FOR UPDATE;", listing_id)

    async def set_listing_quantity(self, connection: asyncpg.Connection, listing_id: int, quantity: int) -> None:
        if quantity <= 0:
            await connection.execute("DELETE FROM market_listings WHERE id = $1;", listing_id)
        else:
            await connection.execute("UPDATE market_listings SET quantity = $2 WHERE id = $1;", listing_id, quantity)

    async def expired_listing_ids(self, now: datetime) -> list[int]:
        rows = await self._pool.fetch("SELECT id FROM market_listings WHERE expires_at <= $1 ORDER BY id;", now)
        return [row["id"] for row in rows]

    # --- Loja do bot ---------------------------------------------------------------------------

    async def add_bot_stock(
        self,
        connection: asyncpg.Connection,
        *,
        kind: str,
        item_key: str,
        rank: int,
        unit_paid: Decimal,
        quantity: int,
        seller_id: int,
    ) -> None:
        """Guarda o que o bot comprou de um caçador (a Loja do bot revende)."""

        await connection.execute(
            """
            INSERT INTO bot_shop_stock (kind, item_key, rank, unit_paid, quantity, seller_id)
            VALUES ($1, $2, $3, $4, $5, $6);
            """,
            kind,
            item_key,
            rank,
            unit_paid,
            quantity,
            seller_id,
        )

    async def purge_bot_stock(self, before: datetime) -> int:
        """Apaga o estoque de semanas anteriores (a Loja do bot zera toda segunda)."""

        status = await self._pool.execute("DELETE FROM bot_shop_stock WHERE created_at < $1;", before)
        return int(status.split()[-1])

    async def bot_stock_totals(self, since: datetime) -> list[asyncpg.Record]:
        """Estoque da semana, agrupado por item, rank e preço pago."""

        return await self._pool.fetch(
            """
            SELECT kind, item_key, rank, unit_paid, SUM(quantity)::int AS quantity
            FROM bot_shop_stock
            WHERE created_at >= $1
            GROUP BY kind, item_key, rank, unit_paid;
            """,
            since,
        )

    async def take_bot_stock(
        self,
        connection: asyncpg.Connection,
        *,
        kind: str,
        item_key: str,
        rank: int,
        unit_paid: Decimal,
        quantity: int,
        since: datetime,
    ) -> int:
        """Tira até quantity do estoque, do mais antigo para o mais novo. Devolve quanto tirou."""

        rows = await connection.fetch(
            """
            SELECT id, quantity FROM bot_shop_stock
            WHERE kind = $1 AND item_key = $2 AND rank = $3 AND unit_paid = $4 AND created_at >= $5
            ORDER BY created_at, id
            FOR UPDATE;
            """,
            kind,
            item_key,
            rank,
            unit_paid,
            since,
        )
        taken = 0
        for row in rows:
            if taken >= quantity:
                break
            use = min(row["quantity"], quantity - taken)
            if use == row["quantity"]:
                await connection.execute("DELETE FROM bot_shop_stock WHERE id = $1;", row["id"])
            else:
                await connection.execute(
                    "UPDATE bot_shop_stock SET quantity = quantity - $2 WHERE id = $1;", row["id"], use
                )
            taken += use
        return taken

    async def hunted_tiers(self, user_id: int) -> dict[str, set[int]]:
        """Monstros com pelo menos uma vitória: monstro -> tiers em que venceu."""

        rows = await self._pool.fetch(
            "SELECT monster_key, tier FROM hunt_counts WHERE user_id = $1 AND victories > 0;", user_id
        )
        out: dict[str, set[int]] = {}
        for row in rows:
            out.setdefault(row["monster_key"], set()).add(row["tier"])
        return out

    # --- Hunter Trials (MH6) ----------------------------------------------------------------------

    async def trial_records(self, user_id: int) -> dict[int, asyncpg.Record]:
        """Trial -> linha (completions, first_completed_at, best_grade, best_turns)."""

        rows = await self._pool.fetch("SELECT * FROM hunter_trials WHERE user_id = $1 ORDER BY trial;", user_id)
        return {row["trial"]: row for row in rows}

    async def record_trial(
        self, connection: asyncpg.Connection, user_id: int, trial: int, grade: Decimal, turns: int
    ) -> bool:
        """Soma uma conclusão e guarda o recorde (melhor nota; no empate, menos turnos).
        Devolve True se foi a primeira vez."""

        row = await connection.fetchrow(
            "SELECT completions, best_grade, best_turns FROM hunter_trials WHERE user_id = $1 AND trial = $2 FOR UPDATE;",
            user_id,
            trial,
        )
        if row is None:
            await connection.execute(
                "INSERT INTO hunter_trials (user_id, trial, completions, best_grade, best_turns) VALUES ($1, $2, 1, $3, $4);",
                user_id,
                trial,
                grade,
                turns,
            )
            return True
        better = (grade, -turns) > (row["best_grade"], -row["best_turns"])
        await connection.execute(
            """
            UPDATE hunter_trials SET completions = completions + 1,
                best_grade = CASE WHEN $3 THEN $4 ELSE best_grade END,
                best_turns = CASE WHEN $3 THEN $5 ELSE best_turns END
            WHERE user_id = $1 AND trial = $2;
            """,
            user_id,
            trial,
            better,
            grade,
            turns,
        )
        return False

    async def tier_victories(self, user_id: int, region: str | None = None) -> list[asyncpg.Record]:
        """Vitórias por monstro e tier (base das investigações): region, monster_key, tier, victories."""

        return await self._pool.fetch(
            """
            SELECT region, monster_key, tier, victories FROM hunt_counts
            WHERE user_id = $1 AND victories > 0 AND ($2::text IS NULL OR region = $2)
            ORDER BY region, tier, monster_key;
            """,
            user_id,
            region,
        )

    async def victories_in(
        self, connection: asyncpg.Connection, user_id: int, region: str, monster_key: str, tier: int
    ) -> int:
        value = await connection.fetchval(
            "SELECT victories FROM hunt_counts WHERE user_id = $1 AND region = $2 AND monster_key = $3 AND tier = $4;",
            user_id,
            region,
            monster_key,
            tier,
        )
        return int(value or 0)

    async def purge_history(self, keep: int) -> int:
        """Deixa só as keep caçadas mais recentes de cada caçador (as contagens ficam)."""

        result = await self._pool.execute(
            """
            DELETE FROM hunt_history h
            USING (
                SELECT id, row_number() OVER (PARTITION BY user_id ORDER BY ended_at DESC, id DESC) AS position
                FROM hunt_history
            ) ranked
            WHERE h.id = ranked.id AND ranked.position > $1;
            """,
            keep,
        )
        return int(result.split()[-1])

    async def recent_history(self, user_id: int, limit: int) -> list[asyncpg.Record]:
        return await self._pool.fetch(
            "SELECT * FROM hunt_history WHERE user_id = $1 ORDER BY ended_at DESC, id DESC LIMIT $2;",
            user_id,
            limit,
        )

    async def monster_counts(self, user_id: int) -> list[asyncpg.Record]:
        """Vitórias e derrotas por monstro e região (somando os tiers)."""

        return await self._pool.fetch(
            """
            SELECT region, monster_key, SUM(victories)::int AS victories, SUM(defeats)::int AS defeats
            FROM hunt_counts WHERE user_id = $1
            GROUP BY region, monster_key
            ORDER BY SUM(victories + defeats) DESC, monster_key;
            """,
            user_id,
        )

    async def weapon_counts(self, user_id: int) -> list[asyncpg.Record]:
        return await self._pool.fetch(
            """
            SELECT weapon_type, victories, defeats FROM hunt_weapon_counts WHERE user_id = $1
            ORDER BY victories + defeats DESC, weapon_type;
            """,
            user_id,
        )

    async def schedule_thread_close(self, thread_id: int, close_at: datetime) -> None:
        await self._pool.execute(
            """
            INSERT INTO hunt_thread_closes (thread_id, close_at) VALUES ($1, $2)
            ON CONFLICT (thread_id) DO UPDATE SET close_at = EXCLUDED.close_at;
            """,
            thread_id,
            close_at,
        )

    async def due_thread_closes(self) -> list[int]:
        rows = await self._pool.fetch("SELECT thread_id FROM hunt_thread_closes WHERE close_at <= now();")
        return [row["thread_id"] for row in rows]

    async def remove_thread_close(self, thread_id: int) -> None:
        await self._pool.execute("DELETE FROM hunt_thread_closes WHERE thread_id = $1;", thread_id)
