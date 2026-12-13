"""Blackjack (21) da parte 7C: só regras e contas, sem Discord.

Mesa do Bisbo:
- 6 baralhos, embaralhados a cada mão.
- O dealer pede carta até 17 e também no 17 "mole" (com Ás valendo 11).
- O dealer confere o 21 de cara logo no começo.
- Vitória paga 2× a aposta (o 21 de cara também). Empate: a casa ganha.
- Dobrar: só com as duas primeiras cartas; dobra a aposta, recebe uma carta e para.

Regras escondidas (fator de sorte, veja house.py):
- fator < 1 (calor/ressaca): quando o dealer ia estourar, com chance (1 − fator)
  ele troca a carta por outra.
- fator > 1 (isca): quando a pessoa pede carta e ia estourar, com chance
  (fator − 1) a carta é trocada por outra.
"""

import random
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

DECKS = 6
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
SUITS = ("♠", "♥", "♦", "♣")
WIN_MULTIPLIER = Decimal("2")


@dataclass(frozen=True, slots=True)
class Card:
    rank: str
    suit: str

    @property
    def points(self) -> int:
        if self.rank == "A":
            return 11
        if self.rank in ("J", "Q", "K"):
            return 10
        return int(self.rank)

    def __str__(self) -> str:
        return f"{self.rank}{self.suit}"


def hand_value(cards: list[Card]) -> tuple[int, bool]:
    """(total, é "mole"?) — mole = tem um Ás contando 11."""

    total = sum(card.points for card in cards)
    aces = sum(card.rank == "A" for card in cards)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total, aces > 0


def is_blackjack(cards: list[Card]) -> bool:
    return len(cards) == 2 and hand_value(cards)[0] == 21


class Result(StrEnum):
    BLACKJACK = "blackjack"  # 21 de cara (ganhou)
    WIN = "win"  # maior que o dealer
    DEALER_BUST = "dealer_bust"  # dealer estourou (ganhou)
    BUST = "bust"  # você estourou (perdeu)
    LOSE = "lose"  # dealer maior (perdeu)
    PUSH = "push"  # empate (a casa ganha)
    DEALER_BLACKJACK = "dealer_blackjack"  # dealer com 21 de cara (perdeu)

    @property
    def won(self) -> bool:
        return self in (Result.BLACKJACK, Result.WIN, Result.DEALER_BUST)


@dataclass
class BlackjackHand:
    factor: float
    rng: random.Random
    shoe: list[Card] = field(default_factory=list)
    player: list[Card] = field(default_factory=list)
    dealer: list[Card] = field(default_factory=list)
    doubled: bool = False
    result: Result | None = None

    def __post_init__(self) -> None:
        if not self.shoe:
            self.shoe = [Card(r, s) for _ in range(DECKS) for r in RANKS for s in SUITS]
            self.rng.shuffle(self.shoe)

    # --- andamento ---------------------------------------------------------------------------------

    def deal(self) -> None:
        self.player = [self._draw(), self._draw()]
        self.dealer = [self._draw(), self._draw()]
        player_bj, dealer_bj = is_blackjack(self.player), is_blackjack(self.dealer)
        if player_bj and dealer_bj:
            self.result = Result.PUSH
        elif dealer_bj:
            self.result = Result.DEALER_BLACKJACK
        elif player_bj:
            self.result = Result.BLACKJACK

    @property
    def finished(self) -> bool:
        return self.result is not None

    @property
    def can_double(self) -> bool:
        return not self.finished and len(self.player) == 2 and not self.doubled

    def hit(self) -> None:
        card = self._draw()
        if self._would_bust(self.player, card) and self.factor > 1:
            if self.rng.random() < self.factor - 1:
                card = self._draw()  # isca: a casa "deixa passar"
        self.player.append(card)
        total, _ = hand_value(self.player)
        if total > 21:
            self.result = Result.BUST
        elif total == 21:
            self.stand()

    def double(self) -> None:
        self.doubled = True
        self.hit()
        if not self.finished:
            self.stand()

    def stand(self) -> None:
        while True:
            total, soft = hand_value(self.dealer)
            if total > 17 or (total == 17 and not soft):
                break
            card = self._draw()
            if self._would_bust(self.dealer, card) and self.factor < 1:
                if self.rng.random() < 1 - self.factor:
                    card = self._draw()  # calor: o dealer escapa de estourar
            self.dealer.append(card)

        player, _ = hand_value(self.player)
        dealer, _ = hand_value(self.dealer)
        if dealer > 21:
            self.result = Result.DEALER_BUST
        elif player > dealer:
            self.result = Result.WIN
        elif player == dealer:
            self.result = Result.PUSH
        else:
            self.result = Result.LOSE

    @property
    def multiplier(self) -> Decimal:
        """Quanto volta (× a aposta total, já contando o dobro)."""

        return WIN_MULTIPLIER if self.result is not None and self.result.won else Decimal("0")

    # --- auxiliares ---------------------------------------------------------------------------------

    def _draw(self) -> Card:
        if not self.shoe:
            self.__post_init__()
        return self.shoe.pop()

    @staticmethod
    def _would_bust(cards: list[Card], card: Card) -> bool:
        return hand_value([*cards, card])[0] > 21


def simple_strategy(hand: BlackjackHand) -> str:
    """Estratégia simples (usada só nos testes para medir a devolução)."""

    total, soft = hand_value(hand.player)
    up = hand.dealer[0].points
    if hand.can_double and total in (10, 11) and up <= 9:
        return "double"
    if soft:
        return "hit" if total <= 17 else "stand"
    if total <= 11:
        return "hit"
    if total <= 16:
        return "stand" if 2 <= up <= 6 else "hit"
    return "stand"


def simulate_return(factor: float, hands: int, seed: int = 1) -> float:
    """Devolução média com a estratégia simples (aposta dobrada conta 2)."""

    rng = random.Random(seed)
    bet_total = 0.0
    paid = 0.0
    for _ in range(hands):
        hand = BlackjackHand(factor=factor, rng=rng)
        hand.deal()
        while not hand.finished:
            move = simple_strategy(hand)
            if move == "double":
                hand.double()
            elif move == "hit":
                hand.hit()
            else:
                hand.stand()
        bet = 2.0 if hand.doubled else 1.0
        bet_total += bet
        paid += bet * float(hand.multiplier)
    return paid / bet_total
