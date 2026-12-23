"""Eine gespeicherte Tonaufnahme (`tonarchiv.py`) abspielen — immer hoechstens eine.

Eigener Ausgabestrom statt `sd.play`: Den teilen sich die UI-Toene, ein Startton
haette die Wiedergabe still abgeloest, und die Anzeige haette weiter „laeuft" gesagt.
Der Strom meldet sich bei `audiodevices` an, damit PortAudio nicht unter ihm neu
startet. Beginnt ein Diktat, haelt `stoppe()` die Wiedergabe an, BEVOR das Mikrofon
aufgeht — sonst naehme es die alte Aufnahme mit auf.

`stoppe()` darf aus jedem Thread kommen (der Aufnahmestart laeuft im Hotkey-Thread):
Es fasst nur den Strom an; Zeitgeber und Signal erledigt der GUI-Thread im Takt.
"""

from __future__ import annotations

import logging
import threading

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

log = logging.getLogger(__name__)

_sperre = threading.Lock()
_strom = None                      # der eine laufende Ausgabestrom


def stoppe() -> None:
    global _strom
    with _sperre:
        strom, _strom = _strom, None
    if strom is not None:
        try:
            strom.close()
        except Exception:
            log.debug("Wiedergabe liess sich nicht schliessen.", exc_info=True)


def _oeffne(audio: np.ndarray, rate: int):
    """Strom oeffnen und starten. Der Callback faengt nur Array und Stelle."""
    global _strom
    import sounddevice as sd

    from .. import audiodevices

    stelle = [0]

    def fuelle(ziel, n, _zeit, _status):
        teil = audio[stelle[0]:stelle[0] + n]
        ziel[:len(teil), 0] = teil
        ziel[len(teil):] = 0
        stelle[0] += n
        if stelle[0] >= len(audio):
            raise sd.CallbackStop

    with audiodevices.sperre():
        strom = audiodevices.merke(sd.OutputStream(
            samplerate=rate, channels=1, dtype="float32", callback=fuelle))
    with _sperre:
        _strom = strom
    strom.start()
    return strom


class TonWiedergabe(QObject):
    geaendert = Signal(int)        # Diktatnummer, die jetzt laeuft; 0 = keine
    fehlgeschlagen = Signal()

    def __init__(self, lies, parent=None):
        """`lies(nummer) -> (Audio, Abtastrate) | None`, in der App `TonArchiv.lies`."""
        super().__init__(parent)
        self._lies = lies
        self.nummer = 0
        self._mein_strom = None
        self._takt = QTimer(self)
        self._takt.setInterval(120)
        self._takt.timeout.connect(self._pruefe)

    def umschalten(self, nummer: int) -> None:
        """Abspielen; laeuft genau diese Aufnahme schon, anhalten."""
        lief = self.nummer
        self.halte_an()
        if nummer == lief:
            return
        try:
            gelesen = self._lies(nummer)
            if gelesen is None:
                raise FileNotFoundError(f"keine Aufnahme zu Diktat {nummer}")
            self._mein_strom = _oeffne(*gelesen)
        except Exception:
            log.warning("Aufnahme zu Diktat %s nicht abspielbar.", nummer, exc_info=True)
            stoppe()
            self.fehlgeschlagen.emit()
            return
        self._melde(nummer)
        self._takt.start()

    def halte_an(self) -> None:
        if self.nummer:
            stoppe()
            self._pruefe()

    def _pruefe(self) -> None:
        """Zu Ende gespielt oder von aussen gestoppt? Dann aufraeumen und melden."""
        strom = self._mein_strom
        if strom is not None and strom is _strom and strom.active:
            return
        self._takt.stop()
        self._mein_strom = None
        if strom is not None and strom is _strom:
            stoppe()
        self._melde(0)

    def _melde(self, nummer: int) -> None:
        if nummer != self.nummer:
            self.nummer = nummer
            self.geaendert.emit(nummer)
