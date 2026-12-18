"""Telas do /camp (Components V2): o menu com a imagem do acampamento, a forja, a loja de
itens, a venda ao bot, a Loja do bot e o mercado entre caçadores.

Uma mensagem só (só quem usou vê): os botões trocam a tela no lugar. A imagem aparece
só no menu; ao entrar na forja ela sai da mensagem, e volta com o Voltar.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

import discord

from bisbo.economy.models import Balance
from bisbo.hunting.camp import (
    MAX_QUANTITY,
    BotShopLine,
    CampService,
    ForgeMonster,
    ForgePlan,
    SellLine,
    ShopLine,
)
from bisbo.hunting.emojis import ASSETS_DIR, EmojiSet, icon_path
from bisbo.hunting.market import MarketGroup, MarketService, MyListing
from bisbo.hunting.prices import PriceService
from bisbo.hunting.service import HuntingError, HuntingService
from bisbo.texts import Texts
from bisbo.ui import camp_text as ct
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui.hunting_views import OwnedLayout, _container, _emoji
from bisbo.ui.icons import item_icon

BANNER_PATH = ASSETS_DIR / "camp" / "banner.jpg"
BANNER_NAME = "camp.jpg"
CAMP_TIMEOUT = 600  # 10 minutos sem mexer, a tela desliga
OPTIONS_PER_PAGE = 25  # máximo de opções num menu do Discord


def banner_file(path: Path = BANNER_PATH) -> discord.File | None:
    return discord.File(path, filename=BANNER_NAME) if path.exists() else None


def error_text(texts: Texts, error: HuntingError) -> str:
    """Erro da forja (camp.toml) ou do Monster Hunting (hunting.toml)."""

    fields = {"nome": "", "limite": "", "faltam": "", "preco": "", "maximo": "", "tem": ""}
    for key, value in error.fields.items():
        fields[key] = ct.cp(value) if key in ("preco", "faltam") and error.key == "forge_no_cp" else value
    try:
        return texts.get(f"camp.errors.{error.key}", **fields)
    except KeyError:
        return texts.get(f"hunting.errors.{error.key}", **fields)


class CampView(OwnedLayout):
    """O acampamento: menu ("menu"), forja ("forge"), loja de itens ("shop"), venda ("sell") e
    Loja do bot ("bot_shop")."""

    def __init__(
        self,
        texts: Texts,
        owner_id: int,
        color: discord.Color,
        camp: CampService,
        hunting: HuntingService,
        icons: EmojiSet,
        *,
        header: str,
        balance: Balance,
        has_banner: bool,
        market: MarketService | None = None,
        name_of: Callable[[int], str | None] = lambda _user_id: None,
        notify: Callable[[int, str], Awaitable[None]] | None = None,
        prices: PriceService | None = None,
        announce: Callable[[str], Awaitable[None]] | None = None,
    ):
        super().__init__(texts, owner_id, timeout=CAMP_TIMEOUT)
        self.color = color
        self.camp = camp
        self.hunting = hunting
        self.icons = icons
        self.header = header
        self.balance = balance
        self.has_banner = has_banner
        self.market = market
        self.name_of = name_of  # nome do caçador no servidor (para "À venda por")
        self.notify = notify  # mensagem direta ao vendedor
        self.prices = prices  # histórico de preço (gráfico)
        self.announce = announce  # aviso no canal de caçada (equipamento rank 3 forjado)
        # mercado
        self.market_mode = "buy"
        self.market_tab = "materials"
        self.market_groups: list[MarketGroup] = []
        self.market_listable: list[SellLine] = []
        self.market_mine: list[MyListing] = []
        self.market_key: str | None = None
        self.market_page = 0
        self.screen = "menu"
        self.notice = ""
        # forja
        self.monsters: list[ForgeMonster] = []
        self.monster_page = 0
        self.monster: str | None = None
        self.game_rank = "baixo"
        self.kind = "weapon"
        self.entries: list[ForgePlan] = []
        self.plan: ForgePlan | None = None
        # loja e venda
        self.quantity = 0
        self.shop: list[ShopLine] = []
        self.shop_key: str | None = None
        self.sell_tab = "materials"
        self.sell_lines: list[SellLine] = []
        self.sell_key: str | None = None
        self.sell_page = 0
        # Loja do bot
        self.bot_tab = "materials"
        self.bot_lines: list[BotShopLine] = []
        self.bot_key: str | None = None
        self.bot_page = 0
        self._build()

    # --- desenho ---------------------------------------------------------------------------------

    def _button(self, label: str, callback, *, style=discord.ButtonStyle.secondary, disabled=False, emoji=""):
        button = discord.ui.Button(label=label, style=style, disabled=disabled or self.expired, emoji=_emoji(emoji))
        button.callback = callback  # type: ignore[method-assign]
        return button

    def _build(self) -> None:
        self.clear_items()
        screens = {
            "menu": self._menu_items,
            "forge": self._forge_items,
            "shop": self._shop_items,
            "sell": self._sell_items,
            "bot_shop": self._bot_items,
            "market": self._market_items,
        }
        items = screens[self.screen]()
        if self.expired:
            items.append(discord.ui.TextDisplay(self.texts.get("camp.menu.expired")))
        self.add_item(_container(self.color, *items))

    def _menu_items(self) -> list[discord.ui.Item]:
        t = self.texts.get
        items: list[discord.ui.Item] = [discord.ui.TextDisplay(self.header)]
        if self.has_banner:
            items.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{BANNER_NAME}")))
        items.append(discord.ui.TextDisplay(f"{ct.balance_line(self.texts, self.icons, self.balance)}\n{t('camp.menu.prompt')}"))

        labels = ct.padded(
            [
                t("camp.menu.button_forge"),
                t("camp.menu.button_shop"),
                t("camp.menu.button_sell"),
                t("camp.menu.button_bot_shop"),
                t("camp.menu.button_market"),
                t("camp.menu.button_palicos"),
            ]
        )
        icon = self.icons.icon
        buttons = [
            self._button(labels[0], self._open_forge, style=discord.ButtonStyle.primary, emoji=icon(ic.FORGE)),
            self._button(labels[1], self._open_shop, emoji=icon(ic.SHOP)),
            self._button(labels[2], self._open_sell, emoji=icon(ic.SELL)),
            self._button(labels[3], self._open_bot_shop, emoji=icon(ic.BOT_SHOP)),
        ]
        buttons.append(
            self._button(labels[4], self._open_market, emoji=icon(ic.MARKET), disabled=self.market is None)
        )
        buttons.append(self._button(labels[5], self._noop, disabled=True))
        for i in range(0, 6, 2):
            items.append(discord.ui.ActionRow(*buttons[i : i + 2]))
        return items

    def _forge_items(self) -> list[discord.ui.Item]:
        t = self.texts.get
        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(
                f"{t('camp.forge.title', icone=ht.title_icon(self.icons, ic.FORGE))}\n"
                f"{ct.balance_line(self.texts, self.icons, self.balance)}"
            )
        ]
        if self.notice:
            items.append(discord.ui.TextDisplay(self.notice))
        back = self._button(t("camp.menu.button_back"), self._back)

        if not self.monsters:
            items += [discord.ui.TextDisplay(t("camp.forge.none")), discord.ui.ActionRow(back)]
            return items

        pages = max(1, -(-len(self.monsters) // OPTIONS_PER_PAGE))
        self.monster_page = max(0, min(self.monster_page, pages - 1))
        shown = self.monsters[self.monster_page * OPTIONS_PER_PAGE : (self.monster_page + 1) * OPTIONS_PER_PAGE]
        options = []
        for monster in shown:
            label, description = ct.monster_option(self.texts, monster)
            options.append(
                discord.SelectOption(
                    label=label, value=monster.key, description=description, emoji=_emoji(monster.emoji),
                    default=monster.key == self.monster,
                )
            )
        select = discord.ui.Select(placeholder=t("camp.forge.monster_placeholder"), options=options, disabled=self.expired)
        select.callback = self._select_monster(select)  # type: ignore[method-assign]
        items.append(discord.ui.ActionRow(select))
        if pages > 1:
            items.append(discord.ui.TextDisplay(t("camp.forge.page", pagina=self.monster_page + 1, paginas=pages)))
            items.append(
                discord.ui.ActionRow(
                    self._button("◀", self._page(-1), disabled=self.monster_page <= 0),
                    self._button("▶", self._page(1), disabled=self.monster_page >= pages - 1),
                )
            )

        current = next((m for m in self.monsters if m.key == self.monster), None)
        if current is None:
            items += [discord.ui.TextDisplay(t("camp.forge.pick_monster")), discord.ui.ActionRow(back)]
            return items

        row = [
            self._button(
                t("camp.forge.weapons" if kind == "weapon" else "camp.forge.armor"),
                self._set_kind(kind),
                style=discord.ButtonStyle.primary if kind == self.kind else discord.ButtonStyle.secondary,
            )
            for kind in ("weapon", "armor")
        ]
        if len(current.game_ranks) > 1:
            row += [
                self._button(
                    self.texts.get(f"hunting.common.rank_{rank}"),
                    self._set_rank(rank),
                    style=discord.ButtonStyle.primary if rank == self.game_rank else discord.ButtonStyle.secondary,
                )
                for rank in current.game_ranks
            ]
        items.append(discord.ui.ActionRow(*row))

        if not self.entries:
            items += [discord.ui.TextDisplay(t("camp.forge.none_kind")), discord.ui.ActionRow(back)]
            return items

        options = []
        for plan in self.entries[:OPTIONS_PER_PAGE]:
            label, description = ct.entry_option(self.texts, self.camp.catalog, plan)
            options.append(
                discord.SelectOption(
                    label=label, value=plan.line_key, description=description,
                    emoji=_emoji(ct.plan_icon(self.icons, plan)),
                    default=self.plan is not None and plan.line_key == self.plan.line_key,
                )
            )
        select = discord.ui.Select(placeholder=t("camp.forge.item_placeholder"), options=options, disabled=self.expired)
        select.callback = self._select_item(select)  # type: ignore[method-assign]
        items += [discord.ui.ActionRow(select), discord.ui.Separator()]

        if self.plan is None:
            items += [discord.ui.TextDisplay(t("camp.forge.pick_item")), discord.ui.ActionRow(back)]
            return items

        plan = self.plan
        items.append(discord.ui.TextDisplay(ct.card(self.texts, self.camp.catalog, plan, self.icons)))
        modes = [
            self._button(
                t("camp.forge.mode_upgrade") if mode == "upgrade" else t("camp.forge.mode_rank", rank=mode),
                self._set_mode(mode),
                style=discord.ButtonStyle.primary if mode == plan.mode else discord.ButtonStyle.secondary,
                disabled=mode == plan.mode,
            )
            for mode in plan.modes
        ]
        items.append(discord.ui.ActionRow(*modes))
        action = self._button(
            ct.action_label(self.texts, plan), self._forge, style=discord.ButtonStyle.success, disabled=not plan.can_forge
        )
        items.append(discord.ui.ActionRow(action, back))
        return items

    def _head(self, title_key: str, icon: str) -> list[discord.ui.Item]:
        title = self.texts.get(title_key, icone=ht.title_icon(self.icons, icon))
        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(f"{title}\n{ct.balance_line(self.texts, self.icons, self.balance)}")
        ]
        if self.notice:
            items.append(discord.ui.TextDisplay(self.notice))
        return items

    def _quantity_row(self, limit: int, *, with_all: bool) -> discord.ui.ActionRow:
        t = self.texts.get
        buttons = [
            self._button(t(f"camp.quantity.plus_{n}"), self._add_quantity(n, limit), disabled=self.quantity >= limit)
            for n in (1, 5, 10)
        ]
        if with_all:
            buttons.append(self._button(t("camp.quantity.all"), self._set_quantity(limit), disabled=self.quantity >= limit))
        buttons.append(self._button(t("camp.quantity.clear"), self._set_quantity(0), disabled=self.quantity <= 0))
        return discord.ui.ActionRow(*buttons)

    def _shop_items(self) -> list[discord.ui.Item]:
        t = self.texts.get
        items = self._head("camp.shop.title", ic.SHOP)
        back = self._button(t("camp.menu.button_back"), self._back)
        items += [discord.ui.TextDisplay(ct.shop_list(self.texts, self.icons, self.shop)), discord.ui.Separator()]
        options = []
        for line in self.shop[:OPTIONS_PER_PAGE]:
            label, description = ct.shop_option(self.texts, line)
            options.append(
                discord.SelectOption(
                    label=label, value=line.key, description=description,
                    emoji=_emoji(item_icon(self.icons, line.key)), default=line.key == self.shop_key,
                )
            )
        select = discord.ui.Select(placeholder=t("camp.shop.placeholder"), options=options, disabled=self.expired)
        select.callback = self._select_shop(select)  # type: ignore[method-assign]
        items.append(discord.ui.ActionRow(select))

        line = next((line for line in self.shop if line.key == self.shop_key), None)
        if line is None:
            items += [discord.ui.TextDisplay(t("camp.shop.pick")), discord.ui.ActionRow(back)]
            return items
        total = line.price * self.quantity
        items += [
            self._quantity_row(MAX_QUANTITY, with_all=False),
            discord.ui.TextDisplay(ct.shop_summary(self.texts, line, self.quantity, self.balance, self.icons)),
        ]
        buy = self._button(
            t("camp.shop.button", total=ct.cp(total)), self._buy, style=discord.ButtonStyle.success,
            disabled=self.quantity <= 0 or self.balance.total < total,
        )
        items.append(discord.ui.ActionRow(buy, back))
        return items

    def _sell_items(self) -> list[discord.ui.Item]:
        t = self.texts.get
        items = self._head("camp.sell.title", ic.SELL)
        back = self._button(t("camp.menu.button_back"), self._back)
        items.append(
            discord.ui.ActionRow(
                *[
                    self._button(
                        t(f"camp.sell.{tab}"), self._set_sell_tab(tab),
                        style=discord.ButtonStyle.primary if tab == self.sell_tab else discord.ButtonStyle.secondary,
                    )
                    for tab in ("materials", "equipment")
                ]
            )
        )
        if not self.sell_lines:
            items += [discord.ui.TextDisplay(t(f"camp.sell.empty_{self.sell_tab}")), discord.ui.ActionRow(back)]
            return items

        pages = max(1, -(-len(self.sell_lines) // OPTIONS_PER_PAGE))
        self.sell_page = max(0, min(self.sell_page, pages - 1))
        shown = self.sell_lines[self.sell_page * OPTIONS_PER_PAGE : (self.sell_page + 1) * OPTIONS_PER_PAGE]
        options = []
        for line in shown:
            label, description = ct.sell_option(self.texts, self.camp.catalog, line)
            options.append(
                discord.SelectOption(
                    label=label, value=line.key, description=description,
                    emoji=_emoji(ct.sell_icon(self.icons, line)), default=line.key == self.sell_key,
                )
            )
        select = discord.ui.Select(placeholder=t("camp.sell.placeholder"), options=options, disabled=self.expired)
        select.callback = self._select_sell(select)  # type: ignore[method-assign]
        items.append(discord.ui.ActionRow(select))
        if pages > 1:
            items.append(discord.ui.TextDisplay(t("camp.sell.page", pagina=self.sell_page + 1, paginas=pages)))
            items.append(
                discord.ui.ActionRow(
                    self._button("◀", self._sell_page_step(-1), disabled=self.sell_page <= 0),
                    self._button("▶", self._sell_page_step(1), disabled=self.sell_page >= pages - 1),
                )
            )

        line = next((line for line in self.sell_lines if line.key == self.sell_key), None)
        if line is None:
            items += [discord.ui.TextDisplay(t("camp.sell.pick")), discord.ui.ActionRow(back)]
            return items
        limit = min(line.have, MAX_QUANTITY)
        items += [
            self._quantity_row(limit, with_all=True),
            discord.ui.TextDisplay(ct.sell_summary(self.texts, line, self.quantity)),
        ]
        sell = self._button(
            t("camp.sell.button", total=ct.cp(line.unit_price * self.quantity)), self._sell,
            style=discord.ButtonStyle.success, disabled=self.quantity <= 0,
        )
        items.append(discord.ui.ActionRow(sell, back))
        return items

    def _bot_items(self) -> list[discord.ui.Item]:
        t = self.texts.get
        items = self._head("camp.bot_shop.title", ic.BOT_SHOP)
        items.append(discord.ui.TextDisplay(ct.bot_reset_line(self.texts, self.camp.bot_shop_reset())))
        back = self._button(t("camp.menu.button_back"), self._back)
        items.append(
            discord.ui.ActionRow(
                *[
                    self._button(
                        t(f"camp.bot_shop.{tab}"), self._set_bot_tab(tab),
                        style=discord.ButtonStyle.primary if tab == self.bot_tab else discord.ButtonStyle.secondary,
                    )
                    for tab in ("materials", "equipment")
                ]
            )
        )
        if not self.bot_lines:
            items += [discord.ui.TextDisplay(t("camp.bot_shop.empty")), discord.ui.ActionRow(back)]
            return items

        pages = max(1, -(-len(self.bot_lines) // OPTIONS_PER_PAGE))
        self.bot_page = max(0, min(self.bot_page, pages - 1))
        shown = self.bot_lines[self.bot_page * OPTIONS_PER_PAGE : (self.bot_page + 1) * OPTIONS_PER_PAGE]
        options = []
        for line in shown:
            label, description = ct.bot_option(self.texts, self.camp.catalog, line)
            options.append(
                discord.SelectOption(
                    label=label, value=line.key, description=description,
                    emoji=_emoji(ct.sell_icon(self.icons, line)), default=line.key == self.bot_key,
                )
            )
        select = discord.ui.Select(placeholder=t("camp.bot_shop.placeholder"), options=options, disabled=self.expired)
        select.callback = self._select_bot(select)  # type: ignore[method-assign]
        items.append(discord.ui.ActionRow(select))
        if pages > 1:
            items.append(discord.ui.TextDisplay(t("camp.bot_shop.page", pagina=self.bot_page + 1, paginas=pages)))
            items.append(
                discord.ui.ActionRow(
                    self._button("◀", self._bot_page_step(-1), disabled=self.bot_page <= 0),
                    self._button("▶", self._bot_page_step(1), disabled=self.bot_page >= pages - 1),
                )
            )

        line = next((line for line in self.bot_lines if line.key == self.bot_key), None)
        if line is None:
            items += [discord.ui.TextDisplay(t("camp.bot_shop.pick")), discord.ui.ActionRow(back)]
            return items
        limit = min(line.available, MAX_QUANTITY)
        total = line.unit_price * self.quantity
        items += [
            self._quantity_row(limit, with_all=True),
            discord.ui.TextDisplay(ct.bot_summary(self.texts, line, self.quantity, self.balance, self.icons)),
        ]
        buy = self._button(
            t("camp.bot_shop.button", total=ct.cp(total)), self._bot_buy, style=discord.ButtonStyle.success,
            disabled=self.quantity <= 0 or self.balance.total < total,
        )
        items.append(discord.ui.ActionRow(buy, back))
        return items

    def _market_items(self) -> list[discord.ui.Item]:
        from bisbo.hunting import rules

        t = self.texts.get
        items = self._head("camp.market.title", ic.MARKET)
        items.append(discord.ui.TextDisplay(t("camp.market.intro")))
        back = self._button(t("camp.menu.button_back"), self._back)
        modes = [("buy", t("camp.market.buy")), ("sell", t("camp.market.sell")),
                 ("mine", t("camp.market.mine", quantidade=len(self.market_mine)))]
        items.append(
            discord.ui.ActionRow(
                *[
                    self._button(
                        label, self._set_market_mode(mode),
                        style=discord.ButtonStyle.primary if mode == self.market_mode else discord.ButtonStyle.secondary,
                    )
                    for mode, label in modes
                ]
            )
        )

        if self.market_mode == "mine":
            if not self.market_mine:
                items += [discord.ui.TextDisplay(t("camp.market.empty_mine")), discord.ui.ActionRow(back)]
                return items
            items.append(discord.ui.TextDisplay(ct.mine_lines(self.texts, self.market_mine)))
            options = []
            for listing in self.market_mine[:OPTIONS_PER_PAGE]:
                label, description = ct.mine_option(self.texts, listing)
                options.append(
                    discord.SelectOption(
                        label=label, value=str(listing.id), description=description,
                        emoji=_emoji(ct.sell_icon(self.icons, listing)), default=str(listing.id) == self.market_key,
                    )
                )
            select = discord.ui.Select(placeholder=t("camp.market.mine_placeholder"), options=options, disabled=self.expired)
            select.callback = self._select_market(select)  # type: ignore[method-assign]
            cancel = self._button(
                t("camp.market.button_cancel"), self._market_cancel, style=discord.ButtonStyle.danger,
                disabled=self.market_key is None,
            )
            items += [discord.ui.ActionRow(select), discord.ui.ActionRow(cancel, back)]
            return items

        items.append(
            discord.ui.ActionRow(
                *[
                    self._button(
                        t(f"camp.market.{tab}"), self._set_market_tab(tab),
                        style=discord.ButtonStyle.primary if tab == self.market_tab else discord.ButtonStyle.secondary,
                    )
                    for tab in ("materials", "equipment")
                ]
            )
        )
        buying = self.market_mode == "buy"
        lines = self.market_groups if buying else self.market_listable
        if not lines:
            empty = "camp.market.empty_buy" if buying else f"camp.market.empty_sell_{self.market_tab}"
            items += [discord.ui.TextDisplay(t(empty)), discord.ui.ActionRow(back)]
            return items

        pages = max(1, -(-len(lines) // OPTIONS_PER_PAGE))
        self.market_page = max(0, min(self.market_page, pages - 1))
        shown = lines[self.market_page * OPTIONS_PER_PAGE : (self.market_page + 1) * OPTIONS_PER_PAGE]
        options = []
        for line in shown:
            if buying:
                label, description = ct.market_option(self.texts, self.camp.catalog, line)
            else:
                label, description = ct.market_sell_option(
                    self.texts, self.camp.catalog, line, self.market.listing_price(line)
                )
            options.append(
                discord.SelectOption(
                    label=label, value=line.key, description=description,
                    emoji=_emoji(ct.sell_icon(self.icons, line)), default=line.key == self.market_key,
                )
            )
        placeholder = t("camp.market.buy_placeholder" if buying else "camp.market.sell_placeholder")
        select = discord.ui.Select(placeholder=placeholder, options=options, disabled=self.expired)
        select.callback = self._select_market(select)  # type: ignore[method-assign]
        items.append(discord.ui.ActionRow(select))
        if pages > 1:
            items.append(discord.ui.TextDisplay(t("camp.market.page", pagina=self.market_page + 1, paginas=pages)))
            items.append(
                discord.ui.ActionRow(
                    self._button("◀", self._market_page_step(-1), disabled=self.market_page <= 0),
                    self._button("▶", self._market_page_step(1), disabled=self.market_page >= pages - 1),
                )
            )

        line = next((line for line in lines if line.key == self.market_key), None)
        if line is None:
            items += [discord.ui.TextDisplay(t("camp.market.pick_buy" if buying else "camp.market.pick_sell")),
                      discord.ui.ActionRow(back)]
            return items

        if buying:
            limit = min(line.available, MAX_QUANTITY)
            total = line.unit_price * self.quantity
            items += [
                discord.ui.TextDisplay(ct.sellers_line(self.texts, line, self.name_of)),
                self._quantity_row(limit, with_all=True),
                discord.ui.TextDisplay(ct.market_buy_summary(self.texts, line, self.quantity, self.balance, self.icons)),
            ]
            action = self._button(
                t("camp.market.button_buy", total=ct.cp(total)), self._market_buy, style=discord.ButtonStyle.success,
                disabled=self.quantity <= 0 or self.balance.total < total,
            )
        else:
            limit = min(line.have, MAX_QUANTITY)
            price = self.market.listing_price(line)
            items += [
                self._quantity_row(limit, with_all=True),
                discord.ui.TextDisplay(
                    ct.market_sell_summary(self.texts, line, price, self.quantity, rules.MARKET_MAX_LISTINGS)
                ),
            ]
            action = self._button(
                t("camp.market.button_sell", quantidade=self.quantity), self._market_sell,
                style=discord.ButtonStyle.success, disabled=self.quantity <= 0,
            )
        row = [action, back]
        if self.prices is not None:
            row.insert(1, self._button(t("camp.price.button"), self._price_history(line)))
        items.append(discord.ui.ActionRow(*row))
        return items

    # --- dados -----------------------------------------------------------------------------------

    async def _reload(self, *, mode: str | None = None) -> None:
        """Relê saldo, monstros, itens e o cartão (depois de qualquer escolha ou de forjar)."""

        uid = self.owner_id
        self.balance = await self.camp.balance(uid)
        self.monsters = await self.camp.forge_monsters(uid)
        current = next((m for m in self.monsters if m.key == self.monster), None)
        if current is None:
            self.monster, self.entries, self.plan = None, [], None
            return
        if self.game_rank not in current.game_ranks:
            self.game_rank = current.game_ranks[0]
        self.entries = [e.plan for e in await self.camp.forge_entries(uid, current.key, self.game_rank, self.kind)]
        if self.plan is not None and any(p.line_key == self.plan.line_key for p in self.entries):
            self.plan = await self.camp.forge_plan(uid, self.kind, self.plan.line_key, mode)
        else:
            self.plan = None

    async def _reload_shop(self) -> None:
        self.balance = await self.camp.balance(self.owner_id)
        self.shop = await self.camp.shop_lines(self.owner_id)

    async def _reload_sell(self) -> None:
        self.balance = await self.camp.balance(self.owner_id)
        self.sell_lines = await self.camp.sell_lines(self.owner_id, self.sell_tab)
        line = next((line for line in self.sell_lines if line.key == self.sell_key), None)
        if line is None:
            self.sell_key, self.quantity = None, 0
        else:
            self.quantity = min(self.quantity, line.have, MAX_QUANTITY)

    async def _reload_market(self) -> None:
        if self.market is None:
            return
        uid = self.owner_id
        self.balance = await self.camp.balance(uid)
        self.market_mine = await self.market.my_listings(uid)
        if self.market_mode == "buy":
            self.market_groups = await self.market.groups(uid, self.market_tab)
            lines = self.market_groups
            limit_of = lambda line: line.available
        elif self.market_mode == "sell":
            self.market_listable = await self.market.listable(uid, self.market_tab)
            lines = self.market_listable
            limit_of = lambda line: line.have
        else:
            if self.market_key not in {str(listing.id) for listing in self.market_mine}:
                self.market_key = None
            return
        line = next((line for line in lines if line.key == self.market_key), None)
        if line is None:
            self.market_key, self.quantity = None, 0
        else:
            self.quantity = min(self.quantity, limit_of(line), MAX_QUANTITY)

    async def _reload_bot(self) -> None:
        self.balance = await self.camp.balance(self.owner_id)
        self.bot_lines = await self.camp.bot_shop_lines(self.owner_id, self.bot_tab)
        line = next((line for line in self.bot_lines if line.key == self.bot_key), None)
        if line is None:
            self.bot_key, self.quantity = None, 0
        else:
            self.quantity = min(self.quantity, line.available, MAX_QUANTITY)

    async def _show(self, interaction: discord.Interaction, *, attachments: list[discord.File] | None = None) -> None:
        self._build()
        if attachments is None:
            await interaction.response.edit_message(view=self)
        else:
            await interaction.response.edit_message(view=self, attachments=attachments)

    # --- botões ----------------------------------------------------------------------------------

    async def _noop(self, interaction: discord.Interaction) -> None:  # botões desligados
        await interaction.response.defer()

    async def _open_forge(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice = "forge", ""
        try:
            await self._reload()
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        await self._show(interaction, attachments=[])  # a imagem fica só no menu

    async def _open_shop(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice, self.quantity, self.shop_key = "shop", "", 0, None
        try:
            await self._reload_shop()
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        await self._show(interaction, attachments=[])

    async def _open_sell(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice, self.quantity, self.sell_key, self.sell_page = "sell", "", 0, None, 0
        try:
            await self._reload_sell()
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        await self._show(interaction, attachments=[])

    def _add_quantity(self, step: int, limit: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.quantity = min(limit, self.quantity + step)
            self.notice = ""
            await self._show(interaction)

        return callback

    def _set_quantity(self, value: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.quantity, self.notice = value, ""
            await self._show(interaction)

        return callback

    def _select_shop(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            if select.values[0] != self.shop_key:
                self.shop_key, self.quantity = select.values[0], 0
            self.notice = ""
            await self._show(interaction)

        return callback

    async def _buy(self, interaction: discord.Interaction) -> None:
        if self.shop_key is None or self.quantity <= 0:
            await interaction.response.defer()
            return
        try:
            result = await self.camp.buy_item(self.owner_id, self.shop_key, self.quantity)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice, self.quantity = ct.shop_done(self.texts, result, self.icons), 0
        await self._reload_shop()
        await self._show(interaction)

    def _set_sell_tab(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.sell_tab, self.sell_key, self.quantity, self.sell_page, self.notice = tab, None, 0, 0, ""
            await self._reload_sell()
            await self._show(interaction)

        return callback

    def _sell_page_step(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.sell_page += step
            self.notice = ""
            await self._show(interaction)

        return callback

    def _select_sell(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            if select.values[0] != self.sell_key:
                self.sell_key, self.quantity = select.values[0], 0
            self.notice = ""
            await self._show(interaction)

        return callback

    async def _sell(self, interaction: discord.Interaction) -> None:
        if self.sell_key is None or self.quantity <= 0:
            await interaction.response.defer()
            return
        try:
            result = await self.camp.sell(self.owner_id, self.sell_key, self.quantity)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice, self.quantity = ct.sell_done(self.texts, result, self.icons), 0
        await self._reload_sell()
        await self._show(interaction)

    async def _open_bot_shop(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice, self.quantity, self.bot_key, self.bot_page = "bot_shop", "", 0, None, 0
        try:
            await self._reload_bot()
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        await self._show(interaction, attachments=[])

    def _set_bot_tab(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.bot_tab, self.bot_key, self.quantity, self.bot_page, self.notice = tab, None, 0, 0, ""
            await self._reload_bot()
            await self._show(interaction)

        return callback

    def _bot_page_step(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.bot_page += step
            self.notice = ""
            await self._show(interaction)

        return callback

    def _select_bot(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            if select.values[0] != self.bot_key:
                self.bot_key, self.quantity = select.values[0], 0
            self.notice = ""
            await self._show(interaction)

        return callback

    async def _bot_buy(self, interaction: discord.Interaction) -> None:
        if self.bot_key is None or self.quantity <= 0:
            await interaction.response.defer()
            return
        try:
            result = await self.camp.bot_shop_buy(self.owner_id, self.bot_key, self.quantity)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice, self.quantity = ct.bot_done(self.texts, result, self.icons), 0
        await self._reload_bot()
        await self._show(interaction)

    async def _open_market(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice, self.quantity, self.market_key, self.market_page = "market", "", 0, None, 0
        try:
            await self._reload_market()
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        await self._show(interaction, attachments=[])

    def _set_market_mode(self, mode: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.market_mode, self.market_key, self.quantity, self.market_page, self.notice = mode, None, 0, 0, ""
            await self._reload_market()
            await self._show(interaction)

        return callback

    def _set_market_tab(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.market_tab, self.market_key, self.quantity, self.market_page, self.notice = tab, None, 0, 0, ""
            await self._reload_market()
            await self._show(interaction)

        return callback

    def _market_page_step(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.market_page += step
            self.notice = ""
            await self._show(interaction)

        return callback

    def _select_market(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            if select.values[0] != self.market_key:
                self.market_key, self.quantity = select.values[0], 0
            self.notice = ""
            await self._show(interaction)

        return callback

    async def _market_buy(self, interaction: discord.Interaction) -> None:
        if self.market_key is None or self.quantity <= 0:
            await interaction.response.defer()
            return
        purchase = None
        try:
            purchase = await self.market.buy(self.owner_id, self.market_key, self.quantity)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice, self.quantity = ct.market_done_buy(self.texts, purchase, self.icons), 0
        await self._reload_market()
        await self._show(interaction)
        if purchase is not None and self.notify is not None:
            buyer = getattr(interaction.user, "display_name", "") or self.texts.get("camp.market.unknown_seller")
            for sale in purchase.sales:
                await self.notify(sale.seller_id, ct.dm_sold(self.texts, purchase.name, sale, buyer))

    def _price_history(self, line):
        async def callback(interaction: discord.Interaction) -> None:
            import io

            from bisbo.ui import price_chart

            assert self.prices is not None and self.market is not None
            base = self.market.base_market_price(line.kind, line.item_key, line.rank)
            history = await self.prices.history(line.kind, line.item_key, line.rank, base)
            name = line.name if line.kind == "material" else f"{line.name} (rank {line.rank})"
            png = price_chart.render(
                history, name, ct.chart_labels(self.texts, history), icon_path(line.monster_key, "wilds")
            )
            await interaction.response.send_message(
                ct.price_summary(self.texts, name, history),
                file=discord.File(io.BytesIO(png), filename="preco.png"),
                ephemeral=True,
            )

        return callback

    async def _market_sell(self, interaction: discord.Interaction) -> None:
        if self.market_key is None or self.quantity <= 0:
            await interaction.response.defer()
            return
        try:
            result = await self.market.create_listing(self.owner_id, self.market_key, self.quantity)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice, self.quantity = ct.market_done_sell(self.texts, result, self.icons), 0
        await self._reload_market()
        await self._show(interaction)

    async def _market_cancel(self, interaction: discord.Interaction) -> None:
        if self.market_key is None:
            await interaction.response.defer()
            return
        try:
            returned = await self.market.cancel(self.owner_id, int(self.market_key))
        except (HuntingError, ValueError) as error:
            self.notice = error_text(self.texts, error) if isinstance(error, HuntingError) else ""
        else:
            self.notice = ct.market_done_cancel(self.texts, returned, self.icons)
        self.market_key = None
        await self._reload_market()
        await self._show(interaction)

    async def _back(self, interaction: discord.Interaction) -> None:
        self.screen, self.notice = "menu", ""
        self.balance = await self.camp.balance(self.owner_id)
        file = banner_file() if self.has_banner else None
        await self._show(interaction, attachments=[file] if file else [])

    def _page(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.monster_page += step
            self.notice = ""
            await self._show(interaction)

        return callback

    def _select_monster(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.monster, self.plan, self.notice = select.values[0], None, ""
            self.kind = "weapon"
            await self._reload()
            await self._show(interaction)

        return callback

    def _set_kind(self, kind: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.kind, self.plan, self.notice = kind, None, ""
            await self._reload()
            await self._show(interaction)

        return callback

    def _set_rank(self, rank: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.game_rank, self.plan, self.notice = rank, None, ""
            await self._reload()
            await self._show(interaction)

        return callback

    def _select_item(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.notice = ""
            try:
                self.plan = await self.camp.forge_plan(self.owner_id, self.kind, select.values[0])
            except HuntingError as error:
                self.notice = error_text(self.texts, error)
            await self._show(interaction)

        return callback

    def _set_mode(self, mode: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.notice = ""
            if self.plan is not None:
                self.plan = await self.camp.forge_plan(self.owner_id, self.kind, self.plan.line_key, mode)
            await self._show(interaction)

        return callback

    async def _forge(self, interaction: discord.Interaction) -> None:
        plan = self.plan
        if plan is None:
            await interaction.response.defer()
            return
        result = None
        try:
            result = await self.camp.forge(self.owner_id, plan.kind, plan.line_key, plan.mode)
        except HuntingError as error:
            self.notice = error_text(self.texts, error)
        else:
            self.notice = ct.done_message(self.texts, result.plan, self.icons)
        await self._reload()
        await self._show(interaction)
        if result is not None and result.plan.rank == 3 and self.announce is not None:
            item = result.plan.name if result.plan.kind == "weapon" else f"{result.plan.name} (armadura)"
            await self.announce(
                self.texts.get(
                    "hunt.promotion.announce_rank3",
                    icone=ht.icon_prefix(self.icons.icon(ic.FORGE)), membro=f"<@{self.owner_id}>", item=item,
                )
            )
