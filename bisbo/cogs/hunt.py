"""Monster Hunting — a caçada no Discord (MH2b + MH2c).

/hunt start regiao tier   sorteia o monstro, abre uma thread e começa a luta
/hunt continue            volta para a caçada pausada

A luta é uma mensagem só na thread, que se atualiza a cada turno (bisbo/ui/hunt_views.py).
Cada turno tem 45 segundos; sem resposta, o bot usa a evasão do estilo da arma, e 3
turnos seguidos sem resposta pausam a caçada.

MH2c: a luta fica no banco a cada turno e continua depois de um reinício (o turno
recomeça com 45 segundos cheios). No fim, o bot entrega drops e XP, manda o resumo
na thread e, 5 minutos depois, tranca e arquiva a thread. Uma checagem a cada
minuto encerra as pausas de mais de 24 horas, fecha as threads e limpa o histórico.
"""

from __future__ import annotations

import asyncio
import io
import logging
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bisbo.hunting import rules
from bisbo.hunting.engine import EngineError
from bisbo.hunting.emojis import render_path
from bisbo.hunting.hunts import REGIONS, TURN_SECONDS, HuntManager, HuntSession
from bisbo.hunting.service import HuntingError
from bisbo.texts import Texts
from bisbo.ui import hunt_text as tx
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui import trial_card
from bisbo.ui.embeds import error_embed, warning_embed
from bisbo.ui.hunt_info_views import (
    GuideView,
    HistoryView,
    InvestigationsView,
    history_monsters,
    history_recent,
    history_weapons,
    investigations_body,
)
from bisbo.ui.hunt_trial_views import CARD_NAME, TrialBreakView, TrialsView, card_data
from bisbo.ui.hunt_views import RENDER_NAME, HuntSummaryView, HuntView

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

THREAD_ARCHIVE_MINUTES = 60
PURGE_EVERY_SECONDS = 3600
FINAL_SCREENS = {"vitoria": "victory", "derrota": "defeat", "desistencia": "gave_up", "expirada": "expired"}


class HuntCog(commands.Cog):
    hunt = app_commands.Group(name="hunt", description="Monster Hunting: caçadas.", guild_only=True)

    def __init__(self, bot: BisboBot):
        self.bot = bot
        self._timers: dict[int, asyncio.Task] = {}
        self._restore_task: asyncio.Task | None = None
        self._last_purge = 0.0

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    @property
    def hunts(self) -> HuntManager:
        return self.bot.hunts

    async def cog_load(self) -> None:
        self._restore_task = asyncio.create_task(self._restore())
        self.maintenance.start()

    def cog_unload(self) -> None:
        self.maintenance.cancel()
        if self._restore_task:
            self._restore_task.cancel()
        for task in self._timers.values():
            task.cancel()

    # --- apoio ---------------------------------------------------------------------------------

    async def _guard(self, interaction: discord.Interaction) -> bool:
        channel_id = self.bot.config.hunt_channel_id
        if channel_id is None:
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return False
        channel = interaction.channel
        if interaction.channel_id == channel_id or getattr(channel, "parent_id", None) == channel_id:
            return True
        await self._warn(interaction, self.texts.get("hunting.channel.wrong", canal=f"<#{channel_id}>"))
        return False

    async def _warn(self, interaction: discord.Interaction, message: str) -> None:
        await interaction.response.send_message(
            embed=warning_embed(self.texts, message, title=self.texts.get("hunting.errors.title")),
            ephemeral=True,
        )

    def _error_text(self, key: str, fields: dict) -> str:
        for prefix in ("hunt.errors", "hunting.errors"):
            try:
                return self.texts.get(f"{prefix}.{key}", **fields)
            except KeyError:
                continue
        return self.texts.get("hunt.errors.action_invalid")

    async def _error(self, interaction: discord.Interaction, key: str, extra: str = "", **fields) -> None:
        text = self._error_text(key, fields)
        if extra:
            text = f"{text}\n{extra}"
        embed = error_embed(self.texts, text, title=self.texts.get("hunting.errors.title"))
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:  # o clique já expirou: o aviso não chega, mas o bot segue
            log.info("Aviso de erro não entregue (%s) para %s", key, interaction.user.id)

    @staticmethod
    async def _ack(interaction: discord.Interaction) -> bool:
        """Confirma o clique na hora (o Discord dá só 3 s). Depois a tela é editada com _edit."""

        if interaction.response.is_done():
            return True
        try:
            await interaction.response.defer()
            return True
        except discord.HTTPException:
            log.info("Clique expirado antes de responder (%s)", interaction.user.id)
            return False

    @staticmethod
    async def _edit(interaction: discord.Interaction, view: discord.ui.LayoutView) -> None:
        """Atualiza a mensagem do botão já confirmado (vale por 15 min)."""

        try:
            await interaction.edit_original_response(view=view)
        except discord.HTTPException:
            log.warning("Não consegui atualizar a tela de %s", interaction.user.id)

    def _view(self, session: HuntSession, color: discord.Color, *, final: str = "") -> HuntView:
        return HuntView(
            self.texts,
            self.bot.hunting_catalog,
            session,
            color,
            f"<@{session.user_id}>",
            None if final else self._on_button,
            deadline=session.deadline or None,
            has_render=render_path(session.monster_key, session.region).exists(),
            final=final,
            confirm_giveup=session.confirm_giveup,
            icons=self.bot.hunting.emojis,
            compact=session.compact,
        )

    async def _thread(self, session: HuntSession) -> discord.Thread | None:
        if not session.thread_id:
            return None
        channel = self.bot.get_channel(session.thread_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(session.thread_id)
            except discord.HTTPException:
                return None
        return channel  # type: ignore[return-value]

    def _message(self, session: HuntSession) -> discord.PartialMessage | None:
        """A tela da luta, sem depender do cache (funciona depois de um reinício)."""

        if not session.thread_id or not session.message_id:
            return None
        return self.bot.get_partial_messageable(session.thread_id).get_partial_message(session.message_id)

    async def _member(self, user_id: int) -> discord.abc.User | None:
        guild = self.bot.guild
        member = guild.get_member(user_id) if guild else None
        if member is None:
            try:
                member = await self.bot.fetch_user(user_id)
            except discord.HTTPException:
                member = None
        return member

    def _start_clock(self, session: HuntSession) -> None:
        session.deadline = int(time.time()) + TURN_SECONDS
        old = self._timers.pop(session.user_id, None)
        if old and old is not asyncio.current_task():
            old.cancel()
        self._timers[session.user_id] = asyncio.create_task(self._turn_timer(session.user_id, session.combat.turn))

    def _stop_clock(self, user_id: int) -> None:
        task = self._timers.pop(user_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    # --- /hunt start ---------------------------------------------------------------------------

    @hunt.command(name="start", description="Começa uma caçada: o bot sorteia o mapa e o monstro do tier.")
    @app_commands.describe(regiao="Região (jogo).", tier="Tier da caçada (só os que você liberou).")
    @app_commands.choices(regiao=[app_commands.Choice(name="Wilds", value="wilds")])
    async def hunt_start(self, interaction: discord.Interaction, regiao: str, tier: int) -> None:
        if not await self._guard(interaction):
            return
        user = interaction.user
        channel = self.bot.hunt_channel
        if channel is None:
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return
        try:
            session = await self.hunts.start(user.id, regiao, tier)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        await self._open_thread(interaction, session, promotion=False)

    @hunt_start.autocomplete("tier")
    async def tier_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[int]]:
        try:
            tiers = await self.bot.hunting.region_tiers(interaction.user.id)
        except Exception:  # noqa: BLE001 - autocomplete nunca quebra
            tiers = {}
        region = getattr(interaction.namespace, "regiao", None) or REGIONS[0]
        options = self.hunts.unlocked_tiers(tiers, region) or [1]
        return [
            app_commands.Choice(name=ht.tier_text(self.texts, t), value=t)
            for t in options
            if current in str(t)
        ][:25]

    async def _post(self, session: HuntSession, thread: discord.abc.Messageable) -> None:
        """Manda a tela da luta numa mensagem nova e guarda qual é."""

        self._start_clock(session)
        color = await self.bot.person_color(session.user_id)
        view = self._view(session, color)
        path = render_path(session.monster_key, session.region)
        kwargs = {"view": view}
        if path.exists():
            kwargs["file"] = discord.File(path, filename=RENDER_NAME)
        message = await thread.send(**kwargs, allowed_mentions=discord.AllowedMentions(users=True))
        session.message_id = message.id
        await self.hunts.save(session)

    # --- /hunt promotion -----------------------------------------------------------------------

    @hunt.command(name="promotion", description="Missão de promoção: enfrente o chefe do seu tier para liberar o próximo.")
    @app_commands.describe(regiao="Região (jogo).")
    @app_commands.choices(regiao=[app_commands.Choice(name="Wilds", value="wilds")])
    async def hunt_promotion(self, interaction: discord.Interaction, regiao: str) -> None:
        if not await self._guard(interaction):
            return
        user = interaction.user
        channel = self.bot.hunt_channel
        if channel is None:
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return
        try:
            session = await self.hunts.start_promotion(user.id, regiao)
        except HuntingError as error:
            if error.key in ("promotion_level", "promotion_cp"):
                tier, boss, level, cost = await self.hunts.promotion_info(user.id, regiao)
                info = self.texts.get(
                    "hunt.promotion.info", tier=ht.tier_text(self.texts, tier),
                    chefe=self.bot.hunting_catalog.monsters[boss].name if boss else "?", nivel=level,
                    custo=f"{ht.thousands(int(cost))} CP",
                )
                await self._error(interaction, error.key, **error.fields, extra=info)
                return
            await self._error(interaction, error.key, **error.fields)
            return
        await self._open_thread(interaction, session, promotion=True)

    # --- /hunt investigacoes e /hunt investigar ------------------------------------------------

    @hunt.command(name="investigacoes", description="Investigações liberadas e as que faltam uma vitória.")
    async def hunt_investigations(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            await self.bot.hunting.require_hunter(user_id)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        icons = self.bot.hunting.emojis
        body = investigations_body(self.texts, self.bot.hunting_catalog, await self.hunts.investigations(user_id), icons)
        view = InvestigationsView(self.texts, user_id, await self.bot.person_color(user_id), body, icons)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    @hunt.command(name="investigar", description="Caça o monstro escolhido num tier liberado, sem sorteio (custa CP).")
    @app_commands.describe(regiao="Região (jogo).", monstro="Monstro com investigação liberada.", tier="Tier da investigação.")
    @app_commands.choices(regiao=[app_commands.Choice(name="Wilds", value="wilds")])
    async def hunt_investigate(self, interaction: discord.Interaction, regiao: str, monstro: str, tier: int) -> None:
        if not await self._guard(interaction):
            return
        if self.bot.hunt_channel is None:
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return
        if monstro not in self.bot.hunting_catalog.monsters:
            await self._error(interaction, "investigation_unknown")
            return
        try:
            session = await self.hunts.start_investigation(interaction.user.id, regiao, monstro, tier)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        await self._open_thread(interaction, session, promotion=False)

    async def _unlocked(self, interaction: discord.Interaction) -> dict[str, list[int]]:
        """Monstro -> tiers liberados na região escolhida (para o autocompletar)."""

        region = getattr(interaction.namespace, "regiao", None) or REGIONS[0]
        try:
            items = await self.hunts.investigations(interaction.user.id, region)
        except Exception:  # noqa: BLE001 - autocomplete nunca quebra
            return {}
        out: dict[str, list[int]] = {}
        for item in items:
            if item.unlocked:
                out.setdefault(item.monster_key, []).append(item.tier)
        return out

    @hunt_investigate.autocomplete("monstro")
    async def investigate_monster_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        catalog = self.bot.hunting_catalog
        choices = []
        for key, tiers in (await self._unlocked(interaction)).items():
            name = catalog.monsters[key].name
            if current.lower() not in name.lower():
                continue
            label = self.texts.get(
                "hunt.investigation.choice", monstro=name, tiers=", ".join(ht.tier_text(self.texts, t) for t in tiers)
            )
            choices.append(app_commands.Choice(name=label[:100], value=key))
        return sorted(choices, key=lambda c: c.name)[:25]

    @hunt_investigate.autocomplete("tier")
    async def investigate_tier_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[int]]:
        unlocked = await self._unlocked(interaction)
        monster = getattr(interaction.namespace, "monstro", None)
        tiers = unlocked.get(monster) if monster else sorted({t for ts in unlocked.values() for t in ts})
        return [
            app_commands.Choice(name=ht.tier_text(self.texts, t), value=t) for t in (tiers or []) if current in str(t)
        ][:25]

    async def _open_thread(self, interaction: discord.Interaction, session: HuntSession, *, promotion: bool) -> None:
        """Abre a thread e a tela da luta (caçada comum ou promoção)."""

        user = interaction.user
        channel = self.bot.hunt_channel
        await interaction.response.defer(ephemeral=True, thinking=True)
        sheet = await self.bot.hunting.sheet(user.id)
        weapon = sheet.weapon
        session.hunter_name = user.display_name
        session.weapon_name = ht.plain_name(self.texts, weapon.name, weapon.monster) if weapon else ""
        if session.trial:
            name = self.texts.get("hunt.start.thread_trial", n=session.trial.number, nome=user.display_name)
        else:
            if promotion:
                key = "hunt.start.thread_promotion"
            elif session.investigation:
                key = "hunt.start.thread_investigation"
            else:
                key = "hunt.start.thread"
            name = self.texts.get(key, monstro=session.combat.monster.name, nome=user.display_name)
        try:
            thread = await channel.create_thread(
                name=name[:100], type=discord.ChannelType.public_thread, auto_archive_duration=THREAD_ARCHIVE_MINUTES
            )
        except discord.HTTPException:
            log.exception("Não consegui criar a thread da caçada")
            await self.hunts.discard(user.id)
            await interaction.followup.send(self._error_text("action_invalid", {}), ephemeral=True)
            return
        session.thread_id = thread.id
        await self._post(session, thread)
        if promotion:
            text = self.texts.get(
                "hunt.promotion.started", thread=thread.mention, custo=f"{ht.thousands(session.promotion_cost)} CP"
            )
        elif session.investigation:
            text = self.texts.get(
                "hunt.investigation.started", thread=thread.mention, custo=f"{ht.thousands(session.investigation_cost)} CP"
            )
        elif session.trial:
            text = self.texts.get("hunt.trial.started", thread=thread.mention, custo=f"{ht.thousands(session.trial.cost)} CP")
        else:
            text = self.texts.get("hunt.start.started", thread=thread.mention)
        await interaction.followup.send(text, ephemeral=True)

    # --- /hunt historico e /hunt guide ---------------------------------------------------------

    @hunt.command(name="historico", description="Suas últimas 15 caçadas e as contagens por monstro e por arma.")
    async def hunt_history(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            await self.bot.hunting.require_hunter(user_id)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        repo, catalog, icons = self.hunts.repo, self.bot.hunting_catalog, self.bot.hunting.emojis
        bodies = {
            "recent": history_recent(self.texts, catalog, await repo.recent_history(user_id, rules.HISTORY_KEEP), icons),
            "monsters": history_monsters(self.texts, catalog, await repo.monster_counts(user_id), icons),
            "weapons": history_weapons(self.texts, catalog, await repo.weapon_counts(user_id), icons),
        }
        view = HistoryView(self.texts, user_id, await self.bot.person_color(user_id), bodies)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    @hunt.command(name="guide", description="Guia do Monster Hunting: combate, armas, status, progressão e forja.")
    async def hunt_guide(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        view = GuideView(self.texts, user_id, await self.bot.person_color(user_id))
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    # --- /hunt trial (MH6) ---------------------------------------------------------------------

    @hunt.command(name="trial", description="Hunter Trials: 4 lutas seguidas, sem reposição, por uma insígnia.")
    async def hunt_trial(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            await self.bot.hunting.require_hunter(user_id)
            entries = await self.hunts.trials(user_id)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        view = TrialsView(self.texts, self.bot.hunting_catalog, user_id, await self.bot.person_color(user_id),
                          entries, self._start_trial, self.bot.hunting.emojis)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    async def _start_trial(self, interaction: discord.Interaction, number: int) -> None:
        if self.bot.hunt_channel is None:
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return
        try:
            session = await self.hunts.start_trial(interaction.user.id, number)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return
        await self._open_thread(interaction, session, promotion=False)

    def _break_view(self, session: HuntSession, color: discord.Color, *, confirm: bool = False, final: str = "",
                    has_card: bool = True) -> TrialBreakView:
        deadline = int(time.time()) + rules.PAUSE_EXPIRES_HOURS * 3600
        return TrialBreakView(
            self.texts, self.bot.hunting_catalog, session, color, None if final else self._on_break,
            deadline=session.deadline or deadline, confirm=confirm, final=final, icons=self.bot.hunting.emojis,
            has_card=has_card,
        )

    async def _post_break(self, session: HuntSession, thread: discord.abc.Messageable) -> None:
        """Manda o intervalo (imagem + botões) e guarda a mensagem como a tela ativa da trial."""

        member = await self._member(session.user_id)
        avatar = None
        asset = getattr(member, "display_avatar", None)
        if asset is not None:
            try:
                avatar = await asset.replace(size=128).read()
            except (discord.HTTPException, ValueError):
                avatar = None
        color = await self.bot.person_color(session.user_id)
        session.deadline = int(time.time()) + rules.PAUSE_EXPIRES_HOURS * 3600
        kwargs = {}
        try:
            png = trial_card.render(card_data(self.texts, self.bot.hunting_catalog, session, avatar))
            kwargs["file"] = discord.File(io.BytesIO(png), filename=CARD_NAME)
        except Exception:  # noqa: BLE001 - sem a imagem, o intervalo segue só com o texto
            log.exception("Não consegui desenhar o intervalo da trial de %s", session.user_id)
        view = self._break_view(session, color, has_card="file" in kwargs)
        message = await thread.send(view=view, **kwargs)
        session.message_id = message.id
        await self.hunts.save(session)

    async def _on_break(self, interaction: discord.Interaction, command: str) -> None:
        user_id = interaction.user.id
        session = self.hunts.session(user_id)
        message = interaction.message
        if session is None or not session.between or (message and message.id != session.message_id):
            await self._error(interaction, "hunt_over")
            return
        if not await self._ack(interaction):
            return
        async with session.lock:
            if not session.between:
                await self._error(interaction, "hunt_over")
                return
            color = await self.bot.person_color(user_id)
            if command == "giveup":
                await self._edit(interaction, self._break_view(session, color, confirm=True))
                return
            if command == "giveup:confirm":
                await self._edit(interaction, self._break_view(session, color, final="gave_up"))
                await self._finish(session, "desistencia")
                return
            if command == "next":
                await self._edit(interaction, self._break_view(session, color, final="next"))
                thread = await self._thread(session) or interaction.channel
                try:
                    new = await self.hunts.next_trial_fight(session)
                except HuntingError as error:
                    log.warning("Não consegui seguir a trial de %s: %s", user_id, error.key)
                    return
                await self._post(new, thread)

    # --- /hunt continue ------------------------------------------------------------------------

    @hunt.command(name="continue", description="Volta para a sua caçada pausada.")
    async def hunt_continue(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        session = self.hunts.session(interaction.user.id)
        if session is not None and session.between:  # intervalo da trial: manda a tela de novo
            await interaction.response.defer(ephemeral=True, thinking=True)
            thread = await self._thread(session) or interaction.channel
            async with session.lock:
                await self._post_break(session, thread)
            await interaction.followup.send(self.texts.get("hunt.start.started", thread=thread.mention), ephemeral=True)
            return
        if session is None or not session.paused or session.finished:
            await self._error(interaction, "no_hunt")
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        thread = await self._thread(session) or interaction.channel
        async with session.lock:
            await self.hunts.resume(session)
            await self._post(session, thread)
        await interaction.followup.send(self.texts.get("hunt.start.started", thread=thread.mention), ephemeral=True)

    # --- botões --------------------------------------------------------------------------------

    async def _on_button(self, interaction: discord.Interaction, command: str) -> None:
        user_id = interaction.user.id
        session = self.hunts.session(user_id)
        message = interaction.message
        if session is None or session.paused or session.finished or (message and message.id != session.message_id):
            await self._error(interaction, "hunt_over")
            return
        if not await self._ack(interaction):  # confirma antes de esperar a vez (outro clique, turno automático)
            return
        async with session.lock:
            if session.finished or session.paused:
                await self._error(interaction, "hunt_over")
                return
            color = await self.bot.person_color(user_id)
            if command == "compact":
                await self.hunts.set_compact(session, not session.compact)
                await self._edit(interaction, self._view(session, color))
                return
            if command.startswith("mode:"):
                session.mode = command.removeprefix("mode:")
                session.confirm_giveup = False
                await self._edit(interaction, self._view(session, color))
                return
            if command == "pause":
                self._stop_clock(user_id)
                await self.hunts.pause(session)
                await self._edit(interaction, self._view(session, color, final="paused"))
                return
            if command == "giveup":
                session.confirm_giveup = True
                await self._edit(interaction, self._view(session, color))
                return
            if command == "giveup:confirm":
                await self._edit(interaction, self._view(session, color, final="gave_up"))
                await self._finish(session, "desistencia")
                return
            if command.startswith("action:"):
                session.confirm_giveup = False
                try:
                    await self.hunts.act(session, command.removeprefix("action:"))
                except (EngineError, HuntingError):
                    await self._error(interaction, "action_invalid")
                    return
                if session.finished:
                    result = self.hunts.result_of(session)
                    await self._edit(interaction, self._view(session, color, final=FINAL_SCREENS[result]))
                    await self._finish(session, result)
                    return
                self._start_clock(session)
                await self._edit(interaction, self._view(session, color))

    # --- fim da caçada -------------------------------------------------------------------------

    async def _finish(self, session: HuntSession, result: str) -> None:
        """Recompensas, resumo na thread, XP de perfil e o fechamento da thread em 5 minutos."""

        self._stop_clock(session.user_id)
        try:
            outcome = await self.hunts.finish(session, result)
        except Exception:
            log.exception("Não consegui encerrar a caçada de %s", session.user_id)
            return

        thread = await self._thread(session)
        if thread is None:
            return
        trial = outcome.trial
        between = trial is not None and trial.state == "intervalo"
        close_at = 0 if between else await self.hunts.schedule_close(thread.id)
        color = await self.bot.person_color(session.user_id)
        if trial is not None and trial.state == "perdida" and outcome.turns == 0:
            # A trial acabou no intervalo (desistência ou 24 h parada): não houve luta nova.
            lines = [self.texts.get("hunt.trial.lost_break", n=trial.number, luta=trial.stage + 1)]
            if outcome.cooldown_until is not None:
                lines.append(self.texts.get("hunt.summary.cooldown",
                                            quando=f"<t:{int(outcome.cooldown_until.timestamp())}:R>"))
            lines.append(self.texts.get("hunt.summary.closing", quando=f"<t:{close_at}:R>"))
            blocks = ["\n".join(lines)]
        else:
            blocks = tx.summary_blocks(
                self.texts, self.bot.hunting_catalog, session, outcome, close_at, self.bot.hunting.emojis
            )
        try:
            await thread.send(view=HuntSummaryView(blocks, color))
        except discord.HTTPException:
            log.warning("Não consegui mandar o resumo da caçada de %s", session.user_id)

        if outcome.promoted_to:
            await self._announce_promotion(session, outcome)
        if between:
            try:
                await self._post_break(session, thread)
            except discord.HTTPException:
                log.warning("Não consegui mandar o intervalo da trial de %s", session.user_id)
        if trial is not None and trial.state == "completa" and trial.first:
            await self._announce_trial(session, trial)

        if outcome.social_xp:
            try:
                progress = await self.bot.profiles.add_xp(session.user_id, outcome.social_xp)
            except Exception:
                log.exception("Não consegui dar o XP de perfil da caçada de %s", session.user_id)
                return
            await self.bot.handle_level_up(
                session.user_id, progress, member=await self._member(session.user_id), channel=thread
            )

    async def _announce_trial(self, session: HuntSession, trial) -> None:
        channel = self.bot.hunt_channel
        if channel is None:
            return
        icons = self.bot.hunting.emojis
        text = self.texts.get(
            "hunt.trial.announce",
            icone=ht.icon_prefix(icons.icon(ic.badge(rules.TRIALS[trial.number].badge))),
            membro=f"<@{session.user_id}>",
            n=trial.number,
            nota=ic.grade_stars(icons, trial.final_grade),
        )
        try:
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            log.warning("Não consegui anunciar a Hunter Trial de %s", session.user_id)

    async def _announce_promotion(self, session: HuntSession, outcome) -> None:
        channel = self.bot.hunt_channel
        if channel is None:
            return
        text = self.texts.get(
            "hunt.promotion.announce",
            icone=ht.icon_prefix(self.bot.hunting.emojis.icon(ic.TROPHY)),
            membro=f"<@{session.user_id}>",
            chefe=session.combat.monster.name,
            arma=session.weapon_name or "?",
            turnos=outcome.turns,
            tier=ht.tier_text(self.texts, outcome.promoted_to),
        )
        try:
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            log.warning("Não consegui anunciar a promoção de %s", session.user_id)

    # --- turno automático ----------------------------------------------------------------------

    async def _turn_timer(self, user_id: int, turn: int) -> None:
        try:
            await asyncio.sleep(TURN_SECONDS)
        except asyncio.CancelledError:
            return
        session = self.hunts.session(user_id)
        if session is None or session.paused or session.finished or session.combat.turn != turn:
            return
        async with session.lock:
            if session.combat.turn != turn or session.paused or session.finished:
                return
            try:
                await self.hunts.act(session, "", timeout=True)
            except (EngineError, HuntingError):
                log.exception("Turno automático falhou")
                return
            color = await self.bot.person_color(user_id)
            result = ""
            if session.finished:
                result = self.hunts.result_of(session)
                self._timers.pop(user_id, None)
                view = self._view(session, color, final=FINAL_SCREENS[result])
            elif self.hunts.should_auto_pause(session):
                self._timers.pop(user_id, None)
                await self.hunts.pause(session)
                view = self._view(session, color, final="paused")
            else:
                self._start_clock(session)
                view = self._view(session, color)
            message = self._message(session)
            if message is not None:
                try:
                    await message.edit(view=view)
                except discord.HTTPException:
                    log.warning("Não consegui atualizar a tela da caçada de %s", user_id)
            if result:
                await self._finish(session, result)

    # --- reinício ------------------------------------------------------------------------------

    async def _restore(self) -> None:
        """Quando o bot liga: as caçadas do banco voltam, e as que estavam rodando ganham 45 s cheios."""

        await self.bot.wait_until_ready()
        try:
            sessions = await self.hunts.restore()
        except Exception:
            log.exception("Não consegui recuperar as caçadas do banco")
            return
        for session in sessions:
            if session.between:  # intervalo da trial: reconecta os botões da mensagem que já existe
                message = self._message(session)
                if message is not None:
                    color = await self.bot.person_color(session.user_id)
                    try:
                        await message.edit(view=self._break_view(session, color))
                    except discord.HTTPException:
                        log.warning("Não consegui reconectar o intervalo da trial de %s", session.user_id)
                continue
            if session.paused or session.finished:
                continue
            async with session.lock:
                self._start_clock(session)
                color = await self.bot.person_color(session.user_id)
                message = self._message(session)
                edited = False
                if message is not None:
                    try:
                        await message.edit(view=self._view(session, color))
                        edited = True
                    except discord.HTTPException:
                        pass
                if not edited:
                    thread = await self._thread(session)
                    if thread is None:
                        log.warning("A thread da caçada de %s sumiu; a caçada fica pausada.", session.user_id)
                        self._stop_clock(session.user_id)
                        await self.hunts.pause(session)
                        continue
                    await self._post(session, thread)
        if sessions:
            log.info("%d caçada(s) recuperada(s) do banco.", len(sessions))

    # --- checagem de cada minuto ---------------------------------------------------------------

    @tasks.loop(minutes=1)
    async def maintenance(self) -> None:
        try:
            for session in await self.hunts.expired():
                async with session.lock:
                    if session.between:
                        message = self._message(session)
                        if message is not None:
                            color = await self.bot.person_color(session.user_id)
                            try:
                                await message.edit(view=self._break_view(session, color, final="expired"))
                            except discord.HTTPException:
                                pass
                        await self._finish(session, "expirada")
                        continue
                    if not session.paused or session.finished:
                        continue
                    message = self._message(session)
                    if message is not None:
                        color = await self.bot.person_color(session.user_id)
                        session.combat.result = "derrota"
                        try:
                            await message.edit(view=self._view(session, color, final="expired"))
                        except discord.HTTPException:
                            pass
                    await self._finish(session, "expirada")
        except Exception:
            log.exception("Falha ao encerrar caçadas pausadas vencidas.")

        try:
            for thread_id in await self.hunts.due_closes():
                await self._close_thread(thread_id)
        except Exception:
            log.exception("Falha ao fechar threads de caçada.")

        if time.time() - self._last_purge >= PURGE_EVERY_SECONDS:
            self._last_purge = time.time()
            try:
                removed = await self.hunts.purge_history()
                if removed:
                    log.info("%d caçada(s) antigas saíram do histórico detalhado.", removed)
            except Exception:
                log.exception("Falha ao limpar o histórico de caçadas.")

    @maintenance.before_loop
    async def _before_maintenance(self) -> None:
        await self.bot.wait_until_ready()

    async def _close_thread(self, thread_id: int) -> None:
        """Tranca e arquiva. Sem a permissão de gerenciar tópicos, pelo menos arquiva."""

        try:
            thread = self.bot.get_channel(thread_id) or await self.bot.fetch_channel(thread_id)
        except discord.NotFound:
            await self.hunts.closed(thread_id)
            return
        except discord.HTTPException:
            return  # tenta de novo no próximo minuto
        try:
            await thread.edit(locked=True, archived=True)
        except discord.Forbidden:
            log.warning("Sem permissão para trancar a thread %s; só arquivando.", thread_id)
            try:
                await thread.edit(archived=True)
            except discord.HTTPException:
                log.warning("Também não consegui arquivar a thread %s.", thread_id)
        except discord.NotFound:
            pass
        except discord.HTTPException:
            return
        await self.hunts.closed(thread_id)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(HuntCog(bot))
