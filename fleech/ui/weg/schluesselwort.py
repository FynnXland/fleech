"""Der API-Schlüssel als Wort im Satz: „gespeichert“, „hier eintragen“ oder, wenn schon einer
aus einer Umgebungsvariable kommt, „eigenen eintragen“ (der geht vor).

Gezeigt wird nie, was drinsteht, auch nicht gekürzt. Eingetippt steht er nur im offenen
Feld (verdeckt) und wird mit dem Fenster darunter weggeworfen.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit

from ...i18n import tr
from .eingabe import Eingabe


class Schluesselwort(Eingabe):
    def __init__(self, name: str, parent=None):
        self.gespeichert, self.variable = False, ""
        super().__init__(name, "", "", tr("Schlüssel einfügen und Enter drücken"), parent)

    def zeige(self, gespeichert: bool, variable: str) -> None:
        self.gespeichert, self.variable = gespeichert, "" if gespeichert else variable
        self._wert_geaendert()

    def da(self) -> bool:
        return self.gespeichert or bool(self.variable)

    def satzwert(self) -> str:
        return (tr("gespeichert") if self.gespeichert else
                tr("eigenen eintragen") if self.variable else tr("hier eintragen"))

    def oeffne(self) -> None:
        super().oeffne()
        self._feld.setEchoMode(QLineEdit.Password)

    def _uebernimm(self) -> None:
        feld, self._feld = self._feld, None
        if feld is None:
            return
        neu = feld.text().strip()
        feld.clear()
        if neu:
            self.eingegeben.emit(neu)
