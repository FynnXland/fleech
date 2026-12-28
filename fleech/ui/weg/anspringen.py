"""Eine Stelle auf einer Satzseite zeigen: aufklappen, hinrollen, Fokus (Mixin der Satzseiten)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QWidget

from .ausserdem import Ausserdem
from .satz import Satz
from .suchquelle import norm
from .tabfolge import lesefolge, teile_von


class Anspringen:
    _ziel_teil: QWidget | None = None

    # -- Was die Suche liest -----------------------------------------------------------------

    def suchsaetze(self) -> dict[str, tuple[str, bool]]:
        """Schlüssel → (Satz mit den gespeicherten Werten, steht er gerade da?)"""
        self.lies_neu()
        return {k: (s.fuer_die_suche(), not s.isHidden()) for k, s in self._saetze.items()}

    def lies_neu(self) -> None:
        self.felder.lade()
        self._passe_saetze_an()

    def formatkoepfe(self) -> list:
        return []

    # -- Hinspringen --------------------------------------------------------------------------

    def ziel(self, schluessel: str) -> QWidget:
        """Der Satz zu diesem Schlüssel; Seiten nennen hier, was kein Satz ist."""
        return self._saetze[schluessel]

    def springe(self, schluessel: str, suchtext: str = "") -> None:
        teil = self.ziel(schluessel)
        self.enthuelle(teil)
        bedienelement = _bedienelement(teil, suchtext) or _danach(teil)
        (bedienelement or self).setFocus(Qt.TabFocusReason)
        if isinstance(teil, Satz):
            teil.hebe_hervor()
        self.rolle_zu(teil)

    def enthuelle(self, teil: QWidget) -> None:
        w = teil.parentWidget()
        while w is not None and w is not self:
            if isinstance(w, Ausserdem) and not w.offen():
                w.oeffne()
            w = w.parentWidget()

    def rolle_zu(self, teil: QWidget) -> None:
        self._ziel_teil = teil
        self._rolle()
        QTimer.singleShot(0, self, self._rolle)      # Höhen stehen erst nach dem Umbruch fest

    def _rolle(self) -> None:
        """Ins obere Viertel: So sieht man auch, zu welcher Gruppe es gehört."""
        if self._ziel_teil is None:
            return
        inhalt = self.rollbereich.widget()
        inhalt.layout().activate()
        inhalt.adjustSize()
        y = self._ziel_teil.mapTo(inhalt, QPoint(0, 0)).y()
        self.rollbereich.verticalScrollBar().setValue(
            y - self.rollbereich.viewport().height() // 4)


def _bedienbare(teil: QWidget) -> list[QWidget]:
    return [w for w in lesefolge(teil) if w.isEnabled() and w.isVisible()]


def _bedienelement(teil: QWidget, suchtext: str) -> QWidget | None:
    """Das Wort, das so heißt wie gesucht („Lautstärke“ in „Töne spielen, … laut“), sonst das
    erste."""
    alle, frage = _bedienbare(teil), norm(suchtext)
    passend = [w for w in alle if frage and frage in norm(w.accessibleName())
               and not isinstance(w, Satz)]
    # Der Name des Kästchens ist der ganze Satz: Er passt fast immer und sagt nichts.
    passend.sort(key=lambda w: len(w.accessibleName()))
    return next(iter(passend + alle), None)


def _danach(teil: QWidget) -> QWidget | None:
    """Ein Satz ohne Bedienelement erklärt, was unter ihm steht."""
    lay = teil.parentWidget().layout()
    folge = teile_von(lay)
    for w in folge[folge.index(teil) + 1:] if teil in folge else ():
        if isinstance(w, QWidget) and w.isVisible() and (gefunden := _bedienbare(w)):
            return gefunden[0]
    return None
