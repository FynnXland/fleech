"""Die Zeile unter einer Seite, die nur erscheint, wenn das Speichern scheitert.

Jede Änderung wird sofort gespeichert. Scheitert das, stehen hier der Grund, was das für die
Änderung heißt, und „Erneut versuchen“. Eine Meldung nach jedem gelungenen Speichern gibt es
nicht: Was immer kommt, liest niemand, und die eine, die zählt, fiele nicht mehr auf.
"""

from __future__ import annotations

import errno

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ...i18n import tr
from ..theme import DANGER_TEXT, FS_TEXT, style_button


def fehlergrund(fehler: Exception | None) -> str:
    """Ein Satz, warum die Einstellungen nicht geschrieben wurden."""
    if isinstance(fehler, PermissionError):
        return tr("Die Einstellungsdatei ist gesperrt oder schreibgeschützt.")
    if isinstance(fehler, OSError) and fehler.errno == errno.ENOSPC:
        return tr("Auf dem Laufwerk ist kein Platz mehr.")
    return tr("Die Einstellungsdatei ließ sich nicht schreiben.")


class Speicherfuss(QWidget):
    """`erneut`: Callable ohne Argumente, das noch einmal speichert und `melde()` ruft."""

    def __init__(self, erneut, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 0)
        lay.setSpacing(10)
        self._fehler = QLabel("")
        self._fehler.setWordWrap(True)
        self._fehler.setStyleSheet(f"color: {DANGER_TEXT}; font-size: {FS_TEXT}pt;")
        self._erneut = style_button(QPushButton(tr("Erneut versuchen")))
        self._erneut.clicked.connect(erneut)
        lay.addWidget(self._fehler, 1)
        lay.addWidget(self._erneut)
        self.hide()

    def melde(self, gespeichert: bool, fehler: Exception | None = None) -> None:
        """Ergebnis eines Speichervorgangs. Erfolg = still."""
        if not gespeichert:
            self._fehler.setText(tr(
                "Nicht gespeichert: {grund} Die Änderung gilt, bis Fleech beendet wird.",
                grund=fehlergrund(fehler)))
        self.setHidden(gespeichert)
