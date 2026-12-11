"""Embeds dos títulos: loja, confirmação, compra, lista, equipar e erros."""

from __future__ import annotations

from typing import Any

import discord

from bisbo.catalog import Title
from bisbo.economy.money import format_money
from bisbo.texts import Texts
from bisbo.titles.service import OwnedTitle, ShopEntry, ShopStatus, TitleError
from bisbo.ui.embeds import COLOR_DEFAULT, COLOR_LEVEL_UP, COLOR_SUCCESS, COLOR_WARNING

SHOP_PAGE_SIZE = 10
LIST_PAGE_SIZE = 15

_SHOP_LINE_KEYS = {
    ShopStatus.BUYABLE: "titles.shop.line_buyable",
    ShopStatus.OWNED: "titles.shop.line_owned",
    ShopStatus.LOCKED: "titles.shop.line_locked",
}


def page_count(total_items: int, page_size: int) -> int:
    return max(1, -(-total_items // page_size))


def page_slice(items: list, page: int, page_size: int) -> list:
    return items[page * page_size : (page + 1) * page_size]


# --- loja ------------------------------------------------------------------------------


def _title_fields(title: Title) -> dict[str, Any]:
    return {
        "nome": title.name,
        "descricao": title.description,
        "preco": format_money(title.price) if title.price is not None else "",
        "nivel": title.level if title.level is not None else "",
    }


def build_title_shop_embed(texts: Texts, entries: list[ShopEntry], page: int) -> discord.Embed:
    total_pages = page_count(len(entries), SHOP_PAGE_SIZE)
    pages = {"pagina": page + 1, "paginas": total_pages}

    lines = [
        texts.get(_SHOP_LINE_KEYS[entry.status], **_title_fields(entry.title))
        for entry in page_slice(entries, page, SHOP_PAGE_SIZE)
    ]

    embed = discord.Embed(
        title=texts.get("titles.shop.title", **pages),
        description="\n".join(lines) or "—",
        color=COLOR_DEFAULT,
    )
    embed.set_footer(text=texts.get("titles.shop.footer", **pages))
    return embed


def build_confirm_embed(texts: Texts, title: Title) -> discord.Embed:
    fields = {"nome": title.name, "preco": format_money(title.price)}
    return discord.Embed(
        title=texts.get("titles.confirm.title", **fields),
        description=texts.get("titles.confirm.description", **fields),
        color=COLOR_WARNING,
    )


def build_purchased_embed(texts: Texts, member: discord.abc.User, title: Title) -> discord.Embed:
    fields = {"membro": member.mention, "nome": title.name}
    return discord.Embed(
        title=texts.get("titles.purchased.title", **fields),
        description=texts.get("titles.purchased.description", **fields),
        color=COLOR_SUCCESS,
    )


def build_announce_embed(texts: Texts, member: discord.abc.User, title: Title) -> discord.Embed:
    fields = {"membro": member.mention, "nome": title.name}
    embed = discord.Embed(
        title=texts.get("titles.purchased.announce_title", **fields),
        description=texts.get("titles.purchased.announce", **fields),
        color=COLOR_LEVEL_UP,
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


# --- /perfil titulo ------------------------------------------------------------------------


def build_title_list_embed(
    texts: Texts,
    member: discord.abc.User,
    owned: list[OwnedTitle],
    equipped_key: str | None,
    page: int,
) -> discord.Embed:
    total_pages = page_count(len(owned), LIST_PAGE_SIZE)
    pages = {"pagina": page + 1, "paginas": total_pages}

    lines = []
    for entry in page_slice(owned, page, LIST_PAGE_SIZE):
        name = entry.title.name if entry.title else texts.get("titles.list.unknown")
        key = "titles.list.line_equipped" if entry.key == equipped_key else "titles.list.line"
        lines.append(texts.get(key, numero=entry.number, titulo=name))

    embed = discord.Embed(
        title=texts.get("titles.list.title", nome=member.display_name),
        description="\n".join(lines) or texts.get("titles.list.empty"),
        color=COLOR_DEFAULT,
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=texts.get("titles.list.footer", **pages))
    return embed


def build_equip_embed(texts: Texts, title: Title | None) -> discord.Embed:
    if title is None:
        return discord.Embed(
            title=texts.get("titles.equip.removed_title"),
            description=texts.get("titles.equip.removed_description"),
            color=COLOR_SUCCESS,
        )
    return discord.Embed(
        title=texts.get("titles.equip.equipped_title", titulo=title.name),
        description=texts.get("titles.equip.equipped_description", titulo=title.name),
        color=COLOR_SUCCESS,
    )


# --- erros ------------------------------------------------------------------------------------


def build_title_error_embed(texts: Texts, error: TitleError) -> discord.Embed:
    fields: dict[str, Any] = {"numero": "", "preco": "", "carteira": "", "banco": ""}
    for name, value in error.fields.items():
        fields[name] = format_money(value) if name in ("preco", "carteira", "banco") else value

    return discord.Embed(
        title=texts.get("titles.errors.title"),
        description=texts.get(f"titles.errors.{error.key}", **fields),
        color=COLOR_WARNING,
    )
