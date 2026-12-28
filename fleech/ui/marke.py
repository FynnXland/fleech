"""Das Fleech-Zeichen zeichnen — Kopf des Fensters, Tray und Startfenster."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap

from ..markenzeichen import balken


def male_zeichen(p: QPainter, feld: QRectF, farbe: str, pixel: float | None = None) -> None:
    """Zeichen in `feld` malen. `pixel` = Kantenlaenge am Bildschirm, falls abweichend."""
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(farbe))
    for x0, y0, x1, y1 in balken(pixel or feld.width()):
        r = QRectF(feld.x() + x0 * feld.width(), feld.y() + y0 * feld.height(),
                   (x1 - x0) * feld.width(), (y1 - y0) * feld.height())
        rund = min(r.width(), r.height()) / 2
        p.drawRoundedRect(r, rund, rund)


def zeichen_pixmap(farbe: str, size: int, dpr: float = 1.0, rand: float = 0.0) -> QPixmap:
    """Zeichen auf durchsichtigem Grund, in Geraetepixeln gerendert (scharf auf HiDPI)."""
    px = max(1, round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    male_zeichen(p, QRectF(px * rand, px * rand, px * (1 - 2 * rand), px * (1 - 2 * rand)), farbe)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm
