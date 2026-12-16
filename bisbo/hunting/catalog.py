"""Catálogo do Monster Hunting, lido de bisbo/catalog/monster_hunting/*.toml.

Os arquivos são GERADOS pelo app de dados (python -m mhdados catalogo) a partir
do Estúdio de monstros. Não edite à mão: mude na origem e gere de novo.

Identificadores nunca mudam depois que alguém usou o item; para tirar algo de
uso, o gerador marca ativo = false.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from dataclasses import replace as _replace
from pathlib import Path
from typing import Any

from bisbo.catalog import CATALOG_DIR, CatalogError

HUNTING_DIR = CATALOG_DIR / "monster_hunting"

KEY_PATTERN = re.compile(r"^[a-z0-9_]+$")
RANKS_JOGO = ("baixo", "alto", "inicial")
ELEMENTOS = ("fogo", "água", "gelo", "trovão", "dragão")
STATUS = ("veneno", "sono", "paralisia", "sangramento", "explosão")
ESTILOS = ("Bloqueio", "Esquiva", "Equilibrado")
CLASSES = ("Comum", "Forte", "Chefe", "Final")
TENDENCIAS = ("Bloqueio", "Esquiva")
TIPOS_DE_GOLPE = ("fisico", "elemental", "especial", "efeito")
EFEITOS = ("", "concussao", "perder_acao")


@dataclass(frozen=True, slots=True)
class MonsterMove:
    """Um golpe do kit do monstro (vem do Estúdio de monstros)."""

    name: str
    kind: str  # fisico, elemental, especial ou efeito
    power: int  # potência em %, 100 = golpe padrão
    hits: int
    weight: int  # frequência, 1 a 5
    uses: int  # só no Especial (0 nos outros)
    elemental: bool  # usa o elemento do monstro
    status: str  # "" ou um dos 5 status
    chance: int  # chance do status em %, por acerto
    effect: str  # "", concussao ou perder_acao
    fury_only: bool


@dataclass(frozen=True, slots=True)
class HuntMap:
    key: str
    name: str
    region: str


@dataclass(frozen=True, slots=True)
class WeaponType:
    key: str
    name: str  # nome do jogo, em inglês
    name_pt: str
    short: str  # abreviação (GS, LS…)
    style: str  # Bloqueio, Esquiva ou Equilibrado
    hp_percent: int  # vida da arma, em % da vida total (pode ser negativa)
    power_factor: float
    order: int


@dataclass(frozen=True, slots=True)
class Monster:
    key: str
    name: str
    region: str
    tier_low: int  # 0 = não aparece no Rank Baixo
    tier_high: int  # 0 = não aparece no Rank Alto
    monster_class: str
    element: str
    active: bool
    species: str = ""
    tendency: str = "Bloqueio"  # Bloqueio ou Esquiva (70/30 na hora de se defender)
    boss_of_tier: int = 0
    damage_target: int = 0  # 0 = mantém o dano médio do próprio kit
    weak: tuple[str, ...] = ()  # fraqueza de nível 1
    weak_strong: tuple[str, ...] = ()  # fraqueza de nível 2 ou mais
    resists: tuple[str, ...] = ()
    maps: tuple[str, ...] = ()
    moves: tuple[MonsterMove, ...] = ()


@dataclass(frozen=True, slots=True)
class WeaponLine:
    """Uma arma do jogo: um tipo, de um monstro, num rank do jogo, com 3 ranks."""

    key: str
    monster: str  # "" no equipamento inicial
    game_rank: str  # baixo, alto ou inicial
    type_key: str
    tier: int
    attribute: str  # elemento, status ou ""
    names: tuple[str, ...]  # 1 nome (inicial) ou 3 (ranks 1, 2 e 3)
    active: bool
    shelling: str = ""  # Lançarma: normal, longo ou amplo
    phial: str = ""  # Machado-Espada: poder ou elemento; Lâmina Carregada: impacto ou elemento
    coatings: tuple[str, ...] = ()  # Arco

    @property
    def extra(self) -> dict:
        """Detalhes que o motor precisa saber sobre esta arma."""
        out: dict = {}
        if self.shelling:
            out["disparo"] = self.shelling
        if self.phial:
            out["frasco"] = self.phial
        if self.coatings:
            out["revestimentos"] = list(self.coatings)
        return out

    @property
    def is_starter(self) -> bool:
        return self.game_rank == "inicial"

    @property
    def max_rank(self) -> int:
        return len(self.names)

    def name_for(self, rank: int) -> str:
        return self.names[min(max(rank, 1), len(self.names)) - 1]


@dataclass(frozen=True, slots=True)
class ArmorLine:
    key: str
    name: str
    monster: str
    game_rank: str
    tier: int
    resists: tuple[str, ...]
    weak: tuple[str, ...]
    active: bool

    @property
    def is_starter(self) -> bool:
        return self.game_rank == "inicial"

    @property
    def max_rank(self) -> int:
        return 1 if self.is_starter else 3


@dataclass(frozen=True, slots=True)
class Material:
    key: str
    name: str
    monster: str
    game_rank: str
    level: int  # 1, 2 ou 3: serve ao rank de mesmo número
    tier: int
    active: bool


@dataclass(frozen=True, slots=True)
class Item:
    key: str
    name: str
    effect: str  # cura ou remove_status
    value: int  # % de vida curada (cura)
    cures: tuple[str, ...]  # status removidos (remove_status)
    bag_limit: int
    price: int
    active: bool


class HuntingCatalog:
    def __init__(
        self,
        weapon_types: list[WeaponType],
        monsters: list[Monster],
        weapons: list[WeaponLine],
        armors: list[ArmorLine],
        materials: list[Material],
        items: list[Item],
        maps: list[HuntMap] = (),
    ):
        self.weapon_types = {t.key: t for t in sorted(weapon_types, key=lambda t: t.order)}
        self.monsters = {m.key: m for m in monsters}
        self.weapons = {w.key: w for w in weapons}
        self.armors = {a.key: a for a in armors}
        self.materials = {m.key: m for m in materials}
        self.items = {i.key: i for i in items}
        self.maps = {m.key: m for m in maps}

    # --- equipamento inicial ------------------------------------------------------------------

    def starter_weapon(self, type_key: str) -> WeaponLine:
        return self.weapons[f"inicial_{type_key}"]

    def starter_armor(self) -> ArmorLine:
        return self.armors["inicial"]

    # --- estoque (materiais e itens dividem a mesma tabela) -----------------------------------

    def stock_name(self, key: str) -> str:
        if key in self.materials:
            return self.materials[key].name
        if key in self.items:
            return self.items[key].name
        return key

    def is_stock_key(self, key: str) -> bool:
        return key in self.materials or key in self.items

    def equipment_name(self, kind: str, key: str, rank: int) -> str:
        if kind == "weapon":
            weapon = self.weapons.get(key)
            return weapon.name_for(rank) if weapon else key
        armor = self.armors.get(key)
        return armor.name if armor else key


# --- leitura ----------------------------------------------------------------------------------


def _read(path: Path, section: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        errors.append(f"{path.name}: arquivo não encontrado (gere com 'python -m mhdados catalogo').")
        return {}
    except tomllib.TOMLDecodeError as error:
        errors.append(f"{path.name}: arquivo inválido ({error}).")
        return {}

    entries = data.get(section, {})
    if not isinstance(entries, dict):
        errors.append(f"{path.name}: use blocos [{section}.identificador].")
        return {}

    good: dict[str, dict[str, Any]] = {}
    for key, entry in entries.items():
        if not KEY_PATTERN.match(key):
            errors.append(f"{path.name} [{section}.{key}]: identificador inválido (use a-z, 0-9 e _).")
        elif not isinstance(entry, dict):
            errors.append(f"{path.name} [{section}.{key}]: precisa ser um bloco.")
        else:
            good[key] = entry
    return good


class _Fields:
    """Lê campos de um bloco anotando os erros com o lugar exato."""

    def __init__(self, where: str, entry: dict[str, Any], errors: list[str]):
        self.where = where
        self.entry = entry
        self.errors = errors

    def text(self, name: str, *, allow_empty: bool = False) -> str:
        value = self.entry.get(name, "")
        if not isinstance(value, str) or (not allow_empty and not value.strip()):
            self.errors.append(f"{self.where}: falta {name} (texto).")
            return ""
        return value

    def integer(self, name: str, low: int, high: int) -> int:
        value = self.entry.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            self.errors.append(f"{self.where}: {name} precisa ser um número de {low} a {high}.")
            return low
        return value

    def number(self, name: str) -> float:
        value = self.entry.get(name)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            self.errors.append(f"{self.where}: {name} precisa ser um número positivo.")
            return 1.0
        return float(value)

    def texts(self, name: str, allowed: tuple[str, ...]) -> tuple[str, ...]:
        value = self.entry.get(name, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            self.errors.append(f"{self.where}: {name} precisa ser uma lista de textos.")
            return ()
        wrong = [v for v in value if v not in allowed]
        if wrong:
            self.errors.append(f"{self.where}: {name} com valor desconhecido: {', '.join(wrong)}.")
        return tuple(value)

    def choice(self, name: str, allowed: tuple[str, ...]) -> str:
        value = self.entry.get(name)
        if value not in allowed:
            self.errors.append(f"{self.where}: {name} precisa ser um destes: {', '.join(allowed)}.")
            return allowed[0]
        return value

    def flag(self, name: str, default: bool = True) -> bool:
        value = self.entry.get(name, default)
        if not isinstance(value, bool):
            self.errors.append(f"{self.where}: {name} precisa ser true ou false.")
            return default
        return value


def load_hunting_catalog(directory: Path = HUNTING_DIR) -> HuntingCatalog:
    """Lê e confere os 8 arquivos. Qualquer problema vira um CatalogError com a lista."""

    errors: list[str] = []

    weapon_types = []
    for key, entry in _read(directory / "tipos_de_arma.toml", "tipos", errors).items():
        f = _Fields(f"tipos_de_arma.toml [tipos.{key}]", entry, errors)
        weapon_types.append(
            WeaponType(
                key=key,
                name=f.text("nome"),
                name_pt=f.text("nome_pt"),
                short=f.text("abreviacao"),
                style=f.choice("estilo", ESTILOS),
                hp_percent=f.integer("vida", -50, 50),
                power_factor=f.number("fator"),
                order=f.integer("ordem", 1, 99),
            )
        )
    type_keys = {t.key for t in weapon_types}

    maps_by_key = {}
    for key, entry in _read(directory / "mapas.toml", "mapas", errors).items():
        f = _Fields(f"mapas.toml [mapas.{key}]", entry, errors)
        maps_by_key[key] = HuntMap(key=key, name=f.text("nome"), region=f.text("regiao"))

    moves_by_monster: dict[str, list[tuple[int, MonsterMove]]] = {}
    for key, entry in _read(directory / "golpes.toml", "golpes", errors).items():
        f = _Fields(f"golpes.toml [golpes.{key}]", entry, errors)
        kind = f.choice("tipo", TIPOS_DE_GOLPE)
        move = MonsterMove(
            name=f.text("nome"),
            kind=kind,
            power=f.integer("potencia", 0, 1000),
            hits=f.integer("acertos", 1, 10),
            weight=f.integer("peso", 1, 5),
            uses=f.integer("usos", 1, 9) if kind == "especial" else 0,
            elemental=f.flag("elemental", False),
            status=f.choice("status", ("", *STATUS)),
            chance=f.integer("chance", 0, 100),
            effect=f.choice("efeito", EFEITOS),
            fury_only=f.flag("so_na_furia", False),
        )
        moves_by_monster.setdefault(f.text("monstro"), []).append((f.integer("ordem", 1, 99), move))

    monsters = []
    for key, entry in _read(directory / "monstros.toml", "monstros", errors).items():
        f = _Fields(f"monstros.toml [monstros.{key}]", entry, errors)
        monster = Monster(
            key=key,
            name=f.text("nome"),
            region=f.text("regiao"),
            tier_low=f.integer("tier_baixo", 0, 5),
            tier_high=f.integer("tier_alto", 0, 11),
            monster_class=f.choice("classe", CLASSES),
            element=f.choice("elemento", ("", *ELEMENTOS)),
            active=f.flag("ativo"),
            species=f.text("especie", allow_empty=True),
            tendency=f.choice("tendencia", TENDENCIAS),
            boss_of_tier=f.integer("chefe_do_tier", 0, 10),
            damage_target=f.integer("alvo_dano", 0, 300),
            weak=f.texts("fraco", ELEMENTOS),
            weak_strong=f.texts("fraco_forte", ELEMENTOS),
            resists=f.texts("resiste", ELEMENTOS),
            maps=f.texts("mapas", tuple(maps_by_key)),
        )
        if not monster.tier_low and not monster.tier_high:
            errors.append(f"{f.where}: o monstro precisa de um tier em algum rank.")
        kit = tuple(move for _, move in sorted(moves_by_monster.pop(key, []), key=lambda x: x[0]))
        if not kit:
            errors.append(f"{f.where}: o monstro não tem golpes em golpes.toml.")
        elif not any(m.kind in ("fisico", "elemental") for m in kit):
            errors.append(f"{f.where}: o kit precisa de pelo menos um golpe Físico ou Elemental.")
        monsters.append(_replace(monster, moves=kit))
    monster_keys = {m.key for m in monsters}
    for orphan in moves_by_monster:
        errors.append(f"golpes.toml: monstro '{orphan}' não existe em monstros.toml.")

    def check_owner(f: _Fields, monster: str, game_rank: str) -> None:
        if game_rank == "inicial":
            if monster:
                errors.append(f"{f.where}: equipamento inicial não tem monstro.")
        elif monster not in monster_keys:
            errors.append(f"{f.where}: monstro '{monster}' não existe em monstros.toml.")

    weapons = []
    for key, entry in _read(directory / "armas.toml", "armas", errors).items():
        f = _Fields(f"armas.toml [armas.{key}]", entry, errors)
        game_rank = f.choice("rank_jogo", RANKS_JOGO)
        monster = f.text("monstro", allow_empty=True)
        check_owner(f, monster, game_rank)
        type_key = f.text("tipo")
        if type_key and type_key not in type_keys:
            errors.append(f"{f.where}: tipo '{type_key}' não existe em tipos_de_arma.toml.")
        raw_names = entry.get("nomes")
        expected = 1 if game_rank == "inicial" else 3
        if (
            not isinstance(raw_names, list)
            or len(raw_names) != expected
            or not all(isinstance(n, str) and n.strip() for n in raw_names)
        ):
            errors.append(f"{f.where}: nomes precisa ser uma lista com {expected} nome(s).")
            raw_names = ["?"] * expected
        names = tuple(raw_names)
        weapons.append(
            WeaponLine(
                key=key,
                monster=monster,
                game_rank=game_rank,
                type_key=type_key,
                tier=f.integer("tier", 1, 11),
                attribute=f.choice("atributo", ("", *ELEMENTOS, *STATUS)),
                names=names,
                active=f.flag("ativo"),
                shelling=f.choice("disparo", ("normal", "longo", "amplo")) if "disparo" in entry else "",
                phial=f.choice("frasco", ("poder", "elemento", "impacto")) if "frasco" in entry else "",
                coatings=f.texts("revestimentos", ("poder", "curto_alcance", *STATUS)) if "revestimentos" in entry else (),
            )
        )

    armors = []
    for key, entry in _read(directory / "armaduras.toml", "armaduras", errors).items():
        f = _Fields(f"armaduras.toml [armaduras.{key}]", entry, errors)
        game_rank = f.choice("rank_jogo", RANKS_JOGO)
        monster = f.text("monstro", allow_empty=True)
        check_owner(f, monster, game_rank)
        armors.append(
            ArmorLine(
                key=key,
                name=f.text("nome"),
                monster=monster,
                game_rank=game_rank,
                tier=f.integer("tier", 1, 11),
                resists=f.texts("resiste", ELEMENTOS),
                weak=f.texts("fraco", ELEMENTOS),
                active=f.flag("ativo"),
            )
        )

    materials = []
    for key, entry in _read(directory / "materiais.toml", "materiais", errors).items():
        f = _Fields(f"materiais.toml [materiais.{key}]", entry, errors)
        game_rank = f.choice("rank_jogo", ("baixo", "alto"))
        monster = f.text("monstro")
        check_owner(f, monster, game_rank)
        materials.append(
            Material(
                key=key,
                name=f.text("nome"),
                monster=monster,
                game_rank=game_rank,
                level=f.integer("nivel", 1, 3),
                tier=f.integer("tier", 1, 11),
                active=f.flag("ativo"),
            )
        )

    items = []
    for key, entry in _read(directory / "itens.toml", "itens", errors).items():
        f = _Fields(f"itens.toml [itens.{key}]", entry, errors)
        effect = f.choice("efeito", ("cura", "remove_status"))
        items.append(
            Item(
                key=key,
                name=f.text("nome"),
                effect=effect,
                value=f.integer("valor", 1, 100) if effect == "cura" else 0,
                cures=f.texts("status", STATUS) if effect == "remove_status" else (),
                bag_limit=f.integer("limite_bolsa", 1, 10),
                price=f.integer("preco", 1, 100_000),
                active=f.flag("ativo"),
            )
        )

    # Materiais e itens dividem o estoque: os identificadores não podem se repetir.
    shared = {m.key for m in materials} & {i.key for i in items}
    if shared:
        errors.append(f"identificador usado como material e como item: {', '.join(sorted(shared))}.")

    for type_key in type_keys:
        if f"inicial_{type_key}" not in {w.key for w in weapons}:
            errors.append(f"armas.toml: falta a arma inicial de {type_key} ([armas.inicial_{type_key}]).")
    if "inicial" not in {a.key for a in armors}:
        errors.append("armaduras.toml: falta a armadura inicial ([armaduras.inicial]).")

    if errors:
        raise CatalogError("Problemas no catálogo do Monster Hunting:\n- " + "\n- ".join(errors))

    return HuntingCatalog(weapon_types, monsters, weapons, armors, materials, items, list(maps_by_key.values()))
