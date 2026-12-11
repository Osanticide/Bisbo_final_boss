"""Regras de dinheiro (CP), sem depender do Discord nem do banco.

- Valores sempre em Decimal com 2 casas (nunca float).
- Entrada aceita: números inteiros (10), com vírgula (10,50) ou ponto
  (10.50) para os centavos, sem separador de milhar; ou as palavras
  "tudo" e "metade".
- Taxa de 5%: sai de dentro do valor digitado (o valor é o total debitado).
"""

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
FEE_RATE = Decimal("0.05")
MAX_AMOUNT = Decimal("999999999999.99")  # limite da coluna NUMERIC(14, 2)

ALL_WORDS = frozenset({"tudo"})
HALF_WORDS = frozenset({"metade"})

_NUMBER = re.compile(r"^\d+(?:[.,]\d{1,2})?$")


class EconomyError(Exception):
    """Erro esperado numa operação de economia.

    key é o nome do texto em economy.toml ([errors]); fields são os dados
    usados para preencher a mensagem.
    """

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


def to_money(value: Decimal | int | str) -> Decimal:
    """Converte para Decimal com 2 casas (arredonda para baixo)."""

    if isinstance(value, float):
        raise TypeError("Valores em CP não podem ser float.")

    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"Valor inválido: {value!r}") from None

    if not amount.is_finite():
        raise ValueError(f"Valor inválido: {value!r}")

    return amount.quantize(CENT, rounding=ROUND_DOWN)


def parse_amount(text: str, available: Decimal) -> Decimal:
    """Lê o valor digitado. available é o saldo da conta de origem."""

    raw = text.strip().lower()

    if raw in ALL_WORDS or raw in HALF_WORDS:
        available = to_money(available)
        if available < CENT:
            raise EconomyError("empty_account")
        if raw in ALL_WORDS:
            return available
        half = (available / 2).quantize(CENT, rounding=ROUND_DOWN)
        if half < CENT:
            raise EconomyError("below_minimum")
        return half

    if not _NUMBER.match(raw):
        raise EconomyError("invalid_amount")

    amount = Decimal(raw.replace(",", ".")).quantize(CENT)

    if amount > MAX_AMOUNT:
        raise EconomyError("invalid_amount")
    if amount < CENT:
        raise EconomyError("below_minimum")

    return amount


def calc_fee(amount: Decimal) -> tuple[Decimal, Decimal]:
    """Devolve (taxa, líquido). A taxa sai de dentro do valor."""

    fee = (amount * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
    net = amount - fee

    if net < CENT:
        raise EconomyError("fee_too_high")

    return fee, net


def format_money(value: Decimal | int | str) -> str:
    """1234.5 -> '1.234,50 CP'"""

    amount = to_money(value)
    text = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} CP"


def format_signed(value: Decimal) -> str:
    """Com sinal: '+10,00 CP' ou '−10,00 CP'."""

    sign = "+" if value >= 0 else "−"
    return f"{sign}{format_money(abs(value))}"


def plan_payment(wallet: Decimal, bank: Decimal, price: Decimal) -> tuple[Decimal, Decimal]:
    """De onde sai o pagamento de uma compra: (da carteira, do banco).

    1. Se a carteira cobre, sai tudo da carteira.
    2. Senão, se o banco cobre, sai tudo do banco.
    3. Senão, se os dois juntos cobrem, esvazia a carteira e o resto sai do banco.
    """

    if wallet >= price:
        return price, ZERO
    if bank >= price:
        return ZERO, price
    if wallet + bank >= price:
        return wallet, price - wallet

    raise EconomyError("insufficient_total", valor=price)
