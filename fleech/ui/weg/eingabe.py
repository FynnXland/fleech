"""Ein Wort im Satz, das man selbst schreibt: Rufwort, Name unter E-Mails, Update-Adresse.

Ein Klick öffnet ein Feld unter dem Wort. Enter und ein Klick daneben übernehmen, Esc
verwirft. Leer steht der Text da, der dann gilt („Kimono“, „niemand“).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLineEdit, QVBoxLayout

from ..theme import ACCENT, BORDER_CONTROL, CARD, FS_TEXT, RADIUS_MITTEL, TEXT
from .wort import Wort, _Fenster

BREITE = 280


class _Feld(QLineEdit):
    verworfen = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.verworfen.emit()
        super().keyPressEvent(event)


class Eingabe(Wort):
    eingegeben = Signal(str)

    def __init__(self, name: str, wert: str, leer: str, platzhalter: str = "", parent=None):
        super().__init__(name, parent)
        self._text, self._leer, self._platzhalter = wert, leer, platzhalter
        self._feld: _Feld | None = None
        self.clicked.connect(self.oeffne)
        self._wert_geaendert()

    def wert(self) -> str:
        return self._text

    def setze(self, wert: str) -> None:
        self._text = str(wert or "")
        self._wert_geaendert()

    def satzwert(self) -> str:
        return self._text or self._leer

    def oeffne(self) -> None:
        fenster = _Fenster(self)
        lay = QVBoxLayout(fenster)
        lay.setContentsMargins(10, 10, 10, 10)
        self._feld = feld = _Feld(self._text, fenster)
        feld.setPlaceholderText(self._platzhalter or self._leer)
        feld.setAccessibleName(self.name)
        feld.setMinimumWidth(BREITE)
        feld.setStyleSheet(
            f"QLineEdit {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};"
            f"  border-radius: {RADIUS_MITTEL}px; padding: 5px 9px; font-size: {FS_TEXT}pt; }}"
            f"QLineEdit:focus {{ border-color: {ACCENT}; }}")
        feld.verworfen.connect(self._verwirf)
        feld.editingFinished.connect(self._uebernimm)
        lay.addWidget(feld)
        fenster.geht_zu.connect(self._uebernimm)
        fenster.zeige_unter(self)
        feld.setFocus(Qt.PopupFocusReason)
        feld.selectAll()

    def _verwirf(self) -> None:
        self._feld = None

    def _uebernimm(self) -> None:
        # Enter, Klick daneben und das Schließen melden sich nacheinander; das erste zählt.
        feld, self._feld = self._feld, None
        if feld is None:
            return
        neu = " ".join(feld.text().split())
        if neu != self._text:
            self.setze(neu)
            self.eingegeben.emit(neu)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Down:
            self.click()
            return
        super().keyPressEvent(event)
