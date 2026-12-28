"""Die Leiste über den Diktaten: „Zeigt alle aus allen Apps“, Suche, Sichern.

Der Satz ist der Filter. Er sagt immer die Wahrheit darüber, was darunter steht, und
genau das kommt auch in die Datei. Für alles auf einmal gibt es die Suche in der Kopfzeile.
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from ...auswertung import seit
from ...gruende import kurzform
from ...i18n import N_, tr
from ..theme import BG, FS_TEXT, TRACK
from ..widgets import _suchfeld
from .eintrag import Masse, app_name
from .knopf import Knopf
from .satz import Satz, satzschrift
from .wort import Auswahl

ZEITRAEUME = (("all", N_("alle")), ("day", N_("nur heute")), ("week", N_("die letzten 7 Tage")),
              ("month", N_("die letzten 30 Tage")))


class _Filterwort(Auswahl):
    pt = FS_TEXT         # Beiwerk, kein Einstellungssatz: eine Stufe kleiner


class Verlaufsleiste(QWidget):
    geaendert = Signal()
    sichern = Signal()
    aufbewahren = Signal()

    def __init__(self, mit_aufbewahren: bool = False, parent=None):
        super().__init__(parent)
        self.zeitraum = _Filterwort(tr("Zeitraum"), [(k, tr(t)) for k, t in ZEITRAEUME], "all")
        self.app = _Filterwort(tr("App"), [("", tr("allen Apps"))], "")
        # Steht nur da, wenn man aus der Statistik kommt; „egal“ nimmt ihn wieder weg.
        self.grund = _Filterwort(tr("Grund"), [("", tr("egal"))], "")
        self.satz = Satz(tr("Zeigt {zeitraum} aus {app}"),
                         {"zeitraum": self.zeitraum, "app": self.app, "grund": self.grund})
        for wort in (self.zeitraum, self.app, self.grund):
            wort.gewaehlt.connect(self._melde)
        self.satz.setFont(satzschrift(self.satz.font(), pt=FS_TEXT))
        self.satz.wort_geaendert()
        regel = self.satz.sizePolicy()
        regel.setHorizontalPolicy(QSizePolicy.Maximum)
        self.satz.setSizePolicy(regel)

        self.suche = _suchfeld(tr("Diktate durchsuchen"))
        self.suche.setAccessibleName(tr("Diktate durchsuchen"))
        self.suche.setToolTip(tr(
            "Sucht im gesprochenen UND im eingefügten Text — auch nach Wörtern, "
            "die die Bereinigung entfernt hat."))
        self.suche.setMinimumWidth(110)
        self.suche.setMaximumWidth(280)
        # Erst nach einer Tipp-Pause: Bei jedem Buchstaben neu zu bauen, wird zäh.
        self._pause = QTimer(self)
        self._pause.setSingleShot(True)
        self._pause.setInterval(180)
        self._pause.timeout.connect(self._melde)
        self.suche.textChanged.connect(self._getippt)

        self.sichern_knopf = Knopf("", "sichern")
        self.sichern_knopf.setAccessibleName(tr("Als Datei sichern …"))
        self.sichern_knopf.setToolTip(tr(
            "Schreibt genau die Diktate, die der Satz links nennt, als Markdown-Datei. "
            "Achtung: Der volle Wortlaut steht darin unverschlüsselt."))
        self.sichern_knopf.clicked.connect(self.sichern)
        self.aufbewahren_knopf = Knopf("", "aufbewahren")
        self.aufbewahren_knopf.setAccessibleName(tr("Einfügen und Aufbewahren"))
        self.aufbewahren_knopf.clicked.connect(self.aufbewahren)

        lay = QHBoxLayout(self)
        lay.setSpacing(8)
        lay.addWidget(self.satz)
        lay.addWidget(self.suche, 1)
        lay.addStretch(0)
        lay.addWidget(self.sichern_knopf)
        lay.addWidget(self.aufbewahren_knopf)
        self.aufbewahren_knopf.setHidden(not mit_aufbewahren)
        self._masse: Masse | None = None
        self._bestand = ""

    def setze_bestand(self, text: str) -> None:
        """Größe des Verlaufs, als Tooltip an dem Knopf, der zum Aufbewahren führt."""
        self._bestand = text
        self._zeige_tooltip()

    def _zeige_tooltip(self) -> None:
        voll = tr("Einfügen und Aufbewahren") if self._masse and self._masse.schmal else ""
        self.aufbewahren_knopf.setToolTip("\n".join(t for t in (voll, self._bestand) if t))

    def passe_an(self, m: Masse) -> None:
        if m == self._masse:
            return
        self._masse = m
        luft = 0 if m.flach else 5
        self.layout().setContentsMargins(m.rand, luft, m.rand - 8, luft + 1)
        # Schmal reicht der Platz nur für ein Wort; vorgelesen wird der volle Name.
        self.sichern_knopf.setText(tr("Sichern …") if m.schmal else tr("Als Datei sichern …"))
        self.aufbewahren_knopf.setText(
            tr("Aufbewahren") if m.schmal else tr("Einfügen und Aufbewahren"))
        self._zeige_tooltip()
        for knopf in (self.sichern_knopf, self.aufbewahren_knopf):
            knopf.setze_flach(True)
            knopf.updateGeometry()

    # -- Was eingestellt ist -------------------------------------------------------------

    def aktiv(self) -> bool:
        return bool(self.suchtext() or self.app.wert() or self.grund.wert()
                    or self.zeitraum.wert() != "all")

    def suchtext(self) -> str:
        return self.suche.text().strip()

    def von(self) -> float | None:
        return seit(self.zeitraum.wert())

    def setze_apps(self, prozesse: list[str]) -> None:
        self.app.setze_optionen([("", tr("allen Apps"))]
                                + [(p, app_name(p)) for p in prozesse])

    def zuruecksetzen(self) -> None:
        """Alles zeigen."""
        self.setze("text", "")

    def setze(self, art: str, wert: str, zeitraum: str = "all") -> None:
        """Nur nach diesem Text (`art` „text“), dieser App oder diesem Grund filtern."""
        self.suche.blockSignals(True)
        self.suche.setText(wert if art == "text" else "")
        self.suche.blockSignals(False)
        self._pause.stop()
        self.zeitraum.setze(zeitraum)
        self.app.setze(wert if art == "app" else "")
        if art == "grund":
            self.grund.setze_optionen([("", tr("egal")), (wert, kurzform(wert))])
        self.grund.setze(wert if art == "grund" else "")
        self._melde()

    # -- Ereignisse ----------------------------------------------------------------------

    def _getippt(self, _text: str) -> None:
        # Nur solange jemand hinsieht: Ein Zeitgeber, der nach dem Abbau der Seite noch
        # feuert, liefe in halb gelöschte Widgets (Absturz in der Testsuite, 7.0).
        if self.isVisible():
            self._pause.start()
        else:
            self._melde()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._pause.isActive():
            self._pause.stop()
            self._melde()

    def _melde(self, *_args) -> None:
        self.satz.setze_text(tr("Zeigt {zeitraum} aus {app}, Grund: {grund}")
                             if self.grund.wert() else tr("Zeigt {zeitraum} aus {app}"))
        self.geaendert.emit()

    def minimumSizeHint(self) -> QSize:
        return QSize(200, super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BG))
        p.fillRect(QRect(0, self.height() - 1, self.width(), 1), QColor(TRACK))
        p.end()
