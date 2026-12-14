"""Jogos de mesa da parte 7D: Roulette, Roulette Master, Race e a conta do pote.

Só regras e contas, sem Discord. Não há regras pessoais escondidas aqui:
a bola, a corrida e o evento do bolão são os mesmos para todo mundo.
"""

import random
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

CENT = Decimal("0.01")
TABLE_SECONDS = 60  # quanto tempo a mesa fica aberta para apostas

# --- Roleta -------------------------------------------------------------------------------------

# Roleta de 37 casas: 0 (verde) e 1 a 36 (18 vermelhas, 18 pretas).
RED_NUMBERS = frozenset({1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36})
POCKETS = tuple(range(37))


class RouletteBet(StrEnum):
    RED = "red"
    BLACK = "black"
    GREEN = "green"
    EVEN = "even"
    ODD = "odd"
    NUMBER = "number"


class BetGroup(StrEnum):
    COLOR = "color"
    PARITY = "parity"
    NUMBER = "number"


BET_GROUP = {
    RouletteBet.RED: BetGroup.COLOR,
    RouletteBet.BLACK: BetGroup.COLOR,
    RouletteBet.GREEN: BetGroup.COLOR,
    RouletteBet.EVEN: BetGroup.PARITY,
    RouletteBet.ODD: BetGroup.PARITY,
    RouletteBet.NUMBER: BetGroup.NUMBER,
}


@dataclass(frozen=True, slots=True)
class RouletteKind:
    game: str
    payouts: dict[RouletteBet, Decimal]
    one_bet_only: bool  # True = uma aposta por rodada; False = uma de cada tipo


ROULETTE = RouletteKind(
    game="roulette",
    payouts={
        RouletteBet.RED: Decimal("1.5"),
        RouletteBet.BLACK: Decimal("1.5"),
        RouletteBet.GREEN: Decimal("2.5"),
        RouletteBet.EVEN: Decimal("1.5"),
        RouletteBet.ODD: Decimal("1.5"),
        RouletteBet.NUMBER: Decimal("2.5"),
    },
    one_bet_only=True,
)

ROULETTE_MASTER = RouletteKind(
    game="roulettemaster",
    payouts={
        RouletteBet.RED: Decimal("1.3"),
        RouletteBet.BLACK: Decimal("1.3"),
        RouletteBet.GREEN: Decimal("2"),
        RouletteBet.EVEN: Decimal("1.3"),
        RouletteBet.ODD: Decimal("1.3"),
        RouletteBet.NUMBER: Decimal("2"),
    },
    one_bet_only=False,
)


def pocket_color(number: int) -> str:
    if number == 0:
        return "green"
    return "red" if number in RED_NUMBERS else "black"


def roulette_wins(bet: RouletteBet, number: int | None, pocket: int) -> bool:
    if bet is RouletteBet.NUMBER:
        return number == pocket
    if bet in (RouletteBet.RED, RouletteBet.BLACK, RouletteBet.GREEN):
        return pocket_color(pocket) == bet.value
    if pocket == 0:
        return False  # o 0 não é par nem ímpar
    return (pocket % 2 == 0) == (bet is RouletteBet.EVEN)


def spin(rng: random.Random) -> int:
    return rng.choice(POCKETS)


def encode_choice(bet: RouletteBet, number: int | None = None) -> str:
    """Como a aposta fica guardada no banco: "red", "number:17"..."""

    return f"number:{number}" if bet is RouletteBet.NUMBER else bet.value


def decode_choice(choice: str) -> tuple[RouletteBet, int | None]:
    if choice.startswith("number:"):
        return RouletteBet.NUMBER, int(choice.split(":", 1)[1])
    return RouletteBet(choice), None


def roulette_return(kind: RouletteKind, bet: RouletteBet) -> float:
    number = 17 if bet is RouletteBet.NUMBER else None
    wins = sum(roulette_wins(bet, number, pocket) for pocket in POCKETS)
    return wins / len(POCKETS) * float(kind.payouts[bet])


# --- Race ---------------------------------------------------------------------------------------

SNAILS = ("🔴", "🟠", "🟡", "🟢", "🔵")
TRACK_LENGTH = 12
RACE_TICK_SECONDS = 1.5


def race_steps(rng: random.Random) -> list[list[int]]:
    """Simula a corrida. Devolve a posição de cada caracol a cada passo.
    O vencedor é o primeiro a cruzar; empate é decidido no sorteio."""

    positions = [0] * len(SNAILS)
    frames = [positions[:]]
    while max(positions) < TRACK_LENGTH:
        positions = [p + rng.choice((0, 1, 1, 2, 2, 3)) for p in positions]
        frames.append(positions[:])
    return frames


def race_winner(frames: list[list[int]], rng: random.Random) -> int:
    last = frames[-1]
    leaders = [i for i, p in enumerate(last) if p == max(last)]
    return rng.choice(leaders)


# --- Pote dividido (Race e Pool) -----------------------------------------------------------------

POT_HOUSE_CUT = Decimal("0.10")  # a casa tira 10% do pote quando há ganhadores


@dataclass(frozen=True, slots=True)
class PotSplit:
    payouts: dict[int, Decimal]  # id da aposta → quanto recebe
    house: Decimal  # parte da casa (segue a regra: 15% jackpot / 85% Bisbo)
    to_jackpot: Decimal  # vai direto para o jackpot (ninguém acertou)


def split_pot(bets: dict[int, Decimal], winners: set[int]) -> PotSplit:
    """bets: id da aposta → valor. winners: ids das apostas que acertaram."""

    pot = sum(bets.values(), Decimal("0"))
    winning = sum((bets[i] for i in winners), Decimal("0"))
    if winning <= 0:
        return PotSplit(payouts={}, house=Decimal("0.00"), to_jackpot=pot)

    cut = (pot * POT_HOUSE_CUT).quantize(CENT, rounding=ROUND_DOWN)
    prize_pool = pot - cut
    payouts = {
        i: (prize_pool * bets[i] / winning).quantize(CENT, rounding=ROUND_DOWN) for i in winners
    }
    # Os centavos que sobram do arredondamento ficam com a casa.
    house = pot - sum(payouts.values(), Decimal("0"))
    return PotSplit(payouts=payouts, house=house, to_jackpot=Decimal("0.00"))


# --- Pool ---------------------------------------------------------------------------------------

POOL_MIN_OPTIONS = 2
POOL_MAX_OPTIONS = 5
POOL_QUESTION_MAX = 200
POOL_OPTION_MAX = 60
POOL_EXPIRY_DAYS = 7


class PoolStatus(StrEnum):
    OPEN = "open"  # aceitando apostas
    CLOSED = "closed"  # apostas fechadas, esperando o resultado
    RESOLVED = "resolved"
    CANCELLED = "cancelled"


def parse_pool_options(text: str) -> list[str]:
    """Uma opção por linha; linhas vazias são ignoradas."""

    return [line.strip() for line in text.splitlines() if line.strip()]
