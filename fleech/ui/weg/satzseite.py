"""Gerüst der Seiten, die Einstellungen als Sätze zeigen: Stimme, Wörter, Allgemein.

Eine Seite nennt in `baue()` ihre Gruppen. Rollen, Umbruch im schmalen Fenster, Speichern
und die Meldung, wenn das Speichern scheitert, stehen hier.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...i18n import tr
from ...usersettings import letzter_speicherfehler
from ..settings.fusszeile import Fusszeile
from ..theme import (
    AUF_WARNUNG, BG, FS_TEXT, FS_WORT, MUTED, RADIUS_KLEIN, TEXT, WARNUNG_FLAECHE, style_button,
)
from .anspringen import Anspringen
from .bindung import Bindungen
from .masse import SCHMAL_UNTER
from .satz import HOECHSTBREITE, Satz
from .verzeichnis import EINSTELLUNGEN

TITELSPALTE = 200
RAND, RAND_SCHMAL = 24, 16


class Gruppe(QWidget):
    """Überschrift und ihre Sätze: nebeneinander, im schmalen Fenster untereinander."""

    def __init__(self, titel: str, teile: list[QWidget]):
        super().__init__()
        self._lay = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._titel = QLabel(titel)
        self._titel.setIndent(0)
        self._titel.setWordWrap(True)
        self._titel.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._titel.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_WORT}pt; font-weight: 600; padding-top: 8px;")
        spalte = QWidget()
        spalte.setMaximumWidth(HOECHSTBREITE)
        innen = QVBoxLayout(spalte)
        innen.setContentsMargins(0, 0, 0, 0)
        innen.setSpacing(4)
        for teil in teile:
            innen.addWidget(teil)
        innen.addStretch(1)
        # In einer eigenen Reihe: Untereinander fragte Qt sonst nach der Höhe bei voller Breite,
        # obwohl die Spalte vorher endet, und dem letzten Satz fehlte eine Zeile.
        reihe = QHBoxLayout()
        reihe.addWidget(spalte, 1)
        reihe.addStretch(0)
        self._lay.addWidget(self._titel)
        self._lay.addLayout(reihe, 1)

    def ordne(self, schmal: bool) -> None:
        self._lay.setDirection(QBoxLayout.TopToBottom if schmal else QBoxLayout.LeftToRight)
        self._lay.setSpacing(2 if schmal else 24)
        self._titel.setMinimumWidth(0 if schmal else TITELSPALTE)
        self._titel.setMaximumWidth(HOECHSTBREITE if schmal else TITELSPALTE)


def notiz(text: str = "") -> QLabel:
    """Erklärung unter einem Satz: kleiner und leiser."""
    feld = QLabel(text)
    feld.setTextFormat(Qt.PlainText)
    feld.setWordWrap(True)
    feld.setIndent(0)
    feld.setMaximumWidth(HOECHSTBREITE)
    feld.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt; padding: 2px 0 6px 0;")
    return feld


class Warnzeile(QLabel):
    """Dunkle Schrift auf Bernstein; ohne Text ist sie nicht da."""

    def __init__(self, text: str = ""):
        super().__init__(text)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        self.setMaximumWidth(HOECHSTBREITE)
        self.setStyleSheet(
            f"color: {AUF_WARNUNG}; background: {WARNUNG_FLAECHE}; font-size: {FS_TEXT}pt;"
            f" border-radius: {RADIUS_KLEIN}px; padding: 4px 8px;")
        self.setHidden(True)

    def setze(self, text: str) -> None:
        self.setText(text)
        self.setHidden(not text)


class Satzseite(Anspringen, QWidget):
    seite_gewuenscht = Signal(str)       # Name einer der alten Einstellungsseiten
    NAME = "satzseite"

    def __init__(self, settings, panel):
        super().__init__()
        self.settings, self._panel = settings, panel
        self._saetze: dict[str, Satz] = {}
        self._schmal: bool | None = None
        self.setObjectName(self.NAME)
        self.setStyleSheet(f"QWidget#{self.NAME}, QWidget#{self.NAME}Inhalt {{ background: {BG}; }}")
        self.felder = Bindungen(settings, panel._hotkey_capture_guard, self)
        self.felder.geaendert.connect(self._nach_bedienung)

        self._gruppen = self.baue()
        inhalt = QWidget()
        inhalt.setObjectName(f"{self.NAME}Inhalt")
        self._lay = QVBoxLayout(inhalt)
        for gruppe in self._gruppen:
            self._lay.addWidget(gruppe)
        self._lay.addStretch(1)
        self.rollbereich = QScrollArea()
        self.rollbereich.setWidgetResizable(True)
        self.rollbereich.setFrameShape(QFrame.NoFrame)
        self.rollbereich.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rollbereich.setFocusPolicy(Qt.NoFocus)
        self.rollbereich.setWidget(inhalt)
        self._fuss = Fusszeile(self._erneut, mit_hinweis=False)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        aussen.addWidget(self.rollbereich, 1)
        aussen.addWidget(self._fuss)
        self.refresh()
        self._ordne()

    # -- Was eine Seite selbst sagt ------------------------------------------------------

    def baue(self) -> list[Gruppe]:
        raise NotImplementedError

    def fassungen(self) -> dict[str, str]:
        """{Schlüssel: anderer Satz}, wo der gewöhnliche mit dem jetzigen Wert holpert;
        "" = der gewöhnliche Satz."""
        return {}

    def refresh(self) -> None:
        """Den gespeicherten Stand zeigen: Tray, Einführung und alte Seiten ändern ihn auch."""
        self.felder.lade()
        self._passe_saetze_an()

    # -- Bausteine ------------------------------------------------------------------------

    def _satz(self, schluessel: str, /, **woerter: QWidget) -> Satz:
        satz = self._saetze[schluessel] = Satz(tr(EINSTELLUNGEN[schluessel].satz), woerter)
        return satz

    def _haken(self, schluessel: str, abschnitt: str = "", /, **woerter: QWidget) -> Satz:
        satz = self._saetze[schluessel] = self.felder.haken(schluessel, woerter, abschnitt)
        return satz

    def _textfeld(self, schluessel: str, trenner: str, platzhalter: str, abschnitt: str = ""):
        feld = self.felder.textfeld(schluessel, trenner, platzhalter, abschnitt)
        self._saetze[schluessel] = feld.satz
        return feld

    @staticmethod
    def _knopf(text: str, tat, art: str = "default") -> QPushButton:
        knopf = style_button(QPushButton(text.replace("&", "&&")), art)   # „&“ wäre ein Kürzel
        knopf.clicked.connect(tat)               # gebundene Methode, kein Lambda
        return knopf

    def _passe_saetze_an(self) -> None:
        for schluessel, text in self.fassungen().items():
            self._saetze[schluessel].setze_text(text or tr(EINSTELLUNGEN[schluessel].satz))

    # -- Speichern --------------------------------------------------------------------------

    def _speichere(self, abschnitt: str) -> None:
        self._panel.uebernimm(abschnitt)
        self._melde_speichern()

    def _melde_speichern(self) -> None:
        gescheitert = self._panel._fuss.zeigt_fehler()
        self._fuss.melde(not gescheitert, letzter_speicherfehler() if gescheitert else None)

    def _erneut(self) -> None:
        # `_save_now` übernimmt auch die Textfelder der alten Seiten. Ohne das Nachziehen
        # schriebe es dort veraltete Werte über das, was hier eben geändert wurde.
        self._panel.zieh_nach()
        self._panel._save_now()
        self._melde_speichern()

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        self._speichere(abschnitt)
        self._passe_saetze_an()

    def commit(self) -> None:
        """Offene Textfelder festschreiben (Seite verlassen, Fenster schließen)."""
        self.felder.schreibe_offenes()

    # -- Qt -----------------------------------------------------------------------------------

    def zeige_teil(self, teil: QWidget) -> None:
        """So weit rollen, dass `teil` oben steht."""
        inhalt = self.rollbereich.widget()
        inhalt.layout().activate()
        self.rollbereich.verticalScrollBar().setValue(teil.mapTo(inhalt, QPoint(0, 0)).y() - 10)

    def _ordne(self) -> None:
        schmal = self.width() < SCHMAL_UNTER
        if schmal == self._schmal:
            return
        self._schmal = schmal
        rand = RAND_SCHMAL if schmal else RAND
        self._lay.setContentsMargins(rand, 10, rand, 24)
        self._lay.setSpacing(18 if schmal else 28)
        for gruppe in self._gruppen:
            gruppe.ordne(schmal)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # Aus dem Tray lässt sich manches umstellen, während das Fenster offen ist.
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and self.isVisible():
            self.refresh()
