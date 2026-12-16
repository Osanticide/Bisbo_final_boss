"""Caçadas (MH2b): sorteio, sessão, turnos e o texto da tela."""

from __future__ import annotations

import asyncio
import random

import pytest

from bisbo.hunting import hunts, rules
from bisbo.hunting.hunts import HuntManager
from bisbo.hunting.service import HuntingError, HuntingService
from bisbo.ui import hunt_text as tx
from tests.test_hunting import CATALOG, TEXTS, FakeRepository


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


@pytest.fixture
def manager():
    service = HuntingService(CATALOG, FakeRepository())
    run(service.create(1, "charge_blade"))
    return HuntManager(CATALOG, service)


def test_monstros_por_tier():
    assert hunts.monsters_of_tier(CATALOG, 1) == ["chatacabra", "congalala", "lala_barina", "quematrice"]
    for tier in range(1, 11):
        assert hunts.monsters_of_tier(CATALOG, tier), tier
    assert "zoh_shia" not in sum((hunts.monsters_of_tier(CATALOG, t) for t in range(1, 11)), [])


def test_mapa_e_do_monstro():
    rng = random.Random(1)
    for _ in range(50):
        monster, map_key = hunts.pick_monster(CATALOG, 3, rng)
        assert map_key in CATALOG.monsters[monster].maps


def test_nivel_do_monstro():
    rng = random.Random(2)
    assert {hunts.monster_level(9, 1, rng) for _ in range(200)} == set(range(1, 6))  # teto do tier 1
    assert {hunts.monster_level(7, 2, rng) for _ in range(200)} == {6, 7}  # até o nível do caçador
    with pytest.raises(HuntingError):
        hunts.monster_level(5, 2, rng)


def test_estrelas_e_alivio():
    rng = random.Random(3)
    assert {hunts.stars_for(10, [], rng) for _ in range(200)} == {3, 4, 5}
    assert hunts.stars_for(10, [4, 5, 4], rng) == 3
    assert hunts.stars_for(1, [], rng) == 1


def test_comeca_e_luta(manager):
    session = run(manager.start(1, "wilds", 1, random.Random(4)))
    assert session.combat.monster.key in hunts.monsters_of_tier(CATALOG, 1)
    with pytest.raises(HuntingError) as err:
        run(manager.start(1, "wilds", 1))
    assert err.value.key == "hunt_active"
    rng = random.Random(5)
    while not session.finished:
        manager.act(session, "ataque:corte_rapido", rng)
    assert len(session.log) == hunts.LOG_TURNS


def test_tier_bloqueado_e_liberado(manager):
    with pytest.raises(HuntingError) as err:
        run(manager.start(1, "wilds", 3))
    assert err.value.key == "tier_locked"
    run(manager.service.set_level(1, 12))
    run(manager.service.set_tier(1, "wilds", 3))
    session = run(manager.start(1, "wilds", 3, random.Random(6)))
    assert session.tier == 3


def test_tempo_esgotado_e_pausa_automatica(manager):
    session = run(manager.start(1, "wilds", 1, random.Random(7)))
    rng = random.Random(8)
    for _ in range(hunts.AUTO_PAUSE_AFTER):
        if session.finished:
            break
        manager.act(session, "", rng, timeout=True)
    assert session.finished or manager.should_auto_pause(session)


def test_fraqueza_aparece_depois_de_acertar(manager):
    session = run(manager.start(1, "wilds", 1, random.Random(9)))
    m = session.combat.monster
    m.weak = ["trovão"]
    assert "fraco" not in tx.monster_block(TEXTS, session)
    session.combat.hunter.attribute = "trovão"
    rng = random.Random(10)
    for _ in range(30):
        if session.finished or session.known_weak:
            break
        manager.act(session, "ataque:corte_elemental", rng)
    assert "trovão" in session.known_weak
    if not session.finished:
        assert "fraco a trovão" in tx.monster_block(TEXTS, session)
    assert "trovão" in manager.knowledge[1][m.key]


def test_textos_de_todos_os_eventos(manager):
    rng = random.Random(11)
    for weapon in CATALOG.weapon_types:
        service = manager.service
        run(service.reset(1))
        run(service.create(1, weapon))
        manager.end(1)
        session = run(manager.start(1, "wilds", 1, rng))
        session.hunter_name, session.weapon_name = "Ana", "Hope"
        from bisbo.hunting.engine import choices
        while not session.finished and session.combat.turn < 60:
            ok = [c.key for c in choices(session.combat) if c.available]
            manager.act(session, rng.choice(ok), rng)
            text = tx.log_block(TEXTS, CATALOG, session) + tx.hunter_block(TEXTS, CATALOG, session, "Ana", "Hope")
            assert "{" not in text
            assert len(text) < 3000


def test_barra_de_vida():
    assert tx.hp_bar(0, 100) == "▱" * 10
    assert tx.hp_bar(1, 100) == "▰" + "▱" * 9
    assert tx.hp_bar(100, 100) == "▰" * 10


def test_todos_os_monstros_tem_render():
    from bisbo.hunting.hunts import render_path

    for key in CATALOG.monsters:
        path = render_path(key)
        assert path.exists(), key
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
