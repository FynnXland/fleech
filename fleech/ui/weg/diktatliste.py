"""Die rollende Liste der Diktate: Tagesköpfe und Einträge verschiedener Höhe.

Kein `QListWidget` und kein Layout. Ein Eintrag wächst beim Öffnen an Ort und Stelle;
ein `QVBoxLayout` mit Hunderten Zeilen fragte dabei jede mehrfach nach ihrer Höhe. Hier
wird einmal von oben nach unten gesetzt. Was gerade im Blick ist, bleibt dabei stehen.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QWidget

from ...i18n import tr
from ..pages.anzeigetext import datum
from ..theme import BG, FS_TEXT, TEXT
from .eintrag import FLACH_UNTER, Eintrag, Masse, masse


def tagesname(tag: _dt.date, heute: _dt.date | None = None) -> str:
    heute = heute or _dt.date.today()
    if tag == heute:
        return tr("Heute")
    return tr("Gestern") if tag == heute - _dt.timedelta(days=1) else datum(tag)


class _Tageskopf(QLabel):
    def __init__(self, tag: _dt.date, parent=None):
        super().__init__(tagesname(tag), parent)
        self.setIndent(0)
        self._rand = 0

    def ordne(self, m: Masse) -> int:
        if m.rand != self._rand:
            self._rand = m.rand
            self.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; font-weight: 600;"
                               f" padding: 16px {m.rand}px 4px {m.rand}px;")
        return 38


class Diktatliste(QScrollArea):
    ende_naht = Signal()          # Nachladen, bevor man unten ankommt

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setObjectName("diktatliste")
        self._inhalt = QWidget()
        self._inhalt.setObjectName("diktatinhalt")
        self.setStyleSheet(f"QScrollArea#diktatliste {{ background: {BG}; border: none; }}"
                           f"QWidget#diktatinhalt {{ background: {BG}; }}")
        self.setWidget(self._inhalt)
        self._reihe: list[QWidget] = []            # Tagesköpfe und Einträge, von oben
        self._eintraege: dict[int, Eintrag] = {}
        self._fuss: QWidget | None = None          # Bestand oder Leerstand
        self._ordnet = False
        self.verticalScrollBar().valueChanged.connect(self._pruefe_ende)
        # Nicht mitten im Rollen: Erst wird das Bild fertig, dann nachgeladen.
        self._nachladen = QTimer(self)
        self._nachladen.setSingleShot(True)
        self._nachladen.setInterval(0)
        self._nachladen.timeout.connect(self.ende_naht)

    # -- Inhalt ------------------------------------------------------------------------

    def eintrag(self, nummer: int) -> Eintrag | None:
        return self._eintraege.get(nummer)

    def eintraege(self) -> list[Eintrag]:
        return [w for w in self._reihe if isinstance(w, Eintrag)]

    def setze(self, daten: list[dict], neu_bauen) -> None:
        """Auf `daten` bringen. Was es schon gibt, bleibt dasselbe Widget, samt Fokus und
        angefangener Verbesserung. `neu_bauen(dict) → Eintrag` für den Rest."""
        alt, self._eintraege = self._eintraege, {}
        koepfe = [w for w in self._reihe if isinstance(w, _Tageskopf)]
        self._reihe = []
        heute, tag = _dt.date.today(), None
        for d in daten:
            neuer_tag = _dt.datetime.fromtimestamp(d["ts"]).date()
            # Über den Diktaten von heute steht kein „Heute“, das versteht sich.
            if neuer_tag != tag and not (tag is None and neuer_tag == heute):
                self._reihe.append(_Tageskopf(neuer_tag, self._inhalt))
            tag = neuer_tag
            w = alt.pop(d["id"], None)
            if w is None:
                w = neu_bauen(d)
                w.setParent(self._inhalt)
            else:
                w.setze_eintrag(d)
            self._eintraege[d["id"]] = w
            self._reihe.append(w)
        for w in [*alt.values(), *koepfe]:
            w.hide()
            w.deleteLater()

    def setze_fuss(self, fuss: QWidget | None) -> None:
        """Steht unter dem letzten Eintrag; braucht `ordne(masse) → Höhe`."""
        if self._fuss is not None and self._fuss is not fuss:
            self._fuss.hide()
            self._fuss.deleteLater()
        self._fuss = fuss
        if fuss is not None:
            fuss.setParent(self._inhalt)

    # -- Anordnung ---------------------------------------------------------------------

    def masse(self) -> Masse:
        return masse(self.viewport().width(), self.window().height() < FLACH_UNTER)

    def anker(self, w: QWidget | None = None) -> tuple[QWidget, int] | None:
        """Ein Widget und sein Abstand zur Oberkante. `ordne(anker)` stellt ihn wieder her."""
        oben = self.verticalScrollBar().value()
        if w is None:
            w = next((r for r in self._reihe if r.y() + r.height() > oben), None)
        return None if w is None else (w, w.y() - oben)

    def ordne(self, anker: tuple[QWidget, int] | None = None) -> None:
        if self._ordnet:
            return
        self._ordnet = True
        # Mit und ohne Rollbalken ist die Fläche verschieden breit; dann ein zweites Mal.
        for _ in range(2):
            m, y = self.masse(), 0
            for w in [*self._reihe, *([self._fuss] if self._fuss else [])]:
                h = w.ordne(m)
                w.setGeometry(0, y, m.breite, h)
                if w.isHidden():
                    w.show()
                y += h
            self._inhalt.resize(m.breite, max(y, 1))
            if self.viewport().width() == m.breite:
                break
        self._ordnet = False
        if anker is not None and (anker[0] in self._reihe):
            self.verticalScrollBar().setValue(anker[0].y() - anker[1])
        self._pruefe_ende()

    def zeige(self, w: QWidget) -> None:
        """So weit rollen, dass `w` zu sehen ist; ist es zu hoch, dann sein Anfang."""
        balken, hoehe = self.verticalScrollBar(), self.viewport().height()
        if w.y() < balken.value() or w.height() >= hoehe:
            balken.setValue(w.y())
        elif w.y() + w.height() > balken.value() + hoehe:
            balken.setValue(w.y() + w.height() - hoehe)

    def zeige_teil(self, w: QWidget, teil: QWidget) -> None:
        """`teil` von `w` sichtbar machen, etwa das Feld unter einem langen Text."""
        balken, unten = self.verticalScrollBar(), w.y() + teil.y() + teil.height() + 12
        balken.setValue(max(balken.value(), unten - self.viewport().height()))

    def _pruefe_ende(self, *_args) -> None:
        balken = self.verticalScrollBar()
        if balken.maximum() - balken.value() < 2 * self.viewport().height():
            self._nachladen.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._ordnet:
            self.ordne(self.anker())
