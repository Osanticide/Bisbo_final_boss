"""Testa as regras da casa, os jogos, a agenda do jackpot e o serviço do cassino."""

import asyncio
import random
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from bisbo.casino import house
from bisbo.casino.games import (
    CHERRY,
    DICE_PAYOUTS,
    SLOT_PRIZES,
    Coin,
    DiceBet,
    dice_base_chance,
    dice_wins,
    play_coinflip,
    play_dice,
    play_slots,
    slots_return,
)
from bisbo.casino.house import Hangover, HouseState
from bisbo.casino.jackpot import day_start, next_draw_after
from bisbo.casino.repository import Competitor, JackpotRow
from bisbo.casino.service import CasinoService
from bisbo.economy.models import Account, Balance, EntryKind
from bisbo.economy.money import EconomyError
from bisbo.rewards.rules import BRASILIA

NOW = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)  # terça


def brt(*args):
    return datetime(*args, tzinfo=BRASILIA)


# --- casa -----------------------------------------------------------------------------------


def test_calor_por_faixa_de_lucro():
    assert house.heat_factor(D("4999")) == 1.0
    assert house.heat_factor(D("5000")) == 0.9
    assert house.heat_factor(D("25000")) == 0.8
    assert house.heat_factor(D("150000")) == 0.6
    assert house.heat_factor(D("-99999")) == 1.0


def test_isca_e_ressaca():
    fresh = HouseState(D("0"), played_today=False, hangover=None)
    assert house.luck_for("coinflip", fresh, NOW).factor == pytest.approx(1.15)

    hung = HouseState(D("0"), played_today=True, hangover=Hangover(2, NOW + timedelta(minutes=5)))
    assert house.luck_for("coinflip", hung, NOW).factor == 0.0
    assert house.luck_for("slots", hung, NOW).factor == 0.5

    expired = HouseState(D("0"), played_today=True, hangover=Hangover(2, NOW - timedelta(seconds=1)))
    assert house.luck_for("coinflip", expired, NOW).factor == 1.0


def test_ressaca_da_moeda_dura_3_jogadas_em_1_hora():
    state = house.next_hangover("coinflip", None, D("2"), NOW)
    assert state == Hangover(3, NOW + timedelta(hours=1))
    state = house.next_hangover("coinflip", state, D("0"), NOW)
    state = house.next_hangover("coinflip", state, D("0"), NOW)
    assert state.remaining == 1
    assert house.next_hangover("coinflip", state, D("0"), NOW) is None
    # Perder não cria ressaca.
    assert house.next_hangover("coinflip", None, D("0"), NOW) is None
    # No slots só prêmio de 10× ou mais.
    assert house.next_hangover("slots", None, D("8"), NOW) is None
    assert house.next_hangover("slots", None, D("20"), NOW).remaining == 5


def test_divisao_da_perda_10_e_90():
    assert house.split_loss(D("100.00")) == (D("10.00"), D("90.00"))
    assert house.split_loss(D("0.05")) == (D("0.00"), D("0.05"))
    assert house.split_loss(D("-10")) == (D("0.00"), D("0.00"))


def test_anuncio_escandaloso():
    assert house.should_announce(D("100"), D("1000"))
    assert not house.should_announce(D("100"), D("900"))
    assert house.should_announce(D("20000"), D("40000"))  # lucro de 20.000
    assert not house.should_announce(D("100"), D("50"))


# --- jogos ------------------------------------------------------------------------------------


def test_moeda_mostra_o_lado_certo():
    rng = random.Random(3)
    for _ in range(500):
        outcome = play_coinflip(Coin.HEADS, 1.0, rng)
        assert (outcome.display[0] == "heads") == (outcome.multiplier == D("2"))


def test_moeda_na_ressaca_sempre_perde():
    rng = random.Random(1)
    assert all(play_coinflip(Coin.TAILS, 0.0, rng).multiplier == 0 for _ in range(500))


def test_slots_devolve_uns_78_por_cento_e_o_visual_bate():
    assert slots_return() == pytest.approx(0.78, abs=0.01)
    prizes = {p.key: p for p in SLOT_PRIZES}
    rng = random.Random(7)
    for _ in range(5000):
        outcome = play_slots(1.0, rng)
        reels = outcome.display
        cherries = reels.count(CHERRY)
        if outcome.multiplier == 0:
            assert cherries == 0 and not (reels[0] == reels[1] == reels[2])
        elif outcome.label == "one_cherry":
            assert cherries == 1
        elif outcome.label == "two_cherry":
            assert cherries == 2
        else:
            assert reels[0] == reels[1] == reels[2]
            assert outcome.multiplier == prizes[outcome.label].multiplier


def test_dados_batem_com_a_aposta():
    assert dice_base_chance(DiceBet.HIGH) == pytest.approx(15 / 36)
    rng = random.Random(5)
    for bet in DiceBet:
        for _ in range(300):
            outcome = play_dice(bet, 1.0, rng)
            roll = (int(outcome.display[0]), int(outcome.display[1]))
            assert dice_wins(bet, roll) == (outcome.multiplier == DICE_PAYOUTS[bet])


# --- agenda do jackpot -------------------------------------------------------------------------


def test_sorteio_na_proxima_segunda_ao_meio_dia():
    # 13/12/2026 é domingo → sorteio na segunda 14/12 às 12h.
    assert next_draw_after(brt(2026, 12, 13, 12, 30)) == brt(2026, 12, 14, 12)
    # Segunda antes do meio-dia → no mesmo dia.
    assert next_draw_after(brt(2026, 12, 14, 11, 59)) == brt(2026, 12, 14, 12)
    # Exatamente no sorteio → semana seguinte.
    assert next_draw_after(brt(2026, 12, 14, 12)) == brt(2026, 12, 21, 12)


def test_dia_da_isca_vira_a_meia_noite_de_brasilia():
    assert day_start(datetime(2026, 12, 15, 2, 0, tzinfo=UTC)) == brt(2026, 12, 14)


# --- serviço com banco falso ----------------------------------------------------------------------

BOT, ALICE, BRUNO = 999, 1, 2


class FakeEconomy:
    def __init__(self, wallets):
        self.wallets = {uid: D(v) for uid, v in wallets.items()}
        self.ledger = []

    @asynccontextmanager
    async def lock(self, user_ids):
        for uid in user_ids:
            self.wallets.setdefault(uid, D("0"))
        yield None, {uid: Balance(self.wallets[uid], D("0")) for uid in user_ids}

    async def apply(self, connection, changes):
        for change in changes:
            assert change.amount != 0
            self.wallets[change.user_id] += change.amount
            assert self.wallets[change.user_id] >= 0
            self.ledger.append(change)


class FakeCasino:
    def __init__(self, period_start):
        self.plays = []
        self.hang = {}
        self.jackpot_amount = D("0")
        self.period_start = period_start
        self.draws = []

    async def profit_since(self, connection, user_id, since):
        return sum(
            (p["payout"] - p["bet"] for p in self.plays if p["user_id"] == user_id and p["now"] >= since),
            D("0"),
        )

    async def played_since(self, connection, user_id, game, since):
        return any(p["user_id"] == user_id and p["game"] == game and p["now"] >= since for p in self.plays)

    async def hangover(self, connection, user_id, game):
        return self.hang.get((user_id, game))

    async def set_hangover(self, connection, user_id, game, hangover):
        if hangover is None:
            self.hang.pop((user_id, game), None)
        else:
            self.hang[(user_id, game)] = hangover

    async def record_play(self, connection, **play):
        self.plays.append(play)

    async def add_to_jackpot(self, connection, amount):
        self.jackpot_amount += amount

    async def jackpot(self, connection=None, *, for_update=False):
        return JackpotRow(self.jackpot_amount, self.period_start)

    async def competitors(self, since, until=None, connection=None):
        counts = {}
        for p in self.plays:
            if p["now"] >= since and (until is None or p["now"] < until):
                counts[p["user_id"]] = counts.get(p["user_id"], 0) + 1
        return [Competitor(uid, n) for uid, n in counts.items()]

    async def hangovers(self, user_id):
        return {game: h for (uid, game), h in self.hang.items() if uid == user_id}

    async def totals(self, user_id):
        from bisbo.casino.repository import PlayerTotals

        mine = [p for p in self.plays if p["user_id"] == user_id]
        return PlayerTotals(
            sum((p["payout"] - p["bet"] for p in mine), D("0")),
            sum((p["bet"] for p in mine), D("0")),
            len(mine),
        )

    async def lock_profile(self, connection, user_id):
        pass

    async def finish_draw(self, connection, *, scheduled_for, winner_id, amount, competitors):
        if winner_id is not None:
            self.jackpot_amount -= amount
        self.period_start = scheduled_for
        self.draws.append((scheduled_for, winner_id, amount, competitors))

    @asynccontextmanager
    async def acquire(self):
        class Connection:
            @asynccontextmanager
            async def transaction(self):
                yield

        yield Connection()


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def make_service(wallets, *, now=NOW, seed=1):
    clock = Clock(now)
    economy = FakeEconomy(wallets)
    repo = FakeCasino(period_start=brt(2026, 12, 14, 12))
    service = CasinoService(repo, economy, bot_user_id=BOT, rng=random.Random(seed), clock=clock)
    return service, economy, repo, clock


def run(coro):
    return asyncio.run(coro)


def test_aposta_maior_que_a_carteira():
    service, *_ = make_service({ALICE: "50"})
    with pytest.raises(EconomyError) as error:
        run(service.coinflip(ALICE, Coin.HEADS, "100", note="Coinflip"))
    assert error.value.key == "insufficient"


def test_perda_vai_10_para_o_jackpot_e_90_para_o_bisbo():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    # Ressaca ativa: a moeda perde com certeza.
    repo.hang[(ALICE, "coinflip")] = Hangover(3, NOW + timedelta(hours=1))

    result = run(service.coinflip(ALICE, Coin.HEADS, "tudo", note="Coinflip"))

    assert result.payout == 0 and result.bet == D("1000")
    assert economy.wallets[ALICE] == 0
    assert economy.wallets[BOT] == D("900.00")
    assert repo.jackpot_amount == D("100.00")
    assert result.jackpot_share == D("100.00")
    kinds = [(c.user_id, c.kind) for c in economy.ledger]
    assert kinds == [(ALICE, EntryKind.CASINO), (BOT, EntryKind.CASINO_HOUSE)]
    assert economy.ledger[1].counterparty_id == ALICE
    assert repo.hang[(ALICE, "coinflip")].remaining == 2


def test_vitoria_disfarcada_tambem_divide_a_perda():
    service, economy, repo, _ = make_service({ALICE: "100"})
    # Procura uma semente que dê "uma cereja" (0,5×).
    for seed in range(5000):
        service._rng = random.Random(seed)
        probe = play_slots(1.15, random.Random(seed))
        if probe.label == "one_cherry":
            break
    result = run(service.slots(ALICE, "100", note="Slots"))
    assert result.outcome.label == "one_cherry"
    assert result.payout == D("50.00")
    assert economy.wallets[ALICE] == D("50.00")
    assert repo.jackpot_amount == D("5.00")
    assert economy.wallets[BOT] == D("45.00")


def test_vitoria_na_moeda_ativa_a_ressaca():
    service, economy, repo, _ = make_service({ALICE: "100"})
    for seed in range(100):
        if play_coinflip(Coin.HEADS, 1.15, random.Random(seed)).multiplier > 0:
            service._rng = random.Random(seed)
            break
    result = run(service.coinflip(ALICE, Coin.HEADS, "100", note="Coinflip"))
    assert result.payout == D("200.00")
    assert economy.wallets[ALICE] == D("200.00")
    assert BOT not in economy.wallets or economy.wallets[BOT] == 0
    assert repo.hang[(ALICE, "coinflip")] == Hangover(3, NOW + timedelta(hours=1))
    # As próximas 3 perdem.
    for _ in range(3):
        assert run(service.coinflip(ALICE, Coin.HEADS, "1", note="Coinflip")).payout == 0
    assert (ALICE, "coinflip") not in repo.hang


def test_sorteio_entrega_tudo_para_quem_jogou_na_semana():
    service, economy, repo, clock = make_service({ALICE: "0", BRUNO: "0"})
    repo.jackpot_amount = D("777.00")
    repo.plays.append({"user_id": ALICE, "game": "slots", "bet": D("1"), "payout": D("0"), "now": NOW})

    # Antes da segunda 21/12 às 12h, nada acontece.
    clock.now = brt(2026, 12, 21, 11, 59)
    assert run(service.run_due_draw()) is None

    clock.now = brt(2026, 12, 21, 12, 0, 30)
    draw = run(service.run_due_draw())
    assert draw.winner_id == ALICE
    assert draw.amount == D("777.00")
    assert economy.wallets[ALICE] == D("777.00")
    assert economy.ledger[-1].kind is EntryKind.JACKPOT
    assert repo.jackpot_amount == 0
    assert repo.period_start == brt(2026, 12, 21, 12)
    assert draw.next_draw == brt(2026, 12, 28, 12)
    # Não sorteia de novo no mesmo minuto.
    assert run(service.run_due_draw()) is None


def test_sem_concorrentes_o_jackpot_acumula():
    service, economy, repo, clock = make_service({})
    repo.jackpot_amount = D("500.00")
    clock.now = brt(2026, 12, 21, 12, 1)
    draw = run(service.run_due_draw())
    assert draw.winner_id is None
    assert draw.carried == D("500.00")
    assert repo.jackpot_amount == D("500.00")
    assert repo.period_start == brt(2026, 12, 21, 12)


def test_isca_so_na_primeira_jogada_do_dia_de_cada_jogo():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    run(service.dice(ALICE, DiceBet.HIGH, "10", note="Dice"))
    view = run(service.house_view(ALICE))
    assert view.bait == {"coinflip": True, "slots": True, "dice": False}
