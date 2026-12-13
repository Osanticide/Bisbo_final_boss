"""Serviço de trabalho: entrar, trabalhar, sair e consultar (como no Bisbo)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from bisbo.catalog import Job, JobCatalog
from bisbo.economy.models import Account, Change, EntryKind
from bisbo.economy.repository import EconomyRepository
from bisbo.jobs import rules
from bisbo.jobs.repository import ContractRow, JobProgressRow, JobRepository
from bisbo.profiles.leveling import LevelProgress
from bisbo.profiles.service import ProfileService

log = logging.getLogger(__name__)


class JobError(Exception):
    """Erro esperado no trabalho. key é o texto em jobs.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


@dataclass(frozen=True, slots=True)
class JobStatus:
    """Emprego atual de alguém, com o progresso nele."""

    job: Job
    level: int
    xp: int
    contract: ContractRow


@dataclass(frozen=True, slots=True)
class JobListing:
    job: Job
    level: int  # nível da pessoa nesse emprego (1 se nunca trabalhou)
    pay: Decimal  # quanto um trabalho paga para ela agora
    is_current: bool


@dataclass(frozen=True, slots=True)
class WorkResult:
    job: Job
    pay: Decimal
    profession_xp: int
    profession: rules.ProfessionProgress
    social_xp: int
    social: LevelProgress
    next_work_at: datetime


class JobService:
    def __init__(
        self,
        catalog: JobCatalog,
        jobs: JobRepository,
        economy: EconomyRepository,
        profiles: ProfileService,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.catalog = catalog
        self._jobs = jobs
        self._economy = economy
        self._profiles = profiles
        self._clock = clock

    # --- consulta -----------------------------------------------------------------------

    async def status(self, user_id: int) -> JobStatus | None:
        contract = await self._jobs.active_contract(user_id)
        if contract is None:
            return None

        job = self.catalog.get(contract.job_key)
        if job is None:  # emprego apagado do catálogo
            return None

        progress = await self._jobs.progress(user_id, job.key)
        return JobStatus(job=job, level=progress.level, xp=progress.xp, contract=contract)

    async def listing(self, user_id: int) -> list[JobListing]:
        progress = await self._jobs.all_progress(user_id)
        contract = await self._jobs.active_contract(user_id)
        current = contract.job_key if contract else None

        result = []
        for job in self.catalog.all():
            if not job.active and job.key != current:
                continue
            level = progress[job.key].level if job.key in progress else 1
            result.append(
                JobListing(
                    job=job,
                    level=level,
                    pay=rules.work_pay(job.coefficient, level),
                    is_current=job.key == current,
                )
            )
        return result

    async def next_work_at(self, user_id: int) -> datetime | None:
        return rules.next_work_at(await self._jobs.last_work_at(user_id))

    async def history(
        self, user_id: int, page: int
    ) -> tuple[ContractRow | None, JobProgressRow | None, int]:
        """Carteira de trabalho: um contrato por página (mais recente primeiro)."""

        total = await self._jobs.count_contracts(user_id)
        contracts = await self._jobs.contracts(user_id, limit=1, offset=page)
        if not contracts:
            return None, None, total
        contract = contracts[0]
        progress = await self._jobs.progress(user_id, contract.job_key)
        return contract, progress, total

    # --- entrar e sair -------------------------------------------------------------------

    async def join(self, user_id: int, job_key: str) -> JobStatus:
        job = self.catalog.get(job_key)
        if job is None:
            raise JobError("unknown_job")
        if not job.active:
            raise JobError("inactive_job")

        now = self._clock()
        async with self._economy.lock([user_id]) as (connection, _):
            current = await self._jobs.active_contract(user_id, connection)
            if current is not None:
                current_job = self.catalog.get(current.job_key)
                raise JobError(
                    "already_employed",
                    emprego=current_job.name if current_job else current.job_key,
                )
            await self._jobs.start_contract(connection, user_id, job.key, now)

        log.info("%s entrou no emprego %s.", user_id, job.key)
        status = await self.status(user_id)
        assert status is not None
        return status

    async def quit(self, user_id: int) -> JobStatus:
        now = self._clock()
        async with self._economy.lock([user_id]) as (connection, _):
            contract = await self._jobs.active_contract(user_id, connection)
            if contract is None:
                raise JobError("unemployed")

            available = rules.can_quit_at(contract.hired_at)
            if now < available:
                raise JobError("too_soon", disponivel=available)

            job = self.catalog.get(contract.job_key)
            progress = await self._jobs.progress(user_id, contract.job_key, connection)
            await self._jobs.end_contract(connection, contract.id, now)

        log.info("%s saiu do emprego %s.", user_id, contract.job_key)
        fallback = Job(contract.job_key, contract.job_key, "", "", Decimal("1"), False)
        return JobStatus(
            job=job or fallback, level=progress.level, xp=progress.xp, contract=contract
        )

    # --- trabalhar -------------------------------------------------------------------------

    async def work(self, user_id: int) -> WorkResult:
        now = self._clock()

        async with self._economy.lock([user_id]) as (connection, _):
            contract = await self._jobs.active_contract(user_id, connection)
            if contract is None:
                raise JobError("unemployed")

            job = self.catalog.get(contract.job_key)
            if job is None:
                raise JobError("unknown_job")

            last = await self._jobs.last_work_at(user_id, connection)
            if not rules.can_work(last, now):
                raise JobError("cooldown", disponivel=rules.next_work_at(last))

            progress = await self._jobs.progress(user_id, job.key, connection)
            pay = rules.work_pay(job.coefficient, progress.level)
            profession_xp = rules.profession_xp_for(pay)
            profession = rules.apply_profession_xp(progress.level, progress.xp, profession_xp)
            # O XP social usa o nível em que a pessoa trabalhou (antes de subir).
            social_xp = rules.social_xp_for(job.coefficient, progress.level)

            await self._economy.apply(
                connection,
                [
                    Change(
                        user_id, Account.WALLET, pay, EntryKind.JOB_PAY, uuid.uuid4(),
                        note=job.name,
                    )
                ],
            )
            await self._jobs.record_work(
                connection,
                user_id=user_id,
                job_key=job.key,
                contract_id=contract.id,
                level=profession.level,
                xp=profession.xp,
                pay=pay,
                now=now,
            )

        social = await self._profiles.add_xp(user_id, social_xp)

        return WorkResult(
            job=job,
            pay=pay,
            profession_xp=profession_xp,
            profession=profession,
            social_xp=social_xp,
            social=social,
            next_work_at=now + rules.WORK_COOLDOWN,
        )
