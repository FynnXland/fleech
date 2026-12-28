"""Das Zeichen von Fleech als reine Geometrie: Stimme wird Text.

Zwei kurze Balken sind die Stimme, der lange Balken ist der Stamm eines F, dessen
Querstriche wie zwei Textzeilen nach rechts laufen. Ohne Qt und ohne Pillow, weil beide
daraus zeichnen: die App (`ui/marke.py`) und `packaging/make_icons.py`.

Jeder Balken: (x0, y0, x1, y1) im Einheitsquadrat, Enden immer rund.
"""

from __future__ import annotations

_B = 0.13    # Strichstaerke
_OBEN, _UNTEN = 0.08, 0.92

ZEICHEN = (
    (0.0, 0.355, _B, 0.645),                          # Stimme, leise
    (0.195, 0.225, 0.195 + _B, 0.775),                # Stimme, laut
    (0.39, _OBEN, 0.39 + _B, _UNTEN),                 # Stamm
    (0.39, _OBEN, 1.0, _OBEN + _B),                   # erste Zeile
    (0.39, 0.435, 0.855, 0.435 + _B),                 # zweite Zeile
)

# Fuer 16 bis 24 px: ein Stimmbalken weniger, dafuer breitere Striche — fuenf Striche
# auf 11 Bildpunkten laufen sonst ineinander.
_K = 0.19
ZEICHEN_KLEIN = (
    (0.0, 0.27, _K, 0.73),
    (0.32, 0.04, 0.32 + _K, 0.96),
    (0.32, 0.04, 1.0, 0.04 + _K),
    (0.32, 0.42, 0.86, 0.42 + _K),
)
KLEIN_BIS = 24


def balken(groesse: float) -> tuple:
    """Die passende Fassung fuer eine Kachel dieser Kantenlaenge (in Bildpunkten)."""
    return ZEICHEN_KLEIN if groesse <= KLEIN_BIS else ZEICHEN
