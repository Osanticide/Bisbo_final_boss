"""Módulo de AFK (pilar de administração) — entrega 3.

Move para o canal AFK, sem avisar:
- quem está sozinho na call há 2 horas;
- quem está mutado ou ensurdecido há 30 minutos.

"Sem falar por 30 minutos" é coberto pelo próprio Discord
(Configurações do servidor → Visão geral → Tempo limite de inatividade).

O bot precisa da permissão "Mover membros".
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord.ext import commands, tasks

from bisbo.admin.afk_watcher import AfkReason, AfkWatcher, is_silenced

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

# A cada quantos segundos o bot confere quem passou do limite.
CHECK_SECONDS = 60


class AfkCog(commands.Cog):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        self.watcher = AfkWatcher()
        self._missing_permission_logged = False

    async def cog_load(self) -> None:
        self.check_loop.start()

    async def cog_unload(self) -> None:
        self.check_loop.cancel()

    # --- avaliação das calls ----------------------------------------------------

    def _watched_channels(self) -> list[discord.abc.GuildChannel]:
        guild = self.bot.guild
        afk = self.bot.afk_channel
        if guild is None or afk is None:
            return []
        return [
            channel
            for channel in (*guild.voice_channels, *guild.stage_channels)
            if channel.id != afk.id
        ]

    def _observe_channel(self, channel: discord.abc.GuildChannel) -> None:
        humans = [member for member in channel.members if not member.bot]
        alone = len(humans) == 1

        for member in humans:
            voice = member.voice
            silenced = voice is not None and is_silenced(
                self_mute=voice.self_mute,
                mute=voice.mute,
                self_deaf=voice.self_deaf,
                deaf=voice.deaf,
            )
            self.watcher.observe(member.id, alone=alone, silenced=silenced)

    def _observe_all(self) -> None:
        watched = self._watched_channels()
        present = {m.id for channel in watched for m in channel.members if not m.bot}

        for channel in watched:
            self._observe_channel(channel)

        # Segurança: quem não está mais em nenhuma call vigiada sai da lista
        # (por exemplo, se o bot perdeu algum evento durante uma reconexão).
        for user_id in self.watcher.tracked_users - present:
            self.watcher.forget(user_id)

    # --- eventos ----------------------------------------------------------------

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        self.watcher.clear()
        self._observe_all()

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if member.guild.id != self.bot.config.guild_id:
            return

        afk = self.bot.afk_channel
        if afk is None:
            return

        if not member.bot and (after.channel is None or after.channel.id == afk.id):
            self.watcher.forget(member.id)

        # Reavalia as calls envolvidas: alguém entrar zera o "sozinho" de quem
        # estava lá; desmutar zera o "mutado".
        for channel in {before.channel, after.channel}:
            if channel is not None and channel.id != afk.id:
                self._observe_channel(channel)

    # --- verificação periódica ----------------------------------------------------

    @tasks.loop(seconds=CHECK_SECONDS)
    async def check_loop(self) -> None:
        guild = self.bot.guild
        afk = self.bot.afk_channel
        if guild is None or afk is None:
            return

        self._observe_all()

        for user_id, reason in self.watcher.due().items():
            self.watcher.forget(user_id)
            member = guild.get_member(user_id)
            if member is None or member.voice is None or member.voice.channel is None:
                continue
            if member.voice.channel.id == afk.id:
                continue
            await self._move_to_afk(member, afk, reason)

    @check_loop.before_loop
    async def before_check_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def _move_to_afk(
        self, member: discord.Member, afk: discord.VoiceChannel, reason: AfkReason
    ) -> None:
        try:
            await member.move_to(afk, reason=f"AFK automático: {reason}")
        except discord.Forbidden:
            if not self._missing_permission_logged:
                log.error(
                    "Sem permissão para mover membros. Ative 'Mover membros' no cargo do bot "
                    "(e confira se ele enxerga o canal AFK)."
                )
                self._missing_permission_logged = True
        except discord.HTTPException:
            log.warning("Não consegui mover %s para o AFK.", member.id)
        else:
            log.info("%s movido para o AFK (%s).", member.id, reason)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(AfkCog(bot))
