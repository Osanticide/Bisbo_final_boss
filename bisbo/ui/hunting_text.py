"""Textos montados do Monster Hunting (sem Discord, para poder testar).

Os modelos ficam em bisbo/texts/hunting.toml; aqui só se preenchem os campos.
"""

from __future__ import annotations

from collections.abc import Sequence

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog, WeaponType
from bisbo.hunting.models import BagLine, HunterSheet, StockLine
from bisbo.hunting.service import EquipmentLine, StockChoice
from bisbo.texts import Texts
from bisbo.ui.formatting import progress_bar

PAGE_SIZE = 10  # linhas por página no inventário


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


def detail_text(texts: Texts, type_name: str | None, tier: int, rank: int, starter: bool) -> str:
    """Detalhe de um equipamento; type_name None = armadura."""

    fields = {"tipo": type_name or "", "tier": tier_text(texts, tier), "rank": rank}
    kind = "weapon" if type_name is not None else "armor"
    suffix = "_starter" if starter else ""
    return texts.get(f"hunting.detail.{kind}{suffix}", **fields)


def equipment_detail(texts: Texts, line: EquipmentLine) -> str:
    return detail_text(texts, line.type_name, line.tier, line.rank, line.starter)


# --- criação ---------------------------------------------------------------------------------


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


# --- ficha -----------------------------------------------------------------------------------


def sheet_blocks(texts: Texts, sheet: HunterSheet, name: str) -> list[str]:
    """Os blocos de texto da ficha, na ordem (a interface põe separadores entre eles)."""

    hunter = sheet.hunter
    header = "\n".join(
        [
            texts.get("hunting.sheet.title", nome=name),
            texts.get(
                "hunting.sheet.level",
                nivel=hunter.level,
                xp=hunter.xp,
                necessario=sheet.xp_needed,
                barra=progress_bar(hunter.xp, sheet.xp_needed),
            ),
            *(
                texts.get(
                    "hunting.sheet.region",
                    regiao=region_text(texts, region),
                    tier=tier_text(texts, tier),
                )
                for region, tier in sorted(sheet.region_tiers.items())
            ),
        ]
    )

    if sheet.weapon:
        w = sheet.weapon
        weapon = texts.get(
            "hunting.sheet.weapon",
            arma=w.name,
            detalhe=detail_text(texts, w.type_name, w.tier, w.rank, w.starter),
            dano=w.damage,
            atributo=texts.get("hunting.sheet.attribute", atributo=w.attribute) if w.attribute else "",
        )
    else:
        weapon = texts.get("hunting.sheet.weapon_none")

    if sheet.armor:
        a = sheet.armor
        resist_parts = []
        if a.resists:
            resist_parts.append(texts.get("hunting.sheet.resists", lista=join_list(texts, a.resists)))
        if a.weak:
            resist_parts.append(texts.get("hunting.sheet.weak", lista=join_list(texts, a.weak)))
        armor = texts.get(
            "hunting.sheet.armor",
            armadura=a.name,
            detalhe=detail_text(texts, None, a.tier, a.rank, a.starter),
            vida=a.hp,
            defesa=a.defense,
            resistencias=" ".join(resist_parts) or texts.get("hunting.sheet.no_resists"),
        )
    else:
        armor = texts.get("hunting.sheet.armor_none")

    footer = "\n".join(
        [
            texts.get("hunting.sheet.stats", vida=sheet.max_hp, reducao=sheet.defense_percent),
            texts.get(
                "hunting.sheet.counts",
                equipamentos=sheet.equipment_count,
                materiais=sheet.material_count,
            ),
        ]
    )
    return [header, f"{weapon}\n\n{armor}", footer]


# --- inventário ------------------------------------------------------------------------------


def page_count(total: int) -> int:
    return max(1, -(-total // PAGE_SIZE))


def equipment_lines(texts: Texts, lines: Sequence[EquipmentLine]) -> list[str]:
    out = []
    for line in lines:
        key = "line_equipped" if line.equipped else "line_equipment"
        out.append(
            texts.get(
                f"hunting.inventory.{key}",
                id=line.equipment.id,
                nome=line.name,
                detalhe=equipment_detail(texts, line),
            )
        )
    return out


def stock_lines(texts: Texts, lines: Sequence[StockLine], *, materials: bool) -> list[str]:
    if materials:
        return [
            texts.get(
                "hunting.inventory.line_material",
                nome=line.name,
                quantidade=line.quantity,
                monstro=line.monster,
                rank=rank_text(texts, line.game_rank),
                nivel=line.level,
            )
            for line in lines
        ]
    return [
        texts.get("hunting.inventory.line_item", nome=line.name, quantidade=line.quantity)
        for line in lines
    ]


def bag_line(texts: Texts, line: BagLine) -> str:
    key = "line_short" if line.in_stock < line.wanted else "line"
    return texts.get(
        f"hunting.bag.{key}",
        nome=line.name,
        quantidade=line.wanted,
        limite=line.limit,
        estoque=line.in_stock,
    )


def bag_fields(line: BagLine) -> dict[str, object]:
    return {"nome": line.name, "quantidade": line.wanted, "limite": line.limit, "estoque": line.in_stock}


# --- sugestões (autocomplete) ----------------------------------------------------------------


def stock_choice_label(texts: Texts, choice: StockChoice) -> str:
    if choice.is_item:
        return texts.get(
            "hunting.test.choice_item", nome=choice.name, monstro="", rank="", nivel="", tipo="", tier=""
        )
    return texts.get(
        "hunting.test.choice_material",
        nome=choice.name,
        monstro=choice.monster,
        rank=rank_text(texts, choice.game_rank),
        nivel=choice.level,
        tipo="",
        tier="",
    )


def equipment_choice_label(texts: Texts, name: str, type_short: str | None, tier: int) -> str:
    key = "choice_weapon" if type_short is not None else "choice_armor"
    return texts.get(
        f"hunting.test.{key}",
        nome=name,
        tipo=type_short or "",
        tier=tier_text(texts, tier),
        monstro="",
        rank="",
        nivel="",
    )
