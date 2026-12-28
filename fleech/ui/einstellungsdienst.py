"""Speichern und anwenden, was an den Stationen eingestellt wird — ohne eigene Oberfläche.

Eine Station ändert `settings` und ruft `uebernimm(abschnitt)`: Das speichert sofort und sagt
der App (`on_changed`), welcher Teil neu gilt. Dazu die Rückrufe der App, die eine Station
zum Ausprobieren braucht: Mikrofone auflisten, Pille ziehen, Ton testen.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..i18n import tr
from . import autostart


class Einstellungsdienst(QObject):
    pille_in_arbeit = Signal(bool)     # „Pille bearbeiten“ läuft

    def __init__(self, settings, on_changed, list_microphones, test_hooks=None,
                 hotkey_capture_guard=None, on_clear_history=None, overlay_hooks=None,
                 wortprobe_fn=None, leistung_hooks=None):
        super().__init__()
        self.settings = settings
        self.on_changed = on_changed                      # callback(abschnitt)
        self.list_microphones = list_microphones
        self.test_hooks = test_hooks or {}                # „toast“, „sound“, „open_update“
        self.hotkey_capture_guard = hotkey_capture_guard  # (vorher, nachher) | None
        self.on_clear_history = on_clear_history          # fragt mit getipptem „Delete“ nach
        # „edit_toggle“: fn() → bool, „reset“: fn(), „apply_preset“: fn(platz)
        self.overlay_hooks = overlay_hooks or {}
        self.leistung_hooks = leistung_hooks or {}        # „freigaben“: fn() → Liste
        # fn(begriff, sekunden) → Probe. None = kein Mikrofonzugriff (Tests).
        self.wortprobe_fn = wortprobe_fn
        self.gescheitert = False                          # das letzte Speichern
        self._pille_offen = False

    # -- Speichern ---------------------------------------------------------------------

    def speichere(self) -> bool:
        """`is False` statt `not`: Ein Ersatz-`save()` ohne Rückgabe (Tests) gilt als
        gelungen."""
        self.gescheitert = self.settings.save() is False
        return not self.gescheitert

    def uebernimm(self, abschnitt: str) -> None:
        self.speichere()
        self.on_changed(abschnitt)

    def versuche_erneut(self) -> bool:
        """Nach einem Fehlschlag. Zieht auch den Autostart nach, falls er verschluckt wurde."""
        if autostart.is_autostart_enabled() != self.settings.general.autostart:
            setze_autostart(self.settings, self.settings.general.autostart)
        return self.speichere()

    # -- Pille -------------------------------------------------------------------------

    def schalte_pille_um(self) -> None:
        """„Pille bearbeiten“ an oder aus."""
        umschalten = self.overlay_hooks.get("edit_toggle")
        if umschalten is not None:
            self.setze_pille_in_arbeit(umschalten())

    def setze_pille_in_arbeit(self, an: bool) -> None:
        if an != self._pille_offen:
            self._pille_offen = an
            self.pille_in_arbeit.emit(an)


# -- Autostart ----------------------------------------------------------------------------


def setze_autostart(settings, an: bool) -> str:
    """Eintrag schreiben UND pruefen. Gibt die Warnung zurueck, "" = alles gut.

    Der WUNSCH des Nutzers wird immer gespeichert — auch wenn das Schreiben
    scheitert. Frueher wurde er hier auf den tatsaechlichen Zustand
    zurueckgesetzt; das war ein selbstverstaerkender Fehler: Beim naechsten
    Start sah der Abgleich „Wunsch = aus, Eintrag da" und LOESCHTE den Eintrag
    aktiv. Ein einmal fehlgeschlagener Schreibversuch schaltete den Autostart
    damit dauerhaft ab, ohne dass der Nutzer je etwas abgeschaltet haette.
    """
    settings.general.autostart = an
    autostart.set_autostart(an)
    return autostart_warnung(an)


def autostart_warnung(gewuenscht: bool) -> str:
    """Warum Fleech trotz Wunsch nicht mit dem Rechner startet; "" = es startet mit."""
    if gewuenscht and not autostart.is_autostart_enabled():
        return tr("Eintrag ließ sich nicht schreiben — vermutlich blockiert ein "
                  "Antivirus den Windows-Autostart. Die Einstellung bleibt gemerkt; "
                  "Fleech versucht es bei jedem Start erneut.")
    if gewuenscht and autostart.blocked_by_system():
        # Eintrag da, aber im Task-Manager deaktiviert — Windows ignoriert ihn.
        return tr("Der Eintrag existiert, ist aber im Task-Manager unter „Autostart“ "
                  "deaktiviert — deshalb startet Fleech nicht mit. Dort wieder "
                  "aktivieren.")
    return ""
