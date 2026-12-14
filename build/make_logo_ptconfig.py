"""Gera a logo do PAN-TILT CONFIG (símbolo + nome), em azul-marinho e laranja.

Saídas em src/commbench/assets/:
  pantiltconfig.png       ícone 256 px (janela, atalho)
  pantiltconfig.ico       ícone Windows multi-resolução
  pantiltconfig_logo.png  logo horizontal (símbolo + nome) para documentos
Uso: python build/make_logo_ptconfig.py   (requer Pillow)
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

NAVY, NAVY_DARK, PANEL = (11, 26, 48), (8, 20, 38), (24, 52, 98)
ORANGE, WHITE, RX = (255, 140, 26), (230, 237, 245), (124, 196, 255)
OUT = Path(__file__).resolve().parent.parent / "src" / "commbench" / "assets"
FONT_CANDIDATES = ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _arrow_arc(d: ImageDraw.ImageDraw, box, start, end, width, color, head=True):
    """Arco com ponta de seta no fim (graus no sentido do PIL)."""
    d.arc(box, start, end, fill=color, width=width)
    if not head:
        return
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    rx, ry = (box[2] - box[0]) / 2 - width / 2, (box[3] - box[1]) / 2 - width / 2
    a = math.radians(end)
    px, py = cx + rx * math.cos(a), cy + ry * math.sin(a)
    # direção tangente (sentido crescente do ângulo)
    tx, ty = -rx * math.sin(a), ry * math.cos(a)
    n = math.hypot(tx, ty)
    tx, ty = tx / n, ty / n
    nx, ny = -ty, tx
    L = width * 2.6
    tip = (px + tx * L * 0.9, py + ty * L * 0.9)
    left = (px + nx * L * 0.75, py + ny * L * 0.75)
    right = (px - nx * L * 0.75, py - ny * L * 0.75)
    d.polygon([tip, left, right], fill=color)


def symbol(size: int = 1024, background: bool = True) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if background:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * .2), fill=NAVY)
        d.rounded_rectangle([int(s * .035)] * 2 + [int(s * .965)] * 2, radius=int(s * .17),
                            outline=PANEL, width=max(1, int(s * .018)))
    cx = s * .5
    # base (pé) e eixo de pan
    d.rounded_rectangle([cx - s * .20, s * .74, cx + s * .20, s * .80], radius=s * .02, fill=WHITE)
    d.rectangle([cx - s * .045, s * .64, cx + s * .045, s * .75], fill=WHITE)
    # garfo (yoke) em U
    d.rounded_rectangle([cx - s * .24, s * .585, cx + s * .24, s * .65], radius=s * .02, fill=WHITE)
    d.rounded_rectangle([cx - s * .24, s * .30, cx - s * .17, s * .65], radius=s * .02, fill=WHITE)
    d.rounded_rectangle([cx + s * .17, s * .30, cx + s * .24, s * .65], radius=s * .02, fill=WHITE)
    # cabeça (payload) inclinada levemente + lente
    head = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    hd = ImageDraw.Draw(head)
    hd.rounded_rectangle([cx - s * .15, s * .33, cx + s * .15, s * .53], radius=s * .045, fill=RX)
    hd.ellipse([cx + s * .015, s * .375, cx + s * .115, s * .475], fill=NAVY)
    hd.ellipse([cx + s * .04, s * .40, cx + s * .09, s * .45], fill=ORANGE)
    head = head.rotate(-12, center=(cx, s * .43), resample=Image.BICUBIC)
    img.alpha_composite(head)
    # pivô do tilt
    for x in (cx - s * .205, cx + s * .205):
        d.ellipse([x - s * .028, s * .40, x + s * .028, s * .456], fill=ORANGE)
    w = max(2, int(s * .035))
    # seta de PAN: elipse em volta da base
    _arrow_arc(d, [cx - s * .36, s * .70, cx + s * .36, s * .88], 200, 340, w, ORANGE)
    # seta de TILT: arco sobre a cabeça
    _arrow_arc(d, [cx - s * .33, s * .10, cx + s * .33, s * .62], 215, 300, w, ORANGE)
    return img


def wordmark(height: int = 300) -> Image.Image:
    h = height
    sym = symbol(h * 4).resize((h, h), Image.LANCZOS)
    f1, f2 = _font(int(h * .36)), _font(int(h * .36))
    pad = int(h * .18)
    d0 = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    w1 = d0.textlength("PAN-TILT ", font=f1)
    w2 = d0.textlength("CONFIG", font=f2)
    width = int(h + pad + w1 + w2 + pad)
    img = Image.new("RGBA", (width, h), NAVY_DARK + (255,))
    img.alpha_composite(sym, (0, 0))
    d = ImageDraw.Draw(img)
    y = int(h * .30)
    x = h + pad
    d.text((x, y), "PAN-TILT ", font=f1, fill=WHITE)
    d.text((x + w1, y), "CONFIG", font=f2, fill=ORANGE)
    sub = _font(int(h * .11))
    d.text((x + 4, int(h * .72)), "configuração e comando de pan-tilt", font=sub, fill=(138, 155, 181))
    d.rectangle([x, int(h * .69), x + w1 + w2, int(h * .69) + max(2, h // 75)], fill=ORANGE)
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    big = symbol(1024)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "pantiltconfig.png")
    big.save(OUT / "pantiltconfig.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                                               (64, 64), (128, 128), (256, 256)])
    wordmark(300).save(OUT / "pantiltconfig_logo.png")
    print("logo gerada em", OUT)
