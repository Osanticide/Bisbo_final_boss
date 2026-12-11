"""Testa o serviço de títulos com bancos falsos em memória."""

import asyncio
from decimal import Decimal as D

import pytest

from bisbo.catalog import Title, TitleCatalog
from bisbo.economy.models import Account, EntryKind
from bisbo.economy.money import EconomyError, plan_payment
from bisbo.titles.repository import OwnedTitleRow
from bisbo.titles.service import ShopStatus, TitleError, TitleService
from tests.test_economy_service import FakeRepository as FakeEconomy

BOT = 999
ALICE = 1


def title(key, *, price=None, level=None, in_shop=True):
    return Title(
        key=key, name=key.upper(), description="", price=price and D(price), level=level,
        in_shop=in_shop,
    )


CATALOG = TitleCatalog(
    [
        title("barato", price="500"),
        title("caro", price="1000"),
        title("escondido", price="100", in_shop=False),
        title("n10", level=10),
        title("n20", level=20),
    ]
)


class FakeTitles:
    def __init__(self):
        self.owned: dict[int, list[tuple[str, str]]] = {}
        self.equipped: dict[int, str | None] = {}

    async def list_owned(self, user_id):
        return [OwnedTitleRow(key, source, None) for key, source in self.owned.get(user_id, [])]

    async def owned_keys(self, user_id):
        return {key for key, _ in self.owned.get(user_id, [])}

    async def owns(self, connection, user_id, key):
        return key in await self.owned_keys(user_id)

    async def add(self, connection, user_id, key, source):
        if key in await self.owned_keys(user_id):
            return False
        self.owned.setdefault(user_id, []).append((key, source))
        return True

    async def add_level_title(self, user_id, key):
        return await self.add(None, user_id, key, "level")

    async def set_equipped(self, user_id, key):
        self.equipped[user_id] = key


@pytest.fixture
def economy():
    return FakeEconomy()


@pytest.fixture
def titles():
    return FakeTitles()


@pytest.fixture
def service(economy, titles):
    return TitleService(CATALOG, titles, economy, bot_user_id=BOT)


def run(coro):
    return asyncio.run(coro)


class TestPlanPayment:
    def test_carteira_cobre(self):
        assert plan_payment(D("600"), D("0"), D("500")) == (D("500"), D("0"))

    def test_carteira_nao_cobre_banco_cobre(self):
        assert plan_payment(D("300"), D("1000"), D("500")) == (D("0"), D("500"))

    def test_so_os_dois_juntos_cobrem(self):
        assert plan_payment(D("300"), D("250"), D("500")) == (D("300"), D("200"))

    def test_nem_juntos(self):
        with pytest.raises(EconomyError):
            plan_payment(D("100"), D("100"), D("500"))


class TestBuy:
    def test_compra_paga_o_bisbo_e_vai_pro_inventario(self, economy, titles, service):
        economy.set(ALICE, wallet="600")
        bought = run(service.buy(ALICE, "barato"))

        assert bought.key == "barato"
        assert economy.wallet(ALICE) == D("100")
        assert economy.wallet(BOT) == D("500")
        assert titles.owned[ALICE] == [("barato", "purchase")]

        purchase, sale = economy.ledger
        assert (purchase.kind, purchase.amount, purchase.note) == (EntryKind.PURCHASE, D("-500"), "BARATO")
        assert (sale.kind, sale.user_id, sale.counterparty_id) == (EntryKind.SALE, BOT, ALICE)

    def test_compra_juntando_carteira_e_banco(self, economy, service):
        economy.set(ALICE, wallet="300", bank="250")
        run(service.buy(ALICE, "barato"))
        assert economy.wallet(ALICE) == D("0")
        assert economy.bank(ALICE) == D("50")
        accounts = [(c.account, c.amount) for c in economy.ledger if c.user_id == ALICE]
        assert accounts == [(Account.WALLET, D("-300")), (Account.BANK, D("-200"))]

    def test_sem_dinheiro(self, economy, service):
        economy.set(ALICE, wallet="100", bank="100")
        with pytest.raises(TitleError) as error:
            run(service.buy(ALICE, "barato"))
        assert error.value.key == "insufficient"
        assert error.value.fields == {"preco": D("500"), "carteira": D("100"), "banco": D("100")}
        assert economy.ledger == []

    def test_nao_compra_duas_vezes(self, economy, service):
        economy.set(ALICE, wallet="2000")
        run(service.buy(ALICE, "barato"))
        with pytest.raises(TitleError) as error:
            run(service.buy(ALICE, "barato"))
        assert error.value.key == "already_owned"
        assert economy.wallet(ALICE) == D("1500")

    @pytest.mark.parametrize("key", ["n10", "escondido", "nao_existe"])
    def test_nao_esta_a_venda(self, economy, service, key):
        economy.set(ALICE, wallet="5000")
        with pytest.raises(TitleError) as error:
            run(service.buy(ALICE, key))
        assert error.value.key == "not_for_sale"


class TestLevelTitles:
    def test_ganha_os_que_faltam_e_devolve_so_os_novos(self, titles, service):
        assert [t.key for t in run(service.grant_level_titles(ALICE, 10))] == ["n10"]
        assert run(service.grant_level_titles(ALICE, 15)) == []
        assert [t.key for t in run(service.grant_level_titles(ALICE, 25))] == ["n20"]
        assert titles.owned[ALICE] == [("n10", "level"), ("n20", "level")]

    def test_pular_niveis_da_os_dois_em_ordem(self, titles, service):
        assert [t.key for t in run(service.grant_level_titles(ALICE, 20))] == ["n10", "n20"]


class TestInventoryAndEquip:
    def test_numeracao_pela_ordem_que_conseguiu(self, economy, titles, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy(ALICE, "caro"))
        run(service.grant_level_titles(ALICE, 10))
        run(service.buy(ALICE, "barato"))
        owned = run(service.owned(ALICE))
        assert [(o.number, o.key) for o in owned] == [(1, "caro"), (2, "n10"), (3, "barato")]

    def test_equipar_e_tirar(self, economy, titles, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy(ALICE, "barato"))
        assert run(service.equip(ALICE, 1)).key == "barato"
        assert titles.equipped[ALICE] == "barato"
        assert run(service.equip(ALICE, 0)) is None
        assert titles.equipped[ALICE] is None

    @pytest.mark.parametrize("number", [2, -1, 99])
    def test_numero_invalido(self, economy, service, number):
        economy.set(ALICE, wallet="5000")
        run(service.buy(ALICE, "barato"))
        with pytest.raises(TitleError) as error:
            run(service.equip(ALICE, number))
        assert error.value.key == "invalid_number"

    def test_titulo_apagado_do_catalogo(self, titles, service):
        titles.owned[ALICE] = [("sumiu", "purchase")]
        owned = run(service.owned(ALICE))
        assert owned[0].title is None
        with pytest.raises(TitleError) as error:
            run(service.equip(ALICE, 1))
        assert error.value.key == "title_gone"


def test_status_na_loja(economy, titles, service):
    economy.set(ALICE, wallet="5000")
    run(service.buy(ALICE, "barato"))
    run(service.grant_level_titles(ALICE, 10))
    status = {e.title.key: e.status for e in run(service.shop_entries(ALICE))}
    assert status == {
        "barato": ShopStatus.OWNED,
        "caro": ShopStatus.BUYABLE,
        "n10": ShopStatus.OWNED,
        "n20": ShopStatus.LOCKED,
    }
