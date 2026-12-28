"""Die Zeilen einer Wörterliste: eine `QListView` in voller Höhe, ohne eigenes Rollen.

Gezeichnet wird nur, was zu sehen ist; Hunderte Einträge kosten deshalb nichts. Eine Zeile
lässt sich anklicken (oder Enter) und öffnet sich an Ort und Stelle, das × rechts (oder
Entf) entfernt sie.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QListView, QScrollArea, QStyledItemDelegate, QToolTip, QWidget,
)

from ...i18n import tr
from ..theme import (
    AUF_MARKER, FS_KLEIN, FS_WORT, MARKER, MUTED, NAV_ACTIVE_BG, ROW_HOVER, TEXT, TRACK,
)
from .listenquelle import Zeile
from .satz import satzschrift

HOEHE = 36
WEG = 34             # Trefferfläche des ×
ZURUECK = -2         # Stelle der Zeile „… entfernt. Rückgängig“; sie steht für das Entfernte
LUFT = 8             # vor dem Text, wie im leisen Knopf darunter


class Zeilenmodell(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.zeilen: list[tuple[int, Zeile]] = []       # (Stelle in der Quelle, Zeile)
        self.offen = -1                                 # Stelle des geöffneten Eintrags
        self.ersatz = "{links} {rechts}"

    def setze(self, zeilen: list[tuple[int, Zeile]]) -> None:
        self.beginResetModel()
        self.zeilen = zeilen
        self.endResetModel()

    def rowCount(self, eltern=QModelIndex()) -> int:
        return 0 if eltern.isValid() else len(self.zeilen)

    def data(self, index, rolle=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.zeilen):
            return None
        stelle, zeile = self.zeilen[index.row()]
        if rolle in (Qt.DisplayRole, Qt.AccessibleTextRole):
            if stelle == ZURUECK:
                return zeile.rechts + " " + tr("Enter macht das rückgängig.")
            text = (tr(self.ersatz, links=zeile.links, rechts=zeile.rechts) if zeile.links
                    else zeile.rechts)
            return f"{text}, {zeile.neben}" if zeile.neben else text
        return None


class _Bild(QStyledItemDelegate):
    def __init__(self, liste):
        super().__init__(liste)
        self._schrift = liste.font()

    def sizeHint(self, _option, index) -> QSize:
        return QSize(80, self.parent().zeilenhoehe(index.row()))

    def paint(self, p: QPainter, option, index) -> None:
        liste, r = self.parent(), option.rect
        stelle, zeile = liste.modell.zeilen[index.row()]
        if stelle == liste.modell.offen:
            return                                      # hier liegt das Formular
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        aktiv = liste.hasFocus() and index.row() == liste.currentIndex().row()
        ueber = index.row() == liste.ueber
        if aktiv or ueber:
            p.fillRect(r, QColor(MARKER if aktiv else ROW_HOVER))
        laut, leise = (AUF_MARKER, AUF_MARKER) if aktiv else (TEXT, MUTED)
        if stelle == ZURUECK:
            if not aktiv:
                p.fillRect(r, QColor(NAV_ACTIVE_BG))
            self._zurueck(p, r, zeile.rechts, laut, ueber)
            p.restore()
            return
        p.setPen(QPen(QColor(TRACK), 1))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        x, rechts = r.x() + LUFT, r.right() - WEG - 6
        klein = satzschrift(self._schrift, pt=FS_KLEIN)
        if zeile.neben and r.width() > 380:
            b = QFontMetrics(klein).horizontalAdvance(zeile.neben)
            p.setFont(klein)
            p.setPen(QColor(leise))
            p.drawText(QRect(rechts - b - 2, r.y(), b + 2, r.height()), Qt.AlignVCenter, zeile.neben)
            rechts -= b + 14
        normal = satzschrift(self._schrift, pt=FS_WORT)
        fm = QFontMetrics(normal)
        if zeile.links:
            gestrichen = QFont(normal)
            gestrichen.setStrikeOut(liste.gestrichen)
            breite = min(fm.horizontalAdvance(zeile.links) + 1, (rechts - x) // 2 - 12)
            self._text(p, QRect(x, r.y(), breite, r.height()), zeile.links, gestrichen, leise)
            x += breite + 10
            self._pfeil(p, x, r.center().y(), leise)
            x += 24
        self._text(p, QRect(x, r.y(), max(0, rechts - x), r.height()),
                   zeile.rechts.replace("\n", " ⏎ "), normal, leise if zeile.stumm else laut)
        if aktiv or ueber:
            self._kreuz(p, liste.kreuz(r), laut if liste.ueber_kreuz or aktiv else leise)
        else:
            self._kreuz(p, liste.kreuz(r), MUTED)
        p.restore()

    def _zurueck(self, p, r: QRect, text: str, farbe: str, ueber: bool) -> None:
        """„‚X‘ entfernt. Rückgängig“ links: Rechts, wo eben noch das × war, liegt nichts,
        sonst nähme ein Doppelklick das Entfernen gleich zurück."""
        normal, tat = satzschrift(self._schrift, pt=FS_WORT), tr("Rückgängig")
        fett = QFont(normal)
        fett.setWeight(QFont.DemiBold)
        fett.setUnderline(ueber)
        b = QFontMetrics(fett).horizontalAdvance(tat) + 2
        platz = r.width() - LUFT - WEG - b - 14
        breite = min(QFontMetrics(normal).horizontalAdvance(text) + 2, platz)
        self._text(p, QRect(r.x() + LUFT, r.y(), breite, r.height()), text, normal, farbe)
        self._text(p, QRect(r.x() + LUFT + breite + 14, r.y(), b, r.height()), tat, fett, farbe)

    @staticmethod
    def _text(p, r: QRect, text: str, schrift, farbe: str) -> None:
        p.setFont(schrift)
        p.setPen(QColor(farbe))
        p.drawText(r, Qt.AlignVCenter | Qt.TextSingleLine,
                   QFontMetrics(schrift).elidedText(text, Qt.ElideRight, r.width()))

    @staticmethod
    def _pfeil(p, x: int, y: int, farbe: str) -> None:
        p.setPen(QPen(QColor(farbe), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(x, y, x + 13, y)
        p.drawLine(x + 9, y - 4, x + 13, y)
        p.drawLine(x + 9, y + 4, x + 13, y)

    @staticmethod
    def _kreuz(p, r: QRect, farbe: str) -> None:
        m = QRectF(r).center()
        p.setPen(QPen(QColor(farbe), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(m.x() - 4, m.y() - 4, m.x() + 4, m.y() + 4)
        p.drawLine(m.x() - 4, m.y() + 4, m.x() + 4, m.y() - 4)


class Zeilenliste(QListView):
    oeffnen = Signal(int)            # Stelle in der Quelle
    entfernen = Signal(int)
    zurueck = Signal()

    def __init__(self, name: str, gestrichen: bool, parent=None):
        super().__init__(parent)
        self.setFont(satzschrift(self.font(), pt=FS_WORT))
        self.gestrichen = gestrichen
        self.ueber, self.ueber_kreuz = -1, False
        self.aenderbar = True
        self.mit_taste = False                           # zuletzt mit der Tastatur bedient
        self._formular: QWidget | None = None
        self.modell = Zeilenmodell(self)
        self.setModel(self.modell)
        self.setItemDelegate(_Bild(self))
        self.setAccessibleName(name)
        self.setFrameShape(QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setProperty("ohneFokusring", True)          # die Zeile selbst leuchtet
        self.setTabKeyNavigation(False)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setStyleSheet("QListView { background: transparent; border: none; outline: none; }")

    # -- Inhalt und Höhe -------------------------------------------------------------------

    def setze(self, zeilen: list[tuple[int, Zeile]]) -> None:
        """Neue Zeilen; ein offenes Formular ist danach weg."""
        reihe = self.currentIndex().row()
        self._formular, self.modell.offen, self.ueber = None, -1, -1
        self.modell.setze(zeilen)
        if zeilen and reihe >= 0:
            self.setCurrentIndex(self.modell.index(min(reihe, len(zeilen) - 1)))
        self._passe_hoehe_an()

    def zeige_formular(self, stelle: int, formular: QWidget) -> None:
        reihe = next(i for i, (s, _) in enumerate(self.modell.zeilen) if s == stelle)
        self._formular, self.modell.offen = formular, stelle
        self.setIndexWidget(self.modell.index(reihe), formular)
        self._passe_hoehe_an()

    def zeilenhoehe(self, reihe: int) -> int:
        if self._formular is not None and self.modell.zeilen[reihe][0] == self.modell.offen:
            b = max(120, self.viewport().width())
            return max(HOEHE, self._formular.layout().heightForWidth(b)
                       if self._formular.layout().hasHeightForWidth()
                       else self._formular.sizeHint().height())
        return HOEHE

    def _passe_hoehe_an(self) -> None:
        n = len(self.modell.zeilen)
        hoehe = n * HOEHE
        if self._formular is not None:
            reihe = next(i for i, (s, _) in enumerate(self.modell.zeilen)
                         if s == self.modell.offen)
            hoehe += self.zeilenhoehe(reihe) - HOEHE
        self.setUniformItemSizes(self._formular is None)
        self.setFixedHeight(hoehe)
        self.scheduleDelayedItemsLayout()

    def formular_geaendert(self) -> None:
        self._passe_hoehe_an()

    def doItemsLayout(self) -> None:
        super().doItemsLayout()
        # Erst jetzt hat das Formular seine Breite und damit seine wahre Höhe.
        if self._formular is not None:
            hoehe = sum(self.zeilenhoehe(i) for i in range(len(self.modell.zeilen)))
            if hoehe != self.height():
                self.setFixedHeight(hoehe)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._formular is not None and event.size().width() != event.oldSize().width():
            self._passe_hoehe_an()

    # -- Maus ----------------------------------------------------------------------------------

    def kreuz(self, r: QRect) -> QRect:
        return QRect(r.right() - WEG + 1, r.y() + (r.height() - WEG) // 2, WEG, WEG)

    def _treffer(self, punkt) -> tuple[int, bool]:
        index = self.indexAt(punkt)
        if not index.isValid():
            return -1, False
        return index.row(), self.kreuz(self.visualRect(index)).contains(punkt)

    def mouseMoveEvent(self, event) -> None:
        neu = self._treffer(event.position().toPoint())
        if neu != (self.ueber, self.ueber_kreuz):
            self.ueber, self.ueber_kreuz = neu
            zurueck = neu[0] >= 0 and self.modell.zeilen[neu[0]][0] == ZURUECK
            hand = not neu[1] if zurueck else neu[1] or (self.aenderbar and neu[0] >= 0)
            self.viewport().setCursor(Qt.PointingHandCursor if hand else Qt.ArrowCursor)
            if neu[1] and not zurueck:
                QToolTip.showText(event.globalPosition().toPoint(), tr("Entfernen"), self)
            self.viewport().update()

    def leaveEvent(self, event) -> None:
        self.ueber, self.ueber_kreuz = -1, False
        self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self.mit_taste = False
        reihe, _ = self._treffer(event.position().toPoint())
        if reihe >= 0:
            self.waehle(reihe)
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        event.accept()                   # der zweite Klick soll nicht noch einmal löschen

    def mouseReleaseEvent(self, event) -> None:
        reihe, kreuz = self._treffer(event.position().toPoint())
        if event.button() != Qt.LeftButton or reihe < 0 or reihe != self.currentIndex().row():
            return
        self._melde(reihe, kreuz)

    def _melde(self, reihe: int, kreuz: bool) -> None:
        stelle = self.modell.zeilen[reihe][0]
        if stelle == ZURUECK:
            if not kreuz:
                self.zurueck.emit()
        elif kreuz:
            self.entfernen.emit(stelle)
        elif self.aenderbar:
            self.oeffnen.emit(stelle)

    # -- Tastatur --------------------------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        self.mit_taste = True
        reihe = self.currentIndex().row()
        if reihe >= 0 and event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self._melde(reihe, True)
        elif reihe >= 0 and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_F2):
            self._melde(reihe, False)
        elif event.key() in (Qt.Key_PageUp, Qt.Key_PageDown):
            # Die Liste ist so hoch wie ihr Inhalt: Eine „Seite“ wäre die ganze Liste.
            schritt = 10 if event.key() == Qt.Key_PageDown else -10
            ziel = max(0, min(self.modell.rowCount() - 1, reihe + schritt))
            self.setCurrentIndex(self.modell.index(ziel))
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if not self.currentIndex().isValid() and self.modell.zeilen:
            self.setCurrentIndex(self.modell.index(0))
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self._rolle_hin()
        self.viewport().update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.viewport().update()

    def currentChanged(self, neu, alt) -> None:
        super().currentChanged(neu, alt)
        if self.hasFocus() and self.mit_taste:
            self._rolle_hin()
        self.viewport().update()

    def waehle(self, reihe: int) -> None:
        """Eine Zeile wählen. Nur wer Tasten benutzt, bekommt sie herangerollt: Unter der
        Maus soll nichts wegspringen."""
        self.setCurrentIndex(self.modell.index(max(0, min(reihe, self.modell.rowCount() - 1))))

    def zeige_zeile(self, reihe: int) -> None:
        self.waehle(reihe)
        self._rolle_hin()

    def _rolle_hin(self) -> None:
        """Die Seite rollt, nicht die Liste: der gewählten Zeile hinterher."""
        w = self.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        if w is None:
            return
        r = self.visualRect(self.currentIndex())
        m = self.viewport().mapTo(w.widget(), r.center())
        w.ensureVisible(m.x(), m.y(), 0, r.height())

    def scrollTo(self, index, art=QAbstractItemView.EnsureVisible) -> None:
        """Nichts: Die Liste rollt nie in sich."""
