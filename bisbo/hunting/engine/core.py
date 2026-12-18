"""Motor de turnos do Monster Hunting.

Um motor só, sem nada de Discord: recebe o estado da luta e a ação do caçador,
sorteia a do monstro, resolve o turno e devolve os eventos. As regras vêm das
abas Motor de combate e Status e itens do Guia de decisões; os números
escondidos (vantagem dos tiers baixos, leitura da IA) estão no REGRAS_DA_CASA.txt.

Ordem do turno: itens → evasões armadas → ataques ao mesmo tempo (precisão,
evasão, dano, crítico) → efeitos → fim do turno (veneno, sangramento, explosão,
durações, Fúria, Cansaço) → vida. Se os dois zerarem juntos, o caçador perde.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .. import rules
from ..catalog import HuntingCatalog, MonsterMove
from .model import ATTACK, BLOCK, DODGE, ITEM, Combat, Event, Hunter, Monster, Status, TurnResult
from .weapons import (
    BLOCK_CHANCE,
    BLOCK_REDUCTION,
    CONCUSSION,
    DODGE_CHANCE,
    ITEM_STATUS_SHOTS,
    PRECISION,
    Action,
    Outcome,
    weapon_for,
)

STATUSES = ("veneno", "sono", "paralisia", "sangramento", "explosão")

# --- regras gerais ---------------------------------------------------------------------------
REDUCTION_CAP = 0.75  # resistência + Bloqueio + proteções (a defesa fica fora)
CHANCE_FLOOR = 0.50  # piso das reduções impostas pelo adversário
MAX_CONCUSSION = 3
BLOCK_BONUS = 0.15
STATUS_DECAY = 0.70  # cada aplicação do mesmo status multiplica a chance da próxima
CLASS_HP = {"Comum": 1.0, "Forte": 1.12, "Chefe": 1.2, "Final": 1.3}
MONSTER_BASE_HP = 4000
REFERENCE_HIT = 0.095  # golpe de 100% tira 9,5% da vida (armadura rank 2 do tier, após a defesa)
SPECIAL_POWER = 200
LAST_STAND_TURNS = 2  # "Por um fio": Adrenalina por 2 turnos
ADRENALINE = 0.10  # +10% de dano
LAST_STAND_SHARE = 0.5  # chance do "Por um fio" = metade da vida que o caçador já tirou do monstro
NO_ATTRIBUTE_SPECIAL = 1.15  # Especial de arma sem elemento nem status: bruto e mais forte
ATTACK_RATE = 0.60
FURY_ATTACK_RATE = 0.75
FURY_DAMAGE = 0.10
FURY_THRESHOLD = 0.50
TIRED_AFTER = 4  # ataques seguidos até o Cansaço
TENDENCY_SHARE = 0.70  # 70/30 entre Bloqueio e Esquiva pela espécie
LEVEL_HP = 0.015
LEVEL_DAMAGE = 0.01
WEAK = 0.30
WEAK_STRONG = 0.50
RESIST = 0.50
POISON = 0.04
BLEED = 0.20
SLEEP_WAKE = 0.50
STATUS_BASE_TURNS = 3
STATUS_MAX_TURNS = 5
SLEEP_MAX = 3
IMMUNITY = 3
LOSE_ACTION_IMMUNITY = 2
ITEM_HEAL = {"potion": 0.30, "mega_potion": 0.60}
ITEM_CURES = {"antidote": ("veneno",), "deodorant": ("paralisia", "explosão"), "wild_jerky": ("sangramento",)}

# Leitura da IA e vantagem escondida (REGRAS_DA_CASA.txt).
READ_WEIGHT = {1: 0.0, 2: 0.15, 3: 0.30, 4: 0.45, 5: 0.60}
READ_WINDOW = 3
READ_REPEAT = 2
STRONG_ADVANTAGE_TIERS = (1, 2)  # −15% de dano do monstro e sem leitura
LIGHT_ADVANTAGE_TIERS = (3, 4, 6)  # −7% de dano do monstro
STRONG_ADVANTAGE = 0.15
LIGHT_ADVANTAGE = 0.07


class EngineError(Exception):
    pass


# --- montagem da luta ------------------------------------------------------------------------


@dataclass(frozen=True)
class Loadout:
    """O que o caçador leva para a luta (vem da ficha)."""

    weapon_type: str
    weapon_tier: int
    weapon_rank: int
    weapon_starter: bool
    attribute: str
    armor_tier: int
    armor_rank: int
    armor_starter: bool
    armor_resists: tuple[str, ...]
    armor_weak: tuple[str, ...]
    bag: dict[str, int]
    weapon_extra: dict | None = None  # ex.: tipo de disparo da Lançarma, frasco das armas de frasco


def _armor_rank_for_elements(rank: int) -> int:
    return max(1, min(3, rank))


def monster_hp(tier: int, monster_class: str, level_above: int) -> int:
    hp = MONSTER_BASE_HP * float(rules.tier_multiplier(tier)) * CLASS_HP[monster_class]
    return round(hp * (1 + LEVEL_HP * level_above))


def monster_damage_unit(tier: int, level_above: int) -> float:
    """Dano de um golpe de 100% do monstro, antes da defesa do caçador."""

    armor = rules.armor_stats(tier, 2)
    reference_hp = rules.BASE_HUNTER_HP + armor.hp
    reduction = float(rules.defense_reduction(armor.defense))
    unit = REFERENCE_HIT * reference_hp / (1 - reduction)
    if tier in STRONG_ADVANTAGE_TIERS:
        unit *= 1 - STRONG_ADVANTAGE
    elif tier in LIGHT_ADVANTAGE_TIERS:
        unit *= 1 - LIGHT_ADVANTAGE
    return unit * (1 + LEVEL_DAMAGE * level_above)


def kit_average(moves) -> float:
    damaging = [m for m in moves if m.kind in ("fisico", "elemental")]
    weights = sum(m.weight for m in damaging) or 1
    return sum(m.weight * m.power * m.hits for m in damaging) / weights


def new_combat(
    catalog: HuntingCatalog,
    loadout: Loadout,
    monster_key: str,
    tier: int,
    level: int,
    stars: int,
    *,
    monster_class: str | None = None,
    hunter_hp: int | None = None,
) -> Combat:
    """Combate novo. hunter_hp: vida com que o caçador entra (Hunter Trials); None = cheia."""

    m = catalog.monsters[monster_key]
    wtype = catalog.weapon_types[loadout.weapon_type]
    weapon = weapon_for(loadout.weapon_type)

    armor = rules.armor_stats(loadout.armor_tier, loadout.armor_rank, starter=loadout.armor_starter)
    max_hp = rules.hunter_max_hp(armor.hp, wtype.hp_percent)
    base = rules.weapon_damage(loadout.weapon_tier, loadout.weapon_rank, starter=loadout.weapon_starter)
    hunter = Hunter(
        hp=max_hp if hunter_hp is None else max(1, min(max_hp, hunter_hp)),
        max_hp=max_hp,
        weapon_type=loadout.weapon_type,
        attribute=loadout.attribute,
        base_damage=base * wtype.power_factor,
        defense_reduction=float(rules.defense_reduction(armor.defense)),
        armor_resists=list(loadout.armor_resists),
        armor_weak=list(loadout.armor_weak),
        armor_rank=_armor_rank_for_elements(loadout.armor_rank),
        bag={k: v for k, v in loadout.bag.items() if v > 0},
        res=dict(loadout.weapon_extra or {}),
    )
    weapon.setup(hunter)

    floor = rules.TIER_MIN_LEVEL[tier]
    above = max(0, level - floor)
    cls = monster_class or m.monster_class
    hp = monster_hp(tier, cls, above)
    scale = m.damage_target / kit_average(m.moves) if m.damage_target else 1.0
    monster = Monster(
        hp=hp,
        max_hp=hp,
        key=m.key,
        name=m.name,
        element=m.element,
        tier=tier,
        level=level,
        stars=stars,
        damage_unit=monster_damage_unit(tier, above),
        move_scale=scale,
        weak=list(m.weak),
        weak_strong=list(m.weak_strong),
        resists=list(m.resists),
        tendency=m.tendency,
        reads=tier not in STRONG_ADVANTAGE_TIERS,
        read_weight=READ_WEIGHT.get(stars, 0.0),
        uses={str(i): mv.uses for i, mv in enumerate(m.moves) if mv.kind == "especial"},
    )
    return Combat(hunter=hunter, monster=monster)


# --- o que o caçador pode fazer --------------------------------------------------------------


@dataclass(frozen=True)
class Choice:
    """Uma ação para os botões. key: ataque:<golpe>, bloqueio, esquiva ou item:<item>."""

    key: str
    kind: str  # golpe, especial, modo, bloqueio, esquiva, item
    available: bool
    reason: str = ""


def can_act(c: Combat) -> str:
    """"" se o caçador age; senão, o motivo (sono, paralisia, perder_acao, exausto)."""

    h = c.hunter
    if h.status.name in ("sono", "paralisia"):
        return h.status.name
    if h.lose_action:
        return "perder_acao"
    if h.res.get("exausto"):
        return "exausto"
    return ""


def choices(c: Combat) -> list[Choice]:
    h = c.hunter
    weapon = weapon_for(h.weapon_type)
    out = [Choice(f"ataque:{o.key}", o.kind, o.available, o.reason) for o in weapon.options(h)]
    out.append(Choice(BLOCK, "bloqueio", weapon.block_available(h), "" if weapon.block_available(h) else "sem_bloqueio"))
    out.append(Choice(DODGE, "esquiva", True))
    items_ok = weapon.can_use_items(h)
    for item, qty in h.bag.items():
        if qty > 0:
            out.append(Choice(f"item:{item}", "item", items_ok, "" if items_ok else "modo_demonio"))
    return out


def default_action(c: Combat) -> str:
    """Ação quando o tempo do turno acaba: a evasão do estilo da arma."""

    return weapon_for(c.hunter.weapon_type).default_evade(c.hunter)


# --- números de apoio ------------------------------------------------------------------------


def _chance(base: float, side) -> float:
    """Chance depois da Concussão que o adversário aplicou (piso de 50%)."""

    reduced = base
    for value in side.concussion:
        reduced *= 1 - value
    return max(min(base, CHANCE_FLOOR), reduced)


def _add_concussion(target, value: float) -> None:
    if value <= 0:
        return
    target.concussion_next = (target.concussion_next + [value])[-MAX_CONCUSSION:]


def _element_multiplier_on_monster(m: Monster, element: str) -> float:
    if element in m.weak_strong:
        return 1 + WEAK_STRONG
    if element in m.weak:
        return 1 + WEAK
    if element in m.resists:
        return 1 - RESIST
    return 1.0


def _element_on_hunter(h: Hunter, element: str) -> tuple[float, float]:
    """(multiplicador da fraqueza, redução da resistência) da armadura."""

    if element in h.armor_weak:
        return 1 + rules.ELEMENT_WEAK_EXTRA[h.armor_rank] / 100, 0.0
    if element in h.armor_resists:
        return 1.0, rules.ELEMENT_RESIST_REDUCTION[h.armor_rank] / 100
    return 1.0, 0.0


def _per_hit_chance(total: float, hits: int) -> float:
    total = max(0.0, min(0.99, total))
    return 1 - (1 - total) ** (1 / max(1, hits))


# --- status ----------------------------------------------------------------------------------


def _apply_status(target, name: str, events: list[Event], who: str) -> bool:
    """Tenta pôr um status (a chance já foi rolada). Devolve True se entrou."""

    if target.status.name == name:
        return False  # o mesmo status não renova
    if target.immunity.get(name, 0) > 0:
        return False
    previous = target.status_hits.get(name, 0)
    if name in ("veneno", "sangramento"):
        turns = min(STATUS_MAX_TURNS, STATUS_BASE_TURNS + previous)
    elif name == "sono":
        turns = SLEEP_MAX
    elif name == "paralisia":
        turns = 1
    else:
        turns = 0
    target.status = Status(name=name, turns=turns, blast_turns=0, fresh=True)
    target.status_hits[name] = previous + 1
    events.append(Event("status", who, {"status": name}))
    return True


def _status_chance(target, name: str, base: float) -> float:
    return base * STATUS_DECAY ** target.status_hits.get(name, 0)


def _cure(target, names, events: list[Event], who: str) -> None:
    if target.status.name in names:
        events.append(Event("cure", who, {"status": target.status.name}))
        target.status = Status()


def _took(target, dmg: int) -> None:
    """Soma o dano recebido pelo caçador (status também conta)."""

    if isinstance(target, Hunter):
        target.damage_taken += dmg


def _end_status(target, events: list[Event], who: str, rng: random.Random) -> None:
    """Fim do turno de um lado: veneno, explosão, durações e imunidades."""

    s = target.status
    if s.fresh:  # entrou neste turno: começa a contar no próximo
        s.fresh = False
        s = Status()
    if s.name == "veneno":
        dmg = max(1, round(target.max_hp * POISON))
        target.hp -= dmg
        _took(target, dmg)
        events.append(Event("poison", who, {"damage": dmg}))
    if s.name == "explosão":
        chance = 0.25 * (s.blast_turns + 1)
        if rng.random() < chance:
            dmg = round(target.max_hp * (0.10 + 0.05 * s.blast_turns))
            target.hp -= dmg
            _took(target, dmg)
            events.append(Event("blast", who, {"damage": dmg}))
            target.status = Status()
        else:
            s.blast_turns += 1
    if s.name in ("veneno", "sangramento", "paralisia", "sono") and target.status.name == s.name:
        s.turns -= 1
        if s.turns <= 0:
            if s.name in ("sono", "paralisia"):
                target.immunity[s.name] = IMMUNITY + 1  # +1: este fim de turno já desconta
            events.append(Event("status_end", who, {"status": s.name}))
            target.status = Status()
    for k in list(target.immunity):
        if k == target.status.name:
            continue
        target.immunity[k] -= 1
        if target.immunity[k] <= 0:
            del target.immunity[k]


# --- IA do monstro ---------------------------------------------------------------------------


@dataclass
class MonsterChoice:
    kind: str  # ataque, bloqueio, esquiva ou nada
    move: int = -1  # índice do golpe no kit


def _repeated(h: Hunter) -> str:
    last = h.history[-READ_WINDOW:]
    for category in (ATTACK, BLOCK, DODGE, ITEM):
        if last.count(category) >= READ_REPEAT:
            return category
    return ""


def _defend(m: Monster, rng: random.Random) -> MonsterChoice:
    main = BLOCK if m.tendency == "Bloqueio" else DODGE
    other = DODGE if main == BLOCK else BLOCK
    return MonsterChoice(main if rng.random() < TENDENCY_SHARE else other)


def _usable_moves(m: Monster, kit) -> list[int]:
    out = []
    for i, mv in enumerate(kit):
        if mv.fury_only and not m.fury:
            continue
        if mv.kind == "especial" and m.uses.get(str(i), 0) <= 0:
            continue
        out.append(i)
    return out


def _pick_move(m: Monster, kit, rng: random.Random, pool: list[int] | None = None) -> int:
    pool = pool if pool is not None else _usable_moves(m, kit)
    weights = [kit[i].weight for i in pool]
    return rng.choices(pool, weights=weights)[0]


def _move_strength(m: Monster, mv: MonsterMove) -> float:
    power = SPECIAL_POWER if mv.kind == "especial" else mv.power * m.move_scale
    return power * mv.hits


def monster_choose(c: Combat, kit, rng: random.Random) -> MonsterChoice:
    m, h = c.monster, c.hunter
    if m.status.name in ("sono", "paralisia") or m.lose_action:
        return MonsterChoice("nada")
    if m.tired:
        return _defend(m, rng)
    usable = _usable_moves(m, kit)

    # Leitura: o caçador repetiu uma ação nas últimas 3.
    repeated = _repeated(h) if m.reads else ""
    if repeated and rng.random() < m.read_weight:
        if repeated == ATTACK:
            return _defend(m, rng)
        if repeated == BLOCK:
            strongest = max(usable, key=lambda i: _move_strength(m, kit[i]))
            return MonsterChoice(ATTACK, strongest)
        if repeated == DODGE:
            effects = [i for i in usable if kit[i].kind == "efeito" or kit[i].effect]
            if effects:
                return MonsterChoice(ATTACK, _pick_move(m, kit, rng, effects))
        if repeated == ITEM:
            return MonsterChoice(ATTACK, _pick_move(m, kit, rng, usable))

    rate = FURY_ATTACK_RATE if m.fury else ATTACK_RATE
    if rng.random() < rate:
        return MonsterChoice(ATTACK, _pick_move(m, kit, rng, usable))
    return _defend(m, rng)


# --- turno -----------------------------------------------------------------------------------


def _hunter_action(c: Combat, key: str) -> Action:
    h = c.hunter
    weapon = weapon_for(h.weapon_type)
    if key == "nada":
        return Action("nada", "")
    if key == BLOCK:
        if not weapon.block_available(h):
            raise EngineError("sem_bloqueio")
        return weapon.evasion(h, BLOCK)
    if key == DODGE:
        return weapon.evasion(h, DODGE)
    if key.startswith("item:"):
        item = key.removeprefix("item:")
        if h.bag.get(item, 0) <= 0:
            raise EngineError("sem_item")
        if not weapon.can_use_items(h):
            raise EngineError("modo_demonio")
        return weapon.item_action(h, item)
    if key.startswith("ataque:"):
        move = key.removeprefix("ataque:")
        option = next((o for o in weapon.options(h) if o.key == move), None)
        if option is None:
            raise EngineError("golpe_desconhecido")
        if not option.available:
            raise EngineError(option.reason or "indisponivel")
        return weapon.attack(h, move)
    raise EngineError("acao_desconhecida")


def last_stand_chance(m) -> float:
    """Chance do "Por um fio": monstro com 20% de vida = 40%; com 70% = 15%; cheio = 0."""

    if m.max_hp <= 0:
        return 0.0
    return LAST_STAND_SHARE * max(0.0, 1 - max(m.hp, 0) / m.max_hp)


def resolve_turn(c: Combat, catalog: HuntingCatalog, action_key: str, rng: random.Random | None = None) -> TurnResult:
    if c.result:
        raise EngineError("luta_encerrada")
    rng = rng or random.Random()
    h, m = c.hunter, c.monster
    kit = catalog.monsters[m.key].moves
    weapon = weapon_for(h.weapon_type)
    events: list[Event] = []
    c.turn += 1

    # Concussão aplicada no turno anterior vale agora.
    h.concussion, h.concussion_next = h.concussion_next, []
    m.concussion, m.concussion_next = m.concussion_next, []

    blocked_reason = can_act(c)
    if blocked_reason:
        events.append(Event("cannot_act", "hunter", {"reason": blocked_reason}))
        act = Action("nada", "")
        if blocked_reason == "perder_acao":
            h.lose_action = False
            h.lose_action_immunity = LOSE_ACTION_IMMUNITY
        if blocked_reason == "exausto":
            h.res["exausto"] = False
    else:
        act = _hunter_action(c, action_key)

    mc = monster_choose(c, kit, rng)
    if m.lose_action:
        m.lose_action = False
        m.lose_action_immunity = LOSE_ACTION_IMMUNITY
        events.append(Event("cannot_act", "monster", {"reason": "perder_acao"}))
    elif mc.kind == "nada":
        events.append(Event("cannot_act", "monster", {"reason": m.status.name}))

    out = Outcome(turn=c.turn)

    # 1) Itens primeiro.
    if act.item:
        h.bag[act.item] -= 1
        if h.bag[act.item] <= 0:
            del h.bag[act.item]
        if act.item in ITEM_HEAL:
            heal = round(h.max_hp * ITEM_HEAL[act.item])
            h.hp = min(h.max_hp, h.hp + heal)
            events.append(Event("item", "hunter", {"item": act.item, "heal": heal}))
        else:
            events.append(Event("item", "hunter", {"item": act.item}))
            _cure(h, ITEM_CURES.get(act.item, ()), events, "hunter")

    # 2) Golpe do monstro no caçador.
    hunter_block_bonus_used = h.block_bonus
    h.block_bonus = 0.0
    monster_bonus = m.block_bonus
    m.block_bonus = 0.0
    counter = None  # revide do Corte Iai
    if mc.kind == ATTACK:
        out.monster_attacked = True
        mv = kit[mc.move]
        if mv.kind == "especial":
            m.uses[str(mc.move)] -= 1
        events.append(Event("monster_move", "monster", {"move": mv.name, "kind": mv.kind}))
        evaded = False
        if act.iai:
            if rng.random() < _chance(act.evade_chance, h):
                evaded = True
                out.dodged = True
                counter = 2.0
                events.append(Event("iai", "hunter", {}))
            else:
                events.append(Event("dodge_fail", "hunter", {}))
        elif act.evade == "dodge":
            if rng.random() < _chance(act.evade_chance, h):
                evaded = True
                out.dodged = True
                events.append(Event("dodge", "hunter", {}))
            else:
                events.append(Event("dodge_fail", "hunter", {}))
        blocking = False
        if act.evade == "guard":
            blocking = True
        elif act.evade == "block":
            if rng.random() < _chance(act.evade_chance, h):
                blocking = True
            else:
                events.append(Event("block_fail", "hunter", {}))
        if not evaded:
            total = 0
            landed = 0
            for _ in range(mv.hits):
                if rng.random() >= _chance(PRECISION, m):
                    continue
                landed += 1
                if mv.kind == "efeito" and mv.power <= 0:
                    continue
                power = SPECIAL_POWER if mv.kind == "especial" else mv.power * (m.move_scale if mv.kind in ("fisico", "elemental") else 1)
                dmg = m.damage_unit * power / 100
                dmg *= 1 + (FURY_DAMAGE if m.fury else 0) + monster_bonus
                elemental = mv.elemental and m.element
                reduction = 0.0
                if elemental:
                    weak, resist = _element_on_hunter(h, m.element)
                    dmg *= weak
                    reduction += resist
                else:
                    dmg *= 1 - h.defense_reduction
                if h.status.name == "sangramento":
                    dmg *= 1 + BLEED
                if h.status.name == "sono":
                    dmg *= 1 + SLEEP_WAKE
                if blocking:
                    reduction += act.block_reduction
                reduction += act.protection + h.protection_next
                reduction += 0.20 if h.buffs.get("melodia_defesa") else 0.0
                reduction += 0.10 if h.buffs.get("melodia_defesa_meia") else 0.0
                if h.weapon_type == "insect_glaive" and h.res["extratos"]["laranja"]:
                    reduction += 0.15
                dmg *= 1 - min(REDUCTION_CAP, reduction)
                total += max(0, round(dmg))
            if landed == 0:
                events.append(Event("miss", "monster", {}))
            else:
                if total > 0:
                    h.hp -= total
                    h.damage_taken += total
                    out.took_damage = True
                    events.append(Event("hit", "monster", {"damage": total, "hits": landed, "blocked": blocking}))
                    if h.status.name == "sono":
                        events.append(Event("wake", "hunter", {}))
                        h.status = Status()
                        h.immunity["sono"] = IMMUNITY + 1
                if blocking and total > 0:
                    out.blocked = True
                    events.append(Event("block", "hunter", {}))
                    if act.block_gives_bonus and act.evade != "guard":
                        h.block_bonus = BLOCK_BONUS
                elif blocking and act.evade == "guard":
                    out.blocked = True
                # Efeitos e status do golpe (a Esquiva evita; o Bloqueio não).
                if mv.effect == "concussao":
                    _add_concussion(h, CONCUSSION)
                    events.append(Event("effect", "monster", {"effect": "concussao"}))
                elif mv.effect == "perder_acao" and h.lose_action_immunity <= 0:
                    h.lose_action = True
                    events.append(Event("effect", "monster", {"effect": "perder_acao"}))
                if mv.status:
                    for _ in range(landed):
                        if rng.random() < _status_chance(h, mv.status, mv.chance / 100):
                            if _apply_status(h, mv.status, events, "monster"):
                                break
    elif mc.kind in (BLOCK, DODGE):
        events.append(Event("monster_defend", "monster", {"kind": mc.kind}))

    # 3) Golpes do caçador no monstro.
    hits = list(act.hits)
    if act.iai:
        if counter:
            hits = [weapon_hit(2.0)]
        elif mc.kind != ATTACK:
            hits = [weapon_hit(0.8)]
    if act.note == "recarga":
        events.append(Event("reload", "hunter", {}))
    if act.special:
        h.specials[act.special] = h.specials.get(act.special, 0) - 1
    if hits:
        events.append(Event("hunter_move", "hunter", {"move": act.key}))
        m_dodge = mc.kind == DODGE and rng.random() < _chance(DODGE_CHANCE, m)
        m_block = (not m_dodge) and mc.kind == BLOCK and rng.random() < _chance(BLOCK_CHANCE, m)
        if m_dodge:
            events.append(Event("dodge", "monster", {}))
        else:
            bonus = weapon.damage_bonus(h) + act.damage_bonus + hunter_block_bonus_used
            if h.buffs.get("adrenalina"):
                bonus += ADRENALINE
            crit_p = min(1.0, (weapon.crit_points(h) + act.crit_bonus) / 100 * 0.6)
            crit_mult = weapon.crit_multiplier(h)
            element = h.attribute if h.attribute in ("fogo", "água", "gelo", "trovão", "dragão") else ""
            status = act.status
            if status == "aleatorio":
                status = rng.choice(ITEM_STATUS_SHOTS)
            per_hit_status = _per_hit_chance(act.status_chance, len(hits)) if status else 0.0
            total = 0
            landed = 0
            crits = 0
            status_done = False
            woke = False
            weak_hit = ""
            for i, hit in enumerate(hits):
                precision = 1.0 if (act.iai and counter) else act.precision
                if rng.random() >= _chance(precision, h):
                    continue
                landed += 1
                power = hit.power * (NO_ATTRIBUTE_SPECIAL if act.special and not h.attribute and not hit.fixed else 1.0)
                if hit.fixed:
                    dmg = h.base_damage * hit.power
                else:
                    dmg = h.base_damage * power * (1 + bonus)
                    if not hit.no_crit and rng.random() < crit_p:
                        dmg *= crit_mult
                        crits += 1
                    is_elemental = (hit.elemental or (act.special and element)) and element
                    if is_elemental:
                        dmg *= 1 + weapon.elemental_bonus
                        if not hit.ignore_resist:
                            mult = _element_multiplier_on_monster(m, element)
                            dmg *= mult
                            if mult > 1:
                                weak_hit = element
                if m.status.name == "sono" and not woke:
                    dmg *= 1 + SLEEP_WAKE
                    woke = True
                if m_block:
                    dmg *= 1 - BLOCK_REDUCTION
                total += max(0, round(dmg))
                conc = act.concussion_per_hit if (not act.concussion_hits or landed <= act.concussion_hits) else 0
                if h.weapon_type == "hunting_horn":
                    conc = max(conc, weapon.hit_concussion(rng))
                _add_concussion(m, conc)
                _add_concussion(m, hit.concussion)
                if status and not status_done and rng.random() < _status_chance(m, status, per_hit_status):
                    status_done = _apply_status(m, status, events, "hunter")
            out.landed = landed
            out.all_landed = landed == len(hits)
            if landed == 0:
                events.append(Event("miss", "hunter", {}))
            else:
                m.hp -= total
                events.append(Event("hit", "hunter", {"damage": total, "hits": landed, "crits": crits,
                                                      "blocked": m_block, "weak": weak_hit}))
                if woke:
                    events.append(Event("wake", "monster", {}))
                    m.status = Status()
                    m.immunity["sono"] = IMMUNITY + 1
                if m_block and mc.kind == BLOCK:
                    m.block_bonus = BLOCK_BONUS
                if act.knockout_if_all and out.all_landed and m.lose_action_immunity <= 0:
                    m.lose_action = True
                    events.append(Event("knockout", "hunter", {}))

    # 4) A arma atualiza recursos.
    for kind, data in weapon.after(h, act, out, rng):
        events.append(Event(kind, "hunter", data))

    # Histórico para a IA (o que conta como cada coisa).
    if act.category:
        h.history = (h.history + [act.category])[-READ_WINDOW:]

    # 5) Fim do turno.
    _end_status(h, events, "hunter", rng)
    _end_status(m, events, "monster", rng)
    weapon.end_turn(h)
    for k in list(h.buffs):
        h.buffs[k] -= 1
        if h.buffs[k] <= 0:
            del h.buffs[k]
    h.protection_next = 0.0
    if act.key == "especial_espada" and out.landed >= 3:
        h.protection_next = 0.15
    if h.lose_action_immunity > 0 and not h.lose_action:
        h.lose_action_immunity -= 1
    if m.lose_action_immunity > 0 and not m.lose_action:
        m.lose_action_immunity -= 1

    if mc.kind == ATTACK:
        m.attack_streak += 1
        m.tired = False
        if m.attack_streak >= TIRED_AFTER:
            m.tired = True
            m.attack_streak = 0
            events.append(Event("tired", "monster", {}))
    else:
        m.attack_streak = 0
        m.tired = False
    if not m.fury and m.hp > 0 and m.hp < m.max_hp * FURY_THRESHOLD:
        m.fury = True
        events.append(Event("fury", "monster", {}))

    h.hp = min(h.max_hp, h.hp)
    if h.hp <= 0 and not h.last_stand_used and rng.random() < last_stand_chance(m):
        # Por um fio: uma vez por caçada, às vezes o dano que mataria deixa 1 de vida e dá a
        # Adrenalina. A chance vem do mérito: metade da vida que o caçador já tirou do monstro.
        h.hp = 1
        h.last_stand_used = True
        h.buffs["adrenalina"] = LAST_STAND_TURNS
        events.append(Event("last_stand", "hunter", {}))
    if h.hp <= 0:
        h.hp = 0
        c.result = "derrota"
    elif m.hp <= 0:
        m.hp = 0
        c.result = "vitoria"
    return TurnResult(events, action_key if not blocked_reason else "nada", mc.kind, c.result)


# Parte do dano "no papel" que vira dano de fato (erros, defesas do monstro, turnos de evasão,
# recarga e carga). Calibrado por simulação (dez/2026): com jogadas aleatórias, a mediana fica
# em ~1,15× a referência para todas as armas, então quem joga bem fica abaixo dela.
REFERENCE_EFFICIENCY = {
    "bow": 0.54,
    "charge_blade": 0.62,
    "dual_blades": 0.73,
    "great_sword": 0.85,
    "gunlance": 0.46,
    "hammer": 0.87,
    "heavy_bowgun": 0.52,
    "hunting_horn": 0.61,
    "insect_glaive": 0.86,
    "lance": 0.52,
    "light_bowgun": 0.54,
    "long_sword": 0.85,
    "switch_axe": 0.69,
    "sword_and_shield": 0.73,
}


def reference_turns(c: Combat) -> int:
    """Turnos de referência da nota (Hunter Trials): vida do monstro ÷ dano médio por turno.

    O dano médio é a média dos golpes comuns disponíveis no começo da luta (sem Especiais nem
    trocas de modo), com precisão, elemento contra o monstro e sem crítico, vezes a eficiência.
    """

    import copy

    h = copy.deepcopy(c.hunter)
    m = c.monster
    weapon = weapon_for(h.weapon_type)
    element = h.attribute if h.attribute in ("fogo", "água", "gelo", "trovão", "dragão") else ""
    values = []
    for option in weapon.options(h):
        if option.kind != "golpe" or not option.available:
            continue
        act = weapon.attack(copy.deepcopy(h), option.key)
        dmg = 0.0
        for hit in act.hits:
            value = h.base_damage * hit.power * (1 + act.damage_bonus)
            if hit.elemental and element and not hit.fixed:
                value *= (1 + weapon.elemental_bonus) * _element_multiplier_on_monster(m, element)
            dmg += value
        if dmg > 0:
            values.append(dmg * act.precision)
    per_turn = (sum(values) / len(values) if values else h.base_damage) * REFERENCE_EFFICIENCY.get(h.weapon_type, 0.7)
    return max(1, math.ceil(m.max_hp / max(1.0, per_turn)))


def weapon_hit(power: float):
    from .weapons import Hit

    return Hit(power)
