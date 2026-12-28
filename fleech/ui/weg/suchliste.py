"""Die Treffer unter dem Suchfeld: Gruppen mit Überschrift, je Treffer eine Zeile.

Den Fokus behält das Feld. Die Liste liegt im Fenster selbst und ist kein eigenes: Ein
Popup nähme dem Feld die Tasten weg.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QLabel, QListView, QStyle, QStyledItemDelegate, QVBoxLayout,
    QWidget,
)

from ...i18n import tr
from ..theme import (
    AUF_MARKER, BORDER_CONTROL, FS_KLEIN, FS_TEXT, MARKER, MUTED, RADIUS_KLEIN, RADIUS_MITTEL,
    SCHWEBEND, TEXT,
)
from .satz import satzschrift
from .suchquelle import Gruppe, Treffer

ZEILE, TITEL = 32, 28
RAND = 6
_LUFT = 10


class _Modell(QAbstractListModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.zeilen: list[str | Treffer] = []        # str = Überschrift
        self._gruppe: list[str] = []

    def setze(self, gruppen: list[Gruppe]) -> None:
        self.beginResetModel()
        self.zeilen, self._gruppe = [], []
        for g in gruppen:
            self.zeilen += [g.titel, *g.treffer]
            self._gruppe += [g.titel] * (len(g.treffer) + 1)
        self.endResetModel()

    def rowCount(self, _parent=QModelIndex()) -> int:
        return len(self.zeilen)

    def flags(self, index):
        if index.isValid() and isinstance(self.zeilen[index.row()], str):
            return Qt.NoItemFlags
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemNeverHasChildren

    def data(self, index, rolle=Qt.DisplayRole):
        if not index.isValid():
            return None
        zeile = self.zeilen[index.row()]
        if rolle == Qt.DisplayRole:
            return zeile if isinstance(zeile, str) else zeile.titel
        if rolle == Qt.AccessibleTextRole and not isinstance(zeile, str):
            return self.vorgelesen(index.row())
        return None

    def vorgelesen(self, reihe: int) -> str:
        t = self.zeilen[reihe]
        return ", ".join(x for x in (self._gruppe[reihe], t.titel, t.neben) if x)


class _Zeilenbild(QStyledItemDelegate):
    """Der Treffer links, klein am Rand wo oder wann. Die Fundstelle steht halbfett."""

    def __init__(self, schrift, parent):
        super().__init__(parent)
        self._schrift = schrift
        self.suchtext = ""

    def sizeHint(self, _option, index) -> QSize:
        return QSize(100, ZEILE if index.flags() & Qt.ItemIsEnabled else TITEL)

    def paint(self, p, option, index) -> None:
        zeile = index.model().zeilen[index.row()]
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        feld = QRectF(option.rect).adjusted(_LUFT, 0, -_LUFT, 0)
        if isinstance(zeile, str):
            p.setFont(satzschrift(self._schrift, fett=True, pt=FS_KLEIN))
            p.setPen(QColor(TEXT))
            p.drawText(feld.adjusted(0, 4, 0, 0), Qt.AlignVCenter, zeile)
            p.restore()
            return
        gewaehlt = bool(option.state & QStyle.State_Selected)
        if gewaehlt:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(MARKER))
            p.drawRoundedRect(QRectF(option.rect), RADIUS_KLEIN, RADIUS_KLEIN)
        klein = satzschrift(self._schrift, pt=FS_KLEIN)
        fm = QFontMetricsF(klein)
        neben = fm.elidedText(zeile.neben, Qt.ElideRight, feld.width() * 0.45)
        breite = fm.horizontalAdvance(neben)
        p.setFont(klein)
        p.setPen(QColor(AUF_MARKER if gewaehlt else MUTED))
        p.drawText(feld, Qt.AlignVCenter | Qt.AlignRight, neben)
        p.setPen(QColor(AUF_MARKER if gewaehlt else TEXT))
        self._male_titel(p, zeile.titel, feld.adjusted(0, 0, -(breite + 16 if neben else 0), 0),
                         zeile.art not in ("alle", "weitere"))
        p.restore()

    def _male_titel(self, p, text: str, feld: QRectF, mit_fund: bool) -> None:
        duenn, fett = satzschrift(self._schrift, pt=FS_TEXT), satzschrift(
            self._schrift, fett=True, pt=FS_TEXT)
        fm = QFontMetricsF(duenn)
        x, linie = feld.x(), feld.y() + (feld.height() - fm.height()) / 2 + fm.ascent()
        for stueck, hervor in self._stuecke(text, mit_fund):
            schrift = fett if hervor else duenn
            fm = QFontMetricsF(schrift)
            platz = feld.right() - x
            gekuerzt = fm.elidedText(stueck, Qt.ElideRight, platz)
            p.setFont(schrift)
            p.drawText(QPointF(x, linie), gekuerzt)
            x += fm.horizontalAdvance(gekuerzt)
            if gekuerzt != stueck:
                break

    def _stuecke(self, text: str, mit_fund: bool) -> list[tuple[str, bool]]:
        text = text.replace("\n", " ")
        i = text.casefold().find(self.suchtext.casefold()) if mit_fund and self.suchtext else -1
        # „ß“ wird beim Vergleichen zu „ss“ und verschöbe die Stelle; dann lieber ohne.
        if i < 0 or len(text.casefold()) != len(text):
            return [(text, False)]
        j = i + len(self.suchtext)
        return [(t, f) for t, f in ((text[:i], False), (text[i:j], True), (text[j:], False)) if t]


class _Liste(QListView):
    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        index = self.indexAt(event.position().toPoint())
        if index.isValid() and index.flags() & Qt.ItemIsEnabled:
            self.setCurrentIndex(index)


class Suchliste(QFrame):
    geoeffnet = Signal(object)           # Treffer
    gewaehlt = Signal(str)               # vorgelesen, wenn eine andere Zeile gewählt ist

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("suchliste")
        self.setHidden(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(RAND, RAND, RAND, RAND)
        lay.setSpacing(0)
        self.liste = _Liste(self)
        self.modell = _Modell(self)
        self.bild = _Zeilenbild(self.font(), self)
        self.liste.setModel(self.modell)
        self.liste.setItemDelegate(self.bild)
        self.liste.setFrameShape(QFrame.NoFrame)
        self.liste.setFocusPolicy(Qt.NoFocus)
        self.liste.setMouseTracking(True)
        self.liste.setSelectionMode(QAbstractItemView.SingleSelection)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.liste.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.liste.setAccessibleName(tr("Suchergebnis"))
        self.liste.setStyleSheet("QListView { background: transparent; border: none; }")
        self.liste.viewport().setAutoFillBackground(False)
        self.liste.clicked.connect(self._geklickt)
        self.liste.selectionModel().currentChanged.connect(self._gewechselt)
        self.hinweis = QLabel()
        self.hinweis.setTextFormat(Qt.PlainText)
        self.hinweis.setWordWrap(True)
        self.hinweis.setStyleSheet(
            f"color: {MUTED}; font-size: {FS_TEXT}pt; padding: 7px {_LUFT}px;")
        lay.addWidget(self.liste)
        lay.addWidget(self.hinweis)

    # -- Zeigen ------------------------------------------------------------------------------

    def zeige(self, gruppen: list[Gruppe], hinweis: str = "", suchtext: str = "",
              bleib: Treffer | None = None) -> None:
        """`bleib` bleibt gewählt, wenn er noch dabei ist; sonst der erste Treffer."""
        self.bild.suchtext = suchtext
        self.modell.setze(gruppen)
        self.liste.setHidden(not gruppen)
        self.hinweis.setText(hinweis)
        self.hinweis.setHidden(not hinweis)
        reihe = self.modell.zeilen.index(bleib) if bleib in self.modell.zeilen else 1
        if gruppen:
            self.liste.scrollToTop()
            self.waehle(reihe)

    def waehle(self, reihe: int) -> None:
        self.liste.setCurrentIndex(self.modell.index(reihe))

    def aktuell(self) -> Treffer | None:
        i = self.liste.currentIndex()
        return self.modell.zeilen[i.row()] if i.isValid() else None

    def bewege(self, schritt: int) -> None:
        """Zum nächsten Treffer; Überschriften werden übersprungen, am Ende ist Schluss."""
        treffer = [i for i, z in enumerate(self.modell.zeilen) if not isinstance(z, str)]
        if not treffer:
            return
        i = self.liste.currentIndex().row()
        stelle = treffer.index(i) if i in treffer else -1
        stelle = max(0, min(stelle + schritt, len(treffer) - 1))
        self.waehle(treffer[stelle])
        if stelle == 0:
            self.liste.scrollToTop()     # sonst bliebe die erste Überschrift verdeckt

    def _gewechselt(self, neu, _alt) -> None:
        if neu.isValid():
            self.gewaehlt.emit(self.modell.vorgelesen(neu.row()))

    def _geklickt(self, index) -> None:
        if index.flags() & Qt.ItemIsEnabled:
            self.geoeffnet.emit(self.modell.zeilen[index.row()])

    def hoehe(self, breite: int) -> int:
        hoehe = 2 * RAND
        if not self.liste.isHidden():
            hoehe += sum(TITEL if isinstance(z, str) else ZEILE for z in self.modell.zeilen)
        if not self.hinweis.isHidden():
            self.hinweis.ensurePolished()
            hoehe += self.hinweis.heightForWidth(breite - 2 * RAND)
        return hoehe

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(BORDER_CONTROL), 1))
        p.setBrush(QColor(SCHWEBEND))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                          RADIUS_MITTEL, RADIUS_MITTEL)
        p.end()
