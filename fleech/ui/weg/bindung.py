"""Verbindet Bedienelemente mit Feldern in `usersettings`.

Eine Station legt ihre Wörter, Haken und Textfelder hier an. `lade()` zeigt, was
gespeichert ist; jede Bedienung schreibt ihr Feld und meldet es mit `geaendert`. Die
Station reicht den Abschnitt ans `SettingsPanel` weiter, das wie bisher sofort speichert.

Kein Bedienelement hält eine Funktion, die auf Station oder Bindungen zeigt: Solche Ringe
haben Fleech schon zum Absturz gebracht (CLAUDE.md, „Referenzzyklus-Crash“).
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from ...i18n import tr
from ..hotkey_recorder import andere_tasten, lies_taste
from ..theme import ACCENT, BORDER_CONTROL, CARD, FS_TEXT, RADIUS_MITTEL, TEXT
from .eingabe import Eingabe
from .haken import HakenSatz, HakenWort
from .satz import HOECHSTBREITE, Satz
from .verzeichnis import EINSTELLUNGEN, HAKEN
from .wort import Auswahl, Regler, Taste, prozent

TIPP_PAUSE_MS = 800


class _Bindung(NamedTuple):
    widget: QWidget
    feld: str
    abschnitt: str                    # was `SettingsPanel` und App unter der Änderung verstehen
    zeige: Callable                   # Bedienelement ← Wert
    hole: Callable                    # Einstellungen → Wert
    setze: Callable                   # Einstellungen, Wert → gespeichert


def _gleich(wert):
    return wert


def _hole(bereich: str, name: str, lesen, settings):
    return lesen(getattr(getattr(settings, bereich), name))


def _setze(bereich: str, name: str, schreiben, settings, wert) -> None:
    setattr(getattr(settings, bereich), name, schreiben(wert))


class Bindungen(QObject):
    geaendert = Signal(str, str)      # Feld, das gerade bedient wurde, und sein Abschnitt

    def __init__(self, settings, wache=None, parent=None):
        """`wache` = (vorher, nachher) pausiert die globalen Tasten, während eine neue
        aufgenommen wird."""
        super().__init__(parent)
        self._settings, self._wache = settings, wache
        self._alle: list[_Bindung] = []

    def _binde(self, widget, feld, zeige, signal, lesen=_gleich, schreiben=_gleich,
               abschnitt: str = ""):
        bereich, name = feld.split(".")
        return self._merke(widget, feld, zeige, signal, partial(_hole, bereich, name, lesen),
                           partial(_setze, bereich, name, schreiben), abschnitt or bereich)

    def _merke(self, widget, feld, zeige, signal, hole, setze, abschnitt: str):
        self._alle.append(_Bindung(widget, feld, abschnitt, zeige, hole, setze))
        signal.connect(self._bedient)
        return widget

    # -- Bedienelemente anlegen ---------------------------------------------------------

    def auswahl(self, feld: str, name: str, optionen, abschnitt: str = "",
                lesen=_gleich, fremd=str) -> Auswahl:
        w = Auswahl(name, optionen, None, fremd=fremd)
        return self._binde(w, feld, w.setze, w.gewaehlt, lesen, abschnitt=abschnitt)

    def stufe(self, feld: str, name: str, optionen, hole, setze, abschnitt: str,
              fremd=str) -> Auswahl:
        """Eine Auswahl, die für mehrere Felder steht. `hole(settings)` und
        `setze(settings, wert)` übersetzen; `feld` nennt eines davon."""
        w = Auswahl(name, optionen, None, fremd=fremd)
        return self._merke(w, feld, w.setze, w.gewaehlt, hole, setze, abschnitt)

    def eingabe(self, feld: str, name: str, leer: str, platzhalter: str = "",
                abschnitt: str = "") -> Eingabe:
        w = Eingabe(name, "", leer, platzhalter)
        return self._binde(w, feld, w.setze, w.eingegeben, abschnitt=abschnitt)

    def regler(self, feld: str, name: str, von: int, bis: int, als_text=prozent,
               schritt: int = 1) -> Regler:
        """Der Regler zählt Hundertstel des gespeicherten Werts."""
        w = Regler(name, von, von, bis, als_text=als_text, schritt=schritt)
        return self._binde(w, feld, w.setze, w.verstellt, lambda v: round(v * 100),
                           lambda n: n / 100)

    def taste(self, feld: str, name: str) -> Taste:
        aufnahme, attribut = self._settings.recording, feld.split(".")[1]
        w = Taste(name, None, partial(andere_tasten, aufnahme, attribut), self._wache)
        return self._binde(w, feld, w.setze, w.belegt,
                           lambda _roh: lies_taste(aufnahme, attribut),
                           lambda spec: spec.serialize() if spec else "", "hotkeys")

    def haken(self, schluessel: str, woerter=None, abschnitt: str = "") -> HakenSatz:
        eintrag = EINSTELLUNGEN[schluessel]
        w = HakenSatz(tr(eintrag.satz), False, woerter)
        return self._binde(w, eintrag.felder[HAKEN], w.setze_an, w.umgeschaltet,
                           abschnitt=abschnitt)

    def hakenwort(self, feld: str, text: str) -> HakenWort:
        w = HakenWort(text, False)
        return self._binde(w, feld, w.setze_an, w.toggled)

    def textfeld(self, schluessel: str, trenner: str, platzhalter: str,
                 abschnitt: str = "") -> Textfeld:
        eintrag = EINSTELLUNGEN[schluessel]
        w = Textfeld(tr(eintrag.satz), trenner, platzhalter)
        return self._binde(w, eintrag.felder["liste"], w.setze, w.eingegeben,
                           abschnitt=abschnitt)

    # -- Zeigen und schreiben -------------------------------------------------------------

    def lade(self) -> None:
        for b in self._alle:
            b.zeige(b.hole(self._settings))

    def _bedient(self, wert) -> None:
        sender = self.sender()
        b = next(b for b in self._alle if b.widget is sender)
        b.setze(self._settings, wert)
        self.geaendert.emit(b.feld, b.abschnitt)

    def schreibe_offenes(self) -> None:
        """Was gerade getippt wird, übernehmen: Die Seite wird verlassen."""
        for b in self._alle:
            if isinstance(b.widget, Textfeld):
                b.widget.uebernimm()


class Textfeld(QWidget):
    """Eine Liste, die man tippt. Als Wort im Satz ginge das nicht: Sie hat beliebig viele
    freie Einträge. Speichert kurz nach dem letzten Zeichen und beim Verlassen."""

    eingegeben = Signal(object)       # list[str]

    def __init__(self, text: str, trenner: str, platzhalter: str, parent=None):
        super().__init__(parent)
        self._trenner = trenner
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(2)
        self.satz = Satz(text)
        self.feld = QPlainTextEdit() if trenner == "\n" else QLineEdit()
        self.feld.setPlaceholderText(platzhalter)
        self.feld.setAccessibleName(text)
        self.feld.setMaximumWidth(HOECHSTBREITE)
        if trenner == "\n":
            self.feld.setFixedHeight(78)
            self.feld.setTabChangesFocus(True)
        art = type(self.feld).__name__
        self.feld.setStyleSheet(
            f"{art} {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};"
            f"  border-radius: {RADIUS_MITTEL}px; padding: 5px 9px; font-size: {FS_TEXT}pt; }}"
            f"{art}:focus {{ border-color: {ACCENT}; }}")
        lay.addWidget(self.satz)
        lay.addWidget(self.feld)
        self._uhr = QTimer(self)
        self._uhr.setSingleShot(True)
        self._uhr.setInterval(TIPP_PAUSE_MS)
        self._uhr.timeout.connect(self.uebernimm)
        self.feld.textChanged.connect(self._getippt)
        if trenner != "\n":
            self.feld.editingFinished.connect(self.uebernimm)

    def _text(self) -> str:
        return self.feld.toPlainText() if self._trenner == "\n" else self.feld.text()

    def liste(self) -> list[str]:
        return [t.strip() for t in self._text().split(self._trenner) if t.strip()]

    def setze(self, liste) -> None:
        liste = [str(t) for t in liste]
        if self._uhr.isActive() or self.liste() == liste:
            return                     # nicht in halb Getipptes hineinschreiben
        text = ("\n" if self._trenner == "\n" else ", ").join(liste)
        self.feld.blockSignals(True)
        self.feld.setPlainText(text) if self._trenner == "\n" else self.feld.setText(text)
        self.feld.blockSignals(False)

    def _getippt(self) -> None:
        self._uhr.start()

    def uebernimm(self) -> None:
        if self._uhr.isActive():
            self._uhr.stop()
            self.eingegeben.emit(self.liste())
