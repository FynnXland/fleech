"""Eigene Cleanup-Prompts je Modell und Beispiele als Gespraechsrunden.

Anlass (Modelltest 2026-12-23): `prompts/cleanup.md` ist ueber sieben Fassungen auf
gemma3 zugeschnitten. gemma4:e2b aenderte damit doppelt so viele Woerter wie noetig
und uebersetzte Auftraege im Diktat; mit einem kuerzeren Auftrag und Beispielen als
echten Runden (Nutzer/Modell im Wechsel) blieb es wortgetreu.

Die Beispiele stehen im Prompt zwischen `⟦BEISPIELE⟧` und `⟦/BEISPIELE⟧`, Zeile fuer
Zeile `[Roh]: …` / `[Sauber]: …`. So bleibt der Prompt EIN Text: Die Pipeline haengt
ihre Zusaetze an, der Verlauf speichert ihn einmal, und der Leck-Check (`bloecke.py`)
findet die Beispielsaetze. Erst der Client zerlegt ihn (`nachrichten`).
"""

from __future__ import annotations

import re

from ..sprachcheck import ueberwiegend_englisch
from ..textutils import wrap_transcript

# Modellname (Anfang) → Prompt-Datei. Nur gemessene Paare: Ein Prompt, der einem
# Modell hilft, schadet dem naechsten (gemma3 wurde mit diesem hier schlechter).
FASSUNGEN = {"gemma4:e2b": "cleanup-gemma4"}

AUF, ZU = "⟦BEISPIELE⟧", "⟦/BEISPIELE⟧"
_BLOCK = re.compile(re.escape(AUF) + r"(.*?)" + re.escape(ZU), re.DOTALL)
_PAAR = re.compile(r"^\[Roh\]: (.+)\n\[Sauber\]: (.+)$", re.MULTILINE)


def lade(lies) -> dict:
    """{Modellanfang: Prompt}. `lies(name)` laedt eine Prompt-Datei; fehlt sie (aelterer
    eigener Prompt-Ordner), laeuft das Modell mit dem allgemeinen Prompt."""
    geladen = {}
    for anfang, datei in FASSUNGEN.items():
        try:
            geladen[anfang] = lies(datei)
        except FileNotFoundError:
            continue
    return geladen


def fuer(llm, prompts: dict | None, sonst: str) -> str:
    """Der Prompt fuer das Modell, das `llm` GERADE anspricht (der Name kann sich
    waehrend der Sitzung aendern), sonst der allgemeine."""
    modell = str(getattr(getattr(llm, "cfg", llm), "model", "") or "")
    for anfang, prompt in (prompts or {}).items():
        if modell.startswith(anfang):
            return prompt
    return sonst


def waehle(pipeline, llm, mit_zusatz: bool = False, text: str = "") -> str:
    """Der Cleanup-Prompt eines Diktats: Diktiersprache zuerst, dann das Modell. Ist
    `text` trotz deutscher Einstellung englisch, gilt der englische Prompt: Mit dem
    deutschen uebersetzten beide lokalen Modelle Satzteile ins Deutsche. Mit
    Stil-Vorgaben oder „Strong" der allgemeine — der wortgetreue Modell-Prompt liess
    sie wirkungslos (gemessen an gemma4:e2b)."""
    if pipeline.sprache.startswith("en") and pipeline.cleanup_prompt_en:
        return pipeline.cleanup_prompt_en
    if not mit_zusatz and pipeline.cleanup_prompt_en and ueberwiegend_englisch(text):
        return pipeline.cleanup_prompt_en
    if mit_zusatz:
        return pipeline.cleanup_prompt
    return fuer(llm, pipeline.modell_prompts, pipeline.cleanup_prompt)


def alle(pipeline) -> str:
    """Alle Prompts, die im Spiel sein koennen — fuer den Leck-Check der Beispiele."""
    return "\n".join(p for p in (pipeline.cleanup_prompt, pipeline.cleanup_prompt_en,
                                 *pipeline.modell_prompts.values()) if p)


def zerlege(system: str) -> tuple[str, list]:
    """(System-Text ohne Beispielblock, [(roh, sauber), …])."""
    treffer = _BLOCK.search(system or "")
    if not treffer:
        return system, []
    rest = f"{system[:treffer.start()].rstrip()}\n\n{system[treffer.end():].lstrip()}".strip()
    return rest, _PAAR.findall(treffer.group(1))


def nachrichten(system: str, user: str) -> list:
    """Die Nachrichtenliste eines Chat-Aufrufs. Ohne Beispielblock wie eh und je:
    System und eine Nutzer-Nachricht. Mit Block stehen die Beispiele dazwischen, im
    selben Rahmen wie das echte Diktat."""
    text, beispiele = zerlege(system)
    liste = [{"role": "system", "content": text}]
    for roh, sauber in beispiele:
        liste.append({"role": "user", "content": wrap_transcript(roh)})
        liste.append({"role": "assistant", "content": sauber})
    liste.append({"role": "user", "content": user})
    return liste
