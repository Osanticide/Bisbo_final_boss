"""Testa as regras e o serviço dos rewards (banco falso em memória)."""

import asyncio
import random
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal as D

import pytest

from bisbo.economy.models import Balance, EntryKind
from bisbo.profiles.leveling import apply_xp
from bisbo.rewards import rules
from bisbo.rewards.rules import BRASILIA, RewardKind
from bisbo.rewards.service import RewardError, RewardService

ALICE = 1


def brt(*args):
    return datetime(*args, tzinfo=BRASILIA)


# --- regras -----------------------------------------------------------------------------


def test_diaria_reseta_a_meia_noite_de_brasilia():
    # 02:30 UTC do dia 10 = 23:30 de Brasília do dia 9.
    now = datetime(2026, 12, 10, 2, 30, tzinfo=UTC)
    assert rules.period_start(RewardKind.DAILY, now) == brt(2026, 12, 9)
    assert rules.next_period_start(RewardKind.DAILY, now) == brt(2026, 12, 10)


def test_semanal_reseta_no_domingo():
    # 13/12/2026 é domingo.
    assert rules.period_start(RewardKind.WEEKLY, brt(2026, 12, 13, 0, 0)) == brt(2026, 12, 13)
    assert rules.period_start(RewardKind.WEEKLY, brt(2026, 12, 19, 23, 59)) == brt(2026, 12, 13)
    assert rules.period_start(RewardKind.WEEKLY, brt(2026, 12, 12, 23, 59)) == brt(2026, 12, 6)
    assert rules.next_period_start(RewardKind.WEEKLY, brt(2026, 12, 15)) == brt(2026, 12, 20)


def test_mensal_reseta_no_dia_1_e_vira_o_ano():
    assert rules.period_start(RewardKind.MONTHLY, brt(2026, 12, 31, 22)) == brt(2026, 12, 1)
    assert rules.next_period_start(RewardKind.MONTHLY, brt(2026, 12, 31, 22)) == brt(2027, 1, 1)


def test_pode_resgatar_uma_vez_por_periodo():
    now = brt(2026, 12, 10, 15)
    assert rules.can_claim(RewardKind.DAILY, None, now)
    assert not rules.can_claim(RewardKind.DAILY, brt(2026, 12, 10, 0, 1), now)
    assert rules.can_claim(RewardKind.DAILY, brt(2026, 12, 9, 23, 59), now)


@pytest.mark.parametrize("kind", list(RewardKind))
def test_sorteio_fica_dentro_da_faixa_e_puxa_para_baixo(kind):
    rng = random.Random(42)
    config = rules.CONFIG[kind]
    values = [rules.roll_amount(kind, rng) for _ in range(5000)]
    assert min(values) >= config.minimum
    assert max(values) <= config.maximum
    middle = (config.minimum + config.maximum) / 2
    assert sum(values) / len(values) < middle


def test_bonus_de_nivel_1_por_cento_ate_50():
    assert rules.level_bonus_percent(1) == 1
    assert rules.level_bonus_percent(20) == 20
    assert rules.level_bonus_percent(80) == 50
    assert rules.level_bonus(D("333"), 10) == D("33.30")


# --- serviço ------------------------------------------------------------------------------


class FakeEconomy:
    def __init__(self, wallet="100"):
        self.wallet = D(wallet)
        self.ledger = []

    @asynccontextmanager
    async def lock(self, user_ids):
        yield None, {ALICE: Balance(self.wallet, D("0"))}

    async def apply(self, connection, changes):
        for change in changes:
            self.wallet += change.amount
            self.ledger.append(change)


class FakeRewards:
    def __init__(self, level=10):
        self.claims = {kind: None for kind in RewardKind}
        self.level = level

    async def last_claims(self, user_id, connection=None):
        return dict(self.claims)

    async def social_level(self, connection, user_id):
        return self.level

    async def mark_claimed(self, connection, user_id, kind, now):
        self.claims[kind] = now


class FakeProfiles:
    def __init__(self):
        self.given = []

    async def add_xp(self, user_id, amount):
        self.given.append(amount)
        return apply_xp(1, 0, amount)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def test_resgata_com_bonus_xp_e_saldo_real():
    economy, repo, profiles = FakeEconomy("100"), FakeRewards(level=10), FakeProfiles()
    clock = Clock(brt(2026, 12, 10, 15))
    service = RewardService(repo, economy, profiles, rng=random.Random(1), clock=clock)

    result = asyncio.run(service.claim(ALICE, RewardKind.DAILY, note="Diária"))

    assert result.bonus_percent == 10
    assert result.total == result.rolled + result.bonus
    assert result.wallet_after == D("100") + result.total == economy.wallet
    assert economy.ledger[0].kind is EntryKind.REWARD
    assert economy.ledger[0].note == "Diária"
    assert profiles.given == [10]
    assert result.next_at == brt(2026, 12, 11)


def test_nao_resgata_duas_vezes_no_mesmo_periodo():
    economy, repo, profiles = FakeEconomy(), FakeRewards(), FakeProfiles()
    clock = Clock(brt(2026, 12, 10, 15))
    service = RewardService(repo, economy, profiles, clock=clock)

    asyncio.run(service.claim(ALICE, RewardKind.WEEKLY, note="Semanal"))
    with pytest.raises(RewardError) as error:
        asyncio.run(service.claim(ALICE, RewardKind.WEEKLY, note="Semanal"))
    assert error.value.key == "already_claimed"
    assert error.value.fields["proxima"] == brt(2026, 12, 13)

    # O semanal não trava o diário.
    asyncio.run(service.claim(ALICE, RewardKind.DAILY, note="Diária"))

    # No domingo, volta a liberar.
    clock.now = brt(2026, 12, 13, 0, 0)
    asyncio.run(service.claim(ALICE, RewardKind.WEEKLY, note="Semanal"))
    states = {state.kind: state.available for state in asyncio.run(service.states(ALICE))}
    assert states == {RewardKind.DAILY: True, RewardKind.WEEKLY: False, RewardKind.MONTHLY: True}
