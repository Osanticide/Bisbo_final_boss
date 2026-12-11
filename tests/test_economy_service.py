"""Testa o serviço de economia com um "banco" falso em memória."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal as D

import pytest

from bisbo.economy.models import Account, Balance, EntryKind
from bisbo.economy.money import EconomyError
from bisbo.economy.service import EconomyService

BOT = 999
ALICE = 1
BRUNO = 2


class FakeRepository:
    def __init__(self):
        self.balances: dict[int, dict[Account, D]] = {}
        self.ledger: list = []
        self.locked: list[list[int]] = []

    def set(self, user_id, wallet="0", bank="0"):
        self.balances[user_id] = {Account.WALLET: D(wallet), Account.BANK: D(bank)}

    def _ensure(self, user_id):
        self.balances.setdefault(user_id, {Account.WALLET: D("0"), Account.BANK: D("0")})

    async def get_balance(self, user_id):
        self._ensure(user_id)
        b = self.balances[user_id]
        return Balance(b[Account.WALLET], b[Account.BANK])

    @asynccontextmanager
    async def lock(self, user_ids):
        ids = sorted(set(user_ids))
        self.locked.append(ids)
        for user_id in ids:
            self._ensure(user_id)
        snapshot = {
            uid: Balance(self.balances[uid][Account.WALLET], self.balances[uid][Account.BANK])
            for uid in ids
        }
        yield None, snapshot

    async def apply(self, connection, changes):
        for change in changes:
            new = self.balances[change.user_id][change.account] + change.amount
            assert new >= 0, "saldo negativo (o CHECK do banco recusaria)"
            self.balances[change.user_id][change.account] = new
            self.ledger.append(change)

    def wallet(self, user_id):
        return self.balances[user_id][Account.WALLET]

    def bank(self, user_id):
        return self.balances[user_id][Account.BANK]


@pytest.fixture
def repo():
    return FakeRepository()


@pytest.fixture
def service(repo):
    return EconomyService(repo, bot_user_id=BOT)


def run(coro):
    return asyncio.run(coro)


def error_key(coro):
    with pytest.raises(EconomyError) as error:
        run(coro)
    return error.value


class TestDeposit:
    def test_deposita_com_taxa_para_o_bisbo(self, repo, service):
        repo.set(ALICE, wallet="100")
        result = run(service.deposit(ALICE, "100"))

        assert (result.amount, result.fee, result.net) == (D("100.00"), D("5.00"), D("95.00"))
        assert repo.wallet(ALICE) == D("0")
        assert repo.bank(ALICE) == D("95.00")
        assert repo.wallet(BOT) == D("5.00")

    def test_extrato_da_operacao(self, repo, service):
        repo.set(ALICE, wallet="100")
        run(service.deposit(ALICE, "100"))

        kinds = [(c.user_id, c.account, c.amount, c.kind) for c in repo.ledger]
        assert kinds == [
            (ALICE, Account.WALLET, D("-100.00"), EntryKind.DEPOSIT),
            (ALICE, Account.BANK, D("95.00"), EntryKind.DEPOSIT),
            (BOT, Account.WALLET, D("5.00"), EntryKind.FEE),
        ]
        assert len({c.operation_id for c in repo.ledger}) == 1
        assert repo.ledger[2].counterparty_id == ALICE

    def test_tudo_e_metade(self, repo, service):
        repo.set(ALICE, wallet="50")
        run(service.deposit(ALICE, "metade"))
        assert repo.wallet(ALICE) == D("25.00")
        run(service.deposit(ALICE, "tudo"))
        assert repo.wallet(ALICE) == D("0")

    def test_saldo_insuficiente(self, repo, service):
        repo.set(ALICE, wallet="10")
        error = error_key(service.deposit(ALICE, "10,01"))
        assert error.key == "insufficient"
        assert error.fields == {"valor": D("10.01"), "saldo": D("10"), "conta": Account.WALLET}
        assert repo.ledger == []

    def test_conta_vazia_diz_qual_conta(self, repo, service):
        repo.set(ALICE)
        error = error_key(service.deposit(ALICE, "tudo"))
        assert error.key == "empty_account"
        assert error.fields["conta"] == Account.WALLET

    def test_um_centavo_sem_taxa_nao_paga_o_bisbo(self, repo, service):
        repo.set(ALICE, wallet="0.01")
        run(service.deposit(ALICE, "0,01"))
        assert repo.bank(ALICE) == D("0.01")
        assert all(c.kind is not EntryKind.FEE for c in repo.ledger)


class TestWithdraw:
    def test_saca_do_banco_para_a_carteira(self, repo, service):
        repo.set(ALICE, bank="200")
        run(service.withdraw(ALICE, "200"))
        assert repo.bank(ALICE) == D("0")
        assert repo.wallet(ALICE) == D("190.00")
        assert repo.wallet(BOT) == D("10.00")


class TestTransfer:
    def test_recebe_na_mesma_conta_de_origem(self, repo, service):
        repo.set(ALICE, bank="100")
        run(service.transfer(ALICE, BRUNO, Account.BANK, "100"))
        assert repo.bank(ALICE) == D("0")
        assert repo.bank(BRUNO) == D("95.00")
        assert repo.wallet(BRUNO) == D("0")
        assert repo.wallet(BOT) == D("5.00")

    def test_extrato_dos_dois_lados(self, repo, service):
        repo.set(ALICE, wallet="20")
        run(service.transfer(ALICE, BRUNO, Account.WALLET, "20"))
        out, received, fee = repo.ledger
        assert (out.kind, out.counterparty_id) == (EntryKind.TRANSFER_OUT, BRUNO)
        assert (received.kind, received.counterparty_id) == (EntryKind.TRANSFER_IN, ALICE)
        assert (fee.kind, fee.user_id, fee.counterparty_id) == (EntryKind.FEE, BOT, ALICE)

    def test_trava_em_ordem_de_id(self, repo, service):
        repo.set(BRUNO, wallet="10")
        run(service.transfer(BRUNO, ALICE, Account.WALLET, "10"))
        assert repo.locked[-1] == [ALICE, BRUNO, BOT]

    def test_nao_transfere_para_si_mesmo(self, repo, service):
        repo.set(ALICE, wallet="10")
        assert error_key(service.transfer(ALICE, ALICE, Account.WALLET, "5")).key == "self_transfer"

    def test_nao_transfere_para_o_bisbo(self, repo, service):
        repo.set(ALICE, wallet="10")
        assert error_key(service.transfer(ALICE, BOT, Account.WALLET, "5")).key == "bot_transfer"

    def test_insuficiente_na_conta_escolhida(self, repo, service):
        repo.set(ALICE, wallet="0", bank="1000")
        error = error_key(service.transfer(ALICE, BRUNO, Account.WALLET, "10"))
        assert error.key == "insufficient"
        assert error.fields["conta"] == Account.WALLET


class TestGrant:
    def test_admin_da_cp_sem_taxa(self, repo, service):
        assert run(service.grant(ALICE, "1000,50")) == D("1000.50")
        assert repo.wallet(ALICE) == D("1000.50")
        assert repo.ledger[0].kind is EntryKind.ADMIN_GRANT
        assert BOT not in repo.balances or repo.wallet(BOT) == D("0")


def test_dinheiro_nunca_some_nem_aparece(repo, service):
    """Depois de várias operações, o total do servidor só muda pelo admin."""

    run(service.grant(ALICE, "500"))
    run(service.deposit(ALICE, "123,45"))
    run(service.transfer(ALICE, BRUNO, Account.BANK, "metade"))
    run(service.withdraw(BRUNO, "tudo"))
    run(service.transfer(BRUNO, ALICE, Account.WALLET, "tudo"))

    total = sum(sum(accounts.values()) for accounts in repo.balances.values())
    assert total == D("500.00")
