"""Der gemeinsame Kopf der Seite „Formate": Titel, Reiter „Formate | Apps", Ein/Aus.

Zwei Blickrichtungen auf dieselbe Zuordnung: „Was macht dieses Format, und wo gilt es?"
und „Was passiert in dieser App?". Bis 6.6.8 waren das zwei Seiten in der Navigation.
Jeder Reiter baut denselben Kopf, der Wechsel sieht deshalb aus wie ein Umschalten.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ...i18n import N_, tr
from ..theme import (
    ACCENT_HELL, AKZENT_FLAECHE, BORDER_HAIRLINE, FS_KLEIN, FS_TEXT, MUTED, RADIUS_MITTEL,
    SIDEBAR, TEXT, TEXT_2, page_title_qss, rund,
)
from ..umbruch import Umbruch
from ..widgets import checkbox_qss

log = logging.getLogger(__name__)

REITER = (("profiles", N_("Formate")), ("apps", N_("Apps")))
_CHIP_H = 26


class FormatKopf(QWidget):
    reiter_gewaehlt = Signal(str)

    def __init__(self, aktiv: str, erklaerung: str, an: bool):
        super().__init__()
        self._eigener = aktiv
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(6)
        reihe = QHBoxLayout()
        reihe.setSpacing(16)
        titel = QLabel(tr("Formate"))
        titel.setStyleSheet(page_title_qss())
        reihe.addWidget(titel)
        reihe.addWidget(self._baue_reiter())
        reihe.addStretch(1)
        self.schalter = QCheckBox(tr("Formate verwenden"))
        self.schalter.setChecked(an)
        self.schalter.setCursor(Qt.PointingHandCursor)
        self.schalter.setStyleSheet(checkbox_qss())
        reihe.addWidget(self.schalter)
        aussen.addLayout(reihe)
        satz = QLabel(erklaerung)
        satz.setWordWrap(True)
        satz.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        aussen.addWidget(satz)

    def _baue_reiter(self) -> QFrame:
        gruppe = QFrame()
        gruppe.setObjectName("reiter")
        gruppe.setStyleSheet(f"QFrame#reiter {{ border: 1px solid {BORDER_HAIRLINE};"
                             f"  border-radius: {RADIUS_MITTEL}px; }}")
        knoepfe = QHBoxLayout(gruppe)
        knoepfe.setContentsMargins(1, 1, 1, 1)
        knoepfe.setSpacing(0)
        self.reiter: dict[str, QPushButton] = {}
        for schluessel, name in REITER:
            knopf = QPushButton(tr(name))
            gewaehlt = schluessel == self._eigener
            knopf.setCheckable(True)
            knopf.setChecked(gewaehlt)
            knopf.setFixedHeight(28)
            knopf.setCursor(Qt.PointingHandCursor)
            knopf.setProperty("reiter", schluessel)
            knopf.setStyleSheet(
                f"QPushButton {{ background: {AKZENT_FLAECHE if gewaehlt else 'transparent'};"
                f"  color: {ACCENT_HELL if gewaehlt else TEXT_2}; border: none;"
                f"  border-radius: {RADIUS_MITTEL - 1}px; padding: 0 14px;"
                f"  font-size: {FS_TEXT}pt; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}")
            knopf.clicked.connect(self._geklickt)
            knoepfe.addWidget(knopf)
            self.reiter[schluessel] = knopf
        return gruppe

    def _geklickt(self) -> None:
        gewaehlt = str(self.sender().property("reiter"))
        # Der Haken bleibt am eigenen Reiter: Gezeigt wird gleich der Kopf der anderen Seite.
        for schluessel, knopf in self.reiter.items():
            knopf.setChecked(schluessel == self._eigener)
        if gewaehlt != self._eigener:
            self.reiter_gewaehlt.emit(gewaehlt)


class JetztLeiste(QLabel):
    """„Wenn du jetzt diktierst …" — fuehrt die Zuordnung vor, statt sie zu behaupten.

    Reine Anzeige. Der Takt laeuft nur, solange die Seite sichtbar ist:
    `foreground_now()` ist billig, aber ein Timer im Tray waere trotzdem Unfug."""

    gesehen = Signal(str, str)      # fremdes Fenster im Vordergrund (App, Titel)
    aktualisiert = Signal()

    def __init__(self, settings):
        super().__init__("")
        self._settings = settings
        self.letzter_fremder: tuple = ("", "")
        self.setWordWrap(True)
        self.setStyleSheet(
            f"color: {TEXT_2}; font-size: {FS_KLEIN}pt; background: {SIDEBAR};"
            f"  border: 1px solid {BORDER_HAIRLINE}; border-radius: {RADIUS_MITTEL}px;"
            f"  padding: 8px 12px;")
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
        from .jetztzeile import ist_fleech_selbst

        try:
            from ..windowsfocus import foreground_now

            app, titel = foreground_now()
        except Exception:
            log.debug("Vordergrund nicht abfragbar.", exc_info=True)
            app, titel = "", ""
        # Wer diese Seite ansieht, hat Fleech im Vordergrund. Interessant ist die
        # Anwendung, aus der er gerade kam — sonst zeigte die Zeile dauerhaft sich
        # selbst und beantwortete nie die Frage, um die es geht.
        selbst = ist_fleech_selbst(app)
        if app and not selbst:
            self.letzter_fremder = (app, titel)
            self.gesehen.emit(app, titel)
        ziel = self.letzter_fremder if selbst else (app, titel)
        self.setText(self._beschreibe(ziel[0], ziel[1], selbst))
        self.aktualisiert.emit()

    def _beschreibe(self, app: str, titel: str, selbst: bool) -> str:
        from .jetztzeile import beschreibe_jetzt

        return beschreibe_jetzt(self._settings, app, titel, fleech_selbst=selbst)


class AppChips(QWidget):
    """Die Apps eines Formats als Marken mit ×, dahinter „+ App"."""

    entfernen = Signal(str)
    hinzufuegen = Signal(object)        # QPoint fuer das Menue

    def __init__(self):
        super().__init__()
        self._lay = Umbruch(self, 6, 6)

    def _knopf(self, text: str, farbe: str, rahmen: str) -> QPushButton:
        knopf = QPushButton(text)
        knopf.setFixedHeight(_CHIP_H)
        knopf.setCursor(Qt.PointingHandCursor)
        knopf.setStyleSheet(
            f"QPushButton {{ color: {farbe}; background: transparent; padding: 0 10px;"
            f"  border: 1px {rahmen}; border-radius: {rund(_CHIP_H)}px;"
            f"  font-size: {FS_KLEIN}pt; }}"
            f"QPushButton:hover {{ color: {TEXT}; border-color: {TEXT_2}; }}")
        self._lay.addWidget(knopf)
        return knopf

    def zeige(self, apps: list, erweiterbar: bool) -> None:
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            w.setParent(None)
            w.deleteLater()
        for app in apps:
            chip = self._knopf(app.removesuffix(".exe") + "   ×", TEXT,
                               f"solid {BORDER_HAIRLINE}")
            chip.setProperty("app", app)
            hinweis = tr("{app} entfernen", app=app)
            chip.setToolTip(hinweis)
            chip.setAccessibleName(hinweis)
            chip.clicked.connect(self._weg)
        if erweiterbar:
            self._knopf(tr("+ App"), TEXT_2, f"dashed {MUTED}").clicked.connect(self._plus)
        self.updateGeometry()

    def _weg(self) -> None:
        self.entfernen.emit(str(self.sender().property("app")))

    def _plus(self) -> None:
        knopf = self.sender()
        self.hinzufuegen.emit(knopf.mapToGlobal(knopf.rect().bottomLeft()))
