"""Monster Hunting — entrega MH1: o caçador.

/hunter profile create         cria a ficha (tela de seleção da arma inicial)
/hunter profile view [membro]  mostra a ficha (pública)
/hunter inventory              equipamentos, materiais e itens (só quem usou vê)
/hunter equip                  equipa uma arma ou armadura que você tem
/hunter bag add|remove|view    monta a bolsa da caçada
/hunter test ...               comandos de teste, só o dono do bot

Tudo funciona só no canal de caçada (HUNT_CHANNEL_ID) e nas threads dele.
A caçada em si (/hunt) chega na MH2; a forja e a loja (/camp), na MH3.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.economy.money import EconomyError, format_money
from bisbo.hunting.service import HuntingError, HuntingService
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui.economy_embed import build_economy_error_embed
from bisbo.ui.embeds import error_embed, warning_embed
from bisbo.ui.hunting_views import (
    CreateHunterView,
    InventoryView,
    lines_view,
    notice_view,
    sheet_view,
)

if TYPE_CHECKING:
    from bisbo.bot import BisboBot

log = logging.getLogger(__name__)

AUTOCOMPLETE_LIMIT = 25


class HuntingCog(commands.Cog):
    hunter = app_commands.Group(
        name="hunter",
        description="Monster Hunting: sua ficha de caçador, inventário e bolsa.",
        guild_only=True,
    )
    profile = app_commands.Group(name="profile", description="Ficha de caçador.", parent=hunter)
    bag = app_commands.Group(name="bag", description="O que você leva em cada caçada.", parent=hunter)
    test = app_commands.Group(
        name="test", description="[Testes] Só o dono do bot pode usar.", parent=hunter
    )

    def __init__(self, bot: BisboBot):
        self.bot = bot

    @property
    def hunting(self) -> HuntingService:
        return self.bot.hunting

    @property
    def texts(self) -> Texts:
        return self.bot.texts

    # --- apoio ---------------------------------------------------------------------------------

    async def _guard(self, interaction: discord.Interaction) -> bool:
        """Só no canal de caçada e nas threads dele."""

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

    def _error_embed(self, error: HuntingError) -> discord.Embed:
        fields = {"nome": "", "limite": ""}
        fields.update({key: value for key, value in error.fields.items() if key in fields})
        return error_embed(
            self.texts,
            self.texts.get(f"hunting.errors.{error.key}", **fields),
            title=self.texts.get("hunting.errors.title"),
        )

    async def _error(self, interaction: discord.Interaction, error: HuntingError) -> None:
        await interaction.response.send_message(embed=self._error_embed(error), ephemeral=True)

    async def _notice(
        self, interaction: discord.Interaction, text: str, *, ephemeral: bool = True
    ) -> None:
        color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(
            view=notice_view(self.texts, color, text), ephemeral=ephemeral
        )

    async def _owner_only(self, interaction: discord.Interaction) -> bool:
        if await self.bot.is_owner(interaction.user):
            return True
        await self._warn(interaction, self.texts.get("hunting.test.not_owner"))
        return False

    # --- /hunter profile -----------------------------------------------------------------------

    @profile.command(name="create", description="Cria a sua ficha de caçador e escolhe a arma inicial.")
    async def profile_create(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user = interaction.user
        if await self.hunting.get_hunter(user.id) is not None:
            await self._error(interaction, HuntingError("already_hunter"))
            return

        color = await self.bot.person_color(user.id)

        async def confirm(component: discord.Interaction, type_key: str) -> None:
            try:
                sheet = await self.hunting.create(user.id, type_key)
            except HuntingError as error:
                await component.response.edit_message(
                    view=notice_view(self.texts, color, self._error_embed(error).description or "")
                )
                return

            await component.response.defer()
            try:
                await component.delete_original_response()
            except discord.HTTPException:
                pass
            headline = self.texts.get(
                "hunting.create.created",
                membro=user.mention,
                nome=user.display_name,
                arma=sheet.weapon.name if sheet.weapon else "",
            )
            await component.followup.send(
                view=sheet_view(self.texts, color, sheet, user, headline=headline),
                allowed_mentions=discord.AllowedMentions.none(),
            )

        view = CreateHunterView(self.texts, self.hunting.catalog, user.id, color, confirm)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    @profile.command(name="view", description="Mostra a ficha de caçador (sua ou de outro membro).")
    @app_commands.describe(membro="De quem é a ficha (deixe vazio para ver a sua).")
    async def profile_view(
        self, interaction: discord.Interaction, membro: discord.Member | None = None
    ) -> None:
        if not await self._guard(interaction):
            return
        target = membro or interaction.user
        try:
            sheet = await self.hunting.sheet(target.id)
        except HuntingError as error:
            if target.id != interaction.user.id:
                error = HuntingError("member_no_hunter", nome=target.display_name)
            await self._error(interaction, error)
            return

        color = await self.bot.person_color(target.id)
        await interaction.response.send_message(
            view=sheet_view(self.texts, color, sheet, target),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    # --- /hunter inventory e equip -------------------------------------------------------------

    @hunter.command(name="inventory", description="Seus equipamentos, materiais e itens.")
    async def inventory(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        user_id = interaction.user.id
        try:
            equipment = await self.hunting.equipment_lines(user_id)
            materials = await self.hunting.stock_lines(user_id, materials=True)
            items = await self.hunting.stock_lines(user_id, materials=False)
        except HuntingError as error:
            await self._error(interaction, error)
            return

        tabs = {
            "equipment": ht.equipment_lines(self.texts, equipment),
            "materials": ht.stock_lines(self.texts, materials, materials=True),
            "items": ht.stock_lines(self.texts, items, materials=False),
        }
        color = await self.bot.person_color(user_id)
        view = InventoryView(self.texts, user_id, color, tabs)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    @hunter.command(name="equip", description="Equipa uma arma ou armadura que você tem.")
    @app_commands.describe(equipamento="Comece a digitar o nome; as sugestões mostram o que você tem.")
    async def equip(self, interaction: discord.Interaction, equipamento: str) -> None:
        if not await self._guard(interaction):
            return
        try:
            equipment_id = int(equipamento)
        except ValueError:
            await self._error(interaction, HuntingError("unknown_equipment"))
            return
        try:
            line = await self.hunting.equip(interaction.user.id, equipment_id)
        except HuntingError as error:
            await self._error(interaction, error)
            return
        await self._notice(
            interaction,
            self.texts.get(
                "hunting.equip.done", nome=line.name, detalhe=ht.equipment_detail(self.texts, line)
            ),
        )

    @equip.autocomplete("equipamento")
    async def equip_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for line in await self.hunting.equip_choices(interaction.user.id):
            label = f"{line.name} · {ht.equipment_detail(self.texts, line)}"
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label[:100], value=str(line.equipment.id)))
            if len(choices) >= AUTOCOMPLETE_LIMIT:
                break
        return choices

    # --- /hunter bag ---------------------------------------------------------------------------

    async def _item_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        return [
            app_commands.Choice(
                name=self.texts.get("hunting.bag.choice", nome=item.name, limite=item.bag_limit)[:100],
                value=item.key,
            )
            for item in self.hunting.bag_items()
            if not query or query in item.name.lower()
        ][:AUTOCOMPLETE_LIMIT]

    @bag.command(name="add", description="Põe um item na bolsa (até o limite por caçada).")
    @app_commands.describe(item="Qual item.", quantidade="Quantos (padrão: 1).")
    @app_commands.autocomplete(item=_item_autocomplete)
    async def bag_add(
        self,
        interaction: discord.Interaction,
        item: str,
        quantidade: app_commands.Range[int, 1, 10] = 1,
    ) -> None:
        if not await self._guard(interaction):
            return
        try:
            line = await self.hunting.bag_add(interaction.user.id, item, quantidade)
        except HuntingError as error:
            await self._error(interaction, error)
            return
        await self._notice(interaction, self.texts.get("hunting.bag.added", **ht.bag_fields(line)))

    @bag.command(name="remove", description="Tira um item da bolsa.")
    @app_commands.describe(item="Qual item.", quantidade="Quantos (vazio: tira todos).")
    @app_commands.autocomplete(item=_item_autocomplete)
    async def bag_remove(
        self,
        interaction: discord.Interaction,
        item: str,
        quantidade: Optional[app_commands.Range[int, 1, 10]] = None,
    ) -> None:
        if not await self._guard(interaction):
            return
        try:
            line = await self.hunting.bag_remove(interaction.user.id, item, quantidade)
        except HuntingError as error:
            await self._error(interaction, error)
            return
        await self._notice(interaction, self.texts.get("hunting.bag.removed", **ht.bag_fields(line)))

    @bag.command(name="view", description="Mostra a sua bolsa e o estoque de cada item.")
    async def bag_view(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        try:
            lines = await self.hunting.bag_lines(interaction.user.id)
        except HuntingError as error:
            await self._error(interaction, error)
            return
        color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(
            view=lines_view(
                self.texts,
                color,
                self.texts.get("hunting.bag.title"),
                [ht.bag_line(self.texts, line) for line in lines],
                intro=self.texts.get("hunting.bag.description"),
            ),
            ephemeral=True,
        )

    # --- /hunter test (só o dono do bot) -------------------------------------------------------

    def _who(self, member: discord.Member) -> dict[str, str]:
        return {"membro": member.mention, "nome": member.display_name}

    @test.command(name="give-cp", description="[Testes] Dá CP na carteira de um membro.")
    @app_commands.describe(membro="Quem recebe.", valor="Quanto CP (ex.: 1000 ou 1000,50).")
    async def test_give_cp(
        self, interaction: discord.Interaction, membro: discord.Member, valor: str
    ) -> None:
        if not await self._guard(interaction) or not await self._owner_only(interaction):
            return
        if not self.bot.profiles.can_have_profile(user_id=membro.id, is_bot=membro.bot):
            await self._warn(interaction, self.texts.get("profile.no_profile.description"))
            return
        try:
            amount = await self.bot.economy.grant(membro.id, valor)
        except EconomyError as error:
            await interaction.response.send_message(
                embed=build_economy_error_embed(self.texts, error), ephemeral=True
            )
            return
        await self._notice(
            interaction, self.texts.get("hunting.test.cp", **self._who(membro), valor=format_money(amount))
        )

    async def _stock_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for choice in self.hunting.stock_choices():
            label = ht.stock_choice_label(self.texts, choice)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label[:100], value=choice.key))
            if len(choices) >= AUTOCOMPLETE_LIMIT:
                break
        return choices

    @test.command(name="give-item", description="[Testes] Dá materiais ou itens a um caçador.")
    @app_commands.describe(membro="Quem recebe.", item="Material ou item.", quantidade="Quantos.")
    @app_commands.autocomplete(item=_stock_autocomplete)
    async def test_give_item(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        item: str,
        quantidade: app_commands.Range[int, 1, 999] = 1,
    ) -> None:
        if not await self._guard(interaction) or not await self._owner_only(interaction):
            return
        try:
            name, total = await self.hunting.give_stock(membro.id, item, quantidade)
        except HuntingError as error:
            await self._error(interaction, _with_name(error, membro))
            return
        await self._notice(
            interaction,
            self.texts.get(
                "hunting.test.item", **self._who(membro), quantidade=quantidade, item=name, total=total
            ),
        )

    async def _equipment_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for value, name, type_short, tier in self.hunting.equipment_catalog():
            label = ht.equipment_choice_label(self.texts, name, type_short, tier)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label[:100], value=value))
            if len(choices) >= AUTOCOMPLETE_LIMIT:
                break
        return choices

    @test.command(name="give-equipment", description="[Testes] Dá uma arma ou armadura a um caçador.")
    @app_commands.describe(membro="Quem recebe.", equipamento="Arma ou armadura.", rank="Rank de 1 a 3.")
    @app_commands.autocomplete(equipamento=_equipment_autocomplete)
    async def test_give_equipment(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        equipamento: str,
        rank: app_commands.Range[int, 1, 3] = 1,
    ) -> None:
        if not await self._guard(interaction) or not await self._owner_only(interaction):
            return
        try:
            name = await self.hunting.give_equipment(membro.id, equipamento, rank)
        except HuntingError as error:
            await self._error(interaction, _with_name(error, membro))
            return
        await self._notice(
            interaction, self.texts.get("hunting.test.equipment", **self._who(membro), equipamento=name)
        )

    @test.command(name="give-level", description="[Testes] Define o nível de caçador de alguém.")
    @app_commands.describe(membro="Quem.", nivel="Novo nível (o XP volta a zero).")
    async def test_give_level(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nivel: app_commands.Range[int, 1, 1000],
    ) -> None:
        if not await self._guard(interaction) or not await self._owner_only(interaction):
            return
        try:
            await self.hunting.set_level(membro.id, nivel)
        except HuntingError as error:
            await self._error(interaction, _with_name(error, membro))
            return
        await self._notice(interaction, self.texts.get("hunting.test.level", **self._who(membro), nivel=nivel))

    @test.command(name="reset", description="[Testes] Apaga a ficha de caçador de alguém.")
    @app_commands.describe(membro="De quem.")
    async def test_reset(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        if not await self._guard(interaction) or not await self._owner_only(interaction):
            return
        try:
            await self.hunting.reset(membro.id)
        except HuntingError as error:
            await self._error(interaction, _with_name(error, membro))
            return
        await self._notice(interaction, self.texts.get("hunting.test.reset", **self._who(membro)))


def _with_name(error: HuntingError, member: discord.Member) -> HuntingError:
    if error.key == "member_no_hunter":
        return HuntingError("member_no_hunter", nome=member.display_name)
    return error


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(HuntingCog(bot))
