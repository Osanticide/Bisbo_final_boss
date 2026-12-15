"""Regras puras do Monster Hunting (sem Discord e sem banco).

Os números vêm do Guia de decisões. Mudou um número aqui, atualiza o Guia na
mesma entrega (REGRAS_DO_MONSTER_HUNTING.md, seção 0).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# --- tiers -----------------------------------------------------------------------------------

TEMPERED_TIER = 11  # o tier de Temperados vem depois do 10
REGION_WILDS = "wilds"

TIER_MULTIPLIERS: dict[int, Decimal] = {
    1: Decimal("1.00"), 2: Decimal("1.12"), 3: Decimal("1.24"), 4: Decimal("1.36"),
    5: Decimal("1.48"), 6: Decimal("1.70"), 7: Decimal("1.82"), 8: Decimal("1.94"),
    9: Decimal("2.06"), 10: Decimal("2.18"), TEMPERED_TIER: Decimal("2.35"),
}

# Nível mínimo do caçador para cada tier (a promoção do tier anterior libera ao chegar nele).
TIER_MIN_LEVEL: dict[int, int] = {
    1: 1, 2: 6, 3: 12, 4: 19, 5: 27, 6: 36, 7: 46, 8: 57, 9: 69, 10: 83, TEMPERED_TIER: 100,
}

# --- nível do caçador ------------------------------------------------------------------------

LAST_PRICED_LEVEL = 100  # depois do 100, cada nível custa o mesmo que o 100

# --- equipamento -----------------------------------------------------------------------------

BASE_HUNTER_HP = 500
BASE_WEAPON_DAMAGE = 300  # golpe de 100% no rank 1 do tier 1, antes do fator da arma
BASE_ARMOR_HP = 500
BASE_ARMOR_DEFENSE = 25
WEAPON_RANK_BONUS = Decimal("1.20")  # +20% por rank
ARMOR_RANK_BONUS = Decimal("1.10")  # +10% por rank

# Equipamento inicial: 70% dos atributos do tier 1 rank 1.
STARTER_FRACTION = Decimal("0.70")

CRAFT_BASE_COST = 850
CRAFT_RANK_FACTOR = {1: Decimal("1"), 2: Decimal("1.8"), 3: Decimal("3")}
UPGRADE_COST_FRACTION = Decimal("0.75")
MATERIAL_PRICE_FRACTION = Decimal("0.02")
EQUIPMENT_SALE_FRACTION = Decimal("0.30")

ELEMENT_RESIST_REDUCTION = {1: 15, 2: 25, 3: 50}  # % a menos no elemento resistido
ELEMENT_WEAK_EXTRA = {1: 50, 2: 25, 3: 15}  # % a mais no elemento fraco


def _round(value: Decimal, places: str = "1") -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def tier_multiplier(tier: int) -> Decimal:
    try:
        return TIER_MULTIPLIERS[tier]
    except KeyError:
        raise ValueError(f"Tier inválido: {tier}.") from None


def next_tier(tier: int) -> int | None:
    return tier + 1 if tier < TEMPERED_TIER else None


# --- XP do caçador -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HunterProgress:
    level: int
    xp: int
    levels_gained: int


def xp_required(level: int) -> int:
    """XP para sair do nível informado: 100 + 8 × nível^1,35 (o nível 100 em diante custa igual)."""

    if level < 1:
        raise ValueError("O nível mínimo é 1.")
    priced = min(level, LAST_PRICED_LEVEL)
    return int(_round(Decimal(100) + Decimal(8) * Decimal(priced ** 1.35)))


def apply_xp(level: int, xp: int, gained: int) -> HunterProgress:
    """Soma XP e processa todos os níveis alcançados (XP guardado dentro do nível)."""

    if gained < 0:
        raise ValueError("O XP ganho não pode ser negativo.")

    xp += gained
    levels_gained = 0
    while xp >= xp_required(level):
        xp -= xp_required(level)
        level += 1
        levels_gained += 1
    return HunterProgress(level=level, xp=xp, levels_gained=levels_gained)


# --- atributos do equipamento --------------------------------------------------------------


def weapon_damage(tier: int, rank: int, *, starter: bool = False) -> int:
    """Dano de um golpe de 100% de potência, antes do fator de potência do tipo de arma."""

    value = Decimal(BASE_WEAPON_DAMAGE) * tier_multiplier(tier) * WEAPON_RANK_BONUS ** (rank - 1)
    if starter:
        value *= STARTER_FRACTION
    return int(_round(value))


@dataclass(frozen=True, slots=True)
class ArmorStats:
    hp: int
    defense: int


def armor_stats(tier: int, rank: int, *, starter: bool = False) -> ArmorStats:
    scale = tier_multiplier(tier) * ARMOR_RANK_BONUS ** (rank - 1)
    if starter:
        scale *= STARTER_FRACTION
    return ArmorStats(
        hp=int(_round(BASE_ARMOR_HP * scale)),
        defense=int(_round(BASE_ARMOR_DEFENSE * scale)),
    )


def hunter_max_hp(armor_hp: int, weapon_hp_percent: int) -> int:
    """Vida total: (500 base + vida da armadura), ajustada pela vida do tipo de arma."""

    total = Decimal(BASE_HUNTER_HP + armor_hp) * (1 + Decimal(weapon_hp_percent) / 100)
    return int(_round(total))


def defense_reduction(defense: int) -> Decimal:
    """Quanto a defesa reduz do dano físico: defesa ÷ (100 + defesa)."""

    return Decimal(defense) / (100 + Decimal(defense))


# --- preços ------------------------------------------------------------------------------------


def crafting_cost(tier: int, rank: int) -> Decimal:
    """Fabricar do zero: 850 × multiplicador do tier × 1 / 1,8 / 3, arredondado de 10 em 10."""

    value = CRAFT_BASE_COST * tier_multiplier(tier) * CRAFT_RANK_FACTOR[rank]
    return _round(value / 10) * 10


def upgrade_cost(tier: int, new_rank: int) -> Decimal:
    return _round(crafting_cost(tier, new_rank) * UPGRADE_COST_FRACTION)


def material_price(tier: int, level: int) -> Decimal:
    """Venda ao bot: 2% do custo de fabricar a arma do rank que o material serve."""

    return _round(crafting_cost(tier, level) * MATERIAL_PRICE_FRACTION)


def equipment_sale_price(tier: int, rank: int) -> Decimal:
    return _round(crafting_cost(tier, rank) * EQUIPMENT_SALE_FRACTION)


# --- bolsa -----------------------------------------------------------------------------------


def bag_add(current: int, amount: int, limit: int) -> int:
    """Nova quantidade de um item na bolsa (nunca passa do limite por caçada)."""

    if amount < 1:
        raise ValueError("A quantidade precisa ser positiva.")
    return min(current + amount, limit)


def bag_remove(current: int, amount: int | None) -> int:
    """Nova quantidade depois de tirar (None tira tudo)."""

    if amount is None:
        return 0
    if amount < 1:
        raise ValueError("A quantidade precisa ser positiva.")
    return max(current - amount, 0)


def bag_loadout(desired: dict[str, int], stock: dict[str, int]) -> dict[str, int]:
    """O que vai de fato para a caçada: o pedido na bolsa, até o que há no estoque."""

    return {key: min(qty, stock.get(key, 0)) for key, qty in desired.items() if qty > 0}
