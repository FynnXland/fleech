"""Eine Zeile der Formatliste: „Coding in VS Code“, darunter leise, was daraus wird.

Ein Klick klappt sie auf (`formatinnen.py`). Das Innere entsteht erst dann; dreißig
Formate kosten zugeklappt nur dreißig gemalte Zeilen.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QVBoxLayout, QWidget

from ...i18n import tr
from ..theme import FS_TEXT, MUTED, ROW_HOVER, TEXT, TRACK
from .formatinnen import EINZUG, Formatinnen
from .formatquelle import Kopfzeile
from .satz import satzschrift

ZU, AUF = 58, 40
_PUNKT, _TEXT = 10, EINZUG       # Farbpunkt, dann der Text
_WINKEL = 26


class Zeilenkopf(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.werte = Kopfzeile("", "", "", TEXT)
        self.offen = False
        self.setFont(satzschrift(self.font()))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def setze(self, werte: Kopfzeile) -> None:
        self.werte = werte
        self.setAccessibleName(f"{werte.name} {werte.wo}. {werte.was}")
        self._zeige_voll()
        self.update()

    def setze_offen(self, offen: bool) -> None:
        self.offen = offen
        self.setAccessibleDescription(tr("aufgeklappt") if offen else tr("zugeklappt"))
        self._zeige_voll()
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(200, AUF if self.offen else ZU)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.sizeHint().height())

    def _breiten(self) -> tuple[float, float]:
        """(Name, Rest der Zeile): Der Name geht vor, „in VS Code“ kürzt zuerst."""
        platz = self.width() - _TEXT - _WINKEL
        name = QFontMetricsF(satzschrift(self.font(), fett=True)).horizontalAdvance(
            self.werte.name)
        breite = min(ceil(name) + 1, platz)
        return breite, max(0, platz - breite - 6)

    def _zeige_voll(self) -> None:
        name, rest = self._breiten()
        w = self.werte
        passt = (QFontMetricsF(satzschrift(self.font(), fett=True)).horizontalAdvance(w.name)
                 <= name and QFontMetricsF(self.font()).horizontalAdvance(w.wo) <= rest
                 and (self.offen or QFontMetricsF(satzschrift(self.font(), pt=FS_TEXT))
                      .horizontalAdvance(w.was) <= self.width() - _TEXT))
        self.setToolTip("" if passt else f"{w.name} {w.wo}\n{w.was}")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._zeige_voll()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.isDown():
            p.fillRect(self.rect(), QColor(ROW_HOVER))
        w, oben, hoehe = self.werte, 7 if not self.offen else 6, 26
        mitte = oben + hoehe / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(w.farbe))
        p.drawEllipse(QRectF(2, mitte - _PUNKT / 2, _PUNKT, _PUNKT))
        name, rest = self._breiten()
        self._text(p, _TEXT, oben, hoehe, name, w.name, TEXT, satzschrift(self.font(), fett=True))
        self._text(p, _TEXT + name + 5, oben, hoehe, rest, w.wo, TEXT, self.font())
        if not self.offen:
            self._text(p, _TEXT, oben + hoehe, 20, self.width() - _TEXT, w.was, MUTED,
                       satzschrift(self.font(), pt=FS_TEXT))
        x, y = self.width() - 16.0, mitte
        p.setPen(QPen(QColor(MUTED), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        d = 2 if self.offen else -2
        p.drawPolyline([QPointF(x, y + d), QPointF(x + 4, y - d), QPointF(x + 8, y + d)])
        p.end()

    @staticmethod
    def _text(p, x, y, hoehe, breite, text, farbe, schrift) -> None:
        p.setFont(schrift)
        p.setPen(QColor(farbe))
        p.drawText(QRectF(x, y, breite, hoehe), Qt.AlignVCenter | Qt.TextSingleLine,
                   QFontMetricsF(schrift).elidedText(text, Qt.ElideRight, breite))

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)


class Formatzeile(QWidget):
    umgeklappt = Signal()

    def __init__(self, quelle, profil: dict, parent=None):
        super().__init__(parent)
        self._quelle, self.profil = quelle, profil
        self.innen: Formatinnen | None = None
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 1)
        self._lay.setSpacing(0)
        self.kopf = Zeilenkopf(self)
        self.kopf.setze_offen(False)
        self.kopf.clicked.connect(self.umgeklappt)
        self._lay.addWidget(self.kopf)
        self.refresh()

    def refresh(self) -> None:
        self.kopf.setze(self._quelle.kopf(self.profil))
        if self.innen is not None:
            self.innen.refresh()

    def oeffne(self) -> Formatinnen:
        self.innen = Formatinnen(self._quelle, self.profil, self)
        self._lay.addWidget(self.innen)
        self._lay.setContentsMargins(0, 0, 0, 1)
        self.kopf.setze_offen(True)
        return self.innen

    def schliesse(self) -> None:
        if self.innen is None:
            return
        self._lay.removeWidget(self.innen)
        self.innen.setHidden(True)
        self.innen.deleteLater()
        self.innen = None
        self.kopf.setze_offen(False)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setPen(QPen(QColor(TRACK), 1))
        p.drawLine(self.rect().bottomLeft(), self.rect().bottomRight())
        p.end()
