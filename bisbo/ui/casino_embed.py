"""Embeds do cassino (/cassino ..., /jackpot ..., /admin cassino).

A cor é aplicada pelo cog (regra: embeds da pessoa usam a cor dela).
"""

from __future__ import annotations

from dataclasses import dataclass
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
from bisbo.casino.blackjack import WIN_MULTIPLIER as BLACKJACK_WIN
from bisbo.casino.blackjack import BlackjackHand, Card, hand_value
from bisbo.casino.live import (
    MINES_OPTIONS,
    TICKETS,
    CellState,
    MinesBoard,
    Ticket,
    mines_multiplier,
)
from bisbo.casino.repository import Competitor, RankingRow
from bisbo.casino.tables import ROULETTE, ROULETTE_MASTER, RouletteBet
from bisbo.casino.service import (
    COMPETITORS_PAGE_SIZE,
    RANKING_PAGE_SIZE,
    CloseResult,
    DrawResult,
    HouseView,
    JackpotInfo,
    PlayResult,
)
from bisbo.economy.money import format_money, format_signed
from bisbo.texts import Texts
from bisbo.ui.embeds import error_embed

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
ROULETTE_EMOJI = {
    RouletteBet.RED: "🔴",
    RouletteBet.BLACK: "⚫",
    RouletteBet.GREEN: "🟢",
    RouletteBet.EVEN: "2️⃣",
    RouletteBet.ODD: "1️⃣",
    RouletteBet.NUMBER: "🎯",
}
_TABLE_BLANK = {k: "" for k in (
    "membro", "nome", "quando", "lista", "numero", "cor", "aposta_tipo", "aposta", "premio",
    "participantes", "pista", "caracol", "pote",
)}

# Ordem das páginas do guia. Partes novas do cassino acrescentam aqui.
GUIDE_PAGES = (
    "overview", "jackpot", "coinflip", "slots", "dice", "crash", "crashparty", "mines", "scratch",
    "blackjack", "roulette", "roulettemaster", "race", "pool",
)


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
    elif result.game == "scratch":
        line = scratch_grid(display)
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
    payout = BLACKJACK_WIN if key == "blackjack" else COINFLIP_PAYOUT
    fields = {"canal": channel_mention, "multiplicador": format_multiplier(payout)}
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
    elif key == "mines":
        lines += [
            texts.get(
                "casino.guide.mines_line",
                minas=mines,
                m1=format_multiplier(mines_multiplier(mines, 1)),
                m2=format_multiplier(mines_multiplier(mines, 2)),
                m3=format_multiplier(mines_multiplier(mines, 3)),
            )
            for mines in MINES_OPTIONS
        ]
    elif key == "scratch":
        for ticket in Ticket:
            kind = TICKETS[ticket]
            lines.append("")
            lines.append(
                texts.get(
                    "casino.guide.scratch_ticket",
                    bilhete=texts.get(f"casino.tickets.{ticket.value}"),
                    preco=format_money(kind.price),
                )
            )
            lines += [
                texts.get(
                    "casino.guide.scratch_line",
                    simbolo=prize.symbol,
                    premio=format_money(kind.price * prize.multiplier),
                )
                for prize in kind.prizes
            ]
    elif key in ("roulette", "roulettemaster"):
        kind = ROULETTE if key == "roulette" else ROULETTE_MASTER
        lines += [
            texts.get(
                "casino.guide.roulette_line",
                aposta_tipo=f"{ROULETTE_EMOJI[bet]} "
                + texts.get(f"casino.roulette.bet_{bet.value}", **_TABLE_BLANK),
                multiplicador=format_multiplier(kind.payouts[bet]),
            )
            for bet in RouletteBet
        ]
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
    tide = view.tide
    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "lucro_24h": format_signed(view.profit_24h),
        "fator": f"{view.heat:.2f}".replace(".", ","),
        "jogos": "",
        "jogo": "",
        "restantes": "",
        "ate": relative(tide.last_play_at) if tide else "",
        "lucro_total": format_signed(view.totals.profit),
        "apostado": format_money(view.totals.bet),
        "jogadas": view.totals.plays,
        "fase": "",
        "jogadas_fase": tide.phase_plays if tide else 0,
        "lucro_sessao": format_signed(tide.session_profit) if tide else "",
        "pico": format_signed(tide.peak_profit) if tide else "",
        "sessoes": tide.sessions_today if tide else 0,
    }
    if tide is not None:
        fields["fase"] = texts.get(f"casino.admin.phase_{tide.phase.value}", **fields)

    embed = discord.Embed(title=texts.get("casino.admin.title", **fields))
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(
        name=texts.get("casino.admin.heat_name", **fields),
        value=texts.get("casino.admin.heat_value", **fields),
        inline=False,
    )
    embed.add_field(
        name=texts.get("casino.admin.tide_name", **fields),
        value=texts.get(
            "casino.admin.tide_value" if view.tide_active else "casino.admin.tide_none", **fields
        ),
        inline=False,
    )
    streak_lines = [
        texts.get(
            "casino.admin.streak_line",
            **{**fields, "jogo": game_name(texts, game), "restantes": count},
        )
        for game, count in view.streaks.items()
    ]
    embed.add_field(
        name=texts.get("casino.admin.streak_name", **fields),
        value="\n".join(streak_lines) or texts.get("casino.admin.streak_none", **fields),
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


# --- 7B: Crash, Crash Party, Mines, Scratch -----------------------------------------------------


def scratch_grid(cells: tuple[str, ...]) -> str:
    rows = [" ".join(cells[i : i + 3]) for i in range(0, len(cells), 3)]
    return "## " + "\n## ".join(rows)


def _footer(texts: Texts, section: str, jackpot_share: Decimal, **fields: Any) -> str:
    key = f"casino.{section}.footer_loss" if jackpot_share > 0 else f"casino.{section}.footer"
    return texts.get(key, parte_jackpot=format_money(jackpot_share), **fields)


def build_crash_embed(
    texts: Texts,
    member: discord.abc.User,
    *,
    bet: Decimal,
    multiplier: Decimal,
    point: Decimal,
    result: CloseResult | None = None,
    finished: bool = False,
) -> discord.Embed:
    """Crash solo: em voo (result None, finished False), sacou ou explodiu."""

    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "aposta": format_money(bet),
        "multiplicador": format_multiplier(multiplier),
        "explosao": format_multiplier(point),
        "premio": format_money((bet * multiplier).quantize(Decimal("0.01"))),
        "carteira": format_money(result.wallet_after) if result else "",
        "parte_jackpot": "",
    }
    if not finished:
        description = texts.get("casino.crash.flying", **fields)
    elif result is not None and result.payout > 0:
        fields["premio"] = format_money(result.payout)
        description = texts.get("casino.crash.cashed", **fields)
    else:
        description = texts.get("casino.crash.exploded", **fields)

    embed = discord.Embed(title=texts.get("casino.crash.title", **fields), description=description)
    embed.set_thumbnail(url=member.display_avatar.url)
    if result is not None:
        embed.add_field(
            name=texts.get("casino.play.wallet_name", **_play_fields(fields)),
            value=format_money(result.wallet_after),
        )
        embed.set_footer(text=_footer(texts, "crash", result.jackpot_share, **_crash_extra(fields)))
    else:
        embed.set_footer(text=texts.get("casino.crash.footer", **fields))
    return embed


def _crash_extra(fields: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in fields.items() if k != "parte_jackpot"}


def _play_fields(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "membro": fields.get("membro", ""), "nome": fields.get("nome", ""), "jogo": "",
        "aposta": fields.get("aposta", ""), "premio": "", "carteira": "", "parte_jackpot": "",
        "lado": "", "escolha": "", "rolos": "", "dado1": "", "dado2": "", "soma": "",
        "aposta_tipo": "",
    }


@dataclass
class PartyPlayer:
    """Participante do Crash Party (o estado fica na view)."""

    member: discord.abc.User
    bet: Decimal
    cashed_at: Decimal | None = None
    payout: Decimal | None = None
    lost: bool = False


def _party_fields(texts: Texts, opener: discord.abc.User, **extra: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "membro": opener.mention,
        "nome": opener.display_name,
        "quando": "",
        "lista": "",
        "multiplicador": "",
        "explosao": "",
        "aposta": "",
        "premio": "",
        "participantes": 0,
    }
    fields.update(extra)
    return fields


def _party_line(texts: Texts, player: PartyPlayer) -> str:
    fields = {
        "membro": player.member.mention,
        "nome": player.member.display_name,
        "aposta": format_money(player.bet),
        "multiplicador": format_multiplier(player.cashed_at) if player.cashed_at else "",
        "premio": format_money(player.payout) if player.payout is not None else "",
    }
    if player.cashed_at is not None:
        key = "player_cashed"
    elif player.lost:
        key = "player_lost"
    else:
        key = "player_flying"
    return texts.get(f"casino.party.{key}", **{**_party_fields(texts, player.member), **fields})


def build_party_lobby_embed(
    texts: Texts, opener: discord.abc.User, players: list[PartyPlayer], closes_at: datetime
) -> discord.Embed:
    lines = "\n".join(_party_line(texts, p) for p in players) or texts.get(
        "casino.party.lobby_empty", **_party_fields(texts, opener)
    )
    fields = _party_fields(
        texts, opener, quando=relative(closes_at), lista=lines, participantes=len(players)
    )
    embed = discord.Embed(
        title=texts.get("casino.party.title", **fields),
        description=texts.get("casino.party.lobby", **fields),
    )
    embed.set_footer(text=texts.get("casino.party.footer", **fields))
    return embed


def build_party_flight_embed(
    texts: Texts,
    opener: discord.abc.User,
    players: list[PartyPlayer],
    *,
    multiplier: Decimal,
    point: Decimal,
    exploded: bool,
) -> discord.Embed:
    lines = "\n".join(_party_line(texts, p) for p in players)
    fields = _party_fields(
        texts,
        opener,
        lista=lines,
        multiplicador=format_multiplier(multiplier),
        explosao=format_multiplier(point),
        participantes=len(players),
    )
    key = "casino.party.exploded" if exploded else "casino.party.flying"
    embed = discord.Embed(
        title=texts.get("casino.party.title", **fields), description=texts.get(key, **fields)
    )
    embed.set_footer(text=texts.get("casino.party.footer", **fields))
    return embed


def build_party_cancelled_embed(texts: Texts, opener: discord.abc.User) -> discord.Embed:
    fields = _party_fields(texts, opener)
    return discord.Embed(
        title=texts.get("casino.party.title", **fields),
        description=texts.get("casino.party.cancelled", **fields),
    )


def build_mines_embed(
    texts: Texts,
    member: discord.abc.User,
    board: MinesBoard,
    *,
    bet: Decimal,
    result: CloseResult | None = None,
    abandoned: bool = False,
) -> discord.Embed:
    multiplier = board.multiplier
    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "minas": board.mines,
        "encontrados": board.found,
        "aposta": format_money(bet),
        "premio": format_money((bet * multiplier).quantize(Decimal("0.01"))),
        "multiplicador": format_multiplier(multiplier),
        "proximo": format_money((bet * board.next_multiplier).quantize(Decimal("0.01"))),
        "carteira": format_money(result.wallet_after) if result else "",
        "parte_jackpot": "",
    }

    if result is None:
        key = "start" if board.found == 0 else "playing"
    elif abandoned:
        key = "abandoned"
    elif result.payout <= 0:
        key = "exploded"
    elif board.safe_left == 0:
        key = "cleared"
    else:
        key = "cashed"
    if result is not None and result.payout > 0:
        fields["premio"] = format_money(result.payout)

    embed = discord.Embed(
        title=texts.get("casino.mines.title", **fields),
        description=texts.get(f"casino.mines.{key}", **fields),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    if result is not None:
        embed.add_field(
            name=texts.get("casino.play.wallet_name", **_play_fields(fields)),
            value=format_money(result.wallet_after),
        )
        extra = {k: v for k, v in fields.items() if k != "parte_jackpot"}
        embed.set_footer(text=_footer(texts, "mines", result.jackpot_share, **extra))
    else:
        embed.set_footer(text=texts.get("casino.mines.footer", **fields))
    return embed


MINES_EMOJI = {
    CellState.DIAMOND: "💎",
    CellState.MINE: "💥",
    CellState.MINE_SHOWN: "💣",
}


def build_scratch_embed(
    texts: Texts, member: discord.abc.User, ticket: Ticket
) -> discord.Embed:
    fields = {
        "membro": member.mention,
        "nome": member.display_name,
        "bilhete": texts.get(f"casino.tickets.{ticket.value}"),
        "aposta": format_money(TICKETS[ticket].price),
    }
    embed = discord.Embed(
        title=texts.get("casino.scratch.title", **fields),
        description=texts.get("casino.scratch.scratching", **fields),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


# --- 7C: Blackjack -------------------------------------------------------------------------------

HIDDEN_CARD = "🂠"


def _cards(cards: list[Card]) -> str:
    return "  ".join(f"`{card}`" for card in cards)


def _value(cards: list[Card]) -> str:
    total, soft = hand_value(cards)
    if soft and total < 21:
        return f"{total - 10}/{total}"
    return str(total)


def build_blackjack_embed(
    texts: Texts,
    member: discord.abc.User,
    hand: BlackjackHand,
    *,
    bet: Decimal,
    can_double: bool,
    result: CloseResult | None = None,
    abandoned: bool = False,
) -> discord.Embed:
    base: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "aposta": format_money(bet),
        "premio": format_money(result.payout) if result else "",
        "carteira": format_money(result.wallet_after) if result else "",
        "parte_jackpot": format_money(result.jackpot_share) if result else "",
        "cartas": "",
        "valor": "",
    }

    show_dealer = hand.finished or abandoned
    if show_dealer:
        dealer_cards, dealer_value = _cards(hand.dealer), _value(hand.dealer)
    else:
        dealer_cards = f"{_cards(hand.dealer[:1])}  {HIDDEN_CARD}"
        dealer_value = _value(hand.dealer[:1])
    lines = [
        texts.get("casino.blackjack.dealer_line", **{**base, "cartas": dealer_cards, "valor": dealer_value}),
        texts.get(
            "casino.blackjack.player_line",
            **{**base, "cartas": _cards(hand.player), "valor": _value(hand.player)},
        ),
        "",
    ]

    if abandoned:
        lines.append(texts.get("casino.blackjack.abandoned", **base))
    elif hand.result is not None:
        lines.append(texts.get(f"casino.blackjack.{hand.result.value}", **base))
    else:
        key = "playing" if can_double else "playing_no_double"
        lines.append(texts.get(f"casino.blackjack.{key}", **base))

    embed = discord.Embed(
        title=texts.get("casino.blackjack.title", **base), description="\n".join(lines)
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    if result is not None:
        embed.add_field(
            name=texts.get("casino.play.bet_name", **_play_fields(base)), value=format_money(bet)
        )
        embed.add_field(
            name=texts.get("casino.play.wallet_name", **_play_fields(base)),
            value=format_money(result.wallet_after),
        )
        key = "footer_loss" if result.jackpot_share > 0 else "footer"
        embed.set_footer(text=texts.get(f"casino.blackjack.{key}", **base))
    else:
        embed.set_footer(text=texts.get("casino.blackjack.footer", **base))
    return embed
