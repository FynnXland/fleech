"""Ein Satz, in dem einzelne Wörter Bedienelemente sind: „Zum Diktieren [F9] [halten].“

Der Satz bricht um wie Text. Er zeichnet seine Wörter selbst und setzt echte Knöpfe
(`wort.py`, `haken.py`) in die Zeile, damit Tastatur und Bildschirmleser sie ohne
Zutun finden. Ein `QLabel` mit Verweisen kann das nicht: Dort gibt es keine Namen je
Verweis und keine Trefferfläche.

    Satz(tr("Zum Diktieren {taste} {modus}."), {"taste": taste, "modus": modus})

`tr()` ohne Werte lässt die Platzhalter stehen. Der Satz zerlegt also die fertige
Übersetzung, und Englisch darf die Wörter umstellen („To dictate, {modus} {taste}.“).
Gelesen und mit Tab durchlaufen wird immer in der Reihenfolge der gewählten Sprache.
"""

from __future__ import annotations

import re
import string
from math import ceil

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..theme import (
    AUF_WARNUNG, DEAKTIVIERT, FS_KLEIN, FS_WORT, ROW_HOVER, TEXT, WARNUNG_FLAECHE,
)

# Schriftgröße der Sätze und ihrer Wörter.
SATZ_PT = FS_WORT

ZEILE = 28           # Mindesthöhe einer Zeile
RAND = 4             # oben und unten
HOECHSTBREITE = 640  # breiter wird kein Satz: Lange Zeilen liest niemand gern
SCHMALSTES_WORT = 40
HERVOR_MS = 2500


def satzschrift(basis: QFont, fett: bool = False, pt: float = SATZ_PT) -> QFont:
    schrift = QFont(basis)
    # Ausdrücklich, auch wenn es dieselbe ist: Sonst nimmt der Painter in Listen die
    # Schrift, die Windows für Listen vorsieht (Segoe UI), gemessen wird aber mit unserer.
    schrift.setFamilies(basis.families())
    schrift.setPointSizeF(pt)
    schrift.setWeight(QFont.DemiBold if fett else QFont.Normal)
    return schrift


def zerlege(text: str) -> list[list[tuple[str, str]]]:
    """Satz → Klumpen, zwischen denen umgebrochen werden darf.

    Ein Klumpen ist eine Folge ohne Leerzeichen aus ("text", …) und ("wort", name).
    So bleibt der Punkt nach einem Knopf an dem Knopf und rutscht nie allein in die
    nächste Zeile. Geschützte Leerzeichen trennen nicht."""
    klumpen: list[list[tuple[str, str]]] = [[]]
    for stueck, name, _format, _umwandlung in string.Formatter().parse(text):
        for i, teil in enumerate(re.split("[ \n]+", stueck)):
            if i:
                klumpen.append([])
            if teil:
                klumpen[-1].append(("text", teil))
        if name is not None:
            klumpen[-1].append(("wort", name))
    return [k for k in klumpen if k]


def _namen(klumpen) -> list[str]:
    return [n for k in klumpen for art, n in k if art == "wort"]


def fliesse(klumpen: list[list[float]], breite: float, leer: float) -> list[list[tuple]]:
    """Reine Rechnung: Breiten je Klumpen → Zeilen aus (klumpen, teil, x, breite)."""
    zeilen: list[list[tuple]] = [[]]
    x = 0.0
    for i, breiten in enumerate(klumpen):
        gesamt = sum(breiten)
        if x > 0 and x + leer + gesamt > breite:
            zeilen.append([])
            x = 0.0
        elif x > 0:
            x += leer
        for j, b in enumerate(breiten):
            zeilen[-1].append((i, j, x, b))
            x += b
    return zeilen


def zerteile(wort: str, breite: float, messe) -> list[str]:
    """Ein Wort, das allein breiter ist als die Zeile, in passende Stücke teilen."""
    teile, rest = [], wort
    while rest:
        n = len(rest)
        while n > 1 and messe(rest[:n]) > breite:
            n -= 1
        teile.append(rest[:n])
        rest = rest[n:]
    return teile


class Satz(QWidget):
    """`woerter`: Platzhalter → Widget. Ein Widget darf `grundlinie()` (Abstand der
    Schriftlinie von oben), `satzwert()` (was im vorgelesenen Satz steht) und
    `hinweis()` (Warnung unter dem Satz) anbieten; sonst steht es mittig in der Zeile.
    `davor` steht links vom Satz im Einzug (das Kästchen in `haken.py`)."""

    def __init__(self, text: str, woerter: dict[str, QWidget] | None = None, parent=None,
                 davor: QWidget | None = None, einzug: int = 0):
        super().__init__(parent)
        self._woerter = dict(woerter or {})
        self._einzug = einzug
        self._hervor = False
        self._klumpen: list = []
        self._malen: list[tuple[QPointF, str]] = []       # Grundlinie und Text
        self._warnungen: list[tuple[QPointF, str]] = []
        self.setFont(satzschrift(self.font()))
        regel = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)
        # Tab läuft in der Reihenfolge, in der Kinder ihren Eltern gegeben werden. Darum
        # hier in Lesefolge: `setTabOrder` allein lässt zwei Knöpfe stehen, wenn sie im
        # Kreis schon aufeinander folgen (Qt 6.11), und das erste Wort bliebe das letzte.
        if davor is not None:
            davor.setParent(self)
        for name in dict.fromkeys(_namen(zerlege(text)) + list(self._woerter)):
            if name in self._woerter:
                self._woerter[name].setParent(self)
        self.setze_text(text)

    # -- Inhalt ---------------------------------------------------------------------

    def setze_text(self, text: str) -> None:
        """Anderer Satzbau mit denselben Wörtern. Was im neuen Text nicht vorkommt,
        ist ausgeblendet: „Andere Apps bleiben {fokus}.“ braucht keine Lautstärke."""
        self._klumpen = zerlege(text)
        namen = _namen(self._klumpen)
        unbekannt = [n for n in namen if n not in self._woerter]
        if unbekannt:
            raise KeyError(f"Satz ohne Bedienelement für {unbekannt}: {text!r}")
        for name, w in self._woerter.items():
            w.setHidden(name not in namen)
        for davor, danach in zip(namen, namen[1:]):
            QWidget.setTabOrder(self._woerter[davor], self._woerter[danach])
        self.wort_geaendert()

    def vorgelesen(self) -> str:
        """Der ganze Satz mit den eingestellten Werten."""
        return " ".join("".join(t if art == "text" else self._wert(self._woerter[t])
                                for art, t in k) for k in self._klumpen)

    def fuer_die_suche(self) -> str:
        """Der Satz ohne Knöpfe, die neben einem Wert stehen: „… OpenAI: gespeichert“ und
        nicht auch noch „Schlüssel entfernen“."""
        mit_wert = any(hasattr(w, "satzwert") for w in self._sichtbare())
        teile = ("".join(t if art == "text" else "" if mit_wert and not hasattr(
            self._woerter[t], "satzwert") else self._wert(self._woerter[t]) for art, t in k)
            for k in self._klumpen)
        return " ".join(t for t in teile if t)

    def hebe_hervor(self) -> None:
        """Nach einem Sprung hierher kurz hinterlegt, damit das Auge ihn findet."""
        self._hervor = True
        self.update()
        QTimer.singleShot(HERVOR_MS, self, self._beruhige)

    def _beruhige(self) -> None:
        self._hervor = False
        self.update()

    @staticmethod
    def _wert(w: QWidget) -> str:
        return w.satzwert() if hasattr(w, "satzwert") else w.text().replace("&&", "&")

    def _sichtbare(self) -> list[QWidget]:
        return [self._woerter[n] for n in _namen(self._klumpen)]

    def _hinweise(self) -> list[str]:
        return [w.hinweis() for w in self._sichtbare() if hasattr(w, "hinweis") and w.hinweis()]

    def wort_geaendert(self) -> None:
        """Ein Wort hat einen neuen Wert und damit eine neue Breite.

        Die Wörter rufen das selbst auf. Qt meldet es nur sichtbaren Eltern; ein Satz
        auf einer gerade verdeckten Seite behielte sonst seine alte Höhe."""
        satz = self.vorgelesen()
        beschreibung = " ".join([satz] + self._hinweise())
        self.setAccessibleName(satz)
        for w in self._sichtbare():
            w.setAccessibleDescription(beschreibung)
        self.updateGeometry()
        self._lege(self.width(), setzen=True)
        self.update()

    # -- Maße -----------------------------------------------------------------------

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        return self._lege(breite)

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(self.font())
        natur = sum(sum(self._breiten(k, fm)) for k in self._klumpen)
        natur += fm.horizontalAdvance(" ") * max(0, len(self._klumpen) - 1)
        b = min(HOECHSTBREITE, ceil(natur) + self._einzug)
        return QSize(b, self._lege(b))

    def minimumSizeHint(self) -> QSize:
        return QSize(self._einzug + 2 * SCHMALSTES_WORT, ZEILE + 2 * RAND)

    def _breiten(self, klumpen, fm: QFontMetricsF) -> list[float]:
        return [fm.horizontalAdvance(t) if art == "text" else self._woerter[t].sizeHint().width()
                for art, t in klumpen]

    # -- Anordnung ------------------------------------------------------------------

    def _passend(self, breite: float, fm: QFontMetricsF) -> tuple[list, list]:
        """Klumpen und Breiten, von denen keiner breiter ist als die Zeile: Ein zu langes
        Bedienelement wird schmaler (und kürzt mit „…“), ein zu langes Wort geteilt."""
        klumpen, breiten = [], []
        for k in self._klumpen:
            b = self._breiten(k, fm)
            zuviel = sum(b) - breite
            if zuviel > 0:
                stellen = [i for i, (art, _) in enumerate(k) if art == "wort"]
                if stellen:
                    i = max(stellen, key=b.__getitem__)
                    b[i] = max(SCHMALSTES_WORT, b[i] - ceil(zuviel))
                else:
                    for teil in zerteile("".join(t for _, t in k), breite, fm.horizontalAdvance):
                        klumpen.append([("text", teil)])
                        breiten.append([fm.horizontalAdvance(teil)])
                    continue
            klumpen.append(k)
            breiten.append(b)
        return klumpen, breiten

    def _lege(self, breite: int, setzen: bool = False) -> int:
        """Höhe bei dieser Breite; mit `setzen` auch Text und Bedienelemente platzieren."""
        nutzbar = max(SCHMALSTES_WORT, min(breite, HOECHSTBREITE) - self._einzug)
        fm = QFontMetricsF(self.font())
        klumpen, breiten = self._passend(nutzbar, fm)
        text_oben = (ZEILE - fm.height()) / 2 + fm.ascent()
        malen, y = [], float(RAND)
        for zeile in fliesse(breiten, nutzbar, fm.horizontalAdvance(" ")):
            teile = [(klumpen[i][j], x, b) for i, j, x, b in zeile]
            oben, unten = text_oben, ZEILE - text_oben
            for (art, t), _x, _b in teile:
                if art == "wort":
                    o, u = self._ueber_unter(self._woerter[t], text_oben)
                    oben, unten = max(oben, o), max(unten, u)
            linie = y + oben
            for (art, t), x, b in teile:
                if art == "text":
                    malen.append((QPointF(self._einzug + x, linie), t))
                elif setzen:
                    w = self._woerter[t]
                    o, _u = self._ueber_unter(w, text_oben)
                    w.setGeometry(QRect(self._einzug + int(x), round(linie - o),
                                        int(b), w.sizeHint().height()))
            y += oben + unten
        y, warnungen = self._lege_hinweise(y, nutzbar)
        if setzen:
            self._malen, self._warnungen = malen, warnungen
        return ceil(y + RAND)

    @staticmethod
    def _ueber_unter(w: QWidget, text_oben: float) -> tuple[float, float]:
        hoehe = w.sizeHint().height()
        oben = w.grundlinie() if hasattr(w, "grundlinie") else hoehe / 2 + text_oben - ZEILE / 2
        return oben, hoehe - oben

    def _lege_hinweise(self, y: float, breite: float) -> tuple[float, list]:
        fm = QFontMetricsF(satzschrift(self.font(), pt=FS_KLEIN))
        leer = fm.horizontalAdvance(" ")
        malen = []
        breite -= 6          # Rand der Bernsteinfläche
        for hinweis in self._hinweise():
            worte = [t for w in hinweis.split() for t in zerteile(w, breite, fm.horizontalAdvance)]
            for zeile in fliesse([[fm.horizontalAdvance(w)] for w in worte], breite, leer):
                malen += [(QPointF(self._einzug + x, y + fm.ascent()), worte[i])
                          for i, _j, x, _b in zeile]
                y += fm.lineSpacing()
        return y, malen

    # -- Qt -------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._lege(self.width(), setzen=True)

    def event(self, ereignis) -> bool:
        if ereignis.type() == QEvent.LayoutRequest:      # fremdes Widget im Satz wurde breiter
            self.updateGeometry()
            self._lege(self.width(), setzen=True)
            self.update()
        return super().event(ereignis)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        if self._hervor:
            p.fillRect(self.rect(), QColor(ROW_HOVER))
        p.setPen(QColor(TEXT if self.isEnabled() else DEAKTIVIERT))
        for punkt, text in self._malen:
            p.drawText(punkt, text)
        if self._warnungen:
            # Dunkle Schrift auf Bernstein: Bernstein als Schrift ist auf Weiß zu schwach.
            schrift = satzschrift(self.font(), pt=FS_KLEIN)
            fm = QFontMetricsF(schrift)
            p.setFont(schrift)
            p.setPen(QColor(AUF_WARNUNG))
            zeilen: dict[float, float] = {}
            for punkt, text in self._warnungen:
                zeilen[punkt.y()] = punkt.x() + fm.horizontalAdvance(text)
            for y, rechts in zeilen.items():
                p.fillRect(QRectF(self._einzug, y - fm.ascent(), rechts - self._einzug + 6,
                                  fm.lineSpacing()), QColor(WARNUNG_FLAECHE))
            for punkt, text in self._warnungen:
                p.drawText(punkt + QPointF(3, 0), text)
        p.end()
