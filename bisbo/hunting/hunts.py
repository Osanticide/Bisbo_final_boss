"""Caçadas em andamento (MH2b): sorteio, sessão e turnos, sem nada de Discord.

O sorteio segue a aba Caçada e progressão do Guia de decisões:
- o monstro sai entre os que vivem naquele tier da região, e o mapa entre os
  mapas dele;
- o nível do monstro vai do piso do tier até o nível do caçador (ou até o teto
  do tier, se o caçador já passou dele);
- as estrelas saem da faixa do tier, e depois de 3 lutas seguidas de ★★★★ ou
  mais a próxima vem com o mínimo da faixa.

Desde o MH2c a caçada fica no banco (tabela hunts) a cada turno, sobrevive a um
reinício e, quando acaba, entrega drops, XP e o registro no histórico.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import rules
from .catalog import HuntingCatalog
from .engine import Combat, Event, TurnResult, default_action, new_combat, resolve_turn
from .repository import HuntingRepository
from .service import HuntingError, HuntingService

REGIONS = ("wilds",)
PROMOTION_ONLY = ("zoh_shia",)  # só aparece na missão de promoção (MH4)
STAR_RANGES: dict[int, tuple[int, int]] = {
    1: (1, 1), 2: (1, 1), 3: (1, 2), 4: (1, 2), 5: (2, 3),
    6: (2, 2), 7: (2, 3), 8: (2, 4), 9: (3, 4), 10: (3, 5),
}
RELIEF_STREAK = 3  # lutas seguidas de ★★★★ ou mais…
RELIEF_FROM = 4  # …a partir destas estrelas
LOG_TURNS = 3  # turnos mostrados na tela
TURN_SECONDS = 45
AUTO_PAUSE_AFTER = 3  # turnos seguidos sem resposta




def tier_ceiling(tier: int) -> int:
    """Nível mais alto de monstro no tier (os Temperados, tier 11, ainda não existem)."""

    if tier >= rules.TEMPERED_TIER:
        return rules.TIER_MIN_LEVEL[tier]
    return rules.TIER_MIN_LEVEL[tier + 1] - 1


def promotion_boss(catalog: HuntingCatalog, tier: int) -> str | None:
    """O chefe da promoção do tier (o Zoh Shia fecha o Rank Baixo e o Rank Alto)."""

    if tier == rules.LAST_PLAYABLE_TIER:
        return "zoh_shia" if "zoh_shia" in catalog.monsters else None
    return next((m.key for m in catalog.monsters.values() if m.boss_of_tier == tier and m.active and m.maps), None)


def monster_level(hunter_level: int, tier: int, rng: random.Random) -> int:
    floor = rules.TIER_MIN_LEVEL[tier]
    if hunter_level < floor:
        raise HuntingError("level_low", nivel=floor)
    return rng.randint(floor, min(hunter_level, tier_ceiling(tier)))


def stars_for(tier: int, recent: list[int], rng: random.Random) -> int:
    low, high = STAR_RANGES[tier]
    last = recent[-RELIEF_STREAK:]
    if len(last) == RELIEF_STREAK and all(s >= RELIEF_FROM for s in last):
        return low
    return rng.randint(low, high)


def monsters_of_tier(catalog: HuntingCatalog, tier: int) -> list[str]:
    """Monstros que aparecem no /hunt naquele tier (Rank Baixo 1–5, Rank Alto 6–10)."""

    out = []
    for m in catalog.monsters.values():
        if not m.active or not m.maps or m.key in PROMOTION_ONLY:
            continue
        if tier <= 5 and m.tier_low == tier:
            out.append(m.key)
        elif tier > 5 and m.tier_high == tier:
            out.append(m.key)
    return sorted(out)


def pick_monster(catalog: HuntingCatalog, tier: int, rng: random.Random) -> tuple[str, str]:
    """(monstro, mapa)."""

    keys = monsters_of_tier(catalog, tier)
    if not keys:
        raise HuntingError("no_monsters")
    key = rng.choice(keys)
    return key, rng.choice(catalog.monsters[key].maps)


@dataclass
class TurnLog:
    turn: int
    events: list[Event]


RESULTS = ("vitoria", "derrota", "desistencia", "expirada")


@dataclass
class HuntSession:
    user_id: int
    region: str
    tier: int
    map_key: str
    combat: Combat
    log: list[TurnLog] = field(default_factory=list)
    thread_id: int | None = None
    message_id: int | None = None
    mode: str = "main"  # main, attack ou item (os botões que a tela mostra)
    timeouts: int = 0  # turnos seguidos sem resposta
    paused: bool = False
    known_weak: set[str] = field(default_factory=set)  # fraquezas que o caçador já descobriu
    hunter_name: str = ""
    weapon_name: str = ""
    deadline: int = 0  # quando o turno acaba (timestamp)
    confirm_giveup: bool = False
    started_at: float = field(default_factory=time.time)
    items_used: dict[str, int] = field(default_factory=dict)
    ending: str = ""  # resultado final (vitoria, derrota, desistencia, expirada)
    compact: bool = False  # tela compacta (o caçador escolhe; o bot lembra para as próximas)
    promotion_cost: int = 0  # missão de promoção: quanto custou (0 = caçada comum)
    investigation_cost: int = 0  # investigação: quanto custou (0 = não é investigação)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def monster_key(self) -> str:
        return self.combat.monster.key

    @property
    def finished(self) -> bool:
        return bool(self.combat.result)

    def to_state(self) -> dict:
        return {
            "user_id": self.user_id,
            "region": self.region,
            "tier": self.tier,
            "map_key": self.map_key,
            "combat": self.combat.to_dict(),
            "log": [
                {"turn": t.turn, "events": [{"kind": e.kind, "who": e.who, "data": e.data} for e in t.events]}
                for t in self.log
            ],
            "thread_id": self.thread_id,
            "message_id": self.message_id,
            "timeouts": self.timeouts,
            "paused": self.paused,
            "known_weak": sorted(self.known_weak),
            "hunter_name": self.hunter_name,
            "weapon_name": self.weapon_name,
            "started_at": self.started_at,
            "items_used": self.items_used,
            "compact": self.compact,
            "promotion_cost": self.promotion_cost,
            "investigation_cost": self.investigation_cost,
        }

    @classmethod
    def from_state(cls, data: dict) -> HuntSession:
        return cls(
            user_id=data["user_id"],
            region=data["region"],
            tier=data["tier"],
            map_key=data["map_key"],
            combat=Combat.from_dict(data["combat"]),
            log=[
                TurnLog(t["turn"], [Event(e["kind"], e["who"], e.get("data", {})) for e in t["events"]])
                for t in data.get("log", [])
            ],
            thread_id=data.get("thread_id"),
            message_id=data.get("message_id"),
            timeouts=data.get("timeouts", 0),
            paused=data.get("paused", False),
            known_weak=set(data.get("known_weak", [])),
            hunter_name=data.get("hunter_name", ""),
            weapon_name=data.get("weapon_name", ""),
            started_at=data.get("started_at", time.time()),
            items_used=dict(data.get("items_used", {})),
            compact=data.get("compact", False),
            promotion_cost=data.get("promotion_cost", 0),
            investigation_cost=data.get("investigation_cost", 0),
        )

    @property
    def promotion(self) -> bool:
        return self.promotion_cost > 0

    @property
    def investigation(self) -> bool:
        return self.investigation_cost > 0


@dataclass(frozen=True, slots=True)
class Investigation:
    """Um monstro com vitória num tier: liberado com INVESTIGATION_KILLS vitórias."""

    region: str
    tier: int
    monster_key: str
    victories: int

    @property
    def unlocked(self) -> bool:
        return self.victories >= rules.INVESTIGATION_KILLS


@dataclass(frozen=True, slots=True)
class HuntOutcome:
    """O que a caçada rendeu (a tela do resumo mostra isto)."""

    result: str  # vitoria, derrota, desistencia ou expirada
    turns: int
    drops: dict[str, int]
    items_used: dict[str, int]
    hunter_xp: int
    social_xp: int
    level: int
    xp: int
    xp_needed: int
    levels_gained: int
    cooldown_until: datetime | None
    promoted_to: int = 0  # promoção vencida: o tier liberado
    refund: int = 0  # promoção perdida: o CP que voltou
    investigation_unlocked: bool = False  # esta vitória liberou a investigação do monstro no tier

    @property
    def victory(self) -> bool:
        return self.result == "vitoria"


class HuntManager:
    """Guarda as caçadas ativas (memória + banco) e entrega as recompensas."""

    def __init__(
        self,
        catalog: HuntingCatalog,
        service: HuntingService,
        repository: HuntingRepository,
        economy=None,
        bot_user_id: int = 0,
    ):
        self.economy = economy  # EconomyRepository: cobra a promoção e devolve a metade
        self.bot_user_id = bot_user_id
        self.catalog = catalog
        self.service = service
        self.repo = repository
        self.sessions: dict[int, HuntSession] = {}
        # monstro -> rank do jogo -> nível do material -> chave
        self._materials: dict[str, dict[str, dict[int, str]]] = {}
        for material in catalog.materials.values():
            if material.active:
                self._materials.setdefault(material.monster, {}).setdefault(material.game_rank, {})[
                    material.level
                ] = material.key

    def session(self, user_id: int) -> HuntSession | None:
        return self.sessions.get(user_id)

    def unlocked_tiers(self, region_tiers: dict[str, int], region: str) -> list[int]:
        top = region_tiers.get(region, 1)
        return [t for t in range(1, top + 1) if monsters_of_tier(self.catalog, t)]

    # --- banco -----------------------------------------------------------------------------------

    async def restore(self) -> list[HuntSession]:
        """Carrega as caçadas ativas do banco (quando o bot liga)."""

        for state in await self.repo.active_hunts():
            session = HuntSession.from_state(state)
            self.sessions[session.user_id] = session
        return list(self.sessions.values())

    async def save(self, session: HuntSession) -> None:
        await self.repo.save_hunt(session.user_id, session.to_state(), paused=session.paused)

    async def discard(self, user_id: int) -> None:
        """Apaga uma caçada que nem chegou a começar (a thread não abriu)."""

        self.sessions.pop(user_id, None)
        async with self.repo.transaction() as connection:
            await self.repo.delete_hunt(connection, user_id)

    def forget(self, user_id: int) -> None:
        """A ficha foi apagada (comando de teste): o banco já apagou a caçada em cascata."""

        self.sessions.pop(user_id, None)

    # --- começo ----------------------------------------------------------------------------------

    async def _can_hunt(self, user_id: int, region: str):
        if region not in REGIONS:
            raise HuntingError("unknown_region")
        current = self.sessions.get(user_id)
        if current and not current.finished:
            raise HuntingError("hunt_active")
        hunter = await self.service.require_hunter(user_id)
        until = await self.repo.cooldown_until(user_id)
        if until and until > datetime.now(timezone.utc):
            raise HuntingError("cooldown", quando=f"<t:{int(until.timestamp())}:R>")
        return hunter

    async def start(self, user_id: int, region: str, tier: int, rng: random.Random | None = None) -> HuntSession:
        rng = rng or random.Random()
        hunter = await self._can_hunt(user_id, region)
        tiers = await self.service.region_tiers(user_id)
        if tier > tiers.get(region, 1) or tier < 1:
            raise HuntingError("tier_locked", tier=tier)
        level = monster_level(hunter.level, tier, rng)
        monster_key, map_key = pick_monster(self.catalog, tier, rng)
        recent = await self.repo.recent_stars(user_id)
        stars = stars_for(tier, recent, rng)
        return await self._begin(user_id, region, tier, monster_key, map_key, level, stars)

    async def promotion_info(self, user_id: int, region: str) -> tuple[int, str | None, int, Decimal]:
        """(tier atual, chefe, nível pedido para o próximo tier, custo) da promoção da região."""

        tier = (await self.service.region_tiers(user_id)).get(region, 1)
        return tier, promotion_boss(self.catalog, tier), rules.TIER_MIN_LEVEL.get(tier + 1, 0), rules.promotion_cost(tier)

    async def start_promotion(self, user_id: int, region: str, rng: random.Random | None = None) -> HuntSession:
        """Missão de promoção: o chefe do tier, ★★★, no nível mais alto. Cobra o custo na hora."""

        rng = rng or random.Random()
        hunter = await self._can_hunt(user_id, region)
        tier, boss, needed, cost = await self.promotion_info(user_id, region)
        if tier >= rules.LAST_PLAYABLE_TIER or boss is None:
            raise HuntingError("promotion_none")
        if hunter.level < needed:
            raise HuntingError("promotion_level", nivel=needed)
        if self.economy is None:
            raise HuntingError("action_invalid")

        from bisbo.economy.models import EntryKind
        from bisbo.economy.money import EconomyError
        from bisbo.economy.purchase import purchase_changes

        async with self.economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            balance = balances[user_id]
            try:
                changes = purchase_changes(
                    buyer_id=user_id, bot_user_id=self.bot_user_id, balance=balance, price=cost,
                    note=f"tier {tier} → {tier + 1}", kind=EntryKind.PROMOTION, income_kind=EntryKind.PROMOTION_INCOME,
                )
            except EconomyError:
                raise HuntingError("promotion_cp", preco=cost, faltam=cost - balance.total) from None
            await self.economy.apply(connection, changes)
        session = await self._begin(
            user_id, region, tier, boss, rng.choice(self.catalog.monsters[boss].maps), tier_ceiling(tier),
            rules.PROMOTION_STARS, promotion_cost=int(cost),
        )
        return session

    # --- investigações (MH5) ---------------------------------------------------------------------

    def investigable(self, monster_key: str, tier: int) -> bool:
        """Só monstros do sorteio daquele tier (Zoh Shia, só de promoção, nunca)."""

        return monster_key not in PROMOTION_ONLY and monster_key in monsters_of_tier(self.catalog, tier)

    async def investigations(self, user_id: int, region: str | None = None) -> list[Investigation]:
        """Investigações liberadas e as que faltam 1 vitória, por região, tier e monstro."""

        out = []
        for row in await self.repo.tier_victories(user_id, region):
            if not self.investigable(row["monster_key"], row["tier"]):
                continue
            out.append(Investigation(row["region"], row["tier"], row["monster_key"], int(row["victories"])))
        return out

    async def start_investigation(
        self, user_id: int, region: str, monster_key: str, tier: int, rng: random.Random | None = None
    ) -> HuntSession:
        """Caçada do monstro escolhido no tier, sem sorteio. Cobra o preço na hora; a derrota não devolve."""

        rng = rng or random.Random()
        hunter = await self._can_hunt(user_id, region)
        unlocked = {(i.monster_key, i.tier) for i in await self.investigations(user_id, region) if i.unlocked}
        if (monster_key, tier) not in unlocked:
            raise HuntingError("investigation_locked", vitorias=rules.INVESTIGATION_KILLS)
        if self.economy is None:
            raise HuntingError("action_invalid")
        cost = rules.investigation_cost(tier)

        from bisbo.economy.models import EntryKind
        from bisbo.economy.money import EconomyError
        from bisbo.economy.purchase import purchase_changes

        monster = self.catalog.monsters[monster_key]
        async with self.economy.lock([user_id, self.bot_user_id]) as (connection, balances):
            balance = balances[user_id]
            try:
                changes = purchase_changes(
                    buyer_id=user_id, bot_user_id=self.bot_user_id, balance=balance, price=cost,
                    note=f"{monster.name} · tier {tier}", kind=EntryKind.INVESTIGATION,
                    income_kind=EntryKind.INVESTIGATION_INCOME,
                )
            except EconomyError:
                raise HuntingError("investigation_cp", preco=cost, faltam=cost - balance.total) from None
            await self.economy.apply(connection, changes)
        level = monster_level(hunter.level, tier, rng)
        stars = stars_for(tier, await self.repo.recent_stars(user_id), rng)
        return await self._begin(
            user_id, region, tier, monster_key, rng.choice(monster.maps), level, stars, investigation_cost=int(cost)
        )

    async def _begin(
        self, user_id: int, region: str, tier: int, monster_key: str, map_key: str, level: int, stars: int,
        *, promotion_cost: int = 0, investigation_cost: int = 0,
    ) -> HuntSession:
        recent = await self.repo.recent_stars(user_id)
        loadout = await self.service.loadout(user_id)
        combat = new_combat(self.catalog, loadout, monster_key, tier, level, stars)
        session = HuntSession(
            user_id=user_id,
            region=region,
            tier=tier,
            map_key=map_key,
            combat=combat,
            known_weak=await self.repo.knowledge(user_id, monster_key),
            compact=await self.repo.hunt_compact(user_id),
            promotion_cost=promotion_cost,
            investigation_cost=investigation_cost,
        )
        self.sessions[user_id] = session
        await self.save(session)
        if not promotion_cost:  # a promoção não entra no alívio de estrelas
            await self.repo.set_recent_stars(user_id, (recent + [stars])[-RELIEF_STREAK:])
        return session

    # --- turnos ----------------------------------------------------------------------------------

    async def act(
        self, session: HuntSession, action_key: str, rng: random.Random | None = None, *, timeout: bool = False
    ) -> TurnResult:
        """Resolve um turno e guarda tudo: itens gastos saem do estoque na hora."""

        if session.finished:
            raise HuntingError("hunt_over")
        if timeout:
            action_key = default_action(session.combat)
            session.timeouts += 1
        else:
            session.timeouts = 0
        bag_before = dict(session.combat.hunter.bag)
        result = resolve_turn(session.combat, self.catalog, action_key, rng)
        session.log.append(TurnLog(session.combat.turn, result.events))
        del session.log[:-LOG_TURNS]
        session.mode = "main"

        used = {
            key: qty - session.combat.hunter.bag.get(key, 0)
            for key, qty in bag_before.items()
            if qty > session.combat.hunter.bag.get(key, 0)
        }
        learned = []
        for e in result.events:
            weak = e.data.get("weak") if e.kind == "hit" and e.who == "hunter" else ""
            if weak and weak not in session.known_weak:
                session.known_weak.add(weak)
                learned.append(weak)
        for key, qty in used.items():
            session.items_used[key] = session.items_used.get(key, 0) + qty

        async with self.repo.transaction() as connection:
            for key, qty in used.items():
                have = await self.repo.stock_quantity(connection, session.user_id, key)
                await self.repo.set_stock(connection, session.user_id, key, have - qty)
            for element in learned:
                await self.repo.add_knowledge(connection, session.user_id, session.monster_key, element)
            await self.repo.save_hunt(
                session.user_id, session.to_state(), paused=session.paused, connection=connection
            )
        return result

    def should_auto_pause(self, session: HuntSession) -> bool:
        return session.timeouts >= AUTO_PAUSE_AFTER and not session.finished

    async def pause(self, session: HuntSession) -> None:
        session.paused = True
        session.confirm_giveup = False
        await self.save(session)

    async def set_compact(self, session: HuntSession, compact: bool) -> None:
        """Troca a tela entre inteira e compacta e lembra a escolha para as próximas caçadas."""

        session.compact = compact
        await self.repo.set_hunt_compact(session.user_id, compact)
        await self.save(session)

    async def resume(self, session: HuntSession) -> None:
        session.paused = False
        session.timeouts = 0
        session.mode = "main"
        session.confirm_giveup = False
        await self.save(session)

    # --- fim -------------------------------------------------------------------------------------

    def result_of(self, session: HuntSession) -> str:
        return "vitoria" if session.combat.result == "vitoria" else "derrota"

    async def finish(self, session: HuntSession, result: str, rng: random.Random | None = None) -> HuntOutcome:
        """Encerra a caçada: drops e XP na vitória, cooldown na derrota, histórico sempre."""

        if result not in RESULTS:
            raise ValueError(result)
        rng = rng or random.Random()
        if not session.combat.result:
            session.combat.result = "vitoria" if result == "vitoria" else "derrota"
        session.ending = result
        monster = session.combat.monster
        victory = result == "vitoria"
        drops: dict[str, int] = {}
        hunter_xp = social = 0
        if victory:
            materials = self._materials.get(monster.key, {}).get(rules.hunt_rank(session.tier), {})
            rolls = rules.PROMOTION_DROP_ROLLS if session.promotion else 1
            for _ in range(rolls):
                for key, qty in rules.roll_drops(materials, monster.stars, rng).items():
                    drops[key] = drops.get(key, 0) + qty
            hunter_xp = rules.hunter_xp(session.tier, monster.stars, monster.level)
            if session.promotion:
                hunter_xp *= rules.PROMOTION_XP_MULTIPLIER
            social = rules.social_xp(session.tier)
        promoted_to = session.tier + 1 if victory and session.promotion else 0
        refund = rules.promotion_refund(Decimal(session.promotion_cost)) if session.promotion and not victory else 0
        cooldown = None
        if not victory:
            cooldown = datetime.now(timezone.utc) + timedelta(minutes=rules.DEFEAT_COOLDOWN_MINUTES)

        unlocked_now = False
        async with self.repo.transaction() as connection:
            hunter = await self.repo.lock_hunter(connection, session.user_id)
            level, xp, gained = (hunter.level, hunter.xp, 0) if hunter else (1, 0, 0)
            if hunter and hunter_xp:
                progress = rules.apply_xp(hunter.level, hunter.xp, hunter_xp)
                level, xp, gained = progress.level, progress.xp, progress.levels_gained
                await self.repo.set_progress(connection, session.user_id, level=level, xp=xp)
            for key, qty in drops.items():
                await self.repo.add_stock(connection, session.user_id, key, qty)
            if hunter:
                await self.repo.add_history(connection, {
                    "user_id": session.user_id,
                    "region": session.region,
                    "tier": session.tier,
                    "monster_key": monster.key,
                    "map_key": session.map_key,
                    "stars": monster.stars,
                    "level": monster.level,
                    "weapon_type": session.combat.hunter.weapon_type,
                    "result": result,
                    "turns": session.combat.turn,
                    "drops": drops,
                    "items_used": session.items_used,
                    "hunter_xp": hunter_xp,
                    "social_xp": social,
                    "started_at": datetime.fromtimestamp(session.started_at, timezone.utc),
                    "promotion": session.promotion,
                })
                if victory and self.investigable(monster.key, session.tier):
                    wins = await self.repo.victories_in(
                        connection, session.user_id, session.region, monster.key, session.tier
                    )
                    unlocked_now = wins == rules.INVESTIGATION_KILLS
                await self.repo.set_cooldown(connection, session.user_id, cooldown)
                if promoted_to:
                    await self.repo.set_region_tier(session.user_id, session.region, promoted_to, connection=connection)
            await self.repo.delete_hunt(connection, session.user_id)
        self.sessions.pop(session.user_id, None)
        if refund and hunter is not None and self.economy is not None:
            await self._refund(session, Decimal(refund))
        return HuntOutcome(
            result=result,
            turns=session.combat.turn,
            drops=drops,
            items_used=dict(session.items_used),
            hunter_xp=hunter_xp,
            social_xp=social,
            level=level,
            xp=xp,
            xp_needed=rules.xp_required(level),
            levels_gained=gained,
            cooldown_until=cooldown,
            promoted_to=promoted_to,
            refund=int(refund),
            investigation_unlocked=unlocked_now,
        )

    async def _refund(self, session: HuntSession, amount: Decimal) -> None:
        """Promoção perdida: metade do custo volta para a carteira (CP criado na hora)."""

        import uuid

        from bisbo.economy.models import Account, Change, EntryKind

        async with self.economy.lock([session.user_id]) as (connection, _balances):
            await self.economy.apply(connection, [
                Change(session.user_id, Account.WALLET, amount, EntryKind.PROMOTION_REFUND, uuid.uuid4(),
                       counterparty_id=self.bot_user_id, note=f"tier {session.tier}")
            ])

    async def expired(self) -> list[HuntSession]:
        """Caçadas pausadas há mais de 24 h (o cog encerra como expirada)."""

        out = []
        for user_id in await self.repo.expired_hunts(rules.PAUSE_EXPIRES_HOURS):
            session = self.sessions.get(user_id)
            if session is not None and session.paused:
                out.append(session)
        return out

    # --- threads e limpeza -----------------------------------------------------------------------

    async def schedule_close(self, thread_id: int) -> int:
        """Agenda o fechamento da thread e devolve quando (timestamp)."""

        at = datetime.now(timezone.utc) + timedelta(minutes=rules.THREAD_CLOSE_MINUTES)
        await self.repo.schedule_thread_close(thread_id, at)
        return int(at.timestamp())

    async def due_closes(self) -> list[int]:
        return await self.repo.due_thread_closes()

    async def closed(self, thread_id: int) -> None:
        await self.repo.remove_thread_close(thread_id)

    async def purge_history(self) -> int:
        return await self.repo.purge_history(rules.HISTORY_KEEP)
