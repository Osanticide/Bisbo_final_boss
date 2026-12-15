"""Inicialização: lê a configuração, liga os logs e roda o bot."""

import logging
import sys
from pathlib import Path

import discord

from bisbo.bot import BisboBot
from bisbo.catalog import CatalogError, load_colors, load_jobs, load_titles
from bisbo.config import ConfigError, load_config
from bisbo.database.pool import DatabaseConnectionError
from bisbo.hunting.catalog import load_hunting_catalog
from bisbo.logging_setup import setup_logging
from bisbo.texts import TextError, load_texts

PROJECT_ROOT = Path(__file__).resolve().parents[1]

log = logging.getLogger("bisbo")


def run() -> None:
    try:
        config = load_config()
    except ConfigError as error:
        print(f"[ERRO] {error}")
        print("Confira o arquivo .env (use o .env.example como modelo).")
        sys.exit(1)

    setup_logging(config.log_level, PROJECT_ROOT / "logs")

    try:
        texts = load_texts()
    except TextError as error:
        log.error("%s", error)
        log.error("Corrija os arquivos em bisbo/texts/ e ligue o bot de novo.")
        sys.exit(1)

    if texts.unknown_keys:
        log.warning(
            "Textos que o bot não usa (erro de digitação?): %s",
            ", ".join(texts.unknown_keys),
        )

    try:
        title_catalog = load_titles()
        color_catalog = load_colors()
        job_catalog = load_jobs()
        hunting_catalog = load_hunting_catalog()
    except CatalogError as error:
        log.error("%s", error)
        log.error(
            "Corrija os arquivos em bisbo/catalog/ (os do Monster Hunting são gerados pelo "
            "'python -m mhdados catalogo') e ligue o bot de novo."
        )
        sys.exit(1)

    bot = BisboBot(config, texts, title_catalog, color_catalog, job_catalog, hunting_catalog)

    try:
        # log_handler=None: usamos a configuração de logs do próprio projeto.
        bot.run(config.discord_token, log_handler=None)
    except discord.LoginFailure:
        log.error("Token inválido. Gere um novo no Developer Portal e atualize o .env.")
        sys.exit(1)
    except discord.PrivilegedIntentsRequired:
        log.error(
            "Faltam intents no Developer Portal. Na aba Bot, ative "
            "Server Members Intent e Message Content Intent."
        )
        sys.exit(1)
    except DatabaseConnectionError as error:
        log.error("Não consegui conectar no PostgreSQL: %s", error)
        log.error("Confira se o PostgreSQL está rodando e se o DATABASE_URL está certo.")
        sys.exit(1)
