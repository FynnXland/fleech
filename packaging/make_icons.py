"""Leitet aus dem Brand-Design PNG + Windows-ICO ab (Pillow, kein externer Renderer).

Aufruf:  python packaging/make_icons.py   (packaging/build.py ruft es bei jedem Build auf)
Erzeugt: assets/logo_512.png, assets/logo_256.png, assets/logo_128.png,
         assets/fleech.ico (16–256 multi-res).

Die Geometrie steht in fleech/markenzeichen.py, dieselbe zeichnet die App. logo.svg
entsteht hier ebenfalls.
Das Skript liegt in packaging/, damit es nicht mit assets/ in die App gebündelt wird.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fleech.markenzeichen import KLEIN_BIS, ZEICHEN, balken  # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent / "assets"
RENDER = 1024  # groß rendern, dann sauber herunterskalieren

GRUND = (0x35, 0xC0, 0xD8)   # Fleech-Blau
TINTE = (0x0E, 0x21, 0x26)
KACHEL_RUND = 0.22
ZEICHEN_ANTEIL = 0.62        # Kantenlaenge des Zeichens an der Kachel
ZEICHEN_ANTEIL_KLEIN = 0.72


def _feld(groesse: int) -> tuple[float, float]:
    """(Kantenlaenge, Rand) des Zeichens, beides als Anteil der Kachel."""
    a = ZEICHEN_ANTEIL_KLEIN if groesse <= KLEIN_BIS else ZEICHEN_ANTEIL
    return a, (1 - a) / 2


def render_tile(groesse: int) -> Image.Image:
    """Kachel fuer genau diese Groesse: gross zeichnen, dann sauber verkleinern."""
    img = Image.new("RGBA", (RENDER, RENDER), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, RENDER - 1, RENDER - 1], int(RENDER * KACHEL_RUND), fill=GRUND)
    a, rand = _feld(groesse)
    for x0, y0, x1, y1 in balken(groesse):
        box = [RENDER * (rand + a * v) for v in (x0, y0, x1, y1)]
        draw.rounded_rectangle(box, min(box[2] - box[0], box[3] - box[1]) / 2, fill=TINTE)
    return img.resize((groesse, groesse), Image.LANCZOS)


def svg() -> str:
    a, rand = _feld(256)
    hexa = "#%02X%02X%02X"
    zeilen = []
    for x0, y0, x1, y1 in ZEICHEN:
        b, h = 256 * a * (x1 - x0), 256 * a * (y1 - y0)
        zeilen.append(f'    <rect x="{256 * (rand + a * x0):.1f}" y="{256 * (rand + a * y0):.1f}" '
                      f'width="{b:.1f}" height="{h:.1f}" rx="{min(b, h) / 2:.1f}"/>')
    return ('<svg width="256" height="256" viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg">\n'
            "  <!-- Fleech: Stimme wird Text. Erzeugt von packaging/make_icons.py -->\n"
            f'  <rect width="256" height="256" rx="{256 * KACHEL_RUND:.0f}" fill="{hexa % GRUND}"/>\n'
            f'  <g fill="{hexa % TINTE}">\n' + "\n".join(zeilen) + "\n  </g>\n</svg>\n")


def main() -> None:
    for px in (512, 256, 128):
        render_tile(px).save(ASSETS / f"logo_{px}.png")
    kacheln = [render_tile(s) for s in (16, 20, 24, 32, 48, 64, 128, 256)]
    kacheln[-1].save(ASSETS / "fleech.ico", sizes=[k.size for k in kacheln],
                     append_images=kacheln[:-1])
    (ASSETS / "logo.svg").write_text(svg(), encoding="utf-8")
    print("Assets geschrieben:", ", ".join(p.name for p in sorted(ASSETS.glob("logo_*.png"))),
          "+ fleech.ico, logo.svg")


if __name__ == "__main__":
    main()
