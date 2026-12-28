"""Das Band: Stimme, Wörter, Format, Text. Navigation und Kurzfassung des Diktats in einem.

Jede Station zeigt, was dort mit dem gewählten Diktat geschah, und öffnet den Ort, an dem
man es einstellt. Die gewählte Station geht ohne Kante in die Seite darunter über.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QTextLayout
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QSizePolicy, QWidget

from ...i18n import N_, tr
from ..theme import (
    AUF_BAND, AUF_BAND_2, BAND, BAND_TIEF, BG, FS_TEXT, FS_WORT, MUTED, RADIUS_MITTEL, TEXT,
)
from .diktatbild import Diktatbild
from .masse import HOCH, Stufe
from .satz import satzschrift
from .wortspur import male_format, male_stimme, male_woerter

STATIONEN = (("stimme", N_("Stimme")), ("woerter", N_("Wörter")),
             ("format", N_("Format")), ("text", N_("Text")))
_LUFT = 12


def mit_tastatur(w: QWidget) -> bool:
    """Fokus, der per Tab kam. Auf dem Band ist der Ring der App nicht zu sehen."""
    return w.hasFocus() and w.window().testAttribute(Qt.WA_KeyboardFocusChange)


def male_fokus(p: QPainter, w: QWidget, farbe: str) -> None:
    if mit_tastatur(w):
        p.setPen(QPen(QColor(farbe), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(w.rect()).adjusted(3, 3, -3, -3), RADIUS_MITTEL, RADIUS_MITTEL)


class Station(QAbstractButton):
    def __init__(self, schluessel: str, titel: str, nummer: int):
        super().__init__()
        self.schluessel = schluessel
        self._titel = titel
        self._bild = Diktatbild()
        self._stufe = HOCH
        self._zu = False
        self._statt: tuple[str, str] | None = None
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setProperty("ohneFokusring", True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setToolTip(tr("Alt+{n}", n=nummer))
        self.setze_bild(self._bild)

    def sizeHint(self) -> QSize:
        return QSize(160, self._stufe.band_zu if self._zu else self._stufe.band)

    def setze_stufe(self, stufe: Stufe, zu: bool) -> None:
        self._stufe, self._zu = stufe, zu
        self.update()

    def setze_bild(self, bild: Diktatbild) -> None:
        self._bild = bild
        self._benenne()

    def setze_angabe(self, statt: tuple[str, str] | None) -> None:
        """(lang, kurz) statt der Angabe zum Diktat; None = wieder das Diktat."""
        self._statt = statt
        self._benenne()

    def _benenne(self) -> None:
        angabe = self.angabe(kurz=False)
        self.setAccessibleName(tr("{name}: {wert}", name=self._titel, wert=angabe)
                               if angabe else self._titel)
        self.update()

    def angabe(self, kurz: bool) -> str:
        if self._statt is not None:
            return self._statt[kurz]
        b = self._bild
        if self.schluessel == "stimme":
            return b.laenge_kurz if kurz else b.laenge
        if self.schluessel == "woerter":
            return b.woerter_kurz if kurz else b.woerter
        if self.schluessel == "format":
            return b.format
        return tr("in {app}", app=b.app) if b.app else ""

    # -- Zeichnen ---------------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._male_grund(p)
        gewaehlt = self.isChecked()
        farbe, neben = (TEXT, MUTED) if gewaehlt else (AUF_BAND, AUF_BAND_2)
        if self._zu:
            self._male_zeile(p, farbe, neben)
            male_fokus(p, self, farbe)
            p.end()
            return
        inhalt = self._male_kopf(p, farbe, neben)
        if self.schluessel == "stimme" and self._bild.laenge:
            male_stimme(p, inhalt, self._bild.pegel, farbe)
        elif self.schluessel == "woerter":
            male_woerter(p, inhalt, self._bild.gehoert, farbe)
        elif self.schluessel == "format":
            male_format(p, inhalt, self._bild.text, farbe)
        elif self.schluessel == "text":
            self._male_text(p, inhalt, farbe)
        male_fokus(p, self, farbe)
        p.end()

    def _male_grund(self, p: QPainter) -> None:
        if not self.isChecked() and not self.underMouse():
            return
        # Nur oben rund: unten geht die Station in die Seite über.
        form = QPainterPath()
        form.addRoundedRect(QRectF(self.rect()).adjusted(0, 0, 0, RADIUS_MITTEL * 2),
                            RADIUS_MITTEL, RADIUS_MITTEL)
        p.fillPath(form, QColor(BG if self.isChecked() else BAND_TIEF))

    def _male_zeile(self, p: QPainter, farbe: str, neben: str) -> None:
        """Eingeklappt: „Stimme 18 s“, mehr nicht."""
        titel = satzschrift(self.font(), fett=True, pt=FS_TEXT)
        klein = satzschrift(self.font(), pt=FS_TEXT)
        fm, fk = QFontMetricsF(titel), QFontMetricsF(klein)
        breite = self.width() - 2 * _LUFT
        linie = (self.height() - fm.height()) / 2 + fm.ascent()
        p.setPen(QColor(farbe))
        p.setFont(titel)
        p.drawText(QPointF(_LUFT, linie), fm.elidedText(self._titel, Qt.ElideRight, breite))
        x = fm.horizontalAdvance(self._titel) + 8
        if breite - x > 30:
            p.setPen(QColor(neben))
            p.setFont(klein)
            p.drawText(QPointF(_LUFT + x, linie),
                       fk.elidedText(self.angabe(kurz=True), Qt.ElideRight, breite - x))

    def _male_kopf(self, p: QPainter, farbe: str, neben: str) -> QRectF:
        """Titel und Angabe; gibt zurück, wo darunter Platz für die Spur ist."""
        flach = self._stufe is not HOCH
        titel = satzschrift(self.font(), fett=True, pt=FS_TEXT if flach else FS_WORT)
        klein = satzschrift(self.font(), pt=FS_TEXT)
        fm, fk = QFontMetricsF(titel), QFontMetricsF(klein)
        breite = self.width() - 2 * _LUFT
        oben = 6 if self._stufe.name == "flach" else 8
        linie = oben + fm.ascent()
        p.setPen(QColor(farbe))
        p.setFont(titel)
        p.drawText(QPointF(_LUFT, linie), fm.elidedText(self._titel, Qt.ElideRight, breite))
        p.setPen(QColor(neben))
        p.setFont(klein)
        if flach:                                  # Angabe rechts in derselben Zeile
            platz = breite - fm.horizontalAdvance(self._titel) - 10
            angabe = fk.elidedText(self.angabe(kurz=True), Qt.ElideRight, max(0, platz))
            if platz > 30:
                p.drawText(QPointF(_LUFT + breite - fk.horizontalAdvance(angabe), linie), angabe)
            unten = oben + fm.height()
            luft = 4 if self._stufe.name == "flach" else 8
        else:
            p.drawText(QPointF(_LUFT, oben + fm.height() + 2 + fk.ascent()),
                       fk.elidedText(self.angabe(kurz=False), Qt.ElideRight, breite))
            unten = oben + fm.height() + 2 + fk.height()
            luft = 6
        return QRectF(_LUFT, unten + luft, breite,
                      self.height() - unten - luft - (6 if flach else 8))

    def _male_text(self, p: QPainter, feld: QRectF, farbe: str) -> None:
        schrift = satzschrift(self.font(), pt=FS_TEXT)
        fm = QFontMetricsF(schrift)
        text = " ".join(self._bild.text.split())
        p.setPen(QColor(farbe))
        p.setFont(schrift)
        satz = QTextLayout(text[:600], schrift)
        satz.beginLayout()
        y, anfang = feld.y(), 0
        while anfang < len(text) and y + fm.height() <= feld.bottom() + 3:
            zeile = satz.createLine()
            if not zeile.isValid():
                break
            zeile.setLineWidth(feld.width())
            letzte = y + 2 * fm.height() > feld.bottom() + 3
            stueck = text[anfang:] if letzte else text[anfang:anfang + zeile.textLength()]
            p.drawText(QPointF(feld.x(), y + fm.ascent()),
                       fm.elidedText(stueck, Qt.ElideRight, feld.width() + 1))
            anfang += zeile.textLength()
            y += fm.height()
        satz.endLayout()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)


class Band(QWidget):
    station_gewaehlt = Signal(str)

    def __init__(self):
        super().__init__()
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(12, 0, 12, 0)
        self._lay.setSpacing(0)
        self._gruppe = QButtonGroup(self)
        self.stationen: dict[str, Station] = {}
        for i, (schluessel, titel) in enumerate(STATIONEN):
            # „Wörter“ steht im Katalog klein, weil es sonst hinter einer Zahl steht.
            text = tr(titel)
            station = Station(schluessel, text[:1].upper() + text[1:], i + 1)
            station.clicked.connect(self._geklickt)      # gebundene Methode, kein Lambda
            self._gruppe.addButton(station)
            self._lay.addWidget(station, 1)
            self.stationen[schluessel] = station
        self.setze_stufe(HOCH)

    def _geklickt(self) -> None:
        self.station_gewaehlt.emit(self.sender().schluessel)

    def setze_stufe(self, stufe: Stufe, zu: bool = False) -> None:
        self.setFixedHeight(stufe.band_zu if zu else stufe.band)
        rand = stufe.rand - _LUFT
        self._lay.setContentsMargins(rand, 0, rand, 0)
        for station in self.stationen.values():
            station.setze_stufe(stufe, zu)

    def setze_bild(self, bild: Diktatbild) -> None:
        for station in self.stationen.values():
            station.setze_bild(bild)

    def setze_angaben(self, angaben: dict | None) -> None:
        """Je Station (lang, kurz) über einen Zeitraum; None = wieder das Diktat. Nur für das
        zugeklappte Band, offen zeichnet es die Spur des Diktats."""
        for name, station in self.stationen.items():
            station.setze_angabe(None if angaben is None else angaben.get(name, ("", "")))

    def setze_gewaehlt(self, schluessel: str) -> None:
        """„" = keine Station: Statistik oder Einstellungen sind offen."""
        self._gruppe.setExclusive(False)
        for name, station in self.stationen.items():
            station.setChecked(name == schluessel)
        self._gruppe.setExclusive(True)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BAND))
        p.end()
