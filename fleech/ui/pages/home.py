"""Startseite: Begruessung, Verlauf der Diktate, Kurz-Statistik.

Die Seite kennt den Verlauf und die Einstellungen — sonst nichts. Was sie an
Aktionen anbietet (Eintrag loeschen, neu bereinigen), meldet sie per Signal nach
oben, statt selbst zu handeln.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from ...history import HistoryStore, treffer_als_markdown
from ...i18n import tr
from ...usersettings import UserSettings
from ..dialogs import TranscriptDetailDialog
from ..tonwiedergabe import TonWiedergabe
from .anzeigetext import datum
from .verlaufbestand import bestand_zeile
from .verlauffilter import VerlaufFilter
from .verlaufzeile import HistoryEntryRow, tabstopp_setzen, zeilen_in
from ..theme import (
    ACCENT, FS_KLEIN, FS_LESE, FS_ZAHL, MUTED, NAV_ACTIVE_BG, PAGE_MARGINS, PAGE_SPACING,
    RADIUS_KLEIN, RADIUS_MITTEL, SIDEBAR, TEXT, TRACK, page_title_qss,
)
from ..widgets import RueckgaengigLeiste, _card, enable_card_hiding

log = logging.getLogger(__name__)


class HomePage(QWidget):
    def __init__(self, settings: UserSettings, store: HistoryStore, on_change=None,
                 on_reprocess=None):
        super().__init__()
        self.settings = settings
        self.store = store
        self._on_change = on_change  # nach Einzel-Loeschung: Insights mitziehen
        # Nachbearbeitung: callable(rohtext, format, profilname). Die Seite kennt
        # die Pipeline nicht — sie reicht nur weiter, was der Nutzer gewaehlt hat.
        self._on_reprocess = on_reprocess
        self._treffer: list[dict] = []   # was gerade in der Timeline steht (Ausgabe)
        self.wiedergabe = TonWiedergabe(store.ton.lies, self)
        self.wiedergabe.geaendert.connect(self._wiedergabe_geaendert)
        self.wiedergabe.fehlgeschlagen.connect(self._wiedergabe_fehler)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*PAGE_MARGINS)
        outer.setSpacing(PAGE_SPACING)
        self._welcome = QLabel("")
        self._welcome.setStyleSheet(page_title_qss())
        outer.addWidget(self._welcome)
        outer.addSpacing(8)

        body = QHBoxLayout()
        body.setSpacing(12)
        outer.addLayout(body, 1)

        # Verlauf (links) — mit Filterleiste darueber (V-12): suchen, Anwendung,
        # Zeitraum, Treffer ausgeben.
        links = QVBoxLayout()
        links.setSpacing(8)
        self.filter = VerlaufFilter()
        self.filter.geaendert.connect(self.refresh)
        self.filter.export_gewuenscht.connect(self._export_treffer)
        links.addWidget(self.filter)
        # Einzelne Eintraege loeschen sofort, aber umkehrbar (Premium-UX RF-4):
        # Bis 6.6.3 war ein Eintrag mit einem Klick aufs × endgueltig weg. Alles
        # seit dem Oeffnen der Leiste Geloeschte kommt mit einem Klick zurueck.
        self._geloescht: list[dict] = []
        self._rueckgaengig = RueckgaengigLeiste(self._loeschen_zurueck)
        links.addWidget(self._rueckgaengig)
        from PySide6.QtGui import QKeySequence, QShortcut

        kuerzel = QShortcut(QKeySequence.Undo, self)
        kuerzel.setContext(Qt.WidgetWithChildrenShortcut)
        kuerzel.activated.connect(self._loeschen_zurueck)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        self._timeline_holder = QWidget()
        self._timeline = QVBoxLayout(self._timeline_holder)
        self._timeline.setContentsMargins(0, 8, 8, 8)
        self._timeline.addStretch(1)
        self._scroll.setWidget(self._timeline_holder)
        links.addWidget(self._scroll, 1)
        # Wie gross der Verlauf gerade ist (Datei, Diktate, KI-Aufrufe).
        self._bestand = QLabel("")
        self._bestand.setWordWrap(True)
        self._bestand.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt; padding-left: 8px;")
        links.addWidget(self._bestand)
        body.addLayout(links, 1)

        # Kurz-Stats (rechts) — Design-System: grosse Kennzahl + kleines Label,
        # der erste Wert (Woerter gesamt) traegt den Akzent.
        self._stats_frame, stats_box = _card(tr("Auf einen Blick"))
        self._stats_frame.setFixedWidth(190)
        stats_box.setSpacing(12)

        def _stat(color: str, caption: str) -> QLabel:
            value = QLabel("")
            value.setStyleSheet(
                f"color: {color}; font-size: {FS_ZAHL}pt; font-weight: 600; border: none;"
            )
            label = QLabel(caption)
            label.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt; border: none;")
            holder = QVBoxLayout()
            holder.setSpacing(3)
            holder.addWidget(value)
            holder.addWidget(label)
            stats_box.addLayout(holder)
            return value

        self._stat_words = _stat(ACCENT, tr("Wörter gesamt"))
        self._stat_wpm = _stat(TEXT, tr("Wörter pro Minute"))
        self._stat_streak = _stat(TEXT, tr("Tage-Serie"))
        stats_box.addStretch(1)
        side = QVBoxLayout()
        side.addWidget(self._stats_frame)
        side.addStretch(1)
        body.addLayout(side)

    def apply_interface(self, ui) -> None:
        """Bausteine gemaess InterfaceSettings ein-/ausblenden."""
        self._welcome.setVisible(ui.home_show_welcome)
        self._stats_frame.setVisible(ui.home_show_stats)

    def enable_hiding(self, settings, on_changed) -> None:
        enable_card_hiding(self._stats_frame, tr("Statistik"), "home_show_stats",
                           settings, on_changed)

    def _display_name(self) -> str:
        name = self.settings.general.display_name.strip()
        if not name:
            try:
                name = getpass.getuser().capitalize()
            except Exception:
                name = ""
        return name

    def refresh(self) -> None:
        name = self._display_name()
        self._welcome.setText(tr("Willkommen zurück, {name}", name=name) if name
                              else tr("Willkommen zurück"))

        stats = self.store.stats()
        self._stat_words.setText(f"{stats.total_words:n}")
        self._stat_wpm.setText(f"{round(stats.wpm)}")
        self._stat_streak.setText(f"{stats.streak}")
        self._bestand.setText(bestand_zeile(self.store.bestand(),
                                            self.settings.general.verlauf_tage))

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
            empty.setStyleSheet(f"color: {MUTED}; font-size: {FS_LESE}pt;")
            self._timeline.insertWidget(0, empty)
            return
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
                    f" letter-spacing: 1px; margin-top: 10px; padding-left: 8px;"
                )
                self._timeline.insertWidget(insert_at, header)
                insert_at += 1
            self._timeline.insertWidget(insert_at, self._entry_row(entry))
            insert_at += 1
        erste = zeilen_in(self._timeline_holder)
        if erste:
            tabstopp_setzen(erste[0])    # Tab fuehrt einmal in die Liste hinein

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
        row.clicked.connect(lambda: self._open_entry(entry))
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
        from PySide6.QtWidgets import QMenu

        from ...profiles import PROFILE_FORMATS

        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {SIDEBAR}; color: {TEXT};"
            f"  border: 1px solid {TRACK}; border-radius: {RADIUS_MITTEL}px; padding: 4px; }}"
            f"QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: {RADIUS_KLEIN}px; }}"
            f"QMenu::item:selected {{ background: {NAV_ACTIVE_BG}; color: {ACCENT}; }}"
            f"QMenu::separator {{ height: 1px; background: {TRACK}; margin: 4px 8px; }}")

        neu_menu = menu.addMenu(tr("Neu bereinigen als …"))
        neu_menu.setStyleSheet(menu.styleSheet())
        # Angeboten werden die Ausgabeformate, nicht die Profilnamen: Zwei Profile
        # mit demselben Format ergaeben denselben Text — das waere eine Auswahl
        # ohne Unterschied.
        # (Die Ausnahme fuer „Formeln" ist entfallen — das Format steht seit
        #  Befund E-14 gar nicht mehr in PROFILE_FORMATS.)
        for wert, name in PROFILE_FORMATS:
            # Der Name geht auch an den Fortschritts-Dialog — dort wird er gezeigt.
            name = tr(name)
            aktion = neu_menu.addAction(name)
            aktion.triggered.connect(
                lambda _c=False, w=wert, n=name: self._reprocess(entry, w, n))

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

    def _open_entry(self, entry: dict) -> None:
        # Nicht-modal (.show statt .exec) — schliesst bei Klick daneben. Referenz
        # halten, sonst raeumt der GC den Dialog sofort wieder ab.
        aufrufe = self.store.ki_aufrufe(entry["id"])
        self._detail_dialog = TranscriptDetailDialog(
            entry, self, raw=self.store.raw_text(entry["id"]), ki_anzahl=len(aufrufe)
        )
        self._detail_dialog.ki_gewuenscht.connect(
            lambda a=aufrufe: self._open_ki(a))
        self._detail_dialog.ton_gewuenscht.connect(self.wiedergabe.umschalten)
        self.wiedergabe.geaendert.connect(self._detail_dialog.zeige_wiedergabe)
        self._detail_dialog.zeige_wiedergabe(self.wiedergabe.nummer)
        self._detail_dialog.show()
        self._detail_dialog.raise_()
        self._detail_dialog.activateWindow()

    def _open_ki(self, aufrufe: list[dict]) -> None:
        """Den KI-Austausch eines Eintrags zeigen. Der Transkript-Dialog schliesst
        sich beim Fensterwechsel selbst — deshalb gehoert der neue der Seite."""
        from ..kiaustauschdialog import KiAustauschDialog

        self._ki_dialog = KiAustauschDialog(aufrufe, self)
        self._ki_dialog.show()
        self._ki_dialog.raise_()
        self._ki_dialog.activateWindow()

    def _delete_entry(self, entry_id: int) -> None:
        if self.wiedergabe.nummer == entry_id:
            self.wiedergabe.halte_an()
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
