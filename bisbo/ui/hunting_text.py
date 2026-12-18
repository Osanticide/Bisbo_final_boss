"""Textos montados do Monster Hunting (sem Discord, para poder testar).

Os modelos ficam em bisbo/texts/hunting.toml; aqui só se preenchem os campos.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog, WeaponType
from bisbo.hunting.models import BagLine, EquipmentLine, HunterSheet, StockLine
from bisbo.hunting.service import StockChoice
from bisbo.texts import Texts

PAGE_SIZE = 10  # linhas por página no inventário
LABEL_LIMIT = 100  # rótulo de opção de menu e de sugestão


def _cut(text: str, limit: int = LABEL_LIMIT) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def tier_text(texts: Texts, tier: int) -> str:
    if tier == rules.TEMPERED_TIER:
        return texts.get("hunting.common.tier_tempered")
    return texts.get("hunting.common.tier", tier=tier)


def rank_text(texts: Texts, game_rank: str) -> str:
    return texts.get(f"hunting.common.rank_{game_rank}")


def region_text(texts: Texts, region: str) -> str:
    return texts.get(f"hunting.common.region_{region}")


def join_list(texts: Texts, values: Sequence[str]) -> str:
    values = list(values)
    if len(values) <= 1:
        return "".join(values)
    return ", ".join(values[:-1]) + texts.get("hunting.common.list_and") + values[-1]


def percent(value: int) -> str:
    return f"+{value}%" if value > 0 else f"{value}%"


def style_text(texts: Texts, style: str) -> str:
    return texts.get(f"hunting.create.style_{style}")


# --- nomes -------------------------------------------------------------------------------------


def display_name(texts: Texts, name: str, monster: str = "", emoji: str = "") -> str:
    """Nome para o texto das telas: emoji, nome em negrito e o monstro entre parênteses."""

    key = "hunting.common.name_monster" if monster else "hunting.common.name"
    text = texts.get(key, nome=name, monstro=monster)
    return f"{emoji} {text}" if emoji else text


def plain_name(texts: Texts, name: str, monster: str = "") -> str:
    """Nome para menus e sugestões (sem negrito e sem emoji)."""

    if not monster:
        return name
    return texts.get("hunting.common.name_plain_monster", nome=name, monstro=monster)


def detail_text(texts: Texts, type_name: str | None, tier: int, rank: int, starter: bool) -> str:
    """Detalhe de um equipamento; type_name None = armadura."""

    fields = {"tipo": type_name or "", "tier": tier_text(texts, tier), "rank": rank}
    kind = "weapon" if type_name is not None else "armor"
    suffix = "_starter" if starter else ""
    return texts.get(f"hunting.detail.{kind}{suffix}", **fields)


def equipment_detail(texts: Texts, line: EquipmentLine) -> str:
    return detail_text(texts, line.type_name, line.tier, line.rank, line.starter)


def equipment_name(texts: Texts, line: EquipmentLine) -> str:
    return display_name(texts, line.name, line.monster, line.emoji)


# --- criação -----------------------------------------------------------------------------------


def weapon_option_description(texts: Texts, weapon_type: WeaponType) -> str:
    return texts.get(
        "hunting.create.option_description",
        nome_pt=weapon_type.name_pt,
        estilo=style_text(texts, weapon_type.style),
        vida=percent(weapon_type.hp_percent),
    )


def chosen_weapon(texts: Texts, catalog: HuntingCatalog, type_key: str) -> str:
    weapon_type = catalog.weapon_types[type_key]
    starter = catalog.starter_weapon(type_key)
    return texts.get(
        "hunting.create.chosen",
        arma=starter.names[0],
        tipo=weapon_type.name,
        nome_pt=weapon_type.name_pt,
        estilo=style_text(texts, weapon_type.style),
        vida=percent(weapon_type.hp_percent),
        dano=rules.weapon_damage(starter.tier, 1, starter=True),
    )


# --- ficha -------------------------------------------------------------------------------------

XP_BAR_SIZE = 10


def thousands(value: int) -> str:
    """1050 -> "1.050"."""

    return f"{value:,}".replace(",", ".")


def xp_bar(xp: int, needed: int) -> str:
    filled = 0 if needed <= 0 else min(XP_BAR_SIZE, xp * XP_BAR_SIZE // needed)
    return "▰" * filled + "▱" * (XP_BAR_SIZE - filled)


@dataclass(frozen=True, slots=True)
class SheetParts:
    """Os pedaços da ficha, na ordem em que aparecem. A interface monta os blocos."""

    header: str
    weapon: str
    weapon_emoji: str  # emoji do monstro da arma ("" = sem ícone)
    armor: str
    armor_emoji: str
    stats: str
    history: str
    bag: str  # "" quando não se mostra (ficha de outra pessoa)
    hint: str  # aviso do guia da arma ("" sem arma)


def sheet_parts(texts: Texts, sheet: HunterSheet, name: str, *, own: bool) -> SheetParts:
    hunter = sheet.hunter
    regions = sorted(sheet.region_tiers.items())
    header_lines = [
        texts.get("hunting.sheet.title", nome=name),
        texts.get(
            "hunting.sheet.level",
            nivel=hunter.level,
            regioes=texts.get("hunting.sheet.region_separator").join(
                texts.get("hunting.sheet.region", regiao=region_text(texts, region), tier=tier_text(texts, tier))
                for region, tier in regions
            ),
        ),
        texts.get(
            "hunting.sheet.xp",
            barra=xp_bar(hunter.xp, sheet.xp_needed),
            xp=hunter.xp,
            necessario=sheet.xp_needed,
        ),
    ]
    for region, tier in regions:
        following = rules.next_tier(tier)
        if following is None:
            continue
        needed = rules.TIER_MIN_LEVEL[following]
        key = "promotion_open" if hunter.level >= needed else "promotion_locked"
        header_lines.append(
            texts.get(
                f"hunting.sheet.{key}",
                regiao=region_text(texts, region),
                tier=tier_text(texts, following),
                nivel=needed,
            )
        )

    if sheet.weapon:
        w = sheet.weapon
        weapon = texts.get(
            "hunting.sheet.weapon",
            arma=display_name(texts, w.name, w.monster),
            detalhe=detail_text(texts, w.type_name, w.tier, w.rank, w.starter),
            poder=w.damage,
            estilo=style_text(texts, w.style),
            atributo=w.attribute or texts.get("hunting.sheet.no_attribute"),
        )
        weapon_emoji = w.emoji
        hint = texts.get("hunting.sheet.guide_hint", arma=w.type_name)
    else:
        weapon, weapon_emoji, hint = texts.get("hunting.sheet.weapon_none"), "", ""

    if sheet.armor:
        a = sheet.armor
        resist_parts = []
        if a.resists:
            resist_parts.append(texts.get("hunting.sheet.resists", lista=join_list(texts, a.resists)))
        if a.weak:
            resist_parts.append(texts.get("hunting.sheet.weak", lista=join_list(texts, a.weak)))
        armor = texts.get(
            "hunting.sheet.armor",
            armadura=display_name(texts, a.name, a.monster),
            detalhe=detail_text(texts, None, a.tier, a.rank, a.starter),
            vida=a.hp,
            defesa=a.defense,
            resistencias=texts.get("hunting.sheet.resists_separator").join(resist_parts)
            or texts.get("hunting.sheet.no_resists"),
        )
        armor_emoji = a.emoji
    else:
        armor, armor_emoji = texts.get("hunting.sheet.armor_none"), ""

    bag = ""
    if own:
        if sheet.bag:
            bag = texts.get(
                "hunting.sheet.bag",
                itens=texts.get("hunting.sheet.bag_separator").join(
                    texts.get("hunting.sheet.bag_item", quantidade=line.wanted, nome=line.name)
                    for line in sheet.bag
                ),
            )
        else:
            bag = texts.get("hunting.sheet.bag_empty")

    return SheetParts(
        header="\n".join(header_lines),
        weapon=f"{texts.get('hunting.sheet.weapon_label')}\n{weapon}",
        weapon_emoji=weapon_emoji,
        armor=f"{texts.get('hunting.sheet.armor_label')}\n{armor}",
        armor_emoji=armor_emoji,
        stats=texts.get("hunting.sheet.stats", vida=thousands(sheet.max_hp), reducao=sheet.defense_percent),
        history=f"{texts.get('hunting.sheet.history_label')}\n{history_text(texts, sheet.history)}",
        bag=bag,
        hint=hint,
    )


def history_text(texts: Texts, totals) -> str:
    """Linha do histórico na ficha (o histórico completo chega com o /hunt historico, no MH4)."""

    if totals is None:
        return texts.get("hunting.sheet.history_empty")
    line = texts.get("hunting.sheet.history_line", cacadas=thousands(totals.hunts), vitorias=thousands(totals.victories))
    if totals.top_monster:
        icon = f"{totals.top_emoji} " if totals.top_emoji else ""
        line += texts.get("hunting.sheet.history_top", icone=icon, monstro=totals.top_monster, n=totals.top_victories)
    return line


# --- guia das armas ----------------------------------------------------------------------------

GUIDE_TABS = ("overview", "moves", "special")


def guide_page(texts: Texts, weapon_type: WeaponType, tab: str) -> tuple[str, str]:
    """(cabeçalho, conteúdo da aba) do guia de um tipo de arma."""

    header = "\n".join(
        [
            texts.get("hunting.guide.title", arma=weapon_type.name),
            texts.get(
                "hunting.guide.subtitle",
                nome_pt=weapon_type.name_pt,
                estilo=style_text(texts, weapon_type.style),
                vida=percent(weapon_type.hp_percent),
                resumo=texts.get(f"weapon_guide.{weapon_type.key}.summary"),
            ),
        ]
    )
    return header, texts.get(f"weapon_guide.{weapon_type.key}.{tab}")


# --- inventário --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EquipOption:
    """Uma opção do menu "Equipar…" do inventário."""

    label: str
    description: str
    value: str  # id do equipamento
    emoji: str


@dataclass(frozen=True, slots=True)
class InventoryEntry:
    """Uma linha do inventário e, se der para equipar, a opção do menu."""

    text: str
    option: EquipOption | None = None


def page_count(total: int) -> int:
    return max(1, -(-total // PAGE_SIZE))


def equipment_line(texts: Texts, line: EquipmentLine) -> str:
    fields = {
        "nome": equipment_name(texts, line),
        "quantidade": texts.get("hunting.inventory.count", quantidade=line.count) if line.count > 1 else "",
        "detalhe": equipment_detail(texts, line),
        "dano": line.damage,
        "atributo": texts.get("hunting.inventory.attribute", atributo=line.attribute) if line.attribute else "",
        "vida": line.hp,
        "defesa": line.defense,
        "equipado": texts.get("hunting.inventory.equipped_mark") if line.equipped else "",
    }
    key = "line_weapon" if line.is_weapon else "line_armor"
    return texts.get(f"hunting.inventory.{key}", **fields)


def equip_option(texts: Texts, line: EquipmentLine) -> EquipOption:
    label = plain_name(texts, line.name, line.monster)
    if line.count > 1:
        label += texts.get("hunting.inventory.count", quantidade=line.count)
    key = "option_weapon" if line.is_weapon else "option_armor"
    description = texts.get(
        f"hunting.inventory.{key}",
        detalhe=equipment_detail(texts, line),
        dano=line.damage,
        vida=line.hp,
        defesa=line.defense,
    )
    return EquipOption(_cut(label), _cut(description), str(line.equipment.id), line.emoji)


def equipment_entries(texts: Texts, lines: Sequence[EquipmentLine]) -> list[InventoryEntry]:
    return [
        InventoryEntry(equipment_line(texts, line), None if line.equipped else equip_option(texts, line))
        for line in lines
    ]


def stock_entries(texts: Texts, lines: Sequence[StockLine], *, materials: bool) -> list[InventoryEntry]:
    if materials:
        return [
            InventoryEntry(
                texts.get(
                    "hunting.inventory.line_material",
                    nome=display_name(texts, line.name, emoji=line.emoji),
                    quantidade=line.quantity,
                    monstro=line.monster,
                    rank=rank_text(texts, line.game_rank),
                    nivel=line.level,
                )
            )
            for line in lines
        ]
    return [
        InventoryEntry(texts.get("hunting.inventory.line_item", nome=line.name, quantidade=line.quantity))
        for line in lines
    ]


def tab_label(texts: Texts, tab: str, quantity: int) -> str:
    return texts.get(f"hunting.inventory.tab_{tab}", quantidade=quantity)


# --- equipar -----------------------------------------------------------------------------------


def equip_message(texts: Texts, line: EquipmentLine, before: HunterSheet, after: HunterSheet) -> str:
    """Confirmação de equipar com o antes e depois (só o que mudou)."""

    lines = [
        texts.get(
            "hunting.equip.done", nome=equipment_name(texts, line), detalhe=equipment_detail(texts, line)
        )
    ]
    old_damage = before.weapon.damage if before.weapon else 0
    new_damage = after.weapon.damage if after.weapon else 0
    if old_damage != new_damage:
        lines.append(texts.get("hunting.equip.compare_damage", antes=old_damage, depois=new_damage))
    if before.max_hp != after.max_hp:
        lines.append(texts.get("hunting.equip.compare_hp", antes=before.max_hp, depois=after.max_hp))
    if before.defense_percent != after.defense_percent:
        lines.append(
            texts.get(
                "hunting.equip.compare_defense",
                antes=before.defense_percent,
                depois=after.defense_percent,
            )
        )
    return "\n".join(lines)


# --- bolsa -------------------------------------------------------------------------------------


def bag_fields(line: BagLine) -> dict[str, object]:
    return {"nome": line.name, "quantidade": line.wanted, "limite": line.limit, "estoque": line.in_stock}


def bag_line(texts: Texts, line: BagLine) -> str:
    key = "line_short" if line.in_stock < line.wanted else "line"
    return texts.get(f"hunting.bag.{key}", **bag_fields(line))


def bag_body(texts: Texts, lines: Sequence[BagLine]) -> str:
    """O que está na bolsa (só os itens com quantidade), ou o aviso de bolsa vazia."""

    filled = [line for line in lines if line.wanted > 0]
    if not filled:
        return texts.get("hunting.bag.empty")
    return "\n".join(bag_line(texts, line) for line in filled)


# --- sugestões (autocomplete) ------------------------------------------------------------------


def stock_choice_label(texts: Texts, choice: StockChoice, quantity: int | None = None) -> str:
    if choice.is_item:
        label = texts.get(
            "hunting.test.choice_item", nome=choice.name, monstro="", rank="", nivel="", tipo="",
            tier="", quantidade="",
        )
    else:
        label = texts.get(
            "hunting.test.choice_material",
            nome=choice.name,
            monstro=choice.monster,
            rank=rank_text(texts, choice.game_rank),
            nivel=choice.level,
            tipo="",
            tier="",
            quantidade="",
        )
    if quantity is not None:
        label = texts.get(
            "hunting.test.choice_owned", nome=label, quantidade=quantity, monstro="", rank="",
            nivel="", tipo="", tier="",
        )
    return _cut(label)


def equipment_choice_label(
    texts: Texts, name: str, monster: str, type_short: str | None, tier: int
) -> str:
    key = "choice_weapon" if type_short is not None else "choice_armor"
    return _cut(
        texts.get(
            f"hunting.test.{key}",
            nome=plain_name(texts, name, monster),
            tipo=type_short or "",
            tier=tier_text(texts, tier),
            monstro=monster,
            rank="",
            nivel="",
            quantidade="",
        )
    )


def owned_equipment_label(texts: Texts, line: EquipmentLine) -> str:
    """Sugestão com o que a pessoa tem (equipar, remover)."""

    label = plain_name(texts, line.name, line.monster)
    if line.count > 1:
        label += texts.get("hunting.inventory.count", quantidade=line.count)
    return _cut(f"{label} · {equipment_detail(texts, line)}")
