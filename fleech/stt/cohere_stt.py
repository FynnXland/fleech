"""Erkennung mit Cohere Transcribe 2 Nano (7.1.0) — über transcribe.cpp statt CTranslate2.

Anlass (Nutzer, 2026-12-26): An 311 echten Diktaten gemessen und 24 strittige Stellen blind
angehört. An den 21 entschiedenen lag Nano 14-mal richtig, Whisper turbo 5-mal. Es braucht rund
0,6 GB Grafikspeicher, rechnet 9 s Ton in 0,08 s (RTX 4070, Vulkan) bzw. 0,34 s ohne Grafikkarte
und läuft auch auf AMD-Karten.

Was anders ist als bei Whisper:

- **Kein Vokabular.** Das Modell nimmt keinen `initial_prompt`; Wörterbuch-Begriffe wirken nur
  über die Ersetzungsregeln danach, das Signalwort muss so erkannt werden, wie es gesprochen wird.
- **Leises Rauschen ist Pflicht** (`ANTI_STILLE`): Auf exakt stillem Ton (lauter Nullen) erfindet
  das Modell Text — gemessen 244 Wörter in 40 s. Viele Mikrofone liefern in Sprechpausen genau
  das. Unhörbare −100 dB genügen: null Wörter, Genauigkeit unverändert.
- **Lange Pausen werden gekürzt** (`kuerze_pausen`): Nach 15 s Stille mitten im Ton ließ das
  Modell den ersten Satz danach weg (2026-12-27 gemessen; bis 10 s kam alles an).
- **Höchstens sechs Threads.** Mehr macht es langsamer: Auf allen 20 Threads eines i7-12700
  brach das Tempo von 26-facher auf 1,3-fache Echtzeit ein.

`transcribe_cpp` wird erst beim Laden importiert: Schon der Import sucht nach Grafikkarten.
"""

from __future__ import annotations

import logging
import os
import re
import threading

import numpy as np

from .base import STTEngine, resample_to_16k
from .lokal import ModellFehlt
from .modellwahl import NANO

log = logging.getLogger(__name__)

# Feste Fassung statt „main": Was gemessen wurde, wird auch geladen.
REPO = "handy-computer/cohere-transcribe-2.0-nano-gguf"
DATEI = "cohere-transcribe-2.0-nano-Q8_0.gguf"
FASSUNG = "e964315c3683c5c767418452ccce0819f455ac11"
GROESSE = 527_797_280

ANTI_STILLE = 1e-5                     # -100 dB
MAX_THREADS = 6
SPRACHEN = frozenset("ar de el en es fr it ja ko nl pl pt vi zh".split())
PAUSE_MAX_S = 4.0                      # längere Pausen werden gekürzt …
PAUSE_REST_S = 1.0                     # … auf so viel an jedem Rand
_SATZENDE = re.compile(r"[.!?…]$")
_LUECKE_MS = 700


def modelldatei() -> str:
    """Pfad der vollständig geladenen Modelldatei — ohne Netz. Wirft `ModellFehlt`."""
    from huggingface_hub import try_to_load_from_cache
    from huggingface_hub.constants import HF_HUB_CACHE

    pfad = try_to_load_from_cache(REPO, DATEI, revision=FASSUNG, cache_dir=HF_HUB_CACHE)
    if not isinstance(pfad, str) or not os.path.isfile(pfad) or os.path.getsize(pfad) != GROESSE:
        raise ModellFehlt(NANO)
    return pfad


def mit_rauschen(audio: np.ndarray) -> np.ndarray:
    """Der Ton mit unhörbar leisem Rauschen. Fester Startwert: gleicher Ton, gleicher Text."""
    rauschen = np.random.default_rng(1).normal(size=audio.size).astype(np.float32)
    return (audio + rauschen * ANTI_STILLE).astype(np.float32)


def kuerze_pausen(audio: np.ndarray, vad=None, sr: int = 16000) -> np.ndarray:
    """Pausen über `PAUSE_MAX_S` auf ihre Ränder kürzen; alles Gesprochene bleibt.

    Findet die VAD gar keine Sprache, bleibt der Ton, wie er ist: Lieber unnötig rechnen
    als leise Gesprochenes wegwerfen."""
    grenze, rand = int(PAUSE_MAX_S * sr), int(PAUSE_REST_S * sr)
    if audio.size <= grenze:
        return audio
    if vad is None:
        from .abschnitte import silero_vad as vad
    sprache = vad(audio)
    if not sprache:
        return audio
    teile, ab = [], 0
    for ende, anfang in zip([0, *(s["end"] for s in sprache)],
                            [*(s["start"] for s in sprache), audio.size]):
        if anfang - ende > grenze:
            teile.append(audio[ab:ende + rand])
            ab = anfang - rand
    return np.concatenate([*teile, audio[ab:]]) if teile else audio


def segmente(woerter) -> list:
    """Wörter mit Zeiten zu Stücken bündeln (Satzende oder Lücke) — für die Live-Vorschau."""
    from ..overlay import PreviewSegment

    out, stueck = [], []
    for w, danach in zip(woerter, [*woerter[1:], None]):
        stueck.append(w)
        if (danach is None or _SATZENDE.search(w.text.strip())
                or danach.t0_ms - w.t1_ms >= _LUECKE_MS):
            out.append(PreviewSegment(" ".join(x.text.strip() for x in stueck),
                                      stueck[0].t0_ms / 1000, stueck[-1].t1_ms / 1000))
            stueck = []
    return out


class CohereSTT(STTEngine):
    def __init__(self, cfg):
        self.cfg = cfg
        self._modell = None
        self._sitzung = None
        self.auf_prozessor = False
        # Eine Sitzung, mehrere Aufrufer (Diktat, Abschnitte, Vorschau, Startwort).
        self._lock = threading.Lock()

    @property
    def vorschau_takt_s(self) -> float:
        """Ohne Grafikkarte seltener: Die Vorschau soll nicht ständig sechs Kerne belegen."""
        return 1.5 if self.auf_prozessor else 0.0

    def load(self) -> None:
        with self._lock:
            self._lade()

    def _lade(self, nur_prozessor: bool = False) -> None:
        if self._sitzung is not None:
            return
        datei = modelldatei()
        import transcribe_cpp

        kerne = max(1, min(MAX_THREADS, (os.cpu_count() or 4) // 2))
        wege = ("cpu",) if nur_prozessor or self.cfg.device == "cpu" else ("auto", "cpu")
        for weg in wege:
            try:
                modell = transcribe_cpp.Model(datei, backend=weg)
                sitzung = modell.session(n_threads=kerne)
                break
            except Exception as exc:
                if weg == wege[-1]:
                    raise
                log.warning("Nano auf der Grafikkarte nicht ladbar (%s) — nehme den Prozessor.", exc)
        self._modell, self._sitzung = modell, sitzung
        self.auf_prozessor = modell.device.device_type == "cpu"
        log.info("Erkennung %s geladen: %s, %d Threads.", NANO, modell.device.description, kerne)

    def _rechne(self, audio: np.ndarray, sprache: str | None, **optionen):
        """Ein Lauf. `sprache` leer oder "auto" = das Modell erkennt sie selbst."""
        sprache = (self.cfg.language if sprache is None else sprache or "").lower()[:2]
        ton = mit_rauschen(audio)
        optionen |= {"language": sprache if sprache in SPRACHEN else None,
                     "transcript_style": "verbatim"}
        with self._lock:
            self._lade()
            import transcribe_cpp

            try:
                return self._sitzung.run(ton, **optionen)
            except transcribe_cpp.OutputTruncated as exc:
                log.warning("Erkennung am Laengenlimit abgebrochen — nehme, was da ist.")
                return exc.partial_result
            except transcribe_cpp.TranscribeError as exc:
                if self.auf_prozessor:
                    raise
                # Karte voll oder Treiber weg: wie bei Whisper auf den Prozessor ausweichen.
                log.warning("Erkennung auf der Grafikkarte fehlgeschlagen (%s) — "
                            "weiter auf dem Prozessor.", exc)
                self._modell = self._sitzung = None
                self._lade(nur_prozessor=True)
                return self._sitzung.run(ton, **optionen)

    def transcribe(self, audio: np.ndarray, samplerate: int,
                   initial_prompt: str | None = None) -> str:
        return self._text(resample_to_16k(audio, samplerate), None)

    def _text(self, audio: np.ndarray, sprache: str | None) -> str:
        if not audio.size:
            return ""
        ergebnis = self._rechne(kuerze_pausen(audio), sprache, timestamps="none")
        return " ".join((ergebnis.text or "").split())

    def transcribe_kurz(self, audio: np.ndarray, language: str | None = None,
                        initial_prompt: str | None = None) -> str:
        """Kurzer Schnipsel für die Freihand-Startwortprüfung."""
        return self._text(audio, language or "")

    def transcribe_abschnitt(self, audio: np.ndarray, initial_prompt: str | None,
                             sprache: str) -> tuple[str, str]:
        """Ein Abschnitt während der Aufnahme (`stt/abschnitte.py`). Auch auf dem Prozessor:
        anders als Whisper braucht Nano dort nur 0,3–0,9 s."""
        return self._text(audio, sprache), ""

    def transcribe_segments(self, audio: np.ndarray) -> list:
        """Für die Live-Vorschau: dasselbe Modell statt eines zweiten daneben."""
        return segmente(self._rechne(audio, None, timestamps="word").words)
