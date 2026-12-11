from decimal import Decimal as D

import pytest

from bisbo.economy.money import (
    EconomyError,
    calc_fee,
    format_money,
    format_signed,
    parse_amount,
    to_money,
)


class TestParseAmount:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("10", D("10.00")),
            ("10,5", D("10.50")),
            ("10,50", D("10.50")),
            ("10.50", D("10.50")),
            (" 7 ", D("7.00")),
            ("0,01", D("0.01")),
        ],
    )
    def test_numeros(self, text, expected):
        assert parse_amount(text, D("0")) == expected

    def test_tudo(self):
        assert parse_amount("tudo", D("123.45")) == D("123.45")
        assert parse_amount("TUDO", D("1")) == D("1.00")

    def test_metade_arredonda_para_baixo(self):
        assert parse_amount("metade", D("100")) == D("50.00")
        assert parse_amount("metade", D("0.03")) == D("0.01")

    def test_palavra_com_conta_vazia(self):
        with pytest.raises(EconomyError) as error:
            parse_amount("tudo", D("0"))
        assert error.value.key == "empty_account"

    def test_metade_de_um_centavo(self):
        with pytest.raises(EconomyError) as error:
            parse_amount("metade", D("0.01"))
        assert error.value.key == "below_minimum"

    @pytest.mark.parametrize(
        "text", ["", "abc", "-5", "1.500", "1.234,56", "10,555", "1e5", "10 cp", "metade!"]
    )
    def test_invalidos(self, text):
        with pytest.raises(EconomyError) as error:
            parse_amount(text, D("1000"))
        assert error.value.key == "invalid_amount"

    def test_zero_e_abaixo_do_minimo(self):
        with pytest.raises(EconomyError) as error:
            parse_amount("0", D("10"))
        assert error.value.key == "below_minimum"

    def test_acima_do_limite_da_coluna(self):
        with pytest.raises(EconomyError):
            parse_amount("1000000000000", D("0"))


class TestFee:
    @pytest.mark.parametrize(
        ("amount", "fee", "net"),
        [
            (D("100.00"), D("5.00"), D("95.00")),
            (D("10.00"), D("0.50"), D("9.50")),
            (D("0.10"), D("0.01"), D("0.09")),  # 0,005 arredonda para cima
            (D("0.01"), D("0.00"), D("0.01")),
            (D("33.33"), D("1.67"), D("31.66")),
        ],
    )
    def test_taxa_sai_de_dentro_do_valor(self, amount, fee, net):
        assert calc_fee(amount) == (fee, net)
        assert fee + net == amount


class TestFormat:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (D("0"), "0,00 CP"),
            (D("10.5"), "10,50 CP"),
            (D("1234.56"), "1.234,56 CP"),
            (D("1000000"), "1.000.000,00 CP"),
            (5, "5,00 CP"),
        ],
    )
    def test_formato_brasileiro(self, value, expected):
        assert format_money(value) == expected

    def test_com_sinal(self):
        assert format_signed(D("10")) == "+10,00 CP"
        assert format_signed(D("-1234.5")) == "−1.234,50 CP"

    def test_float_nao_e_aceito(self):
        with pytest.raises(TypeError):
            to_money(10.5)
