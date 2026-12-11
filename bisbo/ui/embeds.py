"""Padrão visual dos embeds do bot.

As cores ficam aqui; os textos ficam em bisbo/texts/*.toml.

REGRA DO BOT: todo embed que é sobre uma pessoa (ou para ela) usa a cor
de perfil dela. Exceções: mensagens de erro/aviso (mantêm laranja e
vermelho) e a confirmação/anúncio de compra de cor (mostram a cor comprada).
Use person_color() ou BisboBot.person_color() para seguir a regra.
"""

import discord

from bisbo.texts import Texts

COLOR_DEFAULT = discord.Color.blurple()
COLOR_SUCCESS = discord.Color.green()
COLOR_ERROR = discord.Color.red()
COLOR_WARNING = discord.Color.orange()
COLOR_LEVEL_UP = discord.Color.gold()


def person_color(value: int | None) -> discord.Color:
    """Cor de perfil da pessoa (ou a cor padrão do bot, se ela não escolheu)."""

    return discord.Color(value) if value else COLOR_DEFAULT


def footer_text(texts: Texts, section: str) -> str:
    return texts.get("common.footer", bot=texts.get("common.bot_name"), secao=section)


def error_embed(texts: Texts, message: str | None = None, *, title: str | None = None) -> discord.Embed:
    return discord.Embed(
        title=title or texts.get("common.errors.generic_title"),
        description=message or texts.get("common.errors.generic"),
        color=COLOR_ERROR,
    )


def success_embed(title: str, message: str) -> discord.Embed:
    return discord.Embed(title=title, description=message, color=COLOR_SUCCESS)


def warning_embed(texts: Texts, message: str, *, title: str | None = None) -> discord.Embed:
    return discord.Embed(
        title=title or texts.get("common.warning_title"),
        description=message,
        color=COLOR_WARNING,
    )
