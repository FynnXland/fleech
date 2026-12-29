"""Die Fußzeile: was Fleech gerade tut und was aus dem nächsten Diktat wird.

Oben steht, was war, unten, was kommt. Der Zustand steht immer als Wort da. Lädt die KI
gerade oder ruht sie, steht es daneben: Eine entladene KI war der häufigste Grund für
„mal dauert es länger, mal kürzer“ (Nutzer, 2026-12-22).

Welches Format gilt und warum, sagt `profiles.geltendes`, wie beim Diktat selbst;
`naechstes()` macht ohne Qt den Satz daraus.
"""

from __future__ import annotations

import logging
from typing import NamedTuple

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ...i18n import N_, tr
from ...profiles import anzeigename, geltendes
from .jetztzeile import ist_fleech_selbst
from ..state import AppState
from ..theme import (
    FS_TEXT, MUTED, SIDEBAR, TEXT, style_button,
)
from ..widgets import _ElidedLabel
from .diktatbild import app_name
from .masse import HOCH, Stufe
from .satz import satzschrift
from .wort import Auswahl

log = logging.getLogger(__name__)

_ZUSTAND = {AppState.IDLE: N_("Bereit."), AppState.LISTENING: N_("Nimmt auf."),
            AppState.PROCESSING: N_("Verarbeitet."), AppState.ERROR: N_("Fehler.")}
_BEDIENART = {"hold": N_("{taste} halten"), "toggle": N_("{taste} drücken"),
              "nudge": N_("{taste} drücken")}
_TAKT_MS = 1000


class Naechstes(NamedTuple):
    format: str          # angezeigter Name
    satz: str            # mit {format} als Platzhalter
    fest: bool = False   # Formate sind aus: Es gibt nichts zu wählen


def naechstes(settings, app: str = "", titel: str = "", zuletzt: bool = False) -> Naechstes:
    """`zuletzt`: Fleech selbst ist vorn, `app` war es davor."""
    platz = "{format}"
    treffer, regel, herkunft = geltendes(settings.profiles, app, titel)
    if herkunft in ("hand", "verwaist"):
        return Naechstes(anzeigename(settings.profiles.active),
                         tr("Das nächste Diktat wird {format}, von Hand gewählt.", format=platz))
    name = anzeigename(str((treffer or {}).get("name", "") or "Standard"))
    if not regel or not app:
        return Naechstes(name, tr("Das nächste Diktat wird {format}.", format=platz),
                         fest=herkunft == "aus")
    satz = (tr("Das nächste Diktat wird {format}, weil {app} zuletzt vorn war.",
               format=platz, app=app_name(app)) if zuletzt else
            tr("Das nächste Diktat wird {format}, weil {app} vorn ist.",
               format=platz, app=app_name(app)))
    return Naechstes(name, satz)


def ki_satz(art: str, grund: str = "") -> str:
    """Nur was vom Normalfall abweicht; eine geladene KI ist keine Nachricht."""
    if art == "frei":
        return tr("KI ruht: {grund}.", grund=grund) if grund else tr("KI ruht.")
    return {"laedt": tr("KI lädt …"), "startet": tr("Ollama startet …"), "aus": tr("Ohne KI."),
            "fehlt": tr("Ollama antwortet nicht.")}.get(art, "")


class FormatWort(Auswahl):
    """Zeigt das geltende Format, gewählt ist aber vielleicht „automatisch“."""

    def __init__(self):
        self._gilt = ""
        super().__init__(tr("Format des nächsten Diktats"), [], "")
        self.setFont(satzschrift(self.font(), fett=True, pt=FS_TEXT))

    def zeige(self, gilt: str, optionen: list, wert: str) -> None:
        if (gilt, wert, optionen) == getattr(self, "_stand", None):
            return
        self._stand = (gilt, wert, optionen)
        self._gilt, self._wert = gilt, wert
        self.setze_optionen(optionen)

    def satzwert(self) -> str:
        return self._gilt


class Fusszeile(QWidget):
    format_gewaehlt = Signal(str)        # "" = automatisch nach App
    doch_erkennen = Signal()
    ki_beheben = Signal()

    def __init__(self, settings, vordergrund=None):
        """`vordergrund()` → (Programm, Fenstertitel); Vorgabe fragt Windows."""
        super().__init__()
        self._settings = settings
        self._vordergrund = vordergrund or _frage_windows
        self._zustand = AppState.IDLE
        self._ki = ("", "")
        self._taste = self._mikro = ""
        self._fremd = ("", "")
        self._verworfen = False
        self._stufe = HOCH
        self._lay = QHBoxLayout(self)
        self._lay.setSpacing(0)
        self._lage = QLabel()
        self._lage.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; font-weight: 600;")
        self._davor = QLabel()
        self.wort = FormatWort()
        self._danach = _ElidedLabel()
        for lab in (self._davor, self._danach):
            lab.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt;")
        self.knopf = style_button(QPushButton(tr("Doch erkennen")))
        self.knopf.setFixedHeight(28)
        self.beheben = style_button(QPushButton(tr("Beheben")))
        self.beheben.setFixedHeight(28)
        self.beheben.setAccessibleName(tr("Ollama wieder einrichten"))
        self._rechts = QLabel()
        self._rechts.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        self._lay.addWidget(self._lage)
        self._lay.addSpacing(5)
        self._lay.addWidget(self.beheben)
        self._lay.addSpacing(5)
        self._lay.addWidget(self._davor)
        self._lay.addWidget(self.wort)
        self._lay.addWidget(self._danach, 1)
        self._lay.addWidget(self.knopf)
        self._lay.addSpacing(12)
        self._lay.addWidget(self._rechts)
        self.wort.gewaehlt.connect(self._format_gewaehlt)
        self.knopf.clicked.connect(self.doch_erkennen)
        self.beheben.clicked.connect(self.ki_beheben)
        self._takt = QTimer(self)
        self._takt.setInterval(_TAKT_MS)
        self._takt.timeout.connect(self.aktualisiere)
        self.setze_stufe(HOCH)
        self._zeichne()

    def _format_gewaehlt(self, name) -> None:
        self.format_gewaehlt.emit(str(name))
        self._zeichne()              # der Empfänger hat die Einstellung schon geändert

    # -- Eingänge -----------------------------------------------------------------------

    def setze_zustand(self, zustand) -> None:
        self._zustand = zustand
        if zustand is not AppState.IDLE:
            self._verworfen = False          # ein neues Diktat, das alte ist weg
        self.aktualisiere()

    def setze_ki(self, art: str, grund: str = "") -> None:
        self._ki = (art, grund)
        self._zeichne()

    def setze_geraete(self, taste: str, mikro: str) -> None:
        self._taste, self._mikro = taste, mikro
        self._zeichne()

    def zeige_verworfen(self, an: bool) -> None:
        self._verworfen = an
        self._zeichne()

    def setze_stufe(self, stufe: Stufe) -> None:
        self._stufe = stufe
        self.setFixedHeight(stufe.fuss)
        self._lay.setContentsMargins(stufe.rand, 0, stufe.rand, 0)
        self._zeichne()

    # -- Vordergrund ----------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.aktualisiere()
        self._takt.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._takt.stop()

    def aktualisiere(self) -> None:
        app, titel = self._vordergrund()
        # Wer das hier liest, hat Fleech vorn. Gemeint ist das Fenster davor.
        self._selbst = ist_fleech_selbst(app)
        if app and not self._selbst:
            self._fremd = (app, titel)
        self._zeichne()

    # -- Anzeige --------------------------------------------------------------------------

    def _zeichne(self) -> None:
        if self._verworfen:
            self._setze(tr("Verworfen."), tr(
                "Die Aufnahme bleibt bis zum nächsten Diktat im Arbeitsspeicher."), "", "")
        else:
            n = naechstes(self._settings, *self._fremd, zuletzt=getattr(self, "_selbst", False))
            satz = n.satz
            if self._stufe is not HOCH:
                satz = tr("Als Nächstes {format}", format="{format}")
            if n.fest:                       # nur Text, kein Wort zum Anklicken
                n, satz = n._replace(format=""), satz.replace("{format}", n.format)
            davor, platz, danach = satz.partition("{format}")
            lage = " ".join(t for t in (tr(_ZUSTAND.get(self._zustand, _ZUSTAND[AppState.IDLE])),
                                        ki_satz(*self._ki)) if t)
            self._setze(lage, davor.strip() if platz else "", n.format,
                        danach if platz else satz)
        self.knopf.setHidden(not self._verworfen)
        self.beheben.setHidden(self._verworfen or self._ki[0] != "fehlt")
        bedienart = _BEDIENART.get(self._settings.recording.mode, _BEDIENART["hold"])
        self._rechts.setText(tr(bedienart, taste=self._taste) if self._taste else "")
        self._rechts.setHidden(not self._taste or self._verworfen)
        self._rechts.setToolTip(tr("Mikrofon: {name}", name=self._mikro) if self._mikro else "")

    def _setze(self, lage: str, davor: str, format: str, danach: str) -> None:
        self._lage.setText(lage)
        if format:
            self.wort.zeige(format, self._optionen(),
                            str(getattr(self._settings.profiles, "active", "") or ""))
            self._davor.setText(davor + " " if davor else "")
            self._danach.setFullText(danach)
        else:
            self._davor.setText("")
            self._danach.setFullText(davor or danach)
        self._davor.setHidden(not format or not davor)
        self.wort.setHidden(not format)
        self.setAccessibleName(" ".join(t for t in (lage, davor, format + danach) if t))

    def _optionen(self) -> list:
        namen = [str(i.get("name", "")) for i in (self._settings.profiles.items or [])
                 if isinstance(i, dict) and i.get("name")]
        return [("", tr("automatisch"), tr("Das Format richtet sich nach der App."))] + [
            (n, anzeigename(n)) for n in namen]

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(SIDEBAR))
        p.end()


def _frage_windows() -> tuple[str, str]:
    try:
        from ..windowsfocus import foreground_now

        return foreground_now()
    except Exception:
        log.debug("Vordergrund nicht abfragbar.", exc_info=True)
        return "", ""
