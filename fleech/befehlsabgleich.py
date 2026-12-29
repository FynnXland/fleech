"""Die Antwort des Modells auf einen gesprochenen Befehl gegen das abgleichen, was sicher
ist: Was vor dem Signalwort gesagt wurde und welcher Text schon dasteht.

Anlass (Messung 2026-12-29): gemma4:e2b schrieb den vorhandenen Text bei jedem Befehl
zusaetzlich nach `append_text`, er stand danach doppelt im Dokument; nur 7 von 20
Befehlen stimmten. Beide lokalen Modelle nennen ausserdem oft „letzter Satz“ und liefern
den ganzen Text. Beides laesst sich ohne Modell entscheiden, also entscheidet es hier.
"""

from __future__ import annotations

import logging
import re
from dataclasses import replace

from .commands import CommandResult, ist_uebersetzung, sounds_like_deletion
from .routing import text_before_trigger
from .textfilter import content_words, replacement_overlap

log = logging.getLogger(__name__)

# Ab diesem Anteil gemeinsamer Inhaltswoerter gilt ein Text als „derselbe".
_DERSELBE = 0.6
# „Lösch den letzten Satz“ braucht kein Modell. Beide lokalen liefern hier gern den
# restlichen Text statt eines leeren Feldes.
_LOESCH_LETZTEN = re.compile(
    r"\b(?:lösche?|loesche?|entferne?|streiche?)\b(?:\s+\w+){0,3}?\s+letzten\s+(satz|absatz)\W*$",
    re.IGNORECASE)
_TEILBEREICHE = ("last_sentence", "last_paragraph", "dictated")


def gleiche_ab(cmd: CommandResult, raw: str, trigger_word: str, tracker,
               kontext: str) -> CommandResult | None:
    """Berichtigter Befehl; None = nicht zu retten, der Aufrufer bereinigt nur den
    Teil vor dem Signalwort (dabei geht nichts verloren).

    `kontext`: der Ausschnitt des Dokuments, den das Modell gesehen hat."""
    davor = text_before_trigger(raw, trigger_word)
    if davor.strip() == raw.strip():
        return cmd                         # kein Signalwort: alles ist Diktat
    if davor:
        return _mit_neuem_text(cmd, davor, kontext, ist_uebersetzung(raw))
    loeschen = _LOESCH_LETZTEN.search(raw)
    if loeschen:
        return CommandResult(replace_scope="last_sentence" if loeschen[1].lower() == "satz"
                             else "last_paragraph")
    return _nur_anweisung(cmd, raw, tracker, kontext)


def _mit_neuem_text(cmd: CommandResult, davor: str, kontext: str,
                    uebersetzt: bool) -> CommandResult | None:
    if cmd.replace_scope == "none":
        return replace(cmd, append_text=cmd.append_text
                       if _enthaelt(cmd.append_text, davor) else davor)
    if not _enthaelt(cmd.append_text, davor):
        cmd = replace(cmd, append_text=davor)
    if (cmd.replace_scope in _TEILBEREICHE and len(content_words(kontext)) >= 3
            and _enthaelt(cmd.replacement, kontext) and _enthaelt(cmd.replacement, davor)):
        return replace(cmd, replace_scope="whole_document")    # Altes und Neues zusammen
    if cmd.replace_scope == "whole_document" and cmd.replacement:
        # Ersetzt wuerde Altes UND Neues. Fehlt das Neue in der Antwort, waere es weg.
        if uebersetzt:                     # keine gemeinsamen Woerter, nur die Laenge zaehlt
            beides = len(kontext.strip()) + len(davor)
            nur_neues = bool(kontext.strip()) and len(cmd.replacement) < 0.7 * beides
        else:
            if len(content_words(davor)) >= 3 and not _enthaelt(cmd.replacement, davor):
                log.warning("Befehl: Das neu Gesagte fehlt in der Antwort — verworfen.")
                return None
            nur_neues = not _enthaelt(cmd.replacement, kontext)
        if nur_neues:
            cmd = replace(cmd, replace_scope="dictated")   # nur das Neue umgeschrieben
    return cmd


def _nur_anweisung(cmd: CommandResult, raw: str, tracker, kontext: str) -> CommandResult:
    if cmd.append_text:
        # Vor dem Signalwort stand nichts, also gibt es nichts anzuhaengen. Steht die
        # neue Fassung versehentlich dort, gehoert sie nach `replacement`.
        neu = cmd.replacement
        if not neu.strip() and not sounds_like_deletion(raw):
            neu = cmd.append_text
        cmd = replace(cmd, append_text="", replacement=neu)
    if cmd.replace_scope in _TEILBEREICHE and cmd.replacement:
        bereich = tracker.resolve_scope(cmd.replace_scope)
        if bereich is not None and _ist_ganzer_text(cmd.replacement, bereich, kontext,
                                                    ist_uebersetzung(raw)):
            log.info("Befehl: Antwort umfasst den ganzen Text, nicht nur %s.",
                     cmd.replace_scope)
            cmd = replace(cmd, replace_scope="whole_document")
    return cmd


def _enthaelt(text: str, gesuchtes: str) -> bool:
    if not content_words(gesuchtes):
        return bool(text.strip())
    return replacement_overlap(gesuchtes, text) >= _DERSELBE


def _ist_ganzer_text(antwort: str, bereich: str, kontext: str, uebersetzt: bool) -> bool:
    """Enthaelt die Antwort auch das, was VOR dem genannten Bereich steht? Dann stuende es
    nach dem Einsetzen doppelt da."""
    davor = kontext[:max(0, len(kontext) - len(bereich))]
    if not content_words(davor):
        return False
    if uebersetzt:                         # keine gemeinsamen Woerter, nur die Laenge zaehlt
        return len(antwort) >= 0.7 * len(kontext.strip()) > 1.2 * len(bereich.strip())
    return replacement_overlap(davor, antwort) >= _DERSELBE
