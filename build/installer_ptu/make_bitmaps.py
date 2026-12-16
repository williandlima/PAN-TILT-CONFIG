"""Gera as imagens do assistente do instalador do PAN-TILT CONFIG (azul-marinho e laranja).

Uso: python build/installer_ptu/make_bitmaps.py <versão> <pasta de saída>
Saída: welcome.bmp (328x628, lateral das telas de boas-vindas e conclusão)
       header.bmp  (300x114, canto do cabeçalho das demais telas)
As imagens têm o dobro do tamanho padrão do NSIS (164x314 e 150x57) e o
instalador as reduz mantendo a proporção: ficam nítidas em telas com escala 200 %.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "src/commbench/assets"
NAVY, NAVY2, ORANGE, WHITE = "#0B1A30", "#13294A", "#FF8C1A", "#E6EDF7"


def font(size: int, bold: bool = True):
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
                 ("arialbd.ttf" if bold else "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def centered(d: ImageDraw.ImageDraw, w: int, y: int, text: str, f, fill) -> None:
    x0, _, x1, _ = d.textbbox((0, 0), text, font=f)
    d.text(((w - (x1 - x0)) // 2, y), text, font=f, fill=fill)


def welcome(version: str) -> Image.Image:
    w, h = 328, 628
    im = Image.new("RGB", (w, h), NAVY)
    d = ImageDraw.Draw(im)
    # faixa diagonal suave + barra laranja à direita
    for i in range(h):
        t = i / h
        c = tuple(int(a + (b - a) * t) for a, b in ((0x0B, 0x13), (0x1A, 0x29), (0x30, 0x4A)))
        d.line([(0, i), (w, i)], fill=c)
    d.rectangle([w - 8, 0, w, h], fill=ORANGE)
    icon = Image.open(ASSETS / "pantiltconfig.png").convert("RGBA").resize((176, 176), Image.LANCZOS)
    im.paste(icon, ((w - 8 - 176) // 2, 110), icon)
    centered(d, w - 8, 318, "PAN-TILT", font(40), WHITE)
    centered(d, w - 8, 366, "CONFIG", font(40), ORANGE)
    d.line([(70, 428), (w - 78, 428)], fill=ORANGE, width=3)
    centered(d, w - 8, 444, "Configuração e teste", font(20, False), WHITE)
    centered(d, w - 8, 472, "FLIR PTU-D300E", font(20, False), WHITE)
    centered(d, w - 8, 560, f"Versão {version}", font(18, False), "#9FB3CF")
    return im


def header() -> Image.Image:
    w, h = 300, 114
    im = Image.new("RGB", (w, h), NAVY)
    d = ImageDraw.Draw(im)
    d.rectangle([0, h - 6, w, h], fill=ORANGE)
    logo = Image.open(ASSETS / "pantiltconfig_logo.png").convert("RGBA")
    lw = w - 24
    lh = round(logo.height * lw / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    im.paste(logo, (12, (h - 6 - lh) // 2), logo)
    return im


if __name__ == "__main__":
    ver, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    welcome(ver).save(out / "welcome.bmp")
    header().save(out / "header.bmp")
    print("imagens do instalador em", out)
