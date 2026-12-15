"""Regras escondidas da casa. NUNCA aparecem no guia.

Tudo aqui está explicado em linguagem simples no REGRAS_DA_CASA.txt
(na raiz do projeto). Mudou um número aqui? Atualize o txt também.

O "fator de sorte" multiplica a chance de vitória de cada jogada:
1,0 = normal; 0,5 = metade da chance; 0 = derrota garantida.

Fator de uma jogada = calor × maré × fôlego × ressaca
(a maré e o fôlego ficam em tide.py).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from bisbo.casino.tide import Phase, PHASE_FACTOR, streak_factor

CENT = Decimal("0.01")

# --- Divisão da perda ------------------------------------------------------------------
JACKPOT_SHARE = Decimal("0.15")  # 15% da perda vai para o Jackpot do Bisbo (o resto, para o Bisbo)

# --- Calor: lucro no cassino nas últimas 24h → fator ---------------------------------------
HEAT_WINDOW = timedelta(hours=24)
HEAT_TIERS: tuple[tuple[Decimal, float], ...] = (
    # (a partir deste lucro, fator) — do maior para o menor; nunca abaixo de 0,7
    (Decimal("60000"), 0.70),
    (Decimal("30000"), 0.80),
    (Decimal("10000"), 0.90),
)

# --- Teto: nenhuma jogada passa desta chance de vitória --------------------------------------
MAX_WIN_CHANCE = 0.95


@dataclass(frozen=True, slots=True)
class HangoverRule:
    """Depois de uma vitória de pelo menos min_multiplier, as próximas
    `plays` jogadas desse jogo, dentro de `duration`, usam `factor`."""

    min_multiplier: Decimal
    plays: int
    duration: timedelta
    factor: float  # 0 = derrota garantida


HANGOVER: dict[str, HangoverRule] = {
    # Ganhou na moeda: as próximas 3 jogadas em 1 hora são derrota.
    "coinflip": HangoverRule(Decimal("2"), plays=3, duration=timedelta(hours=1), factor=0.0),
    # Prêmio de 10× ou mais no slots: 5 jogadas em 1 hora com fator 0,7.
    "slots": HangoverRule(Decimal("10"), plays=5, duration=timedelta(hours=1), factor=0.7),
    # Acertou o 7 ou a dupla nos dados (5×): 3 jogadas em 1 hora com fator 0,7.
    "dice": HangoverRule(Decimal("5"), plays=3, duration=timedelta(hours=1), factor=0.7),
    # Sacou em 10× ou mais no Crash solo: 3 foguetes em 1 hora com fator 0,7.
    "crash": HangoverRule(Decimal("10"), plays=3, duration=timedelta(hours=1), factor=0.7),
    # Sacou em 10× ou mais no Mines: 3 jogos em 1 hora com fator 0,7 por casa.
    "mines": HangoverRule(Decimal("10"), plays=3, duration=timedelta(hours=1), factor=0.7),
    # Bilhete de 20× ou mais: 3 bilhetes em 1 hora com fator 0,7.
    "scratch": HangoverRule(Decimal("20"), plays=3, duration=timedelta(hours=1), factor=0.7),
    # Ganhou no Blackjack: as próximas 2 mãos, dentro de 1 hora, com fator 0,7.
    "blackjack": HangoverRule(Decimal("2"), plays=2, duration=timedelta(hours=1), factor=0.7),
    # O Crash em grupo não tem regras pessoais (o foguete é o mesmo para todos).
}

# Jogos sem regras pessoais (sem calor, maré, fôlego nem ressaca).
NO_HOUSE_RULES = frozenset({"crashparty"})

# --- Anúncio escandaloso --------------------------------------------------------------------
ANNOUNCE_MULTIPLIER = Decimal("10")  # prêmio de 10× a aposta ou mais
ANNOUNCE_PROFIT = Decimal("20000")  # ou lucro de 20.000 CP ou mais numa jogada


@dataclass(frozen=True, slots=True)
class Hangover:
    remaining: int
    expires_at: datetime

    def active(self, now: datetime) -> bool:
        return self.remaining > 0 and now < self.expires_at


@dataclass(frozen=True, slots=True)
class HouseState:
    """O que a casa sabe da pessoa antes da jogada."""

    profit_24h: Decimal
    phase: Phase | None  # fase da maré nesta jogada
    loss_streak: int  # derrotas seguidas neste jogo
    hangover: Hangover | None


@dataclass(frozen=True, slots=True)
class Luck:
    factor: float
    heat: float
    tide: float
    streak: float
    hangover: bool


def heat_factor(profit_24h: Decimal) -> float:
    for threshold, factor in HEAT_TIERS:
        if profit_24h >= threshold:
            return factor
    return 1.0


def luck_for(game: str, state: HouseState, now: datetime) -> Luck:
    if game in NO_HOUSE_RULES:
        return Luck(factor=1.0, heat=1.0, tide=1.0, streak=1.0, hangover=False)

    heat = heat_factor(state.profit_24h)
    tide = PHASE_FACTOR[state.phase] if state.phase is not None else 1.0
    streak = streak_factor(state.loss_streak)
    factor = heat * tide * streak

    in_hangover = (
        game in HANGOVER and state.hangover is not None and state.hangover.active(now)
    )
    if in_hangover:
        factor *= HANGOVER[game].factor

    return Luck(factor=factor, heat=heat, tide=tide, streak=streak, hangover=in_hangover)


def win_chance(base: float, factor: float) -> float:
    return max(0.0, min(base * factor, MAX_WIN_CHANCE))


def next_hangover(
    game: str, current: Hangover | None, multiplier: Decimal, now: datetime
) -> Hangover | None:
    """Estado da ressaca depois da jogada (None = sem ressaca)."""

    rule = HANGOVER.get(game)
    if rule is None:
        return None

    if multiplier >= rule.min_multiplier:
        return Hangover(remaining=rule.plays, expires_at=now + rule.duration)

    if current is not None and current.active(now):
        remaining = current.remaining - 1
        return Hangover(remaining, current.expires_at) if remaining > 0 else None

    return None


def split_loss(loss: Decimal) -> tuple[Decimal, Decimal]:
    """Perda → (parte do jackpot, parte do Bisbo)."""

    if loss <= 0:
        return Decimal("0.00"), Decimal("0.00")
    jackpot = (loss * JACKPOT_SHARE).quantize(CENT, rounding=ROUND_DOWN)
    return jackpot, loss - jackpot


def should_announce(bet: Decimal, payout: Decimal) -> bool:
    if payout <= bet:
        return False
    return payout >= bet * ANNOUNCE_MULTIPLIER or payout - bet >= ANNOUNCE_PROFIT
