"""Regras dos rewards (como no Bisbo), sem depender do Discord nem do banco.

- Diária: 5 a 500 CP · Semanal: 200 a 1.000 CP · Mensal: 1.000 a 15.000 CP.
- O sorteio usa Beta(1, b): valores perto do mínimo são comuns, altos são raros.
- Reset à meia-noite de Brasília: todo dia, todo domingo, todo dia 1.
- Bônus do nível social: +1% de CP por nível, até +50%.
- XP social fixo por tipo: 10, 40 e 150.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

# Brasília não tem horário de verão desde 2019: UTC−3 fixo (sem depender de tzdata).
BRASILIA = timezone(timedelta(hours=-3), "BRT")

CENT = Decimal("0.01")
LEVEL_BONUS_PERCENT_PER_LEVEL = 1
LEVEL_BONUS_MAX_PERCENT = 50


class RewardKind(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass(frozen=True, slots=True)
class RewardConfig:
    minimum: int
    maximum: int
    beta: int  # quanto maior, mais o sorteio puxa para o mínimo
    xp: int


CONFIG: dict[RewardKind, RewardConfig] = {
    RewardKind.DAILY: RewardConfig(minimum=5, maximum=500, beta=2, xp=10),
    RewardKind.WEEKLY: RewardConfig(minimum=200, maximum=1000, beta=4, xp=40),
    RewardKind.MONTHLY: RewardConfig(minimum=1000, maximum=15000, beta=12, xp=150),
}


def period_start(kind: RewardKind, now: datetime) -> datetime:
    """Início do período atual, no horário de Brasília."""

    local = now.astimezone(BRASILIA)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    if kind is RewardKind.DAILY:
        return midnight
    if kind is RewardKind.WEEKLY:
        # Segunda = 0 ... domingo = 6. Volta até o último domingo.
        return midnight - timedelta(days=(local.weekday() + 1) % 7)
    return midnight.replace(day=1)


def next_period_start(kind: RewardKind, now: datetime) -> datetime:
    start = period_start(kind, now)
    if kind is RewardKind.DAILY:
        return start + timedelta(days=1)
    if kind is RewardKind.WEEKLY:
        return start + timedelta(days=7)
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


def can_claim(kind: RewardKind, last_claim: datetime | None, now: datetime) -> bool:
    return last_claim is None or last_claim < period_start(kind, now)


def roll_amount(kind: RewardKind, rng: random.Random) -> int:
    config = CONFIG[kind]
    skew = rng.betavariate(1, config.beta)
    span = config.maximum - config.minimum
    amount = config.minimum + int(skew * (span + 1))
    return min(amount, config.maximum)


def level_bonus_percent(social_level: int) -> int:
    return min(social_level * LEVEL_BONUS_PERCENT_PER_LEVEL, LEVEL_BONUS_MAX_PERCENT)


def level_bonus(amount: Decimal, social_level: int) -> Decimal:
    bonus = amount * level_bonus_percent(social_level) / 100
    return bonus.quantize(CENT, rounding=ROUND_DOWN)
