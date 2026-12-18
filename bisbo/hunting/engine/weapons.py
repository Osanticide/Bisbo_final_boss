"""As 14 armas: golpes, passivas, recursos e Especiais.

A fonte é o doc "Monster Hunting — Armas (decisões)" (e o guia em
texts/weapon_guide.toml, que repete o doc). As potências daqui são antes do
fator de potência de cada tipo de arma, que já vem embutido no dano base do
caçador.

Cada arma tem chaves fixas para os golpes. A interface usa essas chaves para os
nomes (texts) e o banco guarda os recursos em `hunter.res`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .model import ATTACK, BLOCK, DODGE, ITEM, Hunter

PRECISION = 0.90
BLOCK_CHANCE = 0.85
DODGE_CHANCE = 0.60
BLOCK_REDUCTION = 0.60
CONCUSSION = 0.08  # −8% de chance por acúmulo
LIGHT_CONCUSSION = 0.05  # a do Berrante
ITEM_STATUS_SHOTS = ("veneno", "sono", "paralisia")  # Rajada de Status sem status na arma
LOW_HP = 0.30  # Lâminas Duplas: abaixo de 30% de vida…
LOW_HP_DAMAGE = 0.15  # …+15% de dano


@dataclass
class Hit:
    power: float  # 1.0 = 100%
    fixed: bool = False  # dano fixo (Lançarma): sem bônus, crítico, fraqueza nem resistência
    elemental: bool = False  # golpe Elemental (sem elemento na arma, vira Físico)
    no_crit: bool = False
    concussion: float = 0.0  # Concussão própria deste acerto (explosão de Impacto)
    ignore_resist: bool = False  # explosão de Impacto ignora a resistência elemental


@dataclass
class Action:
    """O que o caçador faz no turno, já com todos os números."""

    key: str
    category: str  # ataque, bloqueio, esquiva, item ou "" (turno perdido)
    hits: list[Hit] = field(default_factory=list)
    precision: float = PRECISION
    crit_bonus: float = 0.0  # pontos na escala de 0 a 100
    damage_bonus: float = 0.0  # soma aos outros "+% de dano"
    evade: str = ""  # block, dodge ou guard (Bloqueio que nunca falha)
    evade_chance: float = 0.0
    block_reduction: float = BLOCK_REDUCTION
    block_gives_bonus: bool = True
    protection: float = 0.0  # redução se for atingido neste turno
    concussion_per_hit: float = 0.0  # Concussão aplicada no monstro a cada acerto
    concussion_hits: int = 0  # 0 = todos os acertos; >0 = só nos primeiros N acertos
    status_chance: float = 0.0  # chance total do Especial aplicar status (0 = não aplica)
    status: str = ""
    knockout_if_all: bool = False  # Big Bang: acertou tudo, o monstro perde a ação
    iai: bool = False
    item: str = ""
    special: str = ""  # Especial usado (gasta um uso)
    switch: str = ""  # troca de modo junto com a ação
    note: str = ""  # detalhe para o log (ex.: melodia tocada)


@dataclass
class Option:
    key: str
    kind: str  # golpe, especial ou modo
    available: bool = True
    reason: str = ""  # por que não dá (chave de texto curta)


@dataclass
class Outcome:
    """O que aconteceu com a ação do caçador, para a arma atualizar os recursos."""

    landed: int = 0  # acertos que entraram
    all_landed: bool = False
    blocked: bool = False  # bloqueou dano de verdade
    dodged: bool = False  # esquivou de um ataque de verdade
    took_damage: bool = False
    monster_attacked: bool = False
    turn: int = 0


def _w(name: str):
    def deco(cls):
        WEAPONS[name] = cls()
        return cls

    return deco


WEAPONS: dict[str, "Weapon"] = {}


class Weapon:
    style = "block"  # ação automática quando o tempo do turno acaba
    crit = 10  # 0 a 100; chance real = crit × 0,6
    crit_extra = 0.0  # soma aos 125% do crítico
    damage = 0.0  # +% de dano da passiva
    block = 1.0  # multiplicadores relativos das chances
    dodge = 1.0
    precision = 1.0
    block_reduction = BLOCK_REDUCTION
    block_bonus = True
    specials: dict[str, int] = {}
    elemental_bonus = 0.0  # +% só na parte elemental (Arco)
    status_bonus = 0.0  # pontos somados à chance de status do Especial

    # --- ciclo ---------------------------------------------------------------------------------

    def setup(self, h: Hunter) -> None:
        h.specials = dict(self.specials)

    def end_turn(self, h: Hunter) -> None:
        pass

    def after(self, h: Hunter, act: Action, out: Outcome, rng: random.Random) -> list[tuple[str, dict]]:
        """Atualiza recursos. Devolve eventos extras para o log."""
        return []

    # --- números -------------------------------------------------------------------------------

    def damage_bonus(self, h: Hunter) -> float:
        return self.damage

    def crit_points(self, h: Hunter) -> float:
        return self.crit

    def crit_multiplier(self, h: Hunter) -> float:
        return 1.25 + self.crit_extra

    def can_use_items(self, h: Hunter) -> bool:
        return True

    def default_evade(self, h: Hunter) -> str:
        return BLOCK if self.style == "block" else DODGE

    def block_available(self, h: Hunter) -> bool:
        return True

    # --- ações ---------------------------------------------------------------------------------

    def options(self, h: Hunter) -> list[Option]:
        raise NotImplementedError

    def attack(self, h: Hunter, key: str) -> Action:
        raise NotImplementedError

    def evasion(self, h: Hunter, kind: str) -> Action:
        if kind == BLOCK:
            return Action(
                key=BLOCK,
                category=BLOCK,
                evade="block",
                evade_chance=min(0.99, BLOCK_CHANCE * self.block * self._block_mod(h)),
                block_reduction=self.block_reduction,
                block_gives_bonus=self.block_bonus,
            )
        return Action(key=DODGE, category=DODGE, evade="dodge", evade_chance=min(0.99, DODGE_CHANCE * self.dodge * self._dodge_mod(h)))

    def item_action(self, h: Hunter, item: str) -> Action:
        return Action(key="item", category=ITEM, item=item)

    def _block_mod(self, h: Hunter) -> float:
        return 1.0

    def _dodge_mod(self, h: Hunter) -> float:
        return 1.0

    def _prec(self, value: float = PRECISION) -> float:
        return value * self.precision

    def _special(self, h: Hunter, key: str) -> Option:
        left = h.specials.get(key, 0)
        return Option(key, "especial", left > 0, "" if left > 0 else "sem_usos")

    def _status_action(self, h: Hunter, act: Action) -> Action:
        """Especial com status: só se a arma tiver status."""
        from .core import STATUSES  # evita import circular

        if h.attribute in STATUSES:
            act.status = h.attribute
            act.status_chance = 0.50 + self.status_bonus / 100
        return act


def _hits(n: int, power: float, **kw) -> list[Hit]:
    return [Hit(power, **kw) for _ in range(n)]


# --- Espada e Escudo ---------------------------------------------------------------------------


@_w("sword_and_shield")
class SwordAndShield(Weapon):
    crit = 20
    damage = -0.10
    specials = {"especial": 3}
    status_bonus = 15

    def options(self, h):
        return [Option("corte_rapido", "golpe"), Option("golpe_de_escudo", "golpe"),
                Option("corte_elemental", "golpe"), Option("salto_cortante", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        if key == "corte_rapido":
            return Action(key, ATTACK, _hits(2, 0.50), self._prec(0.95))
        if key == "golpe_de_escudo":
            return Action(key, ATTACK, [Hit(0.60)], self._prec(), concussion_per_hit=CONCUSSION)
        if key == "corte_elemental":
            return Action(key, ATTACK, [Hit(0.90, elemental=True)], self._prec())
        if key == "salto_cortante":
            return Action(key, ATTACK, [Hit(1.40)], self._prec(0.75))
        return self._status_action(h, Action(key, ATTACK, _hits(3, 0.60), self._prec(), special="especial"))

    def item_action(self, h, item):
        # Usar um item conta como Bloqueio no mesmo turno (85%).
        return Action("item", ITEM, item=item, evade="block", evade_chance=BLOCK_CHANCE * self.block)


# --- Espada Grande -----------------------------------------------------------------------------


@_w("great_sword")
class GreatSword(Weapon):
    crit = 10
    damage = 0.20
    dodge = 0.75
    precision = 0.90
    specials = {"especial": 2}

    def setup(self, h):
        super().setup(h)
        h.res = {"carga": 0}

    def options(self, h):
        return [Option("corte_vertical", "golpe"), Option("investida_de_ombro", "golpe"),
                Option("corte_largo", "golpe"), Option("corte_carregado", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        c = h.res["carga"]
        if key == "corte_vertical":
            return Action(key, ATTACK, [Hit(1.0)], self._prec())
        if key == "investida_de_ombro":
            return Action(key, ATTACK, [Hit(0.50)], self._prec(0.95), protection=0.30)
        if key == "corte_largo":
            return Action(key, ATTACK, [Hit(1.30)], self._prec())
        if key == "corte_carregado":
            return Action(key, ATTACK, [Hit(1.0 + 0.35 * c)], self._prec())
        return Action(key, ATTACK, [Hit(1.80 + 0.70 * c)], self._prec(), special="especial",
                      crit_bonus=20 if c >= 3 else 0)

    def after(self, h, act, out, rng):
        if act.key in ("corte_vertical", "investida_de_ombro") and out.landed:
            h.res["carga"] = min(3, h.res["carga"] + 1)
        if act.key in ("corte_carregado", "especial"):
            h.res["carga"] = 0
        if act.category == BLOCK and out.blocked:
            h.res["carga"] = min(3, h.res["carga"] + 1)
        return []


# --- Espada Longa ------------------------------------------------------------------------------


@_w("long_sword")
class LongSword(Weapon):
    style = "dodge"
    crit = 40
    crit_extra = 0.15
    block = 0.65
    specials = {"especial": 3}

    def setup(self, h):
        super().setup(h)
        h.res = {"medidor": 0, "nivel": 0, "sem_giro": 0}

    def damage_bonus(self, h):
        return 0.05 * h.res["nivel"]

    def crit_points(self, h):
        return self.crit + 10 * h.res["nivel"]

    def options(self, h):
        m = h.res["medidor"]
        return [Option("corte_vertical", "golpe"), Option("estocada", "golpe"),
                Option("corte_espiritual", "golpe", m >= 1, "" if m >= 1 else "medidor"),
                Option("giro_espiritual", "golpe", m >= 3, "" if m >= 3 else "medidor_cheio"),
                self._special(h, "especial")]

    def attack(self, h, key):
        if key == "corte_vertical":
            return Action(key, ATTACK, [Hit(0.90)], self._prec(0.95))
        if key == "estocada":
            return Action(key, ATTACK, [Hit(0.70)], self._prec(1.0), crit_bonus=15)
        if key == "corte_espiritual":
            return Action(key, ATTACK, [Hit(1.20, elemental=True)], self._prec())
        if key == "giro_espiritual":
            return Action(key, ATTACK, [Hit(1.50)], self._prec(0.85))
        # Corte Iai: Esquiva com +20%; o revide (200%) ou o golpe de 80% são resolvidos no motor.
        return Action(key, DODGE, evade="dodge", evade_chance=min(0.99, DODGE_CHANCE * self.dodge * 1.20),
                      iai=True, special="especial")

    def after(self, h, act, out, rng):
        r = h.res
        if act.key in ("corte_vertical", "estocada") and out.landed:
            r["medidor"] = min(3, r["medidor"] + 1)
        if act.key == "corte_espiritual":
            r["medidor"] = max(0, r["medidor"] - 1)
        if (act.category == DODGE) and out.dodged:
            r["medidor"] = min(3, r["medidor"] + 1)
        if act.key == "giro_espiritual":
            r["medidor"] = 0
            if out.landed:
                r["nivel"] = min(3, r["nivel"] + 1)
            r["sem_giro"] = 0
        else:
            r["sem_giro"] += 1
            if r["sem_giro"] >= 5 and r["nivel"] > 0:
                r["nivel"] -= 1
                r["sem_giro"] = 0
        if out.took_damage:
            r["medidor"] = max(0, r["medidor"] - 1)
        return []


# --- Lâminas Duplas ----------------------------------------------------------------------------


@_w("dual_blades")
class DualBlades(Weapon):
    style = "dodge"
    crit = 35
    dodge = 1.20
    block = 0.70
    specials = {"especial": 3}

    def setup(self, h):
        super().setup(h)
        h.res = {"demonio": False, "turnos_demonio": 0, "arquidemonio": 0, "exausto": False}

    def damage_bonus(self, h):
        bonus = 0.20 if h.res["demonio"] else 0.0
        if h.hp < h.max_hp * LOW_HP:  # passiva: dança no limite
            bonus += LOW_HP_DAMAGE
        return bonus

    def _dodge_mod(self, h):
        return 1.10 if h.res["demonio"] else 1.0

    def can_use_items(self, h):
        return not h.res["demonio"]

    def options(self, h):
        d = h.res["demonio"]
        return [Option("corte_duplo", "golpe"), Option("giro_de_laminas", "golpe"),
                Option("modo_demonio", "modo"),
                Option("danca_das_laminas", "golpe", d, "" if d else "so_demonio"),
                self._special(h, "especial")]

    def attack(self, h, key):
        if key == "corte_duplo":
            return Action(key, ATTACK, _hits(2, 0.45), self._prec(0.95))
        if key == "giro_de_laminas":
            return Action(key, ATTACK, _hits(2, 0.40, elemental=True), self._prec())
        if key == "modo_demonio":
            return Action(key, ATTACK, _hits(2, 0.30), self._prec(0.95), switch="toggle")
        if key == "danca_das_laminas":
            return Action(key, ATTACK, _hits(4, 0.35), self._prec())
        n = 6 if h.res["arquidemonio"] >= 5 else 4
        return self._status_action(h, Action(key, ATTACK, _hits(n, 0.45), self._prec(), special="especial"))

    def after(self, h, act, out, rng):
        r = h.res
        events = []
        if act.key == "especial" and r["arquidemonio"] >= 5:
            r["arquidemonio"] = 0
        # Os golpes do próprio Especial não enchem o Arquidemônio (senão a versão de 6
        # golpes se recarregava sozinha dentro do Modo Demônio).
        if r["demonio"] and act.category == ATTACK and act.key not in ("modo_demonio", "especial"):
            r["arquidemonio"] = min(5, r["arquidemonio"] + out.landed)
        if act.key == "modo_demonio":
            r["demonio"] = not r["demonio"]
            r["turnos_demonio"] = 0
            return events
        if r["demonio"]:
            r["turnos_demonio"] += 1
            if r["turnos_demonio"] >= 4:
                r["demonio"] = False
                r["turnos_demonio"] = 0
                r["exausto"] = True
                events.append(("exausto", {}))
        return events


# --- Martelo -----------------------------------------------------------------------------------


@_w("hammer")
class Hammer(Weapon):
    style = "dodge"
    crit = 10
    damage = 0.15
    block = 0.70
    dodge = 0.90
    specials = {"especial": 3}

    def setup(self, h):
        super().setup(h)
        h.res = {"carga": 0}

    def options(self, h):
        return [Option("pancada", "golpe"), Option("carregar", "golpe"),
                Option("golpe_carregado", "golpe"), Option("giro_do_martelo", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        c = h.res["carga"]
        if key == "pancada":
            return Action(key, ATTACK, [Hit(1.0)], self._prec(), concussion_per_hit=CONCUSSION)
        if key == "carregar":
            return Action(key, DODGE, evade="dodge", evade_chance=DODGE_CHANCE * self.dodge * 0.70)
        if key == "golpe_carregado":
            act = Action(key, ATTACK, [Hit(0.80 + 0.40 * c)], self._prec(0.85), concussion_per_hit=CONCUSSION)
            if c >= 3:
                act.concussion_per_hit = CONCUSSION * 2
            return act
        if key == "giro_do_martelo":
            return Action(key, ATTACK, _hits(3, 0.40), self._prec(0.85), concussion_per_hit=CONCUSSION)
        return Action(key, ATTACK, [Hit(p) for p in (0.30, 0.40, 0.50, 0.60, 0.80)], self._prec(),
                      special="especial", knockout_if_all=True, concussion_per_hit=CONCUSSION)

    def after(self, h, act, out, rng):
        if act.key == "carregar":
            h.res["carga"] = min(3, h.res["carga"] + 2)
        elif act.key in ("pancada", "giro_do_martelo") and out.landed:
            h.res["carga"] = min(3, h.res["carga"] + 1)
        elif act.key == "golpe_carregado":
            h.res["carga"] = 0
        return []


# --- Berrante ----------------------------------------------------------------------------------

MELODIES = {
    "ataque": ("vermelha", "branca"),
    "defesa": ("azul", "branca"),
    "cura": ("vermelha", "azul"),
    "triplice": ("vermelha", "branca", "azul"),
}


@_w("hunting_horn")
class HuntingHorn(Weapon):
    crit = 10
    damage = -0.15
    block = 0.70
    specials = {"especial": 4}

    def setup(self, h):
        super().setup(h)
        h.res = {"notas": [], "ultima_melodia": "", "bis_turno": -1}

    def damage_bonus(self, h):
        b = 0.20 if h.buffs.get("melodia_ataque") else 0.0
        return b + (0.10 if h.buffs.get("melodia_ataque_meia") else 0.0)

    def _dodge_mod(self, h):
        return 1.15 if h.buffs.get("bolha_de_eco") else 1.0

    def options(self, h):
        notes = set(h.res["notas"])
        opts = [Option("golpe_esquerdo", "golpe"), Option("golpe_direito", "golpe"),
                Option("batida_dupla", "golpe"), Option("bolha_de_eco", "golpe")]
        left = h.specials.get("especial", 0)
        for melody, need in MELODIES.items():
            ok = left > 0 and set(need) <= notes
            opts.append(Option(f"recital_{melody}", "especial", ok, "" if ok else ("sem_usos" if left <= 0 else "notas")))
        return opts

    def attack(self, h, key):
        if key == "golpe_esquerdo":
            return Action(key, ATTACK, [Hit(0.90)], self._prec())
        if key == "golpe_direito":
            return Action(key, ATTACK, [Hit(0.90)], self._prec())
        if key == "batida_dupla":
            return Action(key, ATTACK, [Hit(1.10, elemental=True)], self._prec(0.80))
        if key == "bolha_de_eco":
            return Action(key, ATTACK, [Hit(0.40)], self._prec(0.95))
        melody = key.removeprefix("recital_")
        return Action(key, ATTACK, [Hit(0.60)], self._prec(), special="especial", note=melody)

    def after(self, h, act, out, rng):
        r = h.res
        events = []
        note = {"golpe_esquerdo": "branca", "golpe_direito": "vermelha", "batida_dupla": "azul"}.get(act.key)
        if note:
            r["notas"] = (r["notas"] + [note])[-3:]
        if act.key == "bolha_de_eco":
            h.buffs["bolha_de_eco"] = 3
        if act.key.startswith("recital_"):
            melody = act.note
            bis = r["ultima_melodia"] == melody and r["bis_turno"] == out.turn - 1
            turns = 3 + (2 if bis else 0)
            for n in MELODIES[melody]:
                if n in r["notas"]:
                    r["notas"].remove(n)
            if melody == "ataque":
                h.buffs["melodia_ataque"] = turns
            elif melody == "defesa":
                h.buffs["melodia_defesa"] = turns
            elif melody == "cura":
                heal = int(h.max_hp * (0.25 + (0.10 if bis else 0)))
                h.hp = min(h.max_hp, h.hp + heal)
                events.append(("heal", {"amount": heal}))
            else:  # tríplice: os três efeitos pela metade
                h.buffs["melodia_ataque_meia"] = turns
                h.buffs["melodia_defesa_meia"] = turns
                heal = int(h.max_hp * (0.125 + (0.05 if bis else 0)))
                h.hp = min(h.max_hp, h.hp + heal)
                events.append(("heal", {"amount": heal}))
            events.append(("melody", {"melody": melody, "bis": bis}))
            r["ultima_melodia"] = melody
            r["bis_turno"] = out.turn
        return events

    def hit_concussion(self, rng: random.Random) -> float:
        """Os golpes têm 30% de chance de uma Concussão leve (−5%)."""
        return LIGHT_CONCUSSION if rng.random() < 0.30 else 0.0


# --- Lança -------------------------------------------------------------------------------------


@_w("lance")
class Lance(Weapon):
    crit = 10
    damage = -0.10
    block = 1.10
    dodge = 0.70
    block_reduction = 0.70
    specials = {"especial": 3}

    def setup(self, h):
        super().setup(h)
        h.res = {"guarda": 0}

    def options(self, h):
        return [Option("estocada_tripla", "golpe"), Option("estocada_elemental", "golpe"),
                Option("guarda_poderosa", "golpe"), Option("investida", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        g = h.res["guarda"]
        if key == "estocada_tripla":
            return Action(key, ATTACK, _hits(3, 0.30), self._prec(0.95), protection=0.15)
        if key == "estocada_elemental":
            return Action(key, ATTACK, [Hit(1.0, elemental=True)], self._prec())
        if key == "guarda_poderosa":
            return Action(key, BLOCK, evade="guard", evade_chance=1.0, block_reduction=0.50, block_gives_bonus=False)
        if key == "investida":
            boost = 1 + 0.20 * g
            return Action(key, ATTACK, [Hit(0.50 * boost), Hit(0.90 * boost)], self._prec(0.85))
        boost = 1 + 0.10 * g
        return Action(key, BLOCK, _hits(3, 0.45 * boost), self._prec(), special="especial", evade="block",
                      evade_chance=min(0.99, BLOCK_CHANCE * self.block), block_reduction=self.block_reduction)

    def after(self, h, act, out, rng):
        if act.key == "guarda_poderosa" or (act.category == BLOCK and act.key == BLOCK and out.blocked):
            h.res["guarda"] = min(3, h.res["guarda"] + 1)
        if act.key in ("investida", "especial"):
            h.res["guarda"] = 0
        return []


# --- Lançarma ----------------------------------------------------------------------------------

SHELLING = {"normal": (5, 1.0), "longo": (3, 1.4), "amplo": (2, 1.8)}
SHOT = 0.35


@_w("gunlance")
class Gunlance(Weapon):
    crit = 10
    block = 1.05
    dodge = 0.75
    specials = {"especial": 2}

    def setup(self, h):
        super().setup(h)
        kind = h.res.get("disparo", "normal") if h.res else "normal"
        h.res = {"disparo": kind, "cartuchos": SHELLING[kind][0], "sem_disparo": False}

    def _shot(self, h, n: float = 1.0) -> Hit:
        return Hit(SHOT * SHELLING[h.res["disparo"]][1] * n, fixed=True, no_crit=True)

    def options(self, h):
        c = h.res["cartuchos"]
        blocked = h.res["sem_disparo"]
        return [Option("estocada_com_disparo", "golpe"),
                Option("disparo_carregado", "golpe", c > 0 and not blocked, "sem_cartucho" if c <= 0 else ("fogo_de_wyvern" if blocked else "")),
                Option("rajada_total", "golpe", c > 0 and not blocked, "sem_cartucho" if c <= 0 else ("fogo_de_wyvern" if blocked else "")),
                Option("recarga_com_guarda", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        c = h.res["cartuchos"]
        can_shoot = c > 0 and not h.res["sem_disparo"]
        if key == "estocada_com_disparo":
            hits = [Hit(0.60)] + ([self._shot(h)] if can_shoot else [])
            return Action(key, ATTACK, hits, self._prec())
        if key == "disparo_carregado":
            return Action(key, ATTACK, [self._shot(h), self._shot(h)], self._prec(0.95))
        if key == "rajada_total":
            return Action(key, ATTACK, [self._shot(h, 0.9) for _ in range(c)], self._prec())
        if key == "recarga_com_guarda":
            return Action(key, BLOCK, evade="block", evade_chance=BLOCK_CHANCE * self.block * 0.80)
        return Action(key, ATTACK, [Hit(3.50, fixed=True, no_crit=True)], self._prec(), special="especial")

    def after(self, h, act, out, rng):
        r = h.res
        full = SHELLING[r["disparo"]][0]
        was_blocked = r["sem_disparo"]
        r["sem_disparo"] = False
        if act.key in ("estocada_com_disparo", "disparo_carregado") and r["cartuchos"] > 0 and not was_blocked:
            r["cartuchos"] -= 1
        elif act.key == "rajada_total":
            r["cartuchos"] = 0
        elif act.key == "recarga_com_guarda":
            r["cartuchos"] = full
        elif act.key == "especial":
            r["sem_disparo"] = True
        if act.category == BLOCK and act.key == BLOCK and out.blocked:
            r["cartuchos"] = min(full, r["cartuchos"] + 1)
        return []


# --- Machado-Espada ----------------------------------------------------------------------------


@_w("switch_axe")
class SwitchAxe(Weapon):
    style = "dodge"
    crit = 20
    specials = {"especial": 2}
    block = 0.70

    def setup(self, h):
        super().setup(h)
        phial = h.res.get("frasco", "poder") if h.res else "poder"
        h.res = {"frasco": phial, "espada": False, "medidor": 0, "amplificacao": 0, "amplificada": 0}

    def damage_bonus(self, h):
        r = h.res
        if not r["espada"]:
            return -0.10
        bonus = 0.25 + (0.15 if r["amplificada"] else 0.0)
        if r["frasco"] == "poder":
            bonus += 0.10
        return bonus

    def _dodge_mod(self, h):
        return 0.85 if h.res["espada"] else 1.10

    def options(self, h):
        r = h.res
        if not r["espada"]:
            ok = r["medidor"] >= 3
            return [Option("corte_vertical", "golpe"), Option("golpe_largo", "golpe"),
                    Option("giro_selvagem", "golpe"),
                    Option("transformacao_espada", "golpe", ok, "" if ok else "medidor"),
                    Option("trocar_modo", "modo"),
                    Option("especial", "especial", False, "so_espada")]
        m = r["medidor"]
        return [Option("corte_duplo", "golpe"), Option("corte_do_frasco", "golpe"),
                Option("corte_ascendente", "golpe", m >= 2, "" if m >= 2 else "medidor"),
                Option("transformacao_machado", "golpe"), Option("trocar_modo", "modo"),
                self._special(h, "especial")]

    def _amp_extra(self, h) -> list[Hit]:
        return [Hit(0.20)] if h.res["amplificada"] else []

    def attack(self, h, key):
        r = h.res
        elem_sword = r["frasco"] == "elemento"
        if key == "trocar_modo":
            return Action(key, "", switch="toggle")
        if key == "corte_vertical":
            return Action(key, ATTACK, [Hit(1.0)], self._prec())
        if key == "golpe_largo":
            return Action(key, ATTACK, _hits(2, 0.50), self._prec())
        if key == "giro_selvagem":
            return Action(key, ATTACK, _hits(3, 0.40), self._prec(0.85))
        if key == "transformacao_espada":
            return Action(key, ATTACK, [Hit(0.90)], self._prec(), switch="espada")
        if key == "corte_duplo":
            return Action(key, ATTACK, _hits(2, 0.55, elemental=elem_sword) + self._amp_extra(h), self._prec())
        if key == "corte_do_frasco":
            return Action(key, ATTACK, [Hit(1.10, elemental=True)] + self._amp_extra(h), self._prec())
        if key == "corte_ascendente":
            return Action(key, ATTACK, [Hit(1.30, elemental=elem_sword)] + self._amp_extra(h), self._prec(0.85))
        if key == "transformacao_machado":
            return Action(key, ATTACK, [Hit(0.80)], self._prec(), switch="machado")
        # Descarga: completa e de graça quando Amplificada; senão, uma explosão por Medidor.
        powers = [0.60, 0.80, 1.20]
        if r["amplificada"]:
            powers.append(1.50)
        else:
            powers = powers[: max(1, min(3, r["medidor"]))]
        return Action(key, ATTACK, [Hit(p) for p in powers], self._prec(), special="especial")

    def after(self, h, act, out, rng):
        r = h.res
        events = []
        if act.key == "trocar_modo":
            r["espada"] = not r["espada"]
        elif act.key in ("corte_vertical", "golpe_largo", "giro_selvagem"):
            r["medidor"] = min(5, r["medidor"] + out.landed)
        elif act.key == "transformacao_espada":
            r["espada"] = True
        elif act.key == "transformacao_machado":
            r["espada"] = False
        elif act.key in ("corte_duplo", "corte_do_frasco", "corte_ascendente"):
            r["medidor"] = max(0, r["medidor"] - (2 if act.key == "corte_ascendente" else 1))
            if not r["amplificada"]:
                r["amplificacao"] += 1
                if r["amplificacao"] >= 3:
                    r["amplificada"] = 4
                    r["amplificacao"] = 0
                    events.append(("amplified", {}))
        elif act.key == "especial":
            if not r["amplificada"]:
                r["medidor"] = max(0, r["medidor"] - len(act.hits))
            r["amplificada"] = 0
            r["espada"] = False
        if r["espada"] and r["medidor"] <= 0 and act.key != "especial":
            r["espada"] = False
            events.append(("forced_axe", {}))
        return events

    def end_turn(self, h):
        if h.res["amplificada"]:
            h.res["amplificada"] -= 1


# --- Lâmina Carregada --------------------------------------------------------------------------

EXPLOSION = 0.35


@_w("charge_blade")
class ChargeBlade(Weapon):
    crit = 15
    specials = {"especial_espada": 3, "especial_machado": 3}

    def setup(self, h):
        super().setup(h)
        phial = h.res.get("frasco", "impacto") if h.res else "impacto"
        h.res = {"frasco": phial, "machado": False, "frascos": 0, "duplos": 0, "troca_livre": False}

    def damage_bonus(self, h):
        return 0.25 if h.res["machado"] else -0.15

    def _block_mod(self, h):
        return 1.10

    def _dodge_mod(self, h):
        return 0.75 if h.res["machado"] else 0.80

    def block_available(self, h):
        return not h.res["machado"]

    def default_evade(self, h):
        return DODGE if h.res["machado"] else BLOCK

    def options(self, h):
        r = h.res
        f = r["frascos"]
        sword = [Option("corte_rapido", "golpe"), Option("corte_elemental", "golpe"),
                 Option("golpe_de_escudo", "golpe"), Option("corte_descendente", "golpe")]
        axe = [Option("golpe_de_machado", "golpe"), Option("golpe_duplo", "golpe"),
               Option("golpe_elemental", "golpe"),
               Option("investida_de_machado", "golpe", f >= 2, "" if f >= 2 else "frascos")]
        if not r["machado"]:
            # Depois de um Bloqueio perfeito, a troca para o Machado sai de graça neste turno.
            free = axe + [self._special(h, "especial_machado")] if r.get("troca_livre") else []
            return sword + [Option("trocar_modo", "modo"), self._special(h, "especial_espada")] + free
        # No Machado, os golpes de espada voltam para a Espada de graça.
        return axe + sword + [self._special(h, "especial_machado")]

    def _explosion(self, h, double: bool = False) -> Hit:
        if h.res["frasco"] == "elemento":
            return Hit(EXPLOSION * (1.4 if double else 1.0), elemental=True)
        return Hit(EXPLOSION * (1.4 if double else 1.0), concussion=CONCUSSION, ignore_resist=True)

    def attack(self, h, key):
        r = h.res
        if key == "trocar_modo":
            return Action(key, "", switch="machado")
        sword_moves = {
            "corte_rapido": (_hits(2, 0.45), 0.95, 0.0),
            "corte_elemental": ([Hit(1.0, elemental=True)], PRECISION, 0.0),
            "golpe_de_escudo": ([Hit(0.60)], PRECISION, CONCUSSION),
            "corte_descendente": ([Hit(1.20)], 0.85, 0.0),
        }
        if key in sword_moves:
            hits, prec, conc = sword_moves[key]
            act = Action(key, ATTACK, hits, self._prec(prec), concussion_per_hit=conc)
            if r["machado"]:
                act.switch = "espada"
                act.damage_bonus = -0.40  # o bônus do Machado (+25%) vira o da Espada (−15%)
            return act
        act = self._axe_attack(h, key)
        if not r["machado"] and key != "especial_espada":  # troca grátis do Bloqueio perfeito
            act.switch = "machado"
            act.damage_bonus += 0.40
        return act

    def _axe_attack(self, h, key):
        r = h.res
        has = r["frascos"] > 0
        double = r["duplos"] > 0
        if key == "golpe_de_machado":
            return Action(key, ATTACK, [Hit(1.10)] + ([self._explosion(h, double)] if has else []), self._prec(0.85))
        if key == "golpe_duplo":
            return Action(key, ATTACK, _hits(2, 0.60) + ([self._explosion(h, double)] if has else []), self._prec(0.85))
        if key == "golpe_elemental":
            return Action(key, ATTACK, [Hit(1.20, elemental=True)] + ([self._explosion(h, double)] if has else []), self._prec(0.85))
        if key == "investida_de_machado":
            return Action(key, ATTACK, [Hit(1.50), self._explosion(h, double), self._explosion(h, r["duplos"] > 1)], self._prec(0.75))
        if key == "especial_espada":
            act = Action(key, ATTACK, [Hit(0.70), Hit(0.70), Hit(0.40)], self._prec(), special="especial_espada")
            if r["machado"]:
                act.switch = "espada"
                act.damage_bonus = -0.40
            return act
        # Especial do Machado: Amplificada (menos de 5) ou Superamplificada (5).
        f, d = r["frascos"], r["duplos"]
        if f >= 5:
            power = 1.20 + 0.50 * (f - d) + 0.70 * d
        else:
            power = 1.20 + 0.20 * f
        return self._status_action(h, Action(key, ATTACK, [Hit(power)], self._prec(), special="especial_machado"))

    def after(self, h, act, out, rng):
        r = h.res
        events = []
        r["troca_livre"] = False
        if act.key == "trocar_modo":
            r["machado"] = True
            return events
        if act.switch == "espada":
            r["machado"] = False
        elif act.switch == "machado":
            r["machado"] = True
            events.append(("free_switch", {}))
        gain = 0
        if act.key == "corte_rapido":
            gain = out.landed
        elif act.key == "corte_elemental" and out.landed:
            gain = 1
        elif act.key == "corte_descendente" and out.landed:
            gain = 2
        elif act.key == "especial_espada":
            gain = min(2, out.landed)
            if out.landed >= 3:
                h.protection_next = max(h.protection_next, 0.15)
        if gain:
            if r["frascos"] >= 5:
                r["duplos"] = min(5, r["duplos"] + gain)
            else:
                over = r["frascos"] + gain - 5
                r["frascos"] = min(5, r["frascos"] + gain)
                if over > 0:
                    r["duplos"] = min(5, r["duplos"] + over)
        spend = {"golpe_de_machado": 1, "golpe_duplo": 1, "golpe_elemental": 1, "investida_de_machado": 2}.get(act.key, 0)
        if spend:
            used = min(spend, r["frascos"])
            r["frascos"] -= used
            r["duplos"] = max(0, min(r["duplos"] - used, r["frascos"]))
        if act.key == "especial_machado":
            if r["frascos"] >= 5:
                r["machado"] = False
            r["frascos"] = 0
            r["duplos"] = 0
        if act.category == BLOCK and out.blocked and rng.random() < 0.30:
            r["troca_livre"] = True
            events.append(("perfect_block", {}))
        return events


# --- Glaive Inseto -----------------------------------------------------------------------------

EXTRACTS = ("vermelho", "branco", "laranja")


@_w("insect_glaive")
class InsectGlaive(Weapon):
    style = "dodge"
    crit = 35
    block_bonus = False
    specials = {"especial": 3}
    status_bonus = 10

    def setup(self, h):
        super().setup(h)
        h.res = {"extratos": {k: 0 for k in EXTRACTS}, "duplo": False}

    def _triple(self, h) -> bool:
        return all(h.res["extratos"].values())

    def damage_bonus(self, h):
        b = 0.10 if h.res["extratos"]["vermelho"] else 0.0
        return b + (0.15 if self._triple(h) else 0.0)

    def crit_points(self, h):
        c = self.crit + (10 if h.res["extratos"]["vermelho"] else 0)
        return c + (10 if self._triple(h) else 0)

    def _dodge_mod(self, h):
        return 1.10 if h.res["extratos"]["branco"] else 1.0

    def options(self, h):
        return [Option("corte_duplo", "golpe"), Option("lancar_kinsect", "golpe"),
                Option("salto_aereo", "golpe"), Option("corte_elemental", "golpe"),
                self._special(h, "especial")]

    def _double(self, h, act: Action) -> Action:
        if h.res["duplo"] and act.hits:
            act.hits = act.hits * 2
        return act

    def attack(self, h, key):
        if key == "corte_duplo":
            act = Action(key, ATTACK, _hits(2, 0.45), self._prec(0.95))
        elif key == "lancar_kinsect":
            act = Action(key, ATTACK, [Hit(0.20)], self._prec(0.85))
        elif key == "salto_aereo":
            act = Action(key, ATTACK, [Hit(0.80)], self._prec(), evade="dodge",
                         evade_chance=min(0.99, DODGE_CHANCE * self._dodge_mod(h) * 0.80))
        elif key == "corte_elemental":
            if h.res["extratos"]["vermelho"]:
                act = Action(key, ATTACK, _hits(2, 0.60, elemental=True), self._prec())
            else:
                act = Action(key, ATTACK, [Hit(1.10, elemental=True)], self._prec())
        else:
            n = sum(1 for v in h.res["extratos"].values() if v)
            act = Action(key, ATTACK, [Hit(1.20 + 0.40 * n)], self._prec(), special="especial",
                         crit_bonus=20 if n == 3 else 0)
            act = self._status_action(h, act)
        return self._double(h, act)

    def after(self, h, act, out, rng):
        r = h.res
        ext = r["extratos"]
        events = []
        if act.hits:
            r["duplo"] = False
        if (act.category == DODGE or act.key == "salto_aereo") and out.dodged:
            r["duplo"] = True
        if act.key == "lancar_kinsect" and out.landed:
            if rng.random() < 0.10:
                heal = int(h.max_hp * 0.10)
                h.hp = min(h.max_hp, h.hp + heal)
                events.append(("extract", {"color": "verde", "heal": heal}))
            else:
                missing = [k for k in EXTRACTS if not ext[k]]
                color = rng.choice(missing) if missing else min(EXTRACTS, key=lambda k: ext[k])
                ext[color] = 6  # o fim deste turno desconta 1: valem 5 turnos
                events.append(("extract", {"color": color}))
        if act.key == "especial" and all(ext.values()):
            for k in EXTRACTS:
                ext[k] = 0
        return events

    def end_turn(self, h):
        for k, v in h.res["extratos"].items():
            if v:
                h.res["extratos"][k] = v - 1


# --- Besta Leve --------------------------------------------------------------------------------


@_w("light_bowgun")
class LightBowgun(Weapon):
    style = "dodge"
    crit = 30
    damage = -0.15
    dodge = 1.15
    block = 0.65
    specials = {"especial": 3}
    status_bonus = 20

    def setup(self, h):
        super().setup(h)
        h.res = {"pente": 4}

    def options(self, h):
        return [Option("municao_normal", "golpe"), Option("municao_perfurante", "golpe"),
                Option("municao_elemental", "golpe"), Option("recarga_evasiva", "golpe"),
                self._special(h, "especial")]

    def attack(self, h, key):
        empty = h.res["pente"] <= 0
        if key in ("municao_normal", "municao_perfurante", "municao_elemental") and empty:
            return Action(key, ATTACK, note="recarga")  # pente vazio: o disparo vira recarga
        if key == "municao_normal":
            return Action(key, ATTACK, _hits(2, 0.35), self._prec(0.95))
        if key == "municao_perfurante":
            return Action(key, ATTACK, _hits(3, 0.25), self._prec())
        if key == "municao_elemental":
            return Action(key, ATTACK, [Hit(0.90, elemental=True)], self._prec())
        if key == "recarga_evasiva":
            return Action(key, DODGE, evade="dodge", evade_chance=min(0.99, DODGE_CHANCE * self.dodge * 0.75))
        from .core import STATUSES

        act = Action(key, ATTACK, _hits(3, 0.40), self._prec(), special="especial")
        act.status = h.attribute if h.attribute in STATUSES else "aleatorio"
        act.status_chance = 0.50 + self.status_bonus / 100
        return act

    def after(self, h, act, out, rng):
        r = h.res
        if act.note == "recarga" or act.key == "recarga_evasiva":
            r["pente"] = 4
        elif act.key in ("municao_normal", "municao_perfurante", "municao_elemental"):
            r["pente"] -= 1
        if act.category == DODGE and act.key == DODGE and out.dodged:
            r["pente"] = min(4, r["pente"] + 1)
        return []


# --- Besta Pesada ------------------------------------------------------------------------------


@_w("heavy_bowgun")
class HeavyBowgun(Weapon):
    crit = 15
    damage = 0.25
    block = 1.05
    dodge = 0.65
    precision = 0.90
    specials = {"especial": 1}

    def setup(self, h):
        super().setup(h)
        h.res = {"pente": 3, "mira": 0}

    def options(self, h):
        p = h.res["pente"]
        full = p >= 3
        left = h.specials.get("especial", 0)
        return [Option("municao_pesada", "golpe"), Option("municao_perfurante", "golpe"),
                Option("municao_fragmentacao", "golpe", p >= 2 or p == 0, "" if (p >= 2 or p == 0) else "pente"),
                Option("apoiar", "golpe"),
                Option("especial", "especial", left > 0 and full, "sem_usos" if left <= 0 else ("pente_cheio" if not full else ""))]

    def _aim(self, h, act: Action) -> Action:
        m = h.res["mira"]
        if m:
            act.precision = min(0.99, act.precision * (1 + 0.10 * m))
            act.damage_bonus += 0.15 * m
        return act

    def attack(self, h, key):
        if key in ("municao_pesada", "municao_perfurante", "municao_fragmentacao") and h.res["pente"] <= 0:
            return Action(key, ATTACK, note="recarga")
        if key == "municao_pesada":
            return self._aim(h, Action(key, ATTACK, [Hit(1.10)], self._prec()))
        if key == "municao_perfurante":
            return self._aim(h, Action(key, ATTACK, _hits(3, 0.35), self._prec()))
        if key == "municao_fragmentacao":
            return self._aim(h, Action(key, ATTACK, [Hit(1.60)], self._prec(0.75 / 0.9)))
        if key == "apoiar":
            return Action(key, BLOCK, evade="block", evade_chance=min(0.99, BLOCK_CHANCE * self.block * 0.90))
        return self._aim(h, Action(key, ATTACK, _hits(10, 0.25), self._prec(), special="especial"))

    def after(self, h, act, out, rng):
        r = h.res
        if act.note == "recarga":
            r["pente"] = 3
            return []
        if act.key == "apoiar":
            r["pente"] = 3
            r["mira"] = min(2, r["mira"] + 1)
        elif act.key in ("municao_pesada", "municao_perfurante"):
            r["pente"] -= 1
            r["mira"] = 0
        elif act.key == "municao_fragmentacao":
            r["pente"] = max(0, r["pente"] - 2)
            r["mira"] = 0
        elif act.key == "especial":
            r["pente"] = 0
            r["mira"] = 0
        return []


# --- Arco --------------------------------------------------------------------------------------

COATINGS = ("poder", "curto_alcance")  # os outros revestimentos são status


@_w("bow")
class Bow(Weapon):
    style = "dodge"
    crit = 40
    block = 0.65
    elemental_bonus = 0.15
    specials = {"especial": 3}

    def setup(self, h):
        super().setup(h)
        available = list((h.res or {}).get("revestimentos") or COATINGS)
        h.res = {"carga": 1, "revestimento": "", "disparos_revestidos": 0, "critico_esquiva": False,
                 "revestimentos": available}

    def crit_points(self, h):
        return self.crit + (25 if h.res["critico_esquiva"] else 0)

    def coatings(self, h) -> list[str]:
        return list(h.res["revestimentos"])

    def options(self, h):
        opts = [Option("disparo_carregado", "golpe"), Option("chuva_de_flechas", "golpe"),
                Option("disparo_rapido", "golpe")]
        opts += [Option(f"revestir_{c}", "golpe") for c in self.coatings(h)]
        return opts + [self._special(h, "especial")]

    def _coat(self, h, act: Action) -> Action:
        r = h.res
        if r["disparos_revestidos"] > 0:
            if r["revestimento"] == "poder":
                act.damage_bonus += 0.25
            elif r["revestimento"] == "curto_alcance":
                act.damage_bonus += 0.40
                act.precision *= 0.85
        return act

    def attack(self, h, key):
        r = h.res
        c = r["carga"]
        if key == "disparo_carregado":
            return self._coat(h, Action(key, ATTACK, [Hit({1: 0.70, 2: 0.95, 3: 1.20}[c])], self._prec()))
        if key == "chuva_de_flechas":
            return self._coat(h, Action(key, ATTACK, _hits(5, 0.20, elemental=True), self._prec(0.85)))
        if key == "disparo_rapido":
            return self._coat(h, Action(key, ATTACK, _hits(2, 0.35), self._prec(0.95)))
        if key.startswith("revestir_"):
            return Action(key, "", note=key.removeprefix("revestir_"))
        act = Action(key, ATTACK, _hits(6, 0.20 + 0.05 * c, elemental=True), self._prec(), special="especial")
        coat = r["revestimento"] if r["disparos_revestidos"] > 0 else ""
        if coat and coat not in COATINGS:
            act.status = coat
            act.status_chance = 0.50
        return self._coat(h, act)

    def after(self, h, act, out, rng):
        r = h.res
        if act.hits:
            r["critico_esquiva"] = False
            if r["disparos_revestidos"] > 0:
                r["disparos_revestidos"] -= 1
        if act.key == "disparo_rapido":
            r["carga"] = min(3, r["carga"] + 1)
        elif act.key.startswith("revestir_"):
            r["revestimento"] = act.note
            r["disparos_revestidos"] = 3
            r["carga"] = min(3, r["carga"] + 1)
        elif act.key == "especial":
            r["carga"] = 1
        if act.category == DODGE and out.dodged:
            r["carga"] = min(3, r["carga"] + 1)
            r["critico_esquiva"] = True
        if out.took_damage:
            r["carga"] = 1
        return []


def weapon_for(type_key: str) -> Weapon:
    return WEAPONS[type_key]
