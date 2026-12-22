"""Génère logo blanc, icône .ico et icône tray à partir de assets/logo.png."""
from pathlib import Path
from PIL import Image

A = Path(__file__).resolve().parents[1] / "assets"
src = Image.open(A / "logo.png").convert("RGBA")
alpha = src.split()[3]

def recolor(rgb):
    out = Image.new("RGBA", src.size, rgb + (0,))
    out.putalpha(alpha)
    return out

recolor((255, 255, 255)).save(A / "logo_white.png")
# Icône exécutable : curseur noir sur pastille blanche arrondie (lisible partout)
size = 256
badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
from PIL import ImageDraw
d = ImageDraw.Draw(badge)
d.rounded_rectangle((0, 0, size - 1, size - 1), radius=56, fill=(255, 255, 255, 255))
glyph = src.resize((168, 168), Image.LANCZOS)
badge.alpha_composite(glyph, (44, 44))
badge.save(A / "skydock.png")
badge.save(A / "skydock.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("assets OK")
