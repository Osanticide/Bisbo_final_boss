"""Jogos da parte 7B: Crash (solo e em grupo), Mines e Scratch.

Só regras e contas, sem Discord. O fator de sorte (calor, isca, ressaca)
vem da casa (house.py); no Crash em grupo ele é sempre 1.
"""

import math
import random
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

ZERO = Decimal("0")
HUNDREDTH = Decimal("0.01")

# --- Crash ------------------------------------------------------------------------------------

CRASH_EDGE = 0.10  # vantagem da casa: devolve ~90%, qualquer que seja a hora de sacar
CRASH_MAX = Decimal("1000")  # o foguete nunca passa disso
CRASH_DOUBLE_SECONDS = 6.0  # o multiplicador dobra a cada 6 segundos
CRASH_TICK_SECONDS = 1.2  # de quanto em quanto tempo a mensagem atualiza
_CRASH_RATE = math.log(2) / CRASH_DOUBLE_SECONDS


def crash_point(factor: float, rng: random.Random) -> Decimal:
    """Onde o foguete explode.

    Chance de passar de x = (1 − vantagem) × fator / x. Se der menos que 1,00,
    o foguete explode na decolagem.
    """

    u = 1.0 - rng.random()  # (0, 1]
    point = (1.0 - CRASH_EDGE) * factor / u
    if point < 1.0:
        return Decimal("1.00")
    value = Decimal(str(point)).quantize(HUNDREDTH, rounding=ROUND_DOWN)
    return min(value, CRASH_MAX)


def crash_multiplier_at(seconds: float) -> Decimal:
    """Multiplicador depois de `seconds` de voo (1,00 na decolagem)."""

    value = math.exp(_CRASH_RATE * max(seconds, 0.0))
    return min(Decimal(str(value)).quantize(HUNDREDTH, rounding=ROUND_DOWN), CRASH_MAX)


def crash_seconds_to(multiplier: Decimal) -> float:
    """Quanto tempo de voo até chegar a `multiplier`."""

    return math.log(float(max(multiplier, Decimal("1")))) / _CRASH_RATE


# --- Mines ------------------------------------------------------------------------------------

MINES_ROWS = 4
MINES_COLUMNS = 5
MINES_CELLS = MINES_ROWS * MINES_COLUMNS
MINES_OPTIONS = (1, 3, 5, 10, 15)
MINES_EDGE = Decimal("0.10")
MINES_MAX_SAFE_CHANCE = 0.99
MINES_MAX = Decimal("1000")  # teto do multiplicador


def mines_multiplier(mines: int, found: int) -> Decimal:
    """Quanto paga sacar depois de achar `found` diamantes (com a vantagem da casa)."""

    if found <= 0:
        return Decimal("1.00")
    fair = Decimal(1)
    for i in range(found):
        fair *= Decimal(MINES_CELLS - i) / Decimal(MINES_CELLS - mines - i)
    value = ((1 - MINES_EDGE) * fair).quantize(HUNDREDTH, rounding=ROUND_DOWN)
    return min(value, MINES_MAX)


class CellState(StrEnum):
    HIDDEN = "hidden"
    DIAMOND = "diamond"
    MINE = "mine"  # mina que explodiu (a clicada)
    MINE_SHOWN = "mine_shown"  # mina mostrada no fim


@dataclass
class MinesBoard:
    """Campo minado de 20 casas. As minas são decididas na hora do clique
    (o que aparece no fim é sempre coerente com o número de minas)."""

    mines: int
    factor: float
    cells: list[CellState] = field(default_factory=lambda: [CellState.HIDDEN] * MINES_CELLS)
    exploded: bool = False

    @property
    def found(self) -> int:
        return self.cells.count(CellState.DIAMOND)

    @property
    def safe_left(self) -> int:
        return MINES_CELLS - self.mines - self.found

    @property
    def finished(self) -> bool:
        return self.exploded or self.safe_left == 0

    @property
    def multiplier(self) -> Decimal:
        return mines_multiplier(self.mines, self.found)

    @property
    def next_multiplier(self) -> Decimal:
        return mines_multiplier(self.mines, self.found + 1)

    def reveal(self, index: int, rng: random.Random) -> bool:
        """Abre uma casa. Devolve True se era diamante."""

        if self.finished or self.cells[index] is not CellState.HIDDEN:
            return self.cells[index] is CellState.DIAMOND

        hidden = self.cells.count(CellState.HIDDEN)
        natural = self.safe_left / hidden
        chance = min(natural * self.factor, MINES_MAX_SAFE_CHANCE)
        if rng.random() < chance:
            self.cells[index] = CellState.DIAMOND
            return True

        self.cells[index] = CellState.MINE
        self.exploded = True
        self._place_remaining_mines(rng, already=1)
        return False

    def show_mines(self, rng: random.Random) -> None:
        """No fim (saque), mostra onde estavam as minas."""

        if not self.exploded and CellState.MINE_SHOWN not in self.cells:
            self._place_remaining_mines(rng, already=0)

    def _place_remaining_mines(self, rng: random.Random, *, already: int) -> None:
        hidden = [i for i, cell in enumerate(self.cells) if cell is CellState.HIDDEN]
        for i in rng.sample(hidden, min(self.mines - already, len(hidden))):
            self.cells[i] = CellState.MINE_SHOWN


# --- Scratch -----------------------------------------------------------------------------------

SCRATCH_CELLS = 9
SCRATCH_FILLER = "💀"  # símbolo que nunca forma prêmio


class Ticket(StrEnum):
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"


@dataclass(frozen=True, slots=True)
class ScratchPrize:
    symbol: str
    multiplier: Decimal  # × o preço do bilhete
    chance: float  # chance base (escondida)


@dataclass(frozen=True, slots=True)
class TicketKind:
    price: Decimal
    prizes: tuple[ScratchPrize, ...]  # do maior para o menor


TICKETS: dict[Ticket, TicketKind] = {
    Ticket.BRONZE: TicketKind(
        Decimal("100"),
        (
            ScratchPrize("💎", Decimal("100"), 0.001),
            ScratchPrize("💰", Decimal("20"), 0.006),
            ScratchPrize("🔔", Decimal("5"), 0.03),
            ScratchPrize("⭐", Decimal("2"), 0.10),
            ScratchPrize("🍀", Decimal("1"), 0.18),
        ),
    ),
    Ticket.SILVER: TicketKind(
        Decimal("1000"),
        (
            ScratchPrize("💎", Decimal("250"), 0.0004),
            ScratchPrize("💰", Decimal("25"), 0.006),
            ScratchPrize("🔔", Decimal("5"), 0.03),
            ScratchPrize("⭐", Decimal("2"), 0.08),
            ScratchPrize("🍀", Decimal("1"), 0.15),
        ),
    ),
    Ticket.GOLD: TicketKind(
        Decimal("10000"),
        (
            ScratchPrize("💎", Decimal("1000"), 0.0001),
            ScratchPrize("💰", Decimal("50"), 0.003),
            ScratchPrize("🔔", Decimal("10"), 0.015),
            ScratchPrize("⭐", Decimal("3"), 0.06),
            ScratchPrize("🍀", Decimal("1"), 0.12),
        ),
    ),
}

SCRATCH_NEAR_MISS_CHANCE = 0.5  # das derrotas que mostram 💎 💎 (faltou um)


def scratch_return(ticket: Ticket, factor: float = 1.0) -> float:
    return sum(p.chance * factor * float(p.multiplier) for p in TICKETS[ticket].prizes)


@dataclass(frozen=True, slots=True)
class ScratchCard:
    ticket: Ticket
    cells: tuple[str, ...]  # 9 símbolos
    prize: ScratchPrize | None

    @property
    def multiplier(self) -> Decimal:
        return self.prize.multiplier if self.prize else ZERO


def _fill(cells: list[str | None], symbols: list[str], rng: random.Random) -> None:
    """Completa as casas vazias sem formar nenhuma trinca nova."""

    counts = {s: cells.count(s) for s in symbols}
    for i, cell in enumerate(cells):
        if cell is None:
            options = [s for s in symbols if counts[s] < 2]
            choice = rng.choice(options)
            cells[i] = choice
            counts[choice] += 1


def play_scratch(ticket: Ticket, factor: float, rng: random.Random) -> ScratchCard:
    kind = TICKETS[ticket]
    symbols = [p.symbol for p in kind.prizes] + [SCRATCH_FILLER]

    roll = rng.random()
    acc = 0.0
    winner: ScratchPrize | None = None
    for prize in kind.prizes:
        acc += min(prize.chance * factor, 1.0)
        if roll < acc:
            winner = prize
            break

    cells: list[str | None] = [None] * SCRATCH_CELLS
    positions = list(range(SCRATCH_CELLS))
    rng.shuffle(positions)

    if winner is not None:
        for i in positions[:3]:
            cells[i] = winner.symbol
        others = [s for s in symbols if s != winner.symbol]
        _fill(cells, others, rng)
    else:
        if rng.random() < SCRATCH_NEAR_MISS_CHANCE:
            top = kind.prizes[0].symbol
            for i in positions[:2]:
                cells[i] = top
        _fill(cells, symbols, rng)

    return ScratchCard(ticket, tuple(cells), winner)  # type: ignore[arg-type]
