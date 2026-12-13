"""Testa as regras e o serviço de trabalho (banco falso em memória)."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from bisbo.catalog import Job, JobCatalog, load_jobs
from bisbo.economy.models import Account, Balance, EntryKind
from bisbo.jobs import rules
from bisbo.jobs.repository import ContractRow, JobProgressRow
from bisbo.jobs.service import JobError, JobService
from bisbo.profiles.leveling import apply_xp

ALICE = 1
START = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


# --- regras -----------------------------------------------------------------------------


def test_salario_nivel_1_e_o_base_vezes_coeficiente():
    assert rules.work_pay(D("1"), 1) == D("1200.00")
    assert rules.work_pay(D("1.10"), 1) == D("1320.00")


def test_salario_sobe_15_por_cento_e_25_extra_a_cada_5_niveis():
    assert rules.work_pay(D("1"), 2) == D("1380.00")
    assert rules.work_pay(D("1"), 5) == D("2098.80")
    # nível 6: 1,15^5 × 1,25
    assert rules.work_pay(D("1"), 6) == D("3017.03")


def test_xp_de_profissao_e_20_por_cento_do_salario():
    assert rules.profession_xp_for(D("1200.00")) == 240
    assert rules.profession_xp_for(D("1380.99")) == 276


def test_xp_de_profissao_sobe_varios_niveis_e_sobra():
    progress = rules.apply_profession_xp(1, 900, 2200)  # 3100: 1000 (n1) + 2000 (n2) + 100
    assert (progress.level, progress.xp, progress.levels_gained) == (3, 100, 2)


def test_xp_social_3_no_nivel_1_e_15_no_nivel_10():
    assert rules.social_xp_percent(1) == D("3")
    assert rules.social_xp_percent(10) == D("15")
    assert rules.social_xp_for(D("1"), 1) == 36
    assert rules.social_xp_for(D("1"), 10) == 180
    assert rules.social_xp_for(D("1"), 20) > 180  # continua subindo


def test_intervalo_de_4_horas():
    assert rules.can_work(None, START)
    assert not rules.can_work(START, START + timedelta(hours=3, minutes=59))
    assert rules.can_work(START, START + timedelta(hours=4))


def test_catalogo_de_empregos_do_projeto():
    catalog = load_jobs()
    keys = [job.key for job in catalog.all()]
    assert keys == ["lenhador", "pescador", "repositor"]
    assert catalog.get("pescador").coefficient == D("1.05")


# --- serviço com banco falso ----------------------------------------------------------------


class FakeEconomy:
    def __init__(self):
        self.wallet: dict[int, D] = {}
        self.ledger = []

    @asynccontextmanager
    async def lock(self, user_ids):
        for user_id in user_ids:
            self.wallet.setdefault(user_id, D("0"))
        yield None, {uid: Balance(self.wallet[uid], D("0")) for uid in user_ids}

    async def apply(self, connection, changes):
        for change in changes:
            assert change.account is Account.WALLET
            self.wallet[change.user_id] += change.amount
            self.ledger.append(change)


class FakeJobs:
    def __init__(self):
        self.rows: list[ContractRow] = []
        self.progress_rows: dict[tuple[int, str], JobProgressRow] = {}
        self.last_work: dict[int, datetime] = {}

    async def active_contract(self, user_id, connection=None):
        for contract in self.rows:
            if contract.ended_at is None:
                return contract
        return None

    async def progress(self, user_id, job_key, connection=None):
        return self.progress_rows.get((user_id, job_key), JobProgressRow(job_key, 1, 0, 0, D("0")))

    async def all_progress(self, user_id):
        return {key: row for (uid, key), row in self.progress_rows.items() if uid == user_id}

    async def last_work_at(self, user_id, connection=None):
        return self.last_work.get(user_id)

    async def count_contracts(self, user_id):
        return len(self.rows)

    async def contracts(self, user_id, *, limit, offset):
        return list(reversed(self.rows))[offset : offset + limit]

    async def start_contract(self, connection, user_id, job_key, now):
        self.progress_rows.setdefault((user_id, job_key), JobProgressRow(job_key, 1, 0, 0, D("0")))
        self.rows.append(ContractRow(len(self.rows) + 1, job_key, now, None, 0, D("0")))

    async def end_contract(self, connection, contract_id, now):
        self.rows = [
            replace(c, ended_at=now) if c.id == contract_id else c for c in self.rows
        ]

    async def record_work(self, connection, *, user_id, job_key, contract_id, level, xp, pay, now):
        old = self.progress_rows[(user_id, job_key)]
        self.progress_rows[(user_id, job_key)] = JobProgressRow(
            job_key, level, xp, old.total_works + 1, old.total_earned + pay
        )
        self.rows = [
            replace(c, works=c.works + 1, earned=c.earned + pay) if c.id == contract_id else c
            for c in self.rows
        ]
        self.last_work[user_id] = now


class FakeProfiles:
    def __init__(self):
        self.level, self.xp = 1, 0
        self.given: list[int] = []

    async def add_xp(self, user_id, amount):
        self.given.append(amount)
        progress = apply_xp(self.level, self.xp, amount)
        self.level, self.xp = progress.level, progress.xp
        return progress


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


CATALOG = JobCatalog(
    [
        Job("lenhador", "Lenhador", "🪓", "Corta lenha.", D("1.00"), True),
        Job("antigo", "Antigo", "🗿", "Fechado.", D("1.00"), False),
    ]
)


@pytest.fixture
def setup():
    clock = Clock()
    economy, jobs, profiles = FakeEconomy(), FakeJobs(), FakeProfiles()
    service = JobService(CATALOG, jobs, economy, profiles, clock=clock)
    return service, clock, economy, jobs, profiles


def run(coro):
    return asyncio.run(coro)


def test_trabalhar_sem_emprego(setup):
    service, *_ = setup
    with pytest.raises(JobError) as error:
        run(service.work(ALICE))
    assert error.value.key == "unemployed"


def test_emprego_inexistente_ou_fechado(setup):
    service, *_ = setup
    with pytest.raises(JobError) as error:
        run(service.join(ALICE, "astronauta"))
    assert error.value.key == "unknown_job"
    with pytest.raises(JobError) as error:
        run(service.join(ALICE, "antigo"))
    assert error.value.key == "inactive_job"


def test_precisa_sair_antes_de_entrar_em_outro(setup):
    service, *_ = setup
    run(service.join(ALICE, "lenhador"))
    with pytest.raises(JobError) as error:
        run(service.join(ALICE, "lenhador"))
    assert error.value.key == "already_employed"
    assert error.value.fields["emprego"] == "Lenhador"


def test_trabalho_paga_na_carteira_e_da_os_dois_xps(setup):
    service, clock, economy, jobs, profiles = setup
    run(service.join(ALICE, "lenhador"))
    result = run(service.work(ALICE))

    assert result.pay == D("1200.00")
    assert economy.wallet[ALICE] == D("1200.00")
    assert economy.ledger[0].kind is EntryKind.JOB_PAY
    assert economy.ledger[0].note == "Lenhador"
    assert result.profession_xp == 240
    assert jobs.progress_rows[(ALICE, "lenhador")].xp == 240
    assert profiles.given == [36]
    assert result.next_work_at == START + timedelta(hours=4)


def test_intervalo_entre_trabalhos(setup):
    service, clock, *_ = setup
    run(service.join(ALICE, "lenhador"))
    run(service.work(ALICE))

    clock.now = START + timedelta(hours=2)
    with pytest.raises(JobError) as error:
        run(service.work(ALICE))
    assert error.value.key == "cooldown"
    assert error.value.fields["disponivel"] == START + timedelta(hours=4)

    clock.now = START + timedelta(hours=4)
    run(service.work(ALICE))


def test_sair_so_depois_de_24_horas_e_o_nivel_fica_guardado(setup):
    service, clock, economy, jobs, _ = setup
    run(service.join(ALICE, "lenhador"))
    jobs.progress_rows[(ALICE, "lenhador")] = JobProgressRow("lenhador", 7, 50, 30, D("0"))

    clock.now = START + timedelta(hours=23)
    with pytest.raises(JobError) as error:
        run(service.quit(ALICE))
    assert error.value.key == "too_soon"

    clock.now = START + timedelta(hours=24)
    status = run(service.quit(ALICE))
    assert status.level == 7
    assert run(service.status(ALICE)) is None

    # Voltando ao mesmo emprego, continua do nível 7.
    status = run(service.join(ALICE, "lenhador"))
    assert status.level == 7
    assert run(service.history(ALICE, 0))[2] == 2


def test_xp_social_usa_o_nivel_antes_de_subir(setup):
    service, clock, economy, jobs, profiles = setup
    run(service.join(ALICE, "lenhador"))
    # Faltam 10 XP para o nível 2: este trabalho sobe, mas o XP social é do nível 1.
    jobs.progress_rows[(ALICE, "lenhador")] = JobProgressRow("lenhador", 1, 990, 0, D("0"))
    result = run(service.work(ALICE))
    assert result.profession.level == 2
    assert result.profession.levels_gained == 1
    assert profiles.given == [36]


def test_lista_mostra_nivel_e_salario_de_cada_um(setup):
    service, clock, economy, jobs, _ = setup
    jobs.progress_rows[(ALICE, "lenhador")] = JobProgressRow("lenhador", 2, 0, 0, D("0"))
    listing = run(service.listing(ALICE))
    assert [item.job.key for item in listing] == ["lenhador"]  # o fechado não aparece
    assert listing[0].level == 2
    assert listing[0].pay == D("1380.00")
