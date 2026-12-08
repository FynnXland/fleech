"""PortAudios Geraeteliste nachziehen, wenn Windows ein Mikrofon an- oder abmeldet.

PortAudio liest die Geraete genau einmal, beim Import von sounddevice. Unter MME,
der Standard-Host-API unter Windows, haengt jeder Eintrag an einer waveIn-Nummer,
und die zaehlt nach Position. Kommt ein Geraet dazu, rutschen die Nummern. Real
am 2026-11-20: Ein per USB eingesteckter DualSense brachte sein Kopfhoerermikrofon
mit, Fleechs alter „Index 1 = Scarlett" oeffnete ab da dieses Controller-Mikrofon
und lieferte Stille. Log und Einstellungen zeigten weiter „Scarlett"; das Mikrofon
neu auszuwaehlen half nicht, weil der Name ueber dieselbe veraltete Liste lief.

Erkennen ohne gespeicherten Bezugswert: Windows' waveIn-Liste (winmm, unter 1 ms)
gegen PortAudios MME-Liste halten. Weichen sie ab, ist PortAudio veraltet und liest
neu ein (rund 30 ms).

Neu einlesen heisst PortAudio beenden. Ein dann noch offener Strom zeigte danach auf
freigegebenen Speicher, und der naechste Zugriff darauf waere eine Access Violation.
Darum melden die eigenen Eingabestroeme sich hier an (`merke`), und solange einer
offen ist, bleibt es beim alten Stand. Den Ausgabestrom der UI-Toene (`sd.play`)
schliesst das Neueinlesen vorher selbst; ein Ton bricht dann allenfalls ab.

Einzige Plattformweiche fuer dieses Thema: Unter Linux laeuft die Mikrofonwahl ueber
PipeWire (`audio._linux_resolve_source`), dort gibt es keine positionsabhaengigen
Nummern und nichts nachzuziehen.
"""

from __future__ import annotations

import logging
import sys
import threading
import weakref

log = logging.getLogger(__name__)

# Haelt Neueinlesen und das Oeffnen eines Stroms auseinander: Ein Pa_Terminate
# mitten in einem anderen Pa_OpenStream waere derselbe Absturz wie oben.
_sperre = threading.RLock()
_offen: weakref.WeakSet = weakref.WeakSet()
# Windows-Stand, bei dem Neueinlesen nichts geaendert hat (PortAudio liess ein
# Geraet aus, das winmm kennt). Ohne diese Bremse liefe es bei jedem Diktat erneut.
_vergeblich: tuple | None = None


def sperre() -> threading.RLock:
    """Um Aufloesen + Oeffnen eines Stroms legen, damit kein Neueinlesen dazwischenfaehrt."""
    return _sperre


def merke(strom):
    """Einen eigenen Strom anmelden. Solange er offen ist, wird nicht neu eingelesen."""
    try:
        _offen.add(strom)
    except TypeError:
        pass  # Objekt ohne weakref-Unterstuetzung (Testdouble): nicht zu schuetzen
    return strom


def _offene_stroeme() -> int:
    return sum(1 for s in list(_offen) if not getattr(s, "closed", True))


def windows_mikrofone() -> tuple[str, ...] | None:
    """Windows' waveIn-Geraete in MME-Reihenfolge; None = nicht ermittelbar (Linux, Fehler)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class _Caps(ctypes.Structure):   # WAVEINCAPSW
            _fields_ = [
                ("wMid", ctypes.c_ushort), ("wPid", ctypes.c_ushort),
                ("vDriverVersion", ctypes.c_uint), ("szPname", ctypes.c_wchar * 32),
                ("dwFormats", ctypes.c_uint), ("wChannels", ctypes.c_ushort),
                ("wReserved1", ctypes.c_ushort),
            ]

        winmm = ctypes.windll.winmm
        namen = []
        for nummer in range(winmm.waveInGetNumDevs()):
            caps = _Caps()
            # Ein Geraet, dessen Faehigkeiten nicht abfragbar sind, laesst auch
            # PortAudio aus. Hier genauso, sonst passten die Listen nie.
            if winmm.waveInGetDevCapsW(nummer, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                namen.append(caps.szPname)
        return tuple(namen)
    except Exception:
        log.debug("waveIn-Geraete nicht abfragbar.", exc_info=True)
        return None


def portaudio_mikrofone(sd) -> tuple[str, ...] | None:
    """PortAudios MME-Eingaenge ohne den Soundmapper; None = keine MME-Host-API."""
    try:
        mme = next((i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME"), None)
        if mme is None:
            return None
        namen = [d["name"] for d in sd.query_devices()
                 if d["hostapi"] == mme and d["max_input_channels"] > 0]
    except Exception:
        log.debug("PortAudio-Geraeteliste nicht lesbar.", exc_info=True)
        return None
    # Der erste MME-Eingang ist der Soundmapper (WAVE_MAPPER), keine waveIn-Nummer.
    return tuple(namen[1:])


def _schliesse_toene(sd) -> None:
    """Den Strom von `sd.play` schliessen: Danach ist sein Zeiger NULL statt dangling."""
    letzter = getattr(sd, "_last_callback", None)
    if letzter is None or getattr(letzter.stream, "closed", True):
        return
    try:
        sd.stop()
    except Exception:
        log.debug("UI-Ton liess sich nicht schliessen.", exc_info=True)


def aktuell_halten(sd=None) -> bool:
    """Vor dem Oeffnen eines Mikrofons rufen. True = Geraeteliste wurde neu eingelesen."""
    global _vergeblich
    windows = windows_mikrofone()
    if windows is None:
        return False
    with _sperre:
        if sd is None:
            import sounddevice as sd
        portaudio = portaudio_mikrofone(sd)
        if portaudio is None or portaudio == windows or windows == _vergeblich:
            return False
        offen = _offene_stroeme()
        if offen:
            log.warning("Audiogeraete haben sich geaendert, aber %d Strom offen — "
                        "Geraeteliste wird beim naechsten Aufnahmestart nachgezogen.", offen)
            return False
        _schliesse_toene(sd)
        try:
            sd._terminate()
        except Exception:
            log.exception("PortAudio liess sich nicht beenden — Geraeteliste bleibt alt.")
            return False
        try:
            sd._initialize()
        except Exception:
            log.exception("PortAudio-Neustart fehlgeschlagen — zweiter Versuch.")
            sd._initialize()
        nachher = portaudio_mikrofone(sd)
        _vergeblich = windows if nachher != windows else None
        log.info("Audiogeraete geaendert — Geraeteliste neu eingelesen: %s.",
                 ", ".join(windows) or "kein Mikrofon")
        return True
