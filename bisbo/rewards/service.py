"""Serviço dos rewards: resgatar e consultar."""

from __future__ import annotations

import logging
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from bisbo.economy.models import Account, Change, EntryKind
from bisbo.economy.repository import EconomyRepository
from bisbo.profiles.leveling import LevelProgress
from bisbo.profiles.service import ProfileService
from bisbo.rewards import rules
from bisbo.rewards.repository import RewardRepository
from bisbo.rewards.rules import RewardKind

log = logging.getLogger(__name__)


class RewardError(Exception):
    """Erro esperado nos rewards. key é o texto em rewards.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


@dataclass(frozen=True, slots=True)
class RewardResult:
    kind: RewardKind
    rolled: Decimal  # valor sorteado
    bonus_percent: int
    bonus: Decimal
    total: Decimal
    wallet_after: Decimal
    xp: int
    social: LevelProgress
    next_at: datetime


@dataclass(frozen=True, slots=True)
class RewardState:
    kind: RewardKind
    available: bool
    next_at: datetime  # quando a próxima fica disponível (se já resgatou)


class RewardService:
    def __init__(
        self,
        rewards: RewardRepository,
        economy: EconomyRepository,
        profiles: ProfileService,
        *,
        rng: random.Random | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._rewards = rewards
        self._economy = economy
        self._profiles = profiles
        self._rng = rng or random.Random()
        self._clock = clock

    async def states(self, user_id: int) -> list[RewardState]:
        now = self._clock()
        claims = await self._rewards.last_claims(user_id)
        return [
            RewardState(
                kind=kind,
                available=rules.can_claim(kind, claims[kind], now),
                next_at=rules.next_period_start(kind, now),
            )
            for kind in RewardKind
        ]

    async def claim(self, user_id: int, kind: RewardKind, *, note: str) -> RewardResult:
        """note: nome da recompensa para o extrato (ex.: "Diária")."""

        now = self._clock()
        next_at = rules.next_period_start(kind, now)

        async with self._economy.lock([user_id]) as (connection, balances):
            claims = await self._rewards.last_claims(user_id, connection)
            if not rules.can_claim(kind, claims[kind], now):
                raise RewardError("already_claimed", kind=kind, proxima=next_at)

            level = await self._rewards.social_level(connection, user_id)
            rolled = Decimal(rules.roll_amount(kind, self._rng))
            bonus = rules.level_bonus(rolled, level)
            total = rolled + bonus

            await self._economy.apply(
                connection,
                [Change(user_id, Account.WALLET, total, EntryKind.REWARD, uuid.uuid4(), note=note)],
            )
            await self._rewards.mark_claimed(connection, user_id, kind, now)
            wallet_after = balances[user_id].wallet + total

        xp = rules.CONFIG[kind].xp
        social = await self._profiles.add_xp(user_id, xp)

        log.info("%s resgatou %s: %s CP.", user_id, kind, total)
        return RewardResult(
            kind=kind,
            rolled=rolled,
            bonus_percent=rules.level_bonus_percent(level),
            bonus=bonus,
            total=total,
            wallet_after=wallet_after,
            xp=xp,
            social=social,
            next_at=next_at,
        )
