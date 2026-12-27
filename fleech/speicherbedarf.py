"""Was Fleech und die lokale KI gerade wirklich belegen: Grafik- und Arbeitsspeicher.

Gemessen bei Windows selbst (Leistungsindikator „GPU Process Memory", derselbe Wert wie im
Task-Manager), nicht bei Ollama: Dessen `/api/ps` nannte fuer gemma4:e2b 0,4 GB, waehrend der
Prozess 3 GB hielt (2026-12-23). Unter Linux fragt es `nvidia-smi`. Was sich nicht messen
laesst, bleibt None — die Anzeige sagt dann „nicht messbar" statt einer erfundenen Zahl.

Kein Qt, nichts wird behalten: ein Aufruf, ein Stand. Dauert bis zu 2,5 s,
also nur im Hintergrund aufrufen.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass

log = logging.getLogger(__name__)

# Ollama rechnet in Kindprozessen; der Name wechselte mit den Versionen.
_KI_PROZESSE = ("llama-server", "ollama_llama_server", "ollama")
_PID = re.compile(r"pid_(\d+)_")


@dataclass(frozen=True)
class Stand:
    fleech_ram: int = 0
    ki_ram: int = 0
    fleech_gpu: int | None = None      # Bytes; None = nicht messbar
    ki_gpu: int | None = None
    gpu_gesamt: int | None = None


def _ist_ki(name: str) -> bool:
    name = (name or "").lower().removesuffix(".exe")
    return name in _KI_PROZESSE


def _prozesse() -> tuple[set, set, int, int]:
    """(eigene PIDs, KI-PIDs, eigener Arbeitsspeicher, der der KI)."""
    import psutil

    eigene, ki, ram, ki_ram = {os.getpid()}, set(), 0, 0
    try:
        ram = psutil.Process().memory_info().rss
    except psutil.Error:
        pass
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        if _ist_ki(p.info["name"]):
            ki.add(p.info["pid"])
            ki_ram += getattr(p.info["memory_info"], "rss", 0) or 0
    return eigene, ki, ram, ki_ram


def _gpu_windows() -> dict | None:
    """{PID: Bytes} ueber PDH. Englischer Zaehlername: `PdhAddEnglishCounter` findet ihn
    auch auf einem deutschen Windows."""
    import ctypes
    from ctypes import wintypes

    class Wert(ctypes.Structure):
        _fields_ = [("status", wintypes.DWORD), ("wert", ctypes.c_longlong)]

    class Eintrag(ctypes.Structure):
        _fields_ = [("name", wintypes.LPWSTR), ("wert", Wert)]

    pdh = ctypes.WinDLL("pdh")
    abfrage, zaehler = ctypes.c_void_p(), ctypes.c_void_p()
    if pdh.PdhOpenQueryW(None, None, ctypes.byref(abfrage)):
        return None
    try:
        if pdh.PdhAddEnglishCounterW(abfrage, "\\GPU Process Memory(*)\\Dedicated Usage", None,
                                     ctypes.byref(zaehler)) or pdh.PdhCollectQueryData(abfrage):
            return None
        groesse, anzahl = wintypes.DWORD(0), wintypes.DWORD(0)
        gross = 0x00000400                                        # PDH_FMT_LARGE
        pdh.PdhGetFormattedCounterArrayW(zaehler, gross, ctypes.byref(groesse),
                                         ctypes.byref(anzahl), None)
        if not groesse.value:
            return None
        puffer = ctypes.create_string_buffer(groesse.value)
        if pdh.PdhGetFormattedCounterArrayW(zaehler, gross, ctypes.byref(groesse),
                                            ctypes.byref(anzahl), puffer):
            return None
        raus: dict[int, int] = {}
        for e in ctypes.cast(puffer, ctypes.POINTER(Eintrag))[:anzahl.value]:
            treffer = _PID.search(e.name or "")
            if treffer and not e.wert.status:
                pid = int(treffer.group(1))
                raus[pid] = raus.get(pid, 0) + max(0, e.wert.wert)
        return raus
    finally:
        pdh.PdhCloseQuery(abfrage)


def _nvidia(*felder: str) -> list[list[str]]:
    kein_fenster = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        aus = subprocess.run(["nvidia-smi", *felder, "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=4,
                             creationflags=kein_fenster)
    except (OSError, subprocess.SubprocessError):
        return []
    if aus.returncode:
        return []
    return [[t.strip() for t in z.split(",")] for z in aus.stdout.splitlines() if z.strip()]


def _gpu_je_prozess() -> dict | None:
    if sys.platform == "win32":
        return _gpu_windows()
    zeilen = _nvidia("--query-compute-apps=pid,used_memory")
    try:
        return {int(pid): int(mb) * 1024 ** 2 for pid, mb in zeilen} or None
    except ValueError:
        return None


def _gpu_gesamt() -> int | None:
    """Der Speicher der groessten Karte; None ohne NVIDIA-Treiber."""
    try:
        return max(int(z[0]) for z in _nvidia("--query-gpu=memory.total")) * 1024 ** 2
    except ValueError:
        return None


def messe() -> Stand:
    try:
        eigene, ki, ram, ki_ram = _prozesse()
    except Exception:
        log.debug("Arbeitsspeicher nicht messbar.", exc_info=True)
        return Stand()
    try:
        gpu = _gpu_je_prozess()
    except Exception:
        log.debug("Grafikspeicher nicht messbar.", exc_info=True)
        gpu = None
    if gpu is None:
        return Stand(ram, ki_ram)
    return Stand(ram, ki_ram, sum(gpu.get(p, 0) for p in eigene), sum(gpu.get(p, 0) for p in ki),
                 _gpu_gesamt())
