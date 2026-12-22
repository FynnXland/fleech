"""Wohin die Zeit eines KI-Aufrufs ging — und das Aufwaermen nach dem Laden.

Anlass (Analyse 2026-12-22): Dieselbe Bereinigung dauerte mal 2 s, mal 10,6 s. Im
Fleech-Protokoll stand nur die Gesamtzeit; dass das Modell um 08:25 mit 30 statt
131 Token/s schrieb, fand sich erst in Ollamas eigenem server.log. Ollama liefert
die Aufteilung mit jeder Antwort (Laden, Prompt lesen, Antwort schreiben, je in
Nanosekunden). Fleech legt sie jetzt je Aufruf im Verlauf ab (`kiverlauf.py`) und
schreibt eine Zeile ins Protokoll — nur Zahlen, nie Text.

Cloud-Anbieter liefern keine Zeiten, nur Token-Zahlen; die Zeiten bleiben dort 0.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

log = logging.getLogger(__name__)

# Die Felder in der Reihenfolge, in der sie in `ki_aufrufe` stehen.
FELDER = ("laden_ms", "prompt_tok", "prompt_ms", "antwort_tok", "antwort_ms")


@dataclass
class Messung:
    laden_ms: int = 0
    prompt_tok: int = 0
    prompt_ms: int = 0
    antwort_tok: int = 0
    antwort_ms: int = 0

    def werte(self) -> tuple:
        return tuple(int(getattr(self, f)) for f in FELDER)

    def text(self) -> str:
        """Fuers Protokoll: „lädt 2,71 s · liest 1508 Tok in 0,31 s (4865/s) · …"."""
        teile = []
        # Auch bei warmem Modell meldet Ollama ~10 ms „Laden" (live, 0.40.25).
        if self.laden_ms >= 100:
            teile.append(f"lädt {self.laden_ms / 1000:.2f} s")
        teile.append(_abschnitt("liest", self.prompt_tok, self.prompt_ms))
        teile.append(_abschnitt("schreibt", self.antwort_tok, self.antwort_ms))
        return " · ".join(teile)


def _abschnitt(wort: str, tok: int, ms: int) -> str:
    if not ms:
        return f"{wort} {tok} Tok"
    return f"{wort} {tok} Tok in {ms / 1000:.2f} s ({tok * 1000 / ms:.0f}/s)"


def _ms(ns) -> int:
    try:
        return int(round(int(ns or 0) / 1_000_000))
    except (TypeError, ValueError):
        return 0


def _int(wert) -> int:
    try:
        return int(wert or 0)
    except (TypeError, ValueError):
        return 0


def aus_ollama(daten: dict) -> Messung:
    return Messung(
        laden_ms=_ms(daten.get("load_duration")),
        prompt_tok=_int(daten.get("prompt_eval_count")),
        prompt_ms=_ms(daten.get("prompt_eval_duration")),
        antwort_tok=_int(daten.get("eval_count")),
        antwort_ms=_ms(daten.get("eval_duration")),
    )


def aus_openai(daten: dict) -> Messung:
    nutzung = daten.get("usage") or {}
    return Messung(prompt_tok=_int(nutzung.get("prompt_tokens")),
                   antwort_tok=_int(nutzung.get("completion_tokens")))


def aus_anthropic(daten: dict) -> Messung:
    nutzung = daten.get("usage") or {}
    return Messung(prompt_tok=_int(nutzung.get("input_tokens")),
                   antwort_tok=_int(nutzung.get("output_tokens")))


def aufwaermen(endpoint, system_prompt: str) -> Messung | None:
    """Nach dem Laden einmal den echten Cleanup-Prompt lesen lassen, 1 Token Antwort.

    Das Vorladen (`/api/generate` ohne Prompt) legt nur die Gewichte in den
    Speicher. Die erste echte Bereinigung danach las den Prompt ohne Cache: im
    Median 310 statt 90 ms (gemessen 09.10.–22.12.2026). Laeuft das hier, waehrend
    der Nutzer noch spricht, liegt der Prompt danach im Cache.

    Derselbe Rumpf wie im Diktat (`num_ctx`, `think`, `keep_alive`): Weicht
    `num_ctx` ab, laedt Ollama das Modell komplett neu. Bewusst NICHT ueber
    `frist`/`Mitschnitt` — das Aufwaermen ist kein Diktat und gehoert nicht in den
    Verlauf. Gibt None zurueck, wenn es nichts zu tun gab oder scheiterte.
    """
    import json
    import urllib.request

    from .client import OLLAMA_KEEP_ALIVE, ollama_root
    from .providers import ist_lokales_ollama
    from ..textutils import wrap_transcript

    if not system_prompt or not ist_lokales_ollama(endpoint):
        return None
    options = {"temperature": getattr(endpoint, "temperature", 0.0), "num_predict": 1}
    num_ctx = int(getattr(endpoint, "num_ctx", 0) or 0)
    if num_ctx > 0:
        options["num_ctx"] = num_ctx
    body = {
        "model": endpoint.model, "stream": False, "keep_alive": OLLAMA_KEEP_ALIVE,
        "messages": [{"role": "system", "content": system_prompt},
                     {"role": "user", "content": wrap_transcript("Test.")}],
        "options": options,
    }
    aufwand = str(getattr(endpoint, "reasoning_effort", "") or "").lower()
    if aufwand in ("", "none"):
        body["think"] = False
    t0 = time.perf_counter()
    try:
        anfrage = urllib.request.Request(
            f"{ollama_root(endpoint.base_url)}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(anfrage, timeout=60) as antwort:
            daten = json.loads(antwort.read())
    except Exception as exc:
        log.debug("Aufwaermen fehlgeschlagen: %s", exc)
        return None
    messung = aus_ollama(daten)
    log.info("KI %s aufgewärmt in %.2f s: %s", endpoint.model,
             time.perf_counter() - t0, messung.text())
    return messung
