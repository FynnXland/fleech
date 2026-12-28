"""Welche Formate der Schnellwechsel in einer bestimmten App anbietet."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ... import appzuordnung as zuordnung
from ...i18n import tr
from ...profiles import anzeigename
from .diktatbild import app_name
from .formatquelle import kurz
from .haken import HakenWort
from .satz import Satz
from .satzseite import notiz
from .wort import Auswahl


class Appwechsel(QWidget):
    geaendert = Signal()
    umgebaut = Signal()                  # andere Haken stehen da

    def __init__(self, quelle, parent=None):
        super().__init__(parent)
        self._quelle = quelle
        self.app = Auswahl(tr("App"), [], None, fremd=app_name)
        self.app.oeffnet.connect(self._lies_apps)
        self.app.gewaehlt.connect(self.refresh)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(2)
        self._lay.addWidget(Satz(tr("In {app} bietet der Schnellwechsel nur an, was hier "
                                    "angehakt ist."), {"app": self.app}))
        self.haken: dict[str, HakenWort] = {}
        self._auswahl: Satz | None = None
        self._gezeigt = None
        self._lay.addWidget(notiz(tr("Ohne einen einzigen Haken gilt wieder die ganze Auswahl.")))
        self.refresh()

    def _lies_apps(self) -> None:
        eigene = self._quelle.settings.profiles.app_quick or {}
        self.app.setze_optionen([
            (app, name, tr("eigene Auswahl") if app.lower() in eigene else "")
            for app, name, _wo in self._quelle.apps(erst=list(eigene))])

    def refresh(self, _app=None) -> None:
        app = self.app.wert()
        stand = zuordnung.schnellwechsel(self._quelle.settings.profiles, app) if app else []
        if [n for n, _an in stand] != self._gezeigt:
            self._gezeigt = [n for n, _an in stand]
            if self._auswahl is not None:
                self._auswahl.setHidden(True)
                self._auswahl.deleteLater()
                self._auswahl = None
            self.haken = {}
            for name in self._gezeigt:
                haken = HakenWort(kurz(anzeigename(name), 28).replace("&", "&&"), False)
                haken.toggled.connect(self._umgehakt)
                self.haken[name] = haken
            if stand:
                woerter = {f"f{i}": h for i, h in enumerate(self.haken.values())}
                self._auswahl = Satz(" ".join(f"{{{n}}}" for n in woerter), woerter)
                self._lay.insertWidget(1, self._auswahl)
            self.umgebaut.emit()
        for name, an in stand:
            self.haken[name].setze_an(an)

    def _umgehakt(self) -> None:
        zuordnung.setze_schnellwechsel(
            self._quelle.settings.profiles, self.app.wert(),
            [n for n, h in self.haken.items() if h.isChecked()])
        self.refresh()
        self.geaendert.emit()
