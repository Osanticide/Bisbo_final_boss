"""Classe principal do Bisbo Final Boss."""

import logging
from collections.abc import Awaitable, Callable

import discord
from discord import app_commands
from discord.ext import commands

from bisbo.casino.repository import CasinoRepository
from bisbo.casino.service import CasinoService
from bisbo.catalog import ColorCatalog, JobCatalog, TitleCatalog
from bisbo.colors.repository import ColorRepository
from bisbo.colors.service import ColorService
from bisbo.config import Config
from bisbo.database.migrations import apply_migrations
from bisbo.database.pool import Database
from bisbo.economy.repository import EconomyRepository
from bisbo.economy.service import EconomyService
from bisbo.hunting.camp import CampService
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.market import MarketService
from bisbo.hunting.prices import PriceService
from bisbo.hunting.emojis import build_specs, old_emoji_name, sync_emojis
from bisbo.hunting.hunts import HuntManager
from bisbo.hunting.repository import HuntingRepository
from bisbo.hunting.service import HuntingService
from bisbo.jobs.repository import JobRepository
from bisbo.jobs.service import JobService
from bisbo.profiles.leveling import LevelProgress
from bisbo.profiles.repository import ProfileRepository
from bisbo.profiles.service import ProfileService
from bisbo.rewards.repository import RewardRepository
from bisbo.rewards.service import RewardService
from bisbo.texts import Texts
from bisbo.titles.repository import TitleRepository
from bisbo.titles.service import TitleService
from bisbo.ui.embeds import error_embed, person_color
from bisbo.ui.profile_embed import build_level_up_embed, level_up_fields

log = logging.getLogger(__name__)

# Módulos carregados ao ligar. Cada entrega nova acrescenta o seu aqui.
EXTENSIONS = (
    "bisbo.cogs.profile",
    "bisbo.cogs.afk",
    "bisbo.cogs.economy",
    "bisbo.cogs.jobs",
    "bisbo.cogs.rewards",
    "bisbo.cogs.casino",
    "bisbo.cogs.hunting",
    "bisbo.cogs.hunt",
    "bisbo.cogs.camp",
    "bisbo.cogs.admin_tools",  # temporário (sai com a CLI)
)

ShutdownHook = Callable[[], Awaitable[None]]


class BisboTree(app_commands.CommandTree):
    """Árvore de slash commands com regras que valem para todos os comandos."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # Qualquer comando usado no servidor cria o perfil de quem usou.
        bot = interaction.client
        if (
            isinstance(bot, BisboBot)
            and interaction.guild_id == bot.config.guild_id
            and bot.profiles.can_have_profile(
                user_id=interaction.user.id, is_bot=interaction.user.bot
            )
        ):
            try:
                await bot.profiles.ensure(interaction.user.id)
            except Exception:
                # Não impede o comando de rodar; só registra o problema.
                log.exception("Falha ao garantir o perfil de %s.", interaction.user.id)

        return True

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        command = interaction.command.qualified_name if interaction.command else "?"
        log.error("Erro no comando /%s.", command, exc_info=error)

        bot = interaction.client
        if not isinstance(bot, BisboBot):
            return

        embed = error_embed(bot.texts)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            pass


class BisboBot(commands.Bot):
    def __init__(
        self,
        config: Config,
        texts: Texts,
        title_catalog: TitleCatalog,
        color_catalog: ColorCatalog,
        job_catalog: JobCatalog,
        hunting_catalog: HuntingCatalog,
    ):
        intents = discord.Intents.default()
        intents.members = True  # lista de membros e entradas/saídas
        intents.message_content = True  # saber se a mensagem tem texto

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            tree_cls=BisboTree,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
        )

        self.config = config
        self.texts = texts
        self.title_catalog = title_catalog
        self.color_catalog = color_catalog
        self.job_catalog = job_catalog
        self.hunting_catalog = hunting_catalog
        self.db = Database(config.database_url)
        self._profiles: ProfileService | None = None
        self._economy: EconomyService | None = None
        self._titles: TitleService | None = None
        self._colors: ColorService | None = None
        self._jobs: JobService | None = None
        self._rewards: RewardService | None = None
        self._casino: CasinoService | None = None
        self._hunting: HuntingService | None = None
        self._hunts: HuntManager | None = None
        self._camp: CampService | None = None
        self._market: MarketService | None = None
        self._prices: PriceService | None = None
        self._shutdown_hooks: list[ShutdownHook] = []

    # --- acesso aos serviços ------------------------------------------------

    @property
    def profiles(self) -> ProfileService:
        if self._profiles is None:
            raise RuntimeError("O serviço de perfis ainda não foi iniciado.")
        return self._profiles

    @property
    def economy(self) -> EconomyService:
        if self._economy is None:
            raise RuntimeError("O serviço de economia ainda não foi iniciado.")
        return self._economy

    @property
    def titles(self) -> TitleService:
        if self._titles is None:
            raise RuntimeError("O serviço de títulos ainda não foi iniciado.")
        return self._titles

    @property
    def colors(self) -> ColorService:
        if self._colors is None:
            raise RuntimeError("O serviço de cores ainda não foi iniciado.")
        return self._colors

    @property
    def jobs(self) -> JobService:
        if self._jobs is None:
            raise RuntimeError("O serviço de trabalho ainda não foi iniciado.")
        return self._jobs

    @property
    def rewards(self) -> RewardService:
        if self._rewards is None:
            raise RuntimeError("O serviço de rewards ainda não foi iniciado.")
        return self._rewards

    @property
    def casino(self) -> CasinoService:
        if self._casino is None:
            raise RuntimeError("O serviço do cassino ainda não foi iniciado.")
        return self._casino

    @property
    def hunting(self) -> HuntingService:
        if self._hunting is None:
            raise RuntimeError("O serviço do Monster Hunting ainda não foi iniciado.")
        return self._hunting

    @property
    def camp(self) -> CampService:
        if self._camp is None:
            raise RuntimeError("O serviço do /camp ainda não foi iniciado.")
        return self._camp

    @property
    def prices(self) -> PriceService:
        if self._prices is None:
            raise RuntimeError("A oferta e demanda ainda não foi iniciada.")
        return self._prices

    @property
    def market(self) -> MarketService:
        if self._market is None:
            raise RuntimeError("O mercado ainda não foi iniciado.")
        return self._market

    @property
    def hunts(self) -> HuntManager:
        if self._hunts is None:
            raise RuntimeError("As caçadas do Monster Hunting ainda não foram iniciadas.")
        return self._hunts

    async def _sync_monster_emojis(self) -> None:
        """Cria os emojis que faltam (monstros por região, armas e HUD), recria os de PNG
        trocado e apaga os do formato antigo.

        Se o Discord recusar, o bot liga normalmente e as telas usam o texto de reserva.
        """

        catalog = self.hunting_catalog
        try:
            specs = build_specs({"wilds": list(catalog.monsters)}, list(catalog.weapon_types))
            repository = HuntingRepository(self.db.pool)
            emojis = await sync_emojis(
                self,
                specs,
                old_names=[old_emoji_name(key) for key in catalog.monsters],
                known=await repository.emoji_hashes(),
            )
            self.hunting.emojis = emojis
            await repository.save_emoji_hashes(emojis.hashes)
        except Exception:  # noqa: BLE001 — emojis são enfeite, nunca motivo para não ligar
            log.warning("Não consegui carregar os emojis do Monster Hunting.", exc_info=True)

    async def handle_level_up(
        self,
        user_id: int,
        progress: LevelProgress,
        *,
        member: discord.abc.User | None = None,
        channel: discord.abc.Messageable | None = None,
    ) -> None:
        """Depois de qualquer ganho de XP social (mensagem, call, trabalho, reward).

        Se a pessoa subiu de nível: entrega os títulos de nível e, quando há
        membro e canal, envia o aviso (menção fora do embed para notificar).
        """

        if progress.levels_gained <= 0:
            return

        # O título entra no inventário mesmo que o aviso não possa ser enviado.
        new_titles = await self.titles.grant_level_titles(user_id, progress.level)

        if member is None or channel is None:
            return

        content = self.texts.get("profile.level_up.content", **level_up_fields(member, progress))
        embed = build_level_up_embed(self.texts, member, progress, new_titles)
        embed.color = await self.person_color(user_id)

        try:
            await channel.send(
                content=content,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[member]
                ),
            )
        except discord.HTTPException:
            log.warning("Não consegui enviar o aviso de nível de %s.", user_id)

    async def person_color(self, user_id: int) -> discord.Color:
        """Cor de perfil de alguém, para a regra "embeds da pessoa usam a cor dela"."""

        profile = await self.profiles.get(user_id)
        return person_color(profile.color if profile else None)

    @property
    def guild(self) -> discord.Guild | None:
        """O servidor configurado no .env (None se o bot não estiver nele)."""

        return self.get_guild(self.config.guild_id)

    @property
    def afk_channel(self) -> discord.VoiceChannel | None:
        """Canal AFK: o do .env, se preenchido; senão, o Canal inativo do servidor."""

        guild = self.guild
        if guild is None:
            return None

        if self.config.afk_channel_id is not None:
            channel = guild.get_channel(self.config.afk_channel_id)
            return channel if isinstance(channel, discord.VoiceChannel) else None

        return guild.afk_channel

    @property
    def level_up_channel(self) -> discord.TextChannel | None:
        """Canal dos avisos de nível ganhos em call (LEVEL_UP_CHANNEL_ID)."""

        guild = self.guild
        if guild is None or self.config.level_up_channel_id is None:
            return None

        channel = guild.get_channel(self.config.level_up_channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    @property
    def casino_channel(self) -> discord.TextChannel | None:
        """Canal do cassino (CASINO_CHANNEL_ID)."""

        guild = self.guild
        if guild is None or self.config.casino_channel_id is None:
            return None

        channel = guild.get_channel(self.config.casino_channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    @property
    def hunt_channel(self) -> discord.TextChannel | None:
        """Canal de caçada do Monster Hunting (HUNT_CHANNEL_ID)."""

        guild = self.guild
        if guild is None or self.config.hunt_channel_id is None:
            return None

        channel = guild.get_channel(self.config.hunt_channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    # --- rotinas de desligamento --------------------------------------------

    def add_shutdown_hook(self, hook: ShutdownHook) -> None:
        self._shutdown_hooks.append(hook)

    def remove_shutdown_hook(self, hook: ShutdownHook) -> None:
        if hook in self._shutdown_hooks:
            self._shutdown_hooks.remove(hook)

    # --- ciclo de vida ------------------------------------------------------

    async def setup_hook(self) -> None:
        await self.db.connect()
        await apply_migrations(self.db.pool)

        # setup_hook roda depois do login, então self.user já existe.
        assert self.user is not None
        self._profiles = ProfileService(
            ProfileRepository(self.db.pool),
            bot_user_id=self.user.id,
        )
        economy_repository = EconomyRepository(self.db.pool)
        self._economy = EconomyService(economy_repository, bot_user_id=self.user.id)
        self._titles = TitleService(
            self.title_catalog,
            TitleRepository(self.db.pool),
            economy_repository,
            bot_user_id=self.user.id,
        )
        self._colors = ColorService(
            self.color_catalog,
            ColorRepository(self.db.pool),
            economy_repository,
            bot_user_id=self.user.id,
        )
        self._jobs = JobService(
            self.job_catalog,
            JobRepository(self.db.pool),
            economy_repository,
            self._profiles,
        )
        self._rewards = RewardService(
            RewardRepository(self.db.pool),
            economy_repository,
            self._profiles,
        )
        self._casino = CasinoService(
            CasinoRepository(self.db.pool),
            economy_repository,
            bot_user_id=self.user.id,
        )
        hunting_repository = HuntingRepository(self.db.pool)
        self._hunting = HuntingService(self.hunting_catalog, hunting_repository)
        self._hunts = HuntManager(
            self.hunting_catalog, self._hunting, hunting_repository, economy_repository, bot_user_id=self.user.id
        )
        self._camp = CampService(self._hunting, hunting_repository, economy_repository, bot_user_id=self.user.id)
        self._market = MarketService(self._camp, hunting_repository, economy_repository)
        self._prices = PriceService(hunting_repository)
        await self._sync_monster_emojis()
        # Títulos de nível retroativos (inclusive os recém-criados no catálogo).
        await self._titles.grant_all_level_titles()

        for extension in EXTENSIONS:
            await self.load_extension(extension)
            log.info("Módulo carregado: %s", extension)

        guild = discord.Object(id=self.config.guild_id)
        self.tree.copy_global_to(guild=guild)
        try:
            synced = await self.tree.sync(guild=guild)
        except discord.Forbidden:
            log.error(
                "Não consegui sincronizar os comandos no servidor %s. "
                "O bot foi convidado com o escopo applications.commands?",
                self.config.guild_id,
            )
        else:
            log.info("%d comando(s) sincronizado(s) com o servidor.", len(synced))

    async def on_ready(self) -> None:
        log.info("Bisbo Final Boss online como %s (ID %s).", self.user, self.user.id)

        if self.guild is None:
            log.error(
                "O bot não está no servidor configurado (DISCORD_GUILD_ID=%s). "
                "Convide-o pelo link gerado no OAuth2 do Developer Portal.",
                self.config.guild_id,
            )
            return

        if self.afk_channel is None:
            log.warning(
                "Nenhum canal AFK encontrado (AFK_CHANNEL_ID ou Canal inativo do servidor). "
                "O tempo em call conta em todos os canais e ninguém é movido."
            )
        if self.casino_channel is None:
            log.warning(
                "CASINO_CHANNEL_ID vazio ou inválido: os jogos do cassino ficam bloqueados "
                "e o sorteio do jackpot não é anunciado."
            )
        if self.hunt_channel is None:
            log.warning(
                "HUNT_CHANNEL_ID vazio ou inválido: os comandos do Monster Hunting ficam bloqueados."
            )
        if self.level_up_channel is None:
            log.warning(
                "LEVEL_UP_CHANNEL_ID vazio ou inválido: avisos de nível ganhos em call "
                "não serão enviados."
            )

    async def on_message(self, message: discord.Message) -> None:
        # O bot só usa slash commands: não processa comandos de prefixo.
        # Os módulos continuam recebendo as mensagens pelos seus listeners.
        return

    async def close(self) -> None:
        for hook in list(self._shutdown_hooks):
            try:
                await hook()
            except Exception:
                log.exception("Falha numa rotina de desligamento.")

        await super().close()
        await self.db.close()
