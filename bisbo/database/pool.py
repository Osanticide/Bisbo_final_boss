"""Pool de conexões com o PostgreSQL."""

import logging

import asyncpg

log = logging.getLogger(__name__)


class DatabaseConnectionError(Exception):
    """Não foi possível conectar no PostgreSQL."""


class Database:
    def __init__(self, dsn: str):
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("O banco ainda não foi conectado.")
        return self._pool

    async def connect(self) -> None:
        if self._pool is not None:
            return

        try:
            self._pool = await asyncpg.create_pool(
                dsn=self._dsn,
                min_size=1,
                max_size=5,
                command_timeout=30,
            )
        except (OSError, asyncpg.PostgresError) as error:
            raise DatabaseConnectionError(str(error)) from error

        log.info("Conectado ao PostgreSQL.")

    async def close(self) -> None:
        if self._pool is None:
            return

        await self._pool.close()
        self._pool = None
        log.info("Conexões com o PostgreSQL encerradas.")
