"""Technische Zeilen, je Thema bei ihrer Seite, jeweils unter „Mehr Optionen":

* `updates`   → „Allgemein" (Version, Update-Pruefung, Update-Quelle; Wayland-Hinweis oben)
* `erkennung` → „Diktieren" (Modell der Spracherkennung)
* `protokoll` → „Datenschutz" (Debug-Protokoll, Diktattexte im Protokoll)

Die Widget-Bauer (`panel._combo`, ...) bleiben im Panel.
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from ...i18n import N_, tr
from .common import hint, uebersetzt
from ..theme import FS_KLEIN, FS_UNTERTITEL, MUTED, WARNUNG


ERKENNUNG_HILFE = {
    "standard": N_("Whisper turbo — kennt dein Wörterbuch schon beim Zuhören."),
    "nano": N_("Cohere Transcribe 2 Nano: im Test schneller und genauer, "
               "braucht weniger Grafikspeicher und läuft auch ohne Grafikkarte. "
               "Dein Wörterbuch wirkt nur über Ersetzungen („falsch => richtig“), "
               "nicht schon beim Zuhören. Einmaliger Download, 0,5 GB."),
    "deutsch": N_("Dasselbe Modell, auf deutsche Sprache nachtrainiert: im "
                  "Test weniger Fehler und keine erfundenen Schlusssätze. "
                  "Einmaliger Download, 1,6 GB. Für englische Diktate "
                  "„Standard“ wählen."),
}


def wayland_hinweis() -> str:
    """Wayland ehrlich benennen, statt Funktionen still ausfallen zu lassen; sonst ""."""
    from ...platformpaths import WAYLAND_LIMITS, session_kind

    if session_kind() != "wayland":
        return ""
    return tr("Wayland erkannt — folgende Funktionen sind hier eingeschränkt:\n"
              "{limits}\nUnter einer X11-Sitzung laufen sie vollständig.",
              limits="\n".join(f"• {tr(t)}" for t in WAYLAND_LIMITS))


def suchergebnis(ergebnis: dict) -> str:
    """Was die Suche nach Updates ergab, in einem Satz."""
    status = ergebnis["status"]
    if status == "update_available":
        return tr("Update {version} verfügbar.", version=ergebnis["latest"])
    if status == "up_to_date":
        return tr("Aktuell.")
    if status == "no_release":
        return tr("Noch keine Veröffentlichung vorhanden.")
    return tr("Fehlgeschlagen: {meldung}", meldung=ergebnis.get("message", "")[:60])


def updates(panel, form, mehr) -> None:
    """Version und Updates nach `mehr`; unter Wayland ein Hinweis nach `form`."""
    s = panel.settings
    if text := wayland_hinweis():
        warn = hint(text)
        warn.setStyleSheet(f"color: {WARNUNG}; font-size: {FS_KLEIN}pt;")
        label_w, _ = panel._row_label(
            tr("Sitzung"), tr("Plattform-Einschränkungen der aktuellen Sitzungsart."))
        form.addRow(label_w, warn)

    from ...version import version_string

    version_label = QLabel(f"Fleech {version_string()}")
    version_label.setStyleSheet(f"font-size: {FS_UNTERTITEL}pt; font-weight: 600;")
    mehr.addRow(tr("Version"), version_label)

    update_row = QWidget()
    urow = QHBoxLayout(update_row)
    urow.setContentsMargins(0, 0, 0, 0)
    check_btn = QPushButton(tr("Nach Updates suchen"))
    panel._update_status = QLabel("")
    panel._update_status.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
    check_btn.clicked.connect(panel._check_updates)
    urow.addWidget(check_btn)
    urow.addWidget(panel._update_status, 1)
    label_w, _ = panel._row_label(tr("Updates"), tr("Manuell nach einer neuen Version suchen."))
    mehr.addRow(label_w, update_row)

    panel._check(mehr, tr("Automatisch nach Updates suchen"), s.advanced.auto_update_check,
                 "advanced", lambda v: setattr(s.advanced, "auto_update_check", v),
                 tr("Beim Start und danach täglich. Gefunden wird nur geprüft und "
                    "gemeldet — installiert wird nie ohne Klick."))
    panel._check(mehr, tr("Updates im Hintergrund laden"),
                 s.advanced.auto_update_download, "advanced",
                 lambda v: setattr(s.advanced, "auto_update_download", v),
                 tr("Lädt die neue Version gleich herunter (mit Prüfsummen-Kontrolle), "
                    "damit die Installation später nur einen Klick braucht."))

    feed = QLineEdit(s.advanced.update_feed_url)
    feed.setPlaceholderText(tr("(leer) GitHub-Releases des Projekts"))
    feed.editingFinished.connect(
        lambda: (setattr(s.advanced, "update_feed_url", feed.text().strip()),
                 panel._changed("advanced"))
    )
    label_w, _ = panel._row_label(
        tr("Update-Quelle"),
        tr("Leer = GitHub-Releases des Projekts. Eine eigene HTTPS-Adresse muss auf "
           "einen JSON-Feed mit „version\", „url\" und „sha256\" zeigen."))
    mehr.addRow(label_w, feed)


def erkennung(panel, mehr) -> None:
    """Welches Modell zuhoert."""
    s = panel.settings
    panel._combo(
        mehr, tr("Spracherkennung"),
        [("standard", tr("Whisper (Standard)")),
         ("nano", tr("Nano (neu, sparsam)")),
         ("deutsch", tr("Whisper, Deutsch-optimiert"))],
        s.advanced.stt_modell, "stt_modell",
        lambda v: setattr(s.advanced, "stt_modell", v),
        help_map=uebersetzt(ERKENNUNG_HILFE),
    )


def protokoll(panel, mehr) -> None:
    """Debug-Protokoll und Diktattexte im Protokoll nach `mehr`."""
    s = panel.settings
    from ...usersettings import SETTINGS_DIR

    panel._check(mehr, tr("Debug-Logging"), s.advanced.debug_logging, "advanced",
                 lambda v: setattr(s.advanced, "debug_logging", v),
                 tr("Ausführliches Protokoll in {pfad} — greift ab dem nächsten "
                    "Start von Fleech.", pfad=SETTINGS_DIR / "fleech.log"))
    panel._check(mehr, tr("Diktattexte ins Protokoll"), s.advanced.protokoll_inhalte,
                 "datenschutz", lambda v: setattr(s.advanced, "protokoll_inhalte", v),
                 tr("Nur zur Fehlersuche: Schreibt erkannten und eingefügten Text "
                    "unverschlüsselt in fleech.log. Normalerweise steht dort nur, wie "
                    "viele Wörter es waren. Danach wieder ausschalten."))
