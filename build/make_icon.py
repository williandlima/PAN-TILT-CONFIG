"""Gera src/commbench/assets/commbench.png e .ico (azul-marinho + laranja).

Uso: python build/make_icon.py   (requer Pillow; os arquivos gerados já vão no repositório)
"""

from pathlib import Path

from PIL import Image, ImageDraw

NAVY, PANEL, ORANGE, RX = (11, 26, 48), (24, 52, 98), (255, 140, 26), (124, 196, 255)
OUT = Path(__file__).resolve().parent.parent / "src" / "commbench" / "assets"


def draw(size: int = 1024) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.2), fill=NAVY)
    d.rounded_rectangle([int(s * .04)] * 2 + [int(s * .96)] * 2, radius=int(s * .17),
                        outline=PANEL, width=max(1, int(s * .02)))
    w = int(s * 0.085)
    # seta TX (laranja) para a direita
    y1 = int(s * 0.38)
    d.line([(s * .2, y1), (s * .74, y1)], fill=ORANGE, width=w)
    d.polygon([(s * .82, y1), (s * .66, y1 - s * .13), (s * .66, y1 + s * .13)], fill=ORANGE)
    # seta RX (azul) para a esquerda
    y2 = int(s * 0.64)
    d.line([(s * .26, y2), (s * .8, y2)], fill=RX, width=w)
    d.polygon([(s * .18, y2), (s * .34, y2 - s * .13), (s * .34, y2 + s * .13)], fill=RX)
    return img


def wizard_images(out: Path) -> None:
    """Imagens do assistente de instalação (Inno Setup, estilo moderno)."""
    out.mkdir(parents=True, exist_ok=True)
    # lateral grande: 164x314 @ até 2x
    for scale in (1, 2):
        w, h = 164 * scale, 314 * scale
        img = Image.new("RGB", (w, h), NAVY)
        d = ImageDraw.Draw(img)
        d.rectangle([w - 4 * scale, 0, w, h], fill=ORANGE)
        ico = draw(512).resize((int(w * .6),) * 2, Image.LANCZOS)
        img.paste(ico, ((w - ico.width) // 2, int(h * .3)), ico)
        img.save(out / f"wizard_large_{scale}x.bmp")
    for scale in (1, 2):
        sz = 55 * scale
        img = Image.new("RGB", (sz, sz), (255, 255, 255))
        ico = draw(512).resize((sz, sz), Image.LANCZOS)
        img.paste(ico, (0, 0), ico)
        img.save(out / f"wizard_small_{scale}x.bmp")


if __name__ == "__main__":
    wizard_images(Path(__file__).resolve().parent / "installer_assets")
    OUT.mkdir(parents=True, exist_ok=True)
    big = draw(1024)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "commbench.png")
    big.save(OUT / "commbench.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                           (128, 128), (256, 256)])
    print("ícones gerados em", OUT)
