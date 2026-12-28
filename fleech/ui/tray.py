"""System-Tray: Status-Icon (idle/listening/processing/error), Tooltip, Menue."""

from __future__ import annotations

import logging

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..i18n import N_, tr
from .marke import zeichen_pixmap
from .state import AppState
from .theme import AUFNAHME, FEHLER_SYMBOL, TRAY_ARBEIT, TRAY_RUHE

log = logging.getLogger(__name__)

_STATE_COLOR = {
    AppState.IDLE: TRAY_RUHE,
    AppState.LISTENING: AUFNAHME,
    AppState.PROCESSING: TRAY_ARBEIT,
    AppState.ERROR: FEHLER_SYMBOL,
}
_STATE_TOOLTIP = {
    AppState.IDLE: N_("Fleech — bereit"),
    AppState.LISTENING: N_("Fleech — Aufnahme läuft"),
    AppState.PROCESSING: N_("Fleech — verarbeite Diktat"),
    AppState.ERROR: N_("Fleech — Fehler (Log prüfen)"),
}


def _make_icon(color: str) -> QIcon:
    """Das Fleech-Zeichen in Status-Farbe, zur Laufzeit gemalt (keine Assets).

    Je Groesse eigens gezeichnet: In der Taskleiste stehen 16 bis 24 px, dort traegt nur
    die Fassung mit weniger und breiteren Strichen."""
    icon = QIcon()
    for groesse in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(zeichen_pixmap(color, groesse, rand=0.06))
    return icon


class TrayController:
    """Kapselt QSystemTrayIcon; Aktionen werden als Callbacks injiziert."""

    def __init__(self, actions: dict):
        """actions: toggle_recording, toggle_overlay, open_settings, reload, quit;
        optional: open_home, open_update, redo_last, save_last_wav (die beiden
        letzten = die letzte Aufnahme, V-15)."""
        self._icons = {state: _make_icon(color) for state, color in _STATE_COLOR.items()}
        self.tray = QSystemTrayIcon(self._icons[AppState.IDLE])
        self.tray.setToolTip(tr(_STATE_TOOLTIP[AppState.IDLE]))
        menu = QMenu()
        # Update-Eintrag: erst sichtbar, wenn wirklich eine neue Version bereitliegt.
        # Er ist der Weg, der auch dann funktioniert, wenn der Nutzer alle Toasts
        # abgeschaltet hat — sonst waere ein Update unsichtbar.
        self._update_action = QAction(tr("Update installieren …"))
        self._update_action.setVisible(False)
        if actions.get("open_update"):
            self._update_action.triggered.connect(actions["open_update"])
        self._record_action = QAction(tr("Aufnahme starten"))
        self._record_action.triggered.connect(actions["toggle_recording"])
        self._overlay_action = QAction(tr("Pille ein/aus"))
        self._overlay_action.triggered.connect(actions["toggle_overlay"])
        # Der Freihand-Schnellschalter ist mit der Freihand-Oberflaeche in 5.11.0
        # entfallen: Er meldete einen Zustand („Freihand: an"), den der stillgelegte
        # Modus gar nicht mehr einnehmen kann (Befund E-8).
        # Die letzte Aufnahme (V-15): Rund jede achte Aufnahme lieferte ein leeres
        # Transkript, und danach war der Ton weg — „nochmal erkennen" hiess
        # „nochmal sprechen". Beide Eintraege bleiben immer anklickbar; ob etwas
        # im Speicher liegt, meldet die Pille beim Klick. Grund: Der Zustand
        # aendert sich im Worker-Thread, und ein QAction von dort umzuschalten
        # waere ein Griff an ein Qt-Objekt aus dem falschen Thread.
        self._wieder_actions = []
        for schluessel, text, tipp in (
            ("redo_last", tr("Letzte Aufnahme noch einmal erkennen"),
             tr("Schickt den zuletzt aufgenommenen Ton noch einmal durch die "
                "Erkennung — nützlich nach einem leeren oder falschen Ergebnis.")),
            ("save_last_wav", tr("Letzte Aufnahme als WAV sichern …"),
             tr("Speichert den zuletzt aufgenommenen Ton als Datei.")),
        ):
            if not actions.get(schluessel):
                continue
            a = QAction(text)
            a.setToolTip(
                tipp + " " + tr(
                    "Hinweis: Die letzte Aufnahme liegt bis zur nächsten "
                    "im Arbeitsspeicher — auf die Festplatte kommt sie nur, wenn du "
                    "sie hier ausdrücklich sicherst.")
            )
            a.triggered.connect(actions[schluessel])
            self._wieder_actions.append(a)
        settings_action = QAction(tr("Einstellungen …"))
        settings_action.triggered.connect(actions["open_settings"])
        reload_action = QAction(tr("Neu laden"))
        reload_action.triggered.connect(actions["reload"])
        quit_action = QAction(tr("Beenden"))
        quit_action.triggered.connect(actions["quit"])
        for a in (self._record_action, self._overlay_action):
            menu.addAction(a)
        if self._wieder_actions:
            menu.addSeparator()
            for a in self._wieder_actions:
                menu.addAction(a)
        menu.addSeparator()
        menu.addAction(settings_action)
        menu.addSeparator()
        menu.addAction(self._update_action)
        menu.addAction(reload_action)
        menu.addAction(quit_action)
        self._menu = menu
        self._actions = [self._record_action, self._overlay_action, settings_action,
                         self._update_action, reload_action,
                         quit_action, *self._wieder_actions]  # Referenzen halten (GC!)
        self.tray.setContextMenu(menu)

        # Linksklick: Hauptfenster (Home); Rechtsklick macht Qt selbst (Menue).
        open_main = actions.get("open_home", actions["open_settings"])
        self.tray.activated.connect(
            lambda reason: open_main() if reason == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()

    def set_state(self, state: AppState) -> None:
        self.tray.setIcon(self._icons[state])
        self.tray.setToolTip(tr(_STATE_TOOLTIP[state]))
        self._record_action.setText(
            tr("Aufnahme stoppen") if state is AppState.LISTENING else tr("Aufnahme starten")
        )

    def show_update(self, version: str, bereit: bool) -> None:
        """Update-Eintrag im Menue ein-/ausblenden. bereit = schon geladen."""
        self._update_action.setText(
            tr("Update {version} installieren …", version=version) if bereit
            else tr("Update {version} laden …", version=version)
        )
        self._update_action.setVisible(bool(version))

    def notify(self, title: str, message: str) -> None:
        self.tray.showMessage(title, message, QSystemTrayIcon.Information, 4000)
