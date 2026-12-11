"""Curva de nível social e regras de XP."""

from dataclasses import dataclass

# XP necessário para sair do nível atual = 15 × nível.
XP_PER_LEVEL_MULTIPLIER = 15

# XP por mensagem, como no Bisbo: 10 XP a cada 5 mensagens válidas.
MESSAGES_PER_XP_REWARD = 5
XP_PER_MESSAGE_REWARD = 10

# XP por call: 22 XP a cada 10 minutos acumulados (fora do canal AFK).
VOICE_SECONDS_PER_XP_REWARD = 10 * 60
XP_PER_VOICE_REWARD = 22


@dataclass(frozen=True, slots=True)
class LevelProgress:
    level: int
    xp: int
    levels_gained: int


def xp_required(level: int) -> int:
    """XP necessário para subir a partir do nível informado."""

    if level < 1:
        raise ValueError("O nível mínimo é 1.")

    return XP_PER_LEVEL_MULTIPLIER * level


def apply_xp(level: int, xp: int, gained: int) -> LevelProgress:
    """Soma XP e processa todos os níveis alcançados.

    O XP fica guardado dentro do nível atual; o que sobra ao subir
    passa para o próximo nível.
    """

    if gained < 0:
        raise ValueError("O XP ganho não pode ser negativo.")

    xp += gained
    levels_gained = 0

    while xp >= xp_required(level):
        xp -= xp_required(level)
        level += 1
        levels_gained += 1

    return LevelProgress(level=level, xp=xp, levels_gained=levels_gained)


def message_xp_reward(total_messages: int) -> int:
    """XP ganho ao chegar neste total de mensagens (a cada 5ª, 10 XP)."""

    if total_messages > 0 and total_messages % MESSAGES_PER_XP_REWARD == 0:
        return XP_PER_MESSAGE_REWARD
    return 0


def voice_xp_reward(seconds_before: int, seconds_after: int) -> int:
    """XP ganho ao passar de seconds_before para seconds_after em call.

    O tempo acumula entre entradas: 6 min hoje + 4 min depois = 10 min.
    """

    if seconds_after < seconds_before:
        raise ValueError("O tempo em call não pode diminuir.")

    blocks = (
        seconds_after // VOICE_SECONDS_PER_XP_REWARD
        - seconds_before // VOICE_SECONDS_PER_XP_REWARD
    )
    return blocks * XP_PER_VOICE_REWARD
