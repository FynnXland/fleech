"""Alle Formate untereinander; eines ist offen.

Zeilen hängen am gespeicherten Eintrag selbst, nicht an Name oder Stelle: Umbenennen und
Umordnen trifft so nie das falsche Format.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ... import formatpflege as pflege
from ...i18n import tr
from ..umbruch import Umbruch
from ..widgets import RueckgaengigLeiste
from .formatzeile import Formatzeile
from .knopf import Knopf
from .satzseite import notiz


class Formatliste(QWidget):
    geaendert = Signal()
    anweisung = Signal(str)
    wahl_umbenannt = Signal()
    klappt = Signal(object)              # Kopf der Zeile, bevor sich die Höhen ändern
    geklappt = Signal(object)            # und danach
    gelandet = Signal(object)            # hierhin soll die Seite rollen
    umgebaut = Signal()                  # Bedienelemente kamen dazu: Tab neu ordnen

    def __init__(self, quelle, parent=None):
        super().__init__(parent)
        self._quelle = quelle
        self.zeilen: list[Formatzeile] = []
        self._geloescht: tuple[int, dict] | None = None
        self._war_aus = quelle.aus
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._liste = QVBoxLayout()
        self._liste.setSpacing(0)
        lay.addLayout(self._liste)
        self.zurueck = RueckgaengigLeiste(self.nimm_zurueck)
        self._liste.addWidget(self.zurueck)
        self.fuss = QWidget()
        reihe = Umbruch(self.fuss)
        self.neu = Knopf(tr("Format anlegen"), "neu", "rahmen")
        self.neu.clicked.connect(self.lege_an)
        reihe.addWidget(self.neu)
        lay.addSpacing(10)
        lay.addWidget(self.fuss)
        lay.addSpacing(6)
        self.unbenutzt = notiz()
        lay.addWidget(self.unbenutzt)
        kuerzel = QShortcut(QKeySequence.Undo, self)
        kuerzel.setContext(Qt.WidgetWithChildrenShortcut)
        kuerzel.activated.connect(self._strg_z)

    # -- Zeigen ------------------------------------------------------------------------------

    def refresh(self) -> None:
        aus = self._quelle.aus
        if aus != self._war_aus:
            self._war_aus = aus
            self._verwirf()              # das gelöschte Format stünde jetzt nicht in der Liste
        self.fuss.setHidden(aus)
        formate = self._quelle.geltende()
        if [id(p) for p in formate] != [id(z.profil) for z in self.zeilen]:
            self._baue(formate)
        for zeile in self.zeilen:
            zeile.refresh()
        text = "" if aus else self._quelle.lange_unbenutzt()
        self.unbenutzt.setText(text)
        self.unbenutzt.setHidden(not text)

    def _baue(self, formate: list[dict]) -> None:
        alte = {id(z.profil): z for z in self.zeilen}
        while self._liste.count():
            self._liste.takeAt(0)
        self.zeilen = []
        for profil in formate:
            zeile = alte.pop(id(profil), None)
            if zeile is None:
                zeile = Formatzeile(self._quelle, profil, self)
                zeile.umgeklappt.connect(self._klappe)
            self.zeilen.append(zeile)
            self._liste.addWidget(zeile)
        for zeile in alte.values():
            zeile.setHidden(True)
            zeile.deleteLater()
        # Die Leiste steht dort, wo das gelöschte Format stand: Dort sieht man gerade hin.
        stelle = min(self._geloescht[0], len(self.zeilen)) if self._geloescht else 0
        self._liste.insertWidget(stelle, self.zurueck)

    def offene(self) -> Formatzeile | None:
        return next((z for z in self.zeilen if z.innen is not None), None)

    def zeile(self, profil: dict) -> Formatzeile:
        return next(z for z in self.zeilen if z.profil is profil)

    # -- Aufklappen -------------------------------------------------------------------------------

    def _klappe(self) -> None:
        zeile = self.sender()
        self.klappt.emit(zeile.kopf)
        zu = zeile.innen is not None
        self.schliesse()
        if not zu:
            self._oeffne(zeile)
        self.geklappt.emit(zeile.kopf)

    def klappe_auf(self, profil: dict) -> Formatzeile | None:
        """Dieses Format öffnen, ein anderes geht dafür zu. None = gibt es nicht (mehr)."""
        zeile = next((z for z in self.zeilen if z.profil is profil), None)
        if zeile is not None and zeile.innen is None:
            self.schliesse()
            self._oeffne(zeile)
        return zeile

    def schliesse(self) -> None:
        offen = self.offene()
        if offen is not None:
            offen.schliesse()

    def _oeffne(self, zeile: Formatzeile):
        innen = zeile.oeffne()
        innen.geaendert.connect(self._geaendert)
        innen.loeschen.connect(self._loesche)
        innen.verschoben.connect(self._verschiebe)
        innen.anweisung.connect(self.anweisung)
        innen.wahl_umbenannt.connect(self.wahl_umbenannt)
        innen.ausnahme.umgebaut.connect(self.umgebaut)
        self.umgebaut.emit()
        return innen

    # -- Ändern -------------------------------------------------------------------------------------

    def _geaendert(self) -> None:
        self._verwirf()
        self.refresh()                   # eine App kann vorher einem anderen gehört haben
        self.geaendert.emit()

    def lege_an(self) -> None:
        self._verwirf()
        profil = self._quelle.items[pflege.lege_an(self._quelle.items)]
        self.schliesse()
        self.refresh()
        zeile = self.zeile(profil)
        innen = self._oeffne(zeile)
        innen.mehr.oeffne()
        self.geaendert.emit()
        self.gelandet.emit(zeile)
        innen.name.setFocus(Qt.OtherFocusReason)

    def _verschiebe(self, platz: int) -> None:
        profil = self.offene().profil
        self._verwirf()
        if pflege.verschiebe(self._quelle.items, profil, platz):
            self.refresh()
            self.geaendert.emit()
            self.gelandet.emit(self.zeile(profil))

    def _loesche(self) -> None:
        profil = self.offene().profil
        stelle = next(i for i, p in enumerate(self._quelle.items) if p is profil)
        platz = self.zeilen.index(self.offene())
        self.schliesse()
        if pflege.loesche(self._quelle.items, stelle) is None:
            return
        self._geloescht = (platz, profil)
        self._stelle = stelle
        self.refresh()
        self.zurueck.zeige(tr("„{name}“ gelöscht.", name=pflege.name_von(profil)))
        self.zurueck._knopf.setFocus(Qt.OtherFocusReason)
        self.geaendert.emit()
        self.gelandet.emit(self.zurueck)

    def nimm_zurueck(self) -> bool:
        if self._geloescht is None:
            return False
        profil = self._geloescht[1]
        self._verwirf()
        pflege.lege_zurueck(self._quelle.items, self._stelle, profil)
        self.refresh()
        self.geaendert.emit()
        zeile = self.zeile(profil)
        zeile.kopf.setFocus(Qt.OtherFocusReason)
        self.gelandet.emit(zeile)
        return True

    def _strg_z(self) -> None:
        offen = self.offene()
        if offen is None or not offen.innen.nimm_zurueck():
            self.nimm_zurueck()

    def _verwirf(self) -> None:
        self._geloescht = None
        self.zurueck.verwerfen()

    def verlassen(self) -> None:
        """Wer die Seite verlässt, hat sich entschieden."""
        self._verwirf()
        offen = self.offene()
        if offen is not None:
            offen.innen.verwirf()
