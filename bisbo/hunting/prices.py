"""Oferta e demanda (MH3.5b) e histórico de preços (MH3.5c).

Cada item tem um fator (sem registro = 1,00) que multiplica o preço base. Uma vez por dia,
à 0h de Brasília, run_daily recalcula os fatores pelos últimos 7 dias de movimentações
(rules.next_factor) e guarda o fator do dia no histórico, que alimenta o gráfico.
As movimentações são gravadas por quem compra e vende (camp.py e market.py).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from bisbo.hunting import rules
from bisbo.rewards.rules import BRASILIA

if TYPE_CHECKING:
    from bisbo.hunting.repository import HuntingRepository

log = logging.getLogger(__name__)

ItemKey = tuple[str, str, int]  # (kind, item_key, rank)


@dataclass(frozen=True, slots=True)
class PriceHistory:
    """O que o gráfico desenha: o preço do mercado por dia e o volume negociado."""

    days: tuple[date, ...]  # os 30 dias, do mais antigo a hoje
    prices: tuple[Decimal, ...]  # preço de anúncio no mercado em cada dia
    volume: tuple[int, ...]  # unidades negociadas no mercado em cada dia
    today: Decimal

    @property
    def traded(self) -> int:
        return sum(self.volume)

    @property
    def has_trades(self) -> bool:
        return self.traded > 0


def demand_and_supply(rows) -> dict[ItemKey, tuple[int, int]]:
    """Soma demanda e oferta por item, com cada caçador contando no máximo PRICE_USER_CAP."""

    out: dict[ItemKey, list[int]] = {}
    for row in rows:
        key = (row["kind"], row["item_key"], row["rank"])
        counted = max(0, min(rules.PRICE_USER_CAP, row["quantity"]))
        out.setdefault(key, [0, 0])[0 if row["side"] == "demand" else 1] += counted
    return {key: (d, s) for key, (d, s) in out.items()}


class PriceService:
    def __init__(self, repository: HuntingRepository, *, clock: Callable[[], datetime] | None = None):
        self._repository = repository
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def today(self) -> date:
        return self._clock().astimezone(BRASILIA).date()

    async def run_daily(self) -> bool:
        """Recalcula os fatores uma vez por dia (chamado de minuto em minuto). True se rodou agora."""

        day = self.today()
        if await self._repository.price_run_done(day):
            return False
        now = self._clock()
        totals = demand_and_supply(
            await self._repository.price_moves_since(now - timedelta(days=rules.PRICE_WINDOW_DAYS))
        )
        old = await self._repository.price_factors()
        factors: dict[ItemKey, Decimal] = {}
        for key in set(old) | set(totals):
            demand, supply = totals.get(key, (0, 0))
            factors[key] = rules.next_factor(Decimal(old.get(key, 1)), demand, supply)
        await self._repository.save_price_run(
            day, factors, purge_before=now - timedelta(days=rules.PRICE_HISTORY_DAYS + 1)
        )
        log.info("Preços do dia %s recalculados: %d itens.", day, len(factors))
        return True

    async def history(self, kind: str, item_key: str, rank: int, base_market: Decimal) -> PriceHistory:
        """Os últimos 30 dias do preço de anúncio (base_market = 2× o preço base do bot)."""

        today = self.today()
        start = today - timedelta(days=rules.PRICE_HISTORY_DAYS - 1)
        days = tuple(start + timedelta(days=i) for i in range(rules.PRICE_HISTORY_DAYS))
        by_day = {r["day"]: Decimal(r["factor"]) for r in await self._repository.price_history(kind, item_key, rank, start)}
        current = Decimal((await self._repository.price_factors()).get((kind, item_key, rank), 1))
        # Dia sem registro usa o último conhecido; antes do primeiro, 1,00.
        factors, last = [], Decimal(1)
        for day in days:
            last = by_day.get(day, last)
            factors.append(last)
        factors[-1] = current
        since = datetime.combine(start, datetime.min.time(), BRASILIA)
        volume_by_day = {r["day"]: r["quantity"] for r in await self._repository.market_volume(kind, item_key, rank, since)}
        return PriceHistory(
            days=days,
            prices=tuple(rules.priced(base_market, f) for f in factors),
            volume=tuple(volume_by_day.get(day, 0) for day in days),
            today=rules.priced(base_market, current),
        )
