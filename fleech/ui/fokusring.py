"""Sichtbarer Tastaturfokus fuer die ganze App — nur, wenn man mit der Tastatur
unterwegs ist.

Bis 6.6.2 sah ein per Tab fokussierter Knopf genauso aus wie jeder andere; auch
Checkboxen und Navigation zeigten nichts (gemessen: offscreen gegrabbt, Pixel
gleich). Die Stylesheets schalten Qts eigenen Fokusrahmen ab, und Qts QSS-`outline`
zeichnet ihn eng um den Text statt um den Knopf — er verdeckte die Beschriftung.

Darum ein eigener Ring: ein durchklickbares Kind-Widget im Fenster des fokussierten
Elements, das einen 2-px-Rahmen in FOCUS_RING um dessen sichtbaren Teil malt. Er
erscheint nur, wenn der Fokus per Tastatur kam — Qt merkt sich das am Fenster
(`WA_KeyboardFocusChange`, gesetzt durch Tab/Umschalt+Tab/Kuerzel) —, und nie bei
einem Mausklick (`mouseButtons()` ist dann gedrueckt). Das entspricht
`:focus-visible` im Web: Mausnutzer sehen nie einen Ring, Tastaturnutzer immer.

Unabhaengig von den vielen Widget-Stylesheets: Die Pille, Popups und Tooltips
nehmen nie Fokus bzw. werden ausgelassen. Ein Widget kann sich mit der Property
`ohneFokusring = True` abmelden.

Sicherheit (CLAUDE.md, Access-Violation-Klasse): `focusChanged` kann Widgets
liefern, die gerade sterben. Jeder Zugriff prueft vorher `shiboken6.isValid`, der
Ring haelt keine Referenz auf ein Widget, das er nicht ueberwacht, und alle
Ereignisfilter werden beim Wechsel wieder abgemeldet.
"""

from __future__ import annotations

import logging
from functools import partial

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .theme import FOCUS_RING

log = logging.getLogger(__name__)

ABSTAND = 3          # Ring liegt so weit ausserhalb des Elements
BREITE = 2           # Strichstaerke
RADIUS = 10          # passt zu den 8-px-Ecken der Bedienelemente plus Abstand

_BEOBACHTET = (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide,
               QEvent.ParentChange, QEvent.LayoutRequest)


def _gueltig(obj) -> bool:
    if obj is None:
        return False
    try:
        import shiboken6

        return shiboken6.isValid(obj)
    except Exception:
        return False


def _lasse_los(widgets: list) -> None:
    widgets.clear()


class _Ring(QWidget):
    """Nur der Rahmen — Mausereignisse gehen durch ihn hindurch."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("fokusring")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(FOCUS_RING), BREITE))
        p.setBrush(Qt.NoBrush)
        halb = BREITE / 2
        rect = QRectF(self.rect()).adjusted(halb, halb, -halb, -halb)
        radius = min(RADIUS, rect.height() / 2, rect.width() / 2)
        p.drawRoundedRect(rect, radius, radius)
        p.end()


def _per_tastatur(widget: QWidget) -> bool:
    if QGuiApplication.mouseButtons() != Qt.NoButton:
        return False
    fenster = widget.window()
    return bool(fenster is not None and fenster.testAttribute(Qt.WA_KeyboardFocusChange))


def _ausgelassen(widget: QWidget) -> bool:
    if widget.property("ohneFokusring"):
        return True
    fenster = widget.window()
    if fenster is None:
        return True
    art = fenster.windowType()
    return art in (Qt.Popup, Qt.ToolTip) or widget is fenster


class FokusRing(QObject):
    """Haengt an der QApplication und lebt so lange wie sie (Qt-Elternteil)."""

    def __init__(self, app):
        super().__init__(app)
        self._ziel: QWidget | None = None
        self._beobachtet: list[QWidget] = []
        self._ring: _Ring | None = None
        self._geplant = False
        app.focusChanged.connect(self._fokus_gewechselt)

    # -- Fokuswechsel ------------------------------------------------------------

    def _fokus_gewechselt(self, _alt, neu) -> None:
        try:
            self._loesen()
            if not _gueltig(neu) or _ausgelassen(neu) or not _per_tastatur(neu):
                return
            self._ziel = neu
            kette = []
            w = neu
            while _gueltig(w):
                kette.append(w)
                if w.isWindow():
                    break
                w = w.parentWidget()
            for w in kette:
                w.installEventFilter(self)
            self._beobachtet = kette
            self._platzieren()
        except Exception:
            # Reine Anzeige — darf nie die Bedienung stoeren.
            log.debug("Fokusring: Wechsel nicht darstellbar.", exc_info=True)

    def _loesen(self) -> None:
        for w in self._beobachtet:
            if _gueltig(w):
                w.removeEventFilter(self)
        # Erst nach diesem Ereignis loslassen: Ist der Ring der Letzte, der ein Fenster
        # haelt, loescht das Loslassen es sofort, und Qt greift nach `focusChanged` noch
        # auf das alte Fokus-Widget zu (Heap beschaedigt, Absturz an anderer Stelle).
        if self._beobachtet:
            QTimer.singleShot(0, partial(_lasse_los, self._beobachtet))
        self._beobachtet = []
        self._ziel = None
        if _gueltig(self._ring):
            self._ring.hide()

    # -- Lage nachfuehren --------------------------------------------------------

    def eventFilter(self, obj, event) -> bool:
        if event.type() in _BEOBACHTET and not self._geplant:
            self._geplant = True
            QTimer.singleShot(0, self._platzieren)
        return False

    def _platzieren(self) -> None:
        self._geplant = False
        ziel = self._ziel
        try:
            if not _gueltig(ziel) or not ziel.isVisible() or not ziel.hasFocus():
                if _gueltig(self._ring):
                    self._ring.hide()
                return
            fenster = ziel.window()
            if not _gueltig(self._ring):
                self._ring = _Ring(fenster)
            elif self._ring.parentWidget() is not fenster:
                self._ring.setParent(fenster)
            sichtbar = ziel.visibleRegion().boundingRect()
            if sichtbar.isEmpty():
                self._ring.hide()
                return
            oben_links = ziel.mapTo(fenster, sichtbar.topLeft())
            rahmen = QRect(oben_links, sichtbar.size()).adjusted(
                -ABSTAND, -ABSTAND, ABSTAND, ABSTAND)
            self._ring.setGeometry(rahmen)
            self._ring.raise_()
            self._ring.show()
            self._ring.update()
        except Exception:
            log.debug("Fokusring: Lage nicht bestimmbar.", exc_info=True)

    # -- Fuer Tests ----------------------------------------------------------------

    def sichtbar(self) -> bool:
        return _gueltig(self._ring) and not self._ring.isHidden()

    def ring(self) -> QWidget | None:
        return self._ring if _gueltig(self._ring) else None


def installiere(app) -> FokusRing:
    """Einmal je QApplication; ein zweiter Aufruf gibt den vorhandenen Ring zurueck."""
    vorhanden = getattr(app, "_fleech_fokusring", None)
    if _gueltig(vorhanden):
        return vorhanden
    ring = FokusRing(app)
    app._fleech_fokusring = ring
    return ring
