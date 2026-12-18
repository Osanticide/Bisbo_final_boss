"""Estruturas de dados da economia."""

import uuid
from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Mapping


class Account(StrEnum):
    WALLET = "wallet"
    BANK = "bank"


class EntryKind(StrEnum):
    DEPOSIT = "deposit"
    WITHDRAW = "withdraw"
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    FEE = "fee"
    ADMIN_GRANT = "admin_grant"
    PURCHASE = "purchase"
    SALE = "sale"  # o Bisbo recebendo o valor de uma compra
    JOB_PAY = "job_pay"  # salário de um trabalho
    REWARD = "reward"  # diária, semanal ou mensal
    CASINO = "casino"  # resultado de uma jogada (aposta − prêmio, com sinal)
    CASINO_HOUSE = "casino_house"  # o Bisbo recebendo a parte dele da perda
    JACKPOT = "jackpot"  # prêmio do sorteio do Jackpot do Bisbo
    CASINO_REFUND = "casino_refund"  # aposta devolvida (bot reiniciou com o jogo aberto)
    FORGE = "forge"  # fabricação ou upgrade na forja do /camp
    FORGE_INCOME = "forge_income"  # o Bisbo recebendo o valor da forja
    CAMP_SHOP = "camp_shop"  # compra na loja de itens do /camp
    CAMP_SHOP_INCOME = "camp_shop_income"  # o Bisbo recebendo o valor da loja de itens
    CAMP_SALE = "camp_sale"  # venda ao bot no /camp (CP criado na hora)
    BOT_SHOP = "bot_shop"  # compra na Loja do bot (o que os caçadores venderam)
    BOT_SHOP_INCOME = "bot_shop_income"  # o Bisbo recebendo o valor da Loja do bot
    MARKET_BUY = "market_buy"  # compra no mercado entre caçadores
    MARKET_SALE = "market_sale"  # venda no mercado (o vendedor recebe 90%)
    MARKET_FEE = "market_fee"  # os 10% de taxa do mercado, para o Bisbo
    PROMOTION = "promotion"  # missão de promoção do Monster Hunting
    PROMOTION_INCOME = "promotion_income"  # o Bisbo recebendo o valor da promoção
    PROMOTION_REFUND = "promotion_refund"  # metade devolvida da promoção perdida (CP criado)
    INVESTIGATION = "investigation"  # investigação do Monster Hunting
    INVESTIGATION_INCOME = "investigation_income"  # o Bisbo recebendo o valor da investigação
    TRIAL = "trial"  # Hunter Trial paga
    TRIAL_INCOME = "trial_income"  # o Bisbo recebendo o valor da Hunter Trial
    TRIAL_REWARD = "trial_reward"  # CP da Hunter Trial completada (criado na hora)


@dataclass(frozen=True, slots=True)
class Balance:
    wallet: Decimal
    bank: Decimal

    @property
    def total(self) -> Decimal:
        return self.wallet + self.bank

    def get(self, account: Account) -> Decimal:
        return self.wallet if account is Account.WALLET else self.bank


@dataclass(frozen=True, slots=True)
class Change:
    """Uma mudança de saldo a aplicar (vira uma linha no extrato)."""

    user_id: int
    account: Account
    amount: Decimal
    kind: EntryKind
    operation_id: uuid.UUID
    counterparty_id: int | None = None
    fee: Decimal | None = None
    note: str | None = None  # ex.: nome do item comprado


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    id: int
    user_id: int
    account: str
    amount: Decimal
    balance_after: Decimal
    kind: str
    counterparty_id: int | None
    fee: Decimal | None
    note: str | None
    created_at: datetime

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "LedgerEntry":
        return cls(**{field.name: record[field.name] for field in fields(cls)})


@dataclass(frozen=True, slots=True)
class MoveResult:
    """Resultado de depósito, saque ou transferência."""

    amount: Decimal  # total debitado
    fee: Decimal  # taxa do Bisbo
    net: Decimal  # o que chegou no destino
    source: Account
