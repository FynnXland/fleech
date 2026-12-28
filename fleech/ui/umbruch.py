"""Layout, das seine Elemente wie Woerter umbricht.

Fuer Reihen, die in ein schmales Fenster nicht nebeneinander passen: Knoepfe im
Detailbereich, Kennzahlen, App-Chips. `QHBoxLayout` schneidet dort ab oder erzwingt
eine Mindestbreite — die Oberflaeche soll aber in jeder Groesse halten.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout


class Umbruch(QLayout):
    # Raeumt Python ein Fenster ab, fragt Qt noch einmal nach den Teilen, wenn die Liste des
    # Objekts schon weg ist. Dann gilt diese leere.
    _teile = ()

    def __init__(self, parent=None, abstand_x: int = 8, abstand_y: int = 8):
        super().__init__(parent)
        self._teile: list = []
        self._ax, self._ay = abstand_x, abstand_y
        self.setContentsMargins(0, 0, 0, 0)

    # -- QLayout-Pflichten ----------------------------------------------------------

    def addItem(self, item) -> None:
        self._teile.append(item)

    def count(self) -> int:
        return len(self._teile)

    def itemAt(self, i):
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        return self._lege(QRect(0, 0, breite, 0), nur_messen=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._lege(rect)

    def sizeHint(self) -> QSize:
        sichtbar = [t for t in self._teile if not t.isEmpty()]
        return QSize(sum(t.sizeHint().width() + self._ax for t in sichtbar) - self._ax
                     if sichtbar else 0,
                     max((t.sizeHint().height() for t in sichtbar), default=0))

    def minimumSize(self) -> QSize:
        gross = QSize()
        for t in self._teile:
            if not t.isEmpty():
                gross = gross.expandedTo(t.minimumSize())
        return gross

    # -- Anordnung ------------------------------------------------------------------

    def _lege(self, rect: QRect, nur_messen: bool = False) -> int:
        x, y, zeile = rect.x(), rect.y(), 0
        for t in self._teile:
            if t.isEmpty():               # versteckte Widgets halten keinen Platz
                continue
            g = t.sizeHint()
            breite = min(g.width(), max(1, rect.width()))
            if x > rect.x() and x + breite > rect.x() + rect.width():
                x, y, zeile = rect.x(), y + zeile + self._ay, 0
            if not nur_messen:
                t.setGeometry(QRect(QPoint(x, y), QSize(breite, g.height())))
            x += breite + self._ax
            zeile = max(zeile, g.height())
        return y + zeile - rect.y()
