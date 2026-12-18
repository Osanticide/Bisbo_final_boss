"""Ícones do Monster Hunting (emojis do aplicativo) e os textos de reserva.

Os nomes são os PNGs de bisbo/assets/hud_icons/ (o emoji fica mh_hud_<nome>).
Sem o emoji, cada função devolve "" (ou a reserva) e a tela continua só com texto.
"""

from __future__ import annotations

from bisbo.hunting.emojis import EmojiSet

NO_ICONS = EmojiSet()

STATUS_ICONS = {"veneno": "st_poison", "sono": "st_sleep", "paralisia": "st_paralysis",
                "sangramento": "st_bleed", "explosão": "st_blast"}
ELEMENT_ICONS = {"fogo": "el_fire", "água": "el_water", "trovão": "el_thunder", "gelo": "el_ice", "dragão": "el_dragon"}
ITEM_ICONS = {"potion": "item_potion", "mega_potion": "item_mega_potion", "antidote": "item_antidote",
              "deodorant": "item_deodorant", "wild_jerky": "item_wild_jerky"}
MATERIAL_ICONS = {1: "mat_1", 2: "mat_2", 3: "mat_3"}  # raridade: cinza, azul, dourado
STAT_ICONS = {"power": "stat_power", "hp": "stat_hp", "defense": "stat_def"}
XP_FULL, XP_HALF, XP_EMPTY = "xp_blue", "xp_blue_half", "hp_empty"
PIP_FULL, PIP_EMPTY = "gauge_amber", "gauge_empty"
# Desenhos das telas (no lugar dos emojis do sistema). Sem o emoji, a tela fica sem desenho.
BAG = "act_item"  # o mesmo do botão Item da caçada
INVENTORY = "ui_backpack"
GUIDE = "ui_book"
CHECK = "ui_check"
CROSS = "ui_cross"
WARNING = "ui_warning"
FORGE = "ui_forge"
SHOP = "ui_shop"
SELL = "cp_coin"
BOT_SHOP = "ui_stall"
MARKET = "ui_market"
UPGRADE = "buff_up"
INVESTIGATION = "ui_search"
TROPHY = "ui_trophy"
GRADE_FULL, GRADE_HALF, GRADE_EMPTY = "grade_full", "grade_half", "grade_empty"  # nota das Hunter Trials


def badge(color: str) -> str:
    """Insígnia de Hunter Trial (moeda colorida)."""

    return f"badge_{color}"


def grade_stars(icons, grade) -> str:
    """Nota de 0 a 5, de meia em meia, com os ícones de estrela de nota (nunca ★, que é dificuldade).
    Sem os ícones, vira texto: "4,5/5"."""

    from decimal import Decimal

    value = Decimal(str(grade))
    full = int(value)
    half = value - full >= Decimal("0.5")
    names = [GRADE_FULL] * full + [GRADE_HALF] * int(half) + [GRADE_EMPTY] * (5 - full - int(half))
    out = [icons.icon(n) for n in names]
    if all(out):
        return "".join(out)
    return f"{str(value.normalize()).replace('.', ',')}/5"
BAR_SIZE = 10
PIP_LIMIT = 10  # acima disso a bolsa não desenha marcadores


def with_icon(icon: str, text: str) -> str:
    """"<:x:1> texto", ou só o texto quando não há ícone."""

    return f"{icon} {text}" if icon else text


def attribute_icon(icons: EmojiSet, name: str) -> str:
    """Ícone de um elemento (fogo, água…) ou status (veneno, sono…)."""

    return icons.icon(ELEMENT_ICONS.get(name) or STATUS_ICONS.get(name, ""))


def attribute_text(icons: EmojiSet, name: str) -> str:
    return with_icon(attribute_icon(icons, name), name)


def item_icon(icons: EmojiSet, key: str) -> str:
    return icons.icon(ITEM_ICONS.get(key, ""))


def material_icon(icons: EmojiSet, level: int) -> str:
    return icons.icon(MATERIAL_ICONS.get(level, ""))


def xp_bar(icons: EmojiSet, xp: int, needed: int) -> str:
    """Barra de XP em segmentos azuis (meio segmento quando passa da metade), ou "" sem os ícones."""

    full, half, empty = (icons.icon(name) for name in (XP_FULL, XP_HALF, XP_EMPTY))
    if not (full and half and empty):
        return ""
    halves = 0 if needed <= 0 else min(BAR_SIZE * 2, max(0, xp) * BAR_SIZE * 2 // needed)
    filled, has_half = divmod(halves, 2)
    return full * filled + half * has_half + empty * (BAR_SIZE - filled - has_half)


def pips(icons: EmojiSet, quantity: int, limit: int) -> str:
    """Marcadores da bolsa (3 de 4: três cheios e um vazio), ou "" sem os ícones ou com limite alto."""

    full, empty = icons.icon(PIP_FULL), icons.icon(PIP_EMPTY)
    if not (full and empty) or not 0 < limit <= PIP_LIMIT:
        return ""
    quantity = max(0, min(quantity, limit))
    return full * quantity + empty * (limit - quantity)
