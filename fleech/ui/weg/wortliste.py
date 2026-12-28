"""Eine Liste von Einträgen an der Station Wörter: hinzufügen, ändern, entfernen, suchen.

Lange Listen stehen gekürzt da und öffnen sich auf Wunsch ganz. Entfernen gilt sofort und
lässt sich zurücknehmen, solange die Seite offen ist. „Rückgängig“ steht dort, wo die Zeile
war: In einer langen Liste wäre es an einem festen Platz oft nicht zu sehen. „Als Text
bearbeiten“ zeigt die rohen Zeilen, für alle, die viele Einträge auf einmal einfügen oder
umsortieren.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ...i18n import tr
from ..umbruch import Umbruch
from ..widgets import _suchfeld
from .bindung import Textfeld
from .eintragsform import Eintragsform
from .knopf import Knopf
from .listenquelle import Zeile
from .listenzeilen import ZURUECK, Zeilenliste
from .satz import HOECHSTBREITE
from .satzseite import notiz

KURZ = 8             # so viele Einträge stehen ungefragt da


class Wortliste(QWidget):
    geaendert = Signal()
    einsprechen = Signal(str)        # richtige Schreibweise

    def __init__(self, quelle, name: str, leer: str, einsprechbar: bool = False, parent=None):
        super().__init__(parent)
        self.quelle, self._leer, self._einsprechbar = quelle, leer, einsprechbar
        self._alle = False
        self._stand: list | None = None
        self._geloescht: list = []                       # (Sicherung, Name, Stelle)
        self._formular: Eintragsform | None = None
        self._textfeld: Textfeld | None = None
        self.setMaximumWidth(HOECHSTBREITE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 8)
        lay.setSpacing(4)
        self.neu: Eintragsform | None = None
        if quelle.neu_moeglich:
            self.neu = Eintragsform(quelle)
            self.neu.fertig.connect(self._merke_neues)
            lay.addWidget(self.neu)
        self.suche = _suchfeld(tr("Suchen"))
        self.suche.setAccessibleName(tr("{liste} durchsuchen", liste=name))
        self.suche.setMaximumWidth(280)
        self.suche.textChanged.connect(self._gesucht)
        lay.addWidget(self.suche)
        self._hinweis = notiz()
        lay.addWidget(self._hinweis)
        self.liste = Zeilenliste(name, gestrichen=not getattr(quelle, "mehrzeilig", False))
        self.liste.aenderbar = quelle.neu_moeglich
        self.liste.modell.ersatz = getattr(quelle, "ERSATZ", self.liste.modell.ersatz)
        self.liste.setAccessibleDescription(
            tr("Enter ändert den Eintrag, Entf entfernt ihn.") if quelle.neu_moeglich
            else tr("Entf entfernt den Eintrag."))
        self.liste.oeffnen.connect(self._oeffne)
        self.liste.entfernen.connect(self.entferne)
        self.liste.zurueck.connect(self.nimm_zurueck)
        lay.addWidget(self.liste)
        unten = Umbruch(abstand_x=4, abstand_y=0)
        self.mehr = Knopf("", "mehr")
        self.text = Knopf(tr("Als Text bearbeiten"), "text")
        for knopf in (self.mehr, self.text):
            knopf.setze_flach(True)
            knopf.getan.connect(self._getan)
            unten.addWidget(knopf)
        halter = QHBoxLayout()
        halter.setContentsMargins(0, 0, 0, 0)
        halter.addLayout(unten, 1)
        lay.addLayout(halter)
        kuerzel = QShortcut(QKeySequence.Undo, self)
        kuerzel.setContext(Qt.WidgetWithChildrenShortcut)
        kuerzel.activated.connect(self.nimm_zurueck)
        self.refresh()

    # -- Zeigen ---------------------------------------------------------------------------------

    def refresh(self) -> None:
        """Nachsehen, was gespeichert ist. Steht es schon da, bleibt ein offenes Formular offen."""
        zeilen = self.quelle.zeilen()
        if zeilen != self._stand:
            self._stand = zeilen
            self._zeige()
        if self._textfeld is not None:
            self._textfeld.setze(self.quelle.roh())

    def _treffer(self) -> list:
        suche = self.suche.text().casefold().split()
        # Neueste zuerst: Was man gerade gemerkt hat, steht direkt unter dem Formular.
        return [(i, z) for i, z in reversed(list(enumerate(self._stand or [])))
                if all(t in f"{z.links} {z.rechts}".casefold() for t in suche)]

    def _zeige(self) -> None:
        self._formular = None
        treffer, gesamt = self._treffer(), len(self._stand or [])
        # Die Zeile „Rückgängig“ zählt mit, damit nach dem Entfernen nichts verrutscht.
        weg = len(self._geloescht[-1:])
        gezeigt = treffer if self._alle else treffer[:KURZ - weg]
        if weg:
            _sicherung, name, stelle = self._geloescht[-1]
            oben = sum(i >= stelle for i, _z in gezeigt)
            gezeigt = [*gezeigt[:oben], (ZURUECK, Zeile("", tr("„{name}“ entfernt.", name=name))),
                       *gezeigt[oben:]]
        self.liste.setze(gezeigt)
        als_text = self._textfeld is not None and not self._textfeld.isHidden()
        self.liste.setHidden(als_text or not gezeigt)
        self.suche.setHidden(als_text or gesamt + len(self._geloescht) <= KURZ)
        if self.neu is not None:
            self.neu.setHidden(als_text)
        hinweis = ("" if treffer or als_text or (weg and not self.suche.text())
                   else tr("Nichts gefunden.") if gesamt else self._leer)
        self._hinweis.setText(hinweis)
        self._hinweis.setHidden(not hinweis)
        self.mehr.setText(tr("Weniger zeigen") if self._alle else
                          tr("Alle {n} zeigen", n=len(treffer)))
        self.mehr.setHidden(als_text or len(treffer) + weg <= KURZ)
        self.mehr.updateGeometry()
        self.text.setHidden(not self.quelle.als_text)
        self.text.setText(tr("Als Liste zeigen") if als_text else tr("Als Text bearbeiten"))
        self.text.updateGeometry()

    def _gesucht(self, _text: str) -> None:
        self._zeige()

    def _getan(self, tat: str) -> None:
        if tat == "mehr":
            self._alle = not self._alle
            self._zeige()
        else:
            self._wechsle_ansicht()

    def _wechsle_ansicht(self) -> None:
        if self._textfeld is None:
            self._textfeld = Textfeld(tr(self.quelle.als_text), "\n", "")
            self._textfeld.feld.setFixedHeight(260)
            self._textfeld.eingegeben.connect(self._text_getippt)
            self._textfeld.setHidden(True)
            self.layout().insertWidget(self.layout().indexOf(self.liste), self._textfeld)
        self.schreibe_offenes()
        self._textfeld.setze(self.quelle.roh())
        zeigen = self._textfeld.isHidden()
        self._textfeld.setHidden(not zeigen)
        self._zeige()
        if zeigen:
            self._textfeld.feld.setFocus(Qt.OtherFocusReason)

    # -- Ändern ----------------------------------------------------------------------------------

    def _fertig(self) -> None:
        self.refresh()
        self.geaendert.emit()

    def _vergiss_rueckgaengig(self) -> None:
        """Die gemerkten Stellen gelten nur, solange nichts anderes die Liste ändert."""
        self._geloescht = []

    def _merke_neues(self, links: str, rechts: str) -> None:
        self.quelle.merke(links, rechts)
        self._vergiss_rueckgaengig()
        self.neu.leere()
        self.suche.clear()
        self._fertig()

    def nimm_auf(self, roh: str) -> None:
        """Eine fertige Zeile, etwa der Vorschlag aus dem Einsprechen. Geht sie nicht, steht
        sie mit dem Grund im Formular."""
        zeile = self.quelle.lies(roh)
        grund = self.quelle.pruefe(zeile.links, zeile.rechts)
        if grund:
            self._zeige()
            self.neu.fuelle(zeile.links, zeile.rechts)
            self.neu.zeige_hinweis(grund)
            self.neu.erstes_feld().setFocus(Qt.TabFocusReason)
        else:
            self._merke_neues(zeile.links, zeile.rechts)

    def _oeffne(self, stelle: int) -> None:
        self._zeige()
        zeile = self._stand[stelle]
        self._formular = form = Eintragsform(
            self.quelle, stelle, self._einsprechbar and not zeile.stumm)
        form.fuelle(zeile.links, zeile.rechts)
        form.fertig.connect(self._aendere)
        form.getan.connect(self._tat)
        form.hoehe_geaendert.connect(self.liste.formular_geaendert)
        self.liste.zeige_formular(stelle, form)
        form.erstes_feld().setFocus(Qt.OtherFocusReason)

    def _schliesse(self) -> None:
        self._zeige()
        self.liste.setFocus(Qt.OtherFocusReason)

    def _aendere(self, links: str, rechts: str) -> None:
        self.quelle.merke(links, rechts, self._formular.stelle)
        self._vergiss_rueckgaengig()
        self._fertig()
        self._schliesse()

    def _tat(self, tat: str) -> None:
        stelle = self._formular.stelle
        if tat == "entfernen":
            self.entferne(stelle)
        elif tat == "einsprechen":
            self.einsprechen.emit(self._stand[stelle].rechts)
        else:
            self._schliesse()

    def _text_getippt(self, zeilen: list[str]) -> None:
        self.quelle.setze_roh(zeilen)
        self._vergiss_rueckgaengig()
        self._fertig()

    def schreibe_offenes(self) -> None:
        if self._textfeld is not None:
            self._textfeld.uebernimm()

    # -- Entfernen und Rückgängig ------------------------------------------------------------------

    def entferne(self, stelle: int) -> None:
        name = self._stand[stelle].rechts.splitlines()[0]
        self._geloescht.append((self.quelle.entnimm(stelle), name, stelle))
        self._fertig()
        self.liste.setFocus(Qt.OtherFocusReason)
        # Hinter die Zeile „Rückgängig“: Noch einmal Entf nimmt den nächsten Eintrag.
        self.liste.waehle(self._reihe(ZURUECK) + 1)

    def nimm_zurueck(self) -> None:
        if not self._geloescht:
            return
        sicherung, _name, stelle = self._geloescht.pop()
        self.quelle.lege_zurueck(sicherung)
        self._fertig()
        reihe = self._reihe(stelle)
        if reihe >= 0:                                    # mit Strg+Z auch von weit weg
            self.liste.setFocus(Qt.OtherFocusReason)
            self.liste.zeige_zeile(reihe)

    def _reihe(self, stelle: int) -> int:
        """In welcher Reihe der Liste dieser Eintrag steht; -1 = gerade nicht zu sehen."""
        return next((r for r, (s, _z) in enumerate(self.liste.modell.zeilen) if s == stelle), -1)

    # -- Aus der Suche in der Kopfzeile -------------------------------------------------------------

    def _zeige_liste(self, suchtext: str) -> None:
        if self._textfeld is not None and not self._textfeld.isHidden():
            self._wechsle_ansicht()
        self.suche.setText(suchtext)
        self._alle = True
        self._zeige()

    def zeige_eintrag(self, stelle: int, roh: str) -> None:
        """Diesen Eintrag wählen; Enter ändert ihn. `stelle` kann inzwischen verrutscht sein."""
        zeilen = self.quelle.roh()
        if not (stelle < len(zeilen) and zeilen[stelle] == roh):
            stelle = zeilen.index(roh) if roh in zeilen else -1
        if self._reihe(stelle) < 0 or self.liste.isHidden():
            self._zeige_liste("")
        self.liste.setFocus(Qt.TabFocusReason)
        self.liste.zeige_zeile(max(0, self._reihe(stelle)))

    def zeige_gefilterte(self, suchtext: str) -> None:
        self._zeige_liste(suchtext)
        self.liste.setFocus(Qt.TabFocusReason)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._geloescht:               # wer die Seite verlässt, hat sich entschieden
            self._vergiss_rueckgaengig()
            self._zeige()
