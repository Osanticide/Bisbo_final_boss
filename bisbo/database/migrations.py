"""Migrações numeradas do banco.

Cada arquivo em migrations/ segue o padrão 001_nome.sql e é aplicado
uma única vez, em ordem, dentro de uma transação. As versões aplicadas
ficam registradas na tabela schema_migrations.

Regra de ouro: nunca edite uma migração que já foi aplicada.
Para mudar o banco, crie um arquivo novo com o próximo número.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
FILENAME_PATTERN = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")

CREATE_TRACKING_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class MigrationError(Exception):
    """Problema nos arquivos de migração."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    path: Path


def discover_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Lista as migrações da pasta, validando nomes e números repetidos."""

    migrations: list[Migration] = []

    for path in directory.glob("*.sql"):
        match = FILENAME_PATTERN.match(path.name)
        if match is None:
            raise MigrationError(
                f"Nome de migração inválido: {path.name} (use o padrão 001_nome.sql)."
            )
        migrations.append(Migration(int(match[1]), match[2], path))

    migrations.sort(key=lambda migration: migration.version)

    versions = [migration.version for migration in migrations]
    duplicated = sorted({v for v in versions if versions.count(v) > 1})
    if duplicated:
        raise MigrationError(f"Número de migração repetido: {duplicated}.")

    return migrations


async def apply_migrations(
    pool: asyncpg.Pool, directory: Path = MIGRATIONS_DIR
) -> list[Migration]:
    """Aplica as migrações pendentes e devolve as que foram aplicadas agora."""

    migrations = discover_migrations(directory)
    applied_now: list[Migration] = []

    async with pool.acquire() as connection:
        await connection.execute(CREATE_TRACKING_TABLE)

        rows = await connection.fetch("SELECT version FROM schema_migrations;")
        already_applied = {row["version"] for row in rows}

        for migration in migrations:
            if migration.version in already_applied:
                continue

            sql = migration.path.read_text(encoding="utf-8")

            async with connection.transaction():
                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES ($1, $2);",
                    migration.version,
                    migration.name,
                )

            applied_now.append(migration)
            log.info("Migração aplicada: %03d_%s", migration.version, migration.name)

    if not applied_now:
        log.info("Banco já está atualizado (%d migrações).", len(migrations))

    return applied_now
