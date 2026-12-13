"""Embeds do cassino (/cassino ..., /jackpot ..., /admin cassino).

A cor é aplicada pelo cog (regra: embeds da pessoa usam a cor dela).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

import discord

from bisbo.casino.games import (
    COINFLIP_PAYOUT,
    DICE_PAYOUTS,
    SLOT_PRIZES,
    DiceBet,
)
from bisbo.casino.repository import Competitor, RankingRow
from bisbo.casino.service import (
    COMPETITORS_PAGE_SIZE,
    RANKING_PAGE_SIZE,
    DrawResult,
    HouseView,
    JackpotInfo,
    PlayResult,
)
from bisbo.economy.money import format_money, format_signed
from bisbo.texts import Texts
from bisbo.ui.embeds import error_embed

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}

# Ordem das páginas do guia. Partes novas do cassino acrescentam aqui.
GUIDE_PAGES = ("overview", "jackpot", "coinflip", "slots", "dice")


def format_multiplier(value: Decimal) -> str:
    text = f"{value.normalize():f}".replace(".", ",")
    return f"{text}×"


def big_date(moment: datetime) -> str:
    return discord.utils.format_dt(moment, "F")


def relative(moment: datetime) -> str:
    return discord.utils.format_dt(moment, "R")


def game_name(texts: Texts, game: str) -> str:
    return texts.get(f"casino.games.{game}")


# --- jogada ---------------------------------------------------------------------------------


def build_play_embed(
    texts: Texts,
    member: discord.abc.User,
    result: PlayResult,
    *,
    choice: str = "",
) -> discord.Embed:
    """choice: o que a pessoa escolheu, já com o nome para mostrar
    (lado da moeda ou tipo de aposta nos dados)."""

    display = result.outcome.display
    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "jogo": game_name(texts, result.game),
        "aposta": format_money(result.bet),
        "premio": format_money(result.payout),
        "carteira": format_money(result.wallet_after),
        "parte_jackpot": format_money(result.jackpot_share),
        "lado": "",
        "escolha": choice,
        "rolos": "",
        "dado1": "",
        "dado2": "",
        "soma": "",
        "aposta_tipo": choice,
    }

    if result.game == "coinflip":
        fields["lado"] = texts.get(f"casino.coin.{display[0]}")
        line = texts.get("casino.play.coinflip_line", **fields)
    elif result.game == "slots":
        fields["rolos"] = " ".join(display)
        line = texts.get("casino.play.slots_line", **fields)
    else:
        fields["dado1"], fields["dado2"] = display
        fields["soma"] = int(display[0]) + int(display[1])
        line = texts.get("casino.play.dice_line", **fields)

    if result.payout > 0:
        verdict = texts.get("casino.play.win", **fields)
    elif result.outcome.label == "near_miss":
        verdict = texts.get("casino.play.near_miss", **fields)
    else:
        verdict = texts.get("casino.play.loss", **fields)

    embed = discord.Embed(
        title=texts.get(f"casino.play.title_{result.game}", **fields),
        description=f"{line}\n\n{verdict}",
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    for key in ("bet", "prize", "wallet"):
        embed.add_field(
            name=texts.get(f"casino.play.{key}_name", **fields),
            value=texts.get(f"casino.play.{key}_value", **fields),
            inline=True,
        )

    footer_key = "casino.play.footer_loss" if result.jackpot_share > 0 else "casino.play.footer"
    embed.set_footer(text=texts.get(footer_key, **fields))
    return embed


def build_announce(
    texts: Texts, member: discord.abc.User, result: PlayResult
) -> tuple[str, discord.Embed]:
    fields = {
        "membro": member.mention,
        "nome": member.display_name,
        "jogo": game_name(texts, result.game),
        "aposta": format_money(result.bet),
        "premio": format_money(result.payout),
        "multiplicador": format_multiplier(
            (result.payout / result.bet).quantize(Decimal("0.1"))
        ),
    }
    embed = discord.Embed(
        title=texts.get("casino.announce.title", **fields),
        description=texts.get("casino.announce.description", **fields),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    return texts.get("casino.announce.content", **fields), embed


# --- jackpot -------------------------------------------------------------------------------------


def build_jackpot_value_embed(texts: Texts, info: JackpotInfo) -> discord.Embed:
    fields = {
        "valor": format_money(info.amount),
        "proximo": big_date(info.next_draw),
        "quando": relative(info.next_draw),
        "concorrentes": len(info.competitors),
    }
    return discord.Embed(
        title=texts.get("casino.jackpot.value_title", **fields),
        description=texts.get("casino.jackpot.value_description", **fields),
    )


def competitor_pages(competitors: list[Competitor]) -> int:
    return max(1, -(-len(competitors) // COMPETITORS_PAGE_SIZE))


def build_competitors_embed(
    texts: Texts, competitors: list[Competitor], *, page: int
) -> discord.Embed:
    total_pages = competitor_pages(competitors)
    start = page * COMPETITORS_PAGE_SIZE
    lines = [
        texts.get(
            "casino.jackpot.competitors_line",
            posicao=start + index + 1,
            membro=f"<@{item.user_id}>",
            jogadas=item.plays,
        )
        for index, item in enumerate(competitors[start : start + COMPETITORS_PAGE_SIZE])
    ]
    embed = discord.Embed(
        title=texts.get("casino.jackpot.competitors_title"),
        description="\n".join(lines) or texts.get("casino.jackpot.competitors_empty"),
    )
    embed.set_footer(
        text=texts.get("casino.jackpot.competitors_footer", pagina=page + 1, paginas=total_pages)
    )
    return embed


def build_draw_announce(
    texts: Texts, draw: DrawResult, winner: discord.abc.User | None
) -> tuple[str | None, discord.Embed]:
    fields = {
        "membro": winner.mention if winner else "",
        "nome": winner.display_name if winner else "",
        "valor": format_money(draw.amount if winner else draw.carried),
        "concorrentes": draw.competitors,
        "proximo": big_date(draw.next_draw),
        "quando": relative(draw.next_draw),
    }
    if winner is None:
        embed = discord.Embed(
            title=texts.get("casino.jackpot.draw_nobody_title", **fields),
            description=texts.get("casino.jackpot.draw_nobody", **fields),
        )
        return None, embed

    embed = discord.Embed(
        title=texts.get("casino.jackpot.draw_title", **fields),
        description=texts.get("casino.jackpot.draw_description", **fields),
    )
    embed.set_thumbnail(url=winner.display_avatar.url)
    return texts.get("casino.jackpot.draw_content", **fields), embed


# --- ranking -------------------------------------------------------------------------------------


def build_ranking_embed(
    texts: Texts, rows: list[RankingRow], *, page: int, total_pages: int
) -> discord.Embed:
    start = page * RANKING_PAGE_SIZE
    lines = []
    for index, row in enumerate(rows):
        position = start + index + 1
        lines.append(
            texts.get(
                "casino.ranking.line",
                posicao=position,
                medalha=MEDALS.get(position, "▫️"),
                membro=f"<@{row.user_id}>",
                lucro=format_signed(row.profit),
                jogadas=row.plays,
            )
        )
    embed = discord.Embed(
        title=texts.get("casino.ranking.title"),
        description="\n".join([texts.get("casino.ranking.description"), "", *lines])
        if lines
        else texts.get("casino.ranking.empty"),
    )
    embed.set_footer(
        text=texts.get("casino.ranking.footer", pagina=page + 1, paginas=max(1, total_pages))
    )
    return embed


# --- guia -------------------------------------------------------------------------------------------


def build_guide_embed(texts: Texts, page: int, channel_mention: str) -> discord.Embed:
    key = GUIDE_PAGES[page]
    fields = {"canal": channel_mention, "multiplicador": format_multiplier(COINFLIP_PAYOUT)}
    lines = [texts.get(f"casino.guide.{key}", **fields)]

    if key == "slots":
        lines += [
            texts.get(
                "casino.guide.slots_line",
                simbolos=prize.symbols,
                multiplicador=format_multiplier(prize.multiplier),
            )
            for prize in SLOT_PRIZES
        ]
        lines.append(texts.get("casino.guide.slots_note", **fields))
    elif key == "dice":
        lines += [
            texts.get(
                "casino.guide.dice_line",
                aposta_tipo=texts.get(f"casino.dice_bets.{bet.value}"),
                multiplicador=format_multiplier(DICE_PAYOUTS[bet]),
            )
            for bet in DiceBet
        ]

    embed = discord.Embed(
        title=texts.get(f"casino.guide.{key}_title", **fields), description="\n".join(lines)
    )
    embed.set_footer(
        text=texts.get("casino.guide.footer", pagina=page + 1, paginas=len(GUIDE_PAGES))
    )
    return embed


# --- admin ------------------------------------------------------------------------------------------


def build_house_embed(
    texts: Texts, member: discord.abc.User, view: HouseView
) -> discord.Embed:
    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "lucro_24h": format_signed(view.profit_24h),
        "fator": f"{view.heat:.2f}".replace(".", ","),
        "jogos": ", ".join(game_name(texts, game) for game, ok in view.bait.items() if ok),
        "jogo": "",
        "restantes": "",
        "ate": "",
        "lucro_total": format_signed(view.totals.profit),
        "apostado": format_money(view.totals.bet),
        "jogadas": view.totals.plays,
    }

    embed = discord.Embed(title=texts.get("casino.admin.title", **fields))
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(
        name=texts.get("casino.admin.heat_name", **fields),
        value=texts.get("casino.admin.heat_value", **fields),
        inline=False,
    )
    embed.add_field(
        name=texts.get("casino.admin.bait_name", **fields),
        value=texts.get(
            "casino.admin.bait_value" if fields["jogos"] else "casino.admin.bait_none", **fields
        ),
        inline=False,
    )
    hangover_lines = [
        texts.get(
            "casino.admin.hangover_line",
            **{
                **fields,
                "jogo": game_name(texts, game),
                "restantes": hangover.remaining,
                "ate": relative(hangover.expires_at),
            },
        )
        for game, hangover in view.hangovers.items()
    ]
    embed.add_field(
        name=texts.get("casino.admin.hangover_name", **fields),
        value="\n".join(hangover_lines) or texts.get("casino.admin.hangover_none", **fields),
        inline=False,
    )
    embed.add_field(
        name=texts.get("casino.admin.totals_name", **fields),
        value=texts.get("casino.admin.totals_value", **fields),
        inline=False,
    )
    return embed


def build_casino_error_embed(texts: Texts, key: str, **fields: Any) -> discord.Embed:
    return error_embed(
        texts, texts.get(f"casino.errors.{key}", **fields), title=texts.get("casino.errors.title")
    )
