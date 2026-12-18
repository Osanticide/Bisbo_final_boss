"""Gráfico do histórico de preço (MH3.5c), desenhado com o Pillow.

A linha é o preço de anúncio no mercado em cada um dos 30 dias; embaixo, barras com o
que foi negociado no mercado por dia. Cores do Discord escuro e o ícone do monstro no canto.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from bisbo.hunting.prices import PriceHistory

WIDTH, HEIGHT = 900, 500
BG = (49, 51, 56)
GRID = (63, 65, 71)
TEXT = (219, 222, 225)
MUTED = (148, 155, 164)
LINE = (88, 101, 242)
BAR = (78, 80, 88)
BAR_TODAY = (59, 165, 92)
LEFT, RIGHT = 70, 28
# Faixas verticais (de cima para baixo): cabeçalho, rótulo do preço, gráfico do preço,
# rótulo das barras, barras, datas. Nada se sobrepõe.
HEADER_BOTTOM = 92
PRICE_LABEL_Y, TOP, PRICE_BOTTOM = 100, 134, 300
BAR_LABEL_Y, BAR_TOP, BAR_BOTTOM = 330, 358, 448
DATES_Y = 462

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def _font(size: int, bold: bool = False):
    """Inter (com acentos), que vem com o bot. Sem ela, a fonte padrão do Pillow (sem ç e acentos)."""

    path = FONTS_DIR / ("Inter-SemiBold.otf" if bold else "Inter-Regular.otf")
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:  # Pillow antigo, sem fonte com tamanho
            return ImageFont.load_default()


def _fit(d: ImageDraw.ImageDraw, text: str, font, width: float) -> str:
    """Corta o texto com reticências para caber na largura."""

    if d.textlength(text, font=font) <= width:
        return text
    while text and d.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def render(history: PriceHistory, title: str, labels: dict[str, str], icon: Path | None = None) -> bytes:
    """PNG do gráfico. labels: price (eixo do preço), volume (barras), today (o preço de hoje) e
    empty (sem negociações no período) e max (o topo das barras, com {n})."""

    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    big, small = _font(26, bold=True), _font(15)

    # Cabeçalho: ícone, título e a linha de hoje embaixo do título.
    x_title = LEFT
    if icon is not None and icon.exists():
        mark = Image.open(icon).convert("RGBA").resize((56, 56), Image.LANCZOS)
        img.paste(mark, (LEFT - 6, 18), mark)
        x_title = LEFT + 62
    title_w = WIDTH - RIGHT - x_title
    d.text((x_title, 18), _fit(d, title, big, title_w), font=big, fill=TEXT)
    d.text((x_title, 56), _fit(d, labels["today"], small, title_w), font=small, fill=MUTED)
    d.line([(LEFT, HEADER_BOTTOM), (WIDTH - RIGHT, HEADER_BOTTOM)], fill=GRID, width=1)

    n = len(history.prices)
    plot_w = WIDTH - LEFT - RIGHT
    xs = [LEFT + plot_w * i / max(1, n - 1) for i in range(n)]

    # Preço: escala com folga, 3 linhas de grade.
    d.text((LEFT, PRICE_LABEL_Y), labels["price"], font=small, fill=MUTED)
    low, high = float(min(history.prices)), float(max(history.prices))
    pad = max(1.0, (high - low) * 0.15)
    low, high = max(0.0, low - pad), high + pad
    y_of = lambda v: PRICE_BOTTOM - (float(v) - low) / (high - low) * (PRICE_BOTTOM - TOP)
    for i in range(3):
        value = low + (high - low) * i / 2
        y = y_of(value)
        d.line([(LEFT, y), (WIDTH - RIGHT, y)], fill=GRID, width=1)
        d.text((LEFT - 10, y), f"{value:.0f}", font=small, fill=MUTED, anchor="rm")
    points = [(x, y_of(p)) for x, p in zip(xs, history.prices, strict=True)]
    d.line(points, fill=LINE, width=4, joint="curve")
    x, y = points[-1]
    d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=LINE, outline=TEXT, width=2)

    # Volume: barras por dia.
    d.text((LEFT, BAR_LABEL_Y), labels["volume"], font=small, fill=MUTED)
    top_volume = max(history.volume)
    bar_w = max(4, plot_w / n * 0.6)
    for i, (x, v) in enumerate(zip(xs, history.volume, strict=True)):
        left = max(LEFT, x - bar_w / 2)
        right = min(WIDTH - RIGHT, x + bar_w / 2)
        if v <= 0:
            d.line([(left, BAR_BOTTOM), (right, BAR_BOTTOM)], fill=GRID, width=2)
            continue
        h = max(4, (BAR_BOTTOM - BAR_TOP) * v / top_volume)
        d.rectangle([left, BAR_BOTTOM - h, right, BAR_BOTTOM], fill=BAR_TODAY if i == n - 1 else BAR)
    if top_volume > 0:
        d.text((WIDTH - RIGHT, BAR_LABEL_Y), labels.get("max", "{n}").format(n=top_volume), font=small, fill=MUTED, anchor="ra")
    else:
        d.text(((LEFT + WIDTH - RIGHT) / 2, (BAR_TOP + BAR_BOTTOM) / 2), labels.get("empty", ""),
               font=small, fill=MUTED, anchor="mm")

    # Datas: começo, terços e hoje. As das pontas alinham para dentro, para não cortar.
    marks = sorted({0, n // 3, 2 * n // 3, n - 1})
    for i in marks:
        day = history.days[i]
        anchor = "la" if i == 0 else "ra" if i == n - 1 else "ma"
        d.text((xs[i], DATES_Y), f"{day.day:02d}/{day.month:02d}", font=small, fill=MUTED, anchor=anchor)

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
