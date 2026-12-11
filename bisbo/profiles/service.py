"""Serviço de perfis: junta as regras com o banco.

É o ponto de entrada que os cogs (e, no futuro, outros módulos) usam.
"""

import logging

from bisbo.profiles import rules
from bisbo.profiles.leveling import (
    LevelProgress,
    apply_xp,
    message_xp_reward,
    voice_xp_reward,
)
from bisbo.profiles.models import Profile
from bisbo.profiles.repository import ProfileRepository

log = logging.getLogger(__name__)


class ProfileService:
    def __init__(self, repository: ProfileRepository, bot_user_id: int):
        self._repository = repository
        self.bot_user_id = bot_user_id

    # --- regras ---------------------------------------------------------

    def can_have_profile(self, *, user_id: int, is_bot: bool) -> bool:
        return rules.can_have_profile(
            is_bot=is_bot, user_id=user_id, bot_user_id=self.bot_user_id
        )

    # --- leitura e criação ------------------------------------------------

    async def get(self, user_id: int) -> Profile | None:
        return await self._repository.get(user_id)

    async def ensure(self, user_id: int) -> Profile:
        profile, created = await self._repository.ensure(user_id)
        if created:
            log.info("Perfil criado: %s", user_id)
        return profile

    # --- XP e estatísticas -------------------------------------------------

    async def add_message(self, user_id: int) -> LevelProgress:
        """Conta uma mensagem válida e dá XP a cada 5ª mensagem.

        Devolve o progresso; levels_gained > 0 quando a pessoa subiu de nível.
        """

        async with self._repository.lock(user_id) as (connection, profile):
            total_messages = profile.total_messages + 1
            progress = apply_xp(profile.level, profile.xp, message_xp_reward(total_messages))

            await self._repository.update_progress(
                connection,
                user_id,
                level=progress.level,
                xp=progress.xp,
                total_messages=total_messages,
                voice_seconds=profile.voice_seconds,
            )

        return progress

    async def add_voice_time(self, user_id: int, seconds: int) -> LevelProgress:
        """Soma tempo em call e dá 22 XP a cada 10 minutos acumulados."""

        async with self._repository.lock(user_id) as (connection, profile):
            voice_seconds = profile.voice_seconds + seconds
            gained = voice_xp_reward(profile.voice_seconds, voice_seconds)
            progress = apply_xp(profile.level, profile.xp, gained)

            await self._repository.update_progress(
                connection,
                user_id,
                level=progress.level,
                xp=progress.xp,
                total_messages=profile.total_messages,
                voice_seconds=voice_seconds,
            )

        return progress

    async def add_xp(self, user_id: int, amount: int) -> LevelProgress:
        """Dá XP social por qualquer fonte (call, trabalho, rewards...)."""

        async with self._repository.lock(user_id) as (connection, profile):
            progress = apply_xp(profile.level, profile.xp, amount)

            await self._repository.update_progress(
                connection,
                user_id,
                level=progress.level,
                xp=progress.xp,
                total_messages=profile.total_messages,
                voice_seconds=profile.voice_seconds,
            )

        return progress

    # --- bio ----------------------------------------------------------------

    async def set_bio(self, user_id: int, text: str) -> str:
        """Salva a bio (vazia = apaga) e devolve como ficou."""

        bio = rules.normalize_bio(text)
        await self._repository.set_bio(user_id, bio)
        return bio

    # --- presença no servidor ---------------------------------------------

    async def mark_joined(self, user_id: int) -> None:
        await self._repository.mark_joined(user_id)

    async def mark_left(self, user_id: int) -> None:
        await self._repository.mark_left(user_id)

    async def sync_membership(self, present_user_ids: list[int]) -> int:
        return await self._repository.sync_membership(present_user_ids)
