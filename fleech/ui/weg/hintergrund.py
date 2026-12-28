"""Etwas Langsames im Hintergrund holen, ohne das Fenster anzuhalten."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal


class Hintergrund(QObject):
    """`starte(fn)` ruft `fn` in einem Thread auf, `da` bringt das Ergebnis zurück.

    Ohne Eltern anlegen: Stirbt die Seite vorher, lebt der Bote noch, bis der Thread fertig
    ist, und sein Ergebnis verhallt.
    """

    da = Signal(object)

    def __init__(self):
        super().__init__()
        self.laeuft = False
        self.da.connect(self._fertig)

    def starte(self, fn, name: str) -> bool:
        if self.laeuft:
            return False
        self.laeuft = True
        threading.Thread(target=self._hole, args=(fn,), daemon=True, name=name).start()
        return True

    def _hole(self, fn) -> None:
        self.da.emit(fn())

    def _fertig(self, _wert) -> None:
        self.laeuft = False
