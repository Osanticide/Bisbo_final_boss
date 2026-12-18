"""Caçadas (MH2b e MH2c): sorteio, sessão, turnos, banco, recompensas e o texto da tela."""

from __future__ import annotations

import asyncio
import random

import pytest
from decimal import Decimal as D

from bisbo.hunting import hunts, rules
from bisbo.hunting.engine import choices
from bisbo.hunting.hunts import HuntManager
from bisbo.hunting.service import HuntingError, HuntingService
from bisbo.ui import hunt_text as tx
from tests.test_hunting import CATALOG, TEXTS, FakeRepository


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


@pytest.fixture
def repo():
    return FakeRepository()


@pytest.fixture
def manager(repo):
    service = HuntingService(CATALOG, repo)
    run(service.create(1, "charge_blade"))
    return HuntManager(CATALOG, service, repo)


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
        run(manager.act(session, "ataque:corte_rapido", rng))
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
        run(manager.act(session, "", rng, timeout=True))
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
        run(manager.act(session, "ataque:corte_elemental", rng))
    assert "trovão" in session.known_weak
    if not session.finished:
        assert "fraco a trovão" in tx.monster_block(TEXTS, session)
    assert "trovão" in manager.repo.known[(1, m.key)]


def test_textos_de_todos_os_eventos(manager):
    rng = random.Random(11)
    for weapon in CATALOG.weapon_types:
        service = manager.service
        run(service.reset(1))
        manager.forget(1)
        manager.repo.hunts_db.clear()
        run(service.create(1, weapon))
        session = run(manager.start(1, "wilds", 1, rng))
        session.hunter_name, session.weapon_name = "Ana", "Hope"
        from bisbo.hunting.engine import choices
        while not session.finished and session.combat.turn < 60:
            ok = [c.key for c in choices(session.combat) if c.available]
            run(manager.act(session, rng.choice(ok), rng))
            text = tx.log_block(TEXTS, CATALOG, session) + tx.hunter_block(TEXTS, CATALOG, session, "Ana", "Hope")
            assert "{" not in text
            assert len(text) < 3000


def test_barra_de_vida():
    assert tx.hp_bar(0, 100) == "▱" * 10
    assert tx.hp_bar(1, 100) == "▰" + "▱" * 9
    assert tx.hp_bar(100, 100) == "▰" * 10


def test_todos_os_monstros_tem_render():
    from bisbo.hunting.emojis import render_path

    for key in CATALOG.monsters:
        path = render_path(key, "wilds")
        assert path.exists(), key
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# --- MH2c: recompensas, banco e fim da caçada ---------------------------------------------------


def test_xp_da_caçada():
    assert rules.hunter_xp(1, 1, 1) == 80
    assert rules.hunter_xp(10, 5, 83 + 10) == 622  # 80 × 3,7 × 1,75 × 1,2
    assert rules.hunter_xp(10, 5, 83 + 30) == 622  # o bônus de nível conta no máximo 10
    assert [rules.STAR_XP[s] for s in range(1, 6)] == [D("1.00"), D("1.19"), D("1.38"), D("1.56"), D("1.75")]
    assert rules.social_xp(1) == 25 and rules.social_xp(10) == 52 and rules.social_xp(11) == 55


def test_drops():
    assert rules.drop_rarity(1) == (60, 30, 10) and rules.drop_rarity(5) == (44, 38, 18)
    assert rules.hunt_rank(5) == "baixo" and rules.hunt_rank(6) == "alto"
    rng = random.Random(1)
    mats = {1: "a", 2: "b", 3: "c"}
    totals = [sum(rules.roll_drops(mats, 1, rng).values()) for _ in range(2000)]
    assert set(totals) == {3, 4, 5}
    assert 3.7 < sum(totals) / len(totals) < 3.9
    assert rules.roll_drops({1: "a"}, 5, rng).keys() == {"a"}  # falta material: cai no que existe
    assert rules.roll_drops({}, 3, rng) == {}


def _win(manager, session, rng):
    while not session.finished:
        session.combat.monster.hp = 1
        run(manager.act(session, "ataque:corte_rapido", rng))


def test_vitoria_da_drops_xp_e_historico(manager, repo):
    session = run(manager.start(1, "wilds", 1, random.Random(20)))
    rng = random.Random(21)
    _win(manager, session, rng)
    if session.combat.result != "vitoria":
        pytest.skip("o monstro venceu o turno do empate")
    outcome = run(manager.finish(session, "vitoria", random.Random(22)))
    assert outcome.victory and 3 <= sum(outcome.drops.values()) <= 5
    stock = repo.stocks[1]
    for key, qty in outcome.drops.items():
        assert CATALOG.materials[key].monster == session.monster_key
        assert CATALOG.materials[key].game_rank == "baixo"
        assert stock[key] == qty
    assert outcome.hunter_xp == rules.hunter_xp(1, session.combat.monster.stars, session.combat.monster.level)
    assert outcome.social_xp == 25
    assert repo.hunters[1]["xp"] == outcome.xp and outcome.cooldown_until is None
    assert repo.history[-1]["result"] == "vitoria" and 1 not in repo.hunts_db
    assert manager.session(1) is None


def test_derrota_e_desistencia_dao_cooldown(manager, repo):
    session = run(manager.start(1, "wilds", 1, random.Random(23)))
    outcome = run(manager.finish(session, "desistencia"))
    assert not outcome.victory and outcome.drops == {} and outcome.hunter_xp == 0
    assert outcome.cooldown_until is not None
    with pytest.raises(HuntingError) as err:
        run(manager.start(1, "wilds", 1))
    assert err.value.key == "cooldown"
    assert repo.counts[(1, "wilds", session.monster_key, 1)] == (0, 1)


def test_itens_usados_saem_do_estoque_na_hora(manager, repo):
    run(manager.service.give_stock(1, "potion", 3))
    run(manager.service.bag_add(1, "potion", 3))
    session = run(manager.start(1, "wilds", 1, random.Random(24)))
    assert session.combat.hunter.bag["potion"] == 3
    session.combat.hunter.hp -= 100
    run(manager.act(session, "item:potion", random.Random(25)))
    assert repo.stocks[1]["potion"] == 2 and session.items_used == {"potion": 1}
    outcome = run(manager.finish(session, "derrota"))
    assert outcome.items_used == {"potion": 1} and repo.stocks[1]["potion"] == 2


def test_caçada_sobrevive_a_reinicio(manager, repo):
    session = run(manager.start(1, "wilds", 1, random.Random(26)))
    run(manager.act(session, "ataque:corte_rapido", random.Random(27)))
    session.thread_id, session.message_id = 10, 20
    run(manager.pause(session))
    fresh = HuntManager(CATALOG, manager.service, repo)
    restored = run(fresh.restore())
    assert len(restored) == 1
    again = restored[0]
    assert again.paused and again.thread_id == 10 and again.message_id == 20
    assert again.combat.to_dict() == session.combat.to_dict()
    assert [t.turn for t in again.log] == [t.turn for t in session.log]
    run(fresh.resume(again))
    run(fresh.act(again, "ataque:corte_rapido", random.Random(28)))
    assert again.combat.turn == session.combat.turn + 1


def test_pausa_expira_em_24_horas(manager, repo):
    from datetime import datetime, timedelta, timezone

    session = run(manager.start(1, "wilds", 1, random.Random(29)))
    run(manager.pause(session))
    assert run(manager.expired()) == []
    repo.hunts_db[1]["paused_at"] = datetime.now(timezone.utc) - timedelta(hours=25)
    assert run(manager.expired()) == [session]
    outcome = run(manager.finish(session, "expirada"))
    assert outcome.result == "expirada" and repo.history[-1]["result"] == "expirada"


def test_fraqueza_e_estrelas_ficam_guardadas(manager, repo):
    session = run(manager.start(1, "wilds", 1, random.Random(30)))
    repo.known[(1, session.monster_key)] = {"fogo"}
    run(manager.finish(session, "vitoria"))
    repo.cooldowns.clear()
    again = None
    rng = random.Random(31)
    while again is None or again.monster_key != session.monster_key:
        if again is not None:
            run(manager.finish(again, "vitoria"))
        again = run(manager.start(1, "wilds", 1, rng))
    assert "fogo" in again.known_weak
    assert len(repo.stars[1]) == hunts.RELIEF_STREAK


def test_fechamento_da_thread(manager, repo):
    at = run(manager.schedule_close(55))
    assert at > 0 and run(manager.due_closes()) == []
    from datetime import datetime, timezone

    repo.closes[55] = datetime.now(timezone.utc)
    assert run(manager.due_closes()) == [55]
    run(manager.closed(55))
    assert repo.closes == {}


def test_texto_do_resumo(manager):
    session = run(manager.start(1, "wilds", 1, random.Random(40)))
    outcome = run(manager.finish(session, "vitoria", random.Random(41)))
    text = "\n".join(tx.summary_blocks(TEXTS, CATALOG, session, outcome, 1800000000))
    assert "Vitória" in text and "XP de caçador" in text and "{" not in text
    repo = manager.repo
    repo.cooldowns.clear()
    session = run(manager.start(1, "wilds", 1, random.Random(42)))
    outcome = run(manager.finish(session, "derrota"))
    text = "\n".join(tx.summary_blocks(TEXTS, CATALOG, session, outcome, 1800000000))
    assert "Derrota" in text and "caçar de novo" in text and "Drops" not in text and "0 turnos" in text


def test_resumo_com_emojis(manager):
    icons = _real_icons()
    session = run(manager.start(1, "wilds", 1, random.Random(40)))
    session.items_used = {"potion": 2}
    outcome = run(manager.finish(session, "vitoria", random.Random(41)))
    text = "\n".join(tx.summary_blocks(TEXTS, CATALOG, session, outcome, 1800000000, icons))
    monster = session.combat.monster.key
    assert f"<:mh_wilds_{monster}:" in text and "<:mh_hud_mat_" in text and "<:mh_hud_xp_blue" in text
    assert "<:mh_hud_item_potion:1234567890123456789> ×2" in text and "`" not in text


# --- MH2.5: HUD com emojis, modo compacto, histórico na ficha ------------------------------------


def _real_icons():
    """Emojis com o tamanho real do Discord (id de 19 dígitos), para medir a tela."""

    from bisbo.hunting.emojis import EmojiSet, build_specs

    es = EmojiSet()
    for spec in build_specs({"wilds": list(CATALOG.monsters)}, list(CATALOG.weapon_types)):
        tag = f"<:{spec.name}:1234567890123456789>"
        if spec.family == "monster":
            es.monsters[spec.key] = tag
        elif spec.family == "weapon":
            es.weapons[spec.key] = tag
        else:
            es.hud[spec.key] = tag
    return es


def test_tela_com_emojis_cabe_no_discord(manager, repo):
    icons = _real_icons()
    for weapon in CATALOG.weapon_types:
        run(manager.service.reset(1))
        manager.forget(1)
        repo.hunts_db.clear()
        repo.cooldowns.clear()
        repo.bags.clear()
        repo.stocks.clear()
        run(manager.service.create(1, weapon))
        run(manager.service.give_stock(1, "potion", 4))
        run(manager.service.bag_add(1, "potion", 4))
        session = run(manager.start(1, "wilds", 1, random.Random(50)))
        rng = random.Random(51)
        for _ in range(3):
            key = next(c.key for c in choices(session.combat) if c.key.startswith("ataque:") and c.available)
            run(manager.act(session, key, rng))
            if session.finished:
                break
        session.known_weak = set(session.combat.monster.weak)
        for compact in (False, True):
            text = "\n".join([
                tx.header_lines(TEXTS, CATALOG, session, "<@123456789012345678>", icons),
                tx.monster_block(TEXTS, session, icons),
                tx.hunter_block(TEXTS, CATALOG, session, "Nome Comprido De Caçador", "Arma Com Nome Grande II", icons, compact=compact),
                tx.log_block(TEXTS, CATALOG, session, icons, compact=compact),
            ])
            assert "{" not in text
            assert len(text) < 3800, (weapon, compact, len(text))  # o Discord aceita 4.000 no total


def test_barra_de_vida_com_emojis():
    assert tx.hp_segments(100, 100) == (10, 0, 0)
    assert tx.hp_segments(55, 100) == (5, 1, 4)
    assert tx.hp_segments(1, 100) == (0, 1, 9)  # vivo nunca aparece vazio
    assert tx.hp_segments(0, 100) == (0, 0, 10)
    icons = _real_icons()
    low = tx._hp(TEXTS, 20, 100, icons, "hunter")
    assert "hp_amber" in low and "hp_green" not in low  # vida baixa fica âmbar
    assert "hp_red" in tx._hp(TEXTS, 90, 100, icons, "monster")
    assert tx._hp(TEXTS, 90, 100) .startswith("`")  # sem emojis, a barra de texto de antes


def test_modo_compacto_e_lembrado(manager, repo):
    session = run(manager.start(1, "wilds", 1, random.Random(60)))
    assert not session.compact
    run(manager.set_compact(session, True))
    assert repo.compact[1] is True and repo.hunts_db[1]["state"]["compact"] is True
    run(manager.finish(session, "vitoria"))
    again = run(manager.start(1, "wilds", 1, random.Random(61)))
    assert again.compact  # a próxima caçada já começa compacta


def test_historico_na_ficha(manager, repo):
    from bisbo.ui import hunting_text as ht

    assert run(manager.service.sheet(1)).history is None
    session = run(manager.start(1, "wilds", 1, random.Random(62)))
    run(manager.finish(session, "vitoria"))
    repo.cooldowns.clear()
    session2 = run(manager.start(1, "wilds", 1, random.Random(63)))
    run(manager.finish(session2, "derrota"))
    totals = run(manager.service.sheet(1)).history
    assert totals.hunts == 2 and totals.victories == 1
    assert totals.top_monster == CATALOG.monsters[session.monster_key].name
    line = ht.history_text(TEXTS, totals)
    assert line.startswith("Caçadas: 2 · vitórias: 1 · mais caçado:")
