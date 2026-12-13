"""Agenda do Jackpot do Bisbo: sorteio toda segunda-feira, 12h de Brasília."""

from datetime import datetime, time, timedelta

from bisbo.rewards.rules import BRASILIA

DRAW_WEEKDAY = 0  # segunda-feira
DRAW_TIME = time(12, 0)


def next_draw_after(moment: datetime) -> datetime:
    """Primeiro sorteio DEPOIS de `moment` (que costuma ser o último sorteio)."""

    local = moment.astimezone(BRASILIA)
    days = (DRAW_WEEKDAY - local.weekday()) % 7
    candidate = datetime.combine(local.date() + timedelta(days=days), DRAW_TIME, BRASILIA)
    if candidate <= local:
        candidate += timedelta(days=7)
    return candidate


def day_start(moment: datetime) -> datetime:
    """Meia-noite de Brasília do dia de `moment` (para a isca)."""

    local = moment.astimezone(BRASILIA)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)
