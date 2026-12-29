"""Das letzte Diktat noch einmal einfuegen, dort wo der Cursor jetzt steht (7.11.0).

Anlass: Beim Diktieren war kein Textfeld angeklickt, der Text ging ins Leere. Bis dahin half
nur der Umweg ueber den Verlauf. Anders als „Rohtext einsetzen“ loescht dieser Weg nichts und
gilt ohne Zeitgrenze.
"""

from __future__ import annotations

import logging
import threading
import time

from ...i18n import tr

log = logging.getLogger(__name__)

# So lange darf die Tastenkombination gehalten werden, bevor Fleech aufgibt.
LOSLASSEN_S = 3.0


def warte_auf_loslassen(gedrueckt=None, frist_s: float = LOSLASSEN_S) -> bool:
    """Warten, bis keine Zusatztaste mehr gedrueckt ist: Mit gehaltenem Alt kaeme statt
    Strg+V in der Ziel-App Strg+Alt+V an. False = immer noch gehalten."""
    from ...hotkey import echte_modifier

    gedrueckt = gedrueckt or echte_modifier
    ende = time.monotonic() + frist_s
    while (tasten := gedrueckt()) != set():
        if tasten is None:            # keine Auskunft (Linux): ein ueblicher Tastendruck
            time.sleep(0.3)
            return True
        if time.monotonic() >= ende:
            return False
        time.sleep(0.02)
    return True


class LetztesDiktatMixin:
    def _letzter_text(self) -> str:
        """Aus dem Verlauf: So gelten Verbesserungen von Hand, ein geloeschtes Diktat bleibt
        weg, und es klappt auch nach einem Neustart. Ohne Verlauf aus dem Arbeitsspeicher."""
        if not self.settings.general.save_history:
            return getattr(self, "_zuletzt_geliefert", "") or ""
        eintraege = self.store.recent(1)
        return (eintraege[0].get("cleaned") or "") if eintraege else ""

    def _letztes_diktat_einfuegen(self) -> None:
        """Kommt aus dem pynput-Thread, deshalb laeuft alles Weitere im Worker."""
        if self._process_lock.locked():
            self.bus.hinweis.emit(tr("Ein Diktat läuft noch"))
            return
        threading.Thread(target=self._fuege_letztes_ein, name="fleech-letztes-diktat",
                         daemon=True).start()

    def _fuege_letztes_ein(self) -> None:
        try:
            with self._process_lock:          # nie parallel zu einem Diktat
                text = self._letzter_text()
                if not text:
                    self.bus.hinweis.emit(tr("Noch kein Diktat zum Einfügen"))
                    return
                if not warte_auf_loslassen():
                    self.bus.hinweis.emit(tr("Nicht eingefügt: Lass die Tasten los und "
                                             "drück sie noch einmal."))
                    return
                tracker = self.pipeline.tracker
                tracker.sync_window()
                self.pipeline.injector.fuege_am_cursor_ein(text)
                tracker.record_append(text)
                # „Rohtext einsetzen“ zaehlt Zeichen der vorigen Ausgabe zurueck.
                self._undo_candidate = None
        except Exception:
            log.exception("Letztes Diktat liess sich nicht einfuegen.")
            self.bus.hinweis.emit(tr("Einfügen fehlgeschlagen. Der Text steht im Verlauf.")
                                  if self.settings.general.save_history
                                  else tr("Einfügen fehlgeschlagen."))
            return
        log.info("Letztes Diktat noch einmal eingefuegt (%d Zeichen).", len(text))
        self.notifier.sound("commit")
