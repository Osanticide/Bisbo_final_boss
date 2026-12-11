"""Configuração de logs: terminal + arquivo em logs/bisbo.log."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: str, log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)

    # Guarda até 4 arquivos de 5 MB (bisbo.log, bisbo.log.1, ...).
    log_file = RotatingFileHandler(
        log_dir / "bisbo.log",
        maxBytes=5_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    log_file.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(console)
    root.addHandler(log_file)

    # O discord.py em DEBUG é muito barulhento; deixamos em INFO.
    logging.getLogger("discord").setLevel(max(logging.INFO, root.level))
