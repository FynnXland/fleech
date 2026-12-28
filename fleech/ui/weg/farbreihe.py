"""Die Farbe eines Formats: acht Punkte im Satz. Dieselbe Farbe hat der Ring an der Pille."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from ...i18n import N_, tr
from ...profiles import PROFIL_FARBEN
from ..theme import BORDER_CONTROL, TEXT

FARBWORTE = dict(zip((farbe for farbe, _name in PROFIL_FARBEN), (
    N_("violett"), N_("orange"), N_("blau"), N_("grün"), N_("hellgrün"), N_("rot"), N_("rosa"),
    N_("grau"))))
PUNKT = 26


class _Punkt(QAbstractButton):
    def __init__(self, farbe: str):
        super().__init__()
        self.farbe = farbe
        self.setCheckable(True)
        self.setAutoExclusive(True)          # Pfeiltasten wechseln, Tab geht weiter
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setAccessibleName(tr(FARBWORTE[farbe]))
        self.setToolTip(tr(FARBWORTE[farbe]))

    def sizeHint(self) -> QSize:
        return QSize(PUNKT, PUNKT)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if self.isChecked() or self.underMouse():
            p.setPen(QPen(QColor(TEXT if self.isChecked() else BORDER_CONTROL), 2))
            p.drawEllipse(r.adjusted(2, 2, -2, -2))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.farbe))
        p.drawEllipse(r.adjusted(6, 6, -6, -6))
        p.end()


class Farbreihe(QWidget):
    gewaehlt = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName(tr("Farbe"))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.punkte = {farbe: _Punkt(farbe) for farbe in FARBWORTE}
        for punkt in self.punkte.values():
            punkt.clicked.connect(self._geklickt)
            punkt.toggled.connect(self._umgesprungen)
            lay.addWidget(punkt)
        self._wert, self._laedt = "", False

    def setze(self, farbe: str) -> None:
        if farbe not in self.punkte or farbe == self._wert:
            return
        self._wert, self._laedt = farbe, True
        self.punkte[farbe].setChecked(True)
        self._laedt = False
        satz = self.parentWidget()
        if hasattr(satz, "wort_geaendert"):
            satz.wort_geaendert()

    def satzwert(self) -> str:
        return tr(FARBWORTE[self._wert]) if self._wert else ""

    def _geklickt(self) -> None:
        self._nimm(self.sender().farbe)

    def _umgesprungen(self, an: bool) -> None:
        if an and not self._laedt:           # mit den Pfeiltasten
            self._nimm(self.sender().farbe)

    def _nimm(self, farbe: str) -> None:
        if farbe != self._wert:
            self.setze(farbe)
            self.gewaehlt.emit(farbe)
