"""Wartezeit je Tag: ein Punkt fuer den Median, ein Strich hinauf bis zum p90.

Die Laenge des Strichs IST die Aussage: Kurz heisst, ein Tag lief gleichmaessig; lang
heisst, manche Diktate brauchten deutlich laenger. Anlass (Nutzer, 2026-12-22): „mal
dauert es laenger, mal kuerzer — konsistenter machen."

Eine Farbe, Achse ab null, Tage ohne Diktat bleiben leer. Einzelne Extremtage wuerden
alle anderen platt druecken; sie enden an der Oberkante mit einem Dreieck, den wahren
Wert nennt der Tooltip.
"""

from __future__ import annotations

import datetime as _dt
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ...i18n import dezimal, tr
from ...kennzahlen import NEUN_VON_ZEHN_AB, Tageswert, perzentil
from ..theme import (
    ACCENT, ACCENT_DIM, BG, FONT_MONO, FS_KLEIN, MUTED, TEXT_2, TRACK,
)
from ..anzeigetext import datum, tag_kurz

_LINKS, _RECHTS, _OBEN, _UNTEN = 54, 8, 12, 22        # links passt „0,25 s“


def oberkante(werte: list[Tageswert]) -> float:
    """Achsenende in Sekunden: ueber neun von zehn p90-Werten, auf eine glatte Zahl."""
    if not werte:
        return 1.0
    roh = perzentil(sorted(w.p90_ms for w in werte), 0.9) / 1000 * 1.15
    roh = max(roh, max(w.median_ms for w in werte) / 1000 * 1.1, 0.5)
    schritt = 10 ** math.floor(math.log10(roh))
    return next(f * schritt for f in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if f * schritt >= roh)


def satz(w: Tageswert) -> str:
    mitte, hoch = dezimal(w.median_ms / 1000, 1), dezimal(w.p90_ms / 1000, 1)
    if w.diktate == 1:
        zeile = f"{mitte} s"
    elif w.diktate < NEUN_VON_ZEHN_AB:
        zeile = tr("Median {median} s · höchstens {p90} s", median=mitte, p90=hoch)
    else:
        zeile = tr("Median {median} s · 9 von 10 höchstens {p90} s", median=mitte, p90=hoch)
    anzahl = tr("1 Diktat") if w.diktate == 1 else tr("{n} Diktate", n=w.diktate)
    return f"{datum(w.tag)} · {anzahl}\n{zeile}"


class WartezeitDiagramm(QWidget):
    def __init__(self):
        super().__init__()
        self._werte: dict[_dt.date, Tageswert] = {}
        self._tage: list[_dt.date] = []
        self._oben = 1.0
        self._aktiv: _dt.date | None = None
        self.setFixedHeight(190)
        self.setMouseTracking(True)

    def zeige(self, werte: list[Tageswert], tage: int, heute: _dt.date | None = None) -> None:
        heute = heute or _dt.date.today()
        self._tage = [heute - _dt.timedelta(days=i) for i in range(tage - 1, -1, -1)]
        self._werte = {w.tag: w for w in werte if w.tag >= self._tage[0]}
        self._oben = oberkante(list(self._werte.values()))
        # Bildschirmleser bekommen die Zahlen, die andere sehen.
        self.setAccessibleName(tr("Wartezeit je Tag"))
        self.setAccessibleDescription("\n".join(satz(w) for w in self._werte.values()))
        self.update()

    # -- Geometrie --------------------------------------------------------------------

    def _x(self, i: int) -> float:
        breite = self.width() - _LINKS - _RECHTS
        return _LINKS + (i + 0.5) * breite / max(1, len(self._tage))

    def _y(self, sekunden: float) -> float:
        hoehe = self.height() - _OBEN - _UNTEN
        return _OBEN + hoehe * (1 - min(sekunden, self._oben) / self._oben)

    # -- Malen ------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        schrift = QFont(FONT_MONO)
        schrift.setPointSizeF(FS_KLEIN)
        p.setFont(schrift)
        self._male_achsen(p, QFontMetrics(schrift))
        dicke = max(3.0, min(8.0, (self.width() - _LINKS) / max(1, len(self._tage)) * 0.4))
        for i, tag in enumerate(self._tage):
            w = self._werte.get(tag)
            if w is None:
                continue
            x, unten, oben = self._x(i), self._y(w.median_ms / 1000), self._y(w.p90_ms / 1000)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ACCENT_DIM))
            p.setOpacity(1.0 if tag == self._aktiv else 0.55)
            p.drawRoundedRect(QRectF(x - dicke / 2, oben, dicke, max(2.0, unten - oben)),
                              dicke / 2, dicke / 2)
            p.setOpacity(1.0)
            if w.p90_ms / 1000 > self._oben:
                p.setBrush(QColor(TEXT_2))
                p.drawPolygon([QPointF(x - 4, _OBEN - 3), QPointF(x + 4, _OBEN - 3),
                               QPointF(x, _OBEN - 9)])
            # Ring in der Grundfarbe trennt den Punkt vom Strich.
            r = max(4.0, dicke / 2 + 1.5)
            p.setPen(QPen(QColor(BG), 2))
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(QPointF(x, unten), r, r)

    def _male_achsen(self, p: QPainter, fm: QFontMetrics) -> None:
        linie = QColor(TRACK)
        for anteil in (0, 0.5, 1):
            y = self._y(self._oben * anteil)
            p.setPen(QPen(linie, 1))
            p.drawLine(QPointF(_LINKS, y), QPointF(self.width() - _RECHTS, y))
            p.setPen(QColor(MUTED))
            wert = self._oben * anteil
            text = "0" if not anteil else dezimal(wert, 0 if wert == int(wert) else
                                                  1 if round(wert, 1) == round(wert, 3) else 2) + " s"
            p.drawText(QRectF(0, y - 9, _LINKS - 8, 18), Qt.AlignRight | Qt.AlignVCenter, text)
        # So viele Tagesbeschriftungen, wie ohne Gedraenge passen; der letzte immer.
        breite = fm.horizontalAdvance("00.00.") + 14
        jeder = max(1, math.ceil(breite * len(self._tage)
                                 / max(1, self.width() - _LINKS - _RECHTS)))
        for i in range(len(self._tage) - 1, -1, -jeder):
            text = tag_kurz(self._tage[i])
            w = fm.horizontalAdvance(text)
            x = min(max(self._x(i) - w / 2, _LINKS), self.width() - w)
            p.drawText(QPointF(x, self.height() - 5), text)

    # -- Zeigen -----------------------------------------------------------------------

    def _tag_bei(self, x: float) -> _dt.date | None:
        """Der naechste Tag MIT Diktaten — die Trefferflaeche ist groesser als der Strich."""
        spalte = (self.width() - _LINKS - _RECHTS) / max(1, len(self._tage))
        nah = [(abs(self._x(i) - x), t) for i, t in enumerate(self._tage) if t in self._werte]
        weite, tag = min(nah, default=(math.inf, None))
        return tag if weite <= max(12, spalte) else None

    def mouseMoveEvent(self, event) -> None:
        self._setze_aktiv(self._tag_bei(event.position().x()))

    def _setze_aktiv(self, tag) -> None:
        if tag != self._aktiv:
            self._aktiv = tag
            self.update()

    def event(self, e) -> bool:
        if e.type() == QEvent.ToolTip:
            tag = self._tag_bei(e.pos().x())
            if tag is None:
                QToolTip.hideText()
            else:
                QToolTip.showText(e.globalPos(), satz(self._werte[tag]), self)
            return True
        return super().event(e)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._setze_aktiv(None)

