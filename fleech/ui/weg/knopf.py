"""Knöpfe der neuen Oberfläche: Hauptaktion, gerahmt, leise, löschen.

Selbst gezeichnet, weil ein `QPushButton` neben dem Wort keine zweite, leisere Schrift
für die Taste kennt („Kopieren  Strg+C“). Je Fläche gibt es höchstens eine Hauptaktion.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from ..theme import (
    AUF_TAT, BORDER_CONTROL, CARD, DEAKTIVIERT, FEHLER, FS_TEXT, RADIUS_MITTEL, ROW_HOVER,
    TAT, TAT_GEDRUECKT, TAT_HOVER, TEXT,
)

HOEHE = 34
FLACH = 30            # in flachen Fenstern
QUITTUNG_MS = 1600    # so lange steht „Kopiert“ da
_ZEICHEN = 18         # Platz für Dreieck oder Quadrat vor dem Text


class Knopf(QAbstractButton):
    """`tat` benennt, was der Knopf auslöst; `getan` meldet genau diesen Namen."""

    getan = Signal(str)

    def __init__(self, text: str, tat: str = "", art: str = "leise", taste: str = "",
                 parent=None):
        super().__init__(parent)
        self.tat, self.art, self.taste = tat, art, taste
        self.zeichen = ""            # "spiel" oder "halt"
        self._hoehe = HOEHE
        self._quittung = ""
        self._uhr: QTimer | None = None
        schrift = QFont(self.font())
        schrift.setPointSizeF(FS_TEXT)
        schrift.setWeight(QFont.Medium)
        self.setFont(schrift)
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.clicked.connect(self._melde)

    def _melde(self) -> None:
        self.getan.emit(self.tat)

    def setze_flach(self, flach: bool) -> None:
        self._hoehe = FLACH if flach else HOEHE
        self.updateGeometry()

    def setze_zeichen(self, zeichen: str) -> None:
        self.zeichen = zeichen
        self.updateGeometry()
        self.update()

    def quittiere(self, text: str) -> None:
        """Kurz `text` zeigen („Kopiert“). Der Knopf bleibt so breit, wie er war."""
        self._quittung = text
        if self._uhr is None:
            self._uhr = QTimer(self)
            self._uhr.setSingleShot(True)
            self._uhr.timeout.connect(self._quittung_weg)
        self._uhr.start(QUITTUNG_MS)
        self.update()

    def quittung(self) -> str:
        return self._quittung

    def _quittung_weg(self) -> None:
        self._quittung = ""
        self.update()

    # -- Maße und Zeichnen -------------------------------------------------------------

    def _rand(self) -> int:
        return 14 if self.art in ("haupt", "rahmen") else 8

    def _tastenschrift(self) -> QFont:
        schrift = QFont(self.font())
        schrift.setWeight(QFont.Normal)
        return schrift

    def sizeHint(self) -> QSize:
        b = QFontMetricsF(self.font()).horizontalAdvance(self.text())
        if self.taste:
            b += 8 + QFontMetricsF(self._tastenschrift()).horizontalAdvance(self.taste)
        return QSize(ceil(b) + 1 + 2 * self._rand() + (_ZEICHEN if self.zeichen else 0),
                     self._hoehe)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _farben(self) -> tuple[str | None, str | None, str]:
        """(Fläche, Rahmen, Schrift)"""
        ueber, unten = self.underMouse() and self.isEnabled(), self.isDown()
        if not self.isEnabled():
            return None, (BORDER_CONTROL if self.art in ("haupt", "rahmen") else None), DEAKTIVIERT
        if self.art == "haupt":
            return (TAT_GEDRUECKT if unten else TAT_HOVER if ueber else TAT), None, AUF_TAT
        if self.art == "rahmen":
            return (ROW_HOVER if unten else CARD), (TEXT if ueber else BORDER_CONTROL), TEXT
        flaeche = ROW_HOVER if ueber or unten else None
        return flaeche, None, FEHLER if self.art == "gefahr" else TEXT

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        flaeche, rahmen, schrift = self._farben()
        p.setBrush(QColor(flaeche) if flaeche else Qt.NoBrush)
        p.setPen(QPen(QColor(rahmen), 1.5) if rahmen else Qt.NoPen)
        rand = 0.75 if rahmen else 0
        p.drawRoundedRect(QRectF(self.rect()).adjusted(rand, rand, -rand, -rand),
                          RADIUS_MITTEL, RADIUS_MITTEL)
        fm = QFontMetricsF(self.font())
        linie = (self.height() - fm.height()) / 2 + fm.ascent()
        x = float(self._rand())
        p.setPen(QColor(schrift))
        if self._quittung:
            p.drawText(QRectF(self.rect()), Qt.AlignCenter,
                       fm.elidedText(self._quittung, Qt.ElideRight, self.width() - 6))
            p.end()
            return
        if self.zeichen:
            self._male_zeichen(p, x, self.height() / 2, schrift)
            x += _ZEICHEN
        p.setPen(QColor(schrift))
        p.drawText(QPointF(x, linie), self.text())
        if self.taste:
            p.setFont(self._tastenschrift())
            p.setOpacity(0.8)
            p.drawText(QPointF(x + fm.horizontalAdvance(self.text()) + 8, linie), self.taste)
        p.end()

    def _male_zeichen(self, p: QPainter, x: float, mitte: float, farbe: str) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(farbe))
        if self.zeichen == "halt":
            p.drawRect(QRectF(x + 1, mitte - 4.5, 9, 9))
        else:
            p.drawPolygon([QPointF(x + 1, mitte - 5), QPointF(x + 10, mitte),
                           QPointF(x + 1, mitte + 5)])

    def keyPressEvent(self, event) -> None:
        # Leertaste kann QAbstractButton von selbst, Enter nicht.
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)
