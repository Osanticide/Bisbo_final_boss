"""Emojis do Monster Hunting, criados como emojis do próprio aplicativo do bot.

Três famílias, cada uma com a sua pasta de PNGs 128×128 (menos de 256 KB):

- monstros, por região: bisbo/assets/<região>/monster_icons/<monstro>.png → mh_<região>_<monstro>
  (o Rathalos do Wilds e o do Rise são emojis diferentes)
- armas: bisbo/assets/weapon_icons/<tipo>.png → mh_wpn_<tipo>
- HUD da caçada: bisbo/assets/hud_icons/<nome>.png → mh_hud_<nome>

Ao ligar, o bot cria os que faltam, apaga os do formato antigo (mh_<monstro>, de antes
da separação por região) e guarda o texto de cada um ("<:mh_hud_phial:123>") para as telas.
Faltou um ícone? O emoji fica de fora, a tela usa o texto de reserva e o log avisa.

Trocar um ícone não atualiza o emoji já criado: apague o emoji no Developer Portal
(Bisbo Final Boss → Emojis) e ligue o bot de novo.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"
WEAPON_ICONS_DIR = ASSETS_DIR / "weapon_icons"
HUD_ICONS_DIR = ASSETS_DIR / "hud_icons"
PREFIX = "mh_"
NAME_LIMIT = 32  # máximo do Discord para nome de emoji


def region_dir(region: str, kind: str, assets: Path = ASSETS_DIR) -> Path:
    """Pasta dos ícones ou renders de uma região: kind é monster_icons ou monster_renders."""

    return assets / region / kind


def icon_path(monster_key: str, region: str, assets: Path = ASSETS_DIR) -> Path:
    return region_dir(region, "monster_icons", assets) / f"{monster_key}.png"


def render_path(monster_key: str, region: str, assets: Path = ASSETS_DIR) -> Path:
    return region_dir(region, "monster_renders", assets) / f"{monster_key}.png"


def monster_emoji_name(region: str, monster_key: str) -> str:
    return f"{PREFIX}{region}_{monster_key}"[:NAME_LIMIT]


def weapon_emoji_name(weapon_type: str) -> str:
    return f"{PREFIX}wpn_{weapon_type}"[:NAME_LIMIT]


def hud_emoji_name(name: str) -> str:
    return f"{PREFIX}hud_{name}"[:NAME_LIMIT]


def old_emoji_name(monster_key: str) -> str:
    """Nome do formato antigo (um emoji por monstro, sem região): apagado ao ligar."""

    return f"{PREFIX}{monster_key}"[:NAME_LIMIT]


def emoji_image_url(emoji: str) -> str | None:
    """Endereço da imagem de um emoji do Discord ("<:nome:123>" -> .../emojis/123.png)."""

    if not emoji.startswith("<") or not emoji.endswith(">"):
        return None
    emoji_id = emoji[1:-1].rsplit(":", 1)[-1]
    if not emoji_id.isdigit():
        return None
    return f"https://cdn.discordapp.com/emojis/{emoji_id}.png"


@dataclass
class EmojiSet:
    """Os emojis prontos, por família. Sem o emoji, devolve "" (ou a reserva pedida)."""

    monsters: dict[tuple[str, str], str] = field(default_factory=dict)
    weapons: dict[str, str] = field(default_factory=dict)
    hud: dict[str, str] = field(default_factory=dict)

    def monster(self, monster_key: str, region: str) -> str:
        return self.monsters.get((region, monster_key), "")

    def weapon(self, weapon_type: str) -> str:
        return self.weapons.get(weapon_type, "")

    def icon(self, name: str, fallback: str = "") -> str:
        return self.hud.get(name, fallback)


@dataclass(frozen=True, slots=True)
class EmojiSpec:
    name: str  # nome do emoji no Discord
    path: Path  # PNG de origem
    family: str  # monster, weapon ou hud
    key: object  # chave na EmojiSet: (região, monstro), tipo de arma ou nome do ícone


def build_specs(
    regions: dict[str, Iterable[str]],
    weapon_types: Iterable[str],
    assets: Path = ASSETS_DIR,
) -> list[EmojiSpec]:
    """Lista de emojis esperados. regions: região -> chaves dos monstros que ela tem."""

    specs: list[EmojiSpec] = []
    for region, keys in regions.items():
        for key in keys:
            specs.append(EmojiSpec(monster_emoji_name(region, key), icon_path(key, region, assets), "monster", (region, key)))
    for weapon_type in weapon_types:
        path = assets / WEAPON_ICONS_DIR.name / f"{weapon_type}.png"
        specs.append(EmojiSpec(weapon_emoji_name(weapon_type), path, "weapon", weapon_type))
    hud_dir = assets / HUD_ICONS_DIR.name
    for path in sorted(hud_dir.glob("*.png")) if hud_dir.exists() else []:
        specs.append(EmojiSpec(hud_emoji_name(path.stem), path, "hud", path.stem))
    return specs


async def sync_emojis(client: Any, specs: list[EmojiSpec], old_names: Iterable[str] = ()) -> EmojiSet:
    """Garante um emoji por item de specs, apaga os de old_names e devolve a EmojiSet.

    client é o bot (discord.Client): usa fetch_application_emojis e
    create_application_emoji. Um ícone faltando só deixa aquele item sem emoji.
    """

    existing = {emoji.name: emoji for emoji in await client.fetch_application_emojis()}
    result = EmojiSet()
    created = 0
    missing: dict[str, list[str]] = {}

    for spec in specs:
        emoji = existing.get(spec.name)
        if emoji is None:
            if not spec.path.exists():
                missing.setdefault(spec.family, []).append(spec.name)
                continue
            try:
                emoji = await client.create_application_emoji(name=spec.name, image=spec.path.read_bytes())
            except Exception:  # noqa: BLE001 — um emoji falhar não pode derrubar o bot
                log.warning("Não consegui criar o emoji %s.", spec.name, exc_info=True)
                continue
            created += 1
        text = str(emoji)
        if spec.family == "monster":
            result.monsters[spec.key] = text  # type: ignore[index]
        elif spec.family == "weapon":
            result.weapons[spec.key] = text  # type: ignore[index]
        else:
            result.hud[spec.key] = text  # type: ignore[index]

    removed = 0
    wanted = {spec.name for spec in specs}
    for name in set(old_names) - wanted:
        emoji = existing.get(name)
        if emoji is None:
            continue
        try:
            await emoji.delete()
            removed += 1
        except Exception:  # noqa: BLE001
            log.warning("Não consegui apagar o emoji antigo %s.", name, exc_info=True)

    if created:
        log.info("Emojis do Monster Hunting criados: %d.", created)
    if removed:
        log.info("Emojis do formato antigo apagados: %d.", removed)
    for family, names in missing.items():
        log.warning("Sem ícone para %d emoji(s) (%s): %s", len(names), family, ", ".join(names))
    return result
