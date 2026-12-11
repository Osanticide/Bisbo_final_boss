"""Cores: regras, catálogo e serviço (com bancos falsos em memória)."""

import asyncio
from decimal import Decimal as D

import pytest

from bisbo.catalog import CatalogError, ColorCatalog, PaletteColor, load_colors
from bisbo.colors.repository import OwnedColorRow
from bisbo.colors.rules import ColorError, format_hex, normalize_color_name, parse_hex
from bisbo.colors.service import ColorService
from bisbo.economy.models import EntryKind
from tests.test_economy_service import FakeRepository as FakeEconomy

BOT = 999
ALICE = 1


def run(coro):
    return asyncio.run(coro)


# --- regras ------------------------------------------------------------------------------


class TestParseHex:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("#FF8800", 0xFF8800),
            ("ff8800", 0xFF8800),
            ("  #e0115f ", 0xE0115F),
            ("#F80", 0xFF8800),
            ("abc", 0xAABBCC),
            ("#FFFFFF", 0xFFFFFF),
        ],
    )
    def test_formatos_aceitos(self, text, expected):
        assert parse_hex(text) == expected

    @pytest.mark.parametrize("text", ["#000000", "000", "#000"])
    def test_preto_vira_010101(self, text):
        assert parse_hex(text) == 0x010101

    @pytest.mark.parametrize("text", ["", "#", "#12345", "#GGGGGG", "laranja", "#FF88001", "rgb(1,2,3)"])
    def test_invalidos(self, text):
        with pytest.raises(ColorError) as error:
            parse_hex(text)
        assert error.value.key == "invalid_hex"

    def test_format_hex(self):
        assert format_hex(0xFF8800) == "#FF8800"
        assert format_hex(1) == "#000001"


class TestColorName:
    def test_limpa_espacos_e_quebras(self):
        assert normalize_color_name("  Pôr   do\nSol ") == "Pôr do Sol"

    def test_32_caracteres(self):
        assert len(normalize_color_name("x" * 32)) == 32

    @pytest.mark.parametrize("text", ["", "   ", "x" * 33])
    def test_invalidos(self, text):
        with pytest.raises(ColorError) as error:
            normalize_color_name(text)
        assert error.value.key == "invalid_name"


# --- catálogo ----------------------------------------------------------------------------


def write(tmp_path, content):
    path = tmp_path / "colors.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_catalogo_do_projeto():
    catalog = load_colors()
    assert catalog.palette_price == D("500.00")
    assert catalog.custom_price == D("1500.00")
    assert len(catalog.shop_colors()) >= 10


def test_catalogo_minimo(tmp_path):
    path = write(
        tmp_path,
        'preco_paleta = 500\npreco_livre = 1500\n[cores.a]\nnome = "A"\ncodigo = "#112233"\n'
        '[cores.b]\nnome = "B"\ncodigo = "#000000"\nna_loja = false\n',
    )
    catalog = load_colors(path)
    assert catalog.get("a").value == 0x112233
    assert catalog.get("b").value == 0x010101
    assert [c.key for c in catalog.shop_colors()] == ["a"]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('preco_livre = 1\n[cores.a]\nnome = "A"\ncodigo = "#111111"\n', "falta preco_paleta"),
        ('preco_paleta = 1\npreco_livre = 1\n[cores.a]\nnome = "A"\ncodigo = "azul"\n', "codigo inválido"),
        ('preco_paleta = 1\npreco_livre = 1\n[cores.a]\ncodigo = "#111111"\n', "falta o nome"),
        (
            'preco_paleta = 1\npreco_livre = 1\n[cores.a]\nnome = "A"\ncodigo = "#111111"\n'
            '[cores.b]\nnome = "B"\ncodigo = "#111111"\n',
            "mesmo código",
        ),
        ('preco_paleta = 1\npreco_livre = 1\n[cores.a]\nnome = "' + "x" * 33 + '"\ncodigo = "#111111"\n', "32"),
    ],
)
def test_erros_no_catalogo(tmp_path, content, message):
    with pytest.raises(CatalogError, match=message):
        load_colors(write(tmp_path, content))


# --- serviço -----------------------------------------------------------------------------

CATALOG = ColorCatalog(
    D("500"),
    D("1500"),
    [
        PaletteColor("rubi", "Rubi", 0xE0115F, True),
        PaletteColor("ouro", "Ouro", 0xFFC72C, True),
        PaletteColor("velha", "Velha", 0x123456, False),
    ],
)


class FakeColors:
    def __init__(self):
        self.owned: dict[int, list[OwnedColorRow]] = {}
        self.current: dict[int, int | None] = {}

    async def list_owned(self, user_id):
        return list(self.owned.get(user_id, []))

    async def owned_values(self, user_id):
        return {row.value for row in self.owned.get(user_id, [])}

    async def owns_value(self, connection, user_id, value):
        return value in await self.owned_values(user_id)

    async def owns_value_now(self, user_id, value):
        return await self.owns_value(None, user_id, value)

    async def add(self, connection, user_id, *, color_key, name, value, source):
        assert value not in await self.owned_values(user_id), "UNIQUE (user_id, value)"
        self.owned.setdefault(user_id, []).append(OwnedColorRow(color_key, name, value, source))

    async def set_current(self, user_id, value):
        self.current[user_id] = value


@pytest.fixture
def economy():
    return FakeEconomy()


@pytest.fixture
def colors():
    return FakeColors()


@pytest.fixture
def service(economy, colors):
    return ColorService(CATALOG, colors, economy, bot_user_id=BOT)


class TestBuy:
    def test_compra_da_paleta(self, economy, colors, service):
        economy.set(ALICE, wallet="600")
        bought = run(service.buy_palette(ALICE, "rubi"))
        assert (bought.name, bought.value, bought.price) == ("Rubi", 0xE0115F, D("500"))
        assert economy.wallet(ALICE) == D("100")
        assert economy.wallet(BOT) == D("500")
        assert colors.owned[ALICE][0].source == "palette"
        purchase, sale = economy.ledger
        assert purchase.note == "Rubi #E0115F"
        assert sale.kind is EntryKind.SALE

    def test_cor_livre_paga_1500_mesmo_igual_a_paleta(self, economy, colors, service):
        economy.set(ALICE, wallet="2000")
        request = run(service.prepare_custom(ALICE, "#e0115f", "Meu Rubi"))
        bought = run(service.buy_custom(ALICE, request))
        assert (bought.name, bought.price) == ("Meu Rubi", D("1500"))
        assert economy.wallet(ALICE) == D("500")
        assert colors.owned[ALICE][0].color_key is None

    def test_nao_compra_cor_que_ja_tem_pelo_codigo(self, economy, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy_palette(ALICE, "rubi"))
        with pytest.raises(ColorError) as error:
            run(service.prepare_custom(ALICE, "E0115F", "Outro nome"))
        assert (error.value.key, error.value.fields) == ("already_owned", {"codigo": "#E0115F"})
        with pytest.raises(ColorError):
            run(service.buy_palette(ALICE, "rubi"))
        assert economy.wallet(ALICE) == D("4500")

    def test_cor_livre_repetida(self, economy, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy_custom(ALICE, run(service.prepare_custom(ALICE, "#abcdef", "A"))))
        with pytest.raises(ColorError) as error:
            run(service.prepare_custom(ALICE, "#ABCDEF", "B"))
        assert error.value.key == "already_owned"

    def test_confirmacao_aberta_em_duas_janelas(self, economy, service):
        """Prepara duas vezes antes de comprar: a segunda compra é barrada."""

        economy.set(ALICE, wallet="5000")
        first = run(service.prepare_custom(ALICE, "#abcdef", "A"))
        second = run(service.prepare_custom(ALICE, "#abcdef", "B"))
        run(service.buy_custom(ALICE, first))
        with pytest.raises(ColorError):
            run(service.buy_custom(ALICE, second))
        assert economy.wallet(ALICE) == D("3500")

    def test_sem_dinheiro(self, economy, service):
        economy.set(ALICE, wallet="100", bank="300")
        with pytest.raises(ColorError) as error:
            run(service.buy_palette(ALICE, "rubi"))
        assert error.value.key == "insufficient"
        assert economy.ledger == []

    @pytest.mark.parametrize("key", ["velha", "nao_existe"])
    def test_nao_esta_a_venda(self, economy, service, key):
        economy.set(ALICE, wallet="5000")
        with pytest.raises(ColorError) as error:
            run(service.buy_palette(ALICE, key))
        assert error.value.key == "not_for_sale"


class TestInventory:
    def test_lista_numerada_escolher_e_voltar_ao_padrao(self, economy, colors, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy_palette(ALICE, "ouro"))
        run(service.buy_custom(ALICE, run(service.prepare_custom(ALICE, "#ff8800", "Pôr do Sol"))))

        owned = run(service.owned(ALICE))
        assert [(c.number, c.name, c.is_custom) for c in owned] == [
            (1, "Ouro", False),
            (2, "Pôr do Sol", True),
        ]

        assert run(service.equip(ALICE, 2)).value == 0xFF8800
        assert colors.current[ALICE] == 0xFF8800
        assert run(service.equip(ALICE, 0)) is None
        assert colors.current[ALICE] is None

    @pytest.mark.parametrize("number", [1, -1])
    def test_numero_invalido(self, service, number):
        with pytest.raises(ColorError) as error:
            run(service.equip(ALICE, number))
        assert error.value.key == "invalid_number"

    def test_loja_marca_as_que_ja_tem(self, economy, service):
        economy.set(ALICE, wallet="5000")
        run(service.buy_custom(ALICE, run(service.prepare_custom(ALICE, "#FFC72C", "Igual ao ouro"))))
        status = {e.color.key: e.owned for e in run(service.shop_entries(ALICE))}
        assert status == {"rubi": False, "ouro": True}
