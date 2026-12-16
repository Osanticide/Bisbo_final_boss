"""Caçadas em andamento (MH2b): sorteio, sessão e turnos, sem nada de Discord.

O sorteio segue a aba Caçada e progressão do Guia de decisões:
- o monstro sai entre os que vivem naquele tier da região, e o mapa entre os
  mapas dele;
- o nível do monstro vai do piso do tier até o nível do caçador (ou até o teto
  do tier, se o caçador já passou dele);
- as estrelas saem da faixa do tier, e depois de 3 lutas seguidas de ★★★★ ou
  mais a próxima vem com o mínimo da faixa.

No MH2b as caçadas ficam só na memória; o banco entra no MH2c.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from pathlib import Path

from . import rules
from .catalog import HuntingCatalog
from .engine import Combat, Event, TurnResult, default_action, new_combat, resolve_turn
from .service import HuntingError, HuntingService

RENDERS_DIR = Path(__file__).resolve().parents[1] / "assets" / "monster_renders"
REGIONS = ("wilds",)
PROMOTION_ONLY = ("zoh_shia",)  # só aparece na missão de promoção (MH4)
STAR_RANGES: dict[int, tuple[int, int]] = {
    1: (1, 1), 2: (1, 1), 3: (1, 2), 4: (1, 2), 5: (2, 3),
    6: (2, 2), 7: (2, 3), 8: (2, 4), 9: (3, 4), 10: (3, 5), 11: (4, 5),
}
RELIEF_STREAK = 3  # lutas seguidas de ★★★★ ou mais…
RELIEF_FROM = 4  # …a partir destas estrelas
LOG_TURNS = 3  # turnos mostrados na tela
TURN_SECONDS = 45
AUTO_PAUSE_AFTER = 3  # turnos seguidos sem resposta
TEMPERED_LEVEL_SPAN = 10  # Temperados não têm teto de tier: até 10 níveis acima do piso


def render_path(monster_key: str) -> Path:
    return RENDERS_DIR / f"{monster_key}.png"


def tier_ceiling(tier: int) -> int:
    if tier >= rules.TEMPERED_TIER:
        return rules.TIER_MIN_LEVEL[tier] + TEMPERED_LEVEL_SPAN
    return rules.TIER_MIN_LEVEL[tier + 1] - 1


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
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def monster_key(self) -> str:
        return self.combat.monster.key

    @property
    def finished(self) -> bool:
        return bool(self.combat.result)


class HuntManager:
    """Guarda as caçadas ativas e o que cada caçador já sabe dos monstros."""

    def __init__(self, catalog: HuntingCatalog, service: HuntingService):
        self.catalog = catalog
        self.service = service
        self.sessions: dict[int, HuntSession] = {}
        self.recent_stars: dict[int, list[int]] = {}
        self.knowledge: dict[int, dict[str, set[str]]] = {}  # caçador -> monstro -> fraquezas vistas

    def session(self, user_id: int) -> HuntSession | None:
        return self.sessions.get(user_id)

    def unlocked_tiers(self, region_tiers: dict[str, int], region: str) -> list[int]:
        top = region_tiers.get(region, 1)
        return [t for t in range(1, top + 1) if monsters_of_tier(self.catalog, t)]

    async def start(self, user_id: int, region: str, tier: int, rng: random.Random | None = None) -> HuntSession:
        rng = rng or random.Random()
        if region not in REGIONS:
            raise HuntingError("unknown_region")
        current = self.sessions.get(user_id)
        if current and not current.finished:
            raise HuntingError("hunt_active")
        hunter = await self.service.require_hunter(user_id)
        tiers = await self.service.region_tiers(user_id)
        if tier > tiers.get(region, 1) or tier < 1:
            raise HuntingError("tier_locked", tier=tier)
        level = monster_level(hunter.level, tier, rng)
        monster_key, map_key = pick_monster(self.catalog, tier, rng)
        recent = self.recent_stars.setdefault(user_id, [])
        stars = stars_for(tier, recent, rng)
        loadout = await self.service.loadout(user_id)
        combat = new_combat(self.catalog, loadout, monster_key, tier, level, stars)
        session = HuntSession(
            user_id=user_id,
            region=region,
            tier=tier,
            map_key=map_key,
            combat=combat,
            known_weak=set(self.knowledge.get(user_id, {}).get(monster_key, set())),
        )
        self.sessions[user_id] = session
        recent.append(stars)
        del recent[:-RELIEF_STREAK]
        return session

    def act(self, session: HuntSession, action_key: str, rng: random.Random | None = None, *, timeout: bool = False) -> TurnResult:
        if session.finished:
            raise HuntingError("hunt_over")
        if timeout:
            action_key = default_action(session.combat)
            session.timeouts += 1
        else:
            session.timeouts = 0
        result = resolve_turn(session.combat, self.catalog, action_key, rng)
        session.log.append(TurnLog(session.combat.turn, result.events))
        del session.log[:-LOG_TURNS]
        session.mode = "main"
        for e in result.events:
            weak = e.data.get("weak") if e.kind == "hit" and e.who == "hunter" else ""
            if weak:
                session.known_weak.add(weak)
                self.knowledge.setdefault(session.user_id, {}).setdefault(session.monster_key, set()).add(weak)
        return result

    def should_auto_pause(self, session: HuntSession) -> bool:
        return session.timeouts >= AUTO_PAUSE_AFTER and not session.finished

    def give_up(self, session: HuntSession) -> None:
        session.combat.result = "derrota"

    def end(self, user_id: int) -> None:
        self.sessions.pop(user_id, None)
