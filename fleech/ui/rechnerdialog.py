"""Fenster „Passt Fleech zu diesem Rechner?“: was er kann, was zu schwer ist, ein Knopf.

Geht es von selbst auf, nimmt es niemandem den Fokus weg. Das X heißt „später“: Dann fragt
Fleech nach dem nächsten Start wieder. „So lassen“ gilt für immer.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import empfehlung as emp
from ..i18n import tr
from .theme import CARD, FS_LESE, FS_TEXT, FS_TITEL, MUTED, TEXT, style_button


class RechnerDialog(QDialog):
    """on_ja(aenderung), on_nein(aenderung): gebundene Methoden der App."""

    def __init__(self, on_ja, on_nein, parent=None):
        super().__init__(parent)
        self._on_ja, self._on_nein = on_ja, on_nein
        self._aenderung = emp.Aenderung()
        self.wartet = False
        self.setWindowTitle(tr("Fleech auf diesem Rechner"))
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMinimumSize(520, 420)
        self.setStyleSheet(f"QDialog, QWidget#rechnerInhalt {{ background: {CARD}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 18)
        lay.setSpacing(12)
        self.titel = self._feld(TEXT, FS_TITEL, "font-weight: 600;")
        self.rechner = self._feld(MUTED, FS_TEXT)
        lay.addWidget(self.titel)
        lay.addWidget(self.rechner)

        # Rollbar: Auf Englisch und mit beiden Vorschlägen wird es im kleinen Fenster eng.
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setFrameShape(QFrame.NoFrame)
        rollen.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inhalt = QWidget()
        inhalt.setObjectName("rechnerInhalt")
        spalte = QVBoxLayout(inhalt)
        spalte.setContentsMargins(0, 0, 8, 0)
        spalte.setSpacing(4)
        self.erkennung = self._feld(TEXT, FS_LESE)
        self.erkennung_folge = self._feld(MUTED, FS_TEXT, "padding-bottom: 12px;")
        self.ki = self._feld(TEXT, FS_LESE)
        self.ki_folge = self._feld(MUTED, FS_TEXT)
        for feld in (self.erkennung, self.erkennung_folge, self.ki, self.ki_folge):
            spalte.addWidget(feld)
        spalte.addStretch(1)
        rollen.setWidget(inhalt)
        lay.addWidget(rollen, 1)

        fuss = QHBoxLayout()
        lay.addLayout(fuss)
        fuss.addStretch(1)
        self.nein = style_button(QPushButton(tr("So lassen")))
        self.nein.setToolTip(tr("Fleech schlägt das nicht noch einmal vor. Nachsehen kannst du "
                                "jederzeit unter Allgemein → „Rechner prüfen“."))
        self.nein.clicked.connect(self._lass)
        self.ja = style_button(QPushButton(tr("Umstellen")), "primary")
        self.ja.clicked.connect(self._stelle_um)
        self.fertig = style_button(QPushButton(tr("Schließen")))
        self.fertig.clicked.connect(self.close)
        for knopf in (self.nein, self.ja, self.fertig):
            knopf.setAutoDefault(False)      # wer gerade tippt, löst mit Enter nichts aus
            fuss.addWidget(knopf)
        self.arbeitet()

    @staticmethod
    def _feld(farbe: str, groesse, mehr: str = "") -> QLabel:
        feld = QLabel()
        feld.setTextFormat(Qt.PlainText)
        feld.setWordWrap(True)
        feld.setIndent(0)                    # sonst rückt Qt Felder mit Innenabstand ein
        feld.setStyleSheet(f"color: {farbe}; font-size: {groesse}pt; {mehr}")
        return feld

    def _setze(self, titel: str, rechner: str = "", erkennung=("", ""), ki=("", ""),
               fragt: bool = False) -> None:
        for feld, text in ((self.titel, titel), (self.rechner, rechner),
                           (self.erkennung, erkennung[0]), (self.erkennung_folge, erkennung[1]),
                           (self.ki, ki[0]), (self.ki_folge, ki[1])):
            feld.setText(text)
            feld.setHidden(not text)
        self.ja.setHidden(not fragt)
        self.nein.setHidden(not fragt)
        self.fertig.setHidden(fragt)

    def arbeitet(self) -> None:
        self.wartet = True
        self._setze(tr("Fleech sieht nach, was dein Rechner kann …"),
                    tr("Das dauert ein paar Sekunden."))

    def zeige(self, rechner, a, unklar: bool = False) -> None:
        self.wartet = False
        self._aenderung = a
        satz = emp.rechner_satz(rechner)
        if a:
            self._setze(tr("Fleech ist für diesen Rechner zu schwer eingestellt"), satz,
                        (emp.warum_nano(rechner), emp.folge_nano()) if a.nano else ("", ""),
                        (emp.warum_ki(rechner, a), emp.folge_ki(a)), fragt=True)
        elif unklar:
            self._setze(tr("Noch nicht sicher"), satz, ki=(
                tr("Der Rechner ist gerade zu beschäftigt, um sein Tempo zu messen. Schließ "
                   "andere Programme und versuch es noch einmal, oder diktier einfach weiter: "
                   "Fleech misst mit und meldet sich, wenn die KI zu lange braucht."), ""))
        else:
            self._setze(tr("Deine Einstellungen passen zu diesem Rechner"), satz,
                        ki=(tr("Es gibt nichts umzustellen."), ""))

    def _stelle_um(self) -> None:
        a, self._aenderung = self._aenderung, emp.Aenderung()
        self._on_ja(a)
        wege = ([tr("Wörter → Sprache")] if a.nano else []) + ([tr("Format → KI")] if a.ki else [])
        self._setze(tr("Umgestellt"), ki=(
            tr("Fehlt noch etwas, lädt Fleech es jetzt und sagt an der Pille Bescheid."),
            tr("Zurückstellen kannst du es hier: {wege}.", wege=", ".join(wege))))

    def _lass(self) -> None:
        a, self._aenderung = self._aenderung, emp.Aenderung()
        self._on_nein(a)
        self.close()
