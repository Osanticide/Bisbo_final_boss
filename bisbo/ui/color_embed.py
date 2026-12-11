"""Embeds das cores: loja, confirmação, compra, lista, escolher e erros."""

from __future__ import annotations

from typing import Any

import discord

from bisbo.catalog import ColorCatalog
from bisbo.colors.rules import ColorError, format_hex
from bisbo.colors.service import ColorShopEntry, OwnedColor
from bisbo.economy.money import format_money
from bisbo.texts import Texts
from bisbo.ui.embeds import COLOR_WARNING

SHOP_PAGE_SIZE = 10
LIST_PAGE_SIZE = 15


def page_count(total_items: int, page_size: int) -> int:
    return max(1, -(-total_items // page_size))


def page_slice(items: list, page: int, page_size: int) -> list:
    return items[page * page_size : (page + 1) * page_size]


# --- loja ------------------------------------------------------------------------------


def build_color_shop_embed(
    texts: Texts,
    catalog: ColorCatalog,
    entries: list[ColorShopEntry],
    page: int,
    color: discord.Color,
) -> discord.Embed:
    total_pages = page_count(len(entries), SHOP_PAGE_SIZE)
    pages = {"pagina": page + 1, "paginas": total_pages}

    # A cor livre fica sempre no topo da lista.
    lines = [texts.get("colors.shop.custom_line", preco=format_money(catalog.custom_price)), ""]
    for entry in page_slice(entries, page, SHOP_PAGE_SIZE):
        key = "colors.shop.line_owned" if entry.owned else "colors.shop.line_buyable"
        lines.append(
            texts.get(
                key,
                nome=entry.color.name,
                codigo=format_hex(entry.color.value),
                preco=format_money(catalog.palette_price),
            )
        )

    embed = discord.Embed(
        title=texts.get("colors.shop.title", **pages),
        description="\n".join(lines),
        color=color,
    )
    embed.set_footer(text=texts.get("colors.shop.footer", **pages))
    return embed


def build_color_confirm_embed(texts: Texts, name: str, value: int, price) -> discord.Embed:
    """A barra do embed já vem na cor (prévia)."""

    fields = {"nome": name, "codigo": format_hex(value), "preco": format_money(price)}
    return discord.Embed(
        title=texts.get("colors.confirm.title", **fields),
        description=texts.get("colors.confirm.description", **fields),
        color=discord.Color(value),
    )


def build_color_purchased_embed(
    texts: Texts, member: discord.abc.User, name: str, value: int
) -> discord.Embed:
    fields = {"membro": member.mention, "nome": name, "codigo": format_hex(value)}
    return discord.Embed(
        title=texts.get("colors.purchased.title", **fields),
        description=texts.get("colors.purchased.description", **fields),
        color=discord.Color(value),
    )


def build_color_announce_embed(
    texts: Texts, member: discord.abc.User, name: str, value: int
) -> discord.Embed:
    fields = {"membro": member.mention, "nome": name, "codigo": format_hex(value)}
    embed = discord.Embed(
        title=texts.get("colors.purchased.announce_title", **fields),
        description=texts.get("colors.purchased.announce", **fields),
        color=discord.Color(value),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


# --- /perfil cor ---------------------------------------------------------------------------


def build_color_list_embed(
    texts: Texts,
    member: discord.abc.User,
    owned: list[OwnedColor],
    current_value: int | None,
    page: int,
    color: discord.Color,
) -> discord.Embed:
    total_pages = page_count(len(owned), LIST_PAGE_SIZE)
    pages = {"pagina": page + 1, "paginas": total_pages}

    lines = []
    for entry in page_slice(owned, page, LIST_PAGE_SIZE):
        key = "colors.list.line_equipped" if entry.value == current_value else "colors.list.line"
        lines.append(
            texts.get(key, numero=entry.number, cor=entry.name, codigo=format_hex(entry.value))
        )

    embed = discord.Embed(
        title=texts.get("colors.list.title", nome=member.display_name),
        description="\n".join(lines) or texts.get("colors.list.empty"),
        color=color,
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=texts.get("colors.list.footer", **pages))
    return embed


def build_color_equip_embed(
    texts: Texts, chosen: OwnedColor | None, color: discord.Color
) -> discord.Embed:
    if chosen is None:
        return discord.Embed(
            title=texts.get("colors.equip.removed_title"),
            description=texts.get("colors.equip.removed_description"),
            color=color,
        )

    fields = {"cor": chosen.name, "codigo": format_hex(chosen.value)}
    return discord.Embed(
        title=texts.get("colors.equip.equipped_title", **fields),
        description=texts.get("colors.equip.equipped_description", **fields),
        color=color,
    )


# --- erros ------------------------------------------------------------------------------------


def build_color_error_embed(texts: Texts, error: ColorError) -> discord.Embed:
    fields: dict[str, Any] = {"numero": "", "codigo": "", "preco": "", "carteira": "", "banco": ""}
    for name, value in error.fields.items():
        fields[name] = format_money(value) if name in ("preco", "carteira", "banco") else value

    return discord.Embed(
        title=texts.get("colors.errors.title"),
        description=texts.get(f"colors.errors.{error.key}", **fields),
        color=COLOR_WARNING,
    )
