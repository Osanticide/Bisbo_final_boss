"""Telas de consulta do /hunt (MH4): histórico e guia. Só quem usou vê."""

from __future__ import annotations

import discord

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import EmojiSet
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui.hunting_views import OwnedLayout, _container
from bisbo.ui.icons import NO_ICONS

GUIDE_PAGES = ("combat", "weapons", "status", "progression", "forge", "trials")
COUNT_LINES = 20  # linhas por aba de contagem (o resto vira "e mais N")


# --- textos ------------------------------------------------------------------------------------


def history_recent(texts: Texts, catalog: HuntingCatalog, rows, icons: EmojiSet = NO_ICONS) -> str:
    lines = []
    for row in rows:
        monster = catalog.monsters.get(row["monster_key"])
        name = monster.name if monster else row["monster_key"]
        weapon = catalog.weapon_types.get(row["weapon_type"])
        lines.append(
            texts.get(
                "hunt.history.line",
                quando=f"<t:{int(row['ended_at'].timestamp())}:R>",
                resultado=texts.get(f"hunt.history.result_{row['result']}"),
                monstro=ht.display_name(texts, name, emoji=icons.monster(row["monster_key"], row["region"])),
                estrelas="★" * row["stars"],
                tier=ht.tier_text(texts, row["tier"]),
                arma=(icons.weapon(row["weapon_type"]) or (weapon.name if weapon else row["weapon_type"])),
                turnos=row["turns"],
                promocao=texts.get("hunt.history.promotion_mark") if row.get("promotion") else "",
            )
        )
    return "\n".join(lines) or texts.get("hunt.history.empty")


def _cut_lines(texts: Texts, lines: list[str]) -> str:
    if not lines:
        return texts.get("hunt.history.empty")
    shown = lines[:COUNT_LINES]
    if len(lines) > COUNT_LINES:
        shown.append(texts.get("hunt.history.more", n=len(lines) - COUNT_LINES))
    return "\n".join(shown)


def history_monsters(texts: Texts, catalog: HuntingCatalog, rows, icons: EmojiSet = NO_ICONS) -> str:
    lines = []
    for row in rows:
        monster = catalog.monsters.get(row["monster_key"])
        name = monster.name if monster else row["monster_key"]
        lines.append(
            texts.get(
                "hunt.history.monster_line",
                nome=ht.display_name(texts, name, emoji=icons.monster(row["monster_key"], row["region"])),
                regiao=ht.region_text(texts, row["region"]),
                vitorias=row["victories"],
                derrotas=row["defeats"],
            )
        )
    return _cut_lines(texts, lines)


def history_weapons(texts: Texts, catalog: HuntingCatalog, rows, icons: EmojiSet = NO_ICONS) -> str:
    lines = []
    for row in rows:
        weapon = catalog.weapon_types.get(row["weapon_type"])
        name = weapon.name if weapon else row["weapon_type"]
        icon = icons.weapon(row["weapon_type"])
        lines.append(
            texts.get(
                "hunt.history.weapon_line",
                nome=f"{icon} **{name}**" if icon else f"**{name}**",
                vitorias=row["victories"],
                derrotas=row["defeats"],
            )
        )
    return _cut_lines(texts, lines)


def investigations_body(texts: Texts, catalog: HuntingCatalog, items, icons: EmojiSet = NO_ICONS) -> str:
    """Lista do /hunt investigacoes: por região e tier, liberadas primeiro."""

    if not items:
        return texts.get("hunt.investigation.empty")
    groups: dict[tuple[str, int], list] = {}
    for item in items:
        groups.setdefault((item.region, item.tier), []).append(item)
    parts = []
    for (region, tier), entries in sorted(groups.items()):
        lines = [
            texts.get(
                "hunt.investigation.tier",
                regiao=ht.region_text(texts, region),
                tier=ht.tier_text(texts, tier),
                preco=f"{ht.thousands(int(rules.investigation_cost(tier)))} CP",
            )
        ]
        for item in sorted(entries, key=lambda i: (not i.unlocked, catalog.monsters[i.monster_key].name)):
            name = ht.display_name(
                texts, catalog.monsters[item.monster_key].name, emoji=icons.monster(item.monster_key, region)
            )
            if item.unlocked:
                lines.append(texts.get("hunt.investigation.unlocked", monstro=name, vitorias=item.victories))
            else:
                lines.append(
                    texts.get(
                        "hunt.investigation.progress",
                        monstro=name, vitorias=item.victories, total=rules.INVESTIGATION_KILLS,
                    )
                )
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


# --- telas -------------------------------------------------------------------------------------


class InvestigationsView(OwnedLayout):
    """/hunt investigacoes: só leitura."""

    def __init__(self, texts: Texts, owner_id: int, color: discord.Color, body: str, icons: EmojiSet = NO_ICONS):
        super().__init__(texts, owner_id)
        self.color = color
        self.body = body
        self.icons = icons
        self._build()

    def _build(self) -> None:
        self.clear_items()
        t = self.texts.get
        self.add_item(
            _container(
                self.color,
                discord.ui.TextDisplay(t("hunt.investigation.title", icone=ht.icon_prefix(self.icons.icon(ic.INVESTIGATION)))),
                discord.ui.Separator(),
                discord.ui.TextDisplay(self.body[:3800]),
                discord.ui.TextDisplay(t("hunt.investigation.note", total=rules.INVESTIGATION_KILLS)),
            )
        )


class HistoryView(OwnedLayout):
    """/hunt historico: abas Últimas caçadas, Por monstro e Por arma."""

    def __init__(self, texts: Texts, owner_id: int, color: discord.Color, bodies: dict[str, str]):
        super().__init__(texts, owner_id)
        self.color = color
        self.bodies = bodies  # aba -> texto pronto
        self.tab = "recent"
        self._build()

    def _build(self) -> None:
        self.clear_items()
        t = self.texts.get
        row = []
        for tab in ("recent", "monsters", "weapons"):
            button = discord.ui.Button(
                label=t(f"hunt.history.{tab}"),
                style=discord.ButtonStyle.primary if tab == self.tab else discord.ButtonStyle.secondary,
                disabled=self.expired,
            )
            button.callback = self._switch(tab)  # type: ignore[method-assign]
            row.append(button)
        self.add_item(
            _container(
                self.color,
                discord.ui.TextDisplay(t("hunt.history.title")),
                discord.ui.ActionRow(*row),
                discord.ui.Separator(),
                discord.ui.TextDisplay(self.bodies[self.tab]),
                discord.ui.TextDisplay(t("hunt.history.note")),
            )
        )

    def _switch(self, tab: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.tab = tab
            self._build()
            await interaction.response.edit_message(view=self)

        return callback


class GuideView(OwnedLayout):
    """/hunt guide: 5 páginas com botões."""

    def __init__(self, texts: Texts, owner_id: int, color: discord.Color):
        super().__init__(texts, owner_id)
        self.color = color
        self.page = GUIDE_PAGES[0]
        self._build()

    def _build(self) -> None:
        self.clear_items()
        t = self.texts.get
        row = []
        for page in GUIDE_PAGES:
            button = discord.ui.Button(
                label=t(f"hunt_guide.pages.{page}_label"),
                style=discord.ButtonStyle.primary if page == self.page else discord.ButtonStyle.secondary,
                disabled=self.expired,
            )
            button.callback = self._switch(page)  # type: ignore[method-assign]
            row.append(button)
        index = GUIDE_PAGES.index(self.page) + 1
        self.add_item(
            _container(
                self.color,
                discord.ui.TextDisplay(t("hunt_guide.title")),
                *[discord.ui.ActionRow(*row[i:i + 5]) for i in range(0, len(row), 5)],  # até 5 botões por linha
                discord.ui.Separator(),
                discord.ui.TextDisplay(t(f"hunt_guide.pages.{self.page}").strip()),
                discord.ui.TextDisplay(t("hunt_guide.footer", pagina=index, paginas=len(GUIDE_PAGES))),
            )
        )

    def _switch(self, page: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.page = page
            self._build()
            await interaction.response.edit_message(view=self)

        return callback
