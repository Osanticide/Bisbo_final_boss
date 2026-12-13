"""Embeds do trabalho (/trabalho ...).

A cor é aplicada pelo cog (regra: embeds da pessoa usam a cor dela).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import discord

from bisbo.economy.money import format_money
from bisbo.jobs.repository import ContractRow, JobProgressRow
from bisbo.jobs.rules import profession_xp_required
from bisbo.jobs.service import JobError, JobListing, JobStatus, WorkResult
from bisbo.texts import Texts
from bisbo.ui.embeds import error_embed, footer_text
from bisbo.ui.formatting import progress_bar


def when(moment: datetime) -> str:
    """Data no Discord: "em 3 horas" (relativo, no fuso de quem lê)."""

    return discord.utils.format_dt(moment, "R")


def date(moment: datetime) -> str:
    return discord.utils.format_dt(moment, "f")


def format_coefficient(value) -> str:
    return f"{value:.2f}".replace(".", ",")


JOBS_PER_PAGE = 6


def list_page_count(total: int) -> int:
    return max(1, -(-total // JOBS_PER_PAGE))


def build_list_embed(
    texts: Texts, listings: list[JobListing], *, page: int = 0
) -> discord.Embed:
    """Uma página da lista: um bloco (campo) por emprego."""

    total_pages = list_page_count(len(listings))
    start = page * JOBS_PER_PAGE

    embed = discord.Embed(
        title=texts.get("jobs.list.title"),
        description=texts.get("jobs.list.description"),
    )

    for listing in listings[start : start + JOBS_PER_PAGE]:
        fields = {
            "emoji": listing.job.emoji,
            "nome": listing.job.name,
            "descricao": listing.job.description,
            "coeficiente": format_coefficient(listing.job.coefficient),
            "nivel": listing.level,
            "salario": format_money(listing.pay),
        }
        name_key = "jobs.list.field_name_current" if listing.is_current else "jobs.list.field_name"
        value = [texts.get("jobs.list.field_value", **fields)]
        if listing.job.description:
            value.insert(0, texts.get("jobs.list.field_description", **fields))
        embed.add_field(
            name=texts.get(name_key, **fields).strip(), value="\n".join(value), inline=False
        )

    footer = (
        texts.get("jobs.list.footer_pages", pagina=page + 1, paginas=total_pages)
        if total_pages > 1
        else texts.get("jobs.list.footer")
    )
    embed.set_footer(text=footer_text(texts, footer))
    return embed


def build_info_embed(texts: Texts) -> discord.Embed:
    embed = discord.Embed(
        title=texts.get("jobs.info.title"),
        description=texts.get("jobs.info.description"),
    )
    embed.set_footer(text=footer_text(texts, texts.get("jobs.info.footer")))
    return embed


def _status_fields(status: JobStatus) -> dict[str, Any]:
    return {"emoji": status.job.emoji, "nome": status.job.name, "nivel": status.level}


def build_join_embed(texts: Texts, status: JobStatus) -> discord.Embed:
    fields = _status_fields(status)
    return discord.Embed(
        title=texts.get("jobs.join.title", **fields),
        description=texts.get("jobs.join.description", **fields),
    )


def build_quit_embed(texts: Texts, status: JobStatus) -> discord.Embed:
    fields = _status_fields(status)
    return discord.Embed(
        title=texts.get("jobs.quit.title", **fields),
        description=texts.get("jobs.quit.description", **fields),
    )


def build_work_embed(texts: Texts, result: WorkResult) -> discord.Embed:
    progress = result.profession
    required = profession_xp_required(progress.level)
    fields: dict[str, Any] = {
        "emoji": result.job.emoji,
        "nome": result.job.name,
        "salario": format_money(result.pay),
        "xp_profissao": result.profession_xp,
        "xp_perfil": result.social_xp,
        "nivel": progress.level,
        "xp": progress.xp,
        "necessario": required,
        "barra": progress_bar(progress.xp, required),
        "proximo": when(result.next_work_at),
    }

    description = [texts.get("jobs.work.description", **fields)]
    if progress.levels_gained > 0:
        description.append(texts.get("jobs.work.level_up", **fields))

    embed = discord.Embed(
        title=texts.get("jobs.work.title", **fields), description="\n".join(description)
    )
    for name, value in (
        ("profession_name", "profession_value"),
        ("social_name", "social_value"),
        ("next_name", "next_value"),
    ):
        embed.add_field(
            name=texts.get(f"jobs.work.{name}", **fields),
            value=texts.get(f"jobs.work.{value}", **fields),
            inline=name != "profession_name",
        )
    return embed


def build_history_embed(
    texts: Texts,
    user: discord.abc.User,
    contract: ContractRow | None,
    progress: JobProgressRow | None,
    job_name: str,
    job_emoji: str,
    *,
    page: int,
    total_pages: int,
) -> discord.Embed:
    title = texts.get("jobs.history.title", nome=user.display_name)
    embed = discord.Embed(title=title)
    embed.set_thumbnail(url=user.display_avatar.url)

    if contract is None or progress is None:
        embed.description = texts.get("jobs.history.empty")
        return embed

    required = profession_xp_required(progress.level)
    fields: dict[str, Any] = {
        "nome": user.display_name,
        "emoji": job_emoji,
        "emprego": job_name,
        "status": "",
        "contratado": date(contract.hired_at),
        "encerrado": date(contract.ended_at) if contract.ended_at else "",
        "trabalhos": contract.works,
        "ganho": format_money(contract.earned),
        "nivel": progress.level,
        "xp": progress.xp,
        "necessario": required,
        "barra": progress_bar(progress.xp, required),
        "pagina": page + 1,
        "paginas": max(1, total_pages),
    }
    status_key = "status_ended" if contract.ended_at else "status_active"
    fields["status"] = texts.get(f"jobs.history.{status_key}", **fields)

    rows = [("job", True), ("status", True), ("hired", True)]
    if contract.ended_at:
        rows.append(("ended", True))
    rows += [("works", False), ("level", False)]

    for key, inline in rows:
        value = fields["status"] if key == "status" else texts.get(f"jobs.history.{key}_value", **fields)
        embed.add_field(
            name=texts.get(f"jobs.history.{key}_name", **fields), value=value, inline=inline
        )

    embed.set_footer(text=footer_text(texts, texts.get("jobs.history.footer", **fields)))
    return embed


def build_job_error_embed(texts: Texts, error: JobError) -> discord.Embed:
    fields = {"emprego": "", "disponivel": ""}
    for key, value in error.fields.items():
        fields[key] = when(value) if isinstance(value, datetime) else value
    return error_embed(
        texts, texts.get(f"jobs.errors.{error.key}", **fields), title=texts.get("jobs.errors.title")
    )
