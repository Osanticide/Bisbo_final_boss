"""Embeds dos rewards (/reward ...).

A cor é aplicada pelo cog (regra: embeds da pessoa usam a cor dela).
"""

from __future__ import annotations

from datetime import datetime

import discord

from bisbo.economy.money import format_money
from bisbo.rewards import rules
from bisbo.rewards.rules import RewardKind
from bisbo.rewards.service import RewardError, RewardResult, RewardState
from bisbo.texts import Texts
from bisbo.ui.embeds import error_embed, footer_text


def reward_name(texts: Texts, kind: RewardKind) -> str:
    return texts.get(f"rewards.names.{kind.value}")


def _when(moment: datetime) -> str:
    return discord.utils.format_dt(moment, "R")


def build_claim_embed(texts: Texts, user: discord.abc.User, result: RewardResult) -> discord.Embed:
    fields = {
        "nome": reward_name(texts, result.kind),
        "sorteado": format_money(result.rolled),
        "bonus": format_money(result.bonus),
        "bonus_pct": result.bonus_percent,
        "total": format_money(result.total),
        "xp": result.xp,
        # Corrige o bug do Bisbo antigo: aqui aparece o saldo real da carteira.
        "carteira": format_money(result.wallet_after),
        "proxima": _when(result.next_at),
    }

    embed = discord.Embed(
        title=texts.get("rewards.claim.title", **fields),
        description=texts.get("rewards.claim.description", **fields),
    )
    embed.set_thumbnail(url=user.display_avatar.url)

    rows = ["rolled", "bonus", "xp", "wallet", "next"]
    if result.bonus <= 0:
        rows.remove("bonus")
    for key in rows:
        embed.add_field(
            name=texts.get(f"rewards.claim.{key}_name", **fields),
            value=texts.get(f"rewards.claim.{key}_value", **fields),
            inline=True,
        )
    return embed


def build_info_embed(texts: Texts, states: list[RewardState], social_level: int) -> discord.Embed:
    lines = []
    for state in states:
        config = rules.CONFIG[state.kind]
        status = (
            texts.get("rewards.info.ready")
            if state.available
            else texts.get("rewards.info.waiting", proxima=_when(state.next_at))
        )
        lines.append(
            texts.get(
                "rewards.info.line",
                nome=reward_name(texts, state.kind),
                minimo=format_money(config.minimum),
                maximo=format_money(config.maximum),
                xp=config.xp,
                estado=status,
            )
        )

    description = texts.get(
        "rewards.info.description", bonus_pct=rules.level_bonus_percent(social_level)
    )
    embed = discord.Embed(
        title=texts.get("rewards.info.title"),
        description="\n".join([description, *lines]),
    )
    embed.set_footer(text=footer_text(texts, texts.get("rewards.info.footer")))
    return embed


def build_reward_error_embed(texts: Texts, error: RewardError) -> discord.Embed:
    kind = error.fields.get("kind")
    next_at = error.fields.get("proxima")
    message = texts.get(
        f"rewards.errors.{error.key}",
        nome=reward_name(texts, kind) if isinstance(kind, RewardKind) else "",
        proxima=_when(next_at) if isinstance(next_at, datetime) else "",
    )
    return error_embed(texts, message, title=texts.get("rewards.errors.title"))
