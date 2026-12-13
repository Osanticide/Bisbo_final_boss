"""Jogos do cassino (parte 7A): coinflip, slots e dice.

Cada jogo decide primeiro se a pessoa ganhou (com a chance já ajustada
pela casa) e depois monta o que aparece na tela de acordo com o resultado.
O que aparece sempre bate com o que foi pago.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from bisbo.casino.house import win_chance

ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class Outcome:
    multiplier: Decimal  # quanto volta (× aposta). 0 = perdeu tudo
    display: tuple[str, ...]  # o que mostrar (moeda, rolos ou dados)
    label: str = ""  # chave do resultado (ex.: "three_diamond", "near_miss")


# --- Coinflip -------------------------------------------------------------------------------

COINFLIP_PAYOUT = Decimal("2")  # dobra a aposta
COINFLIP_BASE_CHANCE = 0.47


class Coin(StrEnum):
    HEADS = "heads"
    TAILS = "tails"


def play_coinflip(choice: Coin, factor: float, rng: random.Random) -> Outcome:
    won = rng.random() < win_chance(COINFLIP_BASE_CHANCE, factor)
    other = Coin.TAILS if choice is Coin.HEADS else Coin.HEADS
    side = choice if won else other
    return Outcome(COINFLIP_PAYOUT if won else ZERO, (side.value,), "win" if won else "loss")


# --- Slots ------------------------------------------------------------------------------------

DIAMOND, SEVEN, BELL, GRAPE, LEMON, CHERRY, SKULL, POOP = (
    "💎", "7️⃣", "🔔", "🍇", "🍋", "🍒", "💀", "💩",
)
SYMBOLS = (DIAMOND, SEVEN, BELL, GRAPE, LEMON, CHERRY, SKULL, POOP)
NON_CHERRY = tuple(s for s in SYMBOLS if s != CHERRY)


@dataclass(frozen=True, slots=True)
class SlotPrize:
    key: str
    symbols: str  # como aparece no guia
    multiplier: Decimal
    chance: float  # chance base (escondida)


# Da maior para a menor. Pares (fora a cereja) não pagam nada.
SLOT_PRIZES: tuple[SlotPrize, ...] = (
    SlotPrize("three_diamond", "💎 💎 💎", Decimal("100"), 0.001),
    SlotPrize("three_seven", "7️⃣ 7️⃣ 7️⃣", Decimal("40"), 0.002),
    SlotPrize("three_bell", "🔔 🔔 🔔", Decimal("20"), 0.006),
    SlotPrize("three_grape", "🍇 🍇 🍇", Decimal("8"), 0.010),
    SlotPrize("three_lemon", "🍋 🍋 🍋", Decimal("8"), 0.010),
    SlotPrize("three_cherry", "🍒 🍒 🍒", Decimal("5"), 0.016),
    SlotPrize("two_cherry", "🍒 🍒 em qualquer lugar", Decimal("2"), 0.070),
    # A "vitória disfarçada": paga metade da aposta, mas aparece como vitória.
    SlotPrize("one_cherry", "🍒 em qualquer lugar", Decimal("0.5"), 0.200),
)

NEAR_MISS_CHANCE = 0.35  # das derrotas que aparecem como "faltou pouco" (💎💎❌ / 7️⃣7️⃣❌)
_THREE = {
    "three_diamond": DIAMOND, "three_seven": SEVEN, "three_bell": BELL,
    "three_grape": GRAPE, "three_lemon": LEMON, "three_cherry": CHERRY,
}


def slots_return(factor: float = 1.0) -> float:
    """Quanto o slots devolve em média (para conferência e testes)."""

    return sum(min(p.chance * factor, 1.0) * float(p.multiplier) for p in SLOT_PRIZES)


def _losing_reels(rng: random.Random) -> tuple[str, str, str]:
    """Três rolos sem cereja e sem trinca."""

    while True:
        reels = tuple(rng.choice(NON_CHERRY) for _ in range(3))
        if not reels[0] == reels[1] == reels[2]:
            return reels  # type: ignore[return-value]


def _near_miss(rng: random.Random) -> tuple[str, str, str]:
    teaser = rng.choice((DIAMOND, DIAMOND, SEVEN))
    third = rng.choice([s for s in NON_CHERRY if s != teaser])
    return teaser, teaser, third


def _cherry_reels(count: int, rng: random.Random) -> tuple[str, ...]:
    reels = [CHERRY] * count + [rng.choice(NON_CHERRY) for _ in range(3 - count)]
    rng.shuffle(reels)
    return tuple(reels)


def play_slots(factor: float, rng: random.Random) -> Outcome:
    scale = min(factor, 0.95 / sum(p.chance for p in SLOT_PRIZES))
    roll = rng.random()
    acc = 0.0
    for prize in SLOT_PRIZES:
        acc += prize.chance * scale
        if roll < acc:
            if prize.key in _THREE:
                symbol = _THREE[prize.key]
                reels: tuple[str, ...] = (symbol, symbol, symbol)
            else:
                reels = _cherry_reels(2 if prize.key == "two_cherry" else 1, rng)
            return Outcome(prize.multiplier, reels, prize.key)

    if rng.random() < NEAR_MISS_CHANCE:
        return Outcome(ZERO, _near_miss(rng), "near_miss")
    return Outcome(ZERO, _losing_reels(rng), "loss")


# --- Dice -------------------------------------------------------------------------------------


class DiceBet(StrEnum):
    HIGH = "high"  # soma acima de 7
    LOW = "low"  # soma abaixo de 7
    SEVEN = "seven"  # soma exatamente 7
    DOUBLE = "double"  # os dois dados iguais


DICE_PAYOUTS: dict[DiceBet, Decimal] = {
    DiceBet.HIGH: Decimal("2.2"),
    DiceBet.LOW: Decimal("2.2"),
    DiceBet.SEVEN: Decimal("5"),
    DiceBet.DOUBLE: Decimal("5"),
}

ALL_ROLLS = tuple((a, b) for a in range(1, 7) for b in range(1, 7))


def dice_wins(bet: DiceBet, roll: tuple[int, int]) -> bool:
    total = roll[0] + roll[1]
    if bet is DiceBet.HIGH:
        return total > 7
    if bet is DiceBet.LOW:
        return total < 7
    if bet is DiceBet.SEVEN:
        return total == 7
    return roll[0] == roll[1]


def dice_base_chance(bet: DiceBet) -> float:
    return sum(dice_wins(bet, roll) for roll in ALL_ROLLS) / len(ALL_ROLLS)


def play_dice(bet: DiceBet, factor: float, rng: random.Random) -> Outcome:
    won = rng.random() < win_chance(dice_base_chance(bet), factor)
    options = [roll for roll in ALL_ROLLS if dice_wins(bet, roll) == won]
    roll = rng.choice(options)
    multiplier = DICE_PAYOUTS[bet] if won else ZERO
    return Outcome(multiplier, (str(roll[0]), str(roll[1])), "win" if won else "loss")
