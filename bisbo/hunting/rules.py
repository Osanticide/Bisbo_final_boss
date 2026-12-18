"""Regras puras do Monster Hunting (sem Discord e sem banco).

Os números vêm do Guia de decisões. Mudou um número aqui, atualiza o Guia na
mesma entrega (REGRAS_DO_MONSTER_HUNTING.md, seção 0).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from bisbo.rewards.rules import BRASILIA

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
    """75% de fabricar o rank novo do zero, arredondado de 10 em 10."""

    return _round(crafting_cost(tier, new_rank) * UPGRADE_COST_FRACTION / 10) * 10


# --- receitas da forja -------------------------------------------------------------------------

# Material do mesmo monstro e do mesmo rank do jogo: nível do material -> quantidade.
# A chave é (rank novo, upgrade?). O upgrade sempre pede menos caçadas que o rank do zero.
WEAPON_RECIPES: dict[tuple[int, bool], dict[int, int]] = {
    (1, False): {1: 7},
    (2, True): {2: 6},
    (2, False): {2: 7, 1: 4},
    (3, True): {3: 5},
    (3, False): {3: 6, 2: 4},
}
ARMOR_RECIPES: dict[tuple[int, bool], dict[int, int]] = {
    (1, False): {1: 10},
    (2, True): {2: 9},
    (2, False): {2: 10, 1: 6},
    (3, True): {3: 7},
    (3, False): {3: 8, 2: 6},
}


def forge_recipe(kind: str, rank: int, *, upgrade: bool) -> dict[int, int]:
    """Materiais para fabricar (ou fazer o upgrade para) o rank: nível -> quantidade."""

    recipes = WEAPON_RECIPES if kind == "weapon" else ARMOR_RECIPES
    try:
        return dict(recipes[(rank, upgrade)])
    except KeyError:
        raise ValueError(f"Receita inválida: {kind} rank {rank} upgrade={upgrade}.") from None


def forge_cost(tier: int, rank: int, *, upgrade: bool) -> Decimal:
    return upgrade_cost(tier, rank) if upgrade else crafting_cost(tier, rank)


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


# --- recompensas da caçada -------------------------------------------------------------------

STAR_XP: dict[int, Decimal] = {  # linear de 1,00 (★) a 1,75 (★★★★★)
    1: Decimal("1.00"), 2: Decimal("1.19"), 3: Decimal("1.38"), 4: Decimal("1.56"), 5: Decimal("1.75"),
}
HUNT_XP_BASE = 80
HUNT_XP_PER_TIER = Decimal("0.3")
MONSTER_LEVEL_XP = Decimal("0.02")  # por nível do monstro acima do piso do tier…
MONSTER_LEVEL_XP_CAP = 10  # …contando no máximo 10 níveis
SOCIAL_XP_BASE = 25  # o dobro do ritmo da voz
SOCIAL_XP_PER_TIER = 3
SOCIAL_XP_TEMPERED = 55
DROP_COUNT_WEIGHTS = {3: 40, 4: 40, 5: 20}  # média de 3,8 drops por vitória
DEFEAT_COOLDOWN_MINUTES = 5
PAUSE_EXPIRES_HOURS = 24
HISTORY_KEEP = 15  # caçadas guardadas em detalhe por caçador (as contagens ficam para sempre)
THREAD_CLOSE_MINUTES = 5


def hunt_rank(tier: int) -> str:
    """Rank do jogo dos drops: Rank Baixo nos tiers 1–5, Rank Alto (materiais +) do 6 em diante."""

    return "baixo" if tier <= 5 else "alto"


def hunter_xp(tier: int, stars: int, monster_level: int) -> int:
    """80 × (1 + 0,3 × (tier − 1)) × estrelas × (1 + 0,02 × níveis acima do piso, até 10)."""

    above = min(max(monster_level - TIER_MIN_LEVEL[tier], 0), MONSTER_LEVEL_XP_CAP)
    value = (
        Decimal(HUNT_XP_BASE)
        * (1 + HUNT_XP_PER_TIER * (tier - 1))
        * STAR_XP[stars]
        * (1 + MONSTER_LEVEL_XP * above)
    )
    return int(_round(value))


def social_xp(tier: int) -> int:
    """XP de perfil por caçada vencida: 25 + 3 por tier acima do 1º (Temperados: 55)."""

    if tier >= TEMPERED_TIER:
        return SOCIAL_XP_TEMPERED
    return SOCIAL_XP_BASE + SOCIAL_XP_PER_TIER * (tier - 1)


def drop_rarity(stars: int) -> tuple[int, int, int]:
    """Chance (%) de cada drop ser material 1, 2 ou 3: 60/30/10 com ★; cada estrela tira 4 do 1 e dá 2 ao 2 e ao 3."""

    extra = stars - 1
    return 60 - 4 * extra, 30 + 2 * extra, 10 + 2 * extra


def roll_drops(materials: dict[int, str], stars: int, rng) -> dict[str, int]:
    """Sorteia os drops de uma vitória. materials: nível (1, 2, 3) -> chave do material."""

    if not materials:
        return {}
    counts = list(DROP_COUNT_WEIGHTS)
    amount = rng.choices(counts, weights=[DROP_COUNT_WEIGHTS[c] for c in counts])[0]
    levels = [1, 2, 3]
    weights = list(drop_rarity(stars))
    out: dict[str, int] = {}
    for _ in range(amount):
        level = rng.choices(levels, weights=weights)[0]
        # Se o monstro não tiver aquele material, cai o mais próximo abaixo (ou acima).
        key = next(
            (materials[lv] for lv in (level, level - 1, level - 2, level + 1, level + 2) if lv in materials),
            None,
        )
        if key:
            out[key] = out.get(key, 0) + 1
    return out


# --- Loja do bot ---------------------------------------------------------------------------------

BOT_SHOP_MARKUP = 3  # o bot revende por 3× o que pagou (fixo; oferta e demanda vêm com o mercado)


def bot_shop_price(unit_paid: Decimal) -> Decimal:
    return unit_paid * BOT_SHOP_MARKUP


def bot_shop_week(now: datetime) -> tuple[datetime, datetime]:
    """(começo da semana do estoque, próxima zerada): toda segunda à 0h de Brasília."""

    local = now.astimezone(BRASILIA)
    start = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=7)


# --- mercado entre caçadores -------------------------------------------------------------------

MARKET_MARKUP = 2  # o anúncio custa 2× o que o bot pagaria (fixo; oferta e demanda no MH3.5b)
MARKET_FEE = Decimal("0.10")  # 10% de cada venda vai para o Bisbo
MARKET_DAYS = 7  # o anúncio vence e o item volta ao inventário
MARKET_MAX_LISTINGS = 10  # anúncios ao mesmo tempo por caçador


def market_price(bot_pays: Decimal) -> Decimal:
    return bot_pays * MARKET_MARKUP


def market_fee(total: Decimal) -> Decimal:
    """A taxa do Bisbo sobre uma venda, arredondada ao centavo."""

    return (total * MARKET_FEE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --- oferta e demanda (MH3.5b) ---------------------------------------------------------------------
# Cada item tem um fator que multiplica o preço base (venda ao bot; o mercado e a Loja do bot
# vêm dele). Uma vez por dia, à 0h de Brasília, o fator anda na direção da procura dos últimos
# 7 dias: demanda = compras no mercado e na Loja do bot; oferta = vendas ao bot e anúncios.

FACTOR_MIN, FACTOR_MAX = Decimal("0.70"), Decimal("1.30")
FACTOR_STEP = Decimal("0.05")  # o máximo que o fator anda por dia
FACTOR_PULL = Decimal("0.30")  # procura toda de um lado só leva o alvo a ±30%
FACTOR_DAMPING = 10  # amortecedor: pouca movimentação mexe pouco
PRICE_WINDOW_DAYS = 7
PRICE_USER_CAP = 20  # cada caçador conta no máximo 20 unidades por item na janela
PRICE_HISTORY_DAYS = 30


def next_factor(old: Decimal, demand: int, supply: int) -> Decimal:
    """O fator de amanhã: um passo de no máximo 5% rumo ao alvo, entre 0,70 e 1,30."""

    target = Decimal(1) + FACTOR_PULL * Decimal(demand - supply) / Decimal(demand + supply + FACTOR_DAMPING)
    step = max(-FACTOR_STEP, min(FACTOR_STEP, target - old))
    return max(FACTOR_MIN, min(FACTOR_MAX, old + step)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def priced(base: Decimal, factor: Decimal) -> Decimal:
    """Preço base × fator, em CP inteiros (nunca menos de 1)."""

    return max(Decimal(1), (base * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# --- missão de promoção (MH4) ----------------------------------------------------------------------

PROMOTION_STARS = 3  # o chefe vem sempre com ★★★, no nível mais alto do tier
PROMOTION_REFUND = Decimal("0.5")  # na derrota, metade do custo volta (CP criado na hora)
PROMOTION_XP_MULTIPLIER = 2
PROMOTION_DROP_ROLLS = 2  # drops em dobro
LAST_PLAYABLE_TIER = 10  # os Temperados ainda não existem: a promoção do tier 10 espera


def promotion_cost(tier: int) -> Decimal:
    """Custo da promoção do tier: a arma rank 1 do próximo tier."""

    return crafting_cost(tier + 1, 1)


def promotion_refund(cost: Decimal) -> Decimal:
    return (cost * PROMOTION_REFUND).quantize(Decimal(1), rounding=ROUND_HALF_UP)


# --- investigações (MH5) -----------------------------------------------------------------------

INVESTIGATION_KILLS = 2  # vitórias no mesmo monstro, tier e região para liberar a investigação
INVESTIGATION_COST_FRACTION = Decimal("0.2")  # um quinto da forja da arma rank 1 do tier


def investigation_cost(tier: int) -> Decimal:
    """Preço de uma investigação: 1/5 da arma rank 1 do tier, de 10 em 10 (170 CP no tier 1)."""

    return _round(crafting_cost(tier, 1) * INVESTIGATION_COST_FRACTION / 10) * 10


# --- Hunter Trials (MH6) -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Trial:
    number: int
    block_tier: int  # tier do combate (o último do bloco); nível = teto desse tier
    unlock_tier: int  # o Wilds precisa ter liberado este tier
    monsters: tuple[str, str, str, str]
    stars: tuple[int, int, int, int]
    price: int  # CP
    badge: str  # cor da insígnia (ícone badge_<cor>)
    profile_xp: int  # XP de perfil bônus na primeira vez


TRIAL_STARS = (2, 3, 3, 4)
TRIALS: dict[int, Trial] = {
    1: Trial(1, 3, 4, ("congalala", "uth_duna", "ajarakan", "rey_dau"), TRIAL_STARS, 2500, "green", 200),
    2: Trial(2, 6, 7, ("guardian_ebony_odogaron", "jin_dahaad", "guardian_arkveld", "gypceros"), TRIAL_STARS, 4000,
             "cyan", 300),
    3: Trial(3, 9, 10, ("guardian_fulgur_anjanath", "gravios", "mizutsune", "gore_magala"), TRIAL_STARS, 6000,
             "purple", 400),
}
TRIAL_REGION = "wilds"
TRIAL_HEALS = (Decimal("0.45"), Decimal("0.40"), Decimal("0.30"))  # vida máxima curada depois das lutas 1, 2 e 3
TRIAL_FIRST_CP = Decimal("1.5")  # CP de volta na primeira vez que completa (× o preço)
TRIAL_REPEAT_CP = Decimal("0.5")  # nas vezes seguintes
TRIAL_BONUS_DROPS = 2  # materiais extras por monstro ao completar
TRIAL_BONUS_RARITY = (20, 50, 30)  # pesos dos materiais 1, 2 e 3 nos extras
TRIAL_REPEAT_HUNTER_XP = Decimal("0.5")  # bônus de XP de caçador nas repetições (× o das lutas)
TRIAL_REPEAT_PROFILE_XP = Decimal("0.25")  # bônus de XP de perfil nas repetições (× o da primeira vez)
GRADE_MAX = Decimal(5)
GRADE_DAMAGE_MAX = Decimal("2.5")  # o dano recebido tira até 2,5 (2,5 × dano ÷ vida máxima)
GRADE_TURNS_MAX = Decimal("2.5")  # os turnos acima da referência tiram até 2,5
GRADE_TURNS_STEP = Decimal("0.5")  # −0,5 a cada 20% acima da referência
GRADE_TURNS_EVERY = Decimal("0.2")


def trial_heal(stage: int, max_hp: int) -> int:
    """Vida curada no intervalo depois da luta stage (0, 1 ou 2)."""

    return int(_round(TRIAL_HEALS[stage] * max_hp))


def round_half(value: Decimal) -> Decimal:
    """Arredonda para a meia estrela mais próxima (0,25 sobe)."""

    return (value * 2).quantize(Decimal(1), rounding=ROUND_HALF_UP) / 2


def fight_grade(damage_taken: int, max_hp: int, turns: int, reference: int) -> Decimal:
    """Nota de uma luta da trial (0 a 5, de meia em meia). Itens não descontam."""

    damage = min(GRADE_DAMAGE_MAX, GRADE_DAMAGE_MAX * Decimal(damage_taken) / Decimal(max(1, max_hp)))
    over = Decimal(turns) / Decimal(max(1, reference)) - 1
    steps = int(over / GRADE_TURNS_EVERY) if over > 0 else 0
    slow = min(GRADE_TURNS_MAX, GRADE_TURNS_STEP * steps)
    return max(Decimal(0), round_half(GRADE_MAX - damage - slow))


def trial_grade(grades) -> Decimal:
    grades = list(grades)
    return round_half(sum(grades, Decimal(0)) / len(grades)) if grades else Decimal(0)


def trial_reward_cp(price: int, first: bool) -> int:
    return int(_round(Decimal(price) * (TRIAL_FIRST_CP if first else TRIAL_REPEAT_CP)))


def trial_bonus_xp(fights_xp: int, profile_xp: int, first: bool) -> tuple[int, int]:
    """(XP de caçador, XP de perfil) bônus ao completar."""

    if first:
        return fights_xp, profile_xp
    return int(_round(fights_xp * TRIAL_REPEAT_HUNTER_XP)), int(_round(profile_xp * TRIAL_REPEAT_PROFILE_XP))


def roll_trial_bonus(materials: dict[int, str], rng) -> dict[str, int]:
    """Os materiais extras de um monstro ao completar a trial."""

    out: dict[str, int] = {}
    if not materials:
        return out
    for _ in range(TRIAL_BONUS_DROPS):
        level = rng.choices([1, 2, 3], weights=TRIAL_BONUS_RARITY)[0]
        key = next((materials[lv] for lv in (level, level - 1, level - 2, level + 1, level + 2) if lv in materials), None)
        if key:
            out[key] = out.get(key, 0) + 1
    return out
