"""Formatação de texto sem depender do Discord."""

PROGRESS_FILLED = "🟩"
PROGRESS_EMPTY = "⬜"


def progress_bar(current: int, total: int, size: int = 10) -> str:
    """Barra de progresso em blocos, como a do Bisbo."""

    if total <= 0:
        ratio = 0.0
    else:
        ratio = max(0.0, min(current / total, 1.0))

    filled = int(ratio * size)
    return PROGRESS_FILLED * filled + PROGRESS_EMPTY * (size - filled)
