"""Seite „Allgemein" — Start mit Windows, Sprache der Oberflaeche, Updates, Name."""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit, QPushButton

from ... import i18n
from ...i18n import tr
from .. import autostart
from ..theme import FEHLER, FS_KLEIN, style_button
from . import advanced
from .common import hint
from .mehr import angleichen, bereich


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


def build(panel) -> None:
    s = panel.settings
    seite, form = panel._page()
    form.addRow(hint(tr("Start mit Windows, Sprache der Fenster und Updates.")))
    mehr = bereich(seite, form)
    _oberflaeche(panel, form)
    panel._autostart_cb = auto = panel._check(
        form, tr("Autostart mit Windows"), autostart.is_autostart_enabled(), "general",
        lambda v: setattr(s.general, "autostart", v),
        tr("Startet Fleech automatisch beim Windows-Anmelden."),
    )
    panel._autostart_warn = hint("")
    panel._autostart_warn.setStyleSheet(f"color: {FEHLER}; font-size: {FS_KLEIN}pt;")
    panel._autostart_warn.hide()
    form.addRow("", panel._autostart_warn)
    auto.toggled.connect(panel._apply_autostart)

    name = QLineEdit(s.general.display_name)
    name.setPlaceholderText(tr("leer = Windows-Benutzername"))
    name.editingFinished.connect(
        lambda: (setattr(s.general, "display_name", name.text().strip()),
                 panel._changed("general"))
    )
    label_w, _ = panel._row_label(
        tr("Anzeigename"),
        tr("Die Unterschrift unter Diktaten "
           "im Format „E-Mail“. Leer heißt: die Mail endet mit der Grußformel, "
           "ohne Namen (ein geratener Name unter einer Mail wäre schlimmer)."))
    mehr.addRow(label_w, name)
    onboarding_btn = style_button(QPushButton(tr("Einführung erneut zeigen")))
    onboarding_btn.clicked.connect(panel._show_onboarding)
    label_w, _ = panel._row_label(
        tr("Einführung"), tr("Der Erststart-Rundgang: Mikrofon, Bedienung, Modi."))
    mehr.addRow(label_w, onboarding_btn)

    cards_btn = style_button(QPushButton(tr("Alles wieder einblenden")))
    cards_btn.clicked.connect(panel._restore_cards)
    label_w, _ = panel._row_label(
        tr("Ausgeblendetes"),
        tr("Bereiche in Verlauf und Statistik blendest du per Rechtsklick "
           "aus. Dieser Knopf holt alle zurück."))
    mehr.addRow(label_w, cards_btn)
    panel._cards_hint = hint("")
    mehr.addRow("", panel._cards_hint)
    advanced.updates(panel, form, mehr)
    angleichen(form, mehr)


def _oberflaeche(panel, form) -> None:
    """Sprache der Oberfläche (6.6.0). Wirkt nach einem Neustart — den bietet
    die Zeile direkt an, statt ihn dem Nutzer zu überlassen."""
    s = panel.settings
    hinweis = hint(tr("Wird nach einem Neustart übernommen."))
    knopf = style_button(QPushButton(tr("Jetzt neu starten")))
    knopf.clicked.connect(lambda: panel._on_changed("neustart"))

    def gewaehlt(wert: str) -> None:
        s.general.ui_language = wert
        anders = i18n.aufloesen(wert) != i18n.aktuell()
        hinweis.setHidden(not anders)
        knopf.setHidden(not anders)

    # Sprachnamen stehen in ihrer eigenen Sprache — wer die andere sucht, liest sie so.
    panel._combo(
        form, tr("Sprache der Oberfläche"),
        [("auto", tr("Systemsprache")), ("de", "Deutsch"), ("en", "English")],
        s.general.ui_language, "general", gewaehlt,
        hint_text=tr("Sprache von Fenstern, Menüs und Meldungen. „Systemsprache“ "
                     "folgt der Anzeigesprache des Betriebssystems."),
    )
    form.addRow("", hinweis)
    form.addRow("", knopf)
    hinweis.hide()
    knopf.hide()
