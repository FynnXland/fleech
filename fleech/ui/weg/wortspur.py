"""Die Spur eines Diktats: Balken der Stimme, Striche der Wörter, Zeilen des Formats.

Stimme sieht aus wie in der Pille. Danach ist ein Strich ein Wort: gehört als flacher
Strich, gestrichen hohl, geformt in Zeilen. Nur Zeichenfunktionen, kein Zustand.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

BALKEN, BALKEN_SCHRITT = 3, 6
_OHNE_TON = 0.35         # gleich hohe Balken, wenn keine Aufnahme da ist


def _rund(p: QPainter, x: float, y: float, b: float, h: float) -> None:
    r = min(b, h) / 2
    p.drawRoundedRect(QRectF(x, y, b, h), r, r)


def fasse_zusammen(werte, n: int) -> list[float]:
    """`werte` auf `n` Balken bringen: weniger durch Mitteln, mehr durch Wiederholen."""
    if not werte or n <= 0:
        return [_OHNE_TON] * max(0, n)
    m = len(werte)
    aus = []
    for i in range(n):
        teil = werte[i * m // n:max(i * m // n + 1, (i + 1) * m // n)]
        aus.append(sum(teil) / len(teil))
    return aus


def male_stimme(p: QPainter, feld: QRectF, pegel, farbe: str) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(farbe))
    for i, wert in enumerate(fasse_zusammen(pegel, int(feld.width() // BALKEN_SCHRITT))):
        h = max(BALKEN, wert * feld.height())
        _rund(p, feld.x() + i * BALKEN_SCHRITT, feld.center().y() - h / 2, BALKEN, h)


def lege_striche(laengen: list[int], breite: float, zeilen: int, luecke: float = 2.5) -> list:
    """Reine Rechnung: Wortlängen → (nummer, zeile, x, breite). Lange Diktate werden
    enger gezeichnet, bis sie passen; was dann noch übersteht, entfällt hinten."""
    for mass in (1.9, 1.5, 1.1, 0.8, 0.5):
        aus, zeile, x = [], 0, 0.0
        for i, laenge in enumerate(laengen):
            b = min(breite, max(3.0, mass * min(laenge, 14) + 1))
            if x and x + b > breite:
                zeile, x = zeile + 1, 0.0
            if zeile >= zeilen:
                break
            aus.append((i, zeile, x, b))
            x += b + luecke
        if len(aus) == len(laengen):
            break
    return aus


def male_woerter(p: QPainter, feld: QRectF, gehoert, farbe: str) -> None:
    hoehe, schritt = 7.0, 11.0
    zeilen = max(1, int((feld.height() + schritt - hoehe) // schritt))
    striche = lege_striche([len(w) for w, _ in gehoert], feld.width(), zeilen)
    if not striche:
        return
    belegt = striche[-1][1] * schritt + hoehe
    oben = feld.center().y() - belegt / 2
    for i, zeile, x, b in striche:
        y = oben + zeile * schritt
        if gehoert[i][1]:                        # gestrichen: nur der Umriss
            p.setPen(QPen(QColor(farbe), 1.2))
            p.setBrush(Qt.NoBrush)
            _rund(p, feld.x() + x + 0.6, y + 0.6, max(1.8, b - 1.2), hoehe - 1.2)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(farbe))
            _rund(p, feld.x() + x, y, b, hoehe)


def male_format(p: QPainter, feld: QRectF, text: str, farbe: str) -> None:
    """Der fertige Text als Miniatur: jeder Absatz beginnt eine neue Zeile."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(farbe))
    hoehe, schritt = 4.0, 9.0
    breite = min(feld.width(), 190.0)
    zeilen = max(1, int((feld.height() + schritt - hoehe) // schritt))
    aus, belegt = [], 0
    for absatz in (a.split() for a in (text or "").splitlines()):
        if not absatz or belegt >= zeilen:
            continue
        striche = lege_striche([len(w) for w in absatz], breite, zeilen - belegt)
        aus += [(belegt + zeile, x, b) for _i, zeile, x, b in striche]
        belegt += striche[-1][1] + 1
    oben = feld.center().y() - (belegt * schritt - (schritt - hoehe)) / 2
    for zeile, x, b in aus:
        _rund(p, feld.x() + x, oben + zeile * schritt, b, hoehe)
