"""Die Kopfzeile: Marke, welches Diktat das Band zeigt, und die Seiten neben dem Weg."""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QWidget

from ...i18n import tr
from ..marke import zeichen_pixmap
from ..pages.anzeigetext import datum
from ..theme import (
    AUF_BAND, AUF_BAND_2, BAND, BAND_TIEF, FS_MARKE, FS_TEXT, RADIUS_MITTEL,
)
from .band import male_fokus
from .masse import HOCH, Stufe
from .satz import satzschrift


class BandKnopf(QAbstractButton):
    """Ein Wort oder ein Pfeil auf dem Band. Gewählt steht er fett und unterstrichen."""

    def __init__(self, text: str = "", pfeil: int = 0, name: str = ""):
        super().__init__()
        self.setText(text)
        self._pfeil = pfeil              # -1 links, 1 rechts, -2 hoch, 2 runter
        self.setAccessibleName(name or text)
        self.setToolTip(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setProperty("ohneFokusring", True)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self) -> QSize:
        if self._pfeil:
            return QSize(28, 32)
        # Immer in der fetten Breite: Beim Wählen rückt so nichts.
        fm = QFontMetricsF(satzschrift(self.font(), fett=True, pt=FS_TEXT))
        return QSize(round(fm.horizontalAdvance(self.text())) + 22, 32)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isEnabled() and self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(BAND_TIEF))
            p.drawRoundedRect(QRectF(self.rect()), RADIUS_MITTEL, RADIUS_MITTEL)
        if self._pfeil:
            farbe = QColor(AUF_BAND)
            farbe.setAlphaF(1.0 if self.isEnabled() else 0.4)
            p.setPen(QPen(farbe, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            m, r = QRectF(self.rect()).center(), 2.5 if self._pfeil > 0 else -2.5
            punkte = [(-r, -5), (r, 0), (-r, 5)]
            if abs(self._pfeil) == 2:                  # senkrecht: x und y tauschen
                punkte = [(y, x) for x, y in punkte]
            p.drawPolyline([QPointF(m.x() + x, m.y() + y) for x, y in punkte])
        else:
            schrift = satzschrift(self.font(), fett=self.isChecked(), pt=FS_TEXT)
            fm = QFontMetricsF(schrift)
            breite = fm.horizontalAdvance(self.text())
            x, linie = (self.width() - breite) / 2, (self.height() - fm.height()) / 2 + fm.ascent()
            p.setFont(schrift)
            p.setPen(QColor(AUF_BAND))
            p.drawText(QPointF(x, linie), self.text())
            if self.isChecked():
                p.fillRect(QRectF(x, linie + 4, breite, 2), QColor(AUF_BAND))
        male_fokus(p, self, AUF_BAND)
        p.end()

    def setze_pfeil(self, pfeil: int, name: str) -> None:
        self._pfeil = pfeil
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)


def wann(ts: float, jetzt: _dt.datetime | None = None) -> str:
    """„11:18“, an anderen Tagen mit Datum."""
    zeit = _dt.datetime.fromtimestamp(ts)
    uhr = zeit.strftime("%H:%M")
    if zeit.date() == (jetzt or _dt.datetime.now()).date():
        return uhr
    return f"{datum(zeit.date())}, {uhr}"


class Kopfzeile(QWidget):
    blaettern = Signal(int)              # 1 = älter, -1 = neuer
    seite_gewaehlt = Signal(str)
    klappen = Signal()                   # Band auf eine Zeile einklappen und zurück

    def __init__(self, dpr: float = 1.0):
        super().__init__()
        self._lay = QHBoxLayout(self)
        self._lay.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(zeichen_pixmap(AUF_BAND, 22, dpr))
        self._name = QLabel("Fleech")
        self._name.setStyleSheet(
            f"color: {AUF_BAND}; font-size: {FS_MARKE}pt; font-weight: 600;")
        self.aelter = BandKnopf(pfeil=-1, name=tr("Älteres Diktat"))
        self.neuer = BandKnopf(pfeil=1, name=tr("Neueres Diktat"))
        self._wann = QLabel("")
        self._wann.setStyleSheet(f"color: {AUF_BAND}; font-size: {FS_TEXT}pt; font-weight: 500;")
        self._wann.setAccessibleName(tr("Gezeigtes Diktat"))
        self.seiten = {"insights": BandKnopf(tr("Statistik")),
                       "allgemein": BandKnopf(tr("Allgemein"))}
        for w in (logo, self._name):
            self._lay.addWidget(w)
        self._lay.addSpacing(8)
        self.klappe = BandKnopf(pfeil=-2, name=tr("Übersicht einklappen"))
        self.klappe.clicked.connect(self.klappen)
        for w in (self.aelter, self._wann, self.neuer, self.klappe):
            self._lay.addWidget(w)
        self._lay.addStretch(1)
        self.suchfeld = self.zeitraum = None
        self._mit_zeitraum = False
        for schluessel, knopf in self.seiten.items():
            knopf.setCheckable(True)
            knopf.setProperty("seite", schluessel)
            knopf.clicked.connect(self._geklickt)
            self._lay.addWidget(knopf)
        self.aelter.clicked.connect(self._aelter)
        self.neuer.clicked.connect(self._neuer)
        self.setze_diktat("", False, False)
        self.setze_stufe(HOCH)

    def nimm_suchfeld(self, feld) -> None:
        """Vor „Statistik“ und „Allgemein“; es nimmt sich den freien Platz (`suche.py`)."""
        self.suchfeld = feld
        self._lay.insertWidget(self._lay.indexOf(self.seiten["insights"]), feld, 10)

    def nimm_zeitraum(self, wahl) -> None:
        """Steht anstelle des Diktats da, solange die Statistik offen ist."""
        self.zeitraum = wahl
        self._lay.insertWidget(self._lay.indexOf(self.aelter), wahl)
        self.zeige_zeitraum(False)

    def zeige_zeitraum(self, an: bool) -> None:
        self._mit_zeitraum = an
        self.zeitraum.setHidden(not an)
        self._wann.setHidden(an)
        self._zeige_pfeile()

    def _zeige_pfeile(self) -> None:
        for pfeil in (self.aelter, self.neuer):
            pfeil.setHidden(self._mit_zeitraum or not self._mit_diktat)

    def _geklickt(self) -> None:
        self.seite_gewaehlt.emit(str(self.sender().property("seite")))

    def _aelter(self) -> None:
        self.blaettern.emit(1)

    def _neuer(self) -> None:
        self.blaettern.emit(-1)

    def setze_diktat(self, text: str, gibt_aelteres: bool, gibt_neueres: bool) -> None:
        self._wann.setText(text or tr("Noch kein Diktat"))
        farbe = AUF_BAND if text else AUF_BAND_2
        self._wann.setStyleSheet(f"color: {farbe}; font-size: {FS_TEXT}pt; font-weight: 500;")
        self._mit_diktat = bool(text)
        self._zeige_pfeile()
        self.aelter.setEnabled(gibt_aelteres)
        self.neuer.setEnabled(gibt_neueres)

    def setze_klappe(self, sichtbar: bool, zu: bool) -> None:
        self.klappe.setHidden(not sichtbar)
        self.klappe.setze_pfeil(2 if zu else -2, tr("Übersicht ausklappen") if zu
                                else tr("Übersicht einklappen"))

    def setze_gewaehlt(self, seite: str) -> None:
        for schluessel, knopf in self.seiten.items():
            knopf.setChecked(schluessel == seite)

    def setze_stufe(self, stufe: Stufe) -> None:
        self.setFixedHeight(stufe.kopf)
        self._lay.setContentsMargins(stufe.rand, 0, stufe.rand - 8, 0)
        self._name.setHidden(stufe is not HOCH)
        if self.suchfeld is not None:
            self.suchfeld.setze_stufe(stufe)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BAND))
        p.end()
