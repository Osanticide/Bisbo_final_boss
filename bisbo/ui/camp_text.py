"""Textos montados do /camp (sem Discord, para poder testar). Os modelos ficam em camp.toml."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from bisbo.economy.models import Balance
from bisbo.economy.money import format_money
from bisbo.hunting import rules
from bisbo.hunting.camp import (
    BotShopLine,
    ForgeMonster,
    ForgePlan,
    MaterialNeed,
    SellLine,
    ShopLine,
    TradeResult,
)
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import EmojiSet
from bisbo.hunting.market import (
    ListingResult,
    MarketGroup,
    MarketPurchase,
    MarketSale,
    MyListing,
    ReturnedListing,
)
from bisbo.hunting.models import HunterSheet
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui.icons import NO_ICONS

LABEL_LIMIT = 100
BLANK = "\u2800"  # espaço em branco que o Discord não apaga dos rótulos


def cp(value: Decimal | int) -> str:
    """Valor em CP sem os centavos quando é redondo: 850 -> "850 CP", 12,5 -> "12,50 CP"."""

    text = format_money(value)
    return text.replace(",00 CP", " CP")


def padded(labels: Sequence[str]) -> list[str]:
    """Rótulos com espaços invisíveis dos dois lados até o tamanho do maior.

    O Discord dá a cada botão a largura do rótulo; assim a grade fica quase igual.
    """

    width = max((len(label) for label in labels), default=0)
    out = []
    for label in labels:
        extra = width - len(label)
        left = extra // 2
        out.append(BLANK * left + label + BLANK * (extra - left))
    return out


def balance_line(texts: Texts, icons: EmojiSet, balance: Balance) -> str:
    return texts.get(
        "camp.menu.balance",
        moeda=ht.icon_prefix(icons.icon("cp_coin")),
        carteira=cp(balance.wallet),
        banco=cp(balance.bank),
    )


def menu_header(texts: Texts, sheet: HunterSheet) -> str:
    regions = texts.get("hunting.sheet.region_separator").join(
        texts.get("hunting.sheet.region", regiao=ht.region_text(texts, region), tier=ht.tier_text(texts, tier))
        for region, tier in sorted(sheet.region_tiers.items())
    )
    return "\n".join(
        [texts.get("camp.menu.title"), texts.get("camp.menu.subtitle", nivel=sheet.hunter.level, regioes=regions)]
    )


# --- forja: menus ------------------------------------------------------------------------------


def monster_option(texts: Texts, monster: ForgeMonster) -> tuple[str, str]:
    """(rótulo, descrição) do monstro no menu."""

    ranks = ", ".join(ht.rank_text(texts, rank) for rank in monster.game_ranks)
    return monster.name[:LABEL_LIMIT], texts.get(
        "camp.forge.monster_option", tier=ht.tier_text(texts, monster.tier), ranks=ranks
    )[:LABEL_LIMIT]


def type_name(texts: Texts, catalog: HuntingCatalog, plan: ForgePlan) -> str:
    if plan.kind == "weapon":
        return catalog.weapon_types[plan.type_key].name
    return texts.get("camp.forge.armor_type")


def plan_icon(icons: EmojiSet, plan: ForgePlan) -> str:
    """Emoji da opção: o tipo da arma, ou o monstro na armadura."""

    if plan.kind == "weapon":
        return icons.weapon(plan.type_key)
    return icons.monster(plan.monster_key, "wilds")


def upgrade_names(plan: ForgePlan) -> tuple[str, str]:
    """(antes, depois) do upgrade. A armadura tem o mesmo nome em todo rank: entra o rank."""

    if plan.kind == "weapon":
        return plan.old_name, plan.name
    return f"{plan.name} (rank {plan.rank - 1})", f"rank {plan.rank}"


def entry_option(texts: Texts, catalog: HuntingCatalog, plan: ForgePlan) -> tuple[str, str]:
    """(rótulo, descrição) de um item no menu da forja; a descrição diz quando dá para fazer agora."""

    if plan.upgrade:
        before, after = upgrade_names(plan)
        label = texts.get("camp.forge.option_upgrade", antes=before, depois=after)
    else:
        label = texts.get("camp.forge.option_craft", nome=plan.name, rank=plan.rank)
    description = texts.get(
        "camp.forge.option_description",
        tipo=type_name(texts, catalog, plan),
        custo=cp(plan.cost),
        pronto=texts.get("camp.forge.ready") if plan.can_forge else "",
    )
    return ht._cut(label), ht._cut(description)


# --- forja: cartão -----------------------------------------------------------------------------


def _difference(before: int, after: int) -> str:
    diff = after - before
    if diff == 0:
        return "="
    return f"+{diff}" if diff > 0 else f"−{abs(diff)}"


def _material_icons(icons: EmojiSet, plan: ForgePlan, need: MaterialNeed) -> str:
    marks = icons.monster(plan.monster_key, "wilds") + ic.material_icon(icons, need.level)
    return f"{marks} " if marks else ""


def material_line(texts: Texts, icons: EmojiSet, plan: ForgePlan, need: MaterialNeed) -> str:
    key = "material_ok" if need.ok else "material_missing"
    return texts.get(
        f"camp.forge.{key}",
        marca=ht.icon_prefix(icons.icon(ic.CHECK if need.ok else ic.CROSS)),
        icones=_material_icons(icons, plan, need),
        nome=need.name,
        tem=need.have,
        precisa=need.need,
        faltam=need.missing,
    )


def cost_line(texts: Texts, plan: ForgePlan, icons: EmojiSet = NO_ICONS) -> str:
    if not plan.enough_cp:
        key = "cost_missing"
    elif plan.from_bank == 0:
        key = "cost_wallet"
    elif plan.from_wallet == 0:
        key = "cost_bank"
    else:
        key = "cost_both"
    return texts.get(
        f"camp.forge.{key}", custo=cp(plan.cost), faltam=cp(plan.missing_cp), marca=ht.icon_prefix(icons.icon(ic.CROSS))
    )


def recipe_text(texts: Texts, needs: Sequence[MaterialNeed]) -> str:
    return texts.get("camp.forge.recipe_and").join(
        texts.get("camp.forge.recipe_item", quantidade=n.need, nome=n.name) for n in needs
    )


def stats_lines(texts: Texts, icons: EmojiSet, plan: ForgePlan) -> list[str]:
    if plan.kind == "weapon":
        icon = ht.stat_icon(texts, icons, "power")
        if plan.before:
            power = texts.get(
                "camp.forge.power", icone=icon, antes=plan.before[0], depois=plan.after[0],
                diferenca=_difference(plan.before[0], plan.after[0]),
            )
        else:
            power = texts.get("camp.forge.power_new", icone=icon, depois=plan.after[0])
        attribute = (
            ic.attribute_text(icons, plan.attribute) if plan.attribute else texts.get("camp.forge.no_attribute")
        )
        return [f"{power} · {texts.get('camp.forge.attribute', atributo=attribute)}"]

    before = plan.before or plan.after
    lines = [
        " · ".join(
            texts.get(
                f"camp.forge.{stat}", icone=ht.stat_icon(texts, icons, stat), antes=before[i],
                depois=plan.after[i], diferenca=_difference(before[i], plan.after[i]),
            )
            for i, stat in enumerate(("hp", "defense"))
        )
    ]
    parts = []
    if plan.resists:
        parts.append(texts.get("camp.forge.resists", lista=ht.join_list(texts, [ic.attribute_text(icons, r) for r in plan.resists])))
    if plan.weak:
        parts.append(texts.get("camp.forge.weak", lista=ht.join_list(texts, [ic.attribute_text(icons, w) for w in plan.weak])))
    lines.append(" · ".join(parts) or texts.get("camp.forge.no_resists"))
    return lines


def card(texts: Texts, catalog: HuntingCatalog, plan: ForgePlan, icons: EmojiSet = NO_ICONS) -> str:
    """O cartão do item escolhido: nome, antes e depois, materiais, custo e a nota."""

    kind_name = type_name(texts, catalog, plan)
    icon = ht.icon_prefix(plan_icon(icons, plan))
    if plan.upgrade:
        state = ""
        if plan.equipped:
            state = texts.get("camp.forge.equipped_weapon" if plan.kind == "weapon" else "camp.forge.equipped_armor")
        before, after = upgrade_names(plan)
        title = texts.get(
            "camp.forge.card_upgrade", icone=icon, antes=before, depois=after, tipo=kind_name, estado=state
        )
    else:
        title = texts.get(
            "camp.forge.card_craft", icone=icon, nome=plan.name, tipo=kind_name, rank=plan.rank,
            rank_jogo=ht.rank_text(texts, plan.game_rank),
        )
    lines = [title, *stats_lines(texts, icons, plan)]
    lines += [material_line(texts, icons, plan, need) for need in plan.materials]
    lines.append(cost_line(texts, plan, icons))
    if plan.upgrade:
        lines.append(
            texts.get(
                "camp.forge.upgrade_note", rank=plan.rank, receita=recipe_text(texts, plan.zero_materials),
                custo=cp(plan.zero_cost),
            )
        )
    else:
        lines.append(texts.get("camp.forge.craft_note"))
    return "\n".join(lines)


def action_label(texts: Texts, plan: ForgePlan) -> str:
    key = "button_upgrade" if plan.upgrade else "button_craft"
    return texts.get(f"camp.forge.{key}", custo=cp(plan.cost))


def done_message(texts: Texts, plan: ForgePlan, icons: EmojiSet = NO_ICONS) -> str:
    if plan.upgrade:
        before, after = upgrade_names(plan)
        return texts.get(
            "camp.forge.done_upgrade", icone=ht.icon_prefix(icons.icon(ic.UPGRADE)), antes=before, depois=after
        )
    return texts.get("camp.forge.done_craft", icone=ht.icon_prefix(icons.icon(ic.CHECK)), nome=plan.name, rank=plan.rank)


# --- loja de itens -----------------------------------------------------------------------------


def shop_list(texts: Texts, icons: EmojiSet, lines: Sequence[ShopLine]) -> str:
    return "\n".join(
        texts.get(
            "camp.shop.line", icone=ht.icon_prefix(ic.item_icon(icons, line.key)), nome=line.name,
            preco=cp(line.price), tem=line.have,
        )
        for line in lines
    )


def shop_option(texts: Texts, line: ShopLine) -> tuple[str, str]:
    return (
        ht._cut(texts.get("camp.shop.option", nome=line.name, preco=cp(line.price))),
        ht._cut(texts.get("camp.shop.option_description", tem=line.have, limite=line.bag_limit)),
    )


def shop_summary(texts: Texts, line: ShopLine, quantity: int, balance: Balance, icons: EmojiSet = NO_ICONS) -> str:
    """Total antes de comprar, o aviso de saldo curto e a nota do limite da bolsa."""

    if quantity <= 0:
        lines = [texts.get("camp.shop.pick_quantity")]
    else:
        total = line.price * quantity
        lines = [
            texts.get("camp.shop.summary", quantidade=quantity, nome=line.name, total=cp(total), fica=line.have + quantity)
        ]
        if balance.total < total:
            lines.append(
                texts.get("camp.shop.missing", icone=ht.icon_prefix(icons.icon(ic.CROSS)), faltam=cp(total - balance.total))
            )
    lines.append(texts.get("camp.shop.note", limite=line.bag_limit, nome=line.name))
    return "\n".join(lines)


def shop_done(texts: Texts, result: TradeResult, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.shop.done", icone=ht.icon_prefix(icons.icon(ic.CHECK)), quantidade=result.quantity, nome=result.name, total=cp(result.total), tem=result.have_after
    )


# --- venda ao bot ------------------------------------------------------------------------------


def sell_icon(icons: EmojiSet, line: SellLine) -> str:
    """Emoji da opção: o monstro no material e na armadura, o tipo na arma."""

    if line.kind == "weapon":
        return icons.weapon(line.type_key) or icons.monster(line.monster_key, "wilds")
    return icons.monster(line.monster_key, "wilds")


def sell_option(texts: Texts, catalog: HuntingCatalog, line: SellLine) -> tuple[str, str]:
    if line.kind == "material":
        label = texts.get("camp.sell.option_material", nome=line.name, tem=line.have, rank=0)
        description = texts.get("camp.sell.option_material_description", preco=cp(line.unit_price), nivel=line.level, tipo="")
    else:
        label = texts.get("camp.sell.option_equipment", nome=line.name, tem=line.have, rank=line.rank)
        kind = catalog.weapon_types[line.type_key].name if line.kind == "weapon" else texts.get("camp.forge.armor_type")
        description = texts.get("camp.sell.option_equipment_description", preco=cp(line.unit_price), nivel=0, tipo=kind)
    return ht._cut(label), ht._cut(description)


def sell_summary(texts: Texts, line: SellLine, quantity: int) -> str:
    notes = [texts.get("camp.sell.note")]
    if line.kind != "material":
        notes.append(texts.get("camp.sell.note_equipment"))
    if quantity <= 0:
        return "\n".join([texts.get("camp.sell.pick_quantity"), *notes])
    summary = texts.get("camp.sell.summary", quantidade=quantity, nome=line.name, total=cp(line.unit_price * quantity))
    return "\n".join([summary, *notes])


def sell_done(texts: Texts, result: TradeResult, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.sell.done", icone=ht.icon_prefix(icons.icon(ic.SELL)), quantidade=result.quantity, nome=result.name,
        total=cp(result.total),
    )


# --- Loja do bot -------------------------------------------------------------------------------


def bot_reset_line(texts: Texts, reset: datetime) -> str:
    return texts.get("camp.bot_shop.reset", quando=f"<t:{int(reset.timestamp())}:R>")


def bot_option(texts: Texts, catalog: HuntingCatalog, line: BotShopLine) -> tuple[str, str]:
    price = cp(line.unit_price)
    if line.kind == "material":
        label = texts.get("camp.bot_shop.option_material", nome=line.name, disponivel=line.available, rank=0)
        description = texts.get("camp.bot_shop.option_material_description", preco=price, nivel=line.level, tipo="")
    else:
        label = texts.get("camp.bot_shop.option_equipment", nome=line.name, disponivel=line.available, rank=line.rank)
        kind = catalog.weapon_types[line.type_key].name if line.kind == "weapon" else texts.get("camp.forge.armor_type")
        description = texts.get("camp.bot_shop.option_equipment_description", preco=price, nivel=0, tipo=kind)
    return ht._cut(label), ht._cut(description)


def bot_summary(texts: Texts, line: BotShopLine, quantity: int, balance: Balance, icons: EmojiSet = NO_ICONS) -> str:
    note = texts.get("camp.bot_shop.note")
    if quantity <= 0:
        return "\n".join([texts.get("camp.bot_shop.pick_quantity"), note])
    total = line.unit_price * quantity
    lines = [texts.get("camp.bot_shop.summary", quantidade=quantity, nome=line.name, total=cp(total))]
    if balance.total < total:
        lines.append(
            texts.get("camp.bot_shop.missing", icone=ht.icon_prefix(icons.icon(ic.CROSS)), faltam=cp(total - balance.total))
        )
    lines.append(note)
    return "\n".join(lines)


def bot_done(texts: Texts, result: TradeResult, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.bot_shop.done", icone=ht.icon_prefix(icons.icon(ic.CHECK)), quantidade=result.quantity,
        nome=result.name, total=cp(result.total),
    )


# --- mercado entre caçadores -------------------------------------------------------------------


def market_option(texts: Texts, catalog: HuntingCatalog, group: MarketGroup) -> tuple[str, str]:
    price = cp(group.unit_price)
    if group.kind == "material":
        label = texts.get("camp.market.option_material", nome=group.name, disponivel=group.available, rank=0)
        description = texts.get("camp.market.option_material_description", preco=price, nivel=group.level, tipo="")
    else:
        label = texts.get("camp.market.option_equipment", nome=group.name, disponivel=group.available, rank=group.rank)
        kind = catalog.weapon_types[group.type_key].name if group.kind == "weapon" else texts.get("camp.forge.armor_type")
        description = texts.get("camp.market.option_equipment_description", preco=price, nivel=0, tipo=kind)
    return ht._cut(label), ht._cut(description)


def market_sell_option(texts: Texts, catalog: HuntingCatalog, line: SellLine, price: Decimal) -> tuple[str, str]:
    if line.kind == "material":
        label = texts.get("camp.market.sell_option_material", nome=line.name, tem=line.have, rank=0)
        description = texts.get(
            "camp.market.sell_option_material_description", preco=cp(price), nivel=line.level, tipo=""
        )
    else:
        label = texts.get("camp.market.sell_option_equipment", nome=line.name, tem=line.have, rank=line.rank)
        kind = catalog.weapon_types[line.type_key].name if line.kind == "weapon" else texts.get("camp.forge.armor_type")
        description = texts.get("camp.market.sell_option_equipment_description", preco=cp(price), nivel=0, tipo=kind)
    return ht._cut(label), ht._cut(description)


def sellers_line(texts: Texts, group: MarketGroup, name_of) -> str:
    """"À venda por: Ana (5), Beto (4)" (do anúncio mais antigo ao mais novo)."""

    names = [
        texts.get("camp.market.seller", nome=name_of(seller) or texts.get("camp.market.unknown_seller"), quantidade=qty)
        for seller, qty in group.sellers
    ]
    return texts.get("camp.market.sellers", lista=ht.join_list(texts, names))


def market_buy_summary(
    texts: Texts, group: MarketGroup, quantity: int, balance: Balance, icons: EmojiSet = NO_ICONS
) -> str:
    note = texts.get("camp.market.buy_note")
    if quantity <= 0:
        return "\n".join([texts.get("camp.market.pick_quantity"), note])
    total = group.unit_price * quantity
    lines = [texts.get("camp.market.buy_summary", quantidade=quantity, nome=group.name, total=cp(total))]
    if balance.total < total:
        lines.append(
            texts.get("camp.market.missing", icone=ht.icon_prefix(icons.icon(ic.CROSS)), faltam=cp(total - balance.total))
        )
    lines.append(note)
    return "\n".join(lines)


def market_sell_summary(texts: Texts, line: SellLine, price: Decimal, quantity: int, maximum: int) -> str:
    note = texts.get("camp.market.sell_note", maximo=maximum)
    if quantity <= 0:
        return "\n".join([texts.get("camp.market.pick_quantity"), note])
    total = price * quantity
    receives = total - rules.market_fee(total)
    summary = texts.get(
        "camp.market.sell_summary", quantidade=quantity, nome=line.name, preco=cp(price), recebe=cp(receives)
    )
    return f"{summary}\n{note}"


def mine_lines(texts: Texts, listings: Sequence[MyListing]) -> str:
    return "\n".join(
        texts.get(
            "camp.market.mine_line",
            nome=listing.name,
            rank=f" · rank {listing.rank}" if listing.kind != "material" else "",
            quantidade=listing.quantity,
            preco=cp(listing.unit_price),
            vence=f"<t:{int(listing.expires_at.timestamp())}:R>",
        )
        for listing in listings
    )


def mine_option(texts: Texts, listing: MyListing) -> tuple[str, str]:
    name = listing.name if listing.kind == "material" else f"{listing.name} (rank {listing.rank})"
    return (
        ht._cut(texts.get("camp.market.mine_option", nome=name, quantidade=listing.quantity)),
        ht._cut(texts.get("camp.market.mine_option_description", preco=cp(listing.unit_price))),
    )


def market_done_buy(texts: Texts, purchase: MarketPurchase, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.market.done_buy", icone=ht.icon_prefix(icons.icon(ic.CHECK)), quantidade=purchase.quantity,
        nome=purchase.name, total=cp(purchase.total),
    )


def market_done_sell(texts: Texts, result: ListingResult, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.market.done_sell", icone=ht.icon_prefix(icons.icon(ic.CHECK)), quantidade=result.quantity,
        nome=result.name, preco=cp(result.unit_price),
    )


def market_done_cancel(texts: Texts, returned: ReturnedListing, icons: EmojiSet = NO_ICONS) -> str:
    return texts.get(
        "camp.market.done_cancel", icone=ht.icon_prefix(icons.icon(ic.CHECK)), quantidade=returned.quantity,
        nome=returned.name,
    )


def dm_sold(texts: Texts, name: str, sale: MarketSale, buyer: str) -> str:
    return texts.get(
        "camp.market_dm.sold", quantidade=sale.quantity, nome=name, comprador=buyer, recebe=cp(sale.received),
        taxa=cp(sale.fee),
    )


def dm_expired(texts: Texts, returned: ReturnedListing) -> str:
    return texts.get("camp.market_dm.expired", quantidade=returned.quantity, nome=returned.name)


# --- histórico de preço ------------------------------------------------------------------------


def price_summary(texts: Texts, name: str, history) -> str:
    if not history.has_trades:
        return texts.get("camp.price.summary_empty", nome=name, hoje=cp(history.today))
    return texts.get(
        "camp.price.summary", nome=name, hoje=cp(history.today), minimo=cp(min(history.prices)),
        maximo=cp(max(history.prices)), negociados=history.traded,
    )


def chart_labels(texts: Texts, history) -> dict[str, str]:
    return {
        "price": texts.get("camp.price.chart_price"),
        "volume": texts.get("camp.price.chart_volume"),
        "today": texts.get("camp.price.chart_today", hoje=cp(history.today)),
        "empty": texts.get("camp.price.chart_empty"),
        "max": texts.get("camp.price.chart_max"),
    }
