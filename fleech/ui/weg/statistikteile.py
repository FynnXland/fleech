"""Bausteine der Statistik: Abschnitt, Zeitband, Zeile mit Knöpfen, Balkenzeile."""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from ..theme import FS_TEXT, FS_WORT, MUTED, TEXT, TRACK
from ..umbruch import Umbruch
from ..widgets import UsageBar, _ElidedLabel
from .knopf import Knopf
from .satz import satzschrift
from .statistiksaetze import kurz

ZAHLSPALTE = 76


def text(inhalt: str = "", pt: float = FS_WORT, farbe: str = TEXT, fett: bool = False) -> QLabel:
    feld = QLabel(inhalt)
    feld.setTextFormat(Qt.PlainText)
    feld.setWordWrap(True)
    feld.setIndent(0)
    feld.setStyleSheet(f"color: {farbe}; font-size: {pt}pt;"
                       + (" font-weight: 600;" if fett else ""))
    return feld


def nebentext(inhalt: str = "") -> QLabel:
    return text(inhalt, FS_TEXT, MUTED)


class Abschnitt(QWidget):
    """Überschrift, darunter der Inhalt. Keine Karte, der Abstand trennt."""

    def __init__(self, titel: str, teile: list[QWidget], oben: int = 0):
        super().__init__()
        self.kasten = QVBoxLayout(self)
        self.kasten.setContentsMargins(0, oben, 0, 0)
        self.kasten.setSpacing(6)
        self.titel = text(titel, fett=True)
        for teil in (self.titel, *teile):
            self.kasten.addWidget(teil)


class Reihen(QWidget):
    """Zeilen untereinander, bei jeder Änderung neu."""

    def __init__(self):
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self.zeilen: list[QWidget] = []

    def setze(self, zeilen: list[QWidget]) -> None:
        for alt in self.zeilen:
            self._lay.removeWidget(alt)
            alt.setHidden(True)
            alt.deleteLater()
        self.zeilen = zeilen
        for neu in zeilen:
            self._lay.addWidget(neu)


class Zeile(QWidget):
    """„7-mal | Die KI war zu langsam. | [Knöpfe]“; schmal stehen die Knöpfe darunter."""

    def __init__(self, zahl: str, satz: str, knoepfe: list[Knopf]):
        super().__init__()
        self._zahl = text(zahl, fett=True)
        self._zahl.setFixedWidth(ZAHLSPALTE)
        self._satz = text(satz)
        self._halter = QWidget()
        reihe = Umbruch(self._halter, 6, 6)
        for knopf in knoepfe:
            reihe.addWidget(knopf)
        self.knoepfe = knoepfe
        self._gitter = QGridLayout(self)
        self._gitter.setContentsMargins(0, 9, 0, 10)
        self._gitter.setHorizontalSpacing(12)
        self._gitter.setVerticalSpacing(6)
        self._gitter.setColumnStretch(1, 1)
        self._gitter.addWidget(self._zahl, 0, 0, Qt.AlignTop if len(knoepfe) > 2 else
                               Qt.AlignVCenter)
        self._gitter.addWidget(self._satz, 0, 1)
        self._schmal: bool | None = None
        self.ordne(False)                # gleich ins Layout: Sonst blitzt der Halter als Fenster auf

    def ordne(self, schmal: bool) -> None:
        if schmal == self._schmal:
            return
        self._schmal = schmal
        self._gitter.removeWidget(self._halter)
        if schmal:
            self._gitter.addWidget(self._halter, 1, 1)
        else:
            self._gitter.addWidget(self._halter, 0, 2)
        if not self.knoepfe:
            self._halter.setHidden(True)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor(TRACK))
        p.end()


class Zeitband(QWidget):
    """Die Schritte einer Wartezeit hintereinander, jeder so lang, wie er dauert.

    Eine Farbe: Was wozu gehört, sagen die Lücken und die Schrift darunter. Der Strich
    beginnt links bei null und füllt die Breite, die Zahlen stehen immer dabei."""

    DICKE, LUECKE, SCHMALSTES = 12, 5, 12

    def __init__(self):
        super().__init__()
        self._schritte: list[tuple[str, int]] = []
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def _schriften(self):
        return (satzschrift(self.font(), fett=True, pt=FS_WORT),
                satzschrift(self.font(), pt=FS_TEXT))

    def sizeHint(self) -> QSize:
        fett, klein = (QFontMetricsF(s) for s in self._schriften())
        return QSize(320, ceil(6 + self.DICKE + 6 + fett.height() + klein.height()))

    def minimumSizeHint(self) -> QSize:
        return QSize(200, self.sizeHint().height())

    def setze(self, schritte: list[tuple[str, int]]) -> None:
        self._schritte = schritte
        self.setAccessibleName(", ".join(f"{name} {kurz(ms)}" for name, ms in schritte))
        self.updateGeometry()
        self.update()

    def stuecke(self, breite: float) -> list[tuple[float, float]]:
        """(x, Breite) je Schritt. Kurze bleiben sichtbar, die längeren geben dafür ab."""
        if not self._schritte:
            return []
        frei = breite - self.LUECKE * (len(self._schritte) - 1)
        gesamt = sum(ms for _, ms in self._schritte)
        breiten = [ms * frei / gesamt for _, ms in self._schritte]
        fehlt = sum(max(0.0, self.SCHMALSTES - b) for b in breiten)
        gross = sum(b for b in breiten if b > self.SCHMALSTES)
        breiten = [self.SCHMALSTES if b <= self.SCHMALSTES else b - fehlt * b / gross
                   for b in breiten]
        raus, x = [], 0.0
        for b in breiten:
            raus.append((x, b))
            x += b + self.LUECKE
        return raus

    def schriftstellen(self, breite: float) -> list[tuple[float, float]]:
        """(x, Breite) der Beschriftung: unter dem Strich, aber nie übereinander."""
        fett, klein = (QFontMetricsF(s) for s in self._schriften())
        breiten = [max(fett.horizontalAdvance(name), klein.horizontalAdvance(kurz(ms)))
                   for name, ms in self._schritte]
        stellen, ende = [], 0.0
        for (x, _b), b in zip(self.stuecke(breite), breiten):
            stellen.append(max(x, ende))
            ende = stellen[-1] + b + 16
        grenze = breite
        for i in range(len(stellen) - 1, -1, -1):        # von rechts zurückschieben
            stellen[i] = max(0.0, min(stellen[i], grenze - breiten[i]))
            grenze = stellen[i] - 16
        return list(zip(stellen, breiten))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TEXT))
        for x, b in self.stuecke(self.width()):
            p.drawRoundedRect(QRectF(x, 6, b, self.DICKE), self.DICKE / 2, self.DICKE / 2)
        fett, klein = self._schriften()
        ff, fk = QFontMetricsF(fett), QFontMetricsF(klein)
        oben = 6 + self.DICKE + 6
        for (x, _b), (name, ms) in zip(self.schriftstellen(self.width()), self._schritte):
            p.setPen(QColor(TEXT))
            p.setFont(fett)
            p.drawText(QPointF(x, oben + ff.ascent()), name)
            p.setPen(QColor(MUTED))
            p.setFont(klein)
            p.drawText(QPointF(x, oben + ff.height() + fk.ascent()), kurz(ms))
        p.end()


def balkenzeile(name: str, anteil: float, wert: str) -> QWidget:
    """Name, Balken ab null, Wert als Text."""
    zeile = QWidget()
    zeile.setAccessibleName(f"{name}: {wert}")
    lay = QHBoxLayout(zeile)
    lay.setContentsMargins(0, 3, 0, 3)
    lay.setSpacing(12)
    links = _ElidedLabel()
    links.setFixedWidth(180)
    links.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt;")
    links.setFullText(name)
    links.setToolTip(name)
    balken = UsageBar()
    balken.set_share(anteil)
    rechts = QLabel(wert)
    rechts.setMinimumWidth(64)
    rechts.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    rechts.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt;")
    lay.addWidget(links)
    lay.addWidget(balken, 1)
    lay.addWidget(rechts)
    return zeile
