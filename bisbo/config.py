"""Leitura e validação das configurações do .env."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(Exception):
    """Configuração ausente ou inválida."""


@dataclass(frozen=True, slots=True)
class Config:
    discord_token: str
    guild_id: int
    database_url: str
    log_level: str
    # Opcionais: None quando não preenchidos no .env.
    afk_channel_id: int | None = None
    level_up_channel_id: int | None = None
    casino_channel_id: int | None = None
    hunt_channel_id: int | None = None


def _optional_id(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"{name} precisa ser um número (ou ficar vazio).") from None


def load_config() -> Config:
    """Carrega o .env e valida todos os campos obrigatórios."""

    load_dotenv()

    token = os.getenv("DISCORD_TOKEN", "").strip()
    guild_raw = os.getenv("DISCORD_GUILD_ID", "").strip()
    database_url = os.getenv("DATABASE_URL", "").strip()
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

    missing = [
        name
        for name, value in (
            ("DISCORD_TOKEN", token),
            ("DISCORD_GUILD_ID", guild_raw),
            ("DATABASE_URL", database_url),
        )
        if not value
    ]
    if missing:
        raise ConfigError(f"Faltam variáveis no .env: {', '.join(missing)}.")

    try:
        guild_id = int(guild_raw)
    except ValueError:
        raise ConfigError("DISCORD_GUILD_ID precisa ser um número.") from None

    if log_level not in VALID_LOG_LEVELS:
        raise ConfigError(
            f"LOG_LEVEL inválido: {log_level}. Use um destes: {', '.join(VALID_LOG_LEVELS)}."
        )

    return Config(
        discord_token=token,
        guild_id=guild_id,
        database_url=database_url,
        log_level=log_level,
        afk_channel_id=_optional_id("AFK_CHANNEL_ID"),
        level_up_channel_id=_optional_id("LEVEL_UP_CHANNEL_ID"),
        casino_channel_id=_optional_id("CASINO_CHANNEL_ID"),
        hunt_channel_id=_optional_id("HUNT_CHANNEL_ID"),
    )
