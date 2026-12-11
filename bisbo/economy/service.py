"""Serviço de economia: junta as regras de dinheiro com o banco.

Taxa de 5% em depósito, saque e transferência. O valor digitado é o
total debitado; a taxa sai de dentro dele e vai para a carteira do Bisbo.
"""

import uuid
from decimal import Decimal

from bisbo.economy.models import Account, Balance, Change, EntryKind, LedgerEntry, MoveResult
from bisbo.economy.money import EconomyError, calc_fee, parse_amount
from bisbo.economy.repository import EconomyRepository

STATEMENT_PAGE_SIZE = 10


class EconomyService:
    def __init__(self, repository: EconomyRepository, bot_user_id: int):
        self._repository = repository
        self.bot_user_id = bot_user_id

    async def balance(self, user_id: int) -> Balance:
        return await self._repository.get_balance(user_id)

    # --- depósito e saque -----------------------------------------------------

    async def deposit(self, user_id: int, raw_amount: str) -> MoveResult:
        return await self._move(user_id, raw_amount, Account.WALLET, Account.BANK, EntryKind.DEPOSIT)

    async def withdraw(self, user_id: int, raw_amount: str) -> MoveResult:
        return await self._move(user_id, raw_amount, Account.BANK, Account.WALLET, EntryKind.WITHDRAW)

    async def _move(
        self,
        user_id: int,
        raw_amount: str,
        source: Account,
        target: Account,
        kind: EntryKind,
    ) -> MoveResult:
        async with self._repository.lock([user_id, self.bot_user_id]) as (connection, balances):
            available = balances[user_id].get(source)
            amount = self._checked_amount(raw_amount, available, source)
            fee, net = calc_fee(amount)

            operation = uuid.uuid4()
            changes = [
                Change(user_id, source, -amount, kind, operation, fee=fee),
                Change(user_id, target, net, kind, operation, fee=fee),
            ]
            changes += self._fee_change(fee, payer_id=user_id, operation=operation)

            await self._repository.apply(connection, changes)

        return MoveResult(amount=amount, fee=fee, net=net, source=source)

    # --- transferência ----------------------------------------------------------

    async def transfer(
        self,
        sender_id: int,
        recipient_id: int,
        source: Account,
        raw_amount: str,
    ) -> MoveResult:
        """Quem recebe ganha na mesma conta de onde o dinheiro saiu."""

        if sender_id == recipient_id:
            raise EconomyError("self_transfer")
        if recipient_id == self.bot_user_id:
            raise EconomyError("bot_transfer")

        async with self._repository.lock([sender_id, recipient_id, self.bot_user_id]) as (
            connection,
            balances,
        ):
            available = balances[sender_id].get(source)
            amount = self._checked_amount(raw_amount, available, source)
            fee, net = calc_fee(amount)

            operation = uuid.uuid4()
            changes = [
                Change(
                    sender_id, source, -amount, EntryKind.TRANSFER_OUT, operation,
                    counterparty_id=recipient_id, fee=fee,
                ),
                Change(
                    recipient_id, source, net, EntryKind.TRANSFER_IN, operation,
                    counterparty_id=sender_id, fee=fee,
                ),
            ]
            changes += self._fee_change(fee, payer_id=sender_id, operation=operation)

            await self._repository.apply(connection, changes)

        return MoveResult(amount=amount, fee=fee, net=net, source=source)

    # --- admin (temporário, até a CLI existir) ------------------------------------

    async def grant(self, user_id: int, raw_amount: str) -> Decimal:
        """Cria CP na carteira de alguém (sem taxa)."""

        async with self._repository.lock([user_id]) as (connection, _):
            amount = parse_amount(raw_amount, Decimal("0"))
            await self._repository.apply(
                connection,
                [Change(user_id, Account.WALLET, amount, EntryKind.ADMIN_GRANT, uuid.uuid4())],
            )

        return amount

    # --- extrato --------------------------------------------------------------------

    async def statement_page(self, user_id: int, page: int) -> list[LedgerEntry]:
        return await self._repository.fetch_entries(
            user_id,
            limit=STATEMENT_PAGE_SIZE,
            offset=page * STATEMENT_PAGE_SIZE,
        )

    async def statement_pages(self, user_id: int) -> int:
        total = await self._repository.count_entries(user_id)
        return max(1, -(-total // STATEMENT_PAGE_SIZE))  # divisão arredondando para cima

    # --- auxiliares -------------------------------------------------------------------

    @staticmethod
    def _checked_amount(raw_amount: str, available: Decimal, source: Account) -> Decimal:
        try:
            amount = parse_amount(raw_amount, available)
        except EconomyError as error:
            # Para a mensagem poder dizer "na carteira" ou "no banco".
            error.fields.setdefault("conta", source)
            error.fields.setdefault("saldo", available)
            raise

        if amount > available:
            raise EconomyError("insufficient", valor=amount, saldo=available, conta=source)
        return amount

    def _fee_change(self, fee: Decimal, *, payer_id: int, operation: uuid.UUID) -> list[Change]:
        if fee <= 0:
            return []
        return [
            Change(
                self.bot_user_id, Account.WALLET, fee, EntryKind.FEE, operation,
                counterparty_id=payer_id,
            )
        ]
