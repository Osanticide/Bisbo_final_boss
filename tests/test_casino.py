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
    assert house.heat_factor(D("9999")) == 1.0
    assert house.heat_factor(D("10000")) == 0.9
    assert house.heat_factor(D("30000")) == 0.8
    assert house.heat_factor(D("150000")) == 0.7  # nunca abaixo de 0,7
    assert house.heat_factor(D("-99999")) == 1.0


def test_mare_folego_e_ressaca_se_somam():
    from bisbo.casino.tide import Phase

    warm = HouseState(D("0"), phase=Phase.WARMUP, loss_streak=0, hangover=None)
    assert house.luck_for("coinflip", warm, NOW).factor == pytest.approx(1.25)

    abyss = HouseState(D("0"), phase=Phase.ABYSS, loss_streak=5, hangover=None)
    assert house.luck_for("crash", abyss, NOW).factor == pytest.approx(0.7 * 1.8)

    soon = NOW + timedelta(minutes=5)
    hung = HouseState(D("0"), phase=Phase.DROP, loss_streak=3, hangover=Hangover(2, soon))
    assert house.luck_for("coinflip", hung, NOW).factor == 0.0  # ressaca da moeda: derrota
    assert house.luck_for("slots", hung, NOW).factor == pytest.approx(0.8 * 1.3 * 0.7)

    late = NOW - timedelta(seconds=1)
    expired = HouseState(D("0"), phase=Phase.DROP, loss_streak=0, hangover=Hangover(2, late))
    assert house.luck_for("coinflip", expired, NOW).factor == pytest.approx(0.8)

    party = HouseState(D("999999"), phase=Phase.ABYSS, loss_streak=9, hangover=None)
    assert house.luck_for("crashparty", party, NOW).factor == 1.0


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


def test_divisao_da_perda_15_e_85():
    assert house.split_loss(D("100.00")) == (D("15.00"), D("85.00"))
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
        self.open = {}
        self.tides = {}
        self.table = {}
        self.pools = {}
        self.pool_bet_rows = []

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

    async def tide(self, connection, user_id):
        return self.tides.get(user_id)

    async def save_tide(self, connection, user_id, tide):
        self.tides[user_id] = tide

    async def recent_payouts(self, connection, user_id, game, limit=20):
        mine = [p["payout"] for p in self.plays if p["user_id"] == user_id and p["game"] == game]
        return list(reversed(mine))[:limit]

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

    # jogos abertos (7B)
    async def open_game_of(self, connection, user_id):
        return next((g for g in self.open.values() if g.user_id == user_id), None)

    async def insert_open_game(self, connection, user_id, game, bet, now):
        from bisbo.casino.repository import OpenGameRow

        self.next_id = getattr(self, "next_id", 0) + 1
        self.open[self.next_id] = OpenGameRow(self.next_id, user_id, game, bet)
        return self.next_id

    async def take_open_game(self, connection, game_id):
        return self.open.pop(game_id, None)

    async def raise_open_game_bet(self, connection, game_id, extra):
        from dataclasses import replace

        if game_id not in self.open:
            return None
        self.open[game_id] = replace(self.open[game_id], bet=self.open[game_id].bet + extra)
        return self.open[game_id].bet

    # mesas e bolões (7D)
    async def insert_table_bet(self, connection, *, round_key, user_id, game, choice, bet, now):
        from bisbo.casino.repository import TableBetRow

        self.next_id = getattr(self, "next_id", 0) + 1
        self.table[self.next_id] = TableBetRow(self.next_id, round_key, user_id, game, choice, bet)
        return self.next_id

    async def table_bets(self, round_key, connection=None):
        return [b for b in self.table.values() if b.round_key == round_key]

    async def take_table_bets(self, connection, round_key):
        rows = [b for b in self.table.values() if b.round_key == round_key]
        for b in rows:
            del self.table[b.id]
        return rows

    async def all_table_bets(self):
        return list(self.table.values())

    async def take_table_bet(self, connection, bet_id):
        return self.table.pop(bet_id, None)

    async def insert_pool(self, connection, *, creator_id, question, options, now):
        from bisbo.casino.repository import PoolRow

        pool_id = len(self.pools) + 1
        self.pools[pool_id] = PoolRow(pool_id, creator_id, question, options, "open", None, None, None, now)
        return pool_id

    async def pool(self, pool_id, connection=None, *, for_update=False):
        return self.pools.get(pool_id)

    async def set_pool_status(self, connection, pool_id, status, *, winner_index=None, finished_at=None):
        from dataclasses import replace

        self.pools[pool_id] = replace(self.pools[pool_id], status=str(status), winner_index=winner_index)

    async def pool_bets(self, pool_id, connection=None):
        return [b for b in self.pool_bet_rows if b.pool_id == pool_id]

    async def pool_bet_of(self, connection, pool_id, user_id):
        return next((b for b in self.pool_bet_rows if b.pool_id == pool_id and b.user_id == user_id), None)

    async def insert_pool_bet(self, connection, *, pool_id, user_id, option_index, bet, now):
        from bisbo.casino.repository import PoolBetRow

        self.pool_bet_rows.append(PoolBetRow(len(self.pool_bet_rows) + 1, pool_id, user_id, option_index, bet))

    async def expired_pools(self, before):
        return [p for p in self.pools.values() if p.status in ("open", "closed") and p.created_at < before]

    async def all_open_games(self):
        return list(self.open.values())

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


def test_perda_vai_15_para_o_jackpot_e_85_para_o_bisbo():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    # Ressaca ativa: a moeda perde com certeza.
    repo.hang[(ALICE, "coinflip")] = Hangover(3, NOW + timedelta(hours=1))

    result = run(service.coinflip(ALICE, Coin.HEADS, "tudo", note="Coinflip"))

    assert result.payout == 0 and result.bet == D("1000")
    assert economy.wallets[ALICE] == 0
    assert economy.wallets[BOT] == D("850.00")
    assert repo.jackpot_amount == D("150.00")
    assert result.jackpot_share == D("150.00")
    kinds = [(c.user_id, c.kind) for c in economy.ledger]
    assert kinds == [(ALICE, EntryKind.CASINO), (BOT, EntryKind.CASINO_HOUSE)]
    assert economy.ledger[1].counterparty_id == ALICE
    assert repo.hang[(ALICE, "coinflip")].remaining == 2


def test_vitoria_disfarcada_tambem_divide_a_perda():
    service, economy, repo, _ = make_service({ALICE: "100"})
    # Procura uma semente que dê "uma cereja" (0,5×).
    for seed in range(5000):
        service._rng = random.Random(seed)
        probe_rng = random.Random(seed)
        probe_rng.randint(4, 6)  # o sorteio do tamanho do Aquecimento vem antes
        if play_slots(1.25, probe_rng).label == "one_cherry":
            break
    result = run(service.slots(ALICE, "100", note="Slots"))
    assert result.outcome.label == "one_cherry"
    assert result.payout == D("50.00")
    assert economy.wallets[ALICE] == D("50.00")
    assert repo.jackpot_amount == D("7.50")
    assert economy.wallets[BOT] == D("42.50")


def test_vitoria_na_moeda_ativa_a_ressaca():
    service, economy, repo, _ = make_service({ALICE: "100"})
    for seed in range(100):
        probe_rng = random.Random(seed)
        probe_rng.randint(4, 6)
        if play_coinflip(Coin.HEADS, 1.25, probe_rng).multiplier > 0:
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


def test_admin_ve_a_mare_e_as_derrotas_seguidas():
    from bisbo.casino.tide import Phase

    service, economy, repo, _ = make_service({ALICE: "1000"})
    repo.hang[(ALICE, "coinflip")] = Hangover(3, NOW + timedelta(hours=1))
    for _ in range(3):
        run(service.coinflip(ALICE, Coin.HEADS, "10", note="Coinflip"))
    view = run(service.house_view(ALICE))
    assert view.tide_active and view.tide.phase is Phase.WARMUP
    assert view.tide.phase_plays == 3
    assert view.tide.session_profit == D("-30.00")
    assert view.streaks == {"coinflip": 3}


# --- 7B: regras dos jogos com botões -----------------------------------------------------------------

from bisbo.casino.live import (  # noqa: E402
    MINES_CELLS,
    TICKETS,
    CellState,
    MinesBoard,
    Ticket,
    crash_multiplier_at,
    crash_point,
    crash_seconds_to,
    mines_multiplier,
    play_scratch,
    scratch_return,
)
from bisbo.casino.service import CasinoError  # noqa: E402


def test_crash_devolve_uns_90_por_cento_em_qualquer_saque():
    rng = random.Random(11)
    points = [crash_point(1.0, rng) for _ in range(100_000)]
    for target in (D("1.5"), D("2"), D("5")):
        ret = sum(float(target) for p in points if p > target) / len(points)
        assert ret == pytest.approx(0.90, abs=0.02)
    assert min(points) == D("1.00") and max(points) <= D("1000")


def test_crash_com_calor_explode_mais_cedo():
    a, b = random.Random(3), random.Random(3)
    normal = [crash_point(1.0, a) for _ in range(2000)]
    hot = [crash_point(0.6, b) for _ in range(2000)]
    assert all(h <= n for h, n in zip(hot, normal))


def test_multiplicador_do_crash_no_tempo():
    assert crash_multiplier_at(0) == D("1.00")
    assert crash_multiplier_at(6) == D("2.00")
    assert crash_seconds_to(D("2")) == pytest.approx(6.0)


def test_mines_paga_com_vantagem_e_teto():
    assert mines_multiplier(3, 0) == D("1.00")
    assert mines_multiplier(3, 1) == D("1.05")  # 20/17 × 0,9
    assert mines_multiplier(15, 5) == D("1000")


def test_campo_minado_fica_coerente():
    rng = random.Random(2)
    for _ in range(300):
        board = MinesBoard(mines=5, factor=1.0)
        order = list(range(MINES_CELLS))
        rng.shuffle(order)
        for index in order:
            if not board.reveal(index, rng) or board.finished:
                break
        board.show_mines(rng)
        mines = board.cells.count(CellState.MINE) + board.cells.count(CellState.MINE_SHOWN)
        assert mines == 5
        assert board.found <= MINES_CELLS - 5


def test_mines_com_fator_zero_explode_na_primeira():
    board = MinesBoard(mines=1, factor=0.0)
    assert board.reveal(0, random.Random(1)) is False
    assert board.exploded and board.cells[0] is CellState.MINE


@pytest.mark.parametrize("ticket", list(Ticket))
def test_raspadinha_coerente_com_o_premio(ticket):
    assert 0.65 <= scratch_return(ticket) <= 0.80
    rng = random.Random(4)
    for _ in range(3000):
        card = play_scratch(ticket, 1.0, rng)
        counts = {s: card.cells.count(s) for s in set(card.cells)}
        triples = [s for s, n in counts.items() if n >= 3]
        if card.prize is None:
            assert triples == []
        else:
            assert triples == [card.prize.symbol]
        assert len(card.cells) == 9


# --- 7B: serviço -------------------------------------------------------------------------------------


def test_jogo_aberto_tira_a_aposta_e_fecha_pagando():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    game = run(service.open_game(ALICE, "crash", "400", note="Crash"))
    assert economy.wallets[ALICE] == D("600")
    assert game.factor == pytest.approx(1.25)  # Aquecimento da maré

    # Só um jogo aberto por vez.
    with pytest.raises(CasinoError) as error:
        run(service.open_game(ALICE, "mines", "10", note="Mines"))
    assert error.value.key == "already_open"

    result = run(service.close_game(game, D("2.5"), note="Crash"))
    assert result.payout == D("1000.00")
    assert economy.wallets[ALICE] == D("1600.00")
    assert result.jackpot_share == 0
    # Fechar de novo não paga duas vezes.
    assert run(service.close_game(game, D("2.5"), note="Crash")) is None
    assert economy.wallets[ALICE] == D("1600.00")


def test_jogo_aberto_perdido_divide_15_85():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    game = run(service.open_game(ALICE, "mines", "tudo", note="Mines"))
    result = run(service.close_game(game, D("0"), note="Mines"))
    assert result.payout == 0
    assert economy.wallets[ALICE] == 0
    assert repo.jackpot_amount == D("150.00")
    assert economy.wallets[BOT] == D("850.00")
    assert repo.plays[-1]["game"] == "mines"


def test_saque_alto_no_crash_ativa_ressaca():
    service, economy, repo, _ = make_service({ALICE: "100"})
    game = run(service.open_game(ALICE, "crash", "10", note="Crash"))
    run(service.close_game(game, D("12"), note="Crash"))
    assert repo.hang[(ALICE, "crash")].remaining == 3


def test_crash_party_sem_regras_pessoais():
    service, economy, repo, _ = make_service({ALICE: "100000"})
    repo.plays.append({"user_id": ALICE, "game": "slots", "bet": D("1"), "payout": D("90000"), "now": NOW})
    game = run(service.open_game(ALICE, "crashparty", "500", note="Crash Party"))
    assert game.factor == 1.0  # nem calor, nem isca


def test_reinicio_devolve_as_apostas_abertas():
    service, economy, repo, _ = make_service({ALICE: "300", BRUNO: "50"})
    run(service.open_game(ALICE, "crash", "300", note="Crash"))
    run(service.open_game(BRUNO, "crashparty", "tudo", note="Crash Party"))
    assert economy.wallets[ALICE] == 0 and economy.wallets[BRUNO] == 0

    assert run(service.refund_open_games(lambda game: game.title())) == 2
    assert economy.wallets[ALICE] == D("300") and economy.wallets[BRUNO] == D("50")
    assert economy.ledger[-1].kind is EntryKind.CASINO_REFUND
    assert repo.open == {}


def test_raspadinha_cobra_o_preco_do_bilhete():
    service, economy, repo, _ = make_service({ALICE: "100000"})
    result = run(service.scratch(ALICE, Ticket.SILVER, note="Scratch"))
    assert result.bet == TICKETS[Ticket.SILVER].price
    assert economy.wallets[ALICE] == D("100000") - D("1000") + result.payout
    assert len(result.outcome.display) == 9


# --- 7C: Blackjack -----------------------------------------------------------------------------------

from bisbo.casino.blackjack import (  # noqa: E402
    BlackjackHand,
    Card,
    Result,
    hand_value,
    simulate_return,
)


def C(rank):
    return Card(rank, "♠")


def test_valor_da_mao_com_as():
    assert hand_value([C("A"), C("K")]) == (21, True)
    assert hand_value([C("A"), C("A"), C("9")]) == (21, True)
    assert hand_value([C("A"), C("9"), C("5")]) == (15, False)
    assert hand_value([C("K"), C("Q"), C("5")]) == (25, False)


def _hand(player, dealer, shoe, factor=1.0):
    # O baralho sai do fim da lista.
    hand = BlackjackHand(factor=factor, rng=random.Random(0), shoe=[C(r) for r in reversed(shoe)])
    hand.player = [C(r) for r in player]
    hand.dealer = [C(r) for r in dealer]
    return hand


def test_empate_a_casa_ganha():
    hand = _hand(["K", "8"], ["9", "9"], [])
    hand.stand()
    assert hand.result is Result.PUSH and hand.multiplier == 0


def test_dealer_pede_no_17_mole():
    hand = _hand(["K", "8"], ["A", "6"], ["2"])  # 17 mole → pede → 19 (você tem 18)
    hand.stand()
    assert hand_value(hand.dealer)[0] == 19
    assert hand.result is Result.LOSE


def test_dealer_estoura_e_voce_ganha_2x():
    hand = _hand(["K", "7"], ["K", "6"], ["9"])
    hand.stand()
    assert hand.result is Result.DEALER_BUST and hand.multiplier == 2


def test_estourar_perde_na_hora():
    hand = _hand(["K", "6"], ["K", "7"], ["9"])
    hand.hit()
    assert hand.result is Result.BUST


def test_calor_faz_o_dealer_escapar_de_estourar():
    # Fator 0: o dealer SEMPRE troca a carta que o faria estourar.
    hand = _hand(["K", "8"], ["K", "6"], ["9", "4"], factor=0.0)
    hand.stand()
    assert hand_value(hand.dealer)[0] == 20  # trocou o 9 pelo 4
    assert hand.result is Result.LOSE


def test_dobrar_da_uma_carta_e_para():
    hand = _hand(["6", "5"], ["K", "7"], ["K"])
    hand.double()
    assert hand.doubled and len(hand.player) == 3
    assert hand.result is Result.WIN


def test_vinte_e_um_de_cara():
    rng = random.Random(9)
    for _ in range(2000):
        hand = BlackjackHand(factor=1.0, rng=rng)
        hand.deal()
        if hand.result is Result.BLACKJACK:
            assert hand_value(hand.player)[0] == 21 and hand_value(hand.dealer)[0] != 21
            break
    else:
        pytest.fail("nenhum 21 de cara em 2000 mãos")


def test_mesa_devolve_uns_88_por_cento():
    assert simulate_return(1.0, 20_000, seed=5) == pytest.approx(0.88, abs=0.03)


def test_dobrar_tira_mais_uma_aposta_da_carteira():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    game = run(service.open_game(ALICE, "blackjack", "300", note="Blackjack"))
    doubled = run(service.raise_bet(game, note="Blackjack"))
    assert doubled.bet == D("600") and economy.wallets[ALICE] == D("400")

    # Sem saldo para dobrar de novo.
    with pytest.raises(EconomyError):
        run(service.raise_bet(doubled, note="Blackjack"))

    result = run(service.close_game(doubled, D("2"), note="Blackjack"))
    assert result.payout == D("1200.00")
    assert economy.wallets[ALICE] == D("1600.00")
    assert repo.hang[(ALICE, "blackjack")].remaining == 2


# --- 7D: Roulette, Race e Pool -------------------------------------------------------------------------

from bisbo.casino.tables import (  # noqa: E402
    POCKETS,
    RED_NUMBERS,
    ROULETTE,
    ROULETTE_MASTER,
    RouletteBet,
    encode_choice,
    parse_pool_options,
    pocket_color,
    race_steps,
    race_winner,
    roulette_return,
    roulette_wins,
    split_pot,
)


def test_roleta_tem_37_casas_18_vermelhas_18_pretas_e_o_verde():
    assert len(POCKETS) == 37 and len(RED_NUMBERS) == 18
    assert sum(pocket_color(n) == "black" for n in POCKETS) == 18
    assert pocket_color(0) == "green"


def test_zero_perde_cor_e_par_impar():
    for bet in (RouletteBet.RED, RouletteBet.BLACK, RouletteBet.EVEN, RouletteBet.ODD):
        assert not roulette_wins(bet, None, 0)
    assert roulette_wins(RouletteBet.GREEN, None, 0)
    assert roulette_wins(RouletteBet.NUMBER, 0, 0)
    assert roulette_wins(RouletteBet.EVEN, None, 2) and roulette_wins(RouletteBet.ODD, None, 3)


def test_pagamentos_das_roletas():
    assert ROULETTE.payouts[RouletteBet.RED] == D("1.5")
    assert ROULETTE.payouts[RouletteBet.NUMBER] == D("2.5")
    assert ROULETTE_MASTER.payouts[RouletteBet.EVEN] == D("1.3")
    assert ROULETTE_MASTER.payouts[RouletteBet.GREEN] == D("2")
    assert roulette_return(ROULETTE, RouletteBet.RED) == pytest.approx(18 / 37 * 1.5)


def test_corrida_justa():
    rng = random.Random(3)
    wins = [0] * 5
    for _ in range(5000):
        wins[race_winner(race_steps(rng), rng)] += 1
    assert all(800 < w < 1200 for w in wins)


def test_pote_dividido_com_10_da_casa():
    split = split_pot({1: D("100"), 2: D("300"), 3: D("50")}, {1, 3})
    assert split.payouts == {1: D("270.00"), 3: D("135.00")}
    assert split.house == D("45.00") and split.to_jackpot == 0
    nobody = split_pot({1: D("100"), 2: D("300")}, set())
    assert nobody.payouts == {} and nobody.to_jackpot == D("400")


def test_opcoes_do_bolao_uma_por_linha():
    assert parse_pool_options("Time A\n\n  Time B \nEmpate\n") == ["Time A", "Time B", "Empate"]


def test_rodada_de_roleta_paga_quem_acertou():
    service, economy, repo, _ = make_service({ALICE: "1000", BRUNO: "1000"})
    key = "roulette:teste"
    run(service.place_table_bet(round_key=key, game="roulette", user_id=ALICE,
                                choice=encode_choice(RouletteBet.RED), raw_bet="100", note="Roulette"))
    run(service.place_table_bet(round_key=key, game="roulette", user_id=BRUNO,
                                choice=encode_choice(RouletteBet.NUMBER, 17), raw_bet="100", note="Roulette"))
    assert economy.wallets[ALICE] == D("900")

    settlement = run(service.settle_roulette(key, ROULETTE, 1, note="Roulette"))  # 1 é vermelho
    by_user = {o.user_id: o for o in settlement.outcomes}
    assert by_user[ALICE].payout == D("150.00")
    assert by_user[BRUNO].payout == 0
    assert economy.wallets[ALICE] == D("1050.00")
    # Perda do Bruno (100): 15 jackpot, 85 Bisbo.
    assert repo.jackpot_amount == D("15.00") and economy.wallets[BOT] == D("85.00")
    assert repo.table == {}


def test_corrida_sem_acertos_vai_tudo_para_o_jackpot():
    service, economy, repo, _ = make_service({ALICE: "500", BRUNO: "500"})
    key = "race:teste"
    run(service.place_table_bet(round_key=key, game="race", user_id=ALICE, choice="0", raw_bet="200", note="Race"))
    run(service.place_table_bet(round_key=key, game="race", user_id=BRUNO, choice="1", raw_bet="100", note="Race"))
    settlement = run(service.settle_race(key, 4, note="Race"))
    assert all(o.payout == 0 for o in settlement.outcomes)
    assert repo.jackpot_amount == D("300")
    assert BOT not in economy.wallets or economy.wallets[BOT] == 0


def test_corrida_divide_o_pote():
    service, economy, repo, _ = make_service({ALICE: "500", BRUNO: "500"})
    key = "race:teste"
    run(service.place_table_bet(round_key=key, game="race", user_id=ALICE, choice="2", raw_bet="200", note="Race"))
    run(service.place_table_bet(round_key=key, game="race", user_id=BRUNO, choice="1", raw_bet="100", note="Race"))
    run(service.settle_race(key, 2, note="Race"))
    # Pote 300, casa 30 (4,50 jackpot / 25,50 Bisbo), Alice leva 270.
    assert economy.wallets[ALICE] == D("570.00")
    assert repo.jackpot_amount == D("4.50") and economy.wallets[BOT] == D("25.50")


def test_reinicio_devolve_apostas_das_mesas():
    service, economy, repo, _ = make_service({ALICE: "100"})
    run(service.place_table_bet(round_key="r", game="roulette", user_id=ALICE, choice="red", raw_bet="tudo", note="Roulette"))
    assert economy.wallets[ALICE] == 0
    assert run(service.refund_table_bets(lambda g: g)) == 1
    assert economy.wallets[ALICE] == D("100")


def test_bolao_completo():
    from bisbo.casino.service import CasinoError

    service, economy, repo, _ = make_service({ALICE: "1000", BRUNO: "1000", 3: "1000"})
    pool_id = run(service.create_pool(ALICE, "Quem ganha?", ["Time A", "Time B"]))

    with pytest.raises(CasinoError) as error:
        run(service.pool_bet(pool_id, ALICE, 0, "100", note="Pool"))
    assert error.value.key == "pool_creator_bet"

    run(service.pool_bet(pool_id, BRUNO, 0, "300", note="Pool"))
    run(service.pool_bet(pool_id, 3, 1, "100", note="Pool"))
    with pytest.raises(CasinoError) as error:
        run(service.pool_bet(pool_id, BRUNO, 1, "100", note="Pool"))
    assert error.value.key == "pool_already_bet"

    # Só quem criou (ou admin) define o resultado.
    with pytest.raises(CasinoError) as error:
        run(service.resolve_pool(pool_id, BRUNO, 0, is_admin=False, note="Pool"))
    assert error.value.key == "pool_not_owner"

    run(service.close_pool(pool_id, ALICE, is_admin=False))
    with pytest.raises(CasinoError):
        run(service.pool_bet(pool_id, 4, 0, "10", note="Pool"))

    run(service.resolve_pool(pool_id, ALICE, 0, is_admin=False, note="Pool"))
    # Pote 400, casa 40, Bruno leva 360.
    assert economy.wallets[BRUNO] == D("1060.00")
    assert repo.pools[pool_id].status == "resolved"


def test_bolao_cancelado_devolve_e_so_admin_cancela():
    from bisbo.casino.service import CasinoError

    service, economy, repo, _ = make_service({ALICE: "1000", BRUNO: "1000"})
    pool_id = run(service.create_pool(ALICE, "Chove amanhã?", ["Sim", "Não"]))
    run(service.pool_bet(pool_id, BRUNO, 1, "250", note="Pool"))
    with pytest.raises(CasinoError) as error:
        run(service.cancel_pool(pool_id, ALICE, is_admin=False, note="Pool"))
    assert error.value.key == "pool_not_admin"
    run(service.cancel_pool(pool_id, 77, is_admin=True, note="Pool"))
    assert economy.wallets[BRUNO] == D("1000")
    assert economy.ledger[-1].kind is EntryKind.CASINO_REFUND


def test_bolao_expira_em_7_dias():
    service, economy, repo, clock = make_service({ALICE: "10", BRUNO: "500"})
    pool_id = run(service.create_pool(ALICE, "Pergunta?", ["A", "B"]))
    run(service.pool_bet(pool_id, BRUNO, 0, "500", note="Pool"))
    clock.now = NOW + timedelta(days=6)
    assert run(service.expire_pools(note="Pool")) == []
    clock.now = NOW + timedelta(days=7, minutes=1)
    assert run(service.expire_pools(note="Pool")) == [pool_id]
    assert economy.wallets[BRUNO] == D("500")


def test_bolao_valida_pergunta_e_opcoes():
    from bisbo.casino.service import CasinoError

    service, *_ = make_service({ALICE: "0"})
    for question, options, key in (
        ("", ["A", "B"], "pool_question"),
        ("Q?", ["A"], "pool_options"),
        ("Q?", ["A", "B", "C", "D", "E", "F"], "pool_options"),
        ("Q?", ["A", "a"], "pool_options_repeated"),
        ("Q?", ["A", "x" * 61], "pool_option_size"),
    ):
        with pytest.raises(CasinoError) as error:
            run(service.create_pool(ALICE, question, options))
        assert error.value.key == key


# --- Maré e fôlego -------------------------------------------------------------------------------

from bisbo.casino import tide as tides  # noqa: E402
from bisbo.casino.tide import Phase  # noqa: E402


def _rng():
    return random.Random(1)


def test_mare_passa_pelas_4_fases():
    rng = _rng()
    t = tides.start_play(None, NOW, rng)
    assert t.phase is Phase.WARMUP and 4 <= t.phase_target <= 6 and t.sessions_today == 1

    # Aquecimento: ganha 1.000 no total.
    for i in range(t.phase_target):
        t = tides.after_play(t, D("1000") if i == 0 else D("0"), NOW, rng)
    assert t.phase is Phase.DROP and t.peak_profit == D("1000")

    # Virada: só sai quando perdeu tudo e mais um tanto igual (lucro ≤ −1.000).
    t = tides.after_play(t, D("-1500"), NOW, rng)  # lucro −500
    t = tides.after_play(t, D("-100"), NOW, rng)
    t = tides.after_play(t, D("-100"), NOW, rng)  # 3 jogadas, lucro −700: ainda não
    assert t.phase is Phase.DROP
    t = tides.after_play(t, D("-300"), NOW, rng)  # lucro −1.000
    assert t.phase is Phase.REBOUND and 3 <= t.phase_target <= 5

    for _ in range(t.phase_target):
        t = tides.after_play(t, D("50"), NOW, rng)
    assert t.phase is Phase.ABYSS
    assert tides.PHASE_FACTOR[Phase.ABYSS] == 0.7


def test_pausa_de_30_min_e_2_horas_no_abismo():
    rng = _rng()
    t = tides.start_play(None, NOW, rng)
    t = tides.after_play(t, D("10"), NOW, rng)
    # 29 minutos depois: mesma sessão.
    assert tides.start_play(t, NOW + timedelta(minutes=29), rng) is t
    # 30 minutos: sessão nova (2ª do dia, ainda com Aquecimento).
    new = tides.start_play(t, NOW + timedelta(minutes=30), rng)
    assert new.sessions_today == 2 and new.phase is Phase.WARMUP

    from dataclasses import replace

    deep = replace(t, phase=Phase.ABYSS)
    assert tides.start_play(deep, NOW + timedelta(hours=1, minutes=59), rng) is deep
    assert tides.start_play(deep, NOW + timedelta(hours=2), rng).phase is not Phase.ABYSS


def test_aquecimento_so_nas_2_primeiras_sessoes_do_dia():
    rng = _rng()
    t = None
    moment = NOW
    for expected in (Phase.WARMUP, Phase.WARMUP, Phase.DROP, Phase.DROP):
        t = tides.start_play(t, moment, rng)
        assert t.phase is expected
        t = tides.after_play(t, D("0"), moment, rng)
        moment += timedelta(minutes=40)
    # No dia seguinte (Brasília) volta a ter Aquecimento.
    tomorrow = datetime(2026, 12, 16, 15, 0, tzinfo=UTC)
    assert tides.start_play(t, tomorrow, rng).phase is Phase.WARMUP


def test_folego_contra_derrotas_seguidas():
    assert tides.count_loss_streak([D("0"), D("0"), D("5"), D("0")]) == 2
    assert tides.count_loss_streak([]) == 0
    assert tides.streak_factor(2) == 1.0
    assert tides.streak_factor(3) == 1.3
    assert tides.streak_factor(7) == 1.8


def test_jogo_aberto_atualiza_a_mare_no_fim():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    game = run(service.open_game(ALICE, "crash", "100", note="Crash"))
    assert repo.tides[ALICE].phase_plays == 0  # a sessão começou na abertura
    run(service.close_game(game, D("3"), note="Crash"))
    assert repo.tides[ALICE].phase_plays == 1
    assert repo.tides[ALICE].session_profit == D("200.00")


def test_crash_party_nao_mexe_na_mare():
    service, economy, repo, _ = make_service({ALICE: "1000"})
    game = run(service.open_game(ALICE, "crashparty", "100", note="Crash Party"))
    run(service.close_game(game, D("0"), note="Crash Party"))
    assert ALICE not in repo.tides
