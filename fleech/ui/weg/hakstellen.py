"""Zu jedem Grund, aus dem ein Diktat nicht glatt lief, die Einstellung, die daran etwas ändert.

Nur wo es wirklich eine gibt. Hat Fleech einen Wortsalat entfernt oder hast du die KI selbst
übersprungen, steht der Grund ohne Knopf da. Ohne Qt.
"""

from __future__ import annotations

from typing import NamedTuple

from ... import gruende as g
from ...i18n import N_


class Abhilfe(NamedTuple):
    knopf: str
    einstellung: str         # Schlüssel in `verzeichnis.EINSTELLUNGEN`
    wort: str = ""           # Name des Bedienelements, wenn der Satz mehrere hat


_AUSWEICHEN = Abhilfe(N_("Ausweichen einstellen"), "ausweichen")
_EINGRIFF = Abhilfe(N_("Eingriff ändern"), "wer_formt", N_("Eingriffsgrad"))
_FORMELN = Abhilfe(N_("Formeln einstellen"), "formeln")

ABHILFE = {
    g.KI_GELADEN: Abhilfe(N_("Länger bereithalten"), "bereitschaft"),
    g.OLLAMA: _AUSWEICHEN,
    g.OLLAMA_FEHLER: _AUSWEICHEN,
    g.KI_FRIST: _AUSWEICHEN,
    g.AUSGEWICHEN: _AUSWEICHEN,
    g.KI_DIENST: Abhilfe(N_("KI testen"), "ki_test"),
    g.KI_SCHLUESSEL: Abhilfe(N_("Schlüssel prüfen"), "schluessel"),
    g.KI_KONTINGENT: Abhilfe(N_("Andere KI wählen"), "wer_formt", N_("Anbieter")),
    g.UMFORMULIERT: _EINGRIFF,
    g.AUSLASSUNG: _EINGRIFF,
    g.FORMEL_UNPLAUSIBEL: _FORMELN,
    g.FORMEL_MARKER: _FORMELN,
    g.BEFEHL_GESCHEITERT: Abhilfe(N_("Rufwort ändern"), "befehle", N_("Rufwort")),
    g.FREMDE_SCHRIFT: Abhilfe(N_("Sprache einstellen"), "sprache", N_("Diktiersprache")),
}
