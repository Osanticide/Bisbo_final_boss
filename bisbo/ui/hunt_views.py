"""Tela da luta do Monster Hunting (Components V2).

Uma mensagem só, que se atualiza a cada turno: render do monstro, vida dos dois,
recursos da arma, os 3 últimos turnos e os botões. Atacar e Item trocam os
botões na própria mensagem, no estilo Pokémon. Só o dono da caçada clica.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import discord

from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import EmojiSet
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


def move_icon(icons: EmojiSet, s: HuntSession, move: str) -> str:
    """Ícone do botão de um golpe: elemento, modo, frasco, revestimento ou o da arma no Especial."""

    h = s.combat.hunter
    if "elemental" in move:
        return icons.icon(tx.ELEMENT_ICONS.get(h.attribute, ""))
    if move.startswith("revestir_"):
        return icons.icon(tx.COATING_ICONS.get(move.removeprefix("revestir_"), ""))
    if move == "modo_demonio":
        return icons.icon("demon")
    if move in ("trocar_modo", "transformacao_machado", "transformacao_espada"):
        if h.weapon_type == "charge_blade":
            return icons.icon("mode_sword_shield" if h.res.get("machado") else "mode_axe")
        return icons.icon("mode_axe" if h.res.get("espada") else "act_attack")
    if move == "corte_do_frasco" or move == "carregar_frascos":
        return icons.icon("phial")
    if move.startswith("recarga"):
        return icons.icon("shell")
    if move.startswith("especial"):
        return icons.weapon(h.weapon_type)
    return ""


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
        icons: EmojiSet | None = None,
        compact: bool = False,  # modo compacto: sem render, linha do caçador única, só o último turno
    ):
        super().__init__(timeout=None)
        self.texts = texts
        self.catalog = catalog
        self.session = session
        self.owner_id = session.user_id
        self.handler = handler
        self.icons = icons or EmojiSet()
        ic = self.icons
        head = discord.ui.TextDisplay(tx.header_lines(texts, catalog, session, mention, ic))
        if final:
            items: list[discord.ui.Item] = [head]
        else:
            # O botão de compactar fica no alto, ao lado do nome do monstro, longe dos botões de ação.
            toggle = self._button(texts.get("hunt.buttons.expand" if compact else "hunt.buttons.compact"), "compact")
            items = [discord.ui.Section(head, accessory=toggle)]
        if has_render and not compact:
            items.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{RENDER_NAME}")))
        items += [
            discord.ui.TextDisplay(tx.monster_block(texts, session, ic)),
            discord.ui.Separator(),
            discord.ui.TextDisplay(tx.hunter_block(
                texts, catalog, session, session.hunter_name, session.weapon_name, ic, compact=compact
            )),
            discord.ui.Separator(),
            discord.ui.TextDisplay(tx.log_block(texts, catalog, session, ic, compact=compact)),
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

    def _button(
        self, label: str, command: str, style=discord.ButtonStyle.secondary, disabled: bool = False, icon: str = ""
    ):
        button = discord.ui.Button(label=label[:80], style=style, disabled=disabled, emoji=icon or None)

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
                icon = move_icon(self.icons, s, move)
                buttons.append(self._button(label, f"action:{key}", style, not c.available, icon))
            buttons.append(self._button(t("hunt.buttons.back"), "mode:main"))
            return [discord.ui.TextDisplay(t("hunt.screen.attack_title")), *_rows(buttons)]
        if s.mode == "item":
            buttons = []
            for key, c in opts.items():
                if not key.startswith("item:"):
                    continue
                item = key.removeprefix("item:")
                label = t("hunt.buttons.item_button", nome=self.catalog.items[item].name, quantidade=s.combat.hunter.bag[item])
                icon = self.icons.icon(tx.ITEM_ICONS.get(item, ""))
                buttons.append(self._button(label, f"action:{key}", discord.ButtonStyle.primary, not c.available, icon))
            buttons.append(self._button(t("hunt.buttons.back"), "mode:main"))
            return [discord.ui.TextDisplay(t("hunt.screen.item_title")), *_rows(buttons)]

        has_items = any(k.startswith("item:") for k in opts)
        block = opts.get("bloqueio")
        ic = self.icons.icon
        main = [
            self._button(t("hunt.buttons.attack"), "mode:attack", discord.ButtonStyle.primary, icon=ic("act_attack")),
            self._button(t("hunt.buttons.block"), "action:bloqueio", disabled=not (block and block.available), icon=ic("act_block")),
            self._button(t("hunt.buttons.dodge"), "action:esquiva", icon=ic("act_dodge")),
            self._button(t("hunt.buttons.item"), "mode:item", disabled=not has_items, icon=ic("act_item")),
        ]
        giveup_label = t("hunt.buttons.giveup_confirm") if confirm_giveup else t("hunt.buttons.giveup")
        second = [
            self._button(t("hunt.buttons.pause"), "pause", icon=ic("act_pause")),
            self._button(giveup_label, "giveup:confirm" if confirm_giveup else "giveup", discord.ButtonStyle.danger,
                         icon=ic("act_giveup")),
        ]
        out: list[discord.ui.Item] = [discord.ui.ActionRow(*main), discord.ui.ActionRow(*second)]
        if confirm_giveup:
            key = "hunt.trial.giveup_confirm" if s.trial else "hunt.screen.giveup_confirm"
            out.append(discord.ui.TextDisplay(t(key)))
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
