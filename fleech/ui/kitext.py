"""Wohin der Text bei welcher Wahl der KI geht: je Wahl ein Satz und seine Farbe.

Die Einführung und die Station Format sagen dasselbe. Eine Entscheidung über den Datenschutz
steht immer offen da und nie nur in einem Tooltip.
"""

from __future__ import annotations

from ..i18n import tr
from ..llm.providers import AUS, EIGENER, OLLAMA, anbieter
from .theme import ERFOLG, FS_KLEIN, FS_TEXT, MUTED, WARNUNG

_GRAU = f"color: {MUTED}; font-size: {FS_KLEIN}pt;"
_GRUEN = f"color: {ERFOLG}; font-size: {FS_KLEIN}pt;"
_GELB = f"color: {WARNUNG}; font-size: {FS_TEXT}pt;"


def datenschutz_satz(ident: str) -> tuple[str, str]:
    """(Satz, Stil) — wohin geht der Text bei dieser Wahl?"""
    eintrag = anbieter(ident)
    if eintrag.id == OLLAMA:
        return (tr("Alles bleibt auf diesem Rechner — kein Konto, keine Kosten."), _GRUEN)
    if eintrag.id == AUS:
        return (tr("Nur Spracherkennung: Füllwörter wie „äh“ entfernt Fleech weiterhin, "
                   "aber keine KI glättet den Text. Befehle mit dem Rufwort und Formate wie "
                   "E-Mail oder KI-Prompt ruhen."), _GRAU)
    ziel = tr("deinen eigenen Server") if eintrag.id == EIGENER else tr(eintrag.name)
    return (tr("Dein diktierter Text — nicht die Tonaufnahme — wird zum Bereinigen an "
               "{ziel} gesendet und dort nach dessen Bedingungen verarbeitet. Die "
               "Kosten rechnet der Anbieter über deinen Schlüssel ab (pro Diktat "
               "meist Bruchteile eines Cents).", ziel=ziel), _GELB)
