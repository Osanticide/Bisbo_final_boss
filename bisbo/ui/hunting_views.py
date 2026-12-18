"""Telas do Monster Hunting em Components V2 (discord.py 2.6+).

O container usa a cor de perfil da pessoa, como os embeds do bot. Os erros de
comando continuam em embed (vermelho/laranja), pela regra de exceções do bot.

As telas não falam com o banco: recebem funções do cog para carregar os dados e
para agir (equipar, mudar a bolsa), e só desenham o resultado.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence

import discord

from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import EmojiSet, emoji_image_url
from bisbo.hunting.models import BagLine, HunterSheet
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui.embeds import error_embed
from bisbo.ui import icons as ic
from bisbo.ui.icons import NO_ICONS, item_icon

PANEL_TIMEOUT = 300  # telas com botões (inventário, bolsa, criação): 5 minutos
SHEET_TIMEOUT = 3600  # botões da ficha pública: 1 hora


def _container(color: discord.Color, *items: discord.ui.Item) -> discord.ui.Container:
    return discord.ui.Container(*items, accent_colour=color)


def _emoji(text: str) -> discord.PartialEmoji | None:
    return discord.PartialEmoji.from_str(text) if text else None


def notice_view(texts: Texts, color: discord.Color, text: str) -> discord.ui.LayoutView:
    """Mensagem simples: um container com um texto e o rodapé do módulo."""

    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        _container(
            color,
            discord.ui.TextDisplay(text),
            discord.ui.TextDisplay(texts.get("hunting.common.footer")),
        )
    )
    return view


class OwnedLayout(discord.ui.LayoutView):
    """Tela com botões que só quem abriu pode usar."""

    def __init__(self, texts: Texts, owner_id: int, *, timeout: float | None = PANEL_TIMEOUT):
        super().__init__(timeout=timeout)
        self.texts = texts
        self.owner_id = owner_id
        self.message: discord.Message | discord.InteractionMessage | None = None
        self.expired = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            embed=error_embed(
                self.texts,
                self.texts.get("hunting.errors.not_yours"),
                title=self.texts.get("hunting.errors.title"),
            ),
            ephemeral=True,
        )
        return False

    def _build(self) -> None:  # pragma: no cover - cada tela desenha a sua
        raise NotImplementedError

    async def on_timeout(self) -> None:
        """Desliga os botões quando o tempo acaba (a mensagem fica como estava)."""

        if self.message is None:
            return
        self.expired = True
        self._build()
        try:
            await self.message.edit(view=self)
        except discord.HTTPException:
            pass


# --- ficha -------------------------------------------------------------------------------------

Opener = Callable[[discord.Interaction], Awaitable[None]]


class SheetView(OwnedLayout):
    """A ficha do caçador (pública). Na própria ficha: resumo da bolsa e botões de
    Inventário, Bolsa e Guia da arma (só o dono usa)."""

    def __init__(
        self,
        texts: Texts,
        color: discord.Color,
        sheet: HunterSheet,
        member: discord.abc.User,
        *,
        headline: str | None = None,
        on_inventory: Opener | None = None,
        on_bag: Opener | None = None,
        on_guide: Opener | None = None,
        icons: EmojiSet = NO_ICONS,
        badges: str = "",
    ):
        self.own = any(x is not None for x in (on_inventory, on_bag, on_guide))
        self.badges = badges  # linha das insígnias das Hunter Trials ("" sem nenhuma)
        self.icons = icons
        super().__init__(texts, member.id, timeout=SHEET_TIMEOUT if self.own else None)
        self.color = color
        self.sheet = sheet
        self.member = member
        self.headline = headline
        self.on_inventory = on_inventory
        self.on_bag = on_bag
        self.on_guide = on_guide
        self._build()

    @staticmethod
    def _block(text: str, emoji: str) -> discord.ui.Item:
        """Texto com o ícone do monstro à direita; sem ícone, só o texto."""

        url = emoji_image_url(emoji)
        if url is None:
            return discord.ui.TextDisplay(text)
        return discord.ui.Section(discord.ui.TextDisplay(text), accessory=discord.ui.Thumbnail(url))

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()
        parts = ht.sheet_parts(texts, self.sheet, self.member.display_name, own=self.own, icons=self.icons)
        header = f"{self.headline}\n{parts.header}" if self.headline else parts.header
        if self.badges:
            header = f"{header}\n{self.badges}"

        items: list[discord.ui.Item] = [
            discord.ui.Section(
                discord.ui.TextDisplay(header),
                accessory=discord.ui.Thumbnail(self.member.display_avatar.url),
            ),
            discord.ui.Separator(),
            self._block(parts.weapon, parts.weapon_emoji),
            self._block(parts.armor, parts.armor_emoji),
            discord.ui.TextDisplay(parts.stats),
            discord.ui.Separator(),
            discord.ui.TextDisplay(parts.history),
        ]
        closing = [line for line in (parts.bag, parts.hint) if line]
        if closing:
            items += [discord.ui.Separator(), discord.ui.TextDisplay("\n".join(closing))]

        buttons = []
        for label_key, opener, icon in (
            ("hunting.sheet.button_inventory", self.on_inventory, ic.INVENTORY),
            ("hunting.sheet.button_bag", self.on_bag, ic.BAG),
            ("hunting.sheet.button_guide", self.on_guide, ic.GUIDE),
        ):
            if opener is None or self.expired:
                continue
            button = discord.ui.Button(
                label=texts.get(label_key), style=discord.ButtonStyle.secondary, emoji=_emoji(self.icons.icon(icon))
            )
            button.callback = opener  # type: ignore[method-assign]
            buttons.append(button)
        if buttons:
            items.append(discord.ui.ActionRow(*buttons))

        items.append(discord.ui.TextDisplay(texts.get("hunting.common.footer")))
        self.add_item(_container(self.color, *items))


# --- guia das armas ----------------------------------------------------------------------------


class WeaponGuideView(OwnedLayout):
    """Guia de um tipo de arma: abas por botão e um menu para trocar de arma."""

    def __init__(
        self,
        texts: Texts,
        catalog: HuntingCatalog,
        owner_id: int,
        color: discord.Color,
        type_key: str,
        icons: EmojiSet = NO_ICONS,
    ):
        super().__init__(texts, owner_id)
        self.catalog = catalog
        self.color = color
        self.type_key = type_key
        self.icons = icons
        self.tab = "overview"
        self._build()

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()
        weapon_type = self.catalog.weapon_types[self.type_key]
        header, body = ht.guide_page(texts, weapon_type, self.tab, self.icons)

        tabs = []
        for tab in ht.GUIDE_TABS:
            button = discord.ui.Button(
                label=texts.get(f"hunting.guide.tab_{tab}"),
                style=discord.ButtonStyle.primary if tab == self.tab else discord.ButtonStyle.secondary,
                disabled=self.expired or tab == self.tab,
            )
            button.callback = self._tab_callback(tab)  # type: ignore[method-assign]
            tabs.append(button)

        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(header),
            discord.ui.ActionRow(*tabs),
            discord.ui.Separator(),
            discord.ui.TextDisplay(body),
        ]
        if not self.expired:
            select = discord.ui.Select(
                placeholder=texts.get("hunting.guide.select_placeholder"),
                options=[
                    discord.SelectOption(
                        label=other.name,
                        value=other.key,
                        description=other.name_pt,
                        emoji=_emoji(self.icons.weapon(other.key)),
                        default=other.key == self.type_key,
                    )
                    for other in self.catalog.weapon_types.values()
                ],
            )
            select.callback = self._select_callback(select)  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(select))
        items.append(discord.ui.TextDisplay(texts.get("hunting.guide.footer")))
        self.add_item(_container(self.color, *items))

    def _tab_callback(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.tab = tab
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    def _select_callback(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.type_key = select.values[0]
            self.tab = "overview"
            self._build()
            await interaction.response.edit_message(view=self)

        return callback


# --- sem ficha ---------------------------------------------------------------------------------


class NoHunterView(OwnedLayout):
    """Aviso de "você ainda não é caçador" com o botão que abre a criação da ficha."""

    def __init__(self, texts: Texts, owner_id: int, color: discord.Color, on_create: Opener):
        super().__init__(texts, owner_id)
        self.color = color
        self.on_create = on_create
        self._build()

    def _build(self) -> None:
        self.clear_items()
        items: list[discord.ui.Item] = [discord.ui.TextDisplay(self.texts.get("hunting.errors.no_hunter"))]
        if not self.expired:
            button = discord.ui.Button(
                label=self.texts.get("hunting.errors.no_hunter_button"),
                style=discord.ButtonStyle.success,
            )
            button.callback = self._create  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(button))
        self.add_item(_container(self.color, *items))

    async def _create(self, interaction: discord.Interaction) -> None:
        self.stop()
        await self.on_create(interaction)


# --- /hunter profile create --------------------------------------------------------------------

CreateCallback = Callable[[discord.Interaction, str], Awaitable[None]]


class CreateHunterView(OwnedLayout):
    """Tela de seleção da arma inicial."""

    def __init__(
        self,
        texts: Texts,
        catalog: HuntingCatalog,
        owner_id: int,
        color: discord.Color,
        on_confirm: CreateCallback,
        icons: EmojiSet = NO_ICONS,
    ):
        super().__init__(texts, owner_id)
        self.icons = icons
        self.catalog = catalog
        self.color = color
        self.on_confirm = on_confirm
        self.selected: str | None = None
        self.finished = False
        self._build()

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()

        select = discord.ui.Select(
            placeholder=texts.get("hunting.create.select_placeholder"),
            options=[
                discord.SelectOption(
                    label=weapon_type.name,
                    value=weapon_type.key,
                    description=ht.weapon_option_description(texts, weapon_type),
                    emoji=_emoji(self.icons.weapon(weapon_type.key)),
                    default=weapon_type.key == self.selected,
                )
                for weapon_type in self.catalog.weapon_types.values()
            ],
            disabled=self.expired,
        )
        select.callback = self._on_select  # type: ignore[method-assign]
        self._select = select

        confirm = discord.ui.Button(
            label=texts.get("hunting.create.confirm"),
            style=discord.ButtonStyle.success,
            disabled=self.expired or self.selected is None,
        )
        confirm.callback = self._on_confirm  # type: ignore[method-assign]
        cancel = discord.ui.Button(
            label=texts.get("hunting.create.cancel"),
            style=discord.ButtonStyle.secondary,
            disabled=self.expired,
        )
        cancel.callback = self._on_cancel  # type: ignore[method-assign]

        chosen = (
            ht.chosen_weapon(texts, self.catalog, self.selected, self.icons)
            if self.selected
            else texts.get("hunting.create.choose_first")
        )
        armor = self.catalog.starter_armor().name
        self.add_item(
            _container(
                self.color,
                discord.ui.TextDisplay(
                    texts.get("hunting.create.title")
                    + "\n"
                    + texts.get("hunting.create.description", armadura=armor)
                ),
                discord.ui.Separator(),
                discord.ui.TextDisplay(chosen),
                discord.ui.ActionRow(select),
                discord.ui.ActionRow(confirm, cancel),
            )
        )

    async def _on_select(self, interaction: discord.Interaction) -> None:
        self.selected = self._select.values[0]
        self._build()
        await interaction.response.edit_message(view=self)

    async def _on_confirm(self, interaction: discord.Interaction) -> None:
        if self.selected is None or self.finished:
            return
        self.finished = True
        self.stop()
        await self.on_confirm(interaction, self.selected)

    async def _on_cancel(self, interaction: discord.Interaction) -> None:
        self.finished = True
        self.stop()
        await interaction.response.edit_message(
            view=notice_view(self.texts, self.color, self.texts.get("hunting.create.cancelled"))
        )

    async def on_timeout(self) -> None:
        if self.finished or self.message is None:
            return
        try:
            await self.message.edit(
                view=notice_view(self.texts, self.color, self.texts.get("hunting.create.expired"))
            )
        except discord.HTTPException:
            pass


# --- /hunter inventory -------------------------------------------------------------------------

TABS = ("weapons", "armors", "materials", "items")

InventoryData = tuple[dict[str, list[ht.InventoryEntry]], dict[str, int]]
InventoryLoader = Callable[[], Awaitable[InventoryData]]
EquipAction = Callable[[int], Awaitable[str]]


class InventoryView(OwnedLayout):
    """Inventário em abas (Armas, Armaduras, Materiais, Itens), 10 linhas por página, com o menu
    "Equipar…" nas abas de armas e armaduras."""

    def __init__(
        self,
        texts: Texts,
        owner_id: int,
        color: discord.Color,
        data: InventoryData,
        load: InventoryLoader,
        equip: EquipAction,
        notes: dict[str, str] | None = None,
        icons: EmojiSet = NO_ICONS,
    ):
        super().__init__(texts, owner_id)
        self.icons = icons
        self.color = color
        self.notes = notes or {}  # linha fixa por aba (a legenda da raridade dos materiais)
        self.tabs, self.counts = data
        self.load = load
        self.equip = equip
        self.tab = "weapons"
        self.page = 0
        self.notice = ""
        self._build()

    @property
    def pages(self) -> int:
        return ht.page_count(len(self.tabs[self.tab]))

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()
        self.page = max(0, min(self.page, self.pages - 1))

        entries = self.tabs[self.tab][self.page * ht.PAGE_SIZE : (self.page + 1) * ht.PAGE_SIZE]
        body = "\n".join(entry.text for entry in entries) or texts.get(
            f"hunting.inventory.empty_{self.tab}"
        )

        tab_buttons = []
        for tab in TABS:
            button = discord.ui.Button(
                label=ht.tab_label(texts, tab, self.counts.get(tab, 0)),
                style=discord.ButtonStyle.primary if tab == self.tab else discord.ButtonStyle.secondary,
                disabled=self.expired or tab == self.tab,
            )
            button.callback = self._tab_callback(tab)  # type: ignore[method-assign]
            tab_buttons.append(button)

        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(texts.get("hunting.inventory.title", icone=ht.title_icon(self.icons, ic.INVENTORY)))
        ]
        if self.notice:
            items.append(discord.ui.TextDisplay(self.notice))
        items += [
            discord.ui.ActionRow(*tab_buttons),
            discord.ui.Separator(),
            discord.ui.TextDisplay(body),
        ]
        if self.notes.get(self.tab) and entries:
            items.append(discord.ui.TextDisplay(self.notes[self.tab]))

        options = [entry.option for entry in entries if entry.option is not None]
        if options and not self.expired:
            select = discord.ui.Select(
                placeholder=texts.get("hunting.inventory.equip_placeholder"),
                options=[
                    discord.SelectOption(
                        label=option.label,
                        value=option.value,
                        description=option.description,
                        emoji=_emoji(option.emoji),
                    )
                    for option in options
                ],
            )
            select.callback = self._equip_callback(select)  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(select))

        items.append(
            discord.ui.TextDisplay(texts.get("hunting.inventory.page", pagina=self.page + 1, paginas=self.pages))
        )
        if self.pages > 1:
            previous = discord.ui.Button(
                label="◀", style=discord.ButtonStyle.secondary, disabled=self.expired or self.page <= 0
            )
            previous.callback = self._page_callback(-1)  # type: ignore[method-assign]
            following = discord.ui.Button(
                label="▶",
                style=discord.ButtonStyle.secondary,
                disabled=self.expired or self.page >= self.pages - 1,
            )
            following.callback = self._page_callback(1)  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(previous, following))

        self.add_item(_container(self.color, *items))

    def _tab_callback(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.tab = tab
            self.page = 0
            self.notice = ""
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    def _page_callback(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.page += step
            self.notice = ""
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    def _equip_callback(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.notice = await self.equip(int(select.values[0]))
            self.tabs, self.counts = await self.load()
            self._build()
            await interaction.response.edit_message(view=self)

        return callback


# --- /hunter bag -------------------------------------------------------------------------------

BagLoader = Callable[[], Awaitable[list[BagLine]]]
BagSetter = Callable[[str, int], Awaitable[str]]  # devolve um erro, ou "" se deu certo


class BagView(OwnedLayout):
    """Painel da bolsa: o que está nela, um menu para escolher o item e botões −1, +1, Máximo, Tirar."""

    def __init__(
        self,
        texts: Texts,
        owner_id: int,
        color: discord.Color,
        lines: list[BagLine],
        load: BagLoader,
        set_quantity: BagSetter,
        icons: EmojiSet = NO_ICONS,
    ):
        super().__init__(texts, owner_id)
        self.color = color
        self.icons = icons
        self.lines = lines
        self.load = load
        self.set_quantity = set_quantity
        self.selected: str | None = None
        self.notice = ""
        self._build()

    def _line(self, key: str | None) -> BagLine | None:
        return next((line for line in self.lines if line.key == key), None)

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()

        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(
                f"{texts.get('hunting.bag.title', icone=ht.title_icon(self.icons, ic.BAG))}\n"
                f"{texts.get('hunting.bag.description')}"
            ),
            discord.ui.Separator(),
            discord.ui.TextDisplay(ht.bag_body(texts, self.lines, self.icons)),
        ]
        if self.notice:
            items.append(discord.ui.TextDisplay(self.notice))

        if not self.expired and self.lines:
            select = discord.ui.Select(
                placeholder=texts.get("hunting.bag.select_placeholder"),
                options=[
                    discord.SelectOption(
                        label=line.name[:100],
                        value=line.key,
                        description=texts.get("hunting.bag.option_description", **ht.bag_fields(line))[:100],
                        emoji=_emoji(item_icon(self.icons, line.key)),
                        default=line.key == self.selected,
                    )
                    for line in self.lines[:25]
                ],
            )
            select.callback = self._select_callback(select)  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(select))

            current = self._line(self.selected)
            if current is not None:
                items.append(
                    discord.ui.TextDisplay(texts.get("hunting.bag.selected", **ht.bag_fields(current)))
                )
                buttons = []
                for label_key, target, disabled in (
                    ("hunting.bag.button_minus", current.wanted - 1, current.wanted <= 0),
                    ("hunting.bag.button_plus", current.wanted + 1, current.wanted >= current.limit),
                    ("hunting.bag.button_max", current.limit, current.wanted >= current.limit),
                    ("hunting.bag.button_clear", 0, current.wanted <= 0),
                ):
                    button = discord.ui.Button(
                        label=texts.get(label_key),
                        style=discord.ButtonStyle.secondary,
                        disabled=disabled,
                    )
                    button.callback = self._set_callback(current.key, target)  # type: ignore[method-assign]
                    buttons.append(button)
                items.append(discord.ui.ActionRow(*buttons))

        items.append(discord.ui.TextDisplay(texts.get("hunting.common.footer")))
        self.add_item(_container(self.color, *items))

    def _select_callback(self, select: discord.ui.Select):
        async def callback(interaction: discord.Interaction) -> None:
            self.selected = select.values[0]
            self.notice = ""
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    def _set_callback(self, key: str, quantity: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.notice = await self.set_quantity(key, quantity)
            self.lines = await self.load()
            self._build()
            await interaction.response.edit_message(view=self)

        return callback


def lines_view(
    texts: Texts, color: discord.Color, title: str, lines: Sequence[str], *, intro: str = ""
) -> discord.ui.LayoutView:
    """Lista simples num container (sem botões)."""

    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        _container(
            color,
            discord.ui.TextDisplay(title + (f"\n{intro}" if intro else "")),
            discord.ui.Separator(),
            discord.ui.TextDisplay("\n".join(lines)),
            discord.ui.TextDisplay(texts.get("hunting.common.footer")),
        )
    )
    return view
