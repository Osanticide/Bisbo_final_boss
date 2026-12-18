"""MH6: Hunter Trials."""

import asyncio
import random
from decimal import Decimal

import pytest

from bisbo.economy.models import EntryKind
from bisbo.hunting import rules
from bisbo.hunting.engine.core import reference_turns
from bisbo.hunting.hunts import HuntManager, HuntSession, tier_ceiling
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
    run(repo.set_region_tier(1, "wilds", 4))
    economy.set(1, wallet="20000")
    return manager, service, repo, economy


def _win(manager, session, damage=0):
    session.combat.hunter.damage_taken = damage
    session.combat.turn = max(1, session.trial.reference)
    return run(manager.finish(session, "vitoria", random.Random(1)))


def test_regras_da_nota():
    assert rules.fight_grade(0, 100, 10, 10) == 5
    assert rules.fight_grade(50, 100, 12, 10) == Decimal("3.5")  # −1,25 de dano, −0,5 de turnos
    assert rules.fight_grade(100, 100, 30, 10) == 0
    assert rules.fight_grade(0, 100, 11, 10) == 5  # até 20% acima não desconta
    assert rules.trial_grade([Decimal(5), Decimal("4.5"), Decimal(3), Decimal("3.5")]) == 4
    assert [rules.trial_heal(i, 1000) for i in range(3)] == [450, 400, 300]
    assert rules.trial_reward_cp(2500, True) == 3750 and rules.trial_reward_cp(2500, False) == 1250
    assert rules.trial_bonus_xp(1000, 300, True) == (1000, 300)
    assert rules.trial_bonus_xp(1000, 300, False) == (500, 75)


def test_liberacao_e_cobranca(setup):
    manager, _service, _repo, economy = setup
    found = {t.number: unlocked for t, unlocked, _r in run(manager.trials(1))}
    assert found == {1: True, 2: False, 3: False}
    with pytest.raises(HuntingError) as error:
        run(manager.start_trial(1, 2))
    assert error.value.key == "trial_locked"
    economy.set(1, wallet="100")
    with pytest.raises(HuntingError) as error:
        run(manager.start_trial(1, 1))
    assert error.value.key == "trial_cp"
    economy.set(1, wallet="20000")
    session = run(manager.start_trial(1, 1, random.Random(2)))
    m = session.combat.monster
    assert (m.key, m.stars, m.level, session.tier) == ("congalala", 2, tier_ceiling(3), 3)
    assert economy.wallet(1) == 20000 - 2500 and economy.ledger[0].kind == EntryKind.TRIAL
    assert session.trial.reference == reference_turns(session.combat) and session.trial.max_hp > 0
    with pytest.raises(HuntingError):  # uma caçada por vez
        run(manager.start(1, "wilds", 1))


def test_vida_e_bolsa_passam_com_a_cura(setup):
    manager, _service, repo, _economy = setup
    session = run(manager.start_trial(1, 1, random.Random(2)))
    h = session.combat.hunter
    h.hp = h.max_hp // 4
    h.bag = {"potion": 1}
    h.status.name = "veneno"
    h.buffs["adrenalina"] = 2
    outcome = _win(manager, session, damage=h.max_hp // 2)
    t = outcome.trial
    assert t.state == "intervalo" and t.stage == 0 and t.grade is not None
    assert t.heal == rules.trial_heal(0, h.max_hp) and t.hp == h.max_hp // 4 + t.heal
    assert outcome.cooldown_until is None
    live = manager.session(1)
    assert live.between and live.paused and live.active
    with pytest.raises(HuntingError):  # no intervalo ainda conta como caçada ativa
        run(manager.start(1, "wilds", 1))
    # A trial sobrevive a um reinício no intervalo.
    restored = HuntSession.from_state(live.to_state())
    assert restored.between and restored.trial.hp == t.hp
    nxt = run(manager.next_trial_fight(live, random.Random(3)))
    h2 = nxt.combat.hunter
    assert nxt.combat.monster.key == "uth_duna" and nxt.combat.monster.stars == 3
    assert h2.hp == t.hp and h2.damage_taken == 0
    assert h2.status.name == "" and not h2.buffs.get("adrenalina")  # status e buffs zeram
    assert h2.bag == {k: v for k, v in {"potion": 1}.items() if v <= run(repo.stock(1)).get(k, 0)}
    assert not nxt.paused and not nxt.between


def test_derrota_e_desistencia_encerram_tudo(setup):
    manager, _service, _repo, economy = setup
    session = run(manager.start_trial(1, 1, random.Random(2)))
    _win(manager, session)
    nxt = run(manager.next_trial_fight(manager.session(1), random.Random(3)))
    outcome = run(manager.finish(nxt, "derrota"))
    assert outcome.trial.state == "perdida" and outcome.cooldown_until is not None
    assert manager.session(1) is None and economy.wallet(1) == 20000 - 2500

    # Desistir no intervalo também encerra, sem luta nova.
    run(manager.repo.set_cooldown(None, 1, None))
    session = run(manager.start_trial(1, 1, random.Random(4)))
    _win(manager, session)
    outcome = run(manager.finish(manager.session(1), "desistencia"))
    assert outcome.trial.state == "perdida" and outcome.turns == 0 and manager.session(1) is None
    assert outcome.cooldown_until is not None


def _complete(manager, seed=5, damage=0):
    session = run(manager.start_trial(1, 1, random.Random(seed)))
    for stage in range(4):
        outcome = _win(manager, session, damage)
        if stage < 3:
            session = run(manager.next_trial_fight(manager.session(1), random.Random(seed + stage)))
    return outcome


def test_completar_primeira_vez_e_repeticao(setup):
    manager, _service, repo, economy = setup
    outcome = _complete(manager)
    t = outcome.trial
    assert t.state == "completa" and t.first and t.record and t.final_grade == 5
    assert t.cp == 3750 and economy.wallet(1) == 20000 - 2500 + 3750
    assert sum(t.bonus_drops.values()) == 8
    assert t.bonus_profile_xp == 200 and t.bonus_hunter_xp > 0
    assert outcome.social_xp == rules.social_xp(3) + 200
    assert outcome.cooldown_until is not None  # completar também dá a espera
    assert manager.session(1) is None
    row = run(repo.trial_records(1))[1]
    assert row["completions"] == 1 and row["best_grade"] == 5

    run(repo.set_cooldown(None, 1, None))
    again = _complete(manager, seed=9, damage=10_000).trial
    assert not again.first and not again.record and again.cp == 1250 and again.final_grade < 5
    assert again.bonus_profile_xp == 50
    row = run(repo.trial_records(1))[1]
    assert row["completions"] == 2 and row["best_grade"] == 5  # o recorde fica
    history = [h for h in repo.history if h.get("trial") == 1]
    assert len(history) == 8


def test_telas_da_trial(setup):
    import dataclasses
    import io

    import discord
    from PIL import Image

    from bisbo.ui import hunt_text as tx
    from bisbo.ui import trial_card
    from bisbo.ui.hunt_trial_views import (
        TrialBreakView,
        TrialsView,
        card_data,
        trial_lines,
    )
    from tests.test_hunting import TEXTS

    manager, _service, _repo, _economy = setup
    entries = run(manager.trials(1))
    lines = trial_lines(TEXTS, CATALOG, *entries[0])
    assert "Hunter Trial 1" in lines and "2.500 CP" in lines and "3.750 CP" in lines and "Rey Dau" in lines
    assert "tier 7" in trial_lines(TEXTS, CATALOG, *entries[1])

    async def noop(_i, _n):
        return None

    TrialsView(TEXTS, CATALOG, 1, discord.Color(1), entries, noop)

    session = run(manager.start_trial(1, 1, random.Random(2)))
    session.hunter_name, session.weapon_name = "Henrique", "Espada"
    assert tx.header_lines(TEXTS, CATALOG, session, "@h").startswith("-# **Hunter Trial 1** · luta 1/4")
    outcome = _win(manager, session, damage=10)
    block = tx.summary_blocks(TEXTS, CATALOG, session, outcome, 0)
    assert "luta 1/4 · nota" in block[0] and not any("fecha" in b for b in block)

    live = manager.session(1)
    png = trial_card.render(card_data(TEXTS, CATALOG, live, None))
    assert Image.open(io.BytesIO(png)).size == (trial_card.WIDTH, trial_card.HEIGHT)
    TrialBreakView(TEXTS, CATALOG, live, discord.Color(1), noop, deadline=1)
    TrialBreakView(TEXTS, CATALOG, live, discord.Color(1), None, final="expired", has_card=False)

    done = _complete(manager, seed=11) if manager.session(1) is None else None
    if done is None:
        run(manager.finish(live, "desistencia"))
        run(manager.repo.set_cooldown(None, 1, None))
        done = _complete(manager, seed=11)
    last = manager.sessions.get(1)
    assert last is None
    final = tx.summary_blocks(TEXTS, CATALOG, session, done, 0)
    text = "\n".join(final)
    assert "Hunter Trial 1 completada" in text and "3.750 CP" in text and "Insígnia conquistada" in text
    lost = dataclasses.replace(done, trial=dataclasses.replace(done.trial, state="perdida", grade=None))
    assert "acabou na luta" in tx.summary_blocks(TEXTS, CATALOG, session, lost, 0)[0]
