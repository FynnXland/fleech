"""Was dieser Rechner kann: Kerne, Arbeitsspeicher, Grafikkarte und eine kurze Tempoprobe.

Anlass (Nutzer, 2026-12-30): Bei einem Freund ruckelte der ganze Rechner, seit die lokale KI
dort wirklich lief. Ohne passende Grafikkarte rechnen Erkennung und KI auf dem Prozessor und
belegen ihn ganz. Was daraus folgt, entscheidet `empfehlung.py`; hier steht nur, was da ist.

Die Tempoprobe gibt es, weil Kerne und Takt zu wenig sagen: Am selben Prozessor schrieb
gemma4:e2b auf vier schnellen Kernen 33 Token/s, auf vier langsamen 5. Gemessen wird, wovon ein
Sprachmodell lebt: Rechenwerk (Matrizen) und Speicherdurchsatz.

Kein Qt, wirft nicht, dauert bis zu fünf Sekunden: nur im Hintergrund aufrufen.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from dataclasses import dataclass

log = logging.getLogger(__name__)

# Eingebaute Grafik (kein eigener Speicher, Ollama lässt sie in der Vorgabe aus): Sie meldet
# manchmal mehrere GB, die nur vom Arbeitsspeicher abgezweigt sind.
_EINGEBAUT = re.compile(r"radeon(\(tm\))?\s+(graphics|vega|r\d\b|\d{3}m\b)|(u?hd|iris).*graphics"
                        r"|intel.*\barc\(tm\)\s+graphics|basic (display|render)", re.I)
RUHIG_UNTER = 35.0          # Auslastung in Prozent, ab der die Probe nichts mehr sagt
_PROBE_KERNE = 8


@dataclass(frozen=True)
class Tempo:
    gflops: float = 0.0
    gb_s: float = 0.0


@dataclass(frozen=True)
class Rechner:
    prozessor: str = ""
    kerne: int = 0                 # echte, ohne Hyperthreading; 0 = unbekannt
    ram_gb: float = 0.0
    karte: str = ""                # die eigenständige mit dem meisten Speicher
    karte_gb: float = 0.0
    cuda: bool = False             # Whisper kann darauf rechnen

    def kennung(self) -> str:
        """Ändert sich nur, wenn jemand den Rechner umbaut."""
        return f"{self.prozessor}|{self.kerne}|{self.ram_gb:.0f}|{self.karte}|{self.karte_gb:.0f}"


def cuda_rechenarten() -> set:
    """Womit CTranslate2 auf der NVIDIA-Karte rechnen kann; leer = gar nicht."""
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() == 0:
            return set()
        return set(ctranslate2.get_supported_compute_types("cuda"))
    except Exception:
        log.debug("CUDA nicht abfragbar.", exc_info=True)
        return set()


def _prozessor() -> str:
    if sys.platform != "win32":
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                return next((z.split(":", 1)[1].strip() for z in f
                             if z.startswith("model name")), "")
        except OSError:
            return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except OSError:
        return ""


def _angeschlossene_karten() -> set:
    """Namen der Karten, die Windows gerade benutzt. Die Registrierung kennt auch längst
    ausgebaute."""
    import ctypes
    from ctypes import wintypes

    class Anzeige(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32),
                    ("text", wintypes.WCHAR * 128), ("flags", wintypes.DWORD),
                    ("id", wintypes.WCHAR * 128), ("schluessel", wintypes.WCHAR * 128)]

    raus, nr = set(), 0
    while True:
        a = Anzeige()
        a.cb = ctypes.sizeof(a)
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, nr, ctypes.byref(a), 0):
            return raus
        raus.add(a.text.strip())
        nr += 1


def _karten_windows() -> list:
    """[(Name, GB)] aller Hersteller. `Win32_VideoController` nennt höchstens 4 GB."""
    import winreg

    klasse = (r"SYSTEM\CurrentControlSet\Control\Class"
              r"\{4d36e968-e325-11ce-bfc1-08002be10318}")
    da, raus = _angeschlossene_karten(), []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, klasse) as wurzel:
        for i in range(winreg.QueryInfoKey(wurzel)[0]):
            try:
                with winreg.OpenKey(wurzel, winreg.EnumKey(wurzel, i)) as k:
                    name = str(winreg.QueryValueEx(k, "DriverDesc")[0]).strip()
                    gross = winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
            except OSError:
                continue                       # „Properties“ und Einträge ohne Speicherangabe
            if isinstance(gross, bytes):
                gross = int.from_bytes(gross, "little")
            if name in da:
                raus.append((name, gross / 1024 ** 3))
    return raus


def _karten() -> list:
    from .speicherbedarf import _nvidia

    raus = []
    for zeile in _nvidia("--query-gpu=name,memory.total"):
        try:
            raus.append((zeile[0], int(zeile[1]) / 1024))
        except (ValueError, IndexError):
            continue
    if sys.platform == "win32":
        try:
            raus += _karten_windows()
        except OSError:
            log.debug("Grafikkarten nicht lesbar.", exc_info=True)
    return [(n, gb) for n, gb in raus if not _EINGEBAUT.search(n)]


def lies() -> Rechner:
    kerne, ram = 0, 0.0
    try:
        import psutil

        kerne = psutil.cpu_count(logical=False) or max(1, (os.cpu_count() or 2) // 2)
        ram = psutil.virtual_memory().total / 1024 ** 3
    except Exception:
        log.debug("Prozessor und Arbeitsspeicher nicht lesbar.", exc_info=True)
    try:
        karte, gb = max(_karten(), key=lambda k: k[1], default=("", 0.0))
    except Exception:
        log.debug("Grafikkarten nicht lesbar.", exc_info=True)
        karte, gb = "", 0.0
    # Ohne int8 lädt Whisper dort nur in voller Größe: für die Karten, um die es geht, zu viel.
    cuda = bool(cuda_rechenarten() & {"int8_float16", "int8_float32"})
    return Rechner(_prozessor(), kerne, ram, karte, gb, cuda)


def ruhig(dauer: float = 1.0) -> bool:
    """Ist gerade genug frei, dass die Tempoprobe den Rechner misst und nicht die Nachbarn?"""
    try:
        import psutil

        return psutil.cpu_percent(interval=dauer) < RUHIG_UNTER
    except Exception:
        return False


def probe(kerne: int) -> Tempo:
    """Rund eine Sekunde rechnen. Es zählt der beste Lauf: Störungen machen nur langsamer."""
    try:
        import numpy as np

        n = 512
        a = np.random.default_rng(1).random((n, n), dtype=np.float32)
        a @ a                                          # Threads anlegen, nicht mitmessen
        gflops = max(_matrizen(a, 0.2) for _ in range(3))
        return Tempo(round(gflops, 1), round(_durchsatz(max(1, min(_PROBE_KERNE, kerne))), 1))
    except Exception:
        log.debug("Tempoprobe gescheitert.", exc_info=True)
        return Tempo()


def _matrizen(a, dauer: float) -> float:
    t0, laeufe = time.perf_counter(), 0
    while time.perf_counter() - t0 < dauer:
        a @ a
        laeufe += 1
    return laeufe * 2 * len(a) ** 3 / (time.perf_counter() - t0) / 1e9


def _durchsatz(faeden: int) -> float:
    """GB/s beim Lesen. Zusammen 192 MB: mehr, als in einen Zwischenspeicher passt, und auch
    auf einem kleinen Rechner da."""
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np

    stuecke = np.array_split(np.ones(48_000_000, np.float32), faeden)
    bytes_ = sum(s.nbytes for s in stuecke)
    best = 0.0
    with ThreadPoolExecutor(faeden) as pool:
        for _ in range(6):
            t0 = time.perf_counter()
            list(pool.map(np.sum, stuecke))
            best = max(best, bytes_ / (time.perf_counter() - t0) / 1e9)
    return best
