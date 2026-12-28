"""Ein Feld für Diktate, Einstellungen, Formate und Wörter (Bauplan, Schritt 7).

Strg+K und Strg+F von überall, auf der Station Text genügt Lostippen. Der Suchtext steht nur
im Feld: Er wird nicht protokolliert, nicht gespeichert und ist weg, sobald das Feld zugeht.
"""

from __future__ import annotations

import logging
from functools import partial

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QColor, QKeySequence, QPainter, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QWidget,
)

from ...i18n import tr
from ..hintergrund import Hintergrund
from ..theme import AUF_BAND, CARD, FS_KLEIN, FS_TEXT, MUTED, RADIUS_MITTEL, TEXT
from .kopfzeile import wann
from .masse import FLACH, HOCH, Stufe, stufe
from .satz import satzschrift
from .suchliste import Suchliste
from .suchquelle import Diktatfund, Verzeichnis, gruppen, suche_diktate

log = logging.getLogger(__name__)

BREITE = 560
_TIPP_PAUSE = 180        # wie im Verlauf
_LANGSAM = 250           # danach stehen die Einstellungen schon da, während er noch liest


class Suchfeld(QLineEdit):
    """`gedrueckt(taste)` meldet Pfeile, Enter und Esc; alles andere tippt."""

    gedrueckt = Signal(int)
    TASTEN = (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp, Qt.Key_Return,
              Qt.Key_Enter, Qt.Key_Escape)

    def __init__(self):
        super().__init__()
        self.setAccessibleName(tr("Diktate und Einstellungen durchsuchen"))
        self.setAccessibleDescription(tr("Pfeiltasten wählen, Enter öffnet, Esc schließt."))
        self.setMinimumWidth(130)
        self.setMaximumWidth(340)
        self.setProperty("ohneFokusring", True)      # der Rahmen wird selbst dicker
        self.setStyleSheet(
            f"QLineEdit {{ background: {CARD}; color: {TEXT}; border: 1px solid {AUF_BAND};"
            f" border-radius: {RADIUS_MITTEL}px; padding: 0 10px; font-size: {FS_TEXT}pt; }}"
            f"QLineEdit:focus {{ border-width: 2px; padding: 0 9px; }}")
        self.setze_stufe(HOCH)

    def setze_stufe(self, hoehen: Stufe) -> None:
        self.setFixedHeight(28 if hoehen is FLACH else 32)
        self._breit = hoehen is HOCH
        self.setPlaceholderText(tr("Diktate und Einstellungen suchen") if self._breit
                                else tr("Suchen"))

    def keyPressEvent(self, event) -> None:
        if event.key() in self.TASTEN and not event.modifiers() & ~Qt.KeypadModifier:
            self.gedrueckt.emit(event.key())
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        # Die Taste steht nur da, wo der Platzhalter sie nicht berührt.
        if self.text() or not self._breit or self.hasFocus():
            return
        p = QPainter(self)
        p.setFont(satzschrift(self.font(), pt=FS_KLEIN))
        p.setPen(QColor(MUTED))
        frei = self.width() - self.fontMetrics().horizontalAdvance(self.placeholderText()) - 34
        if p.fontMetrics().horizontalAdvance(tr("Strg+K")) <= frei:
            p.drawText(self.rect().adjusted(0, 0, -11, 0), Qt.AlignVCenter | Qt.AlignRight,
                       tr("Strg+K"))
        p.end()


class Suche(QObject):
    gewaehlt = Signal(object, str)       # Treffer, Suchtext

    def __init__(self, fenster: QWidget, settings, store, inhalt):
        """`inhalt()` → (Sätze, Formatköpfe) für das Verzeichnis, gelesen bei jedem Beginn."""
        super().__init__(fenster)
        self._fenster, self._settings, self._store = fenster, settings, store
        self._inhalt = inhalt
        self.feld = Suchfeld()
        self.liste = Suchliste(fenster)
        self._verzeichnis: Verzeichnis | None = None
        self._vorher: QWidget | None = None          # dorthin geht Esc zurück
        self._nummer = 0                             # der letzten Frage; ältere Antworten verfallen
        self._offen: tuple[int, str] | None = None   # wartet, bis die laufende fertig ist
        self._stand: tuple | None = None             # (Text, Diktate), wie es dasteht
        self._alle = self._enter = False
        self._bote = Hintergrund()
        self._bote.da.connect(self._diktate_da)
        self._pause = self._uhr(_TIPP_PAUSE, self._frage)
        self._langsam = self._uhr(_LANGSAM, self._zeige_ohne_diktate)
        self.feld.textChanged.connect(self._getippt)
        self.feld.gedrueckt.connect(self._taste)
        self.liste.geoeffnet.connect(self._oeffne)
        self.liste.gewaehlt.connect(self._sag_an)
        for folge in ("Ctrl+K", "Ctrl+F"):
            QShortcut(QKeySequence(folge), fenster, self.beginne).setAutoRepeat(False)
        QApplication.instance().focusChanged.connect(self._fokus_gewechselt)

    def _uhr(self, dauer: int, dann) -> QTimer:
        uhr = QTimer(self)
        uhr.setSingleShot(True)
        uhr.setInterval(dauer)
        uhr.timeout.connect(dann)
        return uhr

    # -- Auf und zu --------------------------------------------------------------------------

    def beginne(self) -> None:
        self.feld.setFocus(Qt.ShortcutFocusReason)
        self.feld.selectAll()

    def tippe(self, event) -> bool:
        """Lostippen: Die Taste kam bis zum Fenster, also wollte sie niemand sonst."""
        text = event.text()
        if (not text[:1].isalnum() or event.modifiers() & ~(Qt.ShiftModifier | Qt.KeypadModifier)
                or QApplication.activePopupWidget() is not None
                or _ist_feld(self._fenster.focusWidget())):
            return False
        self.feld.setFocus(Qt.ShortcutFocusReason)
        self.feld.setText(text)
        return True

    def _fokus_gewechselt(self, alt, neu) -> None:
        if neu is self.feld:
            if self.liste.isHidden():
                self._vorher = alt if alt is not None and alt.window() is self._fenster else None
                self._geh_auf()
        elif alt is self.feld and neu is not None and neu.window() is self._fenster:
            self.schliesse(zurueck=False)            # mit Tab weiter oder woanders hingeklickt

    def _geh_auf(self) -> None:
        self._verzeichnis = Verzeichnis(self._settings, *self._inhalt())
        QApplication.instance().installEventFilter(self)
        self._getippt(self.feld.text())

    def schliesse(self, zurueck: bool = True) -> None:
        QApplication.instance().removeEventFilter(self)
        self._nummer += 1
        self._pause.stop()
        self._langsam.stop()
        self._offen = self._stand = self._verzeichnis = None
        self._enter = False
        self.liste.setHidden(True)
        self.liste.zeige([])
        self.feld.blockSignals(True)
        self.feld.clear()
        self.feld.blockSignals(False)
        vorher, self._vorher = self._vorher, None
        if zurueck:
            if vorher is not None and shiboken6.isValid(vorher) and vorher.isVisible():
                vorher.setFocus(Qt.OtherFocusReason)
            else:
                self.feld.clearFocus()

    def eventFilter(self, objekt, ereignis) -> bool:
        art = ereignis.type()
        if art == QEvent.MouseButtonPress:
            ort = ereignis.globalPosition().toPoint()
            if not any(w.rect().contains(w.mapFromGlobal(ort)) for w in (self.feld, self.liste)):
                # Kein `zurueck`: Der Klick entscheidet selbst, wohin der Fokus geht.
                self.feld.clearFocus()
                self.schliesse(zurueck=False)
        elif objekt is self._fenster and art == QEvent.Resize:
            QTimer.singleShot(0, self._ordne)
        elif objekt is self._fenster and art == QEvent.Hide:
            self.schliesse(zurueck=False)
        return False

    # -- Suchen ------------------------------------------------------------------------------

    def _getippt(self, _text: str) -> None:
        if self._verzeichnis is None:
            return
        self._alle = self._enter = False
        self._nummer += 1                            # was noch unterwegs ist, passt nicht mehr
        self._langsam.stop()
        if self._text():
            self._pause.start()
            return
        self._pause.stop()
        self._stand = ("", Diktatfund([]))
        self.liste.zeige([], tr("Tipp ein Wort aus einem Diktat, eine App oder eine Einstellung, "
                                "etwa „Mikrofon“."))
        self._ordne()

    def _text(self) -> str:
        return " ".join(self.feld.text().split())

    def _frage(self) -> None:
        self._pause.stop()
        self._nummer += 1
        self._langsam.start()
        self._schick((self._nummer, self._text()))

    def _schick(self, frage: tuple[int, str]) -> None:
        if not self._bote.starte(partial(_antworte, self._store, *frage), "fleech-suche"):
            self._offen = frage

    def _diktate_da(self, antwort) -> None:
        nummer, text, fund = antwort
        offen, self._offen = self._offen, None
        if offen is not None:
            self._schick(offen)
        if nummer != self._nummer or self._verzeichnis is None:
            return                                   # inzwischen wurde weitergetippt
        self._langsam.stop()
        self._zeige(text, fund)
        if self._enter:
            self._enter = False
            self._oeffne(self.liste.aktuell())

    def _zeige_ohne_diktate(self) -> None:
        self._zeige(self._text(), None)

    def _zeige(self, text: str, fund: Diktatfund | None) -> None:
        bleib = self.liste.aktuell() if self._stand and self._stand[0] == text else None
        self._stand = (text, fund)
        funde = gruppen(self._verzeichnis, text, fund or Diktatfund([]), self._alle)
        hinweis = ""
        if fund is None:
            hinweis = tr("Diktate werden durchsucht …")
        elif fund.unlesbar:
            hinweis = tr("Der Verlauf ließ sich nicht lesen, deshalb fehlen Diktate. Gesucht wurde "
                         "nur in Einstellungen, Formaten und Wörtern.")
        elif not funde:
            hinweis = tr("Nichts gefunden für „{suche}“. Gesucht wird in Diktaten, Formaten, "
                         "Wörtern und Einstellungen.", suche=text)
            if not self._settings.general.save_history:
                hinweis += " " + tr("Der Verlauf ist ausgeschaltet.")
        self.liste.zeige(funde, hinweis, text, bleib)
        self._ordne()
        if fund is not None and (not funde or fund.unlesbar):
            self._sag_an(hinweis)

    def _ordne(self) -> None:
        """Unter das Feld, rechtsbündig mit der Seite. Zu lange Listen rollen."""
        if self._verzeichnis is None:
            return
        f = self._fenster
        flaeche = QRect(f.centralWidget().mapTo(f, QPoint(0, 0)), f.centralWidget().size())
        rand = stufe(f.width(), f.height()).rand
        oben = self.feld.mapTo(f, QPoint(0, self.feld.height())).y() + 5
        breite = min(BREITE, flaeche.width() - 2 * rand)
        hoehe = min(self.liste.hoehe(breite), flaeche.bottom() - oben - 8)
        self.liste.setGeometry(flaeche.right() + 1 - rand - breite, oben, breite, hoehe)
        self.liste.setHidden(False)
        self.liste.raise_()

    # -- Bedienen ----------------------------------------------------------------------------

    def _taste(self, taste: int) -> None:
        if taste == Qt.Key_Escape:
            self.schliesse()
        elif taste in (Qt.Key_Return, Qt.Key_Enter):
            if self._text() and (self._stand is None or self._stand[0] != self._text()
                                 or self._stand[1] is None):
                self._enter = True                   # noch in der Tipp-Pause: gleich fragen
                if self._pause.isActive():
                    self._frage()
            else:
                self._oeffne(self.liste.aktuell())
        else:
            weit = 5 if taste in (Qt.Key_PageDown, Qt.Key_PageUp) else 1
            self.liste.bewege(weit if taste in (Qt.Key_Down, Qt.Key_PageDown) else -weit)

    def _oeffne(self, treffer) -> None:
        if treffer is None:
            return
        if treffer.art == "weitere":
            erster = self.liste.liste.currentIndex().row()
            self._alle = True
            self._zeige(*self._stand)
            self.liste.waehle(erster)                # der erste, der dazugekommen ist
            return
        text = self._text()
        self.schliesse(zurueck=False)
        self.gewaehlt.emit(treffer, text)

    def _sag_an(self, text: str) -> None:
        """Der Fokus bleibt im Feld; ein Bildschirmleser erführe von der Liste sonst nichts."""
        if QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self.feld, text))


def _ist_feld(w) -> bool:
    """Tippt man darin? Der Text eines Diktats ist zwar ein `QTextEdit`, aber nur zum Lesen."""
    if isinstance(w, (QTextEdit, QPlainTextEdit)):
        return not w.isReadOnly()
    return isinstance(w, (QLineEdit, QAbstractSpinBox, QComboBox))


def _antworte(store, nummer: int, text: str) -> tuple:
    """Läuft im Hintergrund und kommt immer zurück, sonst wartete die nächste Frage ewig."""
    try:
        return nummer, text, suche_diktate(store, text, wann)
    except Exception as fehler:
        # Nur die Art: In der Meldung könnte der Suchtext stehen.
        log.error("Suche im Verlauf gescheitert (%s).", type(fehler).__name__)
        return nummer, text, Diktatfund([], unlesbar=True)
