"""Was hinter einem Diktat steckt: gesprochener Text, Verworfenes, Wartezeit, Modelle.

Steht zugeklappt am offenen Eintrag („Mehr“).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QWidget

from ...i18n import dezimal, tr
from ...kennzahlen import LADEN_AB_MS
from ...profiles import anzeigename
from ...wortvergleich import vergleiche
from ..anzeigetext import dauer, ganzzahl, modelle
from ..theme import FS_TEXT, FS_WORT, MUTED, TEXT
from .knopf import Knopf
from .worttext import Worttext

SPALTE = 92


def sekunden(ms: float) -> str:
    return dezimal(ms / 1000, 2 if ms < 9995 else 1) + " s"


def zeitanteile(eintrag: dict, aufrufe: list) -> list[tuple[str, int]]:
    """[(Beschriftung, ms)]: wohin die Wartezeit ging. Ohne Fenster prüfbar.

    Vor 6.6.6 gab es nur die Gesamtzeit der KI; dann bleibt es bei zwei Teilen."""
    teile = [(tr("Erkennung"), int(eintrag.get("stt_ms") or 0))]
    ki = int(eintrag.get("llm_ms") or 0)
    laden, lesen, schreiben = (sum(int(a.get(f) or 0) for a in aufrufe)
                               for f in ("laden_ms", "prompt_ms", "antwort_ms"))
    if ki and lesen + schreiben:
        teile += [(tr("KI lädt"), laden if laden >= LADEN_AB_MS else 0),
                  (tr("KI liest"), lesen), (tr("KI schreibt"), schreiben)]
        # Der Rest: Prüfungen, Netz, ein warmes „Laden“ von 10 ms.
        rest = ki - sum(ms for _t, ms in teile[1:])
        teile.append((tr("Übriges"), rest if rest >= 50 else 0))
    else:
        teile.append((tr("KI"), ki))
    return [t for t in teile if t[1] > 0]


def aenderung(roh: str, sauber: str) -> str:
    """„5 Wörter gestrichen, 1 geändert“, gezählt wie die Striche im gesprochenen Text."""
    v = vergleiche(roh, sauber)
    weg, neu = v.gestrichen, v.geaendert
    if weg and neu:
        return tr("{weg} gestrichen, {neu} geändert", weg=weg, neu=neu)
    if weg:
        return tr("{n} gestrichen", n=weg)
    return tr("{n} geändert", n=neu) if neu else ""


def angaben(eintrag: dict, roh: str, aufrufe: list) -> list[tuple[str, str]]:
    """[(Bezeichnung, Text)] der Zeilen unter dem gesprochenen Text. Ohne Fenster prüfbar;
    was unbekannt ist, fehlt."""
    zeilen = []
    if eintrag.get("dropped"):
        zeilen.append((tr("Verworfen"), str(eintrag["dropped"])))
    if roh and (was := aenderung(roh, eintrag["cleaned"])):
        zeilen.append((tr("Wörter"), was))
    teile = zeitanteile(eintrag, aufrufe)
    if teile:
        einzeln = ", ".join(f"{name} {sekunden(ms)}" for name, ms in teile)
        gesamt = int(eintrag.get("stt_ms") or 0) + int(eintrag.get("llm_ms") or 0)
        zeilen.append((tr("Wartezeit"), einzeln if len(teile) == 1
                       else f"{sekunden(gesamt)} ({einzeln})"))
    if modelle(eintrag):
        zeilen.append((tr("Modelle"), modelle(eintrag)))
    worte = int(eintrag.get("words") or 0)
    umfang = [tr("1 Wort") if worte == 1 else tr("{n} Wörter", n=ganzzahl(worte))]
    if eintrag.get("audio_seconds"):
        umfang.append(tr("{dauer} gesprochen", dauer=dauer(eintrag["audio_seconds"])))
    zeilen.append((tr("Umfang"), ", ".join(umfang)))
    if eintrag.get("profile"):
        zeilen.append((tr("Format"), anzeigename(eintrag["profile"])))
    if eintrag.get("title"):
        zeilen.append((tr("Fenster"), str(eintrag["title"])))
    return zeilen


class Einzelheiten(QWidget):
    getan = Signal(str)
    kopieren = Signal(str)
    verlassen = Signal()

    def __init__(self, eintrag: dict, roh: str, aufrufe: list, parent=None):
        super().__init__(parent)
        gitter = QGridLayout(self)
        gitter.setContentsMargins(0, 4, 0, 4)
        gitter.setHorizontalSpacing(12)
        gitter.setVerticalSpacing(6)
        gitter.setColumnMinimumWidth(0, SPALTE)
        gitter.setColumnStretch(1, 1)
        self.gesprochen: Worttext | None = None
        n = 0
        if roh:
            v = vergleiche(roh, eintrag["cleaned"])
            self.gesprochen = Worttext(tr("Gesprochener Text"), FS_WORT, 24, verbesserbar=False)
            self.gesprochen.setze(roh, gestrichen=[i for i, (_w, weg) in enumerate(v.gehoert)
                                                   if weg])
            self.gesprochen.kopieren.connect(self.kopieren)
            self.gesprochen.verlassen.connect(self.verlassen)
            self._zeile(gitter, n, tr("Gesprochen"), self.gesprochen)
            n += 1
        for name, text in angaben(eintrag, roh, aufrufe):
            feld = _feld(text, TEXT)
            feld.setTextInteractionFlags(Qt.TextSelectableByMouse)
            feld.setAccessibleName(f"{name}: {text}")
            self._zeile(gitter, n, name, feld)
            n += 1
        self.ki = Knopf(tr("Gespräch mit der KI ansehen"), "ki", "rahmen")
        self.ki.setze_flach(True)
        self.ki.getan.connect(self.getan)
        gitter.addWidget(self.ki, n, 1, Qt.AlignLeft)
        self.ki.setHidden(not aufrufe)

    @staticmethod
    def _zeile(gitter: QGridLayout, n: int, name: str, feld: QWidget) -> None:
        gitter.addWidget(_feld(name, MUTED), n, 0, Qt.AlignTop)
        gitter.addWidget(feld, n, 1)


def _feld(text: str, farbe: str) -> QLabel:
    lab = QLabel(text)
    lab.setTextFormat(Qt.PlainText)
    lab.setWordWrap(True)
    lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
    lab.setStyleSheet(f"color: {farbe}; font-size: {FS_TEXT}pt; background: transparent;")
    return lab
