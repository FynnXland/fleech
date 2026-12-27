"""Eine QListWidget-Zeile in Spalten: Punkt, Name mit Zusatz, Nebenspalten.

Gemalt statt aus Widgets gebaut: Die Liste behaelt Qts Auswahl, Tastatur und
Vorlesetext (`item.text()` bleibt der volle Satz), nur das Aussehen aendert sich. Wird es
eng, weichen die Nebenspalten von rechts nach links in der Reihenfolge ihrer `ab`-Werte.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QWidget

from .theme import (
    ACCENT, AUSWAHL_BG, CARD, FONT_MONO, FONT_UI, FS_KLEIN, FS_TEXT, MUTED, RADIUS_MITTEL, TEXT,
    TEXT_2,
)

ZEILE = Qt.UserRole + 10            # dict: siehe `SpaltenDelegate`
HOEHE = 38
_RAND, _ABSTAND = 12, 14


@dataclass(frozen=True)
class Spalte:
    titel: str
    breite: int
    ab: int                         # erst ab dieser Listenbreite
    mono: bool = False              # Zahlen: Schreibmaschinenschrift, rechtsbuendig


def _schrift(pt: float, familie: str = FONT_UI, gewicht=QFont.Normal) -> QFont:
    f = QFont(familie)
    f.setPointSizeF(pt)
    f.setWeight(gewicht)
    return f


def _sichtbar(spalten, breite: int) -> list:
    """[(Index, Spalte, x)] der Spalten, die bei `breite` Platz haben."""
    x, raus = breite - _RAND, []
    for i, s in reversed(list(enumerate(spalten))):
        if breite >= s.ab:
            x -= s.breite
            raus.insert(0, (i, s, x))
            x -= _ABSTAND
    return raus


class SpaltenDelegate(QStyledItemDelegate):
    """Zeilendaten unter `ZEILE`: {"name", "zusatz", "punkt" (Farbe oder ""), "werte"
    (je Spalte ein Text), "farbe" (des Namens), "gedaempft" (Indizes grauer Werte)}."""

    def __init__(self, spalten: list, eltern=None):
        super().__init__(eltern)
        self.spalten = spalten

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, HOEHE)

    def paint(self, p: QPainter, option, index) -> None:
        daten = index.data(ZEILE) or {"name": index.data(Qt.DisplayRole)}
        r = option.rect.adjusted(0, 1, 0, -1)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        gewaehlt = bool(option.state & QStyle.State_Selected)
        if gewaehlt or option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(AUSWAHL_BG if gewaehlt else CARD))
            p.drawRoundedRect(QRectF(r), RADIUS_MITTEL, RADIUS_MITTEL)
            if gewaehlt:
                p.setBrush(QColor(ACCENT))
                p.drawRect(QRectF(r.left(), r.top() + 5, 2, r.height() - 10))
        x = r.left() + _RAND
        if daten.get("punkt"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(daten["punkt"]))
            p.drawEllipse(QPointF(x + 4, r.center().y() + 0.5), 4, 4)
            x += 18
        sichtbar = _sichtbar(self.spalten, r.width())
        ende = (r.left() + sichtbar[0][2] - _ABSTAND) if sichtbar else r.right() - _RAND
        self._name(p, daten, QRect(x, r.top(), max(0, ende - x), r.height()))
        werte = daten.get("werte") or []
        for i, s, sx in sichtbar:
            if i < len(werte):
                farbe = MUTED if i in (daten.get("gedaempft") or ()) else TEXT_2
                self._text(p, str(werte[i]), QRect(r.left() + sx, r.top(), s.breite, r.height()),
                           _schrift(FS_KLEIN, FONT_MONO if s.mono else FONT_UI), farbe, s.mono)
        p.restore()

    def _name(self, p, daten, feld: QRect) -> None:
        schrift = _schrift(FS_TEXT, gewicht=QFont.Medium)
        name = str(daten.get("name") or "")
        self._text(p, name, feld, schrift, daten.get("farbe") or TEXT)
        weg = QFontMetrics(schrift).horizontalAdvance(name) + 10
        # Unter 60 px waere der Zusatz nur noch „fa…" — dann lieber gar nicht.
        if daten.get("zusatz") and feld.width() - weg >= 60:
            self._text(p, str(daten["zusatz"]), feld.adjusted(weg, 0, 0, 0),
                       _schrift(FS_KLEIN), MUTED)

    @staticmethod
    def _text(p, text, feld: QRect, schrift, farbe, rechts: bool = False) -> None:
        p.setFont(schrift)
        p.setPen(QColor(farbe))
        p.drawText(feld, Qt.AlignVCenter | (Qt.AlignRight if rechts else Qt.AlignLeft),
                   QFontMetrics(schrift).elidedText(text, Qt.ElideRight, feld.width()))


class Spaltenkopf(QWidget):
    """Die Titelzeile darueber; misst sich an der Liste, damit alles fluchtet."""

    def __init__(self, titel: str, delegate: SpaltenDelegate, liste):
        super().__init__()
        self._titel, self._delegate, self._liste = titel, delegate, liste
        self.setFixedHeight(24)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        breite = self._liste.viewport().width()
        schrift = _schrift(FS_KLEIN, gewicht=QFont.DemiBold)
        sichtbar = _sichtbar(self._delegate.spalten, breite)
        ende = sichtbar[0][2] - _ABSTAND if sichtbar else breite - _RAND
        SpaltenDelegate._text(p, self._titel, QRect(_RAND, 0, ende - _RAND, self.height()),
                              schrift, MUTED)
        for _i, s, x in sichtbar:
            SpaltenDelegate._text(p, s.titel, QRect(x, 0, s.breite, self.height()), schrift,
                                  MUTED, s.mono)


def richte_ein(liste, spalten: list) -> SpaltenDelegate:
    """Delegate, Hover und Aussehen einer Liste setzen."""
    delegate = SpaltenDelegate(spalten, liste)
    liste.setItemDelegate(delegate)
    liste.setMouseTracking(True)
    liste.setUniformItemSizes(True)
    liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    liste.setStyleSheet("QListWidget { background: transparent; border: none; outline: none; }")
    return delegate
