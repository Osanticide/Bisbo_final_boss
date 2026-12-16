"""Monster Hunting — entrega MH2b: a caçada no Discord.

/hunt start regiao tier   sorteia o monstro, abre uma thread e começa a luta
/hunt continue            volta para a caçada pausada

A luta é uma mensagem só na thread, que se atualiza a cada turno (bisbo/ui/hunt_views.py).
Cada turno tem 45 segundos; sem resposta, o bot usa a evasão do estilo da arma, e 3
turnos seguidos sem resposta pausam a caçada. No MH2b as caçadas ficam na memória:
drops, XP, banco e o resumo final chegam no MH2c.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.hunting.engine import EngineError
from bisbo.hunting.hunts import REGIONS, TURN_SECONDS, HuntManager, HuntSession, render_path
from bisbo.hunting.service import HuntingError
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui.embeds import error_embed, warning_embed
from bisbo.ui.hunt_views import RENDER_NAME, HuntView

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

THREAD_ARCHIVE_MINUTES = 60


class HuntCog(commands.Cog):
    hunt = app_commands.Group(name="hunt", description="Monster Hunting: caçadas.", guild_only=True)

    def __init__(self, bot: BisboBot):
        self.bot = bot
        self._timers: dict[int, asyncio.Task] = {}
        self._messages: dict[int, discord.Message] = {}

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    @property
    def hunts(self) -> HuntManager:
        return self.bot.hunts

    def cog_unload(self) -> None:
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

    async def _error(self, interaction: discord.Interaction, key: str, **fields) -> None:
        embed = error_embed(self.texts, self._error_text(key, fields), title=self.texts.get("hunting.errors.title"))
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    def _view(self, session: HuntSession, color: discord.Color, *, final: str = "") -> HuntView:
        return HuntView(
            self.texts,
            self.bot.hunting_catalog,
            session,
            color,
            f"<@{session.user_id}>",
            None if final else self._on_button,
            deadline=session.deadline or None,
            has_render=render_path(session.monster_key).exists(),
            final=final,
            confirm_giveup=session.confirm_giveup,
        )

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
        try:
            session = await self.hunts.start(user.id, regiao, tier)
        except HuntingError as error:
            await self._error(interaction, error.key, **error.fields)
            return

        sheet = await self.bot.hunting.sheet(user.id)
        weapon = sheet.weapon
        session.hunter_name = user.display_name
        session.weapon_name = ht.plain_name(self.texts, weapon.name, weapon.monster) if weapon else ""

        channel = self.bot.hunt_channel
        if channel is None:
            self.hunts.end(user.id)
            await self._warn(interaction, self.texts.get("hunting.channel.unset"))
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        name = self.texts.get("hunt.start.thread", monstro=session.combat.monster.name, nome=user.display_name)
        try:
            thread = await channel.create_thread(
                name=name[:100], type=discord.ChannelType.public_thread, auto_archive_duration=THREAD_ARCHIVE_MINUTES
            )
        except discord.HTTPException:
            log.exception("Não consegui criar a thread da caçada")
            self.hunts.end(user.id)
            await interaction.followup.send(self._error_text("action_invalid", {}), ephemeral=True)
            return
        session.thread_id = thread.id
        await self._post(session, thread, user.id)
        await interaction.followup.send(self.texts.get("hunt.start.started", thread=thread.mention), ephemeral=True)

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

    async def _post(self, session: HuntSession, thread: discord.abc.Messageable, user_id: int) -> None:
        self._start_clock(session)
        color = await self.bot.person_color(user_id)
        view = self._view(session, color)
        path = render_path(session.monster_key)
        kwargs = {"view": view}
        if path.exists():
            kwargs["file"] = discord.File(path, filename=RENDER_NAME)
        message = await thread.send(**kwargs, allowed_mentions=discord.AllowedMentions(users=True))
        session.message_id = message.id
        self._messages[user_id] = message

    # --- /hunt continue ------------------------------------------------------------------------

    @hunt.command(name="continue", description="Volta para a sua caçada pausada.")
    async def hunt_continue(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        session = self.hunts.session(interaction.user.id)
        if session is None or not session.paused or session.finished:
            await self._error(interaction, "no_hunt")
            return
        thread = self.bot.get_channel(session.thread_id) if session.thread_id else None
        if thread is None and session.thread_id:
            try:
                thread = await self.bot.fetch_channel(session.thread_id)
            except discord.HTTPException:
                thread = None
        if thread is None:
            thread = interaction.channel
        await interaction.response.defer(ephemeral=True, thinking=True)
        session.paused = False
        session.timeouts = 0
        session.mode = "main"
        await self._post(session, thread, interaction.user.id)
        await interaction.followup.send(self.texts.get("hunt.start.started", thread=thread.mention), ephemeral=True)

    # --- botões --------------------------------------------------------------------------------

    async def _on_button(self, interaction: discord.Interaction, command: str) -> None:
        user_id = interaction.user.id
        session = self.hunts.session(user_id)
        message = interaction.message
        if session is None or session.paused or session.finished or (message and message.id != session.message_id):
            await self._error(interaction, "hunt_over")
            return
        async with session.lock:
            color = await self.bot.person_color(user_id)
            if command.startswith("mode:"):
                session.mode = command.removeprefix("mode:")
                session.confirm_giveup = False
                await interaction.response.edit_message(view=self._view(session, color))
                return
            if command == "pause":
                session.paused = True
                session.confirm_giveup = False
                self._stop_clock(user_id)
                await interaction.response.edit_message(view=self._view(session, color, final="paused"))
                return
            if command == "giveup":
                session.confirm_giveup = True
                await interaction.response.edit_message(view=self._view(session, color))
                return
            if command == "giveup:confirm":
                self.hunts.give_up(session)
                await interaction.response.edit_message(view=self._view(session, color, final="gave_up"))
                self._finish(session)
                return
            if command.startswith("action:"):
                session.confirm_giveup = False
                try:
                    self.hunts.act(session, command.removeprefix("action:"))
                except (EngineError, HuntingError):
                    await self._error(interaction, "action_invalid")
                    return
                if session.finished:
                    kind = "victory" if session.combat.result == "vitoria" else "defeat"
                    await interaction.response.edit_message(view=self._view(session, color, final=kind))
                    self._finish(session)
                    return
                self._start_clock(session)
                await interaction.response.edit_message(view=self._view(session, color))

    def _finish(self, session: HuntSession) -> None:
        """No MH2b só encerra; drops, XP e o resumo com a thread trancada chegam no MH2c."""

        self._stop_clock(session.user_id)
        self._messages.pop(session.user_id, None)
        self.hunts.end(session.user_id)

    async def _turn_timer(self, user_id: int, turn: int) -> None:
        try:
            await asyncio.sleep(TURN_SECONDS)
        except asyncio.CancelledError:
            return
        session = self.hunts.session(user_id)
        if session is None or session.paused or session.finished or session.combat.turn != turn:
            return
        message = self._messages.get(user_id)
        async with session.lock:
            if session.combat.turn != turn or session.paused:
                return
            try:
                self.hunts.act(session, "", timeout=True)
            except (EngineError, HuntingError):
                log.exception("Turno automático falhou")
                return
            color = await self.bot.person_color(user_id)
            if session.finished:
                kind = "victory" if session.combat.result == "vitoria" else "defeat"
                view = self._view(session, color, final=kind)
                self._finish(session)
            elif self.hunts.should_auto_pause(session):
                session.paused = True
                self._timers.pop(user_id, None)
                view = self._view(session, color, final="paused")
            else:
                self._start_clock(session)
                view = self._view(session, color)
            if message is not None:
                try:
                    await message.edit(view=view)
                except discord.HTTPException:
                    log.warning("Não consegui atualizar a tela da caçada de %s", user_id)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(HuntCog(bot))
