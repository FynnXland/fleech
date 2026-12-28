"""„Heute  7 Tage  30 Tage  Alles“ in der Kopfzeile, solange die Statistik offen ist."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QWidget

from ...i18n import tr
from .kopfzeile import BandKnopf
from .statistiksaetze import ZEITRAEUME


class Zeitraumwahl(QWidget):
    gewaehlt = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAccessibleName(tr("Zeitraum"))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._gruppe = QButtonGroup(self)
        self.knoepfe: dict[str, BandKnopf] = {}
        for schluessel, text in ZEITRAEUME:
            knopf = BandKnopf(tr(text))
            knopf.setAccessibleName(tr("{name}: {wert}", name=tr("Zeitraum"), wert=tr(text)))
            knopf.setCheckable(True)
            knopf.setProperty("zeitraum", schluessel)
            knopf.clicked.connect(self._geklickt)
            self._gruppe.addButton(knopf)
            lay.addWidget(knopf)
            self.knoepfe[schluessel] = knopf

    def setze(self, zeitraum: str) -> None:
        self.knoepfe[zeitraum].setChecked(True)

    def _geklickt(self) -> None:
        self.gewaehlt.emit(str(self.sender().property("zeitraum")))

    def keyPressEvent(self, event) -> None:
        schritt = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        knoepfe = list(self.knoepfe.values())
        jetzt = next((i for i, k in enumerate(knoepfe) if k.hasFocus()), None)
        if schritt is None or jetzt is None:
            super().keyPressEvent(event)
            return
        ziel = knoepfe[(jetzt + schritt) % len(knoepfe)]
        ziel.setFocus(Qt.TabFocusReason)
        ziel.click()
