"""„Wenn du jetzt in Code diktierst, gilt Coding, weil …“, im Sekundentakt.

Führt die Zuordnung vor, statt sie zu behaupten: Ein Tippfehler in einem Fenstertitel fällt
sonst nie auf, die Ausnahme greift einfach nicht. Der Takt läuft nur, solange man hinsieht.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QLabel

from ...i18n import tr
from ..theme import FS_TEXT, MUTED
from .diktatbild import app_name
from .jetztzeile import ist_fleech_selbst, jetzt_satz
from .satz import HOECHSTBREITE

log = logging.getLogger(__name__)


class Jetztleiste(QLabel):
    gesehen = Signal(str, str)      # fremdes Fenster im Vordergrund (App, Titel)
    aktualisiert = Signal()

    def __init__(self, settings):
        super().__init__("")
        self._settings = settings
        self.letzter_fremder: tuple = ("", "")
        self.setWordWrap(True)
        self.setMaximumWidth(HOECHSTBREITE)
        self.setIndent(0)
        self.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt; padding: 7px 0 6px 0;")
        self.setToolTip(tr(
            "Die App im Vordergrund, das Format, das dort gilt, und warum. Ein Tippfehler "
            "in einer Titel-Regel fällt sonst nie auf: Sie greift einfach stumm nie."))
        self.takt = QTimer(self)
        self.takt.setInterval(1000)
        self.takt.timeout.connect(self.aktualisiere)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.aktualisiere()
        self.takt.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.takt.stop()

    def aktualisiere(self) -> None:
        try:
            from ..windowsfocus import foreground_now

            app, titel = foreground_now()
        except Exception:
            log.debug("Vordergrund nicht abfragbar.", exc_info=True)
            app, titel = "", ""
        # Wer das liest, hat Fleech vorn. Gemeint ist die App, aus der er gerade kam.
        selbst = ist_fleech_selbst(app)
        if app and not selbst:
            self.letzter_fremder = (app, titel)
            self.gesehen.emit(app, titel)
        app, titel = self.letzter_fremder if selbst else (app, titel)
        self.setText(jetzt_satz(self._settings, app, titel, app_name(app)))
        self.aktualisiert.emit()
