"""Was man mit einem Diktat tun kann, das nicht seine Auswahl ändert: kopieren, neu
formen, KI-Gespräch ansehen, sichern. Mixin der Station Text.

Erwartet an der Station: `store`, `liste`, `leiste`, `wiedergabe`, `_on_reprocess`,
`_daten(nummer)`, `_tat(tat, nummer)` und `_alle_gezeigten()`.
"""

from __future__ import annotations

import datetime as _dt
import logging

from PySide6.QtCore import QPoint

from ...history import treffer_als_markdown
from ...i18n import tr
from ..widgets import menue_qss

log = logging.getLogger(__name__)


class Eintragstaten:

    # -- Kopieren ----------------------------------------------------------------------

    def _kopiere(self, nummer: int, tat: str, text: str) -> None:
        """Quittiert wird am gedrückten Knopf, für die Tastatur am Knopf „Kopieren“."""
        from ...clipboard import copy_text       # privat: nicht im Win+V-Verlauf

        if not text:
            return
        try:
            copy_text(text)
            meldung = tr("Kopiert")
            log.info("In die Zwischenablage kopiert (%d Zeichen).", len(text))
        except Exception:
            log.warning("Kopieren in die Zwischenablage fehlgeschlagen.", exc_info=True)
            meldung = tr("Ging nicht")
        w = self.liste.eintrag(nummer)
        if w is not None:
            w.quittiere(tat, meldung)

    def _kopiere_teil(self, text: str) -> None:
        self._kopiere(self.gewaehlt, "kopieren", text)

    # -- Menü ----------------------------------------------------------------------------

    def _menue(self):
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        menu.setStyleSheet(menue_qss())
        return menu

    def _formen_menue(self, nummer: int, menu):
        """Angeboten werden die Formate, nicht die Namen der eigenen Formate: Zwei mit
        derselben Ausgabe ergäben denselben Text, eine Auswahl ohne Unterschied."""
        from ...profiles import PROFILE_FORMATS

        for wert, name in PROFILE_FORMATS:
            aktion = menu.addAction(tr(name))
            aktion.setData((nummer, wert, tr(name)))
            aktion.triggered.connect(self._formen_gewaehlt)
        return menu

    def _formen_gewaehlt(self) -> None:
        self._forme_neu(*self.sender().data())

    def _zeige_formen(self, nummer: int) -> None:
        knopf = self.liste.eintrag(nummer).knoepfe["neu"]
        self._formen_menue(nummer, self._menue()).exec(
            knopf.mapToGlobal(QPoint(0, knopf.height() + 2)))

    def _baue_eintrag_menue(self, nummer: int):
        """Das Kontextmenü, gebaut, aber nicht geöffnet: `exec` startet eine eigene
        Ereignisschleife, und so bleibt der Inhalt prüfbar."""
        menu = self._menue()
        self._formen_menue(nummer, menu.addMenu(tr("Neu formen als …")))
        daten = self._daten(nummer)
        punkte = [("kopieren", tr("Text kopieren")), ("roh", tr("Rohtext kopieren")),
                  ("mehr", tr("Mehr")), ("loeschen", tr("Löschen"))]
        if daten.get("ton"):
            laeuft = self.wiedergabe.nummer == nummer
            punkte.insert(2, ("ton", tr("Anhalten") if laeuft else tr("Anhören")))
        for tat, text in punkte:
            if tat == "loeschen":
                menu.addSeparator()
            aktion = menu.addAction(text)
            aktion.setData((tat, nummer))
            aktion.triggered.connect(self._menue_gewaehlt)
        return menu

    def _menue_gewaehlt(self) -> None:
        self._tat(*self.sender().data())

    def _zeige_menue(self, nummer: int, ort) -> None:
        self._baue_eintrag_menue(nummer).exec(ort)

    # -- Neu formen ------------------------------------------------------------------------

    def _forme_neu(self, nummer: int, fmt: str, name: str) -> None:
        """Den Rohtext noch einmal durch die Pipeline schicken. Das Ergebnis geht in die
        Zwischenablage und nie in ein fremdes Feld: Wer hier klickt, steht in Fleech."""
        if self._on_reprocess is None:
            return
        daten = self._daten(nummer)
        roh = self.store.raw_text(nummer) or ""
        self._zeige_nachbearbeitung(roh if roh.strip() else daten["cleaned"], name, daten)
        if not roh.strip():
            log.info("Kein Rohtranskript zu Eintrag %s — Nachbearbeitung entfällt.", nummer)
            self.melde_nachbearbeitung(
                "", tr("Zu diesem Eintrag ist kein Rohtranskript gespeichert — es gibt "
                       "nichts, was sich neu bereinigen liesse. Der Verlauf hebt den "
                       "Rohtext erst seit 5.10.4 auf."))
            return
        self._on_reprocess(roh, fmt, name)

    def _zeige_nachbearbeitung(self, roh: str, name: str, daten: dict) -> None:
        """Erst das Fenster, dann der Auftrag: Eine sehr schnelle Antwort träfe sonst auf
        niemanden, der sie anzeigt."""
        from ..nachbearbeitungdialog import NachbearbeitungDialog

        altes = getattr(self, "_nachbearbeitung_dialog", None)
        if altes is not None:
            altes.close()        # zwei Läufe gleichzeitig gibt es nicht (Prozess-Lock)
        self._nachbearbeitung_dialog = NachbearbeitungDialog(roh, name, daten, self)
        self._nachbearbeitung_dialog.show()
        self._nachbearbeitung_dialog.raise_()
        self._nachbearbeitung_dialog.activateWindow()

    def melde_nachbearbeitung(self, text: str, grund: str) -> None:
        """Ergebnis (oder Grund des Scheiterns) ins offene Fenster tragen."""
        dialog = getattr(self, "_nachbearbeitung_dialog", None)
        if dialog is None:
            return
        if text:
            dialog.zeige_ergebnis(text)
        else:
            dialog.zeige_fehler(grund or tr("Es kam kein Text zurück."))

    # -- KI-Gespräch -------------------------------------------------------------------------

    def _zeige_ki(self, nummer: int) -> None:
        from ..kiaustauschdialog import KiAustauschDialog

        self._ki_dialog = KiAustauschDialog(self.store.ki_aufrufe(nummer), self)
        self._ki_dialog.show()
        self._ki_dialog.raise_()
        self._ki_dialog.activateWindow()

    # -- Sichern -------------------------------------------------------------------------------

    def _sichere(self) -> None:
        """Was der Satz in der Leiste nennt, als Markdown-Datei. Wie viele das sind, steht
        im Titel des Dateidialogs, bevor etwas geschrieben wird."""
        from PySide6.QtWidgets import QFileDialog

        eintraege = self._alle_gezeigten()
        if not eintraege:
            return
        vorschlag = f"fleech-verlauf-{_dt.date.today().isoformat()}.md"
        pfad, _filter = QFileDialog.getSaveFileName(
            self, tr("Unverschlüsselt sichern, Diktate: {n}", n=len(eintraege)), vorschlag,
            "Markdown (*.md)")
        if pfad:
            gut = self._schreibe_markdown(pfad, eintraege)
            self.leiste.sichern_knopf.quittiere(tr("Gesichert") if gut else tr("Ging nicht"))

    @staticmethod
    def _schreibe_markdown(pfad, eintraege: list[dict]) -> bool:
        """Getrennt vom Dateidialog, damit der Inhalt ohne ihn prüfbar ist."""
        from pathlib import Path

        try:
            Path(pfad).write_text(treffer_als_markdown(eintraege), encoding="utf-8")
        except Exception:
            log.exception("Verlauf konnte nicht gespeichert werden.")
            return False
        log.info("Verlauf ausgegeben: %d Einträge.", len(eintraege))
        return True
