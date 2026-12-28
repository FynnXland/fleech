"""Vorschläge fürs Wörterbuch: Schreibvarianten und wiederkehrende Korrekturen.

Eine Schreibvariante ist eine Frage, nie eine Behauptung: Die häufigere Form ist nicht
unbedingt die richtige, und zwei ähnliche Wörter können beide stimmen. Darum stehen dort
zwei gleiche Knöpfe. Jede Entscheidung lässt sich zurücknehmen, solange die Seite offen ist.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import tr
from ..pages.anzeigetext import ganzzahl
from ..widgets import RueckgaengigLeiste
from .knopf import Knopf
from .statistikteile import Reihen, Zeile

GEZEIGT, VARIANTEN = 3, 2        # höchstens so viele, davon höchstens so viele Fragen
# Längere Begriffe kürzen Knopf und Satz, sonst sprengt ein Wort ohne Leerzeichen das kleine
# Fenster. Der Tooltip nennt sie ganz.
_KNOPFTEXT, _SATZTEXT = 26, 40


def mal(n: int) -> str:
    return tr("1-mal") if n == 1 else tr("{n}-mal", n=ganzzahl(n))


def _zeile(falsch: str, richtig: str) -> str:
    return f"{falsch} => {richtig}"


def _entschieden(output) -> set[str]:
    return {str(z).strip().lower() for z in
            list(output.dictionary or []) + list(output.dictionary_ignores or [])}


def offene(output, varianten: list, korrekturen: list) -> tuple[list, list]:
    """(Schreibvarianten, Korrekturen), über die noch niemand entschieden hat."""
    weg = _entschieden(output)
    # Bei einer Variante steht nicht fest, welche Seite falsch ist: Beide Richtungen zählen.
    fragen = [f for f in varianten if not weg & {
        _zeile(f.haeufig, f.selten).lower(), _zeile(f.selten, f.haeufig).lower()}][:VARIANTEN]
    rest = [k for k in korrekturen if _zeile(k[0], k[1]).lower() not in weg]
    return fragen, rest[:GEZEIGT - len(fragen)]


def _gekuerzt(wort: str, laenge: int = _KNOPFTEXT) -> str:
    return wort if len(wort) <= laenge else wort[:laenge - 1].rstrip() + "…"


class Vorschlaege(QWidget):
    """`on_regel(falsch, richtig)` legt die Regel an und gibt zurück, womit sie wieder
    verschwindet; `on_ignoriert()` meldet eine geänderte Liste abgelehnter Paare."""

    def __init__(self, settings, on_regel=None, on_ignoriert=None):
        super().__init__()
        self._settings, self._on_regel, self._on_ignoriert = settings, on_regel, on_ignoriert
        self._varianten: list = []
        self._korrekturen: list = []
        self._gezeigt = None
        self._zurueck: list[tuple] = []          # (Rückruf oder abgelehnte Zeile, Text)
        self._schmal = False
        self.reihen = Reihen()
        self.leiste = RueckgaengigLeiste(self.nimm_zurueck)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.reihen)
        lay.addWidget(self.leiste)
        QShortcut(QKeySequence(QKeySequence.Undo), self, self.nimm_zurueck,
                  context=Qt.WidgetWithChildrenShortcut)

    def leer(self) -> bool:
        return not self.reihen.zeilen and not self._zurueck

    def zeige(self, varianten: list, korrekturen: list) -> None:
        self._varianten, self._korrekturen = varianten, korrekturen
        self._baue()

    def ordne(self, schmal: bool) -> None:
        self._schmal = schmal
        for zeile in self.reihen.zeilen:
            zeile.ordne(True)            # drei Knöpfe stehen immer unter ihrem Satz

    def _baue(self) -> None:
        fragen, korrekturen = offene(self._settings.output, self._varianten, self._korrekturen)
        if (fragen, korrekturen) == self._gezeigt:
            return
        self._gezeigt = (fragen, korrekturen)
        self.reihen.setze([self._frage(f) for f in fragen]
                          + [self._korrektur(*k) for k in korrekturen])
        self.ordne(self._schmal)

    # -- Zeilen ------------------------------------------------------------------------------

    def _knopf(self, text: str, art: str, tat, falsch: str, richtig: str, tipp: str) -> Knopf:
        knopf = Knopf(text, "", art)
        knopf.setProperty("falsch", falsch)      # am Knopf statt in einem Lambda (Zyklus)
        knopf.setProperty("richtig", richtig)
        knopf.setToolTip(tipp)
        knopf.clicked.connect(tat)
        return knopf

    def _frage(self, f) -> Zeile:
        knoepfe = [self._knopf(
            tr("„{richtig}“ ist richtig", richtig=_gekuerzt(richtig)), "rahmen", self._nimm,
            falsch, richtig, tr("Ersetzt künftig jedes „{falsch}“ durch „{richtig}“ — überall, "
                                "in jedem Diktat — und vergisst „{falsch}“ im Gedächtnis.",
                                falsch=falsch, richtig=richtig))
            for richtig, falsch in ((f.haeufig, f.selten), (f.selten, f.haeufig))]
        for knopf in knoepfe:
            knopf.setAccessibleName(tr("„{richtig}“ ist richtig",
                                       richtig=knopf.property("richtig")))
        knoepfe.append(self._ablehnen(f.haeufig, f.selten))
        return Zeile(mal(f.haeufig_anzahl + f.selten_anzahl), tr(
            "steht da „{a}“ ({n_a}) oder „{b}“ ({n_b}). Welche Schreibweise stimmt?",
            a=_gekuerzt(f.haeufig, _SATZTEXT), n_a=mal(f.haeufig_anzahl),
            b=_gekuerzt(f.selten, _SATZTEXT), n_b=mal(f.selten_anzahl)),
            knoepfe)

    def _korrektur(self, falsch: str, richtig: str, anzahl: int) -> Zeile:
        knoepfe = []
        if self._on_regel is not None:
            knoepfe = [self._knopf(tr("Immer so schreiben"), "rahmen", self._nimm, falsch, richtig,
                                   tr("Ersetzt künftig jedes „{falsch}“ durch „{richtig}“, in "
                                      "jedem Diktat.", falsch=falsch, richtig=richtig)),
                       self._ablehnen(falsch, richtig)]
        return Zeile(mal(anzahl), tr(
            "wurde aus „{falsch}“ „{richtig}“.", falsch=_gekuerzt(falsch, _SATZTEXT),
            richtig=_gekuerzt(richtig, _SATZTEXT)), knoepfe)

    def _ablehnen(self, falsch: str, richtig: str) -> Knopf:
        return self._knopf(tr("Nicht mehr fragen"), "leise", self._ignoriere, falsch, richtig,
                           tr("Steht danach unter Wörter → Deine Wörter → Außerdem. Dort "
                              "entfernt, darf der Vorschlag wieder kommen."))

    # -- Taten ----------------------------------------------------------------------------------

    def _paar(self) -> tuple[str, str]:
        knopf = self.sender()
        return str(knopf.property("falsch")), str(knopf.property("richtig"))

    def _nimm(self) -> None:
        falsch, richtig = self._paar()
        if self._on_regel is None:
            return
        weg = self._on_regel(falsch, richtig)
        if callable(weg):
            self._merke(weg, tr("Gemerkt: „{wort}“.", wort=richtig))
        self._nach_tat()

    def _ignoriere(self) -> None:
        zeile = _zeile(*self._paar()).lower()
        liste = self._settings.output.dictionary_ignores
        if zeile not in _entschieden(self._settings.output):
            liste.append(zeile)
            self._sichere_ablehnung()
            self._merke(zeile, tr("Fleech fragt nicht mehr danach."))
        self._nach_tat()

    def _sichere_ablehnung(self) -> None:
        self._settings.save()
        if self._on_ignoriert is not None:
            self._on_ignoriert()

    def _merke(self, weg, text: str) -> None:
        self._zurueck.append((weg, text))
        self.leiste.zeige(text)

    def _nach_tat(self) -> None:
        self._baue()
        # Die Zeile mit dem gedrückten Knopf ist weg. Der Fokus bleibt hier, sonst finge
        # man mit der Tastatur oben auf der Seite wieder an.
        if self.leiste.offen():
            self.leiste._knopf.setFocus(Qt.OtherFocusReason)

    def nimm_zurueck(self) -> None:
        if not self._zurueck:
            return
        weg, _text = self._zurueck.pop()
        if callable(weg):
            weg()
        elif weg in self._settings.output.dictionary_ignores:
            self._settings.output.dictionary_ignores.remove(weg)
            self._sichere_ablehnung()
        if self._zurueck:
            self.leiste.zeige(self._zurueck[-1][1])
        else:
            self.leiste.verwerfen()
        self._baue()
        if not self._zurueck and self.reihen.zeilen and self.reihen.zeilen[0].knoepfe:
            self.reihen.zeilen[0].knoepfe[0].setFocus(Qt.OtherFocusReason)

    def hideEvent(self, event) -> None:
        self._zurueck = []               # wer die Seite verlässt, hat sich entschieden
        self.leiste.verwerfen()
        super().hideEvent(event)
