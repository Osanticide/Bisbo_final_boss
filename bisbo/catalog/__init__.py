"""Catálogo de itens do bot, lido dos arquivos .toml desta pasta.

Por enquanto só títulos (titles.toml). Cores entram na entrega 5C.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

CATALOG_DIR = Path(__file__).parent

KEY_PATTERN = re.compile(r"^[a-z0-9_]+$")
TITLE_NAME_MAX = 40
DESCRIPTION_MAX = 100


class CatalogError(Exception):
    """Problema no catálogo. A mensagem lista todos os erros."""


@dataclass(frozen=True, slots=True)
class Title:
    key: str
    name: str
    description: str
    price: Decimal | None  # títulos à venda
    level: int | None  # títulos de nível
    in_shop: bool

    @property
    def is_level_title(self) -> bool:
        return self.level is not None


class TitleCatalog:
    def __init__(self, titles: list[Title]):
        self._titles = {title.key: title for title in titles}

    def get(self, key: str | None) -> Title | None:
        return self._titles.get(key) if key else None

    def all(self) -> list[Title]:
        return list(self._titles.values())

    def level_titles(self) -> list[Title]:
        """Títulos de nível, do menor para o maior nível."""

        return sorted(
            (t for t in self._titles.values() if t.level is not None),
            key=lambda t: t.level,
        )

    def shop_titles(self) -> list[Title]:
        """O que aparece na loja: à venda (por preço) e depois os de nível."""

        visible = [t for t in self._titles.values() if t.in_shop]
        for_sale = sorted((t for t in visible if t.price is not None), key=lambda t: (t.price, t.name))
        by_level = sorted((t for t in visible if t.level is not None), key=lambda t: t.level)
        return for_sale + by_level

    def unlocked_by(self, level: int) -> list[Title]:
        return [t for t in self.level_titles() if t.level <= level]


def load_titles(path: Path = CATALOG_DIR / "titles.toml") -> TitleCatalog:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise CatalogError(f"{path.name}: arquivo inválido ({error}).") from None

    entries = data.get("titulos", {})
    if not isinstance(entries, dict):
        raise CatalogError(f"{path.name}: use blocos [titulos.identificador].")

    errors: list[str] = []
    titles: list[Title] = []
    levels_seen: dict[int, str] = {}

    for key, entry in entries.items():
        where = f"{path.name} [titulos.{key}]"
        title = _parse_title(key, entry, where, errors)
        if title is None:
            continue

        if title.level is not None:
            if title.level in levels_seen:
                errors.append(
                    f"{where}: o nível {title.level} já é de [titulos.{levels_seen[title.level]}]."
                )
            levels_seen[title.level] = key

        titles.append(title)

    if errors:
        raise CatalogError("Problemas no catálogo:\n- " + "\n- ".join(errors))

    return TitleCatalog(titles)


def _parse_title(key: str, entry: Any, where: str, errors: list[str]) -> Title | None:
    before = len(errors)

    if not KEY_PATTERN.match(key):
        errors.append(f"{where}: identificador inválido (use a-z, 0-9 e _).")
    if not isinstance(entry, dict):
        errors.append(f"{where}: precisa ser um bloco com nome, descricao e preco/nivel.")
        return None

    unknown = set(entry) - {"nome", "descricao", "preco", "nivel", "na_loja"}
    if unknown:
        errors.append(f"{where}: campo desconhecido: {', '.join(sorted(unknown))}.")

    name = entry.get("nome")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{where}: falta o nome.")
    elif len(name) > TITLE_NAME_MAX:
        errors.append(f"{where}: nome com mais de {TITLE_NAME_MAX} caracteres.")

    description = entry.get("descricao", "")
    if not isinstance(description, str):
        errors.append(f"{where}: descricao precisa ser um texto.")
    elif len(description) > DESCRIPTION_MAX:
        errors.append(f"{where}: descricao com mais de {DESCRIPTION_MAX} caracteres.")

    in_shop = entry.get("na_loja", True)
    if not isinstance(in_shop, bool):
        errors.append(f"{where}: na_loja precisa ser true ou false.")

    has_price = "preco" in entry
    has_level = "nivel" in entry
    if has_price == has_level:
        errors.append(f"{where}: use preco OU nivel (um dos dois, nunca ambos).")

    price = _parse_price(entry.get("preco"), where, errors) if has_price else None

    level = entry.get("nivel") if has_level else None
    if has_level and (not isinstance(level, int) or isinstance(level, bool) or level < 1):
        errors.append(f"{where}: nivel precisa ser um número inteiro a partir de 1.")

    if len(errors) > before:
        return None

    return Title(
        key=key,
        name=name.strip(),
        description=description.strip(),
        price=price,
        level=level,
        in_shop=in_shop,
    )


def _parse_price(value: Any, where: str, errors: list[str]) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"{where}: preco precisa ser um número (ex.: 500 ou 750.50).")
        return None

    try:
        price = Decimal(str(value))
    except InvalidOperation:
        errors.append(f"{where}: preco inválido.")
        return None

    if price.as_tuple().exponent < -2:
        errors.append(f"{where}: preco com mais de 2 casas decimais.")
        return None
    if price < Decimal("0.01"):
        errors.append(f"{where}: preco mínimo é 0.01.")
        return None

    return price.quantize(Decimal("0.01"))


# --- cores ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PaletteColor:
    key: str
    name: str
    value: int  # RGB inteiro
    in_shop: bool


class ColorCatalog:
    def __init__(self, palette_price: Decimal, custom_price: Decimal, colors: list[PaletteColor]):
        self.palette_price = palette_price
        self.custom_price = custom_price
        self._colors = {color.key: color for color in colors}

    def get(self, key: str | None) -> PaletteColor | None:
        return self._colors.get(key) if key else None

    def all(self) -> list[PaletteColor]:
        return list(self._colors.values())

    def shop_colors(self) -> list[PaletteColor]:
        """Cores da paleta à venda, na ordem do arquivo."""

        return [color for color in self._colors.values() if color.in_shop]


def load_colors(path: Path = CATALOG_DIR / "colors.toml") -> ColorCatalog:
    # Import aqui para evitar import circular (colors usa o catálogo).
    from bisbo.colors.rules import NAME_MAX_LENGTH, ColorError, parse_hex

    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise CatalogError(f"{path.name}: arquivo inválido ({error}).") from None

    errors: list[str] = []

    prices = {}
    for field in ("preco_paleta", "preco_livre"):
        if field not in data:
            errors.append(f"{path.name}: falta {field}.")
        else:
            prices[field] = _parse_price(data[field], f"{path.name} ({field})", errors)

    entries = data.get("cores", {})
    if not isinstance(entries, dict):
        errors.append(f"{path.name}: use blocos [cores.identificador].")
        entries = {}

    unknown_top = set(data) - {"preco_paleta", "preco_livre", "cores"}
    if unknown_top:
        errors.append(f"{path.name}: campo desconhecido: {', '.join(sorted(unknown_top))}.")

    colors: list[PaletteColor] = []
    values_seen: dict[int, str] = {}

    for key, entry in entries.items():
        where = f"{path.name} [cores.{key}]"
        before = len(errors)

        if not KEY_PATTERN.match(key):
            errors.append(f"{where}: identificador inválido (use a-z, 0-9 e _).")
        if not isinstance(entry, dict):
            errors.append(f"{where}: precisa ser um bloco com nome e codigo.")
            continue

        unknown = set(entry) - {"nome", "codigo", "na_loja"}
        if unknown:
            errors.append(f"{where}: campo desconhecido: {', '.join(sorted(unknown))}.")

        name = entry.get("nome")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{where}: falta o nome.")
        elif len(name.strip()) > NAME_MAX_LENGTH:
            errors.append(f"{where}: nome com mais de {NAME_MAX_LENGTH} caracteres.")

        value = None
        code = entry.get("codigo")
        if not isinstance(code, str):
            errors.append(f'{where}: falta o codigo (ex.: "#E0115F").')
        else:
            try:
                value = parse_hex(code)
            except ColorError:
                errors.append(f'{where}: codigo inválido: "{code}" (use "#RRGGBB").')

        in_shop = entry.get("na_loja", True)
        if not isinstance(in_shop, bool):
            errors.append(f"{where}: na_loja precisa ser true ou false.")

        if value is not None and value in values_seen:
            errors.append(f"{where}: mesmo código de [cores.{values_seen[value]}].")

        if len(errors) > before:
            continue

        values_seen[value] = key
        colors.append(PaletteColor(key=key, name=name.strip(), value=value, in_shop=in_shop))

    if errors:
        raise CatalogError("Problemas no catálogo de cores:\n- " + "\n- ".join(errors))

    return ColorCatalog(prices["preco_paleta"], prices["preco_livre"], colors)


# --- empregos ---------------------------------------------------------------------------

JOB_NAME_MAX = 32


@dataclass(frozen=True, slots=True)
class Job:
    key: str
    name: str
    emoji: str
    description: str
    coefficient: Decimal
    active: bool


class JobCatalog:
    def __init__(self, jobs: list[Job]):
        self._jobs = {job.key: job for job in jobs}

    def get(self, key: str | None) -> Job | None:
        return self._jobs.get(key) if key else None

    def all(self) -> list[Job]:
        """Na ordem do arquivo."""

        return list(self._jobs.values())

    def active(self) -> list[Job]:
        return [job for job in self._jobs.values() if job.active]


def load_jobs(path: Path = CATALOG_DIR / "jobs.toml") -> JobCatalog:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise CatalogError(f"{path.name}: arquivo inválido ({error}).") from None

    entries = data.get("empregos", {})
    errors: list[str] = []
    if not isinstance(entries, dict) or not entries:
        raise CatalogError(f"{path.name}: crie pelo menos um bloco [empregos.identificador].")

    unknown_top = set(data) - {"empregos"}
    if unknown_top:
        errors.append(f"{path.name}: campo desconhecido: {', '.join(sorted(unknown_top))}.")

    jobs: list[Job] = []
    for key, entry in entries.items():
        where = f"{path.name} [empregos.{key}]"
        before = len(errors)

        if not KEY_PATTERN.match(key):
            errors.append(f"{where}: identificador inválido (use a-z, 0-9 e _).")
        if not isinstance(entry, dict):
            errors.append(f"{where}: precisa ser um bloco com nome e coeficiente.")
            continue

        unknown = set(entry) - {"nome", "emoji", "descricao", "coeficiente", "ativo"}
        if unknown:
            errors.append(f"{where}: campo desconhecido: {', '.join(sorted(unknown))}.")

        name = entry.get("nome")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{where}: falta o nome.")
        elif len(name.strip()) > JOB_NAME_MAX:
            errors.append(f"{where}: nome com mais de {JOB_NAME_MAX} caracteres.")

        emoji = entry.get("emoji", "")
        if not isinstance(emoji, str):
            errors.append(f"{where}: emoji precisa ser um texto.")

        description = entry.get("descricao", "")
        if not isinstance(description, str):
            errors.append(f"{where}: descricao precisa ser um texto.")
        elif len(description) > DESCRIPTION_MAX:
            errors.append(f"{where}: descricao com mais de {DESCRIPTION_MAX} caracteres.")

        coefficient = None
        raw = entry.get("coeficiente")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            errors.append(f"{where}: coeficiente precisa ser um número (ex.: 1.05).")
        else:
            coefficient = Decimal(str(raw))
            if coefficient <= 0:
                errors.append(f"{where}: coeficiente precisa ser maior que zero.")

        active = entry.get("ativo", True)
        if not isinstance(active, bool):
            errors.append(f"{where}: ativo precisa ser true ou false.")

        if len(errors) > before:
            continue

        jobs.append(
            Job(
                key=key,
                name=name.strip(),
                emoji=emoji.strip(),
                description=description.strip(),
                coefficient=coefficient,
                active=active,
            )
        )

    if errors:
        raise CatalogError("Problemas no catálogo de empregos:\n- " + "\n- ".join(errors))

    return JobCatalog(jobs)
