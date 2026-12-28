"""„Thunderbird ×“ im Satz: ein Klick (oder Enter) nimmt den Eintrag heraus."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPen

from ...i18n import tr
from .wort import Wort


class Marke(Wort):
    """`wert` ist das, was `weg` meldet; angezeigt wird `text`."""

    weg = Signal(str)

    def __init__(self, text: str, wert: str, parent=None):
        super().__init__(text, parent)
        self._text, self._wert = text, wert
        self.clicked.connect(self._melde)
        self._wert_geaendert()
        self.setAccessibleName(tr("{name} entfernen", name=text))

    def satzwert(self) -> str:
        return self._text

    def _melde(self) -> None:
        self.weg.emit(self._wert)

    def _pruefe_kuerzung(self) -> None:
        self.setToolTip(tr("{name} entfernen", name=self._text))

    def _zeichne_winkel(self, p: QPainter, farbe: QColor) -> None:
        x, y = self.width() - 11.5, self.height() / 2 - 1
        p.setPen(QPen(farbe, 1.6))
        p.drawLine(QPointF(x, y - 4), QPointF(x + 8, y + 4))
        p.drawLine(QPointF(x + 8, y - 4), QPointF(x, y + 4))
