"""Formate in eine Datei sichern und daraus einlesen: die Dialoge dazu.

Seite „Formate“ und Station Format benutzen dieselben. Was in der Datei steht und wie sie
übernommen wird, entscheidet `fleech/profilexport.py`.
"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import QFileDialog, QMessageBox

from ..i18n import tr
from ..profiles import anzeigename
from ..profilexport import export_daten, importiere, lies, namenskonflikte, schreibe

log = logging.getLogger(__name__)


def sichere(settings, fenster) -> None:
    pfad, _filter = QFileDialog.getSaveFileName(
        fenster, tr("Formate exportieren"), "fleech-formate.json", tr("Fleech-Formate (*.json)"))
    if not pfad:
        return
    try:
        schreibe(pfad, export_daten(settings))
    except Exception as fehler:
        log.exception("Profil-Export fehlgeschlagen: %s", pfad)
        QMessageBox.warning(fenster, tr("Export fehlgeschlagen"), str(fehler))
        return
    log.info("Profile exportiert nach %s", pfad)
    QMessageBox.information(
        fenster, tr("Formate exportiert"),
        tr("{n} Formate stehen jetzt in\n{pfad}", n=len(settings.profiles.items), pfad=pfad))


def lies_ein(settings, fenster):
    """Übernimmt die gewählte Datei in `settings`, ohne zu speichern. None = abgebrochen."""
    pfad, _filter = QFileDialog.getOpenFileName(
        fenster, tr("Formate importieren"), "", tr("Fleech-Formate (*.json)"))
    if not pfad:
        return None
    try:
        daten = lies(pfad)
    except ValueError as fehler:
        QMessageBox.warning(fenster, tr("Import nicht möglich"), str(fehler))
        return None
    # Rückfrage nur bei echtem Konflikt: Wer nichts überschreibt, soll auch nicht gefragt
    # werden, sonst klickt man die Frage irgendwann blind weg.
    konflikte = namenskonflikte(settings, daten)
    ersetzen = bool(konflikte) and QMessageBox.question(
        fenster, tr("Gleichnamige Formate ersetzen?"),
        tr("Diese Formate gibt es hier schon:\n\n{liste}\n\n"
           "Ja = mit der Datei überschreiben.\n"
           "Nein = so lassen, nur die unbekannten ergänzen.",
           liste="\n".join(f"·  {anzeigename(n)}" for n in konflikte))) == QMessageBox.Yes
    return importiere(settings, daten, ersetzen)


def melde(bericht, fenster) -> None:
    QMessageBox.information(fenster, tr("Formate importiert"), bericht.satz())
