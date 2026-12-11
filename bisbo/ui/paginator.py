"""Paginação com botões ◀ ▶ (só quem abriu pode usar).

As páginas são montadas sob demanda: render(página) devolve o embed.
"""

from collections.abc import Awaitable, Callable

import discord

RenderPage = Callable[[int], Awaitable[discord.Embed]]


class Paginator(discord.ui.View):
    def __init__(
        self,
        *,
        owner_id: int,
        total_pages: int,
        render: RenderPage,
        timeout: float = 180,
    ):
        super().__init__(timeout=timeout)
        self._owner_id = owner_id
        self._total_pages = max(1, total_pages)
        self._render = render
        self._page = 0
        self._message: discord.InteractionMessage | None = None
        self._update_buttons()

    async def start(self, interaction: discord.Interaction, *, ephemeral: bool = True) -> None:
        embed = await self._render(0)

        if self._total_pages == 1:
            await interaction.response.send_message(embed=embed, ephemeral=ephemeral)
            self.stop()
            return

        await interaction.response.send_message(embed=embed, view=self, ephemeral=ephemeral)
        self._message = await interaction.original_response()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self._owner_id

    async def on_timeout(self) -> None:
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self._message is not None:
            try:
                await self._message.edit(view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._go(interaction, self._page - 1)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._go(interaction, self._page + 1)

    async def _go(self, interaction: discord.Interaction, page: int) -> None:
        self._page = max(0, min(page, self._total_pages - 1))
        self._update_buttons()
        embed = await self._render(self._page)
        await interaction.response.edit_message(embed=embed, view=self)

    def _update_buttons(self) -> None:
        self.previous.disabled = self._page <= 0
        self.next.disabled = self._page >= self._total_pages - 1
