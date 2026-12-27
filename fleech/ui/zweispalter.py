"""Liste links, Detail rechts — und bei wenig Platz das Detail anstelle der Liste.

Verlauf, Formate und Apps teilen sich dieses Verhalten, damit sich alle drei gleich
bedienen. `DetailSpalte` ist die rechte Spalte (scrollt fuer sich, „Zurück" im schmalen
Fenster), `Zweispalter` entscheidet, was gerade zu sehen ist.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..i18n import tr
from .theme import BORDER_HAIRLINE, SIDEBAR, style_button

# Ab dieser Breite stehen Liste und Detail nebeneinander.
ZWEI_SPALTEN_AB = 860


class DetailSpalte(QFrame):
    zurueck = Signal()

    def __init__(self, zurueck_text: str = ""):
        super().__init__()
        self.setObjectName("detail")
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        innen = QWidget()
        self.lay = QVBoxLayout(innen)
        self.lay.setContentsMargins(20, 18, 16, 16)
        self.lay.setSpacing(6)
        self._scroll.setWidget(innen)
        aussen.addWidget(self._scroll)
        self._zurueck = style_button(
            QPushButton("←  " + (zurueck_text or tr("Zurück zur Liste"))), "ghost")
        self._zurueck.clicked.connect(self.zurueck)
        self.lay.addWidget(self._zurueck, 0, Qt.AlignLeft)
        self.setze_einzeln(False)

    def setze_einzeln(self, einzeln: bool) -> None:
        self._zurueck.setHidden(not einzeln)
        self.setStyleSheet(
            f"QFrame#detail {{ background: {SIDEBAR}; border: none;"
            + ("" if einzeln else f" border-left: 1px solid {BORDER_HAIRLINE};") + " }")

    def nach_oben(self) -> None:
        self._scroll.verticalScrollBar().setValue(0)


class Zweispalter(QWidget):
    def __init__(self, detail: DetailSpalte):
        super().__init__()
        aussen = QHBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        self._inhalt = QWidget()
        self._detail = detail
        self._detail_offen = False      # nur bei einer Spalte: Detail statt Liste
        aussen.addWidget(self._inhalt, 1)
        aussen.addWidget(detail)
        detail.zurueck.connect(self._zurueck_zur_liste)
        self._kuerzel(QKeySequence(Qt.Key_Escape), self._zurueck_zur_liste)

    def _kuerzel(self, taste, ziel) -> None:
        kuerzel = QShortcut(taste, self)
        kuerzel.setContext(Qt.WidgetWithChildrenShortcut)
        kuerzel.activated.connect(ziel)

    def _zwei_spalten(self) -> bool:
        return self.width() >= ZWEI_SPALTEN_AB

    def _hat_detail(self) -> bool:
        """Gibt es etwas zu zeigen? Sonst bliebe schmal eine leere Seite stehen."""
        return True

    def _ordne(self) -> None:
        zwei = self._zwei_spalten()
        self._detail.setze_einzeln(not zwei)
        offen = self._detail_offen and self._hat_detail()
        self._inhalt.setHidden(not zwei and offen)
        self._detail.setHidden(not zwei and not offen)
        if zwei:
            self._detail.setFixedWidth(max(320, min(420, round(self.width() * 0.36))))
        else:
            self._detail.setMinimumWidth(0)
            self._detail.setMaximumWidth(16777215)

    def _oeffne_detail(self) -> None:
        self._detail_offen = True
        self._ordne()

    def _zurueck_zur_liste(self) -> None:
        if self._detail_offen and not self._zwei_spalten():
            self._detail_offen = False
            self._ordne()
            self._fokus_zur_liste()

    def _fokus_zur_liste(self) -> None:
        """Nach „Zurück" dorthin, wo man herkam (Tastaturbedienung)."""

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne()
