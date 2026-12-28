"""Das Formular für einen Eintrag: neu über der Liste, zum Ändern in der Zeile selbst."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget,
)

from ...i18n import tr
from ..theme import ACCENT, BORDER_CONTROL, CARD, FEHLER, FS_KLEIN, FS_TEXT, MUTED, RADIUS_MITTEL, TEXT
from ..umbruch import Umbruch
from .knopf import Knopf

NEBENEINANDER_AB = 460


class _Mehrzeilig(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(78)          # drei Zeilen
        self.setTabChangesFocus(True)

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.setPlainText(text)


class Eintragsform(QWidget):
    """`quelle` prüft; `stelle` < 0 heißt: ein neuer Eintrag."""

    fertig = Signal(str, str)        # links, rechts
    getan = Signal(str)              # "einsprechen", "entfernen", "abbrechen"
    hoehe_geaendert = Signal()

    def __init__(self, quelle, stelle: int = -1, einsprechen: bool = False, parent=None):
        super().__init__(parent)
        self._quelle, self.stelle = quelle, stelle
        rechts_name, links_name = (tr(n) for n in quelle.FELDER)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 8)
        lay.setSpacing(6)
        self._reihe = QBoxLayout(QBoxLayout.LeftToRight)
        self._reihe.setSpacing(8)
        self.rechts = _Mehrzeilig() if quelle.mehrzeilig else QLineEdit()
        self.links = QLineEdit()
        # Was man zuerst weiß, steht zuerst: beim Wort die richtige Schreibweise, beim
        # Baustein das Kürzel.
        felder = [(self.links, links_name), (self.rechts, rechts_name)]
        for feld, name in (felder if quelle.links_noetig else felder[::-1]):
            self._reihe.addLayout(self._beschriftet(feld, name), 1)
            feld.textChanged.connect(self._getippt)
        lay.addLayout(self._reihe)
        self.hinweis = QLabel()
        self.hinweis.setTextFormat(Qt.PlainText)
        self.hinweis.setWordWrap(True)
        self.hinweis.setStyleSheet(f"color: {FEHLER}; font-size: {FS_TEXT}pt;")
        self.hinweis.setHidden(True)
        lay.addWidget(self.hinweis)
        taten = Umbruch(abstand_x=6, abstand_y=4)
        self.merken = Knopf(tr("Speichern") if stelle >= 0 else tr("Hinzufügen"),
                            "merken", "rahmen")
        knoepfe = [self.merken]
        if stelle >= 0:
            self.merken.art = "haupt"
            if einsprechen:
                knoepfe.append(Knopf(tr("Einsprechen …"), "einsprechen"))
            knoepfe += [Knopf(tr("Entfernen"), "entfernen", "gefahr"),
                        Knopf(tr("Abbrechen"), "abbrechen")]
        for knopf in knoepfe:
            knopf.setze_flach(True)
            knopf.getan.connect(self._getan)
        if stelle >= 0:
            for knopf in knoepfe:
                taten.addWidget(knopf)
            lay.addLayout(taten)
        else:
            self._reihe.addWidget(self.merken, 0, Qt.AlignLeft | Qt.AlignBottom)
        for feld in (self.links, self.rechts):
            if isinstance(feld, QLineEdit):
                feld.returnPressed.connect(self._merken)
        self._getippt()

    def _beschriftet(self, feld, name: str) -> QVBoxLayout:
        spalte = QVBoxLayout()
        spalte.setSpacing(3)
        titel = QLabel(name)
        titel.setWordWrap(True)
        titel.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        feld.setAccessibleName(name)
        feld.setMinimumWidth(80)
        art = "QPlainTextEdit" if isinstance(feld, QPlainTextEdit) else "QLineEdit"
        feld.setStyleSheet(
            f"{art} {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};"
            f"  border-radius: {RADIUS_MITTEL}px; padding: 5px 9px; font-size: {FS_TEXT}pt; }}"
            f"{art}:focus {{ border-color: {ACCENT}; }}")
        # Gleich hohe Felder fluchten unten, auch wenn eine Beschriftung umbricht.
        if not self._quelle.mehrzeilig:
            spalte.addStretch(1)
        spalte.addWidget(titel)
        spalte.addWidget(feld)
        if self._quelle.mehrzeilig:
            spalte.addStretch(1)
        return spalte

    def fuelle(self, links: str, rechts: str) -> None:
        self.links.setText(links)
        self.rechts.setText(rechts)

    def leere(self) -> None:
        self.fuelle("", "")
        self.erstes_feld().setFocus(Qt.OtherFocusReason)

    def erstes_feld(self) -> QWidget:
        return self.links if self._quelle.links_noetig else self.rechts

    def _getippt(self) -> None:
        self.zeige_hinweis("")
        voll = bool(self.rechts.text().strip()) and (
            bool(self.links.text().strip()) or not self._quelle.links_noetig)
        self.merken.setEnabled(voll)

    def zeige_hinweis(self, text: str) -> None:
        if text != self.hinweis.text():
            self.hinweis.setText(text)
            self.hinweis.setHidden(not text)
            self.updateGeometry()
            self.hoehe_geaendert.emit()

    def _merken(self) -> None:
        links, rechts = self.links.text(), self.rechts.text()
        grund = self._quelle.pruefe(links, rechts, self.stelle)
        self.zeige_hinweis(grund)
        if not grund:
            self.fertig.emit(links, rechts)

    def _getan(self, tat: str) -> None:
        self._merken() if tat == "merken" else self.getan.emit(tat)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            if self.stelle >= 0:
                self.getan.emit("abbrechen")
            else:
                self.fuelle("", "")
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        breit = self.width() >= NEBENEINANDER_AB
        richtung = QBoxLayout.LeftToRight if breit else QBoxLayout.TopToBottom
        if self._reihe.direction() != richtung:
            self._reihe.setDirection(richtung)
            self.updateGeometry()
            self.hoehe_geaendert.emit()
