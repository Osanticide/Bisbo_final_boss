"""Estado de uma luta do Monster Hunting.

Tudo aqui é dado puro (números, textos, listas e dicionários), para a luta ser
salva no banco como JSON e voltar igual depois de um reinício do bot.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# Ações do caçador que a IA do monstro enxerga.
ATTACK = "ataque"
BLOCK = "bloqueio"
DODGE = "esquiva"
ITEM = "item"


@dataclass
class Status:
    """O status ativo de um lado (só um por vez)."""

    name: str = ""  # "" = nenhum
    turns: int = 0  # turnos que faltam (veneno, sangramento, sono, paralisia)
    blast_turns: int = 0  # explosão: turnos já passados sem explodir
    fresh: bool = False  # entrou neste turno (só começa a contar no próximo)


@dataclass
class Side:
    """O que caçador e monstro têm em comum."""

    hp: int = 0
    max_hp: int = 0
    status: Status = field(default_factory=Status)
    status_hits: dict[str, int] = field(default_factory=dict)  # aplicações bem-sucedidas por status
    immunity: dict[str, int] = field(default_factory=dict)  # sono/paralisia: turnos de imunidade
    concussion: list[float] = field(default_factory=list)  # reduções de chance que valem neste turno
    concussion_next: list[float] = field(default_factory=list)  # aplicadas agora, valem no próximo turno
    lose_action: bool = False  # não age no próximo turno
    lose_action_immunity: int = 0
    block_bonus: float = 0.0  # +15% no próximo ataque depois de um Bloqueio que segurou dano
    protection_next: float = 0.0  # redução de dano que vale no próximo turno


@dataclass
class Hunter(Side):
    weapon_type: str = ""
    attribute: str = ""  # elemento, status ou ""
    base_damage: float = 0.0  # golpe de 100%, já com o fator de potência do tipo de arma
    defense_reduction: float = 0.0
    armor_resists: list[str] = field(default_factory=list)
    armor_weak: list[str] = field(default_factory=list)
    armor_rank: int = 1
    bag: dict[str, int] = field(default_factory=dict)
    specials: dict[str, int] = field(default_factory=dict)  # usos que restam de cada Especial
    res: dict[str, Any] = field(default_factory=dict)  # recursos da arma (cargas, frascos, modo…)
    buffs: dict[str, int] = field(default_factory=dict)  # buff -> turnos que restam
    history: list[str] = field(default_factory=list)  # últimas ações, para a IA do monstro
    last_stand_used: bool = False  # "Por um fio" já foi usado nesta caçada
    damage_taken: int = 0  # dano total recebido na luta (nota das Hunter Trials)


@dataclass
class Monster(Side):
    key: str = ""
    name: str = ""
    element: str = ""
    tier: int = 1
    level: int = 1
    stars: int = 1
    damage_unit: float = 0.0  # dano de um golpe de 100%, já com nível e vantagem escondida
    move_scale: float = 1.0  # ajuste dos golpes de dano até o alvo do kit (1 = sem alvo)
    weak: list[str] = field(default_factory=list)
    weak_strong: list[str] = field(default_factory=list)
    resists: list[str] = field(default_factory=list)
    tendency: str = "Bloqueio"
    reads: bool = True  # lê as ações do caçador (falso na vantagem escondida Forte)
    read_weight: float = 0.0  # peso extra da resposta, pelas estrelas
    uses: dict[str, int] = field(default_factory=dict)  # usos que restam dos Especiais (por índice)
    fury: bool = False
    attack_streak: int = 0  # ataques seguidos, para o Cansaço
    tired: bool = False  # passa o próximo turno se defendendo


@dataclass
class Combat:
    hunter: Hunter
    monster: Monster
    turn: int = 0
    result: str = ""  # "" em andamento, "vitoria" ou "derrota"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Combat":
        def side(kind, values: dict[str, Any]):
            values = dict(values)
            values["status"] = Status(**values.get("status", {}))
            return kind(**values)

        return cls(
            hunter=side(Hunter, data["hunter"]),
            monster=side(Monster, data["monster"]),
            turn=data.get("turn", 0),
            result=data.get("result", ""),
        )


@dataclass(frozen=True)
class Event:
    """Uma linha do que aconteceu no turno. A interface transforma em texto."""

    kind: str  # ex.: "hit", "miss", "dodge", "block", "status", "heal", "fury"…
    who: str  # "hunter" ou "monster": quem causou
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class TurnResult:
    events: list[Event]
    hunter_action: str
    monster_action: str
    result: str = ""  # "", "vitoria" ou "derrota"
