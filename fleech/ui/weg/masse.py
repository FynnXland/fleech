"""Die drei Höhenstufen des Rahmens: Kopfzeile, Band und Fußzeile.

Das Fenster gehört den Seiten, nicht dem Rahmen. Das Band hat deshalb zwei Höhen: offen mit
Spur (nur beim Verlauf) und zu, eine Zeile mit Name und Angabe (Nutzer, 2026-12-28: „so
groß, dass sie meine Ansicht blockieren“). Unter 640 px Höhe ist alles noch flacher.
"""

from __future__ import annotations

from typing import NamedTuple

SCHMAL_UNTER = 960
NIEDRIG_UNTER = 640


class Stufe(NamedTuple):
    name: str
    kopf: int
    band: int
    band_zu: int
    fuss: int
    rand: int            # links und rechts vom Inhalt


HOCH = Stufe("hoch", 48, 98, 36, 42, 24)
SCHMAL = Stufe("schmal", 44, 78, 34, 42, 16)
FLACH = Stufe("flach", 40, 56, 30, 34, 16)


def stufe(breite: int, hoehe: int) -> Stufe:
    if hoehe < NIEDRIG_UNTER:
        return FLACH
    return SCHMAL if breite < SCHMAL_UNTER else HOCH
