"""Tonaufnahmen der Diktate aufheben — nur auf Wunsch, nur verschluesselt.

Anlass (Nutzer, 2026-12-23): Ein anderes Erkennungsmodell laesst sich nur an der
eigenen Stimme beurteilen; mit einer Computerstimme gemessen sagt es wenig. Dafuer
braucht es Aufnahmen. Die Vorgabe bleibt AUS: Ohne den Schalter (Einstellungen →
Datenschutz) legt Fleech keinen Ton auf die Platte.

Eine Datei je Diktat, benannt nach dessen Nummer im Verlauf: `ton/<nr>.ton`. Inhalt
ist FLAC (verlustfrei, etwa halb so gross wie WAV) im Umschlag des Tresors. Der Ton
lebt genau so lange wie sein Verlaufseintrag: `history.py` raeumt nach jedem Loeschen
auf, „Rueckgaengig" holt ihn mit zurueck. Zusaetzlich deckelt GRENZE_BYTES den
Ordner; darueber gehen die aeltesten Aufnahmen, die Texte bleiben.
"""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path

import numpy as np

from . import tresor
from .platformpaths import user_data_dir

log = logging.getLogger(__name__)

ZWECK = "ton"
ENDUNG = ".ton"
GRENZE_BYTES = 5 * 1024 ** 3
_BLOCK = 4096                 # Rahmengroesse fuer den FLAC-Kodierer


def als_flac(audio: np.ndarray, samplerate: int) -> bytes:
    import av

    pcm = (np.clip(np.asarray(audio, dtype=np.float32).reshape(-1), -1.0, 1.0)
           * 32767.0).astype(np.int16)
    puffer = io.BytesIO()
    with av.open(puffer, "w", format="flac") as ziel:
        spur = ziel.add_stream("flac", rate=int(samplerate), layout="mono", format="s16")
        for i in range(0, len(pcm), _BLOCK):
            rahmen = av.AudioFrame.from_ndarray(
                pcm[None, i:i + _BLOCK].copy(), format="s16", layout="mono")
            rahmen.sample_rate, rahmen.pts = int(samplerate), i
            ziel.mux(spur.encode(rahmen))
        ziel.mux(spur.encode(None))
    return puffer.getvalue()


def aus_flac(daten: bytes) -> tuple[np.ndarray, int]:
    import av

    with av.open(io.BytesIO(daten)) as quelle:
        rate = quelle.streams.audio[0].rate
        teile = [r.to_ndarray().reshape(-1) for r in quelle.decode(audio=0)]
    pcm = np.concatenate(teile) if teile else np.zeros(0, np.int16)
    return pcm.astype(np.float32) / 32767.0, rate


class TonArchiv:
    def __init__(self, ordner: Path | None = None, grenze: int = GRENZE_BYTES):
        self.ordner = Path(ordner) if ordner else user_data_dir() / "ton"
        self.grenze = grenze

    def _pfad(self, nr: int) -> Path:
        return self.ordner / f"{int(nr)}{ENDUNG}"

    def _dateien(self) -> dict:
        """{Diktatnummer: Pfad}; leer, solange nie etwas gespeichert wurde."""
        if not self.ordner.is_dir():
            return {}
        return {int(p.stem): p for p in self.ordner.glob(f"*{ENDUNG}") if p.stem.isdigit()}

    # -- Schreiben und Lesen --------------------------------------------------------

    def speichere(self, nr: int, audio: np.ndarray, samplerate: int) -> bool:
        """Best-Effort: Ein Fehler hier darf nie das Diktat stoeren."""
        try:
            self.lege_ab(nr, tresor.schuetze(als_flac(audio, samplerate), ZWECK))
        except Exception:
            log.warning("Tonaufnahme zu Diktat %s nicht gespeichert.", nr, exc_info=True)
            return False
        self._begrenze()
        return True

    def lies(self, nr: int) -> tuple[np.ndarray, int] | None:
        """(Audio, Abtastrate) oder None, wenn es zu diesem Diktat keinen Ton gibt."""
        pfad = self._pfad(nr)
        if not pfad.is_file():
            return None
        roh = pfad.read_bytes()
        if not tresor.ist_umschlag(roh):
            raise tresor.Unlesbar("Tonaufnahme ohne Umschlag")
        return aus_flac(tresor.oeffne(roh, ZWECK))

    def umschlag(self, nr: int) -> bytes | None:
        """Die verschluesselte Datei, wie sie ist — fuer „Rueckgaengig"."""
        pfad = self._pfad(nr)
        return pfad.read_bytes() if pfad.is_file() else None

    def lege_ab(self, nr: int, umschlag: bytes) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        ziel = self._pfad(nr)
        neben = ziel.with_suffix(".tmp")
        neben.write_bytes(umschlag)
        os.replace(neben, ziel)

    # -- Aufraeumen -----------------------------------------------------------------

    def behalte(self, nummern) -> int:
        """Alles loeschen, was zu keiner dieser Diktatnummern gehoert."""
        nummern = set(nummern)
        return self._entferne([p for nr, p in self._dateien().items() if nr not in nummern])

    def leere(self) -> int:
        return self._entferne(list(self._dateien().values()))

    def nummern(self) -> set:
        """Die Diktate, zu denen eine Aufnahme liegt."""
        return set(self._dateien())

    def bestand(self) -> tuple[int, int]:
        """(Anzahl, Bytes)."""
        groessen = [p.stat().st_size for p in self._dateien().values()]
        return len(groessen), sum(groessen)

    def _begrenze(self) -> None:
        dateien = sorted(self._dateien().items())
        zuviel = sum(p.stat().st_size for _nr, p in dateien) - self.grenze
        weg = []
        for _nr, pfad in dateien[:-1]:        # die neueste bleibt immer
            if zuviel <= 0:
                break
            zuviel -= pfad.stat().st_size
            weg.append(pfad)
        if weg:
            log.info("Tonarchiv voll: %d aelteste Aufnahmen entfernt.", self._entferne(weg))

    @staticmethod
    def _entferne(pfade) -> int:
        n = 0
        for pfad in pfade:
            try:
                pfad.unlink(missing_ok=True)
                n += 1
            except OSError:
                log.warning("Tonaufnahme %s liess sich nicht loeschen.", pfad.name)
        return n
