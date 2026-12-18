"""Embeds do perfil: /perfil ver e aviso de nível novo."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord

from bisbo.catalog import Title
from bisbo.economy.money import format_money
from bisbo.jobs.rules import profession_xp_required
from bisbo.profiles.leveling import LevelProgress, xp_required
from bisbo.profiles.models import Profile
from bisbo.texts import Texts
from bisbo.ui.embeds import COLOR_DEFAULT, COLOR_LEVEL_UP, footer_text
from bisbo.ui.formatting import progress_bar

if TYPE_CHECKING:
    from bisbo.jobs.service import JobStatus


# --- /perfil ver -------------------------------------------------------------


def build_profile_embed(
    texts: Texts,
    member: discord.abc.User,
    profile: Profile,
    title: Title | None = None,
    job: JobStatus | None = None,
    badges: str = "",
) -> discord.Embed:
    """badges: os emojis das insígnias das Hunter Trials ("" = não mostra o campo)."""

    required = xp_required(profile.level)
    job_required = profession_xp_required(job.level) if job else 0
    fields: dict[str, Any] = {
        "membro": member.mention,
        "nome": member.display_name,
        "nivel": profile.level,
        "xp": profile.xp,
        "necessario": required,
        "faltam": max(0, required - profile.xp),
        "barra": progress_bar(profile.xp, required),
        "carteira": format_money(profile.wallet),
        "banco": format_money(profile.bank),
        "patrimonio": format_money(profile.wallet + profile.bank),
        "titulo": title.name if title else "",
        "emprego": job.job.name if job else "",
        "emprego_emoji": job.job.emoji if job else "",
        "emprego_nivel": job.level if job else 0,
        "emprego_xp": job.xp if job else 0,
        "emprego_necessario": job_required,
        "emprego_faltam": max(0, job_required - job.xp) if job else 0,
        "emprego_barra": progress_bar(job.xp, job_required) if job else "",
    }

    title_key = "profile.view.title_with_title" if title else "profile.view.title"
    color = discord.Color(profile.color) if profile.color is not None else COLOR_DEFAULT
    embed = discord.Embed(title=texts.get(title_key, **fields), color=color)

    if profile.bio:
        # A bio aceita formatação do Discord, quebras de linha e links,
        # então é mostrada exatamente como a pessoa escreveu.
        embed.description = profile.bio

    embed.set_thumbnail(url=member.display_avatar.url)

    embed.add_field(
        name=texts.get("profile.view.identity_name", **fields),
        value=texts.get("profile.view.identity_value", **fields),
        inline=False,
    )
    embed.add_field(
        name=texts.get("profile.view.xp_name", **fields),
        value=texts.get("profile.view.xp_value", **fields),
        inline=False,
    )
    if badges:
        embed.add_field(name=texts.get("profile.view.badges_name"), value=badges, inline=False)
    embed.add_field(
        name=texts.get("profile.view.economy_name", **fields),
        value=texts.get("profile.view.economy_value", **fields),
        inline=False,
    )
    embed.add_field(
        name=texts.get("profile.view.profession_name", **fields),
        value=texts.get(
            "profile.view.profession_value" if job else "profile.view.profession_none",
            **fields,
        ),
        inline=False,
    )

    embed.set_footer(text=footer_text(texts, texts.get("profile.view.footer")))
    return embed


# --- aviso de nível novo -------------------------------------------------------


def level_up_fields(member: discord.abc.User, progress: LevelProgress) -> dict[str, Any]:
    return {
        "membro": member.mention,
        "nome": member.display_name,
        "nivel": progress.level,
        "niveis": progress.levels_gained,
        "faltam": max(0, xp_required(progress.level) - progress.xp),
        "proximo": progress.level + 1,
    }


def build_level_up_embed(
    texts: Texts,
    member: discord.abc.User,
    progress: LevelProgress,
    new_titles: list[Title] | None = None,
) -> discord.Embed:
    fields = level_up_fields(member, progress)

    description_key = (
        "profile.level_up.description_single"
        if progress.levels_gained == 1
        else "profile.level_up.description_multiple"
    )

    lines = [
        texts.get(description_key, **fields),
        texts.get("profile.level_up.next_level", **fields),
    ]
    if new_titles:
        names = ", ".join(title.name for title in new_titles)
        lines.append(texts.get("profile.level_up.new_titles", titulos=names))

    embed = discord.Embed(
        title=texts.get("profile.level_up.title", **fields),
        description="\n".join(lines),
        color=COLOR_LEVEL_UP,
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=footer_text(texts, texts.get("profile.level_up.footer")))
    return embed
