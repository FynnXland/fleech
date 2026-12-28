"""Seite „Datenschutz" — was Fleech speichert, wie es geschuetzt ist, wie man es loescht.

Bis 6.4 standen diese Zeilen auf „Allgemein" (Verlauf, Aufbewahrung,
Verschluesselung) und „Advanced" (Protokoll). Seit 6.5.0 eine eigene Seite: Wer
wissen will, was auf der Platte liegt, soll an einer Stelle suchen. Oben Verlauf,
Aufbewahrung, Wiederherstellungscode und Loeschen; das Protokoll unter
„Mehr Optionen" (`advanced.protokoll`).
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QPushButton

from ...i18n import N_, tr
from ..theme import FS_KLEIN, WARNUNG, style_button
from . import advanced
from .common import hint
from .mehr import angleichen, bereich

# 0 = unbegrenzt. Die Vorgabe (90) steht in GeneralSettings/history.
AUFBEWAHRUNG = [(30, N_("30 Tage")), (90, N_("90 Tage")), (180, N_("180 Tage")),
                (365, N_("1 Jahr")), (0, N_("Unbegrenzt"))]

CODE_ZWECK = N_("Der Code öffnet deine Daten, falls das Windows-Konto verloren geht "
                "(Neuinstallation, neuer Rechner). Ohne ihn sind sie dann nicht mehr lesbar.")
CODE_OFFEN = N_("Noch nicht notiert. Ohne Code sind die Daten nach einer Neuinstallation weg.")


def tresor_zeile() -> str:
    """Ein Satz: was verschluesselt ist und wo der Schluessel liegt."""
    try:
        from ...tresor import schluessel

        return tr("Verlauf, gelerntes Vokabular und Einstellungen liegen verschlüsselt "
                  "(AES-256); der Schlüssel ist {ort}.",
                  ort=tr(schluessel.ablage().beschreibung()))
    except Exception:
        return tr("Verschlüsselung: Status nicht abrufbar.")


def build(panel) -> None:
    s = panel.settings
    seite, form = panel._page()
    form.addRow(hint(
        tr("Was Fleech speichert, wie es geschützt ist — und wie du es löschst.")
    ))
    mehr = bereich(seite, form)
    panel._check(form, tr("Diktat-Verlauf speichern"), s.general.save_history, "general",
                 lambda v: setattr(s.general, "save_history", v),
                 tr("Speichert Diktate lokal für Verlauf und Statistik — keine Cloud, "
                    "verschlüsselt auf der Platte."))
    _verschluesselung(panel, form)
    clear_btn = style_button(QPushButton(tr("Verlauf löschen …")), "danger")
    clear_btn.clicked.connect(lambda: (panel._on_clear_history or (lambda: None))())
    label_w, _ = panel._row_label(
        tr("Verlauf"), tr("Löscht alle Diktate endgültig — dazu „Delete“ eintippen."))
    form.addRow(label_w, clear_btn)
    _tonaufnahmen(panel, mehr)
    advanced.protokoll(panel, mehr)
    angleichen(form, mehr)


def ton_bestand(anzahl: int, groesse: int) -> str:
    """„12 Aufnahmen · 9,4 MB" — ohne Qt pruefbar."""
    if not anzahl:
        return tr("Keine Aufnahmen gespeichert.")
    from ..pages.verlaufbestand import groesse_text

    return (tr("{n} Aufnahme", n=anzahl) if anzahl == 1 else tr("{n} Aufnahmen", n=anzahl)
            ) + " · " + groesse_text(groesse)


def _tonaufnahmen(panel, mehr) -> None:
    """Schalter und Loeschknopf fuer die Aufnahmen (`tonarchiv.py`), Vorgabe aus."""
    s = panel.settings
    panel._check(mehr, tr("Tonaufnahmen speichern"), s.general.ton_speichern, "general",
                 lambda v: setattr(s.general, "ton_speichern", v),
                 tr("Hebt zu jedem Diktat im Verlauf auch den Ton auf, etwa um später "
                    "andere Erkennungsmodelle an deiner Stimme zu testen. Nur auf diesem "
                    "Rechner, verschlüsselt, höchstens 5 GB. Löschst du ein Diktat oder "
                    "läuft es ab, geht der Ton mit. Ausschalten behält Vorhandenes."))
    knopf = style_button(QPushButton(tr("Aufnahmen löschen …")), "danger")
    stand = hint(aufnahmen_bestand())
    label_w, _ = panel._row_label(
        tr("Tonaufnahmen"), tr("Löscht nur die Aufnahmen. Die Texte im Verlauf bleiben."))
    mehr.addRow(label_w, knopf)
    mehr.addRow("", stand)

    knopf.clicked.connect(lambda: stand.setText(loesche_aufnahmen(knopf.window())))


def aufnahmen_bestand() -> str:
    from ...tonarchiv import TonArchiv

    return ton_bestand(*TonArchiv().bestand())


def loesche_aufnahmen(fenster) -> str:
    """Nachfragen und loeschen. Gibt den Bestand danach zurueck."""
    from ...tonarchiv import TonArchiv

    archiv = TonArchiv()
    anzahl, groesse = archiv.bestand()
    if anzahl and QMessageBox.question(
            fenster, tr("Aufnahmen löschen"),
            tr("{bestand} endgültig löschen? Die Texte im Verlauf bleiben.",
               bestand=ton_bestand(anzahl, groesse))) == QMessageBox.Yes:
        archiv.leere()
    return aufnahmen_bestand()


def _verschluesselung(panel, form) -> None:
    """Aufbewahrung, Wiederherstellungscode und der Hinweis, solange er fehlt."""
    s = panel.settings
    panel._combo(
        form, tr("Verlauf aufbewahren"), [(w, tr(t)) for w, t in AUFBEWAHRUNG],
        s.general.verlauf_tage if s.general.verlauf_tage in dict(AUFBEWAHRUNG) else 90,
        "datenschutz", lambda v: setattr(s.general, "verlauf_tage", int(v)),
        hint_text=tr("Ältere Diktate löscht Fleech automatisch. Die Zahlen für "
                     "die Statistik (Serie, Wörter) bleiben erhalten, Text, App und "
                     "Fenstertitel nicht."))
    code_btn = style_button(QPushButton(tr("Wiederherstellungscode …")))
    label_w, _ = panel._row_label(
        tr("Verschlüsselung"),
        tresor_zeile() + " " + tr(CODE_ZWECK))
    form.addRow(label_w, code_btn)
    panel._code_offen = hint(tr(CODE_OFFEN))
    panel._code_offen.setStyleSheet(f"color: {WARNUNG}; font-size: {FS_KLEIN}pt;")
    form.addRow("", panel._code_offen)
    if s.general.wiederherstellung_notiert:
        panel._code_offen.hide()

    _hinweis = panel._code_offen
    code_btn.clicked.connect(lambda: _hinweis.setHidden(zeige_code(s, code_btn.window())))


def zeige_code(settings, fenster) -> bool:
    """Den Wiederherstellungscode zeigen. True = er ist notiert, jetzt oder schon frueher."""
    from ..tresordialoge import CodeDialog

    def notiert() -> None:
        settings.general.wiederherstellung_notiert = True
        settings.save()

    CodeDialog(fenster, on_notiert=notiert).exec()
    return settings.general.wiederherstellung_notiert
