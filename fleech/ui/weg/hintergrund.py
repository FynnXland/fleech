"""Etwas Langsames im Hintergrund holen, ohne das Fenster anzuhalten."""

from __future__ import annotations

import threading
from functools import partial

from PySide6.QtCore import QObject, QTimer, Signal

# Boten, deren Ergebnis noch unterwegs ist. Ohne diese Referenz hielte sie nur der Thread.
_unterwegs: set = set()


def _lasse_los(teile: list) -> None:
    teile.clear()


class Hintergrund(QObject):
    """`starte(fn)` ruft `fn` in einem Thread auf, `da` bringt das Ergebnis zurück.

    Ohne Eltern anlegen: Stirbt die Seite vorher, lebt der Bote noch, bis das Ergebnis da
    ist, und es verhallt. Er selbst und alles, was `fn` festhält (oft über eine gebundene
    Methode das ganze Fenster), sterben immer im Fenster-Thread und nie in einem Signal.
    Ließe der Thread die letzte Referenz fallen, griffe Qt auf Gelöschtes zu.
    """

    da = Signal(object)
    _geholt = Signal(object)         # aus dem Thread; `da` folgt daraus im Fenster-Thread

    def __init__(self):
        super().__init__()
        self.laeuft = False
        self._auftrag: tuple | None = None       # (Thread, fn)
        self._geholt.connect(self._fertig)

    def starte(self, fn, name: str) -> bool:
        if self.laeuft:
            return False
        self.laeuft = True
        faden = threading.Thread(target=self._hole, args=(fn,), daemon=True, name=name)
        self._auftrag = (faden, fn)
        _unterwegs.add(self)
        faden.start()
        return True

    def _hole(self, fn) -> None:
        self._geholt.emit(fn())

    def _fertig(self, wert) -> None:
        faden, fn = self._auftrag
        faden.join()             # ist nach dem Melden sofort zu Ende und hält dann nichts mehr
        self._auftrag = None
        QTimer.singleShot(0, partial(_lasse_los, [self, fn]))
        _unterwegs.discard(self)
        self.laeuft = False
        self.da.emit(wert)       # im selben Zug: Wer `laeuft` sieht, hat auch das Ergebnis
