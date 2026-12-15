"""A maré do cassino (escondida): um ciclo de sorte por sessão de cada pessoa.

Sessão = sequência de jogadas nos jogos solo (coinflip, slots, dice, crash,
mines, scratch, blackjack). Ela acaba quando a pessoa fica 30 minutos sem
jogar (2 horas, se estiver no Abismo). Dentro da sessão, a sorte passa por:

1. Aquecimento (×1,25): as primeiras 4 a 6 jogadas. Só nas 2 primeiras
   sessões do dia; a partir da 3ª, a sessão já começa na Virada.
2. Virada (×0,8): até a pessoa perder tudo o que ganhou e mais um tanto
   igual (lucro da sessão ≤ −maior lucro que ela teve), com no mínimo 3 jogadas.
3. Recuperação (×1,15): as 3 a 5 jogadas seguintes.
4. Abismo (×0,7): daí em diante, até a pausa de 2 horas.

Fôlego: 3 derrotas seguidas no mesmo jogo → ×1,3; 5 ou mais → ×1,8
(zera ao ganhar qualquer coisa). Evita filas enormes de derrotas.

Tudo aqui é sem Discord e sem banco. Explicado no REGRAS_DA_CASA.txt.
"""

import random
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from bisbo.rewards.rules import BRASILIA

SESSION_GAP = timedelta(minutes=30)
ABYSS_GAP = timedelta(hours=2)
WARMUP_SESSIONS_PER_DAY = 2
WARMUP_PLAYS = (4, 6)  # sorteado a cada sessão
REBOUND_PLAYS = (3, 5)
DROP_MIN_PLAYS = 3

# Jogos que entram na maré (os em grupo ficam de fora).
TIDE_GAMES = frozenset({"coinflip", "slots", "dice", "crash", "mines", "scratch", "blackjack"})


class Phase(StrEnum):
    WARMUP = "warmup"  # Aquecimento
    DROP = "drop"  # Virada
    REBOUND = "rebound"  # Recuperação
    ABYSS = "abyss"  # Abismo


PHASE_FACTOR: dict[Phase, float] = {
    Phase.WARMUP: 1.25,
    Phase.DROP: 0.8,
    Phase.REBOUND: 1.15,
    Phase.ABYSS: 0.7,
}


@dataclass(frozen=True, slots=True)
class Tide:
    phase: Phase
    phase_plays: int  # jogadas já feitas nesta fase
    phase_target: int  # quantas jogadas a fase dura (Aquecimento e Recuperação)
    session_profit: Decimal
    peak_profit: Decimal  # maior lucro que a sessão já teve
    last_play_at: datetime
    day: date  # dia (Brasília) da contagem de sessões
    sessions_today: int

    @property
    def factor(self) -> float:
        return PHASE_FACTOR[self.phase]


def _local_day(moment: datetime) -> date:
    return moment.astimezone(BRASILIA).date()


def session_ended(tide: Tide, now: datetime) -> bool:
    gap = ABYSS_GAP if tide.phase is Phase.ABYSS else SESSION_GAP
    return now - tide.last_play_at >= gap


def start_play(tide: Tide | None, now: datetime, rng: random.Random) -> Tide:
    """Estado da maré na hora de jogar (começa uma sessão nova se for o caso)."""

    if tide is not None and not session_ended(tide, now):
        return tide

    today = _local_day(now)
    sessions = (tide.sessions_today if tide is not None and tide.day == today else 0) + 1
    warm = sessions <= WARMUP_SESSIONS_PER_DAY
    return Tide(
        phase=Phase.WARMUP if warm else Phase.DROP,
        phase_plays=0,
        phase_target=rng.randint(*WARMUP_PLAYS) if warm else 0,
        session_profit=Decimal("0.00"),
        peak_profit=Decimal("0.00"),
        last_play_at=now,
        day=today,
        sessions_today=sessions,
    )


def after_play(tide: Tide, net: Decimal, now: datetime, rng: random.Random) -> Tide:
    """Atualiza a maré depois de uma jogada (net = prêmio − aposta)."""

    profit = tide.session_profit + net
    tide = replace(
        tide,
        phase_plays=tide.phase_plays + 1,
        session_profit=profit,
        peak_profit=max(tide.peak_profit, profit),
        last_play_at=now,
    )

    if tide.phase is Phase.WARMUP and tide.phase_plays >= tide.phase_target:
        return replace(tide, phase=Phase.DROP, phase_plays=0, phase_target=0)

    if tide.phase is Phase.DROP and tide.phase_plays >= DROP_MIN_PLAYS:
        # Perdeu tudo o que ganhou e mais um tanto igual.
        if profit < 0 and profit <= -tide.peak_profit:
            return replace(
                tide, phase=Phase.REBOUND, phase_plays=0, phase_target=rng.randint(*REBOUND_PLAYS)
            )

    if tide.phase is Phase.REBOUND and tide.phase_plays >= tide.phase_target:
        return replace(tide, phase=Phase.ABYSS, phase_plays=0, phase_target=0)

    return tide


# --- Fôlego: alívio contra derrotas seguidas --------------------------------------------------

STREAK_STEPS: tuple[tuple[int, float], ...] = (
    # (a partir de tantas derrotas seguidas no mesmo jogo, fator)
    (5, 1.8),
    (3, 1.3),
)


def streak_factor(losses_in_a_row: int) -> float:
    for threshold, factor in STREAK_STEPS:
        if losses_in_a_row >= threshold:
            return factor
    return 1.0


def count_loss_streak(payouts_newest_first: list[Decimal]) -> int:
    """Derrotas seguidas = jogadas sem prêmio nenhum, da mais nova para trás."""

    count = 0
    for payout in payouts_newest_first:
        if payout > 0:
            break
        count += 1
    return count
