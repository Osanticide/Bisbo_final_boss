"""Gráfico do histórico de preço (MH3.5c), desenhado com o Pillow.

A linha é o preço de anúncio no mercado em cada um dos 30 dias; embaixo, barras com o
que foi negociado no mercado por dia. Cores do Discord escuro e o ícone do monstro no canto.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from bisbo.hunting.prices import PriceHistory

WIDTH, HEIGHT = 900, 460
BG = (49, 51, 56)
GRID = (63, 65, 71)
TEXT = (219, 222, 225)
MUTED = (148, 155, 164)
LINE = (88, 101, 242)
BAR = (78, 80, 88)
BAR_TODAY = (59, 165, 92)
LEFT, RIGHT, TOP = 70, 24, 78
PRICE_BOTTOM, BAR_TOP, BAR_BOTTOM = 300, 330, 420


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow antigo, sem fonte com tamanho
        return ImageFont.load_default()


def render(history: PriceHistory, title: str, labels: dict[str, str], icon: Path | None = None) -> bytes:
    """PNG do gráfico. labels: price (eixo do preço), volume (barras) e today (o ponto de hoje)."""

    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    big, small = _font(26), _font(15)

    x_title = LEFT
    if icon is not None and icon.exists():
        mark = Image.open(icon).convert("RGBA").resize((48, 48), Image.LANCZOS)
        img.paste(mark, (LEFT - 4, 14), mark)
        x_title = LEFT + 56
    d.text((x_title, 22), title, font=big, fill=TEXT)
    d.text((x_title, 52), labels["today"], font=small, fill=MUTED)

    n = len(history.prices)
    plot_w = WIDTH - LEFT - RIGHT
    xs = [LEFT + plot_w * i / max(1, n - 1) for i in range(n)]

    # Preço: escala com folga, 3 linhas de grade.
    low, high = float(min(history.prices)), float(max(history.prices))
    pad = max(1.0, (high - low) * 0.15)
    low, high = max(0.0, low - pad), high + pad
    y_of = lambda v: PRICE_BOTTOM - (float(v) - low) / (high - low) * (PRICE_BOTTOM - TOP)
    for i in range(3):
        value = low + (high - low) * i / 2
        y = y_of(value)
        d.line([(LEFT, y), (WIDTH - RIGHT, y)], fill=GRID, width=1)
        d.text((LEFT - 10, y), f"{value:.0f}", font=small, fill=MUTED, anchor="rm")
    d.text((LEFT, TOP - 18), labels["price"], font=small, fill=MUTED)
    points = [(x, y_of(p)) for x, p in zip(xs, history.prices, strict=True)]
    d.line(points, fill=LINE, width=4, joint="curve")
    x, y = points[-1]
    d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=LINE, outline=TEXT, width=2)

    # Volume: barras por dia.
    d.text((LEFT, BAR_TOP - 20), labels["volume"], font=small, fill=MUTED)
    top_volume = max(history.volume) or 1
    bar_w = max(4, plot_w / n * 0.6)
    for i, (x, v) in enumerate(zip(xs, history.volume, strict=True)):
        if v <= 0:
            d.line([(x - bar_w / 2, BAR_BOTTOM), (x + bar_w / 2, BAR_BOTTOM)], fill=GRID, width=2)
            continue
        h = (BAR_BOTTOM - BAR_TOP) * v / top_volume
        d.rectangle([x - bar_w / 2, BAR_BOTTOM - h, x + bar_w / 2, BAR_BOTTOM], fill=BAR_TODAY if i == n - 1 else BAR)
    d.text((WIDTH - RIGHT, BAR_TOP - 20), str(top_volume), font=small, fill=MUTED, anchor="ra")

    # Datas: começo, meio e hoje.
    for i in (0, n // 3, 2 * n // 3, n - 1):
        day = history.days[i]
        d.text((xs[i], BAR_BOTTOM + 10), f"{day.day:02d}/{day.month:02d}", font=small, fill=MUTED, anchor="ma")

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
