"""Tela da luta do Monster Hunting (Components V2).

Uma mensagem só, que se atualiza a cada turno: render do monstro, vida dos dois,
recursos da arma, os 3 últimos turnos e os botões. Atacar e Item trocam os
botões na própria mensagem, no estilo Pokémon. Só o dono da caçada clica.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import discord

from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.engine import choices
from bisbo.hunting.hunts import HuntSession
from bisbo.texts import Texts
from bisbo.ui import hunt_text as tx
from bisbo.ui.embeds import error_embed

RENDER_NAME = "render.png"
ROW = 5

Handler = Callable[[discord.Interaction, str], Awaitable[None]]


def _rows(buttons: list[discord.ui.Button]) -> list[discord.ui.ActionRow]:
    return [discord.ui.ActionRow(*buttons[i:i + ROW]) for i in range(0, len(buttons), ROW)]


class HuntView(discord.ui.LayoutView):
    def __init__(
        self,
        texts: Texts,
        catalog: HuntingCatalog,
        session: HuntSession,
        color: discord.Color,
        mention: str,
        handler: Handler | None,
        *,
        deadline: int | None = None,
        has_render: bool = True,
        final: str = "",  # vitoria, derrota, gave_up ou paused: tela sem botões
        confirm_giveup: bool = False,
    ):
        super().__init__(timeout=None)
        self.texts = texts
        self.catalog = catalog
        self.session = session
        self.owner_id = session.user_id
        self.handler = handler
        items: list[discord.ui.Item] = [discord.ui.TextDisplay(tx.header(texts, catalog, session, mention))]
        if has_render:
            items.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{RENDER_NAME}")))
        items += [
            discord.ui.TextDisplay(tx.monster_block(texts, session)),
            discord.ui.Separator(),
            discord.ui.TextDisplay(tx.hunter_block(texts, catalog, session, session.hunter_name, session.weapon_name)),
            discord.ui.Separator(),
            discord.ui.TextDisplay(tx.log_block(texts, catalog, session)),
        ]
        if final:
            items += [discord.ui.Separator(), discord.ui.TextDisplay(tx.end_text(texts, session, final))]
        else:
            items.append(discord.ui.Separator())
            items += self._controls(confirm_giveup)
            if deadline:
                items.append(discord.ui.TextDisplay(
                    texts.get("hunt.screen.footer", turno=session.combat.turn + 1, prazo=f"<t:{deadline}:R>")
                ))
        self.add_item(discord.ui.Container(*items, accent_colour=color))

    # --- botões --------------------------------------------------------------------------------

    def _button(self, label: str, command: str, style=discord.ButtonStyle.secondary, disabled: bool = False):
        button = discord.ui.Button(label=label[:80], style=style, disabled=disabled)

        async def callback(interaction: discord.Interaction) -> None:
            if self.handler is not None:
                await self.handler(interaction, command)

        button.callback = callback  # type: ignore[method-assign]
        return button

    def _controls(self, confirm_giveup: bool) -> list[discord.ui.Item]:
        t = self.texts.get
        s = self.session
        opts = {c.key: c for c in choices(s.combat)}
        if s.mode == "attack":
            buttons = []
            for key, c in opts.items():
                if not key.startswith("ataque:"):
                    continue
                move = key.removeprefix("ataque:")
                name = tx.move_name(self.texts, s.combat.hunter.weapon_type, move)
                if c.kind == "especial":
                    special = "especial" if move.startswith("recital_") else move
                    uses = s.combat.hunter.specials.get(special, 0)
                    label = t("hunt.buttons.special", nome=name, usos=uses)
                    style = discord.ButtonStyle.success
                else:
                    label = name
                    style = discord.ButtonStyle.primary if c.kind == "golpe" else discord.ButtonStyle.secondary
                buttons.append(self._button(label, f"action:{key}", style, not c.available))
            buttons.append(self._button(t("hunt.buttons.back"), "mode:main"))
            return [discord.ui.TextDisplay(t("hunt.screen.attack_title")), *_rows(buttons)]
        if s.mode == "item":
            buttons = []
            for key, c in opts.items():
                if not key.startswith("item:"):
                    continue
                item = key.removeprefix("item:")
                label = t("hunt.buttons.item_button", nome=self.catalog.items[item].name, quantidade=s.combat.hunter.bag[item])
                buttons.append(self._button(label, f"action:{key}", discord.ButtonStyle.primary, not c.available))
            buttons.append(self._button(t("hunt.buttons.back"), "mode:main"))
            return [discord.ui.TextDisplay(t("hunt.screen.item_title")), *_rows(buttons)]

        has_items = any(k.startswith("item:") for k in opts)
        block = opts.get("bloqueio")
        main = [
            self._button(t("hunt.buttons.attack"), "mode:attack", discord.ButtonStyle.primary),
            self._button(t("hunt.buttons.block"), "action:bloqueio", disabled=not (block and block.available)),
            self._button(t("hunt.buttons.dodge"), "action:esquiva"),
            self._button(t("hunt.buttons.item"), "mode:item", disabled=not has_items),
        ]
        giveup_label = t("hunt.buttons.giveup_confirm") if confirm_giveup else t("hunt.buttons.giveup")
        second = [
            self._button(t("hunt.buttons.pause"), "pause"),
            self._button(giveup_label, "giveup:confirm" if confirm_giveup else "giveup", discord.ButtonStyle.danger),
        ]
        out: list[discord.ui.Item] = [discord.ui.ActionRow(*main), discord.ui.ActionRow(*second)]
        if confirm_giveup:
            out.append(discord.ui.TextDisplay(t("hunt.screen.giveup_confirm")))
        return out

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            embed=error_embed(self.texts, self.texts.get("hunt.errors.not_your_hunt"),
                              title=self.texts.get("hunting.errors.title")),
            ephemeral=True,
        )
        return False


class HuntSummaryView(discord.ui.LayoutView):
    """Resumo do fim da caçada: resultado, drops, XP, itens gastos e quando a thread fecha."""

    def __init__(self, blocks: list[str], color: discord.Color):
        super().__init__(timeout=None)
        items: list[discord.ui.Item] = []
        for i, block in enumerate(blocks):
            if i:
                items.append(discord.ui.Separator())
            items.append(discord.ui.TextDisplay(block))
        self.add_item(discord.ui.Container(*items, accent_colour=color))
