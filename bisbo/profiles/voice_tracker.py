"""Contagem do tempo em call, em memória.

O tracker só acumula segundos. Quem grava no banco é o cog, de tempos
em tempos (e ao desligar), chamando collect(). Assim, mesmo que o bot
caia, perde-se no máximo o último intervalo.
"""

import time
from collections.abc import Callable, Iterable


class VoiceTracker:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        # user_id -> instante a partir do qual o tempo ainda não foi contado
        self._checkpoints: dict[int, float] = {}
        # user_id -> segundos já contados, esperando gravação no banco
        self._pending: dict[int, int] = {}

    @property
    def active_users(self) -> set[int]:
        return set(self._checkpoints)

    def join(self, user_id: int) -> None:
        """Membro entrou em call. Ignorado se já estiver sendo contado."""

        self._checkpoints.setdefault(user_id, self._clock())

    def leave(self, user_id: int) -> None:
        """Membro saiu da call: o tempo dele vai para a fila de gravação."""

        start = self._checkpoints.pop(user_id, None)
        if start is None:
            return

        self._add_pending(user_id, int(self._clock() - start))

    def resync(self, present: Iterable[int]) -> None:
        """Ajusta quem está em call (usado ao ligar ou reconectar o bot)."""

        present = set(present)

        for user_id in self.active_users - present:
            self.leave(user_id)

        for user_id in present:
            self.join(user_id)

    def collect(self) -> dict[int, int]:
        """Devolve os segundos a gravar e zera a fila.

        Quem continua em call tem o tempo até agora incluído; o restante
        (fração de segundo) fica guardado para a próxima coleta.
        """

        now = self._clock()

        for user_id, start in self._checkpoints.items():
            elapsed = int(now - start)
            if elapsed > 0:
                self._checkpoints[user_id] = start + elapsed
                self._add_pending(user_id, elapsed)

        collected, self._pending = self._pending, {}
        return collected

    def restore(self, seconds_by_user: dict[int, int]) -> None:
        """Devolve segundos à fila (por exemplo, se a gravação falhar)."""

        for user_id, seconds in seconds_by_user.items():
            self._add_pending(user_id, seconds)

    def _add_pending(self, user_id: int, seconds: int) -> None:
        if seconds > 0:
            self._pending[user_id] = self._pending.get(user_id, 0) + seconds
