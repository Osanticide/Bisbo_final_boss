"""Monster Hunting — entrega MH1: o caçador.

/hunter profile create         cria a ficha (tela de seleção da arma inicial)
/hunter profile view [membro]  mostra a ficha (pública; na sua, botões de inventário e bolsa)
/hunter inventory              equipamentos, materiais e itens, com o menu de equipar
/hunter equip                  equipa uma arma ou armadura que você tem
/hunter bag add|remove|view    monta a bolsa da caçada (o view é um painel com botões)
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
from bisbo.ui.icons import item_icon
from bisbo.ui.economy_embed import build_economy_error_embed
from bisbo.ui.embeds import error_embed, warning_embed
from bisbo.ui.hunting_views import (
    BagView,
    CreateHunterView,
    InventoryView,
    NoHunterView,
    SheetView,
    WeaponGuideView,
    notice_view,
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

    weapon = app_commands.Group(
        name="weapon",
        description="Monster Hunting: como cada tipo de arma funciona.",
        guild_only=True,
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

    def _error_text(self, error: HuntingError) -> str:
        fields = {"nome": "", "limite": ""}
        fields.update({key: value for key, value in error.fields.items() if key in fields})
        return self.texts.get(f"hunting.errors.{error.key}", **fields)

    async def _error(self, interaction: discord.Interaction, error: HuntingError) -> None:
        """Erro só para quem usou. Sem ficha, o aviso já traz o botão de criar."""

        if error.key == "no_hunter":
            color = await self.bot.person_color(interaction.user.id)
            view = NoHunterView(self.texts, interaction.user.id, color, self._open_create_from_button)
            await interaction.response.send_message(view=view, ephemeral=True)
            view.message = await interaction.original_response()
            return
        await interaction.response.send_message(
            embed=error_embed(self.texts, self._error_text(error), title=self.texts.get("hunting.errors.title")),
            ephemeral=True,
        )

    async def _notice(self, interaction: discord.Interaction, text: str, *, ephemeral: bool = True) -> None:
        color = await self.bot.person_color(interaction.user.id)
        await interaction.response.send_message(
            view=notice_view(self.texts, color, text),
            ephemeral=ephemeral,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    def _item_icon(self, line) -> dict[str, str]:
        return {"icone": ht.icon_prefix(item_icon(self.hunting.emojis, line.key))}

    async def _owner_only(self, interaction: discord.Interaction) -> bool:
        if await self.bot.is_owner(interaction.user):
            return True
        await self._warn(interaction, self.texts.get("hunting.test.not_owner"))
        return False

    # --- telas reaproveitadas (comandos e botões) ----------------------------------------------

    async def _sheet_view(
        self, member: discord.abc.User, *, own: bool, headline: str | None = None
    ) -> SheetView:
        sheet = await self.hunting.sheet(member.id)
        color = await self.bot.person_color(member.id)
        return SheetView(
            self.texts,
            color,
            sheet,
            member,
            headline=headline,
            on_inventory=self._open_inventory if own else None,
            on_bag=self._open_bag if own else None,
            on_guide=self._open_guide_from_sheet if own else None,
            icons=self.hunting.emojis,
            badges=ht.badges_line(self.texts, self.hunting.emojis, await self.hunting.trial_badges(member.id)),
        )

    async def _create_view(self, interaction: discord.Interaction) -> CreateHunterView:
        user = interaction.user
        color = await self.bot.person_color(user.id)

        async def confirm(component: discord.Interaction, type_key: str) -> None:
            try:
                sheet = await self.hunting.create(user.id, type_key)
            except HuntingError as error:
                await component.response.edit_message(
                    view=notice_view(self.texts, color, self._error_text(error))
                )
                return

            # Some a tela só sua e entra a ficha pública, com o anúncio.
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
            view = await self._sheet_view(user, own=True, headline=headline)
            view.message = await component.followup.send(
                view=view, allowed_mentions=discord.AllowedMentions.none(), wait=True
            )

        return CreateHunterView(self.texts, self.hunting.catalog, user.id, color, confirm, self.hunting.emojis)

    async def _open_create_from_button(self, interaction: discord.Interaction) -> None:
        """Botão "Criar ficha agora": troca o aviso pela tela de escolher a arma."""

        if await self.hunting.get_hunter(interaction.user.id) is not None:
            color = await self.bot.person_color(interaction.user.id)
            await interaction.response.edit_message(
                view=notice_view(self.texts, color, self.texts.get("hunting.errors.already_hunter"))
            )
            return
        view = await self._create_view(interaction)
        await interaction.response.edit_message(view=view)
        view.message = await interaction.original_response()

    async def _inventory_data(self, user_id: int):
        icons = self.hunting.emojis
        equipment = await self.hunting.equipment_lines(user_id)
        weapons = [line for line in equipment if line.is_weapon]
        armors = [line for line in equipment if not line.is_weapon]
        materials = await self.hunting.stock_lines(user_id, materials=True)
        items = await self.hunting.stock_lines(user_id, materials=False)
        tabs = {
            "weapons": ht.equipment_entries(self.texts, weapons, icons),
            "armors": ht.equipment_entries(self.texts, armors, icons),
            "materials": ht.stock_entries(self.texts, materials, materials=True, icons=icons),
            "items": ht.stock_entries(self.texts, items, materials=False, icons=icons),
        }
        counts = {
            "weapons": sum(line.count for line in weapons),
            "armors": sum(line.count for line in armors),
            "materials": sum(line.quantity for line in materials),
            "items": sum(line.quantity for line in items),
        }
        return tabs, counts

    async def _open_inventory(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id
        try:
            data = await self._inventory_data(user_id)
        except HuntingError as error:
            await self._error(interaction, error)
            return

        async def load():
            return await self._inventory_data(user_id)

        async def equip(equipment_id: int) -> str:
            try:
                result = await self.hunting.equip(user_id, equipment_id)
            except HuntingError as error:
                return self._error_text(error)
            return ht.equip_message(self.texts, result.line, result.before, result.after, self.hunting.emojis)

        color = await self.bot.person_color(user_id)
        notes = {"materials": ht.materials_legend(self.texts, self.hunting.emojis)}
        view = InventoryView(self.texts, user_id, color, data, load, equip, notes, self.hunting.emojis)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    async def _open_bag(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id
        try:
            lines = await self.hunting.bag_lines(user_id, only_filled=False)
        except HuntingError as error:
            await self._error(interaction, error)
            return

        async def load():
            return await self.hunting.bag_lines(user_id, only_filled=False)

        async def set_quantity(key: str, quantity: int) -> str:
            try:
                await self.hunting.bag_set(user_id, key, quantity)
            except HuntingError as error:
                return self._error_text(error)
            return ""

        color = await self.bot.person_color(user_id)
        view = BagView(self.texts, user_id, color, lines, load, set_quantity, self.hunting.emojis)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    async def _open_guide(self, interaction: discord.Interaction, type_key: str) -> None:
        color = await self.bot.person_color(interaction.user.id)
        view = WeaponGuideView(
            self.texts, self.hunting.catalog, interaction.user.id, color, type_key, self.hunting.emojis
        )
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    async def _equipped_type(self, user_id: int) -> str | None:
        hunter = await self.hunting.get_hunter(user_id)
        if hunter is None:
            return None
        sheet = await self.hunting.sheet(user_id)
        return sheet.weapon.type_key if sheet.weapon else None

    async def _open_guide_from_sheet(self, interaction: discord.Interaction) -> None:
        """Botão "Guia da arma": abre o guia do tipo da arma equipada (ou o primeiro)."""

        type_key = await self._equipped_type(interaction.user.id)
        await self._open_guide(interaction, type_key or next(iter(self.hunting.catalog.weapon_types)))

    # --- /hunter profile -----------------------------------------------------------------------

    @profile.command(name="create", description="Cria a sua ficha de caçador e escolhe a arma inicial.")
    async def profile_create(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        if await self.hunting.get_hunter(interaction.user.id) is not None:
            await self._error(interaction, HuntingError("already_hunter"))
            return
        view = await self._create_view(interaction)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()

    @profile.command(name="view", description="Mostra a ficha de caçador (sua ou de outro membro).")
    @app_commands.describe(membro="De quem é a ficha (deixe vazio para ver a sua).")
    async def profile_view(self, interaction: discord.Interaction, membro: discord.Member | None = None) -> None:
        if not await self._guard(interaction):
            return
        target = membro or interaction.user
        own = target.id == interaction.user.id
        try:
            view = await self._sheet_view(target, own=own)
        except HuntingError as error:
            if not own:
                error = HuntingError("member_no_hunter", nome=target.display_name)
            await self._error(interaction, error)
            return

        await interaction.response.send_message(view=view, allowed_mentions=discord.AllowedMentions.none())
        if own:
            view.message = await interaction.original_response()

    # --- /hunter inventory e equip -------------------------------------------------------------

    @hunter.command(name="inventory", description="Seus equipamentos, materiais e itens.")
    async def inventory(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        await self._open_inventory(interaction)

    @hunter.command(name="equip", description="Equipa uma arma ou armadura que você tem.")
    @app_commands.describe(equipamento="Comece a digitar o nome; as sugestões mostram o que você tem.")
    async def equip(self, interaction: discord.Interaction, equipamento: str) -> None:
        if not await self._guard(interaction):
            return
        try:
            result = await self.hunting.equip(interaction.user.id, int(equipamento))
        except ValueError:
            await self._error(interaction, HuntingError("unknown_equipment"))
            return
        except HuntingError as error:
            await self._error(interaction, error)
            return
        await self._notice(
            interaction, ht.equip_message(self.texts, result.line, result.before, result.after, self.hunting.emojis)
        )

    @equip.autocomplete("equipamento")
    async def equip_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return self._equipment_choices(await self.hunting.equip_choices(interaction.user.id), current)

    def _equipment_choices(self, lines, current: str) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for line in lines:
            label = ht.owned_equipment_label(self.texts, line)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label, value=str(line.equipment.id)))
            if len(choices) >= AUTOCOMPLETE_LIMIT:
                break
        return choices

    # --- /hunter bag ---------------------------------------------------------------------------

    async def _item_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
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
    async def bag_add(self, interaction: discord.Interaction, item: str, quantidade: app_commands.Range[int, 1, 10] = 1) -> None:
        if not await self._guard(interaction):
            return
        try:
            line = await self.hunting.bag_add(interaction.user.id, item, quantidade)
        except HuntingError as error:
            await self._error(interaction, error)
            return
        await self._notice(interaction, self.texts.get("hunting.bag.added", **ht.bag_fields(line), **self._item_icon(line)))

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
        await self._notice(interaction, self.texts.get("hunting.bag.removed", **ht.bag_fields(line), **self._item_icon(line)))

    @bag.command(name="view", description="Abre a bolsa: veja o que leva e mude pelos botões.")
    async def bag_view(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        await self._open_bag(interaction)

    # --- /weapon guide --------------------------------------------------------------------------

    @weapon.command(name="guide", description="Mostra como um tipo de arma funciona: passivas, golpes e especial.")
    @app_commands.describe(arma="Tipo de arma (deixe vazio para ver o da arma que você usa).")
    async def weapon_guide(self, interaction: discord.Interaction, arma: Optional[str] = None) -> None:
        if not await self._guard(interaction):
            return
        types = self.hunting.catalog.weapon_types
        if arma is None:
            arma = await self._equipped_type(interaction.user.id) or next(iter(types))
        elif arma not in types:
            # Aceita o nome digitado sem escolher na lista ("charge blade", "CB", "Lâmina Carregada").
            wanted = arma.strip().casefold()
            arma = next(
                (
                    key
                    for key, kind in types.items()
                    if wanted in {key, kind.name.casefold(), kind.name_pt.casefold(), kind.short.casefold()}
                ),
                None,
            )
            if arma is None:
                await self._error(interaction, HuntingError("unknown_weapon_type"))
                return
        await self._open_guide(interaction, arma)

    @weapon_guide.autocomplete("arma")
    async def weapon_guide_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        wanted = current.casefold()
        return [
            app_commands.Choice(name=f"{kind.name} · {kind.name_pt}", value=key)
            for key, kind in self.hunting.catalog.weapon_types.items()
            if wanted in f"{kind.name} {kind.name_pt} {kind.short}".casefold()
        ][:AUTOCOMPLETE_LIMIT]

    # --- /hunter test (só o dono do bot) -------------------------------------------------------

    def _who(self, member: discord.Member) -> dict[str, str]:
        return {"membro": member.mention, "nome": member.display_name}

    async def _test_ready(self, interaction: discord.Interaction) -> bool:
        return await self._guard(interaction) and await self._owner_only(interaction)

    async def _test_error(self, interaction: discord.Interaction, error: HuntingError, member: discord.Member) -> None:
        if error.key == "member_no_hunter":
            error = HuntingError("member_no_hunter", nome=member.display_name)
        await self._error(interaction, error)

    @test.command(name="give-cp", description="[Testes] Dá CP na carteira de um membro.")
    @app_commands.describe(membro="Quem recebe.", valor="Quanto CP (ex.: 1000 ou 1000,50).")
    async def test_give_cp(self, interaction: discord.Interaction, membro: discord.Member, valor: str) -> None:
        if not await self._test_ready(interaction):
            return
        if not self.bot.profiles.can_have_profile(user_id=membro.id, is_bot=membro.bot):
            await self._warn(interaction, self.texts.get("profile.no_profile.description"))
            return
        try:
            amount = await self.bot.economy.grant(membro.id, valor)
        except EconomyError as error:
            await interaction.response.send_message(embed=build_economy_error_embed(self.texts, error), ephemeral=True)
            return
        await self._notice(interaction, self.texts.get("hunting.test.cp", **self._who(membro), valor=format_money(amount)))

    async def _stock_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for choice in self.hunting.stock_choices():
            label = ht.stock_choice_label(self.texts, choice)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label, value=choice.key))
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
        if not await self._test_ready(interaction):
            return
        try:
            name, total = await self.hunting.give_stock(membro.id, item, quantidade)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(
            interaction,
            self.texts.get("hunting.test.item", **self._who(membro), quantidade=quantidade, item=name, total=total),
        )

    async def _owned_stock_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        member = getattr(interaction.namespace, "membro", None)
        if member is None:
            return []
        query = current.strip().lower()
        choices = []
        for choice, quantity in await self.hunting.owned_stock_choices(member.id):
            label = ht.stock_choice_label(self.texts, choice, quantity)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label, value=choice.key))
            if len(choices) >= AUTOCOMPLETE_LIMIT:
                break
        return choices

    @test.command(name="remove-item", description="[Testes] Tira materiais ou itens do estoque de um caçador.")
    @app_commands.describe(membro="De quem.", item="Material ou item (as sugestões mostram o que ele tem).", quantidade="Quantos (vazio: tudo).")
    @app_commands.autocomplete(item=_owned_stock_autocomplete)
    async def test_remove_item(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        item: str,
        quantidade: Optional[app_commands.Range[int, 1, 9999]] = None,
    ) -> None:
        if not await self._test_ready(interaction):
            return
        try:
            name, removed, left = await self.hunting.take_stock(membro.id, item, quantidade)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(
            interaction,
            self.texts.get("hunting.test.item_removed", **self._who(membro), quantidade=removed, item=name, total=left),
        )

    async def _equipment_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        query = current.strip().lower()
        choices = []
        for value, name, monster, type_short, tier in self.hunting.equipment_catalog():
            label = ht.equipment_choice_label(self.texts, name, monster, type_short, tier)
            if query and query not in label.lower():
                continue
            choices.append(app_commands.Choice(name=label, value=value))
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
        if not await self._test_ready(interaction):
            return
        try:
            line = await self.hunting.give_equipment(membro.id, equipamento, rank)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(
            interaction,
            self.texts.get("hunting.test.equipment", **self._who(membro), equipamento=ht.equipment_name(self.texts, line)),
        )

    async def _owned_equipment_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        member = getattr(interaction.namespace, "membro", None)
        if member is None:
            return []
        return self._equipment_choices(await self.hunting.owned_equipment(member.id), current)

    @test.command(name="remove-equipment", description="[Testes] Apaga uma arma ou armadura de um caçador.")
    @app_commands.describe(membro="De quem.", equipamento="O que apagar (as sugestões mostram o que ele tem).")
    @app_commands.autocomplete(equipamento=_owned_equipment_autocomplete)
    async def test_remove_equipment(self, interaction: discord.Interaction, membro: discord.Member, equipamento: str) -> None:
        if not await self._test_ready(interaction):
            return
        try:
            line = await self.hunting.take_equipment(membro.id, int(equipamento))
        except ValueError:
            await self._error(interaction, HuntingError("unknown_equipment"))
            return
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(
            interaction,
            self.texts.get("hunting.test.equipment_removed", **self._who(membro), equipamento=ht.equipment_name(self.texts, line)),
        )

    @test.command(name="give-level", description="[Testes] Define o nível de caçador de alguém.")
    @app_commands.describe(membro="Quem.", nivel="Novo nível (o XP volta a zero).")
    async def test_give_level(
        self, interaction: discord.Interaction, membro: discord.Member, nivel: app_commands.Range[int, 1, 1000]
    ) -> None:
        if not await self._test_ready(interaction):
            return
        try:
            await self.hunting.set_level(membro.id, nivel)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(interaction, self.texts.get("hunting.test.level", **self._who(membro), nivel=nivel))

    @test.command(name="give-tier", description="[Testes] Libera um tier de caçada (a promoção chega no MH4).")
    @app_commands.describe(membro="Quem.", tier="Até qual tier liberar.")
    @app_commands.choices(regiao=[app_commands.Choice(name="Wilds", value="wilds")])
    async def test_give_tier(
        self, interaction: discord.Interaction, membro: discord.Member, regiao: str,
        tier: app_commands.Range[int, 1, 11],
    ) -> None:
        if not await self._test_ready(interaction):
            return
        try:
            await self.hunting.set_tier(membro.id, regiao, tier)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        await self._notice(interaction, self.texts.get(
            "hunt.start.tier_set", membro=membro.mention, regiao=ht.region_text(self.texts, regiao),
            tier=ht.tier_text(self.texts, tier),
        ))

    @test.command(name="reset", description="[Testes] Apaga a ficha de caçador de alguém.")
    @app_commands.describe(membro="De quem.")
    async def test_reset(self, interaction: discord.Interaction, membro: discord.Member) -> None:
        if not await self._test_ready(interaction):
            return
        try:
            await self.hunting.reset(membro.id)
        except HuntingError as error:
            await self._test_error(interaction, error, membro)
            return
        self.bot.hunts.forget(membro.id)  # o banco já apagou a caçada junto com a ficha
        await self._notice(interaction, self.texts.get("hunting.test.reset", **self._who(membro)))


async def setup(bot: BisboBot) -> None:
    await bot.add_cog(HuntingCog(bot))
