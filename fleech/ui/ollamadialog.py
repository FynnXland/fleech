"""Fenster „Ollama": Die lokale KI ist weg, so kommt sie zurueck.

Die Arbeit macht die Einrichtungsseite der Einfuehrung (`setuppage.py`): installieren,
starten, Modell laden, mit Stand und Restzeit. Hier stehen nur, was los ist, und die
Auswege. Das Fenster nimmt niemandem den Fokus weg, denn es geht von selbst auf, waehrend
der Nutzer woanders schreibt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import ollama_setup
from ..i18n import tr
from .hintergrund import Hintergrund
from .setuppage import SetupPage
from .theme import CARD, FS_LESE, FS_TITEL, TEXT, style_button

_NACHSEHEN_MS = 4000


def texte(art: str) -> tuple[str, str]:
    """(Titel, was los ist)"""
    folge = tr("Bis dahin kommt dein Text unbereinigt an.")
    if art == "startet_nicht":
        return tr("Ollama startet nicht"), tr(
            "Ollama bereinigt deine Diktate auf diesem Rechner. Es ist installiert, "
            "antwortet aber nicht. Fleech versucht es noch einmal.") + " " + folge
    if art == "zu_alt":
        return tr("Ollama ist zu alt"), tr(
            "Dein Ollama kennt das Sprachmodell noch nicht. Fleech kann es auf den neuesten "
            "Stand bringen und lädt das Modell danach.") + " " + folge
    if not ollama_setup.install_available():
        return tr("Ollama fehlt auf diesem Rechner"), tr(
            "Ollama bereinigt deine Diktate, ohne dass sie den Rechner verlassen. Fleech "
            "findet es nicht mehr. Installiere es bitte neu; Fleech merkt das und macht "
            "dann von selbst weiter.") + " " + folge
    return tr("Ollama fehlt auf diesem Rechner"), tr(
        "Ollama bereinigt deine Diktate, ohne dass sie den Rechner verlassen. Fleech findet "
        "es nicht mehr und kann es neu installieren.") + " " + folge


class OllamaDialog(QDialog):
    """on_ready(): alles wieder da. ohne_ki(): der Nutzer will ohne KI weiterdiktieren."""

    def __init__(self, art: str, endpoints, stt_model: str, base_url: str,
                 on_ready=None, ohne_ki=None, parent=None, nachsehen: bool = True):
        super().__init__(parent)
        self._base_url, self._ohne_ki = base_url, ohne_ki
        titel, satz = texte(art)
        self.setWindowTitle(titel)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMinimumSize(560, 520)
        self.setStyleSheet(f"QDialog {{ background: {CARD}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 18)
        lay.setSpacing(12)
        kopf = QLabel(titel)
        kopf.setStyleSheet(f"color: {TEXT}; font-size: {FS_TITEL}pt; font-weight: 600;")
        lay.addWidget(kopf)
        erklaerung = QLabel(satz)
        erklaerung.setWordWrap(True)
        erklaerung.setStyleSheet(f"color: {TEXT}; font-size: {FS_LESE}pt;")
        lay.addWidget(erklaerung)
        self.seite = SetupPage(endpoints, stt_model, base_url, on_ready=on_ready,
                               autostart=False, mit_kopf=False,
                               lage="installed" if art == "startet_nicht" else "")
        self.seite.fertig.connect(self._fertig)
        lay.addWidget(self.seite, 1)

        fuss = QHBoxLayout()
        lay.addLayout(fuss)
        self.ohne = style_button(QPushButton(tr("Ohne KI weiterdiktieren")))
        self.ohne.setToolTip(tr("Fleech fügt dann den erkannten Text ein, wie er ist. "
                                "Ändern kannst du das unter Format → KI."))
        self.ohne.clicked.connect(self._waehle_ohne_ki)
        fuss.addWidget(self.ohne)
        self.seite_im_netz = style_button(QPushButton(tr("Download-Seite öffnen")))
        self.seite_im_netz.clicked.connect(self._oeffne_seite)
        self.seite_im_netz.setHidden(not self.seite.braucht_handarbeit())
        fuss.addWidget(self.seite_im_netz)
        fuss.addStretch(1)
        self.schliessen = style_button(QPushButton(tr("Später")))
        self.schliessen.clicked.connect(self.close)
        fuss.addWidget(self.schliessen)
        for knopf in self.findChildren(QPushButton):
            knopf.setAutoDefault(False)    # wer gerade tippt, loest mit Enter nichts aus

        # Installiert jemand Ollama selbst, geht es ohne Klick auf „Erneut prüfen" weiter.
        self._bote = Hintergrund()
        self._bote.da.connect(self._nachgesehen)
        self._takt = QTimer(self)
        self._takt.setInterval(_NACHSEHEN_MS)
        self._takt.timeout.connect(self._sieh_nach)
        self._nachsehen = nachsehen

    def einrichtung_laeuft(self) -> bool:
        return self.seite.laeuft()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._nachsehen:
            self._takt.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._takt.stop()

    def _sieh_nach(self) -> None:
        if self.seite.laeuft() or self.seite.alles_bereit():
            return
        base = self._base_url              # nur Text fangen, nicht `self`
        self._bote.starte(lambda: ollama_setup.service_running(base), "fleech-ollama-da")

    def _nachgesehen(self, da: bool) -> None:
        if da and self.seite.wartet_auf_ollama():
            self.seite.refresh()
            self.seite.starte_wenn_moeglich()

    def _fertig(self, ok: bool) -> None:
        self.ohne.setHidden(ok)
        self.seite_im_netz.setHidden(ok or not self.seite.braucht_handarbeit())
        self.schliessen.setText(tr("Fertig") if ok else tr("Später"))

    def _oeffne_seite(self) -> None:
        QDesktopServices.openUrl(QUrl(ollama_setup.DOWNLOAD_SEITE))

    def _waehle_ohne_ki(self) -> None:
        self.seite.stop()
        if self._ohne_ki is not None:
            self._ohne_ki()
        self.close()
