"""Laeuft Ollama noch? Wenn nicht: starten, oder mit dem Nutzer neu einrichten.

Anlass (Nutzer, 2026-12-29): Bei einem Freund war Ollama vom Rechner verschwunden. Fleech
versuchte es bei jedem Diktat aufs Neue, jedes Mal vergeblich und mit rund vier Sekunden
Wartezeit, und sagte das nur einmal kurz an der Pille.

Geprueft wird dort, wo die KI ohnehin gebraucht wird: beim Warmhalten, beim Aufnahmestart
und nach einem Diktat ohne KI (alle ueber `_keep_llm_warm`, im Worker-Thread).
  installiert, laeuft nicht → Fleech startet es selbst
  nicht installiert, startet nicht, zu alt → Fenster „Ollama" (`ui/ollamadialog.py`)

`pruefe` ist eine Funktion und keine Mixin-Methode, aus demselben Grund wie in `status.py`:
Tests rufen `_keep_llm_warm` auf schlichten Attrappen auf.
"""

from __future__ import annotations

import logging
import sys
import threading
import time

from ... import ollama_setup
from ...i18n import tr
from ...llm.providers import AUS, ist_lokales_ollama
from ..state import AppState
from .status import melde_ki

log = logging.getLogger(__name__)

FEHLT, STARTET_NICHT, ZU_ALT = "fehlt", "startet_nicht", "zu_alt"
# So oft startet Fleech es je Sitzung. Wer Ollama immer wieder beendet, meint das so.
_VERSUCHE = 3
# Nach der Anmeldung startet Windows Fleech und Ollama nebeneinander: erst abwarten.
_GEDULD_AUTOSTART_S = 60.0
# Zu altes Ollama: nicht jede Minute denselben Download versuchen, aber merken, wenn der
# Nutzer es selbst aktualisiert hat.
_ZU_ALT_PAUSE_S = 900.0
_sperre = threading.Lock()


def pruefe(app, endpoints) -> bool:
    """Worker-Thread. True = Ollama ist da (oder nicht unsere Sache), weiter wie immer."""
    lokal = next((e for e in endpoints if ist_lokales_ollama(e)), None)
    if lokal is None or not app.settings.general.onboarding_done or app._einfuehrung_offen():
        return True
    base = lokal.base_url
    if not ollama_setup.dienst_weg(base):
        _ist_da(app)
        return True
    if not _sperre.acquire(blocking=False):
        return False                       # ein anderer Takt kuemmert sich gerade
    try:
        art = _hole_zurueck(app, base)
    finally:
        _sperre.release()
    if not art:
        _ist_da(app)
        return True
    log.warning("Ollama: %s — Diktate kommen unbereinigt an.", art)
    melde(app, art)
    return False


def _hole_zurueck(app, base: str) -> str:
    """"" = laeuft wieder, sonst warum nicht."""
    if not ollama_setup.binary_present():
        return FEHLT
    versuche = getattr(app, "_ollama_starts", 0)
    if not versuche and "--autostart" in sys.argv \
            and ollama_setup.warte_auf_dienst(base, _GEDULD_AUTOSTART_S):
        return ""
    if versuche >= _VERSUCHE:
        return STARTET_NICHT
    app._ollama_starts = versuche + 1
    melde_ki(app, "startet")
    return "" if ollama_setup.starte(base) else STARTET_NICHT


def _ist_da(app) -> None:
    frist = getattr(getattr(app, "pipeline", None), "frist", None)
    if frist is not None:
        frist.dienst_da()


def melde(app, art: str) -> None:
    melde_ki(app, "fehlt")
    signal = getattr(getattr(app, "bus", None), "ollama_lage", None)
    if signal is not None:
        signal.emit(art)


def melde_downloadfehler(app, text: str) -> None:
    if ollama_setup.zu_alt(text):
        app._ollama_zu_alt_bis = time.monotonic() + _ZU_ALT_PAUSE_S
        melde(app, ZU_ALT)


def darf_laden(app) -> bool:
    return time.monotonic() >= getattr(app, "_ollama_zu_alt_bis", 0.0)


class OllamaMixin:
    _ollama_dialog = None
    _ollama_art = ""
    _ollama_gezeigt = False      # je Sitzung einmal von selbst; „Beheben" geht immer

    def _on_ollama_lage(self, art: str) -> None:
        """UI-Thread. Nicht mitten in ein Diktat hinein: Das Fenster kommt danach."""
        self._ollama_art = art
        if self._ollama_gezeigt:
            return
        if self.bus.state in (AppState.LISTENING, AppState.PROCESSING):
            return                         # der naechste Takt meldet es wieder
        self._ollama_gezeigt = True
        self.zeige_ollama_hilfe()
        self.tray.notify("Fleech", tr("Die lokale KI ist nicht da. Fleech hilft dir, sie "
                                      "wieder einzurichten."))

    def zeige_ollama_hilfe(self) -> None:
        from ..ollamadialog import OllamaDialog

        offen = self._ollama_dialog
        if offen is not None and (offen.isVisible() or offen.einrichtung_laeuft()):
            offen.show()
            offen.raise_()
            return
        endpoints, stt, base = self._einrichtungsplan()
        endpoints, neues_modell = self._reparaturmodell(endpoints)
        self._ollama_neues_modell = neues_modell
        self._ollama_dialog = OllamaDialog(self._ollama_art or FEHLT, endpoints, stt, base,
                                           on_ready=self._ollama_ist_zurueck,
                                           ohne_ki=self._ohne_ki_weiter)
        self._ollama_dialog.show()

    def _reparaturmodell(self, endpoints: list) -> tuple[list, bool]:
        """Ist mit Ollama auch das bisherige Vorgabemodell weg, muss ohnehin etwas geladen
        werden: dann gleich die heutige Empfehlung statt der von damals."""
        from copy import copy

        from ...llm import schlank
        from ...llm.providers import OLLAMA, anbieter

        frueher = {"gemma3:4b-text", "gemma3:4b"}
        if (self._ollama_art != FEHLT or self.settings.ki.modell not in frueher
                or schlank.liegt_auf_platte(self.settings.ki.modell)):
            return endpoints, False
        neu = copy(endpoints[0])
        neu.model = anbieter(OLLAMA).modell
        return [neu], True

    def _ollama_ist_zurueck(self) -> None:
        self._ollama_starts = 0
        self._ollama_zu_alt_bis = 0.0
        self._ollama_art = ""
        self._ki_offline_gemeldet = False
        _ist_da(self)
        if self._ollama_neues_modell:
            self.settings.ki.modell = ""
            self.settings.save()
            self._on_setting_changed("ki")
        else:
            self._keep_warm_tick()

    def _ohne_ki_weiter(self) -> None:
        self.settings.ki.anbieter = AUS
        self.settings.save()
        self._on_setting_changed("ki")
