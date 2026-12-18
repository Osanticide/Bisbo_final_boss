"""Mercado entre caçadores (MH3.5a) com bancos falsos em memória."""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from bisbo.economy.models import Account, EntryKind
from bisbo.hunting.camp import CampService
from bisbo.hunting.market import MarketService
from bisbo.hunting.service import HuntingError, HuntingService
from tests.test_economy_service import FakeRepository as FakeEconomy
from tests.test_hunting import CATALOG, FakeRepository

BOT = 999


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


@pytest.fixture
def setup():
    repo, economy, clock = FakeRepository(), FakeEconomy(), Clock()
    hunting = HuntingService(CATALOG, repo)
    camp = CampService(hunting, repo, economy, bot_user_id=BOT, clock=clock)
    market = MarketService(camp, repo, economy, clock=clock)
    for uid, weapon in ((1, "charge_blade"), (2, "bow"), (3, "lance")):
        run(hunting.create(uid, weapon))
        economy.set(uid)
    return market, hunting, repo, economy, clock


def test_anunciar_tira_do_inventario_a_2x(setup):
    market, hunting, repo, _economy, clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 9))
    line = run(market.listable(2, "materials"))[0]
    assert market.listing_price(line) == 34  # 17 × 2
    result = run(market.create_listing(2, "chatacabra_baixo_1", 5))
    assert (result.quantity, result.unit_price) == (5, 34)
    assert result.expires_at == clock.now + timedelta(days=7)
    assert repo.stocks[2]["chatacabra_baixo_1"] == 4
    mine = run(market.my_listings(2))
    assert [(m.name, m.quantity, m.unit_price) for m in mine] == [("Chatacabra Shell", 5, 34)]
    assert run(market.groups(2, "materials")) == []  # o próprio anúncio não aparece para comprar


def test_comprar_junta_anuncios_e_paga_cada_vendedor(setup):
    market, hunting, repo, economy, _clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 5))
    run(hunting.give_stock(3, "chatacabra_baixo_1", 4))
    run(market.create_listing(2, "chatacabra_baixo_1", 5))
    run(market.create_listing(3, "chatacabra_baixo_1", 4))

    group = run(market.groups(1, "materials"))[0]
    assert (group.available, group.unit_price, group.sellers) == (9, 34, ((2, 5), (3, 4)))

    economy.set(1, wallet="100", bank="1000")
    purchase = run(market.buy(1, group.key, 7))  # 5 do mais antigo (2) e 2 do outro (3)
    assert purchase.total == 238
    assert [(s.seller_id, s.quantity, s.received) for s in purchase.sales] == [(2, 5, D("153.00")), (3, 2, D("61.20"))]
    assert repo.stocks[1]["chatacabra_baixo_1"] == 7
    assert economy.bank(1) == 1000 - 238 and economy.wallet(1) == 100  # a carteira não cobria: banco
    assert economy.wallet(2) == D("153.00") and economy.wallet(3) == D("61.20")
    assert economy.wallet(BOT) == D("17.00") + D("6.80")  # os 10%
    kinds = [c.kind for c in economy.ledger]
    assert kinds.count(EntryKind.MARKET_BUY) == 2 and kinds.count(EntryKind.MARKET_FEE) == 2
    sale = next(c for c in economy.ledger if c.kind == EntryKind.MARKET_SALE and c.user_id == 3)
    assert (sale.counterparty_id, sale.fee, sale.note) == (1, D("6.80"), "2× Chatacabra Shell")

    left = run(market.groups(1, "materials"))[0]
    assert (left.available, left.sellers) == (2, ((3, 2),))
    with pytest.raises(HuntingError) as error:
        run(market.buy(1, group.key, 3))
    assert error.value.key == "market_not_enough" and error.value.fields["tem"] == 2


def test_carteira_e_banco_se_dividem_entre_vendedores(setup):
    market, hunting, _repo, economy, _clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 1))
    run(hunting.give_stock(3, "chatacabra_baixo_1", 1))
    run(market.create_listing(2, "chatacabra_baixo_1", 1))
    run(market.create_listing(3, "chatacabra_baixo_1", 1))
    economy.set(1, wallet="50", bank="20")  # 68 CP: nem a carteira nem o banco sozinhos
    run(market.buy(1, run(market.groups(1, "materials"))[0].key, 2))
    buys = [(c.account, c.amount, c.counterparty_id) for c in economy.ledger if c.kind == EntryKind.MARKET_BUY]
    assert buys == [(Account.WALLET, -34, 2), (Account.WALLET, -16, 3), (Account.BANK, -18, 3)]


def test_equipamento_no_mercado(setup):
    market, hunting, repo, economy, _clock = setup
    run(hunting.give_equipment(2, "weapon:chatacabra_baixo_hammer", 1))
    line = run(market.listable(2, "equipment"))[0]
    run(market.create_listing(2, line.key, 1))
    assert not any(e.item_key == "chatacabra_baixo_hammer" for e in repo.equipment.values())
    group = run(market.groups(1, "equipment"))[0]
    assert (group.name, group.rank, group.unit_price) == ("Chata Clobberer I", 1, 510)
    economy.set(1, wallet="600")
    run(market.buy(1, group.key, 1))
    assert any(e.item_key == "chatacabra_baixo_hammer" and e.user_id == 1 for e in repo.equipment.values())


def test_limite_de_10_anuncios(setup):
    market, hunting, *_ = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 11))
    for _ in range(10):
        run(market.create_listing(2, "chatacabra_baixo_1", 1))
    with pytest.raises(HuntingError) as error:
        run(market.create_listing(2, "chatacabra_baixo_1", 1))
    assert error.value.key == "market_full"


def test_tirar_e_vencer_devolvem_o_item(setup):
    market, hunting, repo, _economy, clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 6))
    run(market.create_listing(2, "chatacabra_baixo_1", 3))
    run(market.create_listing(2, "chatacabra_baixo_1", 3))
    first, second = run(market.my_listings(2))
    returned = run(market.cancel(2, first.id))
    assert (returned.name, returned.quantity) == ("Chatacabra Shell", 3)
    assert repo.stocks[2]["chatacabra_baixo_1"] == 3
    with pytest.raises(HuntingError):
        run(market.cancel(1, second.id))  # não é dele

    clock.now += timedelta(days=7)
    assert run(market.groups(1, "materials")) == []  # vencido não aparece
    returned = run(market.expire())
    assert [(r.seller_id, r.quantity) for r in returned] == [(2, 3)]
    assert repo.stocks[2]["chatacabra_baixo_1"] == 6 and repo.listings == {}


def test_sem_cp_nada_muda(setup):
    market, hunting, _repo, economy, _clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 2))
    run(market.create_listing(2, "chatacabra_baixo_1", 2))
    economy.set(1, wallet="10")
    key = run(market.groups(1, "materials"))[0].key
    with pytest.raises(HuntingError) as error:
        run(market.buy(1, key, 2))
    assert error.value.key == "forge_no_cp"
    assert run(market.groups(1, "materials"))[0].available == 2 and economy.ledger == []
    with pytest.raises(HuntingError):
        run(market.buy(1, "lixo", 1))


def test_textos_do_mercado(setup):
    from bisbo.economy.models import Balance
    from bisbo.ui import camp_text as ct
    from tests.test_hunting import TEXTS

    market, hunting, _repo, economy, _clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 5))
    run(hunting.give_stock(3, "chatacabra_baixo_1", 4))
    line = run(market.listable(2, "materials"))[0]
    assert ct.market_sell_option(TEXTS, CATALOG, line, market.listing_price(line)) == (
        "Chatacabra Shell · você tem 5", "34 CP cada no mercado · material 1"
    )
    assert "você recebe **153 CP**" in ct.market_sell_summary(TEXTS, line, D(34), 5, 10)
    run(market.create_listing(2, "chatacabra_baixo_1", 5))
    run(market.create_listing(3, "chatacabra_baixo_1", 4))
    group = run(market.groups(1, "materials"))[0]
    assert ct.market_option(TEXTS, CATALOG, group) == ("Chatacabra Shell · 9 à venda", "34 CP cada · material 1")
    names = {2: "Ana"}.get
    assert ct.sellers_line(TEXTS, group, names) == "À venda por: Ana (5) e alguém (4)"
    assert "Faltam **38 CP**" in ct.market_buy_summary(TEXTS, group, 3, Balance(D(64), D(0)))
    mine = run(market.my_listings(2))
    assert "vence <t:" in ct.mine_lines(TEXTS, mine)
    economy.set(1, wallet="100")
    sale = run(market.buy(1, group.key, 2)).sales[0]
    assert "Você recebeu **61,20 CP**" in ct.dm_sold(TEXTS, "Chatacabra Shell", sale, "Bia")
