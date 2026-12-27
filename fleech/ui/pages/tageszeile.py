"""„Heute auf einen Blick" ueber dem Verlauf: vier Zahlen, die umbrechen statt abzuschneiden."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from ...i18n import dezimal, tr
from ...kennzahlen import TIPPTEMPO, Kennzahlen
from ..theme import FONT_MONO, FS_KLEIN, FS_ZAHL, MUTED, TEXT
from ..umbruch import Umbruch
from ..widgets import _dauer
from .anzeigetext import ganzzahl


def werte(k: Kennzahlen, tipptempo: int = TIPPTEMPO) -> list[tuple[str, str]]:
    """[(Zahl, Beschriftung)] — ohne Qt pruefbar. Ohne Diktat steht bei Zeiten ein
    Strich: „0,0 s Wartezeit" waere eine Messung, die es nicht gab."""
    warten = k.wartezeit_ms > 0
    return [
        (ganzzahl(k.diktate), tr("Diktat heute") if k.diktate == 1 else tr("Diktate heute")),
        (ganzzahl(k.woerter), tr("Wort") if k.woerter == 1 else tr("Wörter")),
        (_dauer(k.gespart(tipptempo)) if k.diktate else "–", tr("gespart gegenüber Tippen")),
        (dezimal(k.wartezeit_ms / 1000, 1) + " s" if warten else "–",
         tr("Wartezeit im Median · 9 von 10 unter {n} s",
            n=dezimal(max(k.wartezeit_p90_ms, 50) / 1000, 1)) if warten
         else tr("Wartezeit im Median")),
    ]


class Tageszeile(QFrame):
    def __init__(self):
        super().__init__()
        self._lay = Umbruch(self, 32, 8)
        self._felder = []
        for _ in range(4):
            halter = QWidget()
            box = QVBoxLayout(halter)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(0)
            zahl, text = QLabel(), QLabel()
            zahl.setStyleSheet(f"color: {TEXT}; font-size: {FS_ZAHL}pt; font-family: '{FONT_MONO}';")
            text.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
            box.addWidget(zahl)
            box.addWidget(text)
            self._lay.addWidget(halter)
            self._felder.append((zahl, text))

    def zeige(self, k: Kennzahlen, tipptempo: int = TIPPTEMPO) -> None:
        for (zahl, text), (wert, name) in zip(self._felder, werte(k, tipptempo)):
            zahl.setText(wert)
            text.setText(name)
        self.updateGeometry()
