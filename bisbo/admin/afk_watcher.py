"""Regras de envio automático ao canal AFK (sem depender do Discord).

- Sozinho na call (só humanos contam como companhia) por 2 horas.
- Mutado ou ensurdecido (pela própria pessoa ou pela moderação) por 30 minutos,
  mesmo com outras pessoas na call.

O cronômetro "sozinho" zera quando alguém entra na call; o "mutado" zera
quando a pessoa desmuta. Quem decide quando observar é o cog: a cada
mudança de voz e a cada verificação periódica.
"""

import time
from collections.abc import Callable
from enum import StrEnum

ALONE_LIMIT_SECONDS = 2 * 60 * 60
SILENCED_LIMIT_SECONDS = 30 * 60


class AfkReason(StrEnum):
    ALONE = "sozinho na call"
    SILENCED = "mutado ou ensurdecido"


def is_silenced(*, self_mute: bool, mute: bool, self_deaf: bool, deaf: bool) -> bool:
    """Mutado ou ensurdecido, pela própria pessoa ou pela moderação."""

    return self_mute or mute or self_deaf or deaf


class AfkWatcher:
    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        *,
        alone_limit: float = ALONE_LIMIT_SECONDS,
        silenced_limit: float = SILENCED_LIMIT_SECONDS,
    ):
        self._clock = clock
        self._alone_limit = alone_limit
        self._silenced_limit = silenced_limit
        self._alone_since: dict[int, float] = {}
        self._silenced_since: dict[int, float] = {}

    def observe(self, user_id: int, *, alone: bool, silenced: bool) -> None:
        """Registra o estado atual de quem está numa call que conta."""

        now = self._clock()
        self._track(self._alone_since, user_id, alone, now)
        self._track(self._silenced_since, user_id, silenced, now)

    @property
    def tracked_users(self) -> set[int]:
        return set(self._alone_since) | set(self._silenced_since)

    def forget(self, user_id: int) -> None:
        """A pessoa saiu da call (ou foi para o AFK): zera tudo."""

        self._alone_since.pop(user_id, None)
        self._silenced_since.pop(user_id, None)

    def clear(self) -> None:
        self._alone_since.clear()
        self._silenced_since.clear()

    def due(self) -> dict[int, AfkReason]:
        """Quem já passou do limite e deve ir para o AFK."""

        now = self._clock()
        result: dict[int, AfkReason] = {}

        for user_id, since in self._silenced_since.items():
            if now - since >= self._silenced_limit:
                result[user_id] = AfkReason.SILENCED

        for user_id, since in self._alone_since.items():
            if user_id not in result and now - since >= self._alone_limit:
                result[user_id] = AfkReason.ALONE

        return result

    @staticmethod
    def _track(timers: dict[int, float], user_id: int, active: bool, now: float) -> None:
        if active:
            timers.setdefault(user_id, now)
        else:
            timers.pop(user_id, None)
