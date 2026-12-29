"""Hat die KI etwas anderes geliefert als das bereinigte Diktat? Dann ein zweiter Versuch.

Zwei Zeichen dafuer: Die Antwort besteht ueberwiegend aus Woertern, die niemand gesagt hat,
oder es steht ein Beispielsatz aus der Anleitung darin.

Anlass (2026-12-29): gemma4:e2b gab statt eines Blocks von 137 Woertern den Beispielsatz
„Wir sollten das, wir müssen das Login erst fixen …" zurueck, bei 3 von 549 Aufrufen und bei
denselben Texten jedes Mal wieder. Ohne die Beispielrunden (`llm/modellprompt.py`) kamen alle
drei Bloecke vollstaendig. Deshalb der zweite Versuch ohne sie, erst danach der Rohtext.
"""

from __future__ import annotations

import logging

from . import gruende
from .bloecke import beispielsaetze, geleckt
from .llm import modellprompt
from .protokolltext import inhalt
from .textfilter import content_words, replacement_overlap, strip_latex_blocks

log = logging.getLogger(__name__)

# So viel der Antwort muss im Diktat vorkommen. Echte Bereinigung liegt bei ~1.0. Konservativ:
# erst ab genug Inhaltswoertern, darunter ist der Anteil Zufall.
MIN_BELEGT = 0.5
MIN_WOERTER = 6


def pruefe(raw: str, cleaned: str, system: str, auto_latex: bool = False) -> str:
    """Der Grund, aus dem diese Antwort nicht das bereinigte Diktat ist; "" = sie ist es."""
    if geleckt(raw, cleaned, beispielsaetze(system)):
        return gruende.PROMPT_BEISPIEL
    if len(content_words(raw)) < MIN_WOERTER:
        return ""
    # Bei Formel-Automatik ersetzt `$…$` legitim gesprochene Woerter: nur den Rest pruefen.
    text = strip_latex_blocks(cleaned)[0] if auto_latex else cleaned
    return gruende.AUSGEFUEHRT if replacement_overlap(text, raw) < MIN_BELEGT else ""


def heile(raw: str, cleaned: str, system: str, frage,
          auto_latex: bool = False) -> tuple[str, str, str]:
    """(Text, der Prompt, der ihn lieferte, Grund). Grund "" = der Text ist brauchbar.

    `frage(system) -> str` schickt dasselbe Diktat noch einmal; "" = keine Antwort."""
    grund = pruefe(raw, cleaned, system, auto_latex)
    if not grund:
        return cleaned, system, ""
    log.warning("Antwort ist nicht das bereinigte Diktat (%s): %s", grund, inhalt(cleaned, 120))
    ohne = modellprompt.zerlege(system)[0]
    if ohne != system:       # sonst kaeme bei Temperatur 0 dieselbe Antwort noch einmal
        zweite = frage(ohne)
        # Gegen den vollen Prompt geprueft: Auch jetzt darf kein Beispiel im Text stehen.
        if zweite and not pruefe(raw, zweite, system, auto_latex):
            log.info("Zweiter Versuch ohne Beispiele ist brauchbar.")
            return zweite, ohne, ""
    log.warning("Fuege das Roh-Transkript ein.")
    return cleaned, system, grund
