"""Regras do trabalho (como no Bisbo), sem depender do Discord nem do banco.

Salário por trabalho = 1200 × coeficiente × 1,15^(nível − 1) × 1,25^⌊(nível − 1) / 5⌋
XP de profissão      = 20% do salário; o nível pede 1000 × nível (igual em todo emprego)
XP social            = porcentagem que sobe com o nível do emprego (3% no nível 1,
                       15% no nível 10, e continua), aplicada sobre o SALÁRIO BASE
                       do emprego (o do nível 1) — assim cresce sem explodir.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal

CENT = Decimal("0.01")

BASE_PAY = Decimal("1200")
LEVEL_MULTIPLIER = Decimal("1.15")
MILESTONE_MULTIPLIER = Decimal("1.25")
MILESTONE_EVERY = 5

PROFESSION_XP_RATE = Decimal("0.20")
PROFESSION_XP_PER_LEVEL = 1000

SOCIAL_XP_START_PERCENT = Decimal("3")  # nível 1
SOCIAL_XP_LEVEL10_PERCENT = Decimal("15")  # nível 10 (sobe no mesmo ritmo depois)

WORK_COOLDOWN = timedelta(hours=4)
MINIMUM_CONTRACT = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class ProfessionProgress:
    level: int
    xp: int
    levels_gained: int


def work_pay(coefficient: Decimal, level: int) -> Decimal:
    """Quanto um trabalho paga nesse emprego e nível."""

    if level < 1:
        raise ValueError("O nível mínimo é 1.")

    pay = (
        BASE_PAY
        * coefficient
        * LEVEL_MULTIPLIER ** (level - 1)
        * MILESTONE_MULTIPLIER ** ((level - 1) // MILESTONE_EVERY)
    )
    return pay.quantize(CENT, rounding=ROUND_DOWN)


def base_pay(coefficient: Decimal) -> Decimal:
    """Salário do nível 1 do emprego."""

    return work_pay(coefficient, 1)


def profession_xp_for(pay: Decimal) -> int:
    return int((pay * PROFESSION_XP_RATE).to_integral_value(rounding=ROUND_DOWN))


def profession_xp_required(level: int) -> int:
    if level < 1:
        raise ValueError("O nível mínimo é 1.")
    return PROFESSION_XP_PER_LEVEL * level


def apply_profession_xp(level: int, xp: int, gained: int) -> ProfessionProgress:
    if gained < 0:
        raise ValueError("O XP ganho não pode ser negativo.")

    xp += gained
    levels_gained = 0
    while xp >= profession_xp_required(level):
        xp -= profession_xp_required(level)
        level += 1
        levels_gained += 1

    return ProfessionProgress(level=level, xp=xp, levels_gained=levels_gained)


def social_xp_percent(level: int) -> Decimal:
    """3% no nível 1, 15% no nível 10; +1,333...% por nível."""

    per_level = (SOCIAL_XP_LEVEL10_PERCENT - SOCIAL_XP_START_PERCENT) / 9
    return SOCIAL_XP_START_PERCENT + per_level * (level - 1)


def social_xp_for(coefficient: Decimal, level: int) -> int:
    """XP social de um trabalho: % do nível aplicada ao salário base do emprego."""

    xp = base_pay(coefficient) * social_xp_percent(level) / 100
    return int(xp.to_integral_value(rounding=ROUND_DOWN))


def next_work_at(last_work_at: datetime | None) -> datetime | None:
    """Quando a pessoa pode trabalhar de novo (None = já pode)."""

    return None if last_work_at is None else last_work_at + WORK_COOLDOWN


def can_work(last_work_at: datetime | None, now: datetime) -> bool:
    available = next_work_at(last_work_at)
    return available is None or now >= available


def can_quit_at(hired_at: datetime) -> datetime:
    return hired_at + MINIMUM_CONTRACT
