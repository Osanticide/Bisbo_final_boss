"""Textos do bot, lidos dos arquivos .toml desta pasta.

Uso:
    texts = load_texts()
    texts.get("profile.view.title", nome="Fulano")

Se o valor no .toml for uma lista, cada chamada sorteia uma opção.
"""

from __future__ import annotations

import random
import string
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bisbo.texts.spec import LIMITS, SPEC

TEXTS_DIR = Path(__file__).parent

TextValue = str | list[str]


class TextError(Exception):
    """Problema nos arquivos de texto. A mensagem lista todos os erros."""


class Texts:
    def __init__(
        self,
        values: Mapping[str, TextValue],
        *,
        rng: random.Random | None = None,
        unknown_keys: list[str] | None = None,
    ):
        self._values = dict(values)
        self._rng = rng or random.Random()
        # Chaves que estão nos .toml mas não no spec (não quebram nada).
        self.unknown_keys = unknown_keys or []

    def get(self, key: str, **fields: Any) -> str:
        try:
            value = self._values[key]
        except KeyError:
            raise KeyError(f"Texto não encontrado: {key}") from None

        template = self._rng.choice(value) if isinstance(value, list) else value
        return template.format(**fields)


def load_texts(
    directory: Path = TEXTS_DIR,
    spec: Mapping[str, frozenset[str]] = SPEC,
    *,
    limits: Mapping[str, int] = LIMITS,
    rng: random.Random | None = None,
) -> Texts:
    """Lê todos os .toml da pasta e valida contra o spec."""

    errors: list[str] = []
    values: dict[str, Any] = {}

    for path in sorted(directory.glob("*.toml")):
        try:
            with path.open("rb") as file:
                data = tomllib.load(file)
        except tomllib.TOMLDecodeError as error:
            errors.append(f"{path.name}: arquivo inválido ({error}).")
            continue

        _flatten(data, prefix=path.stem, out=values)

    for key, allowed in spec.items():
        if key not in values:
            errors.append(f"{key}: texto ausente.")
            continue
        errors.extend(_validate(key, values[key], allowed, limits.get(key)))

    if errors:
        raise TextError("Problemas nos textos do bot:\n- " + "\n- ".join(errors))

    unknown = sorted(set(values) - set(spec))
    known = {key: values[key] for key in spec}
    return Texts(known, rng=rng, unknown_keys=unknown)


def _flatten(data: Mapping[str, Any], *, prefix: str, out: dict[str, Any]) -> None:
    for name, value in data.items():
        key = f"{prefix}.{name}"
        if isinstance(value, Mapping):
            _flatten(value, prefix=key, out=out)
        else:
            out[key] = value


def _validate(
    key: str, value: Any, allowed: frozenset[str], max_length: int | None = None
) -> list[str]:
    if isinstance(value, str):
        options = [value]
    elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        options = value
    else:
        return [f"{key}: precisa ser um texto ou uma lista de textos (não vazia)."]

    errors: list[str] = []
    for option in options:
        if max_length is not None and len(option) > max_length:
            errors.append(
                f'{key}: "{option}" tem {len(option)} caracteres; o máximo é {max_length}.'
            )

        try:
            parsed = list(string.Formatter().parse(option))
        except ValueError:
            errors.append(f'{key}: chave {{ ou }} sem par em "{option}" (use {{{{ e }}}}).')
            continue

        for _, field, _, _ in parsed:
            if field is None:
                continue
            if field not in allowed:
                accepted = ", ".join(f"{{{name}}}" for name in sorted(allowed)) or "nenhum"
                errors.append(f"{key}: campo {{{field}}} não existe aqui. Aceitos: {accepted}.")

    return errors
