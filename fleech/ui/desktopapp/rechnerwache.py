"""Ist Fleech für diesen Rechner zu schwer eingestellt? Dann etwas Leichteres vorschlagen.

Anlass (Nutzer, 2026-12-30): Bei einem Freund ruckelte nach dem Update der ganze Rechner. Was
passt, entscheidet `fleech/empfehlung.py`; hier steht nur, wann nachgesehen und gefragt wird:

  kurz nach dem Start und danach alle zehn Minuten, weil erst echte Diktate zeigen, wie lange
  es dauert — nie während eines Diktats, im Spiel oder während der Einführung;
  höchstens ein Fenster je Sitzung, und nie wieder für etwas, das jemand abgelehnt hat;
  auf Knopfdruck (Allgemein → „Rechner prüfen“) immer, auch wenn alles passt.
"""

from __future__ import annotations

import logging
from functools import partial

from ... import empfehlung as emp
from ...rechner import Tempo
from ..hintergrund import Hintergrund
from ..state import AppState

log = logging.getLogger(__name__)

_NACH_DEM_START_MS = 20_000       # dann sind die Modelle geladen und der Rechner wird ruhiger
_TAKT_MS = 10 * 60 * 1000


def merke(settings, befund) -> bool:
    """Den Befund in die Einstellungen legen; True = etwas ist neu."""
    r, vorher = settings.rechner, (settings.rechner.kennung, settings.rechner.gflops,
                                   settings.rechner.ki_threads)
    kennung = befund.rechner.kennung()
    if kennung != r.kennung:
        r.gflops = r.gb_s = 0.0
        r.abgelehnt = []               # anderer Rechner, neue Frage
    r.kennung = kennung
    if befund.tempo is not None:
        r.gflops, r.gb_s = befund.tempo.gflops, befund.tempo.gb_s
    r.ki_threads = emp.ki_threads(befund.rechner)
    return vorher != (r.kennung, r.gflops, r.ki_threads)


def gemerkt(settings) -> tuple:
    r = settings.rechner
    return r.kennung, Tempo(r.gflops, r.gb_s) if r.gflops else None


class RechnerMixin:
    _rechner_dialog = None
    _rechner_gezeigt = False      # je Sitzung einmal von selbst; der Knopf geht immer
    _rechner = None               # einmal je Sitzung gelesen: umgebaut wird im ausgeschalteten

    def _starte_rechnerwache(self) -> None:
        from PySide6.QtCore import QTimer

        self._rechner_bote = Hintergrund()
        self._rechner_bote.da.connect(self._rechner_geprueft)
        self._rechner_timer = QTimer()             # ohne Parent: `DesktopApp` ist kein QObject
        self._rechner_timer.setInterval(_TAKT_MS)
        self._rechner_timer.timeout.connect(self._pruefe_rechner)
        self._rechner_timer.start()
        QTimer.singleShot(_NACH_DEM_START_MS, self._pruefe_rechner)

    def _pruefe_rechner(self) -> None:
        if (not self.settings.general.onboarding_done or self._einfuehrung_offen()
                or self._was_gaming
                or self.bus.state in (AppState.LISTENING, AppState.PROCESSING)):
            return
        self._untersuche_rechner(versuche=1)

    def _untersuche_rechner(self, versuche: int) -> None:
        self._rechner_bote.starte(partial(
            emp.untersuche, gemerkt(self.settings), self._rechner, self.store.letzte_zeiten,
            self.config.llm_cleanup.model, self.config.stt.model_size, versuche),
            "fleech-rechner")

    def zeige_rechner(self) -> None:
        """Knopf auf der Seite Allgemein: nachsehen und das Ergebnis in jedem Fall zeigen."""
        self._oeffne_rechnerdialog()
        self._rechner_dialog.arbeitet()
        self._rechner_dialog.raise_()
        self._rechner_dialog.activateWindow()
        self._untersuche_rechner(versuche=4)

    def _oeffne_rechnerdialog(self) -> None:
        from ..rechnerdialog import RechnerDialog

        if self._rechner_dialog is None:
            self._rechner_dialog = RechnerDialog(self._stelle_leichter, self._lass_es_so)
        self._rechner_dialog.show()

    def _rechner_geprueft(self, befund) -> None:
        """UI-Thread."""
        if self._rechner is None:
            log.info("Rechner: %s | Tempo %s", befund.rechner, befund.tempo)
        self._rechner = befund.rechner
        if merke(self.settings, befund):
            self.settings.save()
            for endpunkt in self._llm_endpoints():
                endpunkt.num_thread = self.settings.rechner.ki_threads
        empf = emp.empfehle(befund.rechner, befund.tempo, befund.erfahrung)
        a = emp.aenderung(self.settings, empf, self.config.llm_cleanup.model,
                          emp.ohne_karte(befund.rechner))
        dialog = self._rechner_dialog
        if dialog is not None and dialog.isVisible():
            if dialog.wartet:
                dialog.zeige(befund.rechner, a, unklar=self._ki_lokal() and empf.ki is None
                             and befund.erfahrung.ki_flott is not True)
            return
        if (not a or self._rechner_gezeigt or a.schluessel() in self.settings.rechner.abgelehnt
                or self.bus.state in (AppState.LISTENING, AppState.PROCESSING)):
            return
        log.info("Rechner: Vorschlag %s (%s)", a, befund.erfahrung)
        self._rechner_gezeigt = True
        self._oeffne_rechnerdialog()
        dialog = self._rechner_dialog
        dialog.zeige(befund.rechner, a)

    def _stelle_leichter(self, a) -> None:
        log.info("Rechner: Vorschlag übernommen: %s", a)
        abschnitte = emp.uebernimm(self.settings, a)
        self.settings.save()
        for abschnitt in abschnitte:
            self._on_setting_changed(abschnitt)

    def _lass_es_so(self, a) -> None:
        if a.schluessel() not in self.settings.rechner.abgelehnt:
            self.settings.rechner.abgelehnt.append(a.schluessel())
            self.settings.save()
