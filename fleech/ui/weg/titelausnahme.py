"""Eine Ausnahme nach Fenstertitel anlegen: „Steht im Titel von Code „Notizen“, gilt …“.

Den Titel sieht man nicht, solange man in Fleech steht. Darum stehen darunter die Titel der
zuletzt benutzten Fenster dieser App zum Anklicken, zuerst der Teil, der sich nicht ändert.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import tr
from ...profiles import anzeigename
from ..umbruch import Umbruch
from .eingabe import Eingabe
from .knopf import Knopf
from .satz import Satz
from .satzseite import notiz
from .diktatbild import app_name
from .formatquelle import kurz
from .wort import Auswahl


class Titelausnahme(QWidget):
    fertig = Signal(str, str, str)       # App, Titel, Name des Formats
    umgebaut = Signal()                  # andere Titel stehen zur Wahl

    def __init__(self, quelle, profil: dict, parent=None):
        super().__init__(parent)
        self._quelle, self._profil = quelle, profil
        self.app = Auswahl(tr("App"), [], None, fremd=app_name)
        self.app.oeffnet.connect(self._lies_apps)
        self.app.gewaehlt.connect(self._app_gewaehlt)
        self.titel = Eingabe(tr("Fenstertitel enthält"), "", tr("Wort im Titel"))
        self.titel.eingegeben.connect(self._pruefe)
        self.format = Auswahl(tr("Format bei diesem Titel"), [], None, fremd=anzeigename)
        self.format.oeffnet.connect(self._lies_formate)
        self.format.gewaehlt.connect(self._pruefe)
        self.satz = Satz(tr("Neue Ausnahme: Steht im Fenstertitel von {app} der Text {titel}, gilt "
                            "{format}."),
                         {"app": self.app, "titel": self.titel, "format": self.format})
        self.merken = Knopf(tr("Ausnahme merken"), "merken", "rahmen")
        self.merken.setze_flach(True)
        self.merken.clicked.connect(self._merke)
        self.hinweis = notiz()
        self.wahl = QWidget()
        self._reihe = Umbruch(self.wahl, abstand_x=4, abstand_y=2)
        self._gezeigt: list | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(2)
        lay.addWidget(self.satz)
        lay.addWidget(self.hinweis)
        lay.addWidget(self.wahl)
        knopfreihe = QWidget()
        Umbruch(knopfreihe).addWidget(self.merken)
        lay.addWidget(knopfreihe)
        self.leere()

    def leere(self) -> None:
        """Vorbelegt mit dem, was wohl gemeint ist: eine Ausnahme für die eigene App, oder
        dieses Format für eine fremde."""
        from ...formatpflege import feste_apps

        eigene = feste_apps(self._profil)[0]
        self._lies_formate()
        self.app.setze(eigene[0] if eigene else None)
        self.format.setze(None if eigene else str(self._profil.get("name", "")))
        self.titel.setze("")
        self._pruefe()
        self.zeige_titel()

    def _lies_apps(self) -> None:
        from ...formatpflege import feste_apps

        self.app.setze_optionen(self._quelle.apps(erst=feste_apps(self._profil)[0]))

    def _lies_formate(self) -> None:
        self.format.setze_optionen([(str(p.get("name", "")), anzeigename(p.get("name", "")))
                                    for p in self._quelle.formate()])

    def _app_gewaehlt(self, _app) -> None:
        self._pruefe()
        self.zeige_titel()

    def _pruefe(self, _wert=None) -> None:
        self.merken.setEnabled(bool(self.app.wert() and self.titel.wert() and self.format.wert()))

    def zeige_titel(self) -> None:
        """Vorschläge aus den Fenstern, die zuletzt vorn waren. Läuft im Sekundentakt mit."""
        app = self.app.wert() or ""
        titel = self._quelle.titel_zur_wahl(app) if app else []
        if [app, *titel] == self._gezeigt:
            return
        self._gezeigt = [app, *titel]
        while self._reihe.count():
            alt = self._reihe.takeAt(0).widget()
            alt.setHidden(True)
            alt.deleteLater()
        for t in titel:
            knopf = Knopf(tr("„{titel}“", titel=kurz(t)), t)
            knopf.setze_flach(True)
            knopf.setToolTip(t if len(t) > len(kurz(t)) else "")
            knopf.getan.connect(self._nimm_titel)
            self._reihe.addWidget(knopf)
        self.wahl.setHidden(not titel)
        self.hinweis.setText("" if not app else tr("Zuletzt dort im Titel:") if titel else
                             tr("Wechsle einmal zu {app} und zurück, dann stehen hier Titel zur "
                                "Wahl.", app=app_name(app)))
        self.hinweis.setHidden(not app)
        self.updateGeometry()
        self.umgebaut.emit()

    def _nimm_titel(self, titel: str) -> None:
        self.titel.setze(titel)
        self._pruefe()

    def _merke(self) -> None:
        self.fertig.emit(self.app.wert(), self.titel.wert(), self.format.wert())
