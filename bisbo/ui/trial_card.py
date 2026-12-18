"""Imagem do intervalo das Hunter Trials (MH6), desenhada com o Pillow.

Mostra quem está na trial, a arma, a vida do começo e a de agora (já com a cura), o que sobrou
na bolsa, o progresso das 4 lutas, a nota da última luta e o próximo monstro.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from bisbo.ui.price_chart import _fit, _font

WIDTH, HEIGHT = 900, 520
BG = (49, 51, 56)
PANEL = (43, 45, 49)
GRID = (63, 65, 71)
TEXT = (219, 222, 225)
MUTED = (148, 155, 164)
HP = (59, 165, 92)
HP_LOW = (237, 66, 69)
HP_HEAL = (124, 214, 150)
GOLD = (255, 200, 61)
DIFF = (235, 235, 240)
PAD = 28


@dataclass
class CardData:
    title: str  # "Hunter Trial 1 · intervalo"
    name: str
    weapon: str
    avatar: bytes | None
    start_hp: int
    hp_before: int  # vida no fim da luta
    hp: int  # vida para a próxima luta (com a cura)
    max_hp: int
    bag: list[tuple[Path | None, str, int]]  # (ícone, nome, quantidade)
    monsters: list[tuple[Path | None, str]]  # as 4 lutas: (ícone, nome)
    stage: int  # luta que acabou de ser vencida (0 a 3)
    grade_icons: list[Path]  # 5 ícones da nota da última luta
    next_name: str
    next_stars: int
    labels: dict[str, str] = field(default_factory=dict)  # start, now, bag, bag_empty, progress, grade, next


def _paste_icon(img: Image.Image, path: Path | None, box: tuple[int, int], size: int, *, dim: bool = False) -> None:
    if path is None or not path.exists():
        return
    icon = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
    if dim:
        gray = ImageOps.grayscale(icon).convert("RGBA")
        gray.putalpha(icon.getchannel("A").point(lambda a: a * 0.45))
        icon = gray
    img.alpha_composite(icon, box)


def _star(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        ang = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=fill)


def _avatar(img: Image.Image, data: bytes | None, box: tuple[int, int], size: int) -> None:
    d = ImageDraw.Draw(img)
    x, y = box
    if data:
        try:
            face = Image.open(io.BytesIO(data)).convert("RGBA").resize((size, size), Image.LANCZOS)
            mask = Image.new("L", (size, size), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
            img.paste(face, (x, y), mask)
            return
        except OSError:
            pass
    d.ellipse([x, y, x + size, y + size], fill=GRID)


def _bar(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, before: int, now: int, max_hp: int) -> None:
    d.rounded_rectangle([x, y, x + w, y + h], h // 2, fill=GRID)
    share_now = max(0.0, min(1.0, now / max(1, max_hp)))
    share_before = max(0.0, min(1.0, before / max(1, max_hp)))
    if share_now > 0:
        d.rounded_rectangle([x, y, x + max(h, w * share_now), y + h], h // 2, fill=HP_HEAL)
    if share_before > 0:
        color = HP if share_before >= 0.3 else HP_LOW
        d.rounded_rectangle([x, y, x + max(h, w * share_before), y + h], h // 2, fill=color)


def render(c: CardData) -> bytes:
    img = Image.new("RGBA", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    big, mid, small = _font(26, bold=True), _font(19, bold=True), _font(15)
    t = c.labels

    # Cabeçalho: avatar, nome, arma e o título da trial.
    _avatar(img, c.avatar, (PAD, 22), 64)
    d.text((PAD + 80, 24), _fit(d, c.name, big, 520), font=big, fill=TEXT)
    d.text((PAD + 80, 60), _fit(d, c.weapon, small, 520), font=small, fill=MUTED)
    d.text((WIDTH - PAD, 30), c.title, font=mid, fill=GOLD, anchor="ra")
    d.line([(PAD, 104), (WIDTH - PAD, 104)], fill=GRID, width=1)

    # Vida: a do começo e a de agora (escuro = fim da luta, claro = cura do intervalo).
    y = 124
    d.text((PAD, y), t.get("now", ""), font=small, fill=MUTED)
    d.text((WIDTH - PAD, y), f"{c.hp} / {c.max_hp}", font=mid, fill=TEXT, anchor="ra")
    _bar(d, PAD, y + 26, WIDTH - 2 * PAD, 22, c.hp_before, c.hp, c.max_hp)
    d.text((PAD, y + 56), t.get("start", "").format(vida=c.start_hp), font=small, fill=MUTED)

    # Bolsa.
    y = 222
    d.text((PAD, y), t.get("bag", ""), font=small, fill=MUTED)
    x = PAD
    if not c.bag:
        d.text((x, y + 30), t.get("bag_empty", ""), font=mid, fill=MUTED)
    for icon, name, qty in c.bag[:8]:
        if icon is not None and icon.exists():
            _paste_icon(img, icon, (x, y + 24), 36)
            d.text((x + 42, y + 42), f"×{qty}", font=mid, fill=TEXT, anchor="lm")
            x += 104
        else:
            label = f"{qty} {name}"
            d.text((x, y + 30), label, font=mid, fill=TEXT)
            x += int(d.textlength(label, font=mid)) + 24

    # Progresso: as 4 lutas, vencidas apagadas com a marca, a próxima destacada.
    y = 300
    d.text((PAD, y), t.get("progress", ""), font=small, fill=MUTED)
    slot_w = (WIDTH - 2 * PAD) // 4
    for i, (icon, name) in enumerate(c.monsters):
        sx = PAD + i * slot_w
        done = i <= c.stage
        nxt = i == c.stage + 1
        box = [sx, y + 24, sx + slot_w - 12, y + 112]
        d.rounded_rectangle(box, 12, fill=PANEL, outline=GOLD if nxt else GRID, width=3 if nxt else 1)
        _paste_icon(img, icon, (sx + 10, y + 36), 52, dim=done)
        d.text((sx + 70, y + 48), _fit(d, name, small, slot_w - 90), font=small, fill=MUTED if done else TEXT)
        d.text((sx + 70, y + 70), f"{i + 1}/4", font=small, fill=HP if done else (GOLD if nxt else MUTED))
        if done:
            d.line([(sx + 18, y + 66), (sx + 30, y + 78), (sx + 54, y + 50)], fill=HP, width=6, joint="curve")

    # Nota da última luta e o próximo monstro.
    y = 438
    d.text((PAD, y), t.get("grade", ""), font=small, fill=MUTED)
    for i, path in enumerate(c.grade_icons[:5]):
        _paste_icon(img, path, (PAD + i * 38, y + 24), 34)
    d.text((WIDTH - PAD, y), t.get("next", ""), font=small, fill=MUTED, anchor="ra")
    stars_w = c.next_stars * 22
    d.text((WIDTH - PAD - stars_w - 10, y + 30), c.next_name, font=mid, fill=TEXT, anchor="ra")
    for i in range(c.next_stars):
        _star(d, WIDTH - PAD - stars_w + i * 22 + 10, y + 41, 10, DIFF)

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG")
    return out.getvalue()
