"""Eine verworfene Aufnahme doch noch erkennen (Nutzerentscheidung 2026-12-28).

Sie bleibt bis zum nächsten Diktat im Arbeitsspeicher, nie auf der Platte. Das Ergebnis
geht nur in den Verlauf und in die Zwischenablage: Wer in Fleech auf „Doch erkennen“
klickt, hat Fleech vorn, und dorthin gehört kein Text.
"""

from __future__ import annotations

import logging
import threading

from ..state import AppState

log = logging.getLogger(__name__)


def merke_verworfen(app, audio) -> None:
    """Funktion statt Methode: `_cancel_recording` läuft in Tests auf Attrappen."""
    app._verworfene_aufnahme = audio if audio is not None and len(audio) else None
    zeige = getattr(getattr(getattr(app, "window", None), "fuss", None), "zeige_verworfen", None)
    if zeige is not None:
        zeige(app._verworfene_aufnahme is not None)


class VerworfenMixin:
    def _doch_erkennen(self) -> None:
        audio, self._verworfene_aufnahme = getattr(self, "_verworfene_aufnahme", None), None
        self.window.fuss.zeige_verworfen(False)
        if audio is None:
            return
        log.info("Verworfene Aufnahme wird doch erkannt (%d Samples).", len(audio))
        self.bus.set_state(AppState.PROCESSING)
        threading.Thread(target=self._process, args=(audio,),
                         kwargs={"nur_ablage": True}, daemon=True).start()
