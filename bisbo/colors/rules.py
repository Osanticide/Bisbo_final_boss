"""Regras das cores, sem depender do Discord nem do banco."""

import re

NAME_MAX_LENGTH = 32
MAX_VALUE = 0xFFFFFF

# O Discord mostra a cor 0 (preto puro) como "sem cor"; usamos 1 no lugar.
BLACK_REPLACEMENT = 0x010101

_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


class ColorError(Exception):
    """Erro esperado com cores. key é o texto em colors.toml ([errors])."""

    def __init__(self, key: str, **fields: object):
        super().__init__(key)
        self.key = key
        self.fields = fields


def parse_hex(text: str) -> int:
    """'#ff8800', 'ff8800', '#f80' ou 'F80' -> inteiro RGB. Preto vira #010101."""

    match = _HEX.match(text.strip())
    if match is None:
        raise ColorError("invalid_hex")

    digits = match[1]
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)

    value = int(digits, 16)
    return value or BLACK_REPLACEMENT


def format_hex(value: int) -> str:
    return f"#{value:06X}"


def normalize_color_name(text: str) -> str:
    """Nome da cor: sem quebras de linha, 1 a 32 caracteres."""

    name = " ".join(text.split())
    if not name or len(name) > NAME_MAX_LENGTH:
        raise ColorError("invalid_name")
    return name
