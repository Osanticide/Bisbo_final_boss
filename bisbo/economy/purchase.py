"""Pagamento de compras da loja (títulos, cores e o que vier depois).

Pagamento: carteira; se não der, banco; se não der, os dois juntos.
O valor vai para a carteira do Bisbo.
"""

import uuid
from decimal import Decimal

from bisbo.economy.models import Account, Balance, Change, EntryKind
from bisbo.economy.money import plan_payment


def purchase_changes(
    *,
    buyer_id: int,
    bot_user_id: int,
    balance: Balance,
    price: Decimal,
    note: str,
    kind: EntryKind = EntryKind.PURCHASE,
    income_kind: EntryKind = EntryKind.SALE,
) -> list[Change]:
    """Mudanças de saldo de uma compra. Levanta EconomyError se não der.

    kind e income_kind: o tipo no extrato de quem paga e do Bisbo (a forja tem os seus).
    """

    from_wallet, from_bank = plan_payment(balance.wallet, balance.bank, price)
    operation = uuid.uuid4()

    changes = [
        Change(
            buyer_id, account, -amount, kind, operation,
            counterparty_id=bot_user_id, note=note,
        )
        for account, amount in ((Account.WALLET, from_wallet), (Account.BANK, from_bank))
        if amount > 0
    ]
    changes.append(
        Change(
            bot_user_id, Account.WALLET, price, income_kind, operation,
            counterparty_id=buyer_id, note=note,
        )
    )
    return changes
