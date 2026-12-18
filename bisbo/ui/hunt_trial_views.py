"""Telas das Hunter Trials (MH6): a lista do /hunt trial e o intervalo entre as lutas."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal

import discord

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import HUD_ICONS_DIR, EmojiSet, icon_path
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui.hunting_views import OwnedLayout, _container
from bisbo.ui.icons import NO_ICONS

CARD_NAME = "trial.png"
BREAK_TIMEOUT = None  # o intervalo vale até a trial acabar (o bot reconecta a tela ao religar)

StartTrial = Callable[[discord.Interaction, int], Awaitable[None]]
BreakAction = Callable[[discord.Interaction, str], Awaitable[None]]


def stars_text(n: int) -> str:
    return "★" * n


def trial_lines(texts: Texts, catalog: HuntingCatalog, spec: rules.Trial, unlocked: bool, record,
                icons: EmojiSet = NO_ICONS) -> str:
    t = texts.get
    first_tier = spec.block_tier - 2
    lines = [
        t("hunt.trial.name", icone=ht.icon_prefix(icons.icon(ic.badge(spec.badge))), n=spec.number,
          tiers=t("hunt.trial.tiers", a=first_tier, b=spec.block_tier)),
    ]
    if record is not None:
        lines.append(t("hunt.trial.done", vezes=record["completions"],
                       nota=ic.grade_stars(icons, record["best_grade"]), turnos=record["best_turns"]))
    elif unlocked:
        lines.append(t("hunt.trial.open"))
    else:
        lines.append(t("hunt.trial.locked", tier=ht.tier_text(texts, spec.unlock_tier)))
    monsters = " → ".join(
        f"{ht.display_name(texts, catalog.monsters[k].name, emoji=icons.monster(k, rules.TRIAL_REGION))} {stars_text(st)}"
        for k, st in zip(spec.monsters, spec.stars, strict=True)
    )
    lines.append(t("hunt.trial.monsters", lista=monsters))
    first = record is None
    back = rules.trial_reward_cp(spec.price, first)
    key = "hunt.trial.price" if first else "hunt.trial.price_again"
    lines.append(t(key, preco=f"{ht.thousands(spec.price)} CP", volta=f"{ht.thousands(back)} CP"))
    return "\n".join(lines)


class TrialsView(OwnedLayout):
    """/hunt trial: as 3 trials com estado, monstros, preço e o botão de começar."""

    def __init__(self, texts: Texts, catalog: HuntingCatalog, owner_id: int, color: discord.Color, entries,
                 on_start: StartTrial, icons: EmojiSet = NO_ICONS):
        super().__init__(texts, owner_id)
        self.catalog = catalog
        self.color = color
        self.entries = entries  # [(Trial, liberada, recorde)]
        self.on_start = on_start
        self.icons = icons
        self._build()

    def _build(self) -> None:
        self.clear_items()
        t = self.texts.get
        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(t("hunt.trial.title", icone=ht.icon_prefix(self.icons.icon(ic.TROPHY)))),
            discord.ui.TextDisplay(t("hunt.trial.intro")),
        ]
        buttons = []
        for spec, unlocked, record in self.entries:
            items.append(discord.ui.Separator())
            items.append(discord.ui.TextDisplay(trial_lines(self.texts, self.catalog, spec, unlocked, record, self.icons)))
            button = discord.ui.Button(
                label=t("hunt.trial.start", n=spec.number),
                style=discord.ButtonStyle.primary if unlocked else discord.ButtonStyle.secondary,
                disabled=not unlocked or self.expired,
                emoji=_emoji(self.icons.icon(ic.badge(spec.badge))),
            )
            button.callback = self._start(spec.number)  # type: ignore[method-assign]
            buttons.append(button)
        items.append(discord.ui.Separator())
        items.append(discord.ui.ActionRow(*buttons))
        items.append(discord.ui.TextDisplay(t("hunt.trial.note")))
        self.add_item(_container(self.color, *items))

    def _start(self, number: int):
        async def callback(interaction: discord.Interaction) -> None:
            await self.on_start(interaction, number)

        return callback


def _emoji(text: str):
    if not text:
        return None
    try:
        return discord.PartialEmoji.from_str(text)
    except Exception:  # noqa: BLE001 - sem emoji, o botão fica só com o texto
        return None


def card_data(texts: Texts, catalog: HuntingCatalog, session, avatar: bytes | None):
    """Os dados da imagem do intervalo a partir da sessão (no intervalo)."""

    from bisbo.ui.trial_card import CardData

    trial = session.trial
    spec = trial.spec
    t = texts.get
    grade = trial.last_grade or Decimal(0)
    full = int(grade)
    half = grade - full >= Decimal("0.5")
    names = [ic.GRADE_FULL] * full + [ic.GRADE_HALF] * int(half) + [ic.GRADE_EMPTY] * (5 - full - int(half))
    nxt = spec.monsters[trial.stage + 1]
    bag = []
    for key, qty in sorted(trial.bag.items()):
        if qty <= 0 or key not in catalog.items:
            continue
        name = ic.ITEM_ICONS.get(key, "")
        path = HUD_ICONS_DIR / f"{name}.png" if name else None
        bag.append((path, catalog.items[key].name, qty))
    return CardData(
        title=t("hunt.trial.card_title", n=trial.number),
        name=session.hunter_name or "?",
        weapon=session.weapon_name or "",
        avatar=avatar,
        start_hp=trial.start_hp,
        hp_before=trial.hp_before_heal,
        hp=trial.hp,
        max_hp=trial.max_hp,
        bag=bag,
        monsters=[(icon_path(k, rules.TRIAL_REGION), catalog.monsters[k].name) for k in spec.monsters],
        stage=trial.stage,
        grade_icons=[HUD_ICONS_DIR / f"{n}.png" for n in names],
        next_name=catalog.monsters[nxt].name,
        next_stars=spec.stars[trial.stage + 1],
        labels={
            "now": t("hunt.trial.card_now"), "start": t("hunt.trial.card_start"), "bag": t("hunt.trial.card_bag"),
            "bag_empty": t("hunt.trial.card_bag_empty"), "progress": t("hunt.trial.card_progress"),
            "grade": t("hunt.trial.card_grade"), "next": t("hunt.trial.card_next"),
        },
    )


class TrialBreakView(discord.ui.LayoutView):
    """O intervalo: a imagem, o resumo da luta e os botões Próxima luta e Desistir da trial."""

    def __init__(self, texts: Texts, catalog: HuntingCatalog, session, color: discord.Color,
                 on_action: BreakAction | None, *, deadline: int = 0, confirm: bool = False, final: str = "",
                 icons: EmojiSet = NO_ICONS, has_card: bool = True):
        super().__init__(timeout=BREAK_TIMEOUT)
        self.owner_id = session.user_id
        self.texts = texts
        t = texts.get
        trial = session.trial
        spec = trial.spec
        nxt = spec.monsters[min(trial.stage + 1, len(spec.monsters) - 1)]
        items: list[discord.ui.Item] = [
            discord.ui.TextDisplay(t("hunt.trial.break_title",
                                     icone=ht.icon_prefix(icons.icon(ic.badge(spec.badge))), n=trial.number)),
        ]
        if has_card:
            items.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{CARD_NAME}")))
        items.append(discord.ui.TextDisplay(t(
            "hunt.trial.break_text", luta=trial.stage + 1, nota=ic.grade_stars(icons, trial.last_grade or 0),
            cura=trial.hp - trial.hp_before_heal, monstro=catalog.monsters[nxt].name,
            estrelas=stars_text(spec.stars[min(trial.stage + 1, 3)]),
        )))
        if final:
            items.append(discord.ui.TextDisplay(t("hunt.trial.break_gone")))
        else:
            items.append(discord.ui.TextDisplay(t("hunt.trial.break_hint", prazo=f"<t:{deadline}:R>")))
            nxt_button = discord.ui.Button(label=t("hunt.trial.break_next"), style=discord.ButtonStyle.success,
                                           emoji=_emoji(icons.icon("act_attack")))
            give = discord.ui.Button(
                label=t("hunt.trial.break_giveup_confirm") if confirm else t("hunt.trial.break_giveup"),
                style=discord.ButtonStyle.danger, emoji=_emoji(icons.icon("act_giveup")),
            )
            if on_action is not None:
                nxt_button.callback = self._wrap(on_action, "next")  # type: ignore[method-assign]
                give.callback = self._wrap(on_action, "giveup:confirm" if confirm else "giveup")  # type: ignore[method-assign]
            items.append(discord.ui.ActionRow(nxt_button, give))
            if confirm:
                items.append(discord.ui.TextDisplay(t("hunt.trial.break_confirm")))
        self.add_item(_container(color, *items))

    @staticmethod
    def _wrap(on_action: BreakAction, command: str):
        async def callback(interaction: discord.Interaction) -> None:
            await on_action(interaction, command)

        return callback

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        from bisbo.ui.embeds import error_embed

        await interaction.response.send_message(
            embed=error_embed(self.texts, self.texts.get("hunt.errors.not_your_hunt"),
                              title=self.texts.get("hunting.errors.title")),
            ephemeral=True,
        )
        return False
