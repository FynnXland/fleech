"""Startfenster: das Zeichen gross, darunter eine Zeile, was gerade laeuft, und ein Balken.

Ein gewoehnliches Fenster, bewusst nicht „immer im Vordergrund“: Es laesst sich
verschieben, minimieren und verdecken. „Im Hintergrund weiter“ und das × schliessen nur
dieses Fenster, Fleech startet im Tray weiter. Es nimmt nie den Fokus — wer beim Start
schon tippt, tippt weiter.

Startet Windows Fleech selbst (`--autostart`), bleibt das Fenster weg.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import tr
from .marke import male_zeichen
from .startfortschritt import Startfortschritt
from .theme import (
    AUF_BAND, BAND, CARD, FONT_UI, FS_START, FS_UNTERTITEL, TAT, TEXT, TRACK, rund, style_button,
)

_BREITE, _HOEHE, _BAND_H = 600, 380, 250
_TAKT_MS = 40
_BEREIT_MS = 1600        # so lange steht „Bereit“, bevor das Fenster von selbst geht
_FEHLER_MS = 7000
_SPAETESTENS_MS = 120_000  # laedt etwas noch laenger, sagt es die Pille


class _Band(QWidget):
    """Farbflaeche mit Zeichen und Schriftzug, als eine Gruppe mittig."""

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BAND))
        schrift = QFont(FONT_UI)
        schrift.setPointSizeF(FS_START)
        schrift.setWeight(QFont.DemiBold)
        p.setFont(schrift)
        hoehe, luecke = 104.0, 28.0
        breite = p.fontMetrics().horizontalAdvance("Fleech")
        x = (self.width() - hoehe - luecke - breite) / 2
        y = (self.height() - hoehe) / 2
        male_zeichen(p, QRectF(x, y, hoehe, hoehe), AUF_BAND)
        p.setPen(QColor(AUF_BAND))
        p.drawText(QRectF(x + hoehe + luecke, 0, breite + 8, self.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, "Fleech")


class _Balken(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(8)
        self.anteil = 0.0

    def setze(self, anteil: float) -> None:
        self.anteil = max(self.anteil, min(1.0, anteil))   # laeuft nie rueckwaerts
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = rund(self.height())
        p.setBrush(QColor(TRACK))
        p.drawRoundedRect(self.rect(), r, r)
        if self.anteil > 0:
            p.setBrush(QColor(TAT))
            p.drawRoundedRect(QRectF(0, 0, max(self.height(), self.width() * self.anteil),
                                     self.height()), r, r)


class Startfenster(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint
                         | Qt.WindowMinimizeButtonHint | Qt.WindowCloseButtonHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("startfenster")
        self.setWindowTitle(tr("Fleech startet"))
        self.setFixedSize(QSize(_BREITE, _HOEHE))
        self.setStyleSheet(f"QWidget#startfenster {{ background: {CARD}; }}")
        self.stand = Startfortschritt()
        self._taste = ""
        self._geht = False

        self._band = _Band()
        self._band.setFixedHeight(_BAND_H)
        self._zeile = QLabel()
        self._zeile.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_UNTERTITEL}pt; background: transparent;")
        self._balken = _Balken()
        self._weiter = style_button(QPushButton())
        self._weiter.clicked.connect(self.close)

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        aussen.addWidget(self._band)
        unten = QVBoxLayout()
        aussen.addLayout(unten)
        unten.setContentsMargins(32, 20, 32, 16)
        unten.setSpacing(12)
        unten.addWidget(self._zeile)
        unten.addWidget(self._balken)
        unten.addStretch(1)
        reihe = QHBoxLayout()
        unten.addLayout(reihe)
        reihe.addStretch(1)
        reihe.addWidget(self._weiter)

        self._takt = QTimer(self)
        self._takt.setInterval(_TAKT_MS)
        self._takt.timeout.connect(self.zeichne)
        self._ende = QTimer(self)
        self._ende.setSingleShot(True)
        self._ende.timeout.connect(self.close)
        self.zeichne()

    # -- Von aussen --------------------------------------------------------------------

    def zeige(self) -> None:
        from PySide6.QtWidgets import QApplication

        from .titlebar import apply_dark_titlebar

        self.show()
        apply_dark_titlebar(self, hide_caption=True, leiste=BAND, schrift=AUF_BAND)
        self._takt.start()
        self._ende.start(_SPAETESTENS_MS)
        QApplication.processEvents()    # hier gibt es noch keine App, die es stoeren koennte

    def beginne(self, schritt: str) -> None:
        self.stand.beginne(schritt)
        self._sofort()

    def beende(self, schritt: str) -> None:
        self.stand.beende(schritt)
        self._sofort()

    def verbinde(self, bus, ki_erwartet: bool, taste: str) -> None:
        """An die laufende App haengen — bevor deren Ladethreads anfangen, sonst ginge
        ein schnelles „fertig“ verloren."""
        self._taste = taste
        self.beginne("erkennung")
        if ki_erwartet:
            self.beginne("ki")
            bus.ki_status.connect(self._ki)
        else:
            self.stand.beende("ki")
        bus.erkennung_geladen.connect(self._erkennung)

    # -- Innen -------------------------------------------------------------------------

    def _erkennung(self, ok: bool) -> None:
        self.stand.erkennung_ok = ok
        self.beende("erkennung")

    def _ki(self, art: str, _grund: str) -> None:
        if art != "laedt":     # bereit, fehlt, freigegeben (Spiel): hier gibt es nichts mehr
            self.beende("ki")

    def _sofort(self) -> None:
        """Gleich malen: Waehrend die Fenster entstehen, laeuft keine Ereignisschleife."""
        self.zeichne()
        if self.isVisible():
            self.repaint()

    def zeichne(self) -> None:
        text = self.stand.text(self._taste)
        if text != self._zeile.text():
            self._zeile.setText(text)
            self._zeile.setAccessibleName(text)
        self._weiter.setText(tr("Schließen") if self.stand.alles_fertig
                             else tr("Im Hintergrund weiter"))
        self._balken.setze(self.stand.anteil())
        if self.stand.alles_fertig and not self._geht:
            self._geht = True
            self._takt.stop()
            self._ende.start(_BEREIT_MS if self.stand.erkennung_ok else _FEHLER_MS)

    def closeEvent(self, event) -> None:
        self._takt.stop()
        self._ende.stop()
        super().closeEvent(event)
