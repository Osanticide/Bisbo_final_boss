"""MH5: investigações."""

import asyncio
import random

import pytest

from bisbo.economy.models import EntryKind
from bisbo.hunting import rules
from bisbo.hunting.hunts import HuntManager, monsters_of_tier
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


def _win(manager, repo, monster, tier=1, seed=0):
    """Vence uma caçada comum até sair o monstro pedido."""

    for i in range(seed, seed + 500):
        session = run(manager.start(1, "wilds", tier, random.Random(i)))
        if session.monster_key == monster:
            return run(manager.finish(session, "vitoria", random.Random(i)))
        run(manager.discard(1))
    raise AssertionError(monster)


def test_preco_por_tier():
    assert [int(rules.investigation_cost(t)) for t in (1, 5, 10)] == [170, 250, 370]


def test_duas_vitorias_liberam_e_a_segunda_avisa(setup):
    manager, _service, repo, _economy = setup
    monster = monsters_of_tier(CATALOG, 1)[0]
    first = _win(manager, repo, monster)
    assert not first.investigation_unlocked
    (inv,) = [i for i in run(manager.investigations(1)) if i.monster_key == monster]
    assert inv.victories == 1 and not inv.unlocked
    second = _win(manager, repo, monster, seed=600)
    assert second.investigation_unlocked
    third = _win(manager, repo, monster, seed=1200)
    assert not third.investigation_unlocked  # o aviso sai uma vez só
    (inv,) = [i for i in run(manager.investigations(1, "wilds")) if i.monster_key == monster]
    assert inv.unlocked and inv.victories == 3


def test_vitorias_antigas_contam_e_zoh_shia_nunca(setup):
    manager, _service, repo, _economy = setup
    monster = monsters_of_tier(CATALOG, 2)[0]
    repo.counts[(1, "wilds", monster, 2)] = (2, 0)
    repo.counts[(1, "wilds", "zoh_shia", 5)] = (4, 0)
    found = {(i.monster_key, i.tier): i.unlocked for i in run(manager.investigations(1))}
    assert found == {(monster, 2): True}


def test_investigar_cobra_e_traz_o_monstro_escolhido(setup):
    manager, _service, repo, economy = setup
    monster = monsters_of_tier(CATALOG, 1)[1]
    with pytest.raises(HuntingError) as error:
        run(manager.start_investigation(1, "wilds", monster, 1))
    assert error.value.key == "investigation_locked"
    repo.counts[(1, "wilds", monster, 1)] = (2, 0)
    economy.set(1, wallet="100")
    with pytest.raises(HuntingError) as error:
        run(manager.start_investigation(1, "wilds", monster, 1))
    assert error.value.key == "investigation_cp"

    economy.set(1, wallet="1000")
    session = run(manager.start_investigation(1, "wilds", monster, 1, random.Random(4)))
    cost = rules.investigation_cost(1)
    assert session.monster_key == monster and session.investigation_cost == cost and not session.promotion
    assert session.map_key in CATALOG.monsters[monster].maps
    assert economy.wallet(1) == 1000 - cost and economy.wallet(BOT) == cost
    assert economy.ledger[0].kind == EntryKind.INVESTIGATION
    assert type(session).from_state(session.to_state()).investigation

    outcome = run(manager.finish(session, "derrota"))
    assert outcome.refund == 0 and outcome.cooldown_until is not None  # a derrota não devolve
    assert economy.wallet(1) == 1000 - cost
    with pytest.raises(HuntingError) as error:  # cooldown normal
        run(manager.start_investigation(1, "wilds", monster, 1))
    assert error.value.key == "cooldown"


def test_vitoria_na_investigacao_rende_como_caçada_comum(setup):
    manager, _service, repo, economy = setup
    monster = monsters_of_tier(CATALOG, 1)[0]
    repo.counts[(1, "wilds", monster, 1)] = (2, 0)
    economy.set(1, wallet="1000")
    session = run(manager.start_investigation(1, "wilds", monster, 1, random.Random(7)))
    m = session.combat.monster
    outcome = run(manager.finish(session, "vitoria", random.Random(7)))
    assert outcome.hunter_xp == rules.hunter_xp(1, m.stars, m.level)
    assert 3 <= sum(outcome.drops.values()) <= 5
    assert repo.counts[(1, "wilds", monster, 1)][0] == 3


def test_tela_da_lista_e_linha_do_resumo(setup):
    import discord

    from bisbo.hunting.hunts import Investigation
    from bisbo.ui.hunt_info_views import InvestigationsView, investigations_body
    from tests.test_hunting import TEXTS

    a, b = monsters_of_tier(CATALOG, 1)[:2]
    items = [Investigation("wilds", 1, a, 3), Investigation("wilds", 1, b, 1)]
    body = investigations_body(TEXTS, CATALOG, items)
    name_a, name_b = CATALOG.monsters[a].name, CATALOG.monsters[b].name
    assert "170 CP" in body and "liberada (3 vitórias)" in body and "1/2 vitórias" in body
    assert body.index(name_a) < body.index(name_b)
    assert investigations_body(TEXTS, CATALOG, []).startswith("Nenhuma investigação")
    InvestigationsView(TEXTS, 1, discord.Color(1), body)
    assert "Investigação liberada" in TEXTS.get(
        "hunt.investigation.unlocked_now", icone="", monstro=name_a, tier="Tier 1"
    )


def test_resumo_mostra_a_investigacao_liberada(setup):
    import dataclasses

    from bisbo.ui import hunt_text as tx
    from tests.test_hunting import TEXTS

    manager, _service, _repo, _economy = setup
    session = run(manager.start(1, "wilds", 1, random.Random(1)))
    outcome = run(manager.finish(session, "vitoria", random.Random(1)))
    assert "Investigação liberada" not in tx.summary_blocks(TEXTS, CATALOG, session, outcome, 0)[0]
    outcome = dataclasses.replace(outcome, investigation_unlocked=True)
    block = tx.summary_blocks(TEXTS, CATALOG, session, outcome, 0)[0]
    assert f"Investigação liberada:** {session.combat.monster.name}" in block
