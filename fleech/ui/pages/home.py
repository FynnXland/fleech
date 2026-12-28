"""Verlauf: links die Diktate, rechts das gewaehlte im Detail, oben der heutige Tag.

Seit 7.0 die Startseite. Ist das Fenster zu schmal fuer zwei Spalten, tritt der
Detailbereich an die Stelle der Liste.

Die Seite kennt den Verlauf und die Einstellungen — sonst nichts. Was sie an
Aktionen anbietet (Eintrag loeschen, neu bereinigen), meldet sie per Signal nach
oben, statt selbst zu handeln.
"""

from __future__ import annotations

import datetime as _dt
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from ...history import HistoryStore, treffer_als_markdown
from ...i18n import tr
from ...usersettings import UserSettings
from ..tonwiedergabe import TonWiedergabe
from .anzeigetext import datum
from .tageszeile import Tageszeile
from .verlaufbestand import bestand_zeile
from .verlaufdetail import VerlaufDetail
from .verlauffilter import VerlaufFilter
from .verlaufzeile import HistoryEntryRow, fokussiere, tabstopp_setzen, zeilen_in
from ..theme import (
    BORDER_HAIRLINE, FS_KLEIN, FS_LESE, MUTED, PAGE_MARGINS, PAGE_SPACING,
)
from ..widgets import RueckgaengigLeiste, enable_card_hiding, menue_qss
from ..zweispalter import Zweispalter

log = logging.getLogger(__name__)


class HomePage(Zweispalter):
    diktat_gewaehlt = Signal(object)     # Eintrag, dem Kopfzeile und Band folgen

    def __init__(self, settings: UserSettings, store: HistoryStore, on_change=None,
                 on_reprocess=None):
        super().__init__(VerlaufDetail())
        self.settings = settings
        self.store = store
        self._on_change = on_change  # nach Einzel-Loeschung: Statistik mitziehen
        # Nachbearbeitung: callable(rohtext, format, profilname). Die Seite kennt
        # die Pipeline nicht — sie reicht nur weiter, was der Nutzer gewaehlt hat.
        self._on_reprocess = on_reprocess
        self._treffer: list[dict] = []   # was gerade in der Timeline steht (Ausgabe)
        self._gewaehlt = 0               # Nummer des Diktats im Detailbereich
        self._folgt = True               # Auswahl springt auf das neueste Diktat
        self.wiedergabe = TonWiedergabe(store.ton.lies, self)
        self.wiedergabe.geaendert.connect(self._wiedergabe_geaendert)
        self.wiedergabe.fehlgeschlagen.connect(self._wiedergabe_fehler)

        self._baue_liste(self._inhalt)
        self._detail.kopieren.connect(self._kopiere_nummer)
        self._detail.neu_bereinigen.connect(self._neu_menue_zeigen)
        self._detail.loeschen.connect(self._delete_entry)
        self._detail.ki_gewuenscht.connect(self._open_ki)
        self._detail.ton_gewuenscht.connect(self.wiedergabe.umschalten)
        self.wiedergabe.geaendert.connect(self._detail.zeige_wiedergabe)
        self._kuerzel(QKeySequence.Undo, self._loeschen_zurueck)
        self._kuerzel(QKeySequence.Find, self.filter.suche.setFocus)
        self._ordne()

    def _baue_liste(self, halter: QWidget) -> None:
        links = QVBoxLayout(halter)
        links.setContentsMargins(*PAGE_MARGINS)
        links.setSpacing(PAGE_SPACING)
        self.filter = VerlaufFilter(tr("Verlauf"))
        self.filter.geaendert.connect(self.refresh)
        self.filter.export_gewuenscht.connect(self._export_treffer)
        links.addWidget(self.filter)
        self._stats_frame = Tageszeile()
        links.addWidget(self._stats_frame)
        linie = QFrame()
        linie.setFixedHeight(1)
        linie.setStyleSheet(f"background: {BORDER_HAIRLINE}; border: none;")
        links.addWidget(linie)
        # Einzelne Eintraege loeschen sofort, aber umkehrbar (Premium-UX RF-4):
        # Bis 6.6.3 war ein Eintrag mit einem Klick aufs × endgueltig weg. Alles
        # seit dem Oeffnen der Leiste Geloeschte kommt mit einem Klick zurueck.
        self._geloescht: list[dict] = []
        self._rueckgaengig = RueckgaengigLeiste(self._loeschen_zurueck)
        links.addWidget(self._rueckgaengig)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        self._timeline_holder = QWidget()
        self._timeline = QVBoxLayout(self._timeline_holder)
        self._timeline.setContentsMargins(0, 0, 6, 8)
        self._timeline.setSpacing(1)
        self._timeline.addStretch(1)
        self._scroll.setWidget(self._timeline_holder)
        links.addWidget(self._scroll, 1)
        # Wie gross der Verlauf gerade ist (Datei, Diktate, KI-Aufrufe).
        self._bestand = QLabel("")
        self._bestand.setWordWrap(True)
        self._bestand.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        links.addWidget(self._bestand)

    def _hat_detail(self) -> bool:
        return bool(self._gewaehlt)

    def _fokus_zur_liste(self) -> None:
        zeile = self._zeile(self._gewaehlt)
        if zeile is not None:
            fokussiere(zeile)

    # -- Auswahl ----------------------------------------------------------------------

    def _zeile(self, nummer: int) -> HistoryEntryRow | None:
        return next((z for z in zeilen_in(self._timeline_holder) if z.entry_id == nummer), None)

    def _eintrag(self, nummer: int) -> dict | None:
        return next((e for e in self._treffer if e["id"] == nummer), None)

    def waehle(self, nummer: int) -> None:
        """Von aussen (Pfeile in der Kopfzeile). Ausserhalb der Treffer bleibt die Liste."""
        if nummer != self._gewaehlt:
            self._waehle(nummer)

    def _waehle(self, nummer: int, oeffnen: bool = False) -> None:
        """Diktat `nummer` in den Detailbereich. `oeffnen`: angeklickt bzw. Enter — bei
        einer Spalte tritt das Detail dann an die Stelle der Liste."""
        eintrag = self._eintrag(nummer)
        if eintrag is None:
            return
        for z in zeilen_in(self._timeline_holder):
            if z.gewaehlt != (z.entry_id == nummer):
                z.setze_gewaehlt(z.entry_id == nummer)
        self._gewaehlt = nummer
        self._folgt = nummer == self._treffer[0]["id"]
        self._detail.zeige(eintrag, self.store.raw_text(nummer), self.store.ki_aufrufe(nummer))
        self._detail.zeige_wiedergabe(self.wiedergabe.nummer)
        if oeffnen:
            self._detail_offen = True
        self._ordne()
        self.diktat_gewaehlt.emit(eintrag)

    def apply_interface(self, ui) -> None:
        """Bausteine gemaess InterfaceSettings ein-/ausblenden."""
        self._stats_frame.setVisible(ui.home_show_stats)

    def enable_hiding(self, settings, on_changed) -> None:
        enable_card_hiding(self._stats_frame, tr("Heute auf einen Blick"), "home_show_stats",
                           settings, on_changed)

    def refresh(self) -> None:
        heute = _dt.datetime.combine(_dt.date.today(), _dt.time()).timestamp()
        self._stats_frame.zeige(self.store.kennzahlen(heute), self.settings.interface.tipptempo)
        self._bestand.setText(bestand_zeile(self.store.bestand(),
                                            self.settings.general.verlauf_tage))
        hatte_fokus = any(z.hasFocus() for z in zeilen_in(self._timeline_holder))
        # Timeline neu aufbauen (gruppiert nach Tag)
        while self._timeline.count() > 1:
            item = self._timeline.takeAt(0)
            w = item.widget()
            if w:
                # sofort verstecken: takeAt entfernt nur aus dem Layout, gemalt
                # wird das Widget sonst bis zum naechsten Event-Loop-Durchlauf
                w.hide()
                w.deleteLater()
        self.filter.setze_apps(self._app_namen())
        entries = self._eintraege()
        self._treffer = entries
        if not entries:
            empty = QLabel(
                tr("Keine Treffer — anderer Suchbegriff, andere Anwendung oder "
                   "größerer Zeitraum.") if self.filter.aktiv()
                else tr("Noch keine Diktate — halte die Diktiertaste und sprich los.")
            )
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color: {MUTED}; font-size: {FS_LESE}pt;")
            self._timeline.insertWidget(0, empty)
            self._gewaehlt, self._detail_offen = 0, False
            self._detail.leere()
            self._ordne()
            return
        self._baue_zeilen(entries)
        # Neue Diktate ziehen die Auswahl mit, solange niemand ein aelteres gewaehlt hat.
        ziel = self._gewaehlt if not self._folgt and self._eintrag(self._gewaehlt) else \
            entries[0]["id"]
        self._waehle(ziel)
        zeile = self._zeile(ziel)
        tabstopp_setzen(zeile)           # Tab fuehrt einmal in die Liste hinein
        if hatte_fokus:
            zeile.setFocus(Qt.OtherFocusReason)

    def _baue_zeilen(self, entries: list) -> None:
        today = _dt.date.today()
        group = None
        insert_at = 0
        for entry in entries:
            day = _dt.datetime.fromtimestamp(entry["ts"]).date()
            if day != group:
                group = day
                title = (tr("HEUTE") if day == today else
                         tr("GESTERN") if day == today - _dt.timedelta(days=1)
                         else datum(day).upper())
                header = QLabel(title)
                header.setStyleSheet(
                    f"color: {MUTED}; font-size: {FS_KLEIN}pt; font-weight: 600;"
                    f" letter-spacing: 0.6px; padding: {10 if insert_at else 0}px 0 4px 12px;"
                )
                self._timeline.insertWidget(insert_at, header)
                insert_at += 1
            self._timeline.insertWidget(insert_at, self._entry_row(entry))
            insert_at += 1

    # -- Suche und Ausgabe (V-12) ------------------------------------------------------

    def _eintraege(self) -> list[dict]:
        """Die Liste, die gerade gezeigt wird: gefiltert oder die letzten 40.

        Solange nichts eingestellt ist, bleibt es beim bisherigen Verhalten —
        die Suche kostet niemanden etwas, der sie nicht benutzt."""
        if not self.filter.aktiv():
            return self.store.recent(limit=40)
        return self.store.search(
            text=self.filter.suchtext(), app=self.filter.app(),
            von=self.filter.von(), limit=200,
        )

    def _app_namen(self) -> list[str]:
        """Anwendungen fuer die Auswahlliste — zuletzt benutzte zuerst."""
        try:
            gesehen = self.store.last_seen_apps()
        except Exception:
            log.debug("App-Liste nicht ermittelbar.", exc_info=True)
            return []
        return [app for app, _ts in sorted(gesehen.items(), key=lambda p: -p[1])]

    def _export_treffer(self) -> None:
        """Die angezeigten Eintraege als Markdown-Datei sichern.

        Bewusst die ANGEZEIGTEN, nicht der ganze Bestand: Ein Abzug von tausend
        Diktaten beantwortet keine Frage. Der Hinweis, dass darin der volle
        Wortlaut unverschluesselt steht, haengt am Knopf (Tooltip)."""
        from PySide6.QtWidgets import QFileDialog

        eintraege = getattr(self, "_treffer", None) or []
        if not eintraege:
            log.info("Nichts zu speichern — die Trefferliste ist leer.")
            return
        vorschlag = f"fleech-verlauf-{_dt.date.today().isoformat()}.md"
        pfad, _filter = QFileDialog.getSaveFileName(
            self, tr("Treffer als Markdown speichern"), vorschlag, "Markdown (*.md)")
        if not pfad:
            return
        self._schreibe_markdown(pfad, eintraege)

    @staticmethod
    def _schreibe_markdown(pfad, eintraege: list[dict]) -> bool:
        """Getrennt vom Dateidialog, damit der Inhalt pruefbar ist, ohne eine
        blockierende Qt-Event-Loop zu starten."""
        from pathlib import Path

        try:
            Path(pfad).write_text(treffer_als_markdown(eintraege), encoding="utf-8")
        except Exception:
            log.exception("Verlauf konnte nicht gespeichert werden: %s", pfad)
            return False
        log.info("Verlauf ausgegeben: %d Einträge nach %s", len(eintraege), pfad)
        return True

    def _entry_row(self, entry: dict) -> QFrame:
        row = HistoryEntryRow(entry, self._delete_entry)
        _id = entry["id"]
        row.clicked.connect(lambda: self._waehle(_id, oeffnen=True))
        row.fokussiert.connect(self._waehle)
        row.kopieren.connect(self._kopiere_nummer)
        row.ton_gewuenscht.connect(self.wiedergabe.umschalten)
        row.zeige_wiedergabe(self.wiedergabe.nummer)
        # `entry` ist ein reines Dict ohne Qt-Bezug — hier entsteht kein
        # Referenzzyklus (anders als bei einem Lambda, das ein Widget faengt).
        row.context_requested.connect(
            lambda pos, e=entry: self._entry_menu(e, pos))
        return row

    def _wiedergabe_geaendert(self, nummer: int) -> None:
        for zeile in zeilen_in(self._timeline_holder):
            zeile.zeige_wiedergabe(nummer)

    def _wiedergabe_fehler(self) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QToolTip

        QToolTip.showText(QCursor.pos(), tr("Die Aufnahme lässt sich nicht abspielen."), self)

    def _entry_menu(self, entry: dict, pos) -> None:
        """Rechtsklick auf einen Verlaufseintrag → Menue bauen und oeffnen."""
        self._baue_eintrag_menue(entry).exec(pos)

    def _menue(self):
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        menu.setStyleSheet(menue_qss())
        return menu

    def _neu_menue(self, entry: dict, menu, untermenue: str = ""):
        """Die Ausgabeformate zum Neu-Bereinigen in `menu`, auf Wunsch als Untermenue.

        Angeboten werden die Formate, nicht die Profilnamen: Zwei Profile mit
        demselben Format ergaeben denselben Text — eine Auswahl ohne Unterschied."""
        from ...profiles import PROFILE_FORMATS

        ziel = menu.addMenu(untermenue) if untermenue else menu
        ziel.setStyleSheet(menu.styleSheet())
        for wert, name in PROFILE_FORMATS:
            # Der Name geht auch an den Fortschritts-Dialog — dort wird er gezeigt.
            name = tr(name)
            aktion = ziel.addAction(name)
            aktion.triggered.connect(
                lambda _c=False, w=wert, n=name: self._reprocess(entry, w, n))
        return menu

    def _neu_menue_zeigen(self, nummer: int, pos) -> None:
        eintrag = self._eintrag(nummer)
        if eintrag is not None:
            self._neu_menue(eintrag, self._menue()).exec(pos)

    def _baue_eintrag_menue(self, entry: dict):
        """Das Kontextmenue eines Verlaufseintrags — gebaut, aber nicht geoeffnet.

        Getrennt vom Oeffnen, weil `QMenu.exec` eine eigene Event-Loop startet:
        Im Test liesse sich das nur durch Patchen der C++-Methode umgehen, und das
        haengt zuverlaessig. Bauen und Zeigen zu trennen macht den Inhalt pruefbar,
        ohne irgendetwas zu faelschen.

        Der haeufigste Fall dahinter: falsches Profil erwischt. Statt neu zu
        diktieren wird das gespeicherte ROHTRANSKRIPT noch einmal durch die
        Pipeline geschickt — inklusive aller Guards.
        """
        menu = self._neu_menue(entry, self._menue(), tr("Neu bereinigen als …"))

        if entry.get("ton"):
            _id = entry["id"]
            anhoeren = menu.addAction(tr("Wiedergabe anhalten") if self.wiedergabe.nummer == _id
                                      else tr("Aufnahme anhören"))
            anhoeren.triggered.connect(lambda: self.wiedergabe.umschalten(_id))
        menu.addSeparator()
        kopieren = menu.addAction(tr("Text kopieren"))
        kopieren.triggered.connect(lambda: self._kopiere(entry["cleaned"]))
        roh_kopieren = menu.addAction(tr("Rohtext kopieren"))
        roh_kopieren.triggered.connect(
            lambda: self._kopiere(self.store.raw_text(entry["id"]) or entry["cleaned"]))
        menu.addSeparator()
        loeschen = menu.addAction(tr("Eintrag löschen"))
        loeschen.triggered.connect(lambda: self._delete_entry(entry["id"]))
        return menu

    def _kopiere_nummer(self, nummer: int) -> None:
        eintrag = self._eintrag(nummer)
        if eintrag is not None:
            self._kopiere(eintrag["cleaned"])

    def _kopiere(self, text: str) -> None:
        if not text:
            return
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QToolTip

        from ...clipboard import copy_text   # privat: nicht im Win+V-Verlauf

        # Quittung am Mauszeiger (bis 6.6.2 still): Nach einem Klick ins
        # Kontextmenue sah man sonst nicht, ob etwas in der Zwischenablage liegt.
        try:
            copy_text(text)
        except Exception:
            log.warning("Kopieren in die Zwischenablage fehlgeschlagen.", exc_info=True)
            QToolTip.showText(QCursor.pos(), tr("Kopieren fehlgeschlagen."), self)
            return
        log.info("In die Zwischenablage kopiert (%d Zeichen).", len(text))
        QToolTip.showText(QCursor.pos(), tr("Kopiert ✓"), self)

    def _reprocess(self, entry: dict, fmt: str, name: str) -> None:
        """Rohtranskript neu bereinigen lassen. Das Ergebnis geht in die
        ZWISCHENABLAGE, nicht ins Zielfeld.

        Bewusst so: Wer im Verlauf rechtsklickt, steht im Fleech-Fenster — das
        urspruengliche Zielfeld ist laengst nicht mehr fokussiert, und blind dorthin
        zu schreiben ist genau die Fehlerklasse, aus der die Cursor-Regeln stammen.
        """
        if self._on_reprocess is None:
            return
        roh = self.store.raw_text(entry["id"]) or ""
        if not roh.strip():
            log.info("Kein Rohtranskript zu Eintrag %s — Nachbearbeitung entfaellt.",
                     entry["id"])
            self._zeige_nachbearbeitung(entry["cleaned"], name, entry)
            self.melde_nachbearbeitung(
                "", tr("Zu diesem Eintrag ist kein Rohtranskript gespeichert — es gibt "
                       "nichts, was sich neu bereinigen liesse. Der Verlauf hebt den "
                       "Rohtext erst seit 5.10.4 auf."))
            return
        self._zeige_nachbearbeitung(roh, name, entry)
        self._on_reprocess(roh, fmt, name)

    def _zeige_nachbearbeitung(self, roh: str, name: str, entry: dict) -> None:
        """Das Fortschritts-Fenster oeffnen — SOFORT, vor dem Anstossen der Arbeit.

        Die Reihenfolge ist der Punkt: Erst das Fenster, dann der Auftrag. Sonst
        koennte eine sehr schnelle Antwort da sein, bevor es jemanden gibt, der sie
        anzeigt. Referenz halten, sonst raeumt der GC das Fenster sofort ab.
        """
        from ..nachbearbeitungdialog import NachbearbeitungDialog

        altes = getattr(self, "_nachbearbeitung_dialog", None)
        if altes is not None:
            altes.close()      # zwei Laeufe gleichzeitig gibt es nicht (Prozess-Lock)
        self._nachbearbeitung_dialog = NachbearbeitungDialog(roh, name, entry, self)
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

    def _open_ki(self, nummer: int) -> None:
        """Den KI-Austausch eines Eintrags zeigen."""
        from ..kiaustauschdialog import KiAustauschDialog

        self._ki_dialog = KiAustauschDialog(self.store.ki_aufrufe(nummer), self)
        self._ki_dialog.show()
        self._ki_dialog.raise_()
        self._ki_dialog.activateWindow()

    def _delete_entry(self, entry_id: int) -> None:
        if self.wiedergabe.nummer == entry_id:
            self.wiedergabe.halte_an()
        nummern = [e["id"] for e in self._treffer]
        if entry_id == self._gewaehlt and entry_id in nummern:
            # Der Nachbar rueckt nach — nicht der Sprung zurueck an den Anfang.
            stelle = nummern.index(entry_id)
            rest = nummern[:stelle] + nummern[stelle + 1:]
            if rest:
                self._gewaehlt = rest[min(stelle, len(rest) - 1)]
                self._folgt = self._gewaehlt == rest[0]
            self._detail_offen = False
        sicherung = self.store.entnehme(entry_id)
        if sicherung is not None:
            self._geloescht.append(sicherung)
            n = len(self._geloescht)
            self._rueckgaengig.zeige(tr("Eintrag gelöscht.") if n == 1
                                     else tr("{n} Einträge gelöscht.", n=n))
        self.refresh()
        if self._on_change:
            self._on_change()  # Insights aktualisieren

    def _loeschen_zurueck(self) -> None:
        """Alles seit dem Oeffnen der Leiste Geloeschte zurueck, mit alter Nummer."""
        if not self._geloescht:
            return
        for sicherung in reversed(self._geloescht):
            self.store.lege_zurueck(sicherung)
        self._rueckgaengig_verwerfen()
        self.refresh()
        if self._on_change:
            self._on_change()

    def _rueckgaengig_verwerfen(self) -> None:
        # Die Sicherungen enthalten Diktattext — nicht laenger im Speicher halten
        # als die Leiste sichtbar ist.
        self._geloescht = []
        self._rueckgaengig.verwerfen()

    def hideEvent(self, event) -> None:
        # Wer die Seite verlaesst, hat sich entschieden (auch: „Verlauf löschen"
        # in den Einstellungen soll nichts Einzelnes zurueckholen koennen).
        self._rueckgaengig_verwerfen()
        self.wiedergabe.halte_an()      # ohne die Seite liesse sie sich nicht anhalten
        super().hideEvent(event)
