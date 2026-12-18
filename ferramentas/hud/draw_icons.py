"""Desenha os emojis do HUD da caçada (128×128, fundo transparente).

Estilo: formas chapadas com contorno escuro grosso, para ler bem a 22 px no
Discord, no tema escuro e no claro. Desenha a 512 px e reduz (antisserrilhado).

Uso (na raiz do repositório):  python ferramentas/hud/draw_icons.py bisbo/assets/hud_icons
Mudou um ícone? Ao ligar, o bot nota que o PNG mudou e recria o emoji sozinho.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

S = 512  # tamanho de trabalho
OUT = 128
OL = "#16171b"  # contorno
W = 22  # espessura do contorno a 512 px

OUTDIR = Path(sys.argv[1] if len(sys.argv) > 1 else "icons")
OUTDIR.mkdir(parents=True, exist_ok=True)


def new():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def save(img, name):
    img.resize((OUT, OUT), Image.LANCZOS).save(OUTDIR / f"{name}.png")


def poly(d, pts, fill, outline=OL, width=W):
    d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=outline, width=width, joint="curve")
    for p in pts:  # cantos redondos no contorno
        d.ellipse([p[0] - width / 2, p[1] - width / 2, p[0] + width / 2, p[1] + width / 2], fill=outline)


def rrect(d, box, r, fill, outline=OL, width=W):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def circle(d, cx, cy, r, fill, outline=OL, width=W):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=width)


def shine(d, box, r=None, alpha=90):
    """Brilho branco suave no alto de uma forma."""
    col = (255, 255, 255, alpha)
    if r is None:
        d.ellipse(box, fill=col)
    else:
        d.rounded_rectangle(box, r, fill=col)


def lighten(hexcol, f):
    hexcol = hexcol.lstrip("#")
    r, g, b = (int(hexcol[i : i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * f) for c in (r, g, b))


def darken(hexcol, f):
    hexcol = hexcol.lstrip("#")
    r, g, b = (int(hexcol[i : i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(int(c * (1 - f)) for c in (r, g, b))


# --- barras de vida -----------------------------------------------------------------------------
# Um segmento ocupa a largura toda do emoji: lado a lado, viram uma barra segmentada.

HP = {"green": "#3fbf5f", "red": "#e5533d", "amber": "#f0a42c"}


def hp_segment(name, color, part):
    img, d = new()
    top, bot = 168, 344
    rrect(d, [14, top, S - 14, bot], 40, "#3a3c43")
    if part > 0:
        right = 14 + (S - 28) * part
        d.rounded_rectangle([14 + W / 2, top + W / 2, right - (W / 2 if part == 1 else 0), bot - W / 2], 30, fill=color)
        d.rounded_rectangle([40, top + 30, right - 26, top + 62], 16, fill=lighten(color, 0.45))
    rrect(d, [14, top, S - 14, bot], 40, None)
    save(img, name)


for key, col in HP.items():
    hp_segment(f"hp_{key}", col, 1)
    hp_segment(f"hp_{key}_half", col, 0.5)
hp_segment("hp_empty", None, 0)


# --- marcadores de medidor (gemas) --------------------------------------------------------------

GEMS = {
    "amber": "#f0a42c",
    "red": "#e5533d",
    "white": "#eef0f3",
    "yellow": "#f5d33b",
    "blue": "#4c8dff",
    "purple": "#a45cf0",
    "orange": "#ff8a2b",
}


def gem(name, color):
    img, d = new()
    c = S / 2
    pts = [(c, 70), (S - 90, c), (c, S - 70), (90, c)]
    if color is None:
        poly(d, pts, "#3a3c43")
    else:
        poly(d, pts, color)
        poly(d, [(c, 70 + 40), (c + 110, c), (c, c - 10), (c - 110, c)], lighten(color, 0.35), outline=lighten(color, 0.35), width=1)
        poly(d, pts, None)
    save(img, name)


for key, col in GEMS.items():
    gem(f"gauge_{key}", col)
gem("gauge_empty", None)


# --- frascos (Charge Blade e Machado-Espada) ----------------------------------------------------


def phial(name, liquid, glow=False):
    img, d = new()
    if glow:
        for r, a in ((230, 40), (200, 60)):
            d.ellipse([S / 2 - r, S / 2 + 30 - r, S / 2 + r, S / 2 + 30 + r], fill=(255, 80, 60, a))
    # gargalo e tampa
    rrect(d, [196, 52, 316, 128], 18, "#8b8f99")
    rrect(d, [214, 116, 298, 196], 10, "#d9dde3")
    # corpo
    circle(d, S / 2, 318, 150, "#d9dde3")
    if liquid:
        mask = Image.new("L", (S, S), 0)
        md = ImageDraw.Draw(mask)
        md.ellipse([S / 2 - 140, 318 - 140, S / 2 + 140, 318 + 140], fill=255)
        md.rectangle([0, 0, S, 250], fill=0)
        layer = Image.new("RGBA", (S, S), liquid)
        img.paste(layer, (0, 0), mask)
        d = ImageDraw.Draw(img)
        d.ellipse([S / 2 - 100, 268, S / 2 + 20, 318], fill=lighten(liquid, 0.4))
    circle(d, S / 2, 318, 150, None)
    d.ellipse([176, 210, 236, 270], fill=(255, 255, 255, 150))
    save(img, name)


phial("phial", "#f0a42c")
phial("phial_double", "#e5384f", glow=True)
phial("phial_empty", None)


# --- cartucho (Lançarma e bestas) ---------------------------------------------------------------


def shell(name, full=True):
    img, d = new()
    body = "#d9a43a" if full else "#3a3c43"
    tip = "#c0c4cc" if full else "#3a3c43"
    rrect(d, [176, 196, 336, 452], 20, body)
    d.pieslice([176, 60, 336, 300], 180, 360, fill=tip)
    d.line([(176, 180), (176, 210)], fill=OL, width=W)
    d.arc([176, 60, 336, 300], 180, 360, fill=OL, width=W)
    d.line([(176, 180), (176, 452), (336, 452), (336, 180)], fill=OL, width=W, joint="curve")
    d.line([(176, 196), (336, 196)], fill=OL, width=W)
    rrect(d, [160, 400, 352, 460], 12, darken(body, 0.25))
    if full:
        d.rounded_rectangle([200, 220, 228, 380], 12, fill=(255, 255, 255, 110))
    save(img, name)


shell("shell")
shell("shell_empty", full=False)


# --- notas do Berrante ----------------------------------------------------------------------------


def note(name, color):
    img, d = new()
    circle(d, 196, 370, 92, color)
    rrect(d, [266, 80, 300, 372], 14, color)
    poly(d, [(286, 80), (410, 140), (410, 210), (300, 160)], color)
    d.ellipse([146, 320, 196, 362], fill=(255, 255, 255, 120))
    save(img, name)


note("note_white", "#eef0f3")
note("note_red", "#e5533d")
note("note_blue", "#4c8dff")


# --- elementos ----------------------------------------------------------------------------------


def flame(d, cx, base, h, color, inner):
    pts = []
    for i in range(0, 361, 8):
        a = math.radians(i)
        r = 0.5 + 0.5 * math.cos(a)
        x = cx + math.sin(a) * h * 0.38 * (1 - 0.35 * r)
        y = base - h * 0.4 - math.cos(a) * h * 0.4 - (h * 0.25 if i == 0 else 0) * r
        pts.append((x, y))
    pts = [(cx, base - h)] + [(cx + math.sin(math.radians(t)) * h * 0.36, base - h * 0.38 - math.cos(math.radians(t)) * h * 0.36) for t in range(40, 321, 10)]
    poly(d, pts, color)
    ip = [(cx, base - h * 0.62)] + [(cx + math.sin(math.radians(t)) * h * 0.18, base - h * 0.2 - math.cos(math.radians(t)) * h * 0.18) for t in range(40, 321, 12)]
    d.polygon(ip, fill=inner)


def el_fire():
    img, d = new()
    flame(d, S / 2, 470, 420, "#ff6a2b", "#ffd23b")
    save(img, "el_fire")


def drop(d, cx, cy, r, color, top=None):
    top = top or cy - r * 2.1
    pts = [(cx, top)] + [(cx + math.sin(math.radians(t)) * r, cy - math.cos(math.radians(t)) * r) for t in range(35, 326, 8)]
    poly(d, pts, color)


def el_water():
    img, d = new()
    drop(d, S / 2, 320, 150, "#3d8bff")
    d.arc([180, 270, 300, 390], 100, 190, fill=(255, 255, 255, 170), width=26)
    save(img, "el_water")


def bolt(d, color, scale=1.0, cx=S / 2, cy=S / 2):
    pts = [(300, 40), (130, 290), (250, 290), (200, 472), (385, 200), (262, 200), (330, 40)]
    pts = [((x - 256) * scale + cx, (y - 256) * scale + cy) for x, y in pts]
    poly(d, pts, color)


def el_thunder():
    img, d = new()
    bolt(d, "#f5d33b")
    save(img, "el_thunder")


def el_ice():
    img, d = new()
    c = S / 2
    for k in range(6):
        a = math.radians(k * 60)
        x, y = c + math.cos(a) * 200, c + math.sin(a) * 200
        d.line([(c, c), (x, y)], fill=OL, width=78)
    for k in range(6):
        a = math.radians(k * 60)
        x, y = c + math.cos(a) * 200, c + math.sin(a) * 200
        d.line([(c, c), (x, y)], fill="#8fe3ff", width=40)
        for s in (-1, 1):
            b = a + s * math.radians(40)
            mx, my = c + math.cos(a) * 130, c + math.sin(a) * 130
            d.line([(mx, my), (mx + math.cos(b) * 70, my + math.sin(b) * 70)], fill=OL, width=56)
    for k in range(6):
        a = math.radians(k * 60)
        for s in (-1, 1):
            b = a + s * math.radians(40)
            mx, my = c + math.cos(a) * 130, c + math.sin(a) * 130
            d.line([(mx, my), (mx + math.cos(b) * 70, my + math.sin(b) * 70)], fill="#8fe3ff", width=22)
    circle(d, c, c, 46, "#dff7ff")
    save(img, "el_ice")


def el_dragon():
    img, d = new()
    # três garras
    for dx, h in ((-120, 330), (0, 400), (120, 330)):
        x = S / 2 + dx
        pts = [(x - 46, 470), (x + 46, 470), (x + 24, 470 - h * 0.7), (x - 10, 470 - h), (x - 30, 470 - h * 0.6)]
        poly(d, pts, "#9c2b4a")
        d.line([(x - 6, 450), (x - 18, 470 - h * 0.65)], fill="#e05a7e", width=18)
    save(img, "el_dragon")


el_fire()
el_water()
el_thunder()
el_ice()
el_dragon()


# --- status -------------------------------------------------------------------------------------


def st_poison():
    img, d = new()
    circle(d, 230, 300, 150, "#9b4fd6")
    circle(d, 370, 190, 80, "#b77be6")
    circle(d, 360, 380, 56, "#b77be6")
    d.ellipse([150, 210, 220, 270], fill=(255, 255, 255, 120))
    save(img, "st_poison")


def st_sleep():
    img, d = new()
    def z(x, y, s, color):
        pts = [(x, y), (x + s, y), (x + s, y + s * 0.2), (x + s * 0.35, y + s * 0.8), (x + s, y + s * 0.8), (x + s, y + s), (x, y + s), (x, y + s * 0.8), (x + s * 0.65, y + s * 0.2), (x, y + s * 0.2)]
        poly(d, pts, color)
    z(60, 230, 230, "#6fa8ff")
    z(300, 90, 150, "#9cc4ff")
    save(img, "st_sleep")


def st_paralysis():
    img, d = new()
    circle(d, S / 2, S / 2, 210, "#ffe26a")
    bolt(d, "#c98a00", scale=0.72)
    save(img, "st_paralysis")


def st_bleed():
    img, d = new()
    drop(d, S / 2, 330, 140, "#d4243b")
    d.line([(150, 230), (362, 160)], fill=OL, width=40)
    d.line([(150, 230), (362, 160)], fill="#ffd0d6", width=14)
    save(img, "st_bleed")


def st_blast():
    img, d = new()
    c = S / 2
    pts = []
    for i in range(24):
        r = 230 if i % 2 == 0 else 130
        a = math.radians(i * 15 - 90)
        pts.append((c + math.cos(a) * r, c + math.sin(a) * r))
    poly(d, pts, "#ff7a2b")
    inner = [(c + math.cos(math.radians(i * 15 - 90)) * (120 if i % 2 == 0 else 70), c + math.sin(math.radians(i * 15 - 90)) * (120 if i % 2 == 0 else 70)) for i in range(24)]
    d.polygon(inner, fill="#ffd23b")
    save(img, "st_blast")


st_poison()
st_sleep()
st_paralysis()
st_bleed()
st_blast()


# --- itens --------------------------------------------------------------------------------------


def flask(name, liquid, big=False, plus=False):
    img, d = new()
    r = 170 if big else 140
    cy = 330
    rrect(d, [206, 50, 306, 110], 14, "#a0714a")
    rrect(d, [216, 100, 296, cy - r + 40], 10, "#d9dde3")
    circle(d, S / 2, cy, r, "#d9dde3")
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([S / 2 - r + 12, cy - r + 12, S / 2 + r - 12, cy + r - 12], fill=255)
    md.rectangle([0, 0, S, cy - r * 0.35], fill=0)
    img.paste(Image.new("RGBA", (S, S), liquid), (0, 0), mask)
    d = ImageDraw.Draw(img)
    circle(d, S / 2, cy, r, None)
    d.ellipse([S / 2 - r * 0.62, cy - r * 0.55, S / 2 - r * 0.2, cy - r * 0.13], fill=(255, 255, 255, 150))
    if plus:
        d.rectangle([S / 2 - 18, cy - 20, S / 2 + 18, cy + 110], fill="#ffffff")
        d.rectangle([S / 2 - 65, cy + 27, S / 2 + 65, cy + 63], fill="#ffffff")
    save(img, name)


flask("item_potion", "#3fbf5f")
flask("item_mega_potion", "#2f9e4b", big=True, plus=True)
flask("item_antidote", "#3d8bff")
flask("item_deodorant", "#b26be0")


def item_wild_jerky():
    img, d = new()
    pts = [(120, 150), (250, 90), (400, 140), (430, 260), (360, 400), (230, 430), (110, 360), (80, 250)]
    poly(d, pts, "#a3502e")
    d.polygon([(170, 190), (260, 150), (360, 190), (300, 230), (200, 240)], fill="#c97750")
    for y in (260, 320):
        d.line([(150, y), (380, y - 40)], fill="#7a3a20", width=16)
    save(img, "item_wild_jerky")


item_wild_jerky()


# --- ações (botões) -----------------------------------------------------------------------------


def act_attack():
    img, d = new()
    # lâmina diagonal
    poly(d, [(420, 60), (452, 92), (220, 324), (188, 292)], "#dfe3ea")
    poly(d, [(150, 270), (240, 360), (210, 390), (120, 300)], "#c99a3a")
    poly(d, [(170, 340), (196, 366), (110, 452), (84, 426)], "#7b4a2a")
    d.line([(410, 80), (220, 270)], fill=(255, 255, 255, 200), width=12)
    save(img, "act_attack")


def shield(d, color, rim="#c0c4cc"):
    pts = [(256, 50), (430, 110), (420, 280), (256, 470), (92, 280), (82, 110)]
    poly(d, pts, rim)
    inner = [(256, 100), (380, 145), (372, 270), (256, 410), (140, 270), (132, 145)]
    d.polygon(inner, fill=color)
    d.polygon([(256, 100), (380, 145), (372, 200), (256, 160), (140, 200), (132, 145)], fill=lighten(color, 0.3))


def act_block():
    img, d = new()
    shield(d, "#3d6fd6")
    save(img, "act_block")


def act_dodge():
    img, d = new()
    for i, (y, l) in enumerate(((150, 250), (256, 320), (362, 250))):
        rrect(d, [90 + i * 0, y - 34, 90 + l, y + 34], 34, "#6fd3ff" if i != 1 else "#eef0f3")
    poly(d, [(330, 130), (460, 256), (330, 382)], "#eef0f3")
    save(img, "act_dodge")


def act_item():
    img, d = new()
    # bolsa
    rrect(d, [100, 190, 412, 450], 70, "#a0714a")
    d.arc([170, 70, 342, 270], 180, 360, fill=OL, width=56)
    d.arc([170, 70, 342, 270], 180, 360, fill="#7a5233", width=26)
    rrect(d, [100, 190, 412, 280], 40, "#c08a5c")
    circle(d, 256, 280, 34, "#f0c24a")
    save(img, "act_item")


def act_pause():
    img, d = new()
    rrect(d, [130, 100, 220, 412], 26, "#eef0f3")
    rrect(d, [292, 100, 382, 412], 26, "#eef0f3")
    save(img, "act_pause")


def act_giveup():
    img, d = new()
    rrect(d, [110, 60, 150, 470], 14, "#8b8f99")
    poly(d, [(150, 80), (430, 120), (380, 210), (430, 300), (150, 270)], "#eef0f3")
    save(img, "act_giveup")


act_attack()
act_block()
act_dodge()
act_item()
act_pause()
act_giveup()


# --- modos e efeitos ----------------------------------------------------------------------------


def mode_axe():
    img, d = new()
    poly(d, [(150, 470), (110, 430), (330, 150), (370, 190)], "#7b4a2a")
    head = [(250, 120), (330, 60)] + [
        (330 + math.cos(math.radians(a)) * 170, 230 + math.sin(math.radians(a)) * 170) for a in range(-80, 81, 10)
    ] + [(430, 340), (360, 260)]
    poly(d, head, "#dfe3ea")
    d.arc([200, 80, 520, 400], -60, 50, fill=(255, 255, 255, 200), width=16)
    save(img, "mode_axe")


def mode_sword_shield():
    img, d = new()
    poly(d, [(360, 40), (392, 72), (230, 234), (198, 202)], "#dfe3ea")
    poly(d, [(170, 190), (240, 260), (215, 285), (145, 215)], "#c99a3a")
    pts = [(200, 220), (330, 266), (322, 380), (200, 470), (78, 380), (70, 266)]
    poly(d, [(x, y) for x, y in pts], "#3d6fd6")
    save(img, "mode_sword_shield")


def demon():
    """Duas chamas, a da frente mais alta, num vermelho carmim (diferente do fogo, que é laranja)."""
    img, d = new()
    flame(d, S / 2 - 105, 460, 340, "#7d0f2a", "#c2355a")
    flame(d, S / 2 + 70, 482, 440, "#d4163c", "#ff9bb0")
    save(img, "demon")


def crit():
    img, d = new()
    c = S / 2
    pts = []
    for i in range(10):
        r = 220 if i % 2 == 0 else 95
        a = math.radians(i * 36 - 90)
        pts.append((c + math.cos(a) * r, c + 20 + math.sin(a) * r))
    poly(d, pts, "#ffd23b")
    save(img, "crit")


def arrow(name, color, up=True):
    img, d = new()
    pts = [(256, 50), (450, 270), (330, 270), (330, 462), (182, 462), (182, 270), (62, 270)]
    if not up:
        pts = [(x, S - y) for x, y in pts]
    poly(d, pts, color)
    save(img, name)


def fury():
    img, d = new()
    c = S / 2
    for k in range(4):
        a = math.radians(45 + k * 90)
        x1, y1 = c + math.cos(a) * 60, c + math.sin(a) * 60
        x2, y2 = c + math.cos(a) * 210, c + math.sin(a) * 210
        perp = (math.cos(a + math.pi / 2) * 70, math.sin(a + math.pi / 2) * 70)
        poly(d, [(x1, y1), (x2 + perp[0], y2 + perp[1]), (x2 - perp[0], y2 - perp[1])], "#e5383b")
    save(img, "fury")


def tired():
    img, d = new()
    drop(d, 300, 330, 120, "#7cc8ff")
    drop(d, 150, 220, 60, "#a8dcff")
    save(img, "tired")


def concussion():
    img, d = new()
    d.ellipse([60, 230, 452, 420], outline="#ffd23b", width=26)
    for cx, cy in ((120, 300), (256, 410), (392, 300)):
        pts = []
        for i in range(10):
            r = 80 if i % 2 == 0 else 34
            a = math.radians(i * 36 - 90)
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        poly(d, pts, "#ffd23b")
    save(img, "concussion")


mode_axe()
mode_sword_shield()
demon()
crit()
arrow("buff_up", "#3fbf5f", up=True)
arrow("debuff_down", "#e5533d", up=False)
fury()
tired()
concussion()


# --- telas fora da caçada (ficha, inventário, bolsa, /camp) -------------------------------------

hp_segment("xp_blue", "#4c8dff", 1)
hp_segment("xp_blue_half", "#4c8dff", 0.5)


def rarity(name, level, color):
    """Marcador de raridade do material: um losango com 1, 2 ou 3 faixas."""
    img, d = new()
    c = S / 2
    rrect(d, [70, 70, S - 70, S - 70], 70, color)
    gap = 66
    xs = [c + (i - (level - 1) / 2) * gap for i in range(level)]
    for x in xs:
        d.rounded_rectangle([x - 20, 150, x + 20, S - 150], 14, fill="#ffffff")
    rrect(d, [70, 70, S - 70, S - 70], 70, None)
    save(img, name)


rarity("mat_1", 1, "#7f8a96")
rarity("mat_2", 2, "#3d8bff")
rarity("mat_3", 3, "#d99a1e")


def cp_coin():
    img, d = new()
    circle(d, S / 2, S / 2, 200, "#e8b931")
    circle(d, S / 2, S / 2, 140, "#f5d36b", outline="#b8860b", width=14)
    # losango no centro, como uma marca de moeda
    poly(d, [(256, 160), (340, 256), (256, 352), (172, 256)], "#e8b931", outline="#b8860b", width=14)
    d.arc([96, 96, 416, 416], 200, 260, fill=(255, 255, 255, 170), width=20)
    save(img, "cp_coin")


def stat_hp():
    img, d = new()
    pts = []
    for i in range(0, 361, 4):
        t = math.radians(i)
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((256 + x * 12.5, 250 - y * 12.5))
    poly(d, pts, "#e5384f")
    d.ellipse([150, 150, 220, 210], fill=(255, 255, 255, 140))
    save(img, "stat_hp")


def stat_def():
    img, d = new()
    shield(d, "#9aa3ad", rim="#d9dde3")
    save(img, "stat_def")


def stat_power():
    """Poder: espada larga na diagonal, com um brilho âmbar atrás."""
    img, d = new()
    d.ellipse([60, 60, 452, 452], fill=(240, 164, 44, 70))
    poly(d, [(430, 40), (472, 82), (230, 324), (188, 282)], "#dfe3ea")
    poly(d, [(140, 250), (262, 372), (226, 408), (104, 286)], "#c99a3a")
    poly(d, [(170, 348), (204, 382), (100, 486), (66, 452)], "#7b4a2a")
    d.line([(420, 70), (230, 260)], fill=(255, 255, 255, 210), width=16)
    save(img, "stat_power")


cp_coin()
stat_hp()
stat_def()
stat_power()

# --- ícones das telas (no lugar dos emojis do sistema) -------------------------------------------
# A bolsa usa o mesmo desenho do botão Item da caçada (act_item); a venda usa a moeda (cp_coin).


def ui_backpack():
    """Inventário: mochila de couro com bolso e alças."""
    img, d = new()
    d.arc([176, 40, 336, 200], 180, 360, fill=OL, width=56)
    d.arc([176, 40, 336, 200], 180, 360, fill="#6b4a2e", width=26)
    rrect(d, [96, 120, 416, 470], 90, "#8a5a36")
    rrect(d, [96, 120, 416, 250], 80, "#a8714a")
    rrect(d, [150, 290, 362, 430], 40, "#6b4a2e")
    rrect(d, [150, 290, 362, 340], 24, "#7d5636")
    circle(d, 256, 250, 26, "#e8b931")
    shine(d, [150, 150, 250, 184], 17, 55)
    save(img, "ui_backpack")


def ui_book():
    """Guia: livro aberto."""
    img, d = new()
    poly(d, [(256, 140), (440, 100), (440, 400), (256, 440)], "#eef0f3")
    poly(d, [(256, 140), (72, 100), (72, 400), (256, 440)], "#dfe3ea")
    for i in range(3):
        y = 190 + i * 62
        d.line([(110, y - 8), (220, y + 14)], fill="#9aa3ad", width=16)
        d.line([(292, y + 14), (402, y - 8)], fill="#9aa3ad", width=16)
    d.line([(256, 140), (256, 440)], fill=OL, width=W)
    poly(d, [(330, 112), (380, 102), (380, 230), (355, 208), (330, 230)], "#e5533d", width=16)
    save(img, "ui_book")


def ui_check():
    img, d = new()
    circle(d, 256, 256, 200, "#3fbf5f")
    pts = [(150, 262), (226, 338), (370, 186)]
    d.line(pts, fill=OL, width=86, joint="curve")
    d.line(pts, fill="#ffffff", width=50, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - 25, y - 25, x + 25, y + 25], fill="#ffffff")
    save(img, "ui_check")


def ui_cross():
    img, d = new()
    circle(d, 256, 256, 200, "#e5384f")
    lines = (((176, 176), (336, 336)), ((336, 176), (176, 336)))
    for a, b in lines:  # os contornos primeiro, para o branco ficar por cima no cruzamento
        d.line([a, b], fill=OL, width=86)
    for a, b in lines:
        d.line([a, b], fill="#ffffff", width=50)
    save(img, "ui_cross")


def ui_warning():
    img, d = new()
    poly(d, [(256, 60), (470, 440), (42, 440)], "#f0a42c")
    rrect(d, [232, 170, 280, 330], 22, OL, outline=OL, width=1)
    circle(d, 256, 384, 28, OL, outline=OL, width=1)
    save(img, "ui_warning")


def ui_forge():
    """Forja: martelo sobre a bigorna, com faíscas."""
    img, d = new()
    poly(d, [(80, 300), (432, 300), (400, 360), (330, 360), (360, 440), (152, 440), (182, 360), (112, 360)], "#6d7480")
    d.polygon([(96, 306), (420, 306), (406, 330), (106, 330)], fill="#9aa3ad")
    poly(d, [(250, 90), (290, 110), (150, 300), (110, 280)], "#8a5a36")  # cabo
    poly(d, [(220, 60), (380, 140), (340, 220), (180, 140)], "#c0c4cc")  # cabeça
    d.polygon([(226, 74), (370, 146), (358, 170), (214, 98)], fill="#eef0f3")
    for x, y, r in ((410, 250, 16), (450, 200, 12), (380, 210, 10)):
        circle(d, x, y, r, "#f5d36b", width=8)
    save(img, "ui_forge")


def ui_shop():
    """Loja de itens: cesta com dois frascos."""
    img, d = new()
    for x, color in ((190, "#3fbf5f"), (320, "#e5533d")):
        rrect(d, [x - 46, 120, x + 46, 300], 30, color)
        rrect(d, [x - 26, 80, x + 26, 130], 10, "#c99a3a")
    poly(d, [(70, 250), (442, 250), (400, 450), (112, 450)], "#b07a48")
    for x in (170, 256, 342):
        d.line([(x, 270), (x - 8 if x < 256 else x + 8 if x > 256 else x, 430)], fill="#8a5a36", width=14)
    rrect(d, [60, 230, 452, 280], 20, "#c99a5c")
    save(img, "ui_shop")


def ui_stall(name="ui_stall", stripe="#e5533d"):
    """Loja do bot: barraca com toldo listrado (vermelho). O mercado usa a mesma, em azul."""
    img, d = new()
    rrect(d, [110, 220, 130, 460], 8, "#8a5a36", width=14)
    rrect(d, [382, 220, 402, 460], 8, "#8a5a36", width=14)
    rrect(d, [90, 330, 422, 400], 16, "#b07a48")
    poly(d, [(60, 230), (110, 70), (402, 70), (452, 230)], "#eef0f3")
    for i in range(4):
        x0, x1 = 110 + i * 73, 110 + i * 73 + 36
        d.polygon([(x0, 70), (x1, 70), (x1 + (x1 - 256) * 0.17 + 0, 230), (x0 + (x0 - 256) * 0.17, 230)], fill=stripe)
    poly(d, [(60, 230), (110, 70), (402, 70), (452, 230)], None)
    for i in range(5):
        cx = 92 + i * 82
        d.pieslice([cx - 41, 190, cx + 41, 272], 0, 180, fill=stripe if i % 2 == 0 else "#eef0f3", outline=OL, width=14)
    circle(d, 200, 312, 22, "#e8b931", width=12)
    circle(d, 300, 312, 22, "#3d8bff" if name == "ui_stall" else "#3fbf5f", width=12)
    save(img, name)


def ui_search():
    """Investigação: lupa sobre uma pegada."""
    img, d = new()
    for x, y, r in ((150, 340, 34), (200, 290, 26), (110, 286, 26), (162, 240, 22)):
        circle(d, x, y, r, "#8a5a36", width=12)
    poly(d, [(318, 300), (356, 270), (470, 384), (432, 414)], "#8a5a36")  # cabo
    circle(d, 268, 210, 128, "#9fd3ff")
    d.ellipse([186, 128, 300, 200], fill="#e6f4ff")
    d.ellipse([140, 82, 396, 338], outline=OL, width=W)
    d.ellipse([158, 100, 378, 320], outline="#c0c4cc", width=22)
    save(img, "ui_search")


def ui_trophy():
    """Promoção: troféu dourado."""
    img, d = new()
    for side in (-1, 1):  # alças
        cx = 256 + side * 150
        d.ellipse([cx - 70, 120, cx + 70, 260], outline=OL, width=58)
        d.ellipse([cx - 70, 120, cx + 70, 260], outline="#e8b931", width=26)
    poly(d, [(130, 90), (382, 90), (360, 230), (300, 290), (212, 290), (152, 230)], "#e8b931")
    d.polygon([(150, 104), (230, 104), (210, 220), (170, 220)], fill="#f7dc7a")
    rrect(d, [228, 286, 284, 360], 10, "#c99a3a")
    rrect(d, [150, 356, 362, 440], 18, "#8a5a36")
    rrect(d, [196, 378, 316, 414], 8, "#e8b931", width=10)
    save(img, "ui_trophy")


def _star_points(cx, cy, r_out, r_in, n=5):
    import math
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        ang = -math.pi / 2 + i * math.pi / n
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def grade(name, left, right):
    """Estrela da nota das Hunter Trials (cheia, meia ou vazia); diferente da ★ de dificuldade."""
    img, d = new()
    pts = _star_points(256, 272, 236, 100)
    d.polygon(pts, fill=right)
    if left != right:  # meia: a metade esquerda pintada
        half = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(half).polygon(pts, fill=left)
        half = half.crop((0, 0, 256, S))
        img.paste(half, (0, 0), half)
        d = ImageDraw.Draw(img)
    if left != "#3a3d44":  # brilho por cima (camada separada, para misturar em vez de apagar)
        glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(glow).polygon(_star_points(214, 222, 70, 30), fill=(255, 255, 255, 110))
        img.alpha_composite(glow)
        d = ImageDraw.Draw(img)
    d.line(pts + [pts[0]], fill=OL, width=W, joint="curve")
    for p in pts:
        d.ellipse([p[0] - W / 2, p[1] - W / 2, p[0] + W / 2, p[1] + W / 2], fill=OL)
    save(img, name)


ui_backpack()
ui_book()
ui_check()
ui_cross()
ui_warning()
ui_forge()
ui_shop()
ui_stall()
ui_stall("ui_market", "#3d8bff")
ui_search()
ui_trophy()
grade("grade_full", "#ffc83d", "#ffc83d")
grade("grade_half", "#ffc83d", "#3a3d44")
grade("grade_empty", "#3a3d44", "#3a3d44")
# As insígnias (badge_<cor>) vêm das moedas que o Henrique mandou (36×34 px), ampliadas sem
# borrar para 128 px; não são desenhadas aqui.

print(len(list(OUTDIR.glob("*.png"))), "ícones em", OUTDIR)
