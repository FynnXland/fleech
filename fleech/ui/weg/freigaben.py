"""Wann und warum die lokale KI zuletzt weichen musste."""

from __future__ import annotations

import datetime as _dt

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ...i18n import tr
from ..theme import FONT_MONO, FS_KLEIN, FS_TEXT, MUTED, TEXT_2, style_button
from ..umbruch import Umbruch
from .satzseite import notiz


class Freigaben(QWidget):
    """Wann und warum die KI zuletzt freigegeben wurde — mit „Das ist kein Spiel"."""

    def __init__(self, dienst):
        super().__init__()
        self._dienst = dienst
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.zeige()

    def zeige(self) -> None:
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            w.setParent(None)
            w.deleteLater()
        holen = self._dienst.leistung_hooks.get("freigaben")
        eintraege = list(holen())[-5:][::-1] if callable(holen) else []
        if not eintraege:
            self._lay.addWidget(notiz(tr("Seit dem Start nicht freigegeben.")))
            return
        ausnahmen = {p.lower() for p in self._dienst.settings.focus.gaming_exceptions}
        for wann, grund, prozess in eintraege:
            zeile = QWidget()
            reihe = Umbruch(zeile, 10, 4)
            zeit = QLabel(_dt.datetime.fromtimestamp(wann).strftime("%H:%M"))
            zeit.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;"
                               f" font-family: '{FONT_MONO}'; padding: 5px 0;")
            text = QLabel(grund)
            text.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt; padding: 4px 0;")
            reihe.addWidget(zeit)
            reihe.addWidget(text)
            if prozess and prozess.lower() in ausnahmen:
                reihe.addWidget(notiz(tr("gilt nicht mehr als Spiel")))
            elif prozess:
                knopf = style_button(QPushButton(tr("Das ist kein Spiel")))
                knopf.setProperty("prozess", prozess)
                knopf.clicked.connect(self._kein_spiel)
                reihe.addWidget(knopf)
            self._lay.addWidget(zeile)

    def _kein_spiel(self) -> None:
        prozess = str(self.sender().property("prozess"))
        liste = self._dienst.settings.focus.gaming_exceptions
        if prozess.lower() not in {p.lower() for p in liste}:
            liste.append(prozess)
            self._dienst.uebernimm("focus")
        self.zeige()
