"""Formulário (modal) do /perfil bio."""

import logging
from collections.abc import Awaitable, Callable

import discord

from bisbo.profiles.rules import BIO_MAX_LENGTH
from bisbo.texts import Texts
from bisbo.ui.embeds import error_embed

log = logging.getLogger(__name__)

# Recebe a interação do envio e o texto digitado.
OnSave = Callable[[discord.Interaction, str], Awaitable[None]]


class BioModal(discord.ui.Modal):
    def __init__(self, texts: Texts, current_bio: str, on_save: OnSave):
        super().__init__(title=texts.get("profile.bio.modal_title"))
        self._texts = texts
        self._on_save = on_save

        self.bio_input = discord.ui.TextInput(
            label=texts.get("profile.bio.input_label"),
            placeholder=texts.get("profile.bio.input_placeholder"),
            style=discord.TextStyle.paragraph,
            default=current_bio or None,
            required=False,  # vazio = apagar a bio
            max_length=BIO_MAX_LENGTH,
        )
        self.add_item(self.bio_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self._on_save(interaction, self.bio_input.value or "")

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.error("Erro ao salvar a bio de %s.", interaction.user.id, exc_info=error)

        embed = error_embed(self._texts)
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)
