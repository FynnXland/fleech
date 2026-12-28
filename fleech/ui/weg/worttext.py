"""Ein Diktat als Text, in dem man jedes Wort anklicken und verbessern kann.

Aus dem Wort wird keine Schaltfläche: Der Text bleibt Text, lässt sich mit der Maus
markieren und vom Bildschirmleser lesen (`QTextEdit` im Lesemodus). Ein Klick ohne
Markieren meldet das Wort. Mit der Tastatur wandern die Pfeile von Wort zu Wort, Enter
meldet es.

Diktiertes bleibt immer reiner Text: Ein gesprochenes „<b>“ ist ein „<b>“.
"""

from __future__ import annotations

import re
from math import ceil
from typing import NamedTuple

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QColor, QKeySequence, QTextBlockFormat,
    QTextCharFormat, QTextCursor, QTextOption,
)
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit

from ...i18n import tr
from ..theme import AUF_MARKER, CARD, MARKER, MUTED, TEXT
from .satz import satzschrift

LEERZEILE = 10       # Abstand zwischen zwei Absätzen
_WORT = re.compile(r"\S+")
# Was am Rand eines Worts zum Satz gehört und nicht zum Wort. „C++“ und „C#“ bleiben ganz.
_RAND = ".,;:!?…\"'„“”‚‘’»«()[]{}<>–—-•*`"


class Stelle(NamedTuple):
    von: int         # Zeichen im Text, der Kern ohne Satzzeichen
    bis: int
    kern: str


def stellen(text: str) -> list[Stelle]:
    """Die Wörter eines Texts. Ein Zeichen für sich („–“, „•“) hat einen leeren Kern
    und zählt mit, damit die Nummern zu `str.split()` passen."""
    gefunden = []
    for m in _WORT.finditer(text):
        wort = m.group()
        links = len(wort) - len(wort.lstrip(_RAND))
        kern = wort.strip(_RAND)
        gefunden.append(Stelle(m.start() + links, m.start() + links + len(kern), kern))
    return gefunden


def ersetze_stelle(text: str, nummer: int, neu: str) -> str:
    """Das eine Wort austauschen, Satzzeichen und Umbrüche bleiben stehen."""
    s = stellen(text)[nummer]
    return text[:s.von] + neu + text[s.bis:]


def _qt_stelle(text: str, i: int) -> int:
    """Qt zählt in UTF-16: Ein Emoji sind dort zwei Zeichen."""
    return i if text.isascii() else len(text[:i].encode("utf-16-le")) // 2


class Worttext(QTextEdit):
    wort_gewaehlt = Signal(int, str)      # Nummer, Wort ohne Satzzeichen
    kopieren = Signal(str)                # markierter Text, "" = nichts markiert
    verlassen = Signal()                  # Esc

    def __init__(self, name: str, pt: float, zeile: int, verbesserbar: bool = True,
                 parent=None):
        super().__init__(parent)
        self._zeile, self._verbesserbar = zeile, verbesserbar
        self._text, self._stellen = "", []
        self._marken: frozenset[int] = frozenset()
        self._weg: frozenset[int] = frozenset()
        self._gewaehlt = self._zeiger = self._ueber = -1
        self._druck: QPointF | None = None
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setLineWrapMode(QTextEdit.FixedPixelWidth)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setContextMenuPolicy(Qt.NoContextMenu)      # das Menü kommt vom Eintrag
        self.setTabChangesFocus(True)
        self.setStyleSheet(
            f"QTextEdit {{ background: transparent; border: none; padding: 0; color: {TEXT};"
            f"  selection-background-color: {TEXT}; selection-color: {CARD}; }}")
        self.document().setDocumentMargin(0)
        self.viewport().setAutoFillBackground(False)
        self.viewport().setMouseTracking(True)
        regel = QSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)
        self.setze_schrift(pt, zeile)
        self.setAccessibleName(name)
        if verbesserbar:
            self.setAccessibleDescription(
                tr("Pfeiltasten wählen ein Wort, Enter verbessert es."))

    # -- Inhalt ------------------------------------------------------------------------

    def text(self) -> str:
        return self._text

    def setze_schrift(self, pt: float, zeile: int) -> None:
        schrift = satzschrift(self.font(), pt=pt)
        if schrift.pointSizeF() == self.document().defaultFont().pointSizeF() \
                and zeile == self._zeile:
            return
        self._zeile = zeile
        self.setFont(schrift)
        self.document().setDefaultFont(schrift)
        self._formatiere()

    def setze(self, text: str, marken=(), gestrichen=()) -> None:
        """`marken`: von Fleech geänderte Wörter, `gestrichen`: weggefallene (Nummern)."""
        text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        neu = text != self._text
        if neu:
            self._text, self._stellen = text, stellen(text)
            self._gewaehlt = self._zeiger = self._ueber = -1
            self.setPlainText(text)
        if neu or frozenset(gestrichen) != self._weg:
            self._weg = frozenset(gestrichen)
            self._formatiere()
        self._marken = frozenset(marken)
        self._male_marken()

    def marken(self) -> frozenset[int]:
        return self._marken

    def setze_gewaehlt(self, nummer: int) -> None:
        """Das Wort, das gerade verbessert wird (-1 = keins)."""
        self._gewaehlt = nummer
        self._male_marken()

    def _formatiere(self) -> None:
        block = self.document().begin()
        cursor = QTextCursor(self.document())
        while block.isValid():
            f = QTextBlockFormat()
            hoehe = self._zeile if block.text().strip() else LEERZEILE
            f.setLineHeight(hoehe, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
            cursor.setPosition(block.position())
            cursor.setBlockFormat(f)
            block = block.next()
        cursor.select(QTextCursor.Document)
        cursor.setCharFormat(QTextCharFormat())
        for n in self._weg:
            f = QTextCharFormat()
            f.setFontStrikeOut(True)
            f.setForeground(QColor(MUTED))
            self._cursor(n).setCharFormat(f)
        self.updateGeometry()

    def _cursor(self, nummer: int) -> QTextCursor:
        s = self._stellen[nummer]
        c = QTextCursor(self.document())
        c.setPosition(_qt_stelle(self._text, s.von))
        c.setPosition(_qt_stelle(self._text, s.bis), QTextCursor.KeepAnchor)
        return c

    def _male_marken(self) -> None:
        def extra(nummer, flaeche=None, schrift=None):
            e = QTextEdit.ExtraSelection()
            e.cursor = self._cursor(nummer)
            if flaeche:
                e.format.setBackground(QColor(flaeche))
                e.format.setForeground(QColor(schrift))
            else:
                e.format.setFontUnderline(True)
                e.format.setUnderlineColor(QColor(TEXT))
            return e

        gueltig = range(len(self._stellen))
        alle = [extra(n, MARKER, AUF_MARKER) for n in sorted(self._marken) if n in gueltig]
        zeiger = self._zeiger if self.hasFocus() else -1
        alle += [extra(n) for n in {zeiger, self._ueber} if n in gueltig]
        if self._gewaehlt in gueltig:
            alle.append(extra(self._gewaehlt, TEXT, CARD))
        self.setExtraSelections(alle)

    # -- Maße --------------------------------------------------------------------------

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        # Feste Breite statt „so breit wie das Fenster“: Sonst bricht das Feld beim Messen
        # sofort wieder auf seine alte Breite um, und die Höhe stimmt nicht.
        if self.lineWrapColumnOrWidth() != breite:
            self.setLineWrapColumnOrWidth(breite)
        return ceil(self.document().size().height())

    def sizeHint(self) -> QSize:
        return QSize(200, self.heightForWidth(max(80, self.width())))

    def minimumSizeHint(self) -> QSize:
        return QSize(80, self._zeile)

    # -- Maus --------------------------------------------------------------------------

    def _wort_an(self, punkt: QPointF) -> int:
        """Nummer des Worts genau unter `punkt`, sonst -1."""
        ort = self.document().documentLayout().hitTest(punkt, Qt.ExactHit)
        if ort < 0:
            return -1
        for n, s in enumerate(self._stellen):
            if s.kern and _qt_stelle(self._text, s.von) <= ort < _qt_stelle(self._text, s.bis):
                return n
        return -1

    def _setze_ueber(self, nummer: int) -> None:
        if nummer != self._ueber:
            self._ueber = nummer
            self._male_marken()

    def mousePressEvent(self, event) -> None:
        self._druck = event.position() if event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        if self._verbesserbar and not event.buttons():
            self._setze_ueber(self._wort_an(event.position()))

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        druck, self._druck = self._druck, None
        if druck is None or not self._verbesserbar or self.textCursor().hasSelection():
            return
        nummer = self._wort_an(event.position())
        if nummer >= 0 and nummer == self._wort_an(druck):
            self._melde(nummer)

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Leave:
            self._setze_ueber(-1)
        return super().viewportEvent(event)

    def wheelEvent(self, event) -> None:
        event.ignore()               # gerollt wird die Liste, nicht der Text

    # -- Tastatur ----------------------------------------------------------------------

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if self._verbesserbar and self._zeiger < 0:
            self._zeiger = self._naechstes(-1, 1)
        self._male_marken()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._male_marken()

    def _naechstes(self, ab: int, schritt: int) -> int:
        n = ab + schritt
        while 0 <= n < len(self._stellen):
            if self._stellen[n].kern:
                return n
            n += schritt
        return ab

    def _wortmitte(self, nummer: int) -> QPointF:
        c = self._cursor(nummer)
        ende = self.cursorRect(c).center()
        c.setPosition(c.anchor())
        return QPointF(self.cursorRect(c).center() + ende) / 2

    def _zeile_weiter(self, richtung: int) -> int:
        """Das Wort in der Zeile darüber oder darunter, das am nächsten liegt."""
        hier, halb = self._wortmitte(self._zeiger), self._zeile / 2
        for schritt in range(1, 10):         # Leerzeilen sind niedriger, darum halbe Zeilen
            y = hier.y() + richtung * schritt * halb
            if not 0 <= y < self.document().size().height():
                break
            ort = self.document().documentLayout().hitTest(QPointF(hier.x(), y), Qt.FuzzyHit)
            if not self.document().findBlock(ort).text().strip():
                continue                     # Leerzeile
            davor = [n for n, s in enumerate(self._stellen)
                     if s.kern and _qt_stelle(self._text, s.von) <= ort]
            n = davor[-1] if davor else -1
            # Auf einem „•“ gehört das Wort davor zur falschen Zeile.
            for kandidat in (n, self._naechstes(n, 1)):
                if kandidat < 0:
                    continue
                dort = self._wortmitte(kandidat).y()
                if abs(dort - y) <= halb and (dort - hier.y()) * richtung > halb:
                    return kandidat
        return self._zeiger

    def _setze_zeiger(self, nummer: int) -> None:
        if nummer == self._zeiger or nummer < 0:
            return
        self._zeiger = nummer
        self._male_marken()
        if QAccessible.isActive():
            QAccessible.updateAccessibility(
                QAccessibleAnnouncementEvent(self, self._stellen[nummer].kern))

    def zeiger(self) -> int:
        return self._zeiger

    def _melde(self, nummer: int) -> None:
        self._zeiger = nummer
        self.wort_gewaehlt.emit(nummer, self._stellen[nummer].kern)

    def keyPressEvent(self, event) -> None:
        taste, frei = event.key(), not (event.modifiers() & ~Qt.KeypadModifier)
        if event.matches(QKeySequence.Copy):
            self.kopieren.emit(self.textCursor().selection().toPlainText())
        elif event.matches(QKeySequence.SelectAll):
            self.selectAll()
        elif taste == Qt.Key_Escape:
            if self.textCursor().hasSelection():
                self._hebe_markierung_auf()
            else:
                self.verlassen.emit()
        elif self._verbesserbar and self._zeiger >= 0 and frei and self._bewege(taste):
            pass
        elif event.modifiers() & Qt.ShiftModifier and taste in (
                Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End):
            super().keyPressEvent(event)      # markieren
            return
        else:
            event.ignore()                    # Entf, Strg+Z …: das macht der Eintrag
            return
        event.accept()

    def _bewege(self, taste: int) -> bool:
        ziel = {Qt.Key_Left: lambda: self._naechstes(self._zeiger, -1),
                Qt.Key_Right: lambda: self._naechstes(self._zeiger, 1),
                Qt.Key_Up: lambda: self._zeile_weiter(-1),
                Qt.Key_Down: lambda: self._zeile_weiter(1),
                Qt.Key_Home: lambda: self._naechstes(-1, 1),
                Qt.Key_End: lambda: self._naechstes(len(self._stellen), -1)}.get(taste)
        if ziel is not None:
            self._hebe_markierung_auf()
            self._setze_zeiger(ziel())
        elif taste in (Qt.Key_Return, Qt.Key_Enter):
            self._melde(self._zeiger)
        else:
            return False
        return True

    def _hebe_markierung_auf(self) -> None:
        c = self.textCursor()
        c.clearSelection()
        self.setTextCursor(c)
