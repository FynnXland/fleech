"""Das Feld unter dem Diktat, in dem ein falsches Wort richtig geschrieben wird.

Zwei Wege: „Merken“ legt eine Wörterbuch-Regel an und gilt ab jetzt überall, „Nur an
dieser Stelle“ ändert ein einziges Wort. Kommt das Wort in vielen Diktaten vor, wäre
eine Regel fast immer ein Unfall („die“ → „Sie“). Dann ist die einzelne Stelle die
Hauptaktion, und Enter legt keine Regel an.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ...i18n import tr
from ..theme import (
    ACCENT, BORDER_CONTROL, CARD, FEHLER, FS_TEXT, FS_WORT, MUTED, RADIUS_MITTEL, TEXT,
)
from ..umbruch import Umbruch
from .knopf import Knopf

BREITE = 440


class Besser(QWidget):
    fertig = Signal(str, bool)       # richtige Schreibweise, als Regel merken?
    abgebrochen = Signal()

    def __init__(self, falsch: str, merkbar: bool = True, haeufig: int = 0, parent=None):
        """`merkbar`: Es gibt ein Wörterbuch. `haeufig`: in so vielen anderen Diktaten
        steht das Wort, wenn es ein Allerweltswort ist; sonst 0."""
        super().__init__(parent)
        self.falsch, self._haeufig = falsch, haeufig
        self._regel_zuerst = merkbar and not haeufig
        self.setMaximumWidth(BREITE)
        self.setAccessibleName(tr("Wort verbessern"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(6)
        reihe = QHBoxLayout()
        reihe.setSpacing(8)
        self.feld = QLineEdit(falsch)
        self.feld.setAccessibleName(tr("Richtige Schreibweise für „{wort}“", wort=falsch))
        self.feld.setFixedHeight(36)
        self.feld.setMinimumWidth(80)
        self.feld.setStyleSheet(
            f"QLineEdit {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};"
            f"  border-radius: {RADIUS_MITTEL}px; padding: 0 9px; font-size: {FS_WORT}pt; }}"
            f"QLineEdit:focus {{ border-color: {ACCENT}; }}")
        reihe.addWidget(self.feld, 1)
        self.merken = Knopf(tr("Merken"), "merken")
        self.hier = Knopf(tr("Nur an dieser Stelle"), "hier")
        self.zurueck = Knopf(tr("Abbrechen"), "abbrechen")
        self._haupt = self.merken if self._regel_zuerst else self.hier
        self._haupt.art = "haupt"
        reihe.addWidget(self._haupt)
        lay.addLayout(reihe)
        self.hinweis = QLabel()
        self.hinweis.setTextFormat(Qt.PlainText)
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        unten = Umbruch(abstand_x=4, abstand_y=0)
        neben = self.hier if self._regel_zuerst else self.merken
        if merkbar:
            unten.addWidget(neben)
        else:
            neben.setParent(self)
            neben.hide()
        unten.addWidget(self.zurueck)
        lay.addLayout(unten)
        for knopf in (self.merken, self.hier, self.zurueck):
            knopf.setze_flach(knopf is not self._haupt)
            knopf.getan.connect(self._getan)
        self.feld.textChanged.connect(self._zeige_folge)
        self.feld.returnPressed.connect(self._haupt.click)
        self._zeige_folge()

    def richtig(self) -> str:
        return " ".join(self.feld.text().split())

    def _zeige_folge(self) -> None:
        """Ein Satz, was der Hauptknopf bewirkt."""
        richtig = self.richtig()
        geht = bool(richtig) and richtig != self.falsch and "=>" not in richtig
        self.merken.setEnabled(geht)
        self.hier.setEnabled(geht)
        if self._haeufig:
            text = tr("„{wort}“ steht auch in {n} anderen Diktaten. Merken würde es ab "
                      "jetzt überall ersetzen.", wort=self.falsch, n=self._haeufig)
        elif not geht:
            text = tr("Schreib „{wort}“ so, wie es richtig ist.", wort=self.falsch)
        elif self._regel_zuerst:
            text = tr("Aus „{falsch}“ wird ab jetzt immer „{richtig}“.",
                      falsch=self.falsch, richtig=richtig)
        else:
            text = tr("Aus „{falsch}“ wird hier „{richtig}“.",
                      falsch=self.falsch, richtig=richtig)
        self._schreibe(text, MUTED)

    def zeige_fehler(self, text: str) -> None:
        self._schreibe(text, FEHLER)

    def _schreibe(self, text: str, farbe: str) -> None:
        self.hinweis.setStyleSheet(
            f"color: {farbe}; font-size: {FS_TEXT}pt; background: transparent;")
        self.hinweis.setText(text)

    def _getan(self, tat: str) -> None:
        if tat == "abbrechen":
            self.abgebrochen.emit()
        elif self.richtig():
            self.fertig.emit(self.richtig(), tat == "merken")

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.abgebrochen.emit()
            return
        super().keyPressEvent(event)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(TEXT), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), RADIUS_MITTEL, RADIUS_MITTEL)
        p.end()
