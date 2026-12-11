"""Embeds da economia: saldo, depósito, saque, transferência, extrato e erros."""

from typing import Any

import discord

from bisbo.economy.models import Account, Balance, LedgerEntry, MoveResult
from bisbo.economy.money import EconomyError, format_money, format_signed
from bisbo.texts import Texts
from bisbo.ui.embeds import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, footer_text


def account_name(texts: Texts, account: Account | str) -> str:
    return texts.get(f"economy.accounts.{Account(account).value}")


def account_in(texts: Texts, account: Account | str) -> str:
    """'na carteira' / 'no banco'."""

    return texts.get(f"economy.accounts.{Account(account).value}_in")


# --- /saldo -------------------------------------------------------------------------


def build_balance_embed(texts: Texts, member: discord.abc.User, balance: Balance) -> discord.Embed:
    who = {"membro": member.mention, "nome": member.display_name}

    embed = discord.Embed(title=texts.get("economy.balance.title", **who), color=COLOR_DEFAULT)
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name=texts.get("economy.balance.wallet_name"), value=format_money(balance.wallet))
    embed.add_field(name=texts.get("economy.balance.bank_name"), value=format_money(balance.bank))
    embed.add_field(name=texts.get("economy.balance.total_name"), value=format_money(balance.total))
    embed.set_footer(text=footer_text(texts, texts.get("economy.balance.footer")))
    return embed


# --- depósito, saque e transferência --------------------------------------------------


def _move_fields(result: MoveResult) -> dict[str, Any]:
    return {
        "valor": format_money(result.amount),
        "liquido": format_money(result.net),
        "taxa": format_money(result.fee),
    }


def build_move_embed(texts: Texts, section: str, result: MoveResult) -> discord.Embed:
    """section: 'deposit' ou 'withdraw'."""

    fields = _move_fields(result)
    return discord.Embed(
        title=texts.get(f"economy.{section}.title", **fields),
        description=texts.get(f"economy.{section}.description", **fields),
        color=COLOR_SUCCESS,
    )


def build_transfer_embed(
    texts: Texts, recipient: discord.abc.User, result: MoveResult
) -> discord.Embed:
    fields = {
        **_move_fields(result),
        "membro": recipient.mention,
        "nome": recipient.display_name,
        "conta": account_name(texts, result.source),
    }
    return discord.Embed(
        title=texts.get("economy.transfer.title", **fields),
        description=texts.get("economy.transfer.description", **fields),
        color=COLOR_SUCCESS,
    )


# --- extrato ----------------------------------------------------------------------------


def _entry_line(texts: Texts, entry: LedgerEntry) -> str:
    timestamp = int(entry.created_at.timestamp())
    other = f"<@{entry.counterparty_id}>" if entry.counterparty_id else "?"

    return texts.get(
        "economy.statement.line",
        # <t:...> o Discord mostra no fuso de quem está vendo.
        data=f"<t:{timestamp}:d> <t:{timestamp}:t>",
        emoji=texts.get(f"economy.statement.emojis.{entry.kind}"),
        tipo=texts.get(
            f"economy.statement.kinds.{entry.kind}", outro=other, item=entry.note or "?"
        ),
        valor=format_signed(entry.amount),
        conta=account_name(texts, entry.account),
    )


def build_statement_embed(
    texts: Texts,
    member: discord.abc.User,
    entries: list[LedgerEntry],
    *,
    page: int,
    total_pages: int,
) -> discord.Embed:
    fields = {"nome": member.display_name, "pagina": page + 1, "paginas": total_pages}

    if entries:
        description = "\n".join(_entry_line(texts, entry) for entry in entries)
    else:
        description = texts.get("economy.statement.empty")

    embed = discord.Embed(
        title=texts.get("economy.statement.title", **fields),
        description=description,
        color=COLOR_DEFAULT,
    )
    embed.set_footer(text=texts.get("economy.statement.footer", **fields))
    return embed


# --- erros ------------------------------------------------------------------------------


def build_economy_error_embed(texts: Texts, error: EconomyError) -> discord.Embed:
    fields: dict[str, Any] = {"valor": "", "saldo": "", "conta": ""}

    for name, value in error.fields.items():
        if name == "conta":
            fields[name] = account_in(texts, value)
        elif name in ("valor", "saldo"):
            fields[name] = format_money(value)
        else:
            fields[name] = value

    return discord.Embed(
        title=texts.get("economy.errors.title"),
        description=texts.get(f"economy.errors.{error.key}", **fields),
        color=COLOR_WARNING,
    )
