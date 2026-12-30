"""Der Thread, durch den unter Windows jeder Tastendruck läuft, kommt immer zuerst dran.

Windows reicht jede Taste erst an Fleech und dann an das Programm davor. Rechnen Whisper oder
die KI auf dem Prozessor und belegen alle Kerne, wartet dieser Thread auf Rechenzeit, und mit
ihm die Tastatur im ganzen System. Er tut fast nichts, deshalb kostet der Vorrang niemanden etwas.
"""

from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)

_DARF = 0x0020 | 0x0040           # THREAD_SET_INFORMATION | THREAD_QUERY_INFORMATION
HOECHSTER = 2                     # THREAD_PRIORITY_HIGHEST


def _griff(faden):
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenThread.restype = wintypes.HANDLE
    k.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    k.GetThreadPriority.argtypes = [wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k, k.OpenThread(_DARF, False, getattr(faden, "native_id", None) or 0)


def gib_vorrang(faden) -> bool:
    """`faden`: ein laufender `threading.Thread` (pynputs Listener ist einer)."""
    if sys.platform != "win32":
        return False
    try:
        k, griff = _griff(faden)
        if not griff:
            return False
        try:
            return bool(k.SetThreadPriority(griff, HOECHSTER))
        finally:
            k.CloseHandle(griff)
    except Exception:
        log.debug("Vorrang fuer den Tastatur-Thread nicht setzbar.", exc_info=True)
        return False


def vorrang(faden) -> int | None:
    if sys.platform != "win32":
        return None
    k, griff = _griff(faden)
    try:
        return k.GetThreadPriority(griff) if griff else None
    finally:
        if griff:
            k.CloseHandle(griff)
