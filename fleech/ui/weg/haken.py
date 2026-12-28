"""Ein Kästchen vor einem ganzen Satz: „☑ Töne spielen, 40 % laut, Klang warm.“

Der Satz gilt, wenn der Haken gesetzt ist, und bleibt auch ohne Haken verständlich.
Wörter im Satz lassen sich unabhängig vom Haken ändern. Ein Klick auf den Text schaltet
um wie bei jeder Beschriftung eines Kästchens.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QCheckBox

from .satz import RAND, SATZ_PT, ZEILE, Satz, satzschrift

EINZUG = 32
KASTEN = 24          # Trefferfläche; das Kästchen darin zeichnet `widgets.checkbox_qss`


class HakenSatz(Satz):
    umgeschaltet = Signal(bool)

    def __init__(self, text: str, an: bool, woerter=None, parent=None):
        kasten = QCheckBox()
        kasten.setChecked(an)
        kasten.setGeometry(0, RAND + (ZEILE - KASTEN) // 2, KASTEN, KASTEN)
        super().__init__(text, woerter, parent, davor=kasten, einzug=EINZUG)
        self._kasten = kasten
        kasten.setAccessibleName(self.vorgelesen())
        kasten.toggled.connect(self.umgeschaltet)

    def an(self) -> bool:
        return self._kasten.isChecked()

    def setze_an(self, an: bool) -> None:
        self._kasten.blockSignals(True)
        self._kasten.setChecked(an)
        self._kasten.blockSignals(False)

    def kasten(self) -> QCheckBox:
        return self._kasten

    def wort_geaendert(self) -> None:
        super().wort_geaendert()
        if hasattr(self, "_kasten"):      # im Konstruktor gibt es ihn noch nicht
            self._kasten.setAccessibleName(self.vorgelesen())

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self._kasten.toggle()
            return
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event) -> None:
        event.accept()       # sonst bekommt das Fenster den Klick und das Loslassen fehlt


class HakenWort(QCheckBox):
    """Ein Kästchen mitten im Satz: „Zu hören bei: ☑ Start ☑ Stopp“."""

    def __init__(self, text: str, an: bool, parent=None):
        super().__init__(text, parent)
        self.setChecked(an)
        self.setFont(satzschrift(self.font()))
        self.setStyleSheet(f"QCheckBox {{ font-size: {SATZ_PT}pt; }}")
        self.setCursor(Qt.PointingHandCursor)

    def setze_an(self, an: bool) -> None:
        self.blockSignals(True)
        self.setChecked(an)
        self.blockSignals(False)

    def sizeHint(self) -> QSize:
        # Rechts etwas Luft, sonst klebt das nächste Kästchen an diesem Wort.
        return super().sizeHint().expandedTo(QSize(0, KASTEN)) + QSize(12, 0)

    def satzwert(self) -> str:
        return self.text() + ","

    def grundlinie(self) -> float:
        fm = QFontMetricsF(satzschrift(self.font()))
        return (self.sizeHint().height() - fm.height()) / 2 + fm.ascent()
