"""„Außerdem: Pause, Sprechpause“ — der seltene Rest einer Gruppe, zugeklappt.

Die Zeile sagt, was darin steckt; man muss nicht aufklappen, um das zu erfahren. Offen
stehen die Sätze darüber und die Zeile heißt „Weniger zeigen“. Wer mit der Tastatur
aufklappt, landet auf dem ersten neuen Bedienelement: Es steht VOR der Zeile, mit Tab
käme man sonst daran vorbei.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QVBoxLayout, QWidget

from ...i18n import tr
from ..theme import BORDER_CONTROL, FS_TEXT, MUTED, TEXT
from .satz import HOECHSTBREITE, fliesse, satzschrift, zerteile

ZEILE = 20
RAND = 6


class _Zeile(QAbstractButton):
    """„Außerdem:“ fett und unterstrichen, dahinter der Inhalt; bricht um."""

    def __init__(self, inhalt: str, parent=None):
        super().__init__(parent)
        self._inhalt = inhalt
        self.offen = False
        self.setFont(satzschrift(self.font(), pt=FS_TEXT))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        regel = QSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)
        self.setze_offen(False)

    def setze_offen(self, offen: bool) -> None:
        self.offen = offen
        self.setAccessibleName(" ".join(self._teile()))
        self.setAccessibleDescription(tr("aufgeklappt") if offen else tr("zugeklappt"))
        self.updateGeometry()
        self.update()

    def setze_inhalt(self, inhalt: str) -> None:
        if inhalt != self._inhalt:
            self._inhalt = inhalt
            self.setze_offen(self.offen)

    def _teile(self) -> list[str]:
        return [tr("Weniger zeigen")] if self.offen else [tr("Außerdem:"), self._inhalt]

    def _worte(self, breite: float) -> list[tuple[str, bool, float]]:
        fett = QFontMetricsF(satzschrift(self.font(), fett=True, pt=FS_TEXT))
        duenn = QFontMetricsF(self.font())
        worte = []
        for i, teil in enumerate(self._teile()):
            messe = (fett if i == 0 else duenn).horizontalAdvance
            worte += [(t, i == 0, messe(t)) for w in teil.split()
                      for t in zerteile(w, breite, messe)]
        return worte

    def _zeilen(self, breite: float):
        worte = self._worte(breite)
        leer = QFontMetricsF(self.font()).horizontalAdvance(" ")
        return worte, fliesse([[b] for _, _, b in worte], breite, leer)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        return len(self._zeilen(max(1, breite))[1]) * ZEILE + 2 * RAND

    def sizeHint(self) -> QSize:
        _worte, zeilen = self._zeilen(HOECHSTBREITE)
        b = ceil(max(z[-1][2] + z[-1][3] for z in zeilen)) + 1
        return QSize(b, self.heightForWidth(b))

    def minimumSizeHint(self) -> QSize:
        return QSize(80, ZEILE + 2 * RAND)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        worte, zeilen = self._zeilen(self.width())
        fm = QFontMetricsF(self.font())
        for n, zeile in enumerate(zeilen):
            linie = RAND + n * ZEILE + (ZEILE - fm.height()) / 2 + fm.ascent()
            fette = [(x, x + b) for i, _j, x, b in zeile if worte[i][1]]
            for i, _j, x, _b in zeile:
                text, fett, _ = worte[i]
                p.setFont(satzschrift(self.font(), fett=fett, pt=FS_TEXT))
                p.setPen(QColor(TEXT if fett else MUTED))
                p.drawText(QPointF(x, linie), text)
            if fette:
                p.setPen(QColor(TEXT if self.underMouse() else BORDER_CONTROL))
                p.drawLine(QPointF(fette[0][0], linie + 3.5), QPointF(fette[-1][1], linie + 3.5))
        p.end()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)


class Ausserdem(QWidget):
    """`inhalt` zählt auf, was darin steckt; `teile` sind meist Sätze."""

    def __init__(self, inhalt: str, teile: list[QWidget], parent=None):
        super().__init__(parent)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        self.bereich = QWidget(self)
        innen = QVBoxLayout(self.bereich)
        innen.setContentsMargins(0, 0, 0, 0)
        innen.setSpacing(0)
        for teil in teile:
            innen.addWidget(teil)
        self.zeile = _Zeile(inhalt, self)
        aussen.addWidget(self.bereich)
        aussen.addWidget(self.zeile, 0, Qt.AlignLeft)
        self.bereich.setHidden(True)
        self.zeile.clicked.connect(self._umschalten)

    def offen(self) -> bool:
        return self.zeile.offen

    def oeffne(self, offen: bool = True) -> None:
        self.bereich.setHidden(not offen)
        self.zeile.setze_offen(offen)

    def _umschalten(self) -> None:
        mit_tastatur = not self.zeile.underMouse()
        self.oeffne(not self.offen())
        if self.offen() and mit_tastatur:
            erstes = self._erstes_bedienelement()
            if erstes is not None:
                erstes.setFocus(Qt.TabFocusReason)

    def _erstes_bedienelement(self) -> QWidget | None:
        w = self.bereich.nextInFocusChain()
        while w is not None and self.bereich.isAncestorOf(w):
            if w.focusPolicy() & Qt.TabFocus and w.isVisibleTo(self.bereich):
                return w
            w = w.nextInFocusChain()
        return None
