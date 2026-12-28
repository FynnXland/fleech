"""Wenn es nichts zu zeigen gibt: warum, und was dagegen hilft."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..theme import FS_TITEL, FS_WORT, TEXT, TEXT_2
from .eintrag import TEXTBREITE, Masse
from .knopf import Knopf


class Leerstand(QWidget):
    getan = Signal()

    def __init__(self, titel: str, text: str, knopf: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.texte = []
        for inhalt, pt, farbe in ((titel, FS_TITEL, TEXT), (text, FS_WORT, TEXT_2)):
            lab = QLabel(inhalt)
            lab.setTextFormat(Qt.PlainText)
            lab.setWordWrap(True)
            lab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
            lab.setStyleSheet(f"color: {farbe}; font-size: {pt}pt; background: transparent;")
            lay.addWidget(lab)
            self.texte.append(lab)
        self.knopf = Knopf(knopf, "", "rahmen")
        self.knopf.clicked.connect(self.getan)
        lay.addSpacing(8)
        lay.addWidget(self.knopf, 0, Qt.AlignLeft)
        self.knopf.setHidden(not knopf)

    def ordne(self, m: Masse) -> int:
        links = m.rand + m.zeit + m.luecke
        rechts = max(m.rand, m.breite - links - TEXTBREITE)
        self.layout().setContentsMargins(links, 16 if m.flach else 32, rechts, 32)
        return self.layout().totalHeightForWidth(m.breite)
