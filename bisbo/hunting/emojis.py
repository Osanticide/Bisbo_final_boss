"""Emojis dos monstros, criados como emojis do próprio aplicativo do bot.

Os ícones ficam em bisbo/assets/monster_icons/<chave_do_monstro>.png (128×128,
menos de 256 KB, como o Discord pede). Ao ligar, o bot cria o emoji que ainda não
existe e devolve o texto de cada um ("<:mh_rathalos:123>") para as telas usarem.

Trocar um ícone não atualiza o emoji já criado: apague o emoji no Developer Portal
(Bisbo Final Boss → Emojis) e ligue o bot de novo.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterable

log = logging.getLogger(__name__)

ICONS_DIR = Path(__file__).resolve().parents[1] / "assets" / "monster_icons"
PREFIX = "mh_"
NAME_LIMIT = 32  # máximo do Discord para nome de emoji


def emoji_image_url(emoji: str) -> str | None:
    """Endereço da imagem de um emoji do Discord ("<:nome:123>" -> .../emojis/123.png)."""

    if not emoji.startswith("<") or not emoji.endswith(">"):
        return None
    emoji_id = emoji[1:-1].rsplit(":", 1)[-1]
    if not emoji_id.isdigit():
        return None
    return f"https://cdn.discordapp.com/emojis/{emoji_id}.png"


def emoji_name(monster_key: str) -> str:
    return (PREFIX + monster_key)[:NAME_LIMIT]


def icon_path(monster_key: str, directory: Path = ICONS_DIR) -> Path:
    return directory / f"{monster_key}.png"


async def sync_monster_emojis(
    client: Any, monster_keys: Iterable[str], directory: Path = ICONS_DIR
) -> dict[str, str]:
    """Garante um emoji por monstro e devolve {chave do monstro: "<:mh_x:id>"}.

    client é o bot (discord.Client): usa fetch_application_emojis e
    create_application_emoji. Um ícone faltando só deixa aquele monstro sem emoji.
    """

    existing = {emoji.name: emoji for emoji in await client.fetch_application_emojis()}
    result: dict[str, str] = {}
    created = 0
    missing = []

    for key in monster_keys:
        name = emoji_name(key)
        emoji = existing.get(name)
        if emoji is None:
            path = icon_path(key, directory)
            if not path.exists():
                missing.append(key)
                continue
            try:
                emoji = await client.create_application_emoji(name=name, image=path.read_bytes())
            except Exception:  # noqa: BLE001 — um emoji falhar não pode derrubar o bot
                log.warning("Não consegui criar o emoji de %s.", key, exc_info=True)
                continue
            created += 1
        result[key] = str(emoji)

    if created:
        log.info("Emojis de monstros criados: %d.", created)
    if missing:
        log.warning("Monstros sem ícone em %s: %s", directory, ", ".join(missing))
    return result
