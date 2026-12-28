"""Welches Format jetzt gälte und warum, als ein Satz. Ohne Qt.

Dieselbe Reihenfolge wie beim Diktat: von Hand gewählt, dann die Zuordnung der App, dann
Standard.
"""

from __future__ import annotations

import sys
from pathlib import Path

from ...i18n import tr
from ...profiles import anzeigename as profilname
from ...profiles import geltendes, parse_app_rule

# Fenstertitel werden lang (ganze Dateipfade, ganze Chat-Eingaben). Fuer die Zeile
# reicht der Anfang — sie soll eine Zeile bleiben und nicht die halbe Seite fuellen.
_MAX_TITEL = 48


def ist_fleech_selbst(prozess: str) -> bool:
    """Ist das der eigene Prozess? Dann ist der Vordergrund nicht das Diktat-Ziel.

    Wer Fleech ansieht, hat es im Vordergrund — die Zeile zeigte sonst dauerhaft
    „Fleech.exe" statt der Anwendung, um die es geht."""
    name = (prozess or "").strip().lower()
    if not name:
        return False
    eigen = {"fleech.exe", Path(sys.executable).name.lower()}
    return name in eigen


def _kurz(titel: str) -> str:
    titel = " ".join((titel or "").split())
    if len(titel) <= _MAX_TITEL:
        return titel
    return titel[:_MAX_TITEL - 1].rstrip() + "…"


def jetzt_satz(settings, app: str, titel: str, app_name: str) -> str:
    """Was gälte und warum. Was das Format tut, steht beim Format selbst. Leer, solange
    Formate ausgeschaltet sind: Dann gilt überall dasselbe, und die Seite sagt es schon."""
    profil, regel, herkunft = geltendes(settings.profiles, app, titel)
    if herkunft == "aus":
        return ""
    if not app:
        return tr("Wechsle einmal zu einer anderen App und zurück, dann steht hier, welches "
                  "Format dort gilt und warum.")
    ziel = f"{app_name} ({tr('„{titel}“', titel=_kurz(titel))})" if titel else app_name
    if profil is None:
        return tr("Wenn du jetzt in {app} diktierst, gilt kein Format: Das von Hand gewählte "
                  "gibt es nicht mehr.", app=ziel) if herkunft == "verwaist" else ""
    werte = {"app": ziel, "format": profilname(str(profil.get("name", "") or "")) or tr("Format")}
    if herkunft == "hand":
        return tr("Wenn du jetzt in {app} diktierst, gilt {format}, weil du es von Hand gewählt "
                  "hast.", **werte)
    if not regel:
        return tr("Wenn du jetzt in {app} diktierst, gilt {format}, weil die App kein eigenes "
                  "Format hat.", **werte)
    bedingung = parse_app_rule(regel)[1]
    if bedingung:
        return tr("Wenn du jetzt in {app} diktierst, gilt {format}, weil „{titel}“ im "
                  "Fenstertitel steht.", titel=bedingung, **werte)
    return tr("Wenn du jetzt in {app} diktierst, gilt {format}, weil die App ihm zugeordnet "
              "ist.", **werte)
