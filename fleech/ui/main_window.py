"""Das Fenstergeruest: Kopfzeile, Band, Fusszeile, Seitenwechsel, Geometrie.

Das Band (`weg/band.py`) ist die Navigation und zeigt zugleich das gewaehlte Diktat.
Statistik und Allgemein erreicht man ueber die Kopfzeile. Die Seiten selbst liegen in
`ui/weg/`; hier bleibt nur, was das Fenster als Ganzes betrifft.

Schliessen minimiert in den Tray. Geometrie persistiert in settings.window.
"""

from __future__ import annotations

import logging
import sys
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow, QSizeGrip, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __version__
from ..history import HistoryStore
from ..protokolltext import inhalt
from ..usersettings import UserSettings
from .einstellungsdienst import Einstellungsdienst
from .theme import AUF_BAND, BAND, BAND_TIEF, BG
from .weg import sprung
from .weg.band import STATIONEN, Band
from .weg.diktatbild import bild
from .weg.fusszeile import Fusszeile
from .weg.kopfzeile import Kopfzeile, wann
from .weg.masse import stufe
from .weg.seite_allgemein import SeiteAllgemein
from .weg.seite_statistik import SeiteStatistik
from .weg.station_format import StationFormat
from .weg.station_stimme import StationStimme
from .weg.station_text import StationText
from .weg.station_woerter import StationWoerter
from .weg.suche import Suche

log = logging.getLogger(__name__)


MINDESTGROESSE = (720, 520)


class MainWindow(QMainWindow):
    PAGE_KEYS = ("home", "insights", "stimme", "woerter", "allgemein", "format")

    def __init__(self, settings: UserSettings, store: HistoryStore,
                 dienst: Einstellungsdienst, on_close_to_tray, on_reprocess=None):
        super().__init__()
        self.settings = settings
        self._dienst = dienst
        self._on_close_to_tray = on_close_to_tray

        self.setWindowTitle(f"Fleech {__version__}")
        # Jede Seite haelt bis hier hinunter ohne abgeschnittene Inhalte
        # (tests/test_fenstergroessen.py).
        self.setMinimumSize(*MINDESTGROESSE)
        w = settings.window
        groesse = (max(w.width, MINDESTGROESSE[0]), max(w.height, MINDESTGROESSE[1]))
        lage = None
        if w.x is not None and w.y is not None:
            # Gegen die Bildschirme pruefen, bevor die gespeicherte Lage gilt —
            # sonst oeffnet ein alter oder verrutschter Wert das Fenster mit der
            # Titelleiste ausserhalb (siehe fensterlage.py).
            from PySide6.QtGui import QGuiApplication

            from .fensterlage import sichtbare_lage

            flaechen = [(g.x(), g.y(), g.width(), g.height()) for g in
                        (s.availableGeometry() for s in QGuiApplication.screens())]
            lage = sichtbare_lage(w.x, w.y, *groesse,
                                  flaechen)
        if lage is not None:
            self.setGeometry(lage[0], lage[1], *groesse)
        else:
            self.resize(w.width, w.height)

        root = QWidget()
        root.setObjectName("root")
        root.setStyleSheet(f"QWidget#root {{ background: {BG}; }}")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        if sys.platform.startswith("linux"):
            # Linux/KDE: native Dekoration laesst sich weder faerben noch teilweise
            # ausblenden → rahmenlos + eigene schmale Leiste in Sidebar-Farbe (ohne
            # Icon/Titel, nur Fenster-Buttons). Windows behaelt die native Leiste
            # (DWM-gefaerbt, siehe showEvent).
            from .titlebar import LinuxTitleBar

            self.setWindowFlag(Qt.FramelessWindowHint, True)
            wrapper = QWidget()
            wrapper.setObjectName("rootwrap")
            wrapper.setStyleSheet(f"QWidget#rootwrap {{ background: {BAND}; }}")
            vbox = QVBoxLayout(wrapper)
            vbox.setContentsMargins(0, 0, 0, 0)
            vbox.setSpacing(0)
            self._linux_titlebar = LinuxTitleBar(self, bg=BAND, fg=AUF_BAND,
                                                 hover_bg=BAND_TIEF)
            vbox.addWidget(self._linux_titlebar.build())
            vbox.addWidget(root, 1)
            self.setCentralWidget(wrapper)
            # Rahmenlos = kein WM-Resize-Rand → dezenter Griff unten rechts
            # (Position haelt resizeEvent nach); Meta+Drag (KWin) geht zusaetzlich.
            self._size_grip = QSizeGrip(wrapper)
            self._size_grip.setFixedSize(14, 14)
            self._size_grip.setStyleSheet("background: transparent;")
        else:
            self.setCentralWidget(root)

        # -- Kopfzeile, Band, Fusszeile ----------------------------------------------
        self.kopf = Kopfzeile(self.devicePixelRatioF())
        self.band = Band()
        self.fuss = Fusszeile(settings)
        self.kopf.seite_gewaehlt.connect(self.show_page)
        self.kopf.blaettern.connect(self._blaettere)
        self.kopf.klappen.connect(self._klappe_band)
        self.band.station_gewaehlt.connect(self.show_page)
        for i, (schluessel, _titel) in enumerate(STATIONEN):
            kuerzel = QShortcut(QKeySequence(f"Alt+{i + 1}"), self)
            kuerzel.activated.connect(self.band.stationen[schluessel].click)
        self._store = store
        self.ton_fn = None             # callable(nummer) → Aufnahme, sonst das Tonarchiv
        self._gezeigt: dict | None = None
        self._diktat = 0               # Nummer des Diktats im Band
        self._bildstand = None
        layout.addWidget(self.kopf)
        layout.addWidget(self.band)

        # -- Seiten ----------------------------------------------------------------
        self._stack = QStackedWidget()
        self.home = StationText(settings, store, on_change=self._on_history_edited,
                                on_reprocess=on_reprocess,
                                on_regel=self._add_dictionary_rule,
                                on_aufbewahren=self._oeffne_datenschutz)
        self.home.diktat_gewaehlt.connect(self._zeige_diktat)
        self.insights = SeiteStatistik(
            store, settings, self._add_dictionary_rule, self._kontext_speicher,
            partial(sprung.steht_da, self))
        self.insights.geaendert.connect(self._zeige_zeitraum)
        self.insights.einstellung_gewuenscht.connect(self._zur_einstellung)
        self.insights.diktate_gewuenscht.connect(self._zu_hakenden)
        self.kopf.nimm_zeitraum(self.insights.wahl)
        self.stimme = StationStimme(settings, dienst)
        self.woerter = StationWoerter(settings, dienst)
        self.allgemein = SeiteAllgemein(settings, dienst, store)
        self.format = StationFormat(settings, dienst, store, self._kontext_speicher)
        self._satzseiten = (self.stimme, self.woerter, self.allgemein, self.format)
        for seite in (self.home, self.insights, *self._satzseiten):
            self._stack.addWidget(seite)
        content = QWidget()
        content.setObjectName("content")
        content.setStyleSheet(f"QWidget#content {{ background: {BG}; }}")
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(0, 0, 0, 0)
        content_lay.addWidget(self._stack)
        layout.addWidget(content, 1)
        layout.addWidget(self.fuss)
        self.suche = Suche(self, settings, store, partial(sprung.inhalt, self._satzseiten))
        self.suche.gewaehlt.connect(self._springe)
        self.kopf.nimm_suchfeld(self.suche.feld)

        self.show_page("home")
        self._ordne_rahmen()

    # -- Navigation ---------------------------------------------------------------

    def _springe(self, treffer, suchtext: str) -> None:
        sprung.zu(self, treffer, suchtext)

    def _zur_einstellung(self, schluessel: str, wort: str) -> None:
        sprung.zur_einstellung(self, schluessel, wort)

    def _zu_hakenden(self, grund: str, zeitraum: str) -> None:
        sprung.zu_hakenden(self, grund, zeitraum)

    def keyPressEvent(self, event) -> None:
        # Hier kommt nur an, was niemand sonst wollte: Lostippen im Verlauf sucht.
        if not (self._stack.currentWidget() is self.home and self.suche.tippe(event)):
            super().keyPressEvent(event)

    def _kontext_speicher(self):
        """Verbindung zum Projekt-Gedaechtnis fuer Statistik und Formate (V-14)."""
        from ..kontext import oeffne

        return oeffne(getattr(self.settings.advanced, "kontext_lernen", True))

    def _oeffne_datenschutz(self) -> None:
        self.show_page("allgemein")
        self.allgemein.zeige_teil(self.allgemein.daten)

    def _add_dictionary_rule(self, wrong: str, right: str):
        """Vorschlag aus der Statistik oder „Wort verbessern“ als Woerterbuch-Regel.

        Gibt zurueck, womit genau diese Regel wieder verschwindet (fuer „Rueckgaengig“),
        oder None, wenn es sie schon gab.

        Speichern allein reicht nicht: Erst `on_changed` zieht die laufende Pipeline nach."""
        line = f"{wrong} => {right}"
        rules = self.settings.output.dictionary
        if any(str(existing).strip().lower() == line.lower() for existing in rules):
            return None
        rules.append(line)
        self.settings.save()
        log.info("Woerterbuch-Regel uebernommen: %s", inhalt(line))
        self._kontext_vergessen(wrong)
        self._dienst.on_changed("dictionary")
        return partial(self._entferne_regel, line)

    def _entferne_regel(self, zeile: str) -> None:
        regeln = self.settings.output.dictionary
        if zeile in regeln:
            regeln.remove(zeile)
            self.settings.save()
            log.info("Woerterbuch-Regel zurueckgenommen: %s", inhalt(zeile))
            self._dienst.on_changed("dictionary")

    def _kontext_vergessen(self, falsch: str) -> None:
        """Die falsche Schreibweise auch aus dem Gedaechtnis nehmen (V-14/H-B3).

        Ohne das bliebe der Fehler im Priming: `kontext.db` gibt gelernte Begriffe
        als `initial_prompt` an Whisper zurueck — die Erkennung haette also weiter
        „Cloud-Code" gehoert, und die frische Regel haette es hinterher jedes Mal
        wieder korrigieren muessen. Fehlschlaege sind hier folgenlos: Die Regel
        steht bereits und wirkt."""
        speicher = self._kontext_speicher()
        if speicher is None or not falsch.strip():
            return
        anzahl = speicher.vergiss(begriff=falsch)
        if anzahl:
            log.info("Gedaechtnis: %s vergessen (%d Eintraege).", inhalt(falsch), anzahl)

    def show_page(self, key: str) -> None:
        key = {"text": "home"}.get(key, key)
        index = self.PAGE_KEYS.index(key) if key in self.PAGE_KEYS else 0
        # Wer eine Seite verlaesst, hat fertig getippt: offene Textfelder jetzt uebernehmen.
        if self._stack.currentIndex() != index:
            self._schreibe_offenes()
        self._stack.setCurrentIndex(index)
        self._markiere_seite()
        self._stack.currentWidget().refresh()

    def _schreibe_offenes(self) -> None:
        seite = self._stack.currentWidget()
        if seite in self._satzseiten:
            seite.commit()

    def _markiere_seite(self) -> None:
        """Station oder Kopfzeilen-Seite hervorheben, auf der man gerade steht."""
        seite = self.PAGE_KEYS[self._stack.currentIndex()]
        station = {"home": "text"}.get(seite, seite)
        self.band.setze_gewaehlt(station if station in dict(STATIONEN) else "")
        self._zeige_zeitraum()
        self.kopf.setze_gewaehlt(seite)
        self._ordne_rahmen()

    def _zeige_zeitraum(self) -> None:
        """Kopfzeile und Band sprechen auf der Statistik vom Zeitraum, sonst vom Diktat."""
        an = self._stack.currentWidget() is self.insights
        self.kopf.zeige_zeitraum(an)
        self.band.setze_angaben(self.insights.bandangaben() if an else None)

    # -- Das Diktat im Band ---------------------------------------------------------

    def _blaettere(self, schritt: int) -> None:
        self.home.schritt(schritt)

    def _stelle_pfeile(self) -> None:
        eintrag = self._gezeigt
        self.kopf.setze_diktat(wann(eintrag["ts"]) if eintrag else "",
                               bool(self.home.nachbar(1)), bool(self.home.nachbar(-1)))

    def _zeige_diktat(self, eintrag: dict | None) -> None:
        if eintrag is None and self.home.leiste.aktiv():
            return                     # nur die Suche ist leer, nicht der Verlauf
        self._gezeigt = eintrag
        nummer = self._diktat = eintrag["id"] if eintrag else 0
        self._stelle_pfeile()
        stand = (nummer, eintrag["cleaned"], eintrag.get("ton")) if eintrag else None
        if stand == self._bildstand:
            return                     # sonst laese jede Aktualisierung die Aufnahme neu
        self._bildstand = stand
        self.band.setze_bild(bild(eintrag, self._store.raw_text(nummer) if eintrag else "",
                                  self._ton(nummer) if eintrag else None))

    def _ton(self, nummer: int):
        if self.ton_fn is not None:
            return self.ton_fn(nummer)
        gelesen = self._store.ton.lies(nummer)
        return gelesen[0] if gelesen else None

    def open_page(self, key: str) -> None:
        """Fenster anzeigen + Seite waehlen (Tray-Klick, Zweitstart).

        Ein minimiertes Fenster holen show() und raise_() nicht zurueck — es blieb
        unsichtbar in der Taskleiste, und der Klick wirkte wie ins Leere (gemeldet:
        „öffnet sich oft nicht"). Das Minimiert-Bit allein zu loeschen laesst ein
        vorher maximiertes Fenster maximiert. Danach bittet `restore_foreground`
        Windows ausdruecklich um den Vordergrund: Ohne das blinkt das Fenster nur
        in der Taskleiste, wenn der Wunsch aus einem Hintergrundprozess kommt."""
        from .focusrestore import restore_foreground

        self.show_page(key)
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        restore_foreground(int(self.winId()))

    def melde_nachbearbeitung(self, text: str, grund: str) -> None:
        """Ergebnis der Nachbearbeitung an die Startseite durchreichen.

        Nur ein Durchreicher: Das Fortschritts-Fenster gehoert zum Verlauf, und der
        liegt auf der Startseite. Die Verdrahtung kommt aber von der App, die die
        Seiten nicht kennt."""
        self.home.melde_nachbearbeitung(text, grund)

    def _on_history_edited(self) -> None:
        """Ein Diktat geloescht oder verbessert. Die Statistik rechnet beim Oeffnen neu."""
        self._stelle_pfeile()

    def refresh_data(self) -> None:
        """Nach jedem aufgezeichneten Diktat: sichtbare Seite aktualisieren."""
        if not self.isVisible():
            return
        # Immer: Nach der Liste richtet sich das Band, und das steht ueber jeder Seite.
        self.home.refresh()
        self._stelle_pfeile()
        if self._stack.currentWidget() is self.insights:
            self.insights.refresh()

    # -- Fenster -------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.home.refresh()            # Diktate aus der Zeit im Tray
        self._stelle_pfeile()
        # Titelleiste/Rahmen in App-Farben (Win 11, Best-Effort) — nahtloser Uebergang
        # statt Standard-Windows-Chrome. hide_caption: kein Icon/„Fleech x.y.z" in der
        # Leiste (der Fenstertitel bleibt fuer Taskleiste/Alt-Tab erhalten).
        from .titlebar import apply_dark_titlebar

        apply_dark_titlebar(self, hide_caption=True, leiste=BAND, schrift=AUF_BAND)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne_rahmen()
        grip = getattr(self, "_size_grip", None)
        if grip is not None:
            grip.move(self.width() - grip.width(), self.height() - grip.height())
            grip.raise_()

    def _ordne_rahmen(self) -> None:
        hoehen = stufe(self.width(), self.height())
        # Offen ist das Band nur beim Verlauf; jede andere Seite braucht den Platz selbst.
        beim_verlauf = self._stack.currentWidget() is self.home
        zu = self.settings.interface.band_zu
        self.kopf.setze_stufe(hoehen)
        self.kopf.setze_klappe(beim_verlauf, zu)
        self.band.setze_stufe(hoehen, zu or not beim_verlauf)
        self.fuss.setze_stufe(hoehen)

    def _klappe_band(self) -> None:
        self.settings.interface.band_zu = not self.settings.interface.band_zu
        self.settings.save()
        self._ordne_rahmen()

    def closeEvent(self, event) -> None:
        # Offene Textfelder verbindlich uebernehmen, BEVOR gespeichert wird — sonst
        # geht ein noch nicht bestaetigter Eintrag (Cursor im Feld) verloren.
        self._schreibe_offenes()
        w = self.settings.window
        # `geometry()`, nicht `x()`/`y()`: Letztere sind bei einem Hauptfenster die
        # Ecke des RAHMENS mitsamt Titelleiste, `setGeometry()` beim Start setzt
        # aber die Innenflaeche. Der Unterschied liess das Fenster bei jedem Start
        # um die Titelleistenhoehe (31 px) nach oben wandern, bis die Leiste aus
        # dem Bild war. Minimiert oder maximiert geschlossen zaehlt die normale Lage.
        g = (self.normalGeometry() if (self.isMaximized() or self.isMinimized())
             else self.geometry())
        w.x, w.y, w.width, w.height = g.x(), g.y(), g.width(), g.height()
        self.settings.save()
        event.ignore()
        self.hide()
        self._on_close_to_tray()
