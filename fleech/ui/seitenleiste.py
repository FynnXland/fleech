"""Die Seitenleiste: Marke, Navigation, Status.

Zwei Breiten: voll beschriftet, und als schmale Symbolspalte, wenn das Fenster klein
ist (`setze_schmal`, entscheidet das Hauptfenster). Schmal tragen die Symbole ihren
Namen als Tooltip und fuer Bildschirmleser.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from .statusfeld import Statusfeld
from .theme import (
    ACCENT, BORDER_HAIRLINE, CARD, FS_MARKE, FS_TEXT, MUTED, NAV_ACTIVE_BG, RADIUS_MITTEL,
    SIDEBAR, TEXT, TEXT_2,
)

BREIT, SCHMAL = 208, 56


def logo_pixmap(size: int = 26, dpr: float = 1.0) -> QPixmap:
    """Brand-Waveform (5 Balken) in Akzentfarbe — wie Tray/Overlay, eine Sprache.

    Rendert in Geraetepixeln (dpr) und setzt devicePixelRatio → auch auf HiDPI scharf."""
    px = max(1, round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(ACCENT))
    bar_w = px * 0.13
    gap = (px - 5 * bar_w) / 4
    for i, h in enumerate((0.42, 0.68, 1.0, 0.68, 0.42)):
        bh = px * h
        p.drawRoundedRect(QRectF(i * (bar_w + gap), (px - bh) / 2, bar_w, bh),
                          bar_w / 2, bar_w / 2)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def _male(p: QPainter, art: str, farbe: str) -> None:
    """Symbole auf einem 16er-Raster, Strich 1,5 — wie im Entwurf."""
    if art == "liste":
        for y, x in ((4, 14), (8, 14), (12, 10)):
            p.drawLine(QPointF(2, y), QPointF(x, y))
    elif art == "format":
        p.drawRoundedRect(QRectF(2.5, 1.8, 11, 12.4), 1.5, 1.5)
        for y, x in ((5.5, 10.8), (8.2, 10.8), (10.9, 8.6)):
            p.drawLine(QPointF(5.2, y), QPointF(x, y))
    elif art == "kacheln":
        for x, y in ((2, 2), (9, 2), (2, 9), (9, 9)):
            p.drawRoundedRect(QRectF(x, y, 5, 5), 1, 1)
    elif art == "statistik":
        for x, y in ((3, 8), (8, 3), (13, 6)):
            p.drawLine(QPointF(x, 13), QPointF(x, y))
    else:                                 # Regler
        for y, knopf in ((4, 10.5), (8, 5.5), (12, 9)):
            p.drawLine(QPointF(2, y), QPointF(14, y))
            p.setBrush(QColor(farbe))
            p.drawEllipse(QPointF(knopf, y), 1.7, 1.7)


def nav_symbol(art: str) -> QIcon:
    """Gedaempft im Ruhezustand, Akzent auf der gewaehlten Seite."""
    symbol = QIcon()
    for farbe, zustand in ((MUTED, QIcon.Off), (ACCENT, QIcon.On)):
        pm = QPixmap(48, 48)
        pm.setDevicePixelRatio(3)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(farbe), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        _male(p, art, farbe)
        p.end()
        symbol.addPixmap(pm, QIcon.Normal, zustand)
    return symbol


class Seitenleiste(QFrame):
    seite_gewaehlt = Signal(str)

    def __init__(self, seiten, dpr: float = 1.0):
        """`seiten`: [(Schluessel, Beschriftung, Symbol)]; die letzte steht unten."""
        super().__init__()
        self.setObjectName("sidebar")
        self.setStyleSheet(f"QFrame#sidebar {{ background: {SIDEBAR};"
                           f"  border-right: 1px solid {BORDER_HAIRLINE}; }}")
        self._lay = QVBoxLayout(self)
        self._lay.setSpacing(2)
        marke = QHBoxLayout()
        marke.setSpacing(9)
        self._logo = QLabel()
        self._logo.setPixmap(logo_pixmap(22, dpr))
        self._name = QLabel("Fleech")
        self._name.setStyleSheet(f"color: {TEXT}; font-size: {FS_MARKE}pt; font-weight: 600;")
        marke.addWidget(self._logo)
        marke.addWidget(self._name)
        marke.addStretch(1)
        self._marke = marke
        self._lay.addLayout(marke)
        self._lay.addSpacing(14)

        self._gruppe = QButtonGroup(self)
        self.knoepfe: dict[str, QPushButton] = {}
        self._texte: dict[str, str] = {}
        for i, (schluessel, text, symbol) in enumerate(seiten):
            if i == len(seiten) - 1:
                self._lay.addStretch(1)
            self._lay.addWidget(self._knopf(schluessel, text, symbol))
        self.status = Statusfeld()
        self._lay.addSpacing(8)
        self._lay.addWidget(self.status)
        self.schmal = None
        self.setze_schmal(False)

    def _knopf(self, schluessel: str, text: str, symbol: str) -> QPushButton:
        knopf = QPushButton()
        knopf.setCheckable(True)
        knopf.setIcon(nav_symbol(symbol))
        knopf.setIconSize(QSize(16, 16))
        knopf.setCursor(Qt.PointingHandCursor)
        knopf.setFixedHeight(32)
        knopf.setAccessibleName(text)
        knopf.setProperty("seite", schluessel)
        knopf.clicked.connect(self._geklickt)      # gebundene Methode, kein Lambda
        self._gruppe.addButton(knopf)
        self.knoepfe[schluessel] = knopf
        self._texte[schluessel] = text
        return knopf

    def _geklickt(self) -> None:
        self.seite_gewaehlt.emit(str(self.sender().property("seite")))

    def setze_schmal(self, schmal: bool) -> None:
        if schmal == self.schmal:
            return
        self.schmal = schmal
        self.setFixedWidth(SCHMAL if schmal else BREIT)
        self._lay.setContentsMargins(*((10, 14, 10, 12) if schmal else (12, 14, 12, 12)))
        self._marke.setContentsMargins(*((7, 0, 0, 0) if schmal else (8, 0, 0, 0)))
        self._name.setHidden(schmal)
        for schluessel, knopf in self.knoepfe.items():
            knopf.setText("" if schmal else f"  {self._texte[schluessel]}")
            knopf.setToolTip(self._texte[schluessel] if schmal else "")
            knopf.setStyleSheet(
                f"QPushButton {{ color: {TEXT_2}; background: transparent; border: none;"
                f"  border-radius: {RADIUS_MITTEL}px; padding: 0 {0 if schmal else 9}px;"
                f"  text-align: {'center' if schmal else 'left'}; font-size: {FS_TEXT}pt; }}"
                f"QPushButton:hover {{ background: {CARD}; color: {TEXT}; }}"
                f"QPushButton:checked {{ background: {NAV_ACTIVE_BG}; color: {TEXT};"
                f"  font-weight: 500; }}")
        self.status.setze_schmal(schmal)
