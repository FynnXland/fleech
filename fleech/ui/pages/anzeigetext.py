"""Zahlen und Datumsangaben im Format der Oberflächensprache (6.6.0).

Home, Insights und die Bestandszeile zeigen Stückzahlen und Kalendertage. Deutsch
schreibt 74.245 und 03.11.2026, Englisch 74,245 und Nov 3, 2026. Profilnamen und
Gründe übersetzen ihre eigenen Module (`profiles.anzeigename`, `gruende.anzeige`).

Kein Qt: reine Formatierung, ohne Fenster prüfbar.
"""

from __future__ import annotations

import datetime as _dt

from ... import i18n
from ...i18n import N_, tr

# Englische Monatskürzel. Deutsch bleibt beim gewohnten 03.11.2026.
_MONATE_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def ganzzahl(n: int) -> str:
    """Stückzahl mit Tausendertrenner der Oberfläche: 74.245 / 74,245."""
    text = f"{int(n):,}"
    return text.replace(",", ".") if i18n.aktuell() == "de" else text


def datum(tag: _dt.date) -> str:
    """Kalendertag: „03.11.2026“ / „Nov 3, 2026“."""
    if i18n.aktuell() == "de":
        return tag.strftime("%d.%m.%Y")
    return f"{_MONATE_EN[tag.month - 1]} {tag.day}, {tag.year}"


def tag_kurz(tag: _dt.date) -> str:
    """Für eine Achse: „03.11.“ / „Nov 3“."""
    return (tag.strftime("%d.%m.") if i18n.aktuell() == "de"
            else f"{_MONATE_EN[tag.month - 1]} {tag.day}")


def dauer(sekunden: float) -> str:
    """„0:07", „9:00", „1:02:05"."""
    s = max(0, round(float(sekunden or 0)))
    std, s = divmod(s, 3600)
    return f"{std}:{s // 60:02d}:{s % 60:02d}" if std else f"{s // 60}:{s % 60:02d}"


def modelle(eintrag: dict) -> str:
    """„KI gemma4:e2b · Erkennung large-v3-turbo"; leer, wo nichts bekannt ist
    (keine KI im Spiel, Diktat von vor 6.4.0 bzw. 6.6.8)."""
    ki = str(eintrag.get("ki_modell") or "")
    stt = str(eintrag.get("stt_modell") or "").rsplit("/", 1)[-1]
    return " · ".join(t for t in (tr("KI {modell}", modell=ki) if ki else "",
                                  tr("Erkennung {modell}", modell=stt) if stt else "") if t)


# Nur umformulierende Formate tragen einen Namen; „Diktat" waere in jeder Zeile Laerm.
_FORMATE = {"email": N_("E-Mail"), "summary": N_("Stichpunkte"), "prompt": N_("KI-Prompt"),
            "command": N_("Befehl"), "math": N_("Formeln"), "math_mix": N_("Formeln")}


def formatname(eintrag: dict) -> str:
    name = _FORMATE.get(str(eintrag.get("mode") or ""), "")
    return tr(name) if name else ""
