"""/camp: o acampamento do Monster Hunting (forja, loja de itens, venda ao bot, Loja do bot
e mercado entre caçadores).

Só no canal de caçada e nas threads dele, como o /hunter. A tela é só de quem usou.
A manutenção (de minuto em minuto) devolve os anúncios vencidos do mercado, avisa o vendedor
por mensagem direta e, uma vez por dia à 0h de Brasília, recalcula os preços pela procura.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bisbo.hunting.service import HuntingError
from bisbo.ui import camp_text as ct
from bisbo.ui.camp_views import CampView, banner_file, error_text
from bisbo.ui.embeds import error_embed, warning_embed

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)


class CampCog(commands.Cog):
    def __init__(self, bot: BisboBot):
        self.bot = bot
        self.market_maintenance.start()

    def cog_unload(self) -> None:
        self.market_maintenance.cancel()

    async def _dm(self, user_id: int, text: str) -> None:
        """Mensagem direta; quem não aceita mensagem de bots do servidor só fica sem o aviso."""

        try:
            user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
            await user.send(text)
        except Exception:  # noqa: BLE001 — aviso é extra; a venda já aconteceu
            log.info("Não consegui mandar mensagem direta para %s.", user_id)

    async def _announce(self, text: str) -> None:
        """Aviso público no canal de caçada (equipamento rank 3 forjado)."""

        channel = self.bot.hunt_channel
        if channel is None:
            return
        try:
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            log.warning("Não consegui mandar o anúncio no canal de caçada.")

    def _name_of(self, guild: discord.Guild | None):
        def name_of(user_id: int) -> str | None:
            member = guild.get_member(user_id) if guild else None
            return member.display_name if member else None

        return name_of

    @tasks.loop(minutes=1)
    async def market_maintenance(self) -> None:
        try:
            await self.bot.prices.run_daily()
        except Exception:  # tenta de novo no próximo minuto (log.exception mostra o erro)
            log.exception("Falha ao recalcular os preços do dia.")
        try:
            returned = await self.bot.market.expire()
        except Exception:  # tenta de novo no próximo minuto (log.exception mostra o erro)
            log.exception("Falha ao devolver anúncios vencidos do mercado.")
            return
        for item in returned:
            await self._dm(item.seller_id, ct.dm_expired(self.texts, item))

    @market_maintenance.before_loop
    async def _before_maintenance(self) -> None:
        await self.bot.wait_until_ready()

    @property
    def texts(self):
        return self.bot.texts

    async def _guard(self, interaction: discord.Interaction) -> bool:
        """Só no canal de caçada e nas threads dele."""

        channel_id = self.bot.config.hunt_channel_id
        if channel_id is None:
            text = self.texts.get("hunting.channel.unset")
        elif interaction.channel_id == channel_id or getattr(interaction.channel, "parent_id", None) == channel_id:
            return True
        else:
            text = self.texts.get("hunting.channel.wrong", canal=f"<#{channel_id}>")
        await interaction.response.send_message(
            embed=warning_embed(self.texts, text, title=self.texts.get("camp.errors.title")), ephemeral=True
        )
        return False

    @app_commands.command(name="camp", description="Monster Hunting: o acampamento (forja, lojas, venda e mercado).")
    async def camp(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            sheet = await self.bot.hunting.sheet(user_id)
        except HuntingError as error:
            await interaction.response.send_message(
                embed=error_embed(self.texts, error_text(self.texts, error), title=self.texts.get("camp.errors.title")),
                ephemeral=True,
            )
            return

        file = banner_file()
        view = CampView(
            self.texts,
            user_id,
            await self.bot.person_color(user_id),
            self.bot.camp,
            self.bot.hunting,
            self.bot.hunting.emojis,
            header=ct.menu_header(self.texts, sheet),
            balance=await self.bot.camp.balance(user_id),
            has_banner=file is not None,
            market=self.bot.market,
            name_of=self._name_of(interaction.guild),
            notify=self._dm,
            prices=self.bot.prices,
            announce=self._announce,
        )
        kwargs = {"file": file} if file else {}
        await interaction.response.send_message(view=view, ephemeral=True, **kwargs)
        view.message = await interaction.original_response()


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(CampCog(bot))
