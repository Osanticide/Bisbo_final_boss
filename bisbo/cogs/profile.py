"""Módulo de perfil.

Entrega 1:
- Cria perfis automaticamente: primeira mensagem, primeiro comando,
  entrada no servidor e /perfil ver em alguém que ainda não tem perfil.
- Marca quem saiu do servidor (o perfil fica guardado).
- Conta estatísticas: mensagens válidas e tempo em call.
- Comando /perfil ver.

Entrega 2:
- XP por mensagem (10 XP a cada 5 mensagens válidas).
- Aviso de nível novo em embed, no canal da mensagem, notificando a pessoa.

Entrega 3:
- XP por call (22 XP a cada 10 minutos acumulados).
- O canal AFK não conta: nem XP, nem tempo em call.
- Aviso de nível ganho em call no canal LEVEL_UP_CHANNEL_ID.

Entrega 4:
- /perfil bio abre um formulário com a bio atual (até 100 caracteres;
  vazio apaga). Quebras de linha, links e formatação são permitidos.

Entrega 5C:
- /perfil loja ganha a categoria Cores (paleta + cor livre).
- /perfil cor: lista as suas cores (pública); com numero: N usa a cor,
  numero: 0 volta para a cor padrão.
- Regra do bot: os embeds da pessoa usam a cor de perfil dela.

Entrega 5B:
- /perfil loja: loja do perfil por categorias (por enquanto, Títulos).
- /perfil titulo: lista os seus títulos (pública); com numero: N equipa,
  numero: 0 tira o título.
- Títulos de nível entram no inventário ao subir (e aparecem no aviso).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bisbo.catalog import Title
from bisbo.colors.rules import ColorError
from bisbo.colors.service import ColorService
from bisbo.profiles import rules
from bisbo.profiles.leveling import LevelProgress
from bisbo.profiles.service import ProfileService
from bisbo.profiles.voice_tracker import VoiceTracker
from bisbo.texts import Texts
from bisbo.titles.service import TitleError, TitleService
from bisbo.ui.bio_modal import BioModal
from bisbo.ui.color_embed import (
    LIST_PAGE_SIZE as COLOR_LIST_PAGE_SIZE,
    build_color_equip_embed,
    build_color_error_embed,
    build_color_list_embed,
)
from bisbo.ui.color_embed import page_count as color_page_count
from bisbo.ui.color_shop import ColorShopCategory
from bisbo.ui.embeds import person_color, success_embed, warning_embed
from bisbo.ui.paginator import Paginator
from bisbo.ui.shop import ShopHome
from bisbo.ui.title_embed import (
    LIST_PAGE_SIZE,
    build_equip_embed,
    build_title_error_embed,
    build_title_list_embed,
    page_count,
)
from bisbo.ui.title_shop import TitleShopCategory
from bisbo.ui.profile_embed import build_level_up_embed, build_profile_embed, level_up_fields

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

# A cada quantos segundos o tempo em call é gravado no banco.
VOICE_FLUSH_SECONDS = 60

# Tipos de mensagem que contam (mensagens de sistema ficam de fora).
REGULAR_MESSAGE_TYPES = (discord.MessageType.default, discord.MessageType.reply)


class ProfileCog(
    commands.GroupCog,
    group_name="perfil",
    group_description="Perfil dos membros do servidor.",
):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        self.voice = VoiceTracker()

    @property
    def service(self) -> ProfileService:
        return self.bot.profiles

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    @property
    def titles(self) -> TitleService:
        return self.bot.titles

    @property
    def colors(self) -> ColorService:
        return self.bot.colors

    def _is_our_guild(self, guild: discord.Guild | None) -> bool:
        return guild is not None and guild.id == self.bot.config.guild_id

    def _counts_voice(self, channel: discord.abc.Connectable | None) -> bool:
        """Estar neste canal de voz conta tempo e XP? (o AFK não conta)"""

        if channel is None:
            return False
        afk = self.bot.afk_channel
        return afk is None or channel.id != afk.id

    # --- ciclo de vida do módulo --------------------------------------------

    async def cog_load(self) -> None:
        self.voice_flush_loop.start()
        self.bot.add_shutdown_hook(self.flush_voice)

    async def cog_unload(self) -> None:
        self.voice_flush_loop.cancel()
        self.bot.remove_shutdown_hook(self.flush_voice)
        await self.flush_voice()

    # --- comandos -----------------------------------------------------------

    @app_commands.command(name="ver", description="Mostra o seu perfil ou o de outro membro.")
    @app_commands.describe(membro="Membro cujo perfil você quer ver (vazio = o seu).")
    async def view(
        self,
        interaction: discord.Interaction,
        membro: discord.Member | None = None,
    ) -> None:
        target = membro or interaction.user

        if not self.service.can_have_profile(user_id=target.id, is_bot=target.bot):
            await interaction.response.send_message(
                embed=warning_embed(
                    self.texts,
                    self.texts.get("profile.no_profile.description"),
                    title=self.texts.get("profile.no_profile.title"),
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        profile = await self.service.ensure(target.id)
        title = self.titles.catalog.get(profile.equipped_title)
        await interaction.followup.send(
            embed=build_profile_embed(self.texts, target, profile, title)
        )

    @app_commands.command(
        name="bio", description="Escreve ou edita a sua bio (deixe vazio para apagar)."
    )
    async def bio(self, interaction: discord.Interaction) -> None:
        profile = await self.service.ensure(interaction.user.id)
        await interaction.response.send_modal(BioModal(self.texts, profile.bio, self._save_bio))

    async def _save_bio(self, interaction: discord.Interaction, text: str) -> None:
        bio = await self.service.set_bio(interaction.user.id, text)

        if bio:
            embed = success_embed(
                self.texts.get("profile.bio.saved_title"),
                self.texts.get("profile.bio.saved_description", bio=bio),
            )
        else:
            embed = success_embed(
                self.texts.get("profile.bio.cleared_title"),
                self.texts.get("profile.bio.cleared_description"),
            )

        embed.color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="loja", description="Abre a loja do perfil.")
    async def shop(self, interaction: discord.Interaction) -> None:
        categories = [
            TitleShopCategory(self.texts, self.titles),
            ColorShopCategory(self.texts, self.colors),
        ]
        color = await self.bot.person_color(interaction.user.id)
        await ShopHome(self.texts, categories, color).start(interaction)

    @app_commands.command(
        name="titulo", description="Mostra os seus títulos, ou equipa um (0 tira o título)."
    )
    @app_commands.describe(numero="Número do título na sua lista (0 = ficar sem título).")
    async def title(
        self,
        interaction: discord.Interaction,
        numero: app_commands.Range[int, 0, 100000] | None = None,
    ) -> None:
        user = interaction.user

        if numero is not None:
            try:
                equipped = await self.titles.equip(user.id, numero)
            except TitleError as error:
                await interaction.response.send_message(
                    embed=build_title_error_embed(self.texts, error), ephemeral=True
                )
                return
            embed = build_equip_embed(self.texts, equipped)
            embed.color = await self.bot.person_color(user.id)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        owned = await self.titles.owned(user.id)
        profile = await self.service.ensure(user.id)
        total_pages = page_count(len(owned), LIST_PAGE_SIZE)
        color = person_color(profile.color)

        async def render(page: int) -> discord.Embed:
            embed = build_title_list_embed(self.texts, user, owned, profile.equipped_title, page)
            embed.color = color
            return embed

        # A lista é pública (todos veem), mas só quem abriu troca de página.
        await Paginator(owner_id=user.id, total_pages=total_pages, render=render).start(
            interaction, ephemeral=False
        )

    @app_commands.command(
        name="cor", description="Mostra as suas cores, ou usa uma (0 volta para a cor padrão)."
    )
    @app_commands.describe(numero="Número da cor na sua lista (0 = cor padrão do bot).")
    async def color(
        self,
        interaction: discord.Interaction,
        numero: app_commands.Range[int, 0, 100000] | None = None,
    ) -> None:
        user = interaction.user

        if numero is not None:
            try:
                chosen = await self.colors.equip(user.id, numero)
            except ColorError as error:
                await interaction.response.send_message(
                    embed=build_color_error_embed(self.texts, error), ephemeral=True
                )
                return
            # Já mostra a cor nova (ou a padrão) na barra do aviso.
            color = await self.bot.person_color(user.id)
            await interaction.response.send_message(
                embed=build_color_equip_embed(self.texts, chosen, color), ephemeral=True
            )
            return

        owned = await self.colors.owned(user.id)
        profile = await self.service.ensure(user.id)
        total_pages = color_page_count(len(owned), COLOR_LIST_PAGE_SIZE)
        color = person_color(profile.color)

        async def render(page: int) -> discord.Embed:
            return build_color_list_embed(self.texts, user, owned, profile.color, page, color)

        # A lista é pública (todos veem), mas só quem abriu troca de página.
        await Paginator(owner_id=user.id, total_pages=total_pages, render=render).start(
            interaction, ephemeral=False
        )

    # --- eventos ------------------------------------------------------------

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        # on_ready também roda quando o bot reconecta; tudo aqui pode repetir.
        guild = self.bot.guild
        if guild is None:
            return

        await self.service.ensure(self.service.bot_user_id)

        present = [
            member.id
            for member in guild.members
            if self.service.can_have_profile(user_id=member.id, is_bot=member.bot)
        ]
        changed = await self.service.sync_membership(present)
        if changed:
            log.info("Presença no servidor atualizada em %d perfil(is).", changed)

        in_voice = [
            member.id
            for channel in (*guild.voice_channels, *guild.stage_channels)
            if self._counts_voice(channel)
            for member in channel.members
            if rules.counts_activity(is_bot=member.bot)
        ]
        self.voice.resync(in_voice)
        log.info("%d membro(s) em call agora.", len(in_voice))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not self._is_our_guild(message.guild):
            return
        if message.webhook_id is not None or not rules.counts_activity(
            is_bot=message.author.bot
        ):
            return

        countable = rules.is_countable_message(
            content=message.content,
            attachment_count=len(message.attachments),
            is_regular=message.type in REGULAR_MESSAGE_TYPES,
        )

        if not countable:
            # Mesmo sem contar, a mensagem cria o perfil.
            await self.service.ensure(message.author.id)
            return

        progress = await self.service.add_message(message.author.id)
        if progress.levels_gained > 0:
            new_titles = await self.titles.grant_level_titles(message.author.id, progress.level)
            await self._announce_level_up(message.channel, message.author, progress, new_titles)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if not self._is_our_guild(member.guild):
            return
        if not rules.counts_activity(is_bot=member.bot):
            return

        was_counting = self._counts_voice(before.channel)
        is_counting = self._counts_voice(after.channel)

        # Mutar, ensurdecer ou trocar entre canais que contam não muda nada.
        # Entrar no AFK é como sair da call; sair do AFK é como entrar.
        if is_counting and not was_counting:
            self.voice.join(member.id)
        elif was_counting and not is_counting:
            self.voice.leave(member.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if not self._is_our_guild(member.guild):
            return
        if self.service.can_have_profile(user_id=member.id, is_bot=member.bot):
            await self.service.mark_joined(member.id)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if self._is_our_guild(member.guild):
            await self.service.mark_left(member.id)

    # --- aviso de nível novo -------------------------------------------------

    async def _announce_level_up(
        self,
        channel: discord.abc.Messageable,
        member: discord.abc.User,
        progress: LevelProgress,
        new_titles: list[Title] | None = None,
    ) -> None:
        # A menção vai no texto (fora do embed) para notificar a pessoa.
        content = self.texts.get("profile.level_up.content", **level_up_fields(member, progress))
        embed = build_level_up_embed(self.texts, member, progress, new_titles)
        embed.color = await self.bot.person_color(member.id)

        try:
            await channel.send(
                content=content,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[member]
                ),
            )
        except discord.HTTPException:
            log.warning("Não consegui enviar o aviso de nível de %s.", member.id)

    # --- gravação do tempo em call ------------------------------------------

    @tasks.loop(seconds=VOICE_FLUSH_SECONDS)
    async def voice_flush_loop(self) -> None:
        await self.flush_voice()

    @voice_flush_loop.before_loop
    async def before_voice_flush_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def flush_voice(self) -> None:
        """Grava o tempo em call acumulado, dá o XP e avisa quem subiu de nível."""

        for user_id, seconds in self.voice.collect().items():
            try:
                progress = await self.service.add_voice_time(user_id, seconds)
            except Exception:
                self.voice.restore({user_id: seconds})
                log.exception(
                    "Falha ao gravar tempo em call de %s; tento de novo no próximo ciclo.",
                    user_id,
                )
                continue

            if progress.levels_gained > 0:
                # O título entra no inventário mesmo que o aviso não possa ser enviado.
                new_titles = await self.titles.grant_level_titles(user_id, progress.level)
                await self._announce_voice_level_up(user_id, progress, new_titles)

    async def _announce_voice_level_up(
        self, user_id: int, progress: LevelProgress, new_titles: list[Title]
    ) -> None:
        channel = self.bot.level_up_channel
        guild = self.bot.guild
        if channel is None or guild is None:
            return

        member = guild.get_member(user_id)
        if member is None:
            return

        await self._announce_level_up(channel, member, progress, new_titles)


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(ProfileCog(bot))
