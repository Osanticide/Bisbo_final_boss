"""MH4: missão de promoção e histórico."""

import asyncio
import random
from decimal import Decimal as D

import pytest

from bisbo.economy.models import EntryKind
from bisbo.hunting import rules
from bisbo.hunting.hunts import HuntManager, promotion_boss, tier_ceiling
from bisbo.hunting.service import HuntingError, HuntingService
from tests.test_economy_service import FakeRepository as FakeEconomy
from tests.test_hunting import CATALOG, FakeRepository

BOT = 999


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def setup():
    repo, economy = FakeRepository(), FakeEconomy()
    service = HuntingService(CATALOG, repo)
    manager = HuntManager(CATALOG, service, repo, economy, bot_user_id=BOT)
    run(service.create(1, "great_sword"))
    return manager, service, repo, economy


def test_chefes_e_custo():
    assert [promotion_boss(CATALOG, t) for t in (1, 5, 6, 9, 10)] == [
        "congalala", "zoh_shia", "gypceros", "gore_magala", "zoh_shia"
    ]
    assert rules.promotion_cost(1) == rules.crafting_cost(2, 1)
    assert rules.promotion_refund(D(950)) == 475


def test_promocao_exige_nivel_e_cp(setup):
    manager, service, _repo, economy = setup
    economy.set(1, wallet="5000")
    with pytest.raises(HuntingError) as error:
        run(manager.start_promotion(1, "wilds"))
    assert error.value.key == "promotion_level" and error.value.fields["nivel"] == rules.TIER_MIN_LEVEL[2]
    run(service.set_level(1, rules.TIER_MIN_LEVEL[2]))
    economy.set(1, wallet="10")
    with pytest.raises(HuntingError) as error:
        run(manager.start_promotion(1, "wilds"))
    assert error.value.key == "promotion_cp"


def test_vitoria_libera_o_tier_com_xp_e_drops_em_dobro(setup):
    manager, service, repo, economy = setup
    run(service.set_level(1, rules.TIER_MIN_LEVEL[2]))
    economy.set(1, wallet="5000")
    session = run(manager.start_promotion(1, "wilds", random.Random(1)))
    monster = session.combat.monster
    cost = rules.promotion_cost(1)
    assert session.promotion and session.promotion_cost == cost
    assert (monster.key, monster.stars, monster.level) == ("congalala", 3, tier_ceiling(1))
    assert economy.wallet(1) == 5000 - cost and economy.wallet(BOT) == cost
    assert economy.ledger[0].kind == EntryKind.PROMOTION

    restored = type(session).from_state(session.to_state())
    assert restored.promotion_cost == cost

    outcome = run(manager.finish(session, "vitoria", random.Random(2)))
    assert outcome.promoted_to == 2 and outcome.refund == 0
    assert outcome.hunter_xp == 2 * rules.hunter_xp(1, 3, tier_ceiling(1))
    assert sum(outcome.drops.values()) >= 6  # duas rolagens de 3 a 5 drops
    assert repo.regions[1]["wilds"] == 2
    assert repo.history[-1]["promotion"] is True
    with pytest.raises(HuntingError):  # o tier 2 tem outro chefe e pede outro nível
        run(manager.start_promotion(1, "wilds"))


def test_derrota_devolve_metade(setup):
    manager, service, repo, economy = setup
    run(service.set_level(1, rules.TIER_MIN_LEVEL[2]))
    economy.set(1, wallet="5000")
    session = run(manager.start_promotion(1, "wilds", random.Random(3)))
    cost = rules.promotion_cost(1)
    outcome = run(manager.finish(session, "derrota"))
    assert outcome.refund == rules.promotion_refund(cost) and outcome.promoted_to == 0
    assert economy.wallet(1) == 5000 - cost + outcome.refund
    assert economy.ledger[-1].kind == EntryKind.PROMOTION_REFUND
    assert repo.regions.get(1, {}).get("wilds", 1) == 1
    assert outcome.cooldown_until is not None  # o mesmo cooldown da derrota comum


def test_tier_10_espera_os_temperados(setup):
    manager, service, repo, economy = setup
    repo.regions[1] = {"wilds": 10}
    run(service.set_level(1, 99))
    economy.set(1, wallet="99999")
    with pytest.raises(HuntingError) as error:
        run(manager.start_promotion(1, "wilds"))
    assert error.value.key == "promotion_none"


def test_historico_guarda_as_15_ultimas_e_conta_por_arma(setup):
    manager, _service, repo, _economy = setup
    for i in range(18):
        session = run(manager.start(1, "wilds", 1, random.Random(i)))
        run(manager.finish(session, "vitoria" if i % 3 else "derrota", random.Random(i)))
        repo.cooldowns.pop(1, None)  # pula o cooldown da derrota
    assert run(repo.purge_history(rules.HISTORY_KEEP)) == 3
    recent = run(repo.recent_history(1, 15))
    assert len(recent) == 15 and recent[0]["id"] == 18
    weapons = run(repo.weapon_counts(1))
    assert weapons == [{"weapon_type": "great_sword", "victories": 12, "defeats": 6}]
    assert sum(r["victories"] + r["defeats"] for r in run(repo.monster_counts(1))) == 18


def test_telas_de_historico_e_guia(setup):
    import discord

    from bisbo.ui.hunt_info_views import (
        GuideView,
        HistoryView,
        history_monsters,
        history_recent,
        history_weapons,
    )
    from tests.test_hunting import TEXTS

    manager, _service, repo, _economy = setup
    session = run(manager.start(1, "wilds", 1, random.Random(5)))
    run(manager.finish(session, "vitoria", random.Random(5)))
    for row in repo.history:
        row.setdefault("ended_at", __import__("datetime").datetime(2026, 12, 18, tzinfo=__import__("datetime").timezone.utc))
    recent = history_recent(TEXTS, CATALOG, run(repo.recent_history(1, 15)))
    assert "vitória" in recent and "Great Sword" in recent and "★" in recent
    assert "1** vitórias" in history_monsters(TEXTS, CATALOG, run(repo.monster_counts(1)))
    assert "**Great Sword** · **1** vitórias" in history_weapons(TEXTS, CATALOG, run(repo.weapon_counts(1)))
    assert history_weapons(TEXTS, CATALOG, []) == "Ainda nenhuma caçada."
    HistoryView(TEXTS, 1, discord.Color(1), {"recent": recent, "monsters": "x", "weapons": "y"})
    GuideView(TEXTS, 1, discord.Color(1))
    for page in ("combat", "weapons", "status", "progression", "forge", "trials"):
        assert len(TEXTS.get(f"hunt_guide.pages.{page}")) < 3500
