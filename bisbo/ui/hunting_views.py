"""Telas do Monster Hunting em Components V2 (discord.py 2.6+).

O container usa a cor de perfil da pessoa, como os embeds do bot. Os erros
continuam em embed (vermelho/laranja), pela regra de exceções do bot.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence

import discord

from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.models import HunterSheet
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui.embeds import error_embed

VIEW_TIMEOUT = 180


def _container(color: discord.Color, *items: discord.ui.Item) -> discord.ui.Container:
    return discord.ui.Container(*items, accent_colour=color)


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


def lines_view(
    texts: Texts, color: discord.Color, title: str, lines: Sequence[str], *, intro: str = ""
) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    items: list[discord.ui.Item] = [discord.ui.TextDisplay(title + (f"\n{intro}" if intro else ""))]
    items.append(discord.ui.Separator())
    items.append(discord.ui.TextDisplay("\n".join(lines)))
    items.append(discord.ui.TextDisplay(texts.get("hunting.common.footer")))
    view.add_item(_container(color, *items))
    return view


def sheet_view(
    texts: Texts,
    color: discord.Color,
    sheet: HunterSheet,
    member: discord.abc.User,
    *,
    headline: str | None = None,
) -> discord.ui.LayoutView:
    """A ficha do caçador (pública)."""

    header, gear, footer = ht.sheet_blocks(texts, sheet, member.display_name)
    if headline:
        header = f"{headline}\n{header}"

    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        _container(
            color,
            discord.ui.Section(
                discord.ui.TextDisplay(header),
                accessory=discord.ui.Thumbnail(member.display_avatar.url),
            ),
            discord.ui.Separator(),
            discord.ui.TextDisplay(gear),
            discord.ui.Separator(),
            discord.ui.TextDisplay(f"{footer}\n{texts.get('hunting.common.footer')}"),
        )
    )
    return view


class OwnedLayout(discord.ui.LayoutView):
    """Tela com botões que só quem abriu pode usar."""

    def __init__(self, texts: Texts, owner_id: int, *, timeout: float | None = VIEW_TIMEOUT):
        super().__init__(timeout=timeout)
        self.texts = texts
        self.owner_id = owner_id
        self.message: discord.InteractionMessage | None = None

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


# --- /hunter profile create ------------------------------------------------------------------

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
    ):
        super().__init__(texts, owner_id)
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
                    default=weapon_type.key == self.selected,
                )
                for weapon_type in self.catalog.weapon_types.values()
            ],
        )
        select.callback = self._on_select  # type: ignore[method-assign]

        confirm = discord.ui.Button(
            label=texts.get("hunting.create.confirm"),
            style=discord.ButtonStyle.success,
            disabled=self.selected is None,
        )
        confirm.callback = self._on_confirm  # type: ignore[method-assign]
        cancel = discord.ui.Button(
            label=texts.get("hunting.create.cancel"), style=discord.ButtonStyle.secondary
        )
        cancel.callback = self._on_cancel  # type: ignore[method-assign]
        self._select = select

        chosen = (
            ht.chosen_weapon(texts, self.catalog, self.selected)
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


# --- /hunter inventory -----------------------------------------------------------------------

TABS = ("equipment", "materials", "items")


class InventoryView(OwnedLayout):
    """Inventário em abas (equipamentos, materiais, itens), 10 linhas por página."""

    def __init__(
        self,
        texts: Texts,
        owner_id: int,
        color: discord.Color,
        tabs: dict[str, list[str]],
    ):
        super().__init__(texts, owner_id)
        self.color = color
        self.tabs = tabs
        self.tab = "equipment"
        self.page = 0
        self.expired = False
        self._build()

    @property
    def pages(self) -> int:
        return ht.page_count(len(self.tabs[self.tab]))

    def _build(self) -> None:
        texts = self.texts
        self.clear_items()

        lines = self.tabs[self.tab]
        start = self.page * ht.PAGE_SIZE
        body = "\n".join(lines[start : start + ht.PAGE_SIZE]) or texts.get(
            f"hunting.inventory.empty_{self.tab}"
        )

        tab_buttons = []
        for tab in TABS:
            button = discord.ui.Button(
                label=texts.get(f"hunting.inventory.tab_{tab}"),
                style=discord.ButtonStyle.primary if tab == self.tab else discord.ButtonStyle.secondary,
                disabled=self.expired or tab == self.tab,
            )
            button.callback = self._tab_callback(tab)  # type: ignore[method-assign]
            tab_buttons.append(button)

        previous = discord.ui.Button(
            emoji="◀️", style=discord.ButtonStyle.secondary, disabled=self.expired or self.page <= 0
        )
        previous.callback = self._page_callback(-1)  # type: ignore[method-assign]
        following = discord.ui.Button(
            emoji="▶️",
            style=discord.ButtonStyle.secondary,
            disabled=self.expired or self.page >= self.pages - 1,
        )
        following.callback = self._page_callback(1)  # type: ignore[method-assign]

        footer = [texts.get("hunting.inventory.page", pagina=self.page + 1, paginas=self.pages)]
        if self.tab == "equipment":
            footer.append(texts.get("hunting.inventory.hint"))

        self.add_item(
            _container(
                self.color,
                discord.ui.TextDisplay(texts.get("hunting.inventory.title")),
                discord.ui.ActionRow(*tab_buttons),
                discord.ui.Separator(),
                discord.ui.TextDisplay(body),
                discord.ui.TextDisplay("\n".join(footer)),
                discord.ui.ActionRow(previous, following),
            )
        )

    def _tab_callback(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.tab = tab
            self.page = 0
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    def _page_callback(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.page = max(0, min(self.page + step, self.pages - 1))
            self._build()
            await interaction.response.edit_message(view=self)

        return callback

    async def on_timeout(self) -> None:
        if self.message is None:
            return
        self.expired = True
        self._build()
        try:
            await self.message.edit(view=self)
        except discord.HTTPException:
            pass
