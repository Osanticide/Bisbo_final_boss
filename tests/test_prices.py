"""Oferta e demanda (MH3.5b) e histórico de preços (MH3.5c)."""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from bisbo.hunting import rules
from bisbo.hunting.camp import CampService
from bisbo.hunting.market import MarketService
from bisbo.hunting.prices import PriceService, demand_and_supply
from bisbo.hunting.service import HuntingService
from tests.test_economy_service import FakeRepository as FakeEconomy
from tests.test_hunting import CATALOG, FakeRepository

BOT = 999
SHELL = ("material", "chatacabra_baixo_1", 0)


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
    repo.now = None
    hunting = HuntingService(CATALOG, repo)
    camp = CampService(hunting, repo, economy, bot_user_id=BOT, clock=clock)
    market = MarketService(camp, repo, economy, clock=clock)
    prices = PriceService(repo, clock=clock)
    for uid, weapon in ((1, "charge_blade"), (2, "bow"), (3, "lance")):
        run(hunting.create(uid, weapon))
        economy.set(uid, wallet="10000")
    return prices, camp, market, hunting, repo, clock


def test_fator_anda_no_maximo_5_por_dia_e_fica_na_faixa():
    assert rules.next_factor(D(1), 0, 0) == 1
    assert rules.next_factor(D(1), 100, 0) == D("1.05")  # alvo 1,27, mas só 5% por dia
    assert rules.next_factor(D("1.28"), 1000, 0) == D("1.2970")  # perto do teto, o alvo é 1 + 30% × 1000/1010
    assert rules.next_factor(D("1.40"), 1000, 0) == D("1.30")  # nunca passa de 1,30
    assert rules.next_factor(D(1), 0, 100) == D("0.95")
    assert rules.next_factor(D("0.60"), 0, 1000) == D("0.70")  # nunca abaixo de 0,70
    assert rules.next_factor(D("1.10"), 0, 0) == D("1.05")  # sem movimento, volta para 1,00
    # O amortecedor: 2 compras contra 0 mexem pouco (alvo 1,05).
    assert rules.next_factor(D(1), 2, 0) == D("1.05")
    assert rules.next_factor(D(1), 1, 0) == D("1.0273")


def test_cada_cacador_conta_no_maximo_20():
    rows = [
        {"kind": "material", "item_key": "x", "rank": 0, "side": "demand", "user_id": 1, "quantity": 99},
        {"kind": "material", "item_key": "x", "rank": 0, "side": "demand", "user_id": 2, "quantity": 5},
        {"kind": "material", "item_key": "x", "rank": 0, "side": "supply", "user_id": 3, "quantity": -4},  # tirou mais do que pôs
    ]
    assert demand_and_supply(rows) == {("material", "x", 0): (25, 0)}


def test_procura_alta_sobe_o_preco_de_tudo(setup):
    prices, camp, market, hunting, repo, clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 30))
    run(market.create_listing(2, "chatacabra_baixo_1", 30))  # oferta 20 (teto)
    key = run(market.groups(1, "materials"))[0].key
    run(market.buy(1, key, 30))  # demanda 20 (teto)
    run(hunting.give_stock(3, "chatacabra_baixo_1", 1))
    camp._factors = {}
    assert run(camp.sell_lines(3, "materials"))[0].unit_price == 17

    assert run(prices.run_daily()) is True
    assert run(prices.run_daily()) is False  # uma vez por dia
    assert repo.factors[SHELL] == 1  # empate: não mexe

    # Mais 20 compras de outro caçador na Loja do bot: agora a procura passa a oferta.
    repo.bot_stock.append({"kind": "material", "item_key": "chatacabra_baixo_1", "rank": 0, "unit_paid": D(17),
                           "quantity": 20, "seller_id": 2})
    run(camp.bot_shop_buy(3, "material:chatacabra_baixo_1:0:17", 20))
    clock.now += timedelta(days=1)
    run(prices.run_daily())
    assert repo.factors[SHELL] == D("1.05")
    assert run(camp.sell_lines(3, "materials"))[0].unit_price == 18  # 17 × 1,05 = 17,85
    line = run(market.listable(3, "materials"))[0]
    assert market.listing_price(line) == 36


def test_tirar_anuncio_desfaz_a_oferta(setup):
    prices, _camp, market, hunting, repo, _clock = setup
    run(hunting.give_stock(2, "chatacabra_baixo_1", 10))
    run(market.create_listing(2, "chatacabra_baixo_1", 10))
    run(market.cancel(2, run(market.my_listings(2))[0].id))
    run(prices.run_daily())
    assert repo.factors[SHELL] == 1


def test_historico_de_30_dias(setup):
    prices, _camp, market, hunting, repo, clock = setup
    empty = run(prices.history(*SHELL, base_market=D(34)))
    assert len(empty.days) == 30 and empty.today == 34 and not empty.has_trades
    assert set(empty.prices) == {34}

    run(hunting.give_stock(2, "chatacabra_baixo_1", 5))
    run(market.create_listing(2, "chatacabra_baixo_1", 5))
    repo.now = clock.now
    run(market.buy(1, run(market.groups(1, "materials"))[0].key, 3))
    repo.factors[SHELL] = D("1.10")
    repo.price_hist[(*SHELL, clock.now.date() - timedelta(days=3))] = D("0.90")
    history = run(prices.history(*SHELL, base_market=D(34)))
    assert history.traded == 3 and history.volume[-1] == 3
    assert history.today == 37  # 34 × 1,10 = 37,4
    assert history.prices[-4] == 31 and history.prices[-2] == 31  # 34 × 0,90, repetido até hoje
    assert history.prices[0] == 34


def test_grafico_e_texto(setup):
    import io

    from PIL import Image

    from bisbo.hunting.emojis import icon_path
    from bisbo.ui import camp_text as ct
    from bisbo.ui import price_chart
    from tests.test_hunting import TEXTS

    prices, _camp, market, hunting, repo, clock = setup
    base = market.base_market_price(*SHELL)
    assert base == 34
    history = run(prices.history(*SHELL, base_market=base))
    assert ct.price_summary(TEXTS, "Chatacabra Shell", history).endswith("ainda sem negociações")
    png = price_chart.render(history, "Chatacabra Shell", ct.chart_labels(TEXTS, history), icon_path("chatacabra", "wilds"))
    assert Image.open(io.BytesIO(png)).size == (900, 500)

    run(hunting.give_stock(2, "chatacabra_baixo_1", 5))
    run(market.create_listing(2, "chatacabra_baixo_1", 5))
    repo.now = clock.now
    run(market.buy(1, run(market.groups(1, "materials"))[0].key, 4))
    history = run(prices.history(*SHELL, base_market=base))
    assert "4 negociados" in ct.price_summary(TEXTS, "Chatacabra Shell", history)
    price_chart.render(history, "Chatacabra Shell", ct.chart_labels(TEXTS, history))


def test_grafico_usa_fonte_com_acentos():
    from PIL import ImageFont

    from bisbo.ui import price_chart

    font = price_chart._font(15)
    assert isinstance(font, ImageFont.FreeTypeFont) and "Inter" in font.getname()[0]
    for ch in "çãéúíõâ·…":  # o subconjunto precisa ter os acentos do português
        assert font.getmask(ch).getbbox() is not None, ch
