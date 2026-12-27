"""Der Status unten in der Seitenleiste: bereit, nimmt auf, bereinigt — und ob die KI
gerade geladen ist.

Anlass (Nutzer, 2026-12-22): „Mal dauert es laenger, mal kuerzer." Der haeufigste Grund
war eine entladene KI, und das stand nur im Protokoll. Hier steht es mit Grund. Der
Zustand steht immer als Wort da, der Punkt ist nur Beiwerk.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from ..i18n import N_, tr
from .state import AppState
from .theme import (
    ACCENT, AMBER, AUFNAHME, BORDER_HAIRLINE, CARD, ERFOLG, FEHLER, FS_KLEIN, FS_TEXT, MUTED,
    RADIUS_GROSS, TEXT, rund,
)
from .widgets import _ElidedLabel

_ZUSTAND = {
    AppState.IDLE: (N_("Bereit"), ERFOLG),
    AppState.LISTENING: (N_("Nimmt auf"), AUFNAHME),
    AppState.PROCESSING: (N_("Verarbeitet"), ACCENT),
    AppState.ERROR: (N_("Fehler"), FEHLER),
}


def ki_text(art: str, grund: str = "") -> str:
    """Ein kurzer Satzteil zum Zustand der KI — ohne Qt pruefbar."""
    if art == "frei":
        return tr("KI ruht: {grund}", grund=grund) if grund else tr("KI ruht")
    if art == "cloud":
        return tr("KI: {name}", name=grund)
    return {"bereit": tr("KI geladen"), "laedt": tr("KI lädt …"),
            "aus": tr("Ohne KI"), "fehlt": tr("Ollama antwortet nicht")}.get(art, "")


class Statusfeld(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("statusfeld")
        self._zustand = AppState.IDLE
        self._ki = ("", "")
        self._taste = self._mikro = ""
        self._schmal = False
        self._lay = QVBoxLayout(self)
        self._lay.setSpacing(3)
        kopf = QHBoxLayout()
        kopf.setSpacing(8)
        self._punkt = QLabel()
        self._punkt.setFixedSize(8, 8)
        self._titel = QLabel()
        self._titel.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; font-weight: 500;")
        kopf.addWidget(self._punkt, 0, Qt.AlignVCenter)
        kopf.addWidget(self._titel, 1)
        self._lay.addLayout(kopf)
        self._zeilen = []
        for _ in range(3):
            zeile = _ElidedLabel()
            zeile.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
            self._lay.addWidget(zeile)
            self._zeilen.append(zeile)
        self.setze_schmal(False)

    # -- Eingaenge ------------------------------------------------------------------

    def setze_zustand(self, zustand) -> None:
        self._zustand = zustand
        self._zeichne()

    def setze_ki(self, art: str, grund: str = "") -> None:
        self._ki = (art, grund)
        self._zeichne()

    def setze_geraete(self, taste: str, mikro: str) -> None:
        self._taste, self._mikro = taste, mikro
        self._zeichne()

    def setze_schmal(self, schmal: bool) -> None:
        """Schmale Leiste: nur der Punkt, alles andere im Tooltip."""
        self._schmal = schmal
        rand = (0, 6, 0, 6) if schmal else (12, 9, 10, 9)
        self._lay.setContentsMargins(*rand)
        self._lay.setAlignment(Qt.AlignHCenter if schmal else Qt.Alignment())
        self.setStyleSheet(
            "QFrame#statusfeld { background: transparent; border: none; }" if schmal else
            f"QFrame#statusfeld {{ background: {CARD}; border: 1px solid {BORDER_HAIRLINE};"
            f"  border-radius: {RADIUS_GROSS}px; }}")
        self._zeichne()

    # -- Anzeige --------------------------------------------------------------------

    def _zeichne(self) -> None:
        name, farbe = _ZUSTAND.get(self._zustand, _ZUSTAND[AppState.IDLE])
        art, grund = self._ki
        if art == "fehlt" and self._zustand is AppState.IDLE:
            farbe = AMBER
        self._punkt.setStyleSheet(f"background: {farbe}; border-radius: {rund(8)}px;")
        texte = [ki_text(art, grund),
                 tr("Taste: {taste}", taste=self._taste) if self._taste else "",
                 tr("Mikrofon: {name}", name=self._mikro) if self._mikro else ""]
        self._titel.setText(tr(name))
        self._titel.setHidden(self._schmal)
        for zeile, text in zip(self._zeilen, texte):
            zeile.setFullText(text)
            zeile.setToolTip(text)
            zeile.setHidden(self._schmal or not text)
        alles = "\n".join([tr(name)] + [t for t in texte if t])
        self.setToolTip(alles if self._schmal else "")
        self.setAccessibleName(alles.replace("\n", ", "))
