"""Erkennungsmodell umstellen, ohne Neustart (Einstellung „Spracherkennung")."""

from __future__ import annotations

import logging
import threading

from ...i18n import N_, tr

log = logging.getLogger(__name__)

# Wahl → (Name, Größe für die Lade-Meldung)
MODELLE = {
    "standard": (N_("Whisper"), "1,6 GB"),
    "deutsch": (N_("Whisper, Deutsch-optimiert"), "1,6 GB"),
    "nano": (N_("Nano"), "0,5 GB"),
}


def _stecke_um(app, ziel: str) -> None:
    from ...stt import create_stt

    app.controller.stop_if_active()
    app.config.stt.model_size = ziel
    app.pipeline.stt = create_stt(app.config.stt)
    app._verwirf_vorschaumodell()


class ErkennungswahlMixin:
    def _wechsle_stt_modell(self) -> None:
        """Fehlt das Modell, wird es zuerst geladen; bis dahin erkennt das bisherige
        weiter. Erst wenn das neue vollständig da ist, wird umgesteckt — ein
        abgebrochener Download hinterlässt nie eine Erkennung, die nicht startet.
        """
        from ... import provisioning
        from ...stt.modellwahl import modell_fuer

        wahl = self.settings.advanced.stt_modell
        ziel = modell_fuer(wahl, self.config.stt.model_size)
        if ziel == self.config.stt.model_size:
            return
        if not self.settings.general.onboarding_done and self._einfuehrung_offen():
            # Die Einrichtungsseite laedt das Modell gleich und waermt danach auf.
            _stecke_um(self, ziel)
            return
        name, groesse = MODELLE.get(wahl, MODELLE["standard"])

        def lauf():
            if not provisioning.whisper_present(ziel):
                self.bus.hinweis.emit(tr("Lade Spracherkennung „{name}“ ({groesse}) …",
                                         name=tr(name), groesse=groesse))
                if not provisioning.ensure_whisper(ziel, on_progress=log.info):
                    self.bus.hinweis.emit(tr(
                        "Spracherkennung konnte nicht geladen werden — die bisherige "
                        "bleibt aktiv. Internetverbindung prüfen."))
                    return
            if modell_fuer(self.settings.advanced.stt_modell, ziel) != ziel:
                return                     # während des Ladens anders entschieden
            _stecke_um(self, ziel)
            self._warm_up_stt()
            log.info("Erkennungsmodell gewechselt: %s", ziel)
            self.bus.hinweis.emit(tr("Jetzt aktiv: Spracherkennung „{name}“.", name=tr(name)))

        threading.Thread(target=lauf, name="fleech-sttwechsel", daemon=True).start()

    def _verwirf_vorschaumodell(self) -> None:
        """Die Live-Vorschau hängt am alten Modell — die nächste Aufnahme baut sie neu."""
        self._stop_preview()
        self._preview = None
        self._preview_model = None
