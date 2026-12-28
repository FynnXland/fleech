"""Das Fenstergeruest: Kopfzeile, Band, Fusszeile, Seitenwechsel, Geometrie.

Das Band (`weg/band.py`) ist die Navigation und zeigt zugleich das gewaehlte Diktat.
Bis die Stationen eigene Seiten haben, oeffnen sie die bisherigen.

Die vier Seiten selbst liegen in `ui/pages/`, die Bausteine in `ui/widgets.py`,
die Dialoge in `ui/dialogs.py`, die Farben in `ui/theme.py`. Hier bleibt nur, was
das Fenster als Ganzes betrifft.

Schliessen minimiert in den Tray (DesktopApp-Verhalten unveraendert). Geometrie
persistiert in settings.window.

Der Block „Weiterhin von hier erreichbar" unten ist kein Versehen: Tests und
andere Module ziehen diese Namen seit jeher aus `main_window`. Der Umzug soll
aufraeumen, nicht brechen — wer heute laeuft, laeuft weiter.
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow, QSizeGrip, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __version__
from ..i18n import tr
from ..history import HistoryStore
from ..usersettings import UserSettings
from .theme import (  # noqa: F401
    ACCENT, ACCENT_DIM, AUF_BAND, BAND, BAND_TIEF, BG, BORDER_HAIRLINE, CARD, MUTED, SIDEBAR,
    TEXT, _STREAK_SHADES,
    button_qss, style_button,
)

# -- Weiterhin von hier erreichbar (Re-Export, siehe Modul-Docstring) --------------
from .dialogs import (  # noqa: F401
    DictionarySuggestionDialog, PromptDialog,
)
from .pages.apps import _STALE_APP_DAYS, AppsPage  # noqa: F401
from .pages.home import HistoryEntryRow, HomePage  # noqa: F401
from .pages.insights import (  # noqa: F401
    _DAYPART_LABELS, _RANGE_DAYS, INSIGHT_RANGES, InsightsPage, _processing_summary,
)
from .pages.vorschlagskarte import _ADVICE_SCAN, _ADVICE_SHOWN  # noqa: F401
from .pages.profiles import ProfilesPage  # noqa: F401
from .widgets import (  # noqa: F401
    HelpBadge, StreakCalendar, UsageBar, _ElidedLabel, _dauer, _diktierzeit_text, _passt,
)
from .weg.band import STATIONEN, Band
from .weg.diktatbild import bild
from .weg.fusszeile import Fusszeile
from .weg.kopfzeile import Kopfzeile, wann
from .weg.masse import stufe
from ..protokolltext import inhalt


log = logging.getLogger(__name__)


MINDESTGROESSE = (720, 520)
DIKTATE_IM_BAND = 200         # so weit blaettern die Pfeile in der Kopfzeile zurueck


class MainWindow(QMainWindow):
    PAGE_KEYS = ("home", "insights", "profiles", "apps", "settings")
    # Zu welcher Station eine Einstellungsseite gehoert (Reihenfolge: SettingsPanel.PAGES);
    # leer = Einstellungen, die an keiner Station wirken.
    _STATION_DER_SEITE = ("stimme", "format", "woerter", "stimme", "stimme", "", "", "")
    _EINSTELLUNG = {"stimme": 0, "woerter": 2, "settings": 7}
    # „Formate" ist eine Seite mit zwei Reitern; die Navigation fuehrt zum letzten.
    _REITER = ("profiles", "apps")

    def __init__(self, settings: UserSettings, store: HistoryStore,
                 settings_panel: QWidget, on_close_to_tray, on_reprocess=None):
        super().__init__()
        self.settings = settings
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
        self._diktate: list[dict] = []
        self._diktat = 0               # Nummer des Diktats im Band
        self._diktat_folgt = True      # das Band zeigt immer das neueste
        self._bildstand = None
        layout.addWidget(self.kopf)
        layout.addWidget(self.band)

        # -- Seiten ----------------------------------------------------------------
        self._stack = QStackedWidget()
        self.home = HomePage(settings, store, on_change=self._on_history_edited,
                             on_reprocess=on_reprocess)
        self.home.diktat_gewaehlt.connect(self._zeige_diktat)
        self.insights = InsightsPage(store, on_add_rule=self._add_dictionary_rule,
                                     settings=settings,
                                     on_ignored=self._reload_dictionary_editor,
                                     kontext_fn=self._kontext_speicher)
        self.profiles = ProfilesPage(
            settings, store,
            on_changed=getattr(settings_panel, "_on_changed", None),
        )
        self.apps = AppsPage(
            settings, store,
            on_changed=getattr(settings_panel, "_on_changed", None),
            kontext_fn=self._kontext_speicher,
        )
        self._formate_reiter = "profiles"
        for seite in (self.profiles, self.apps):
            seite.kopf.reiter_gewaehlt.connect(self.show_page)
        self.settings_panel = settings_panel
        # Karten per Rechtsklick ausblendbar — ersetzt elf Checkboxen.
        _notify = getattr(settings_panel, "_on_changed", None)
        self.home.enable_hiding(settings, _notify)
        self.insights.enable_hiding(settings, _notify)
        self._stack.addWidget(self.home)
        self._stack.addWidget(self.insights)
        self._stack.addWidget(self.profiles)
        self._stack.addWidget(self.apps)
        self._stack.addWidget(settings_panel)
        content = QWidget()
        content.setObjectName("content")
        content.setStyleSheet(f"QWidget#content {{ background: {BG}; }}")
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(0, 0, 0, 0)
        content_lay.addWidget(self._stack)
        layout.addWidget(content, 1)
        layout.addWidget(self.fuss)
        self.settings_panel._nav.currentRowChanged.connect(self._markiere_seite)

        self.apply_interface()
        self.show_page("home")
        self._ordne_rahmen()

    # -- Navigation ---------------------------------------------------------------

    def _kontext_speicher(self):
        """Verbindung zum Projekt-Gedaechtnis fuer die Insights-Seite (V-14)."""
        from ..kontext import oeffne

        return oeffne(getattr(self.settings.advanced, "kontext_lernen", True))

    def _add_dictionary_rule(self, wrong: str, right: str) -> None:
        """Vorschlag aus den Insights als Woerterbuch-Regel uebernehmen.

        Ein Klick statt „Einstellungen oeffnen, Woerterbuch finden, Zeile tippen" —
        genau die Handlung, auf die die Beobachtung hinauslaeuft."""
        line = f"{wrong} => {right}"
        rules = self.settings.output.dictionary
        if any(str(existing).strip().lower() == line.lower() for existing in rules):
            return
        rules.append(line)
        self.settings.save()
        log.info("Woerterbuch-Regel aus Insights uebernommen: %s", inhalt(line))
        self._kontext_vergessen(wrong)
        # Settings-Seite und laufende Pipeline nachziehen (dieselbe Nahtstelle, die
        # auch der Editor nutzt) — sonst greift die Regel erst nach einem Neustart.
        notify = getattr(self.settings_panel, "_on_changed", None)
        if callable(notify):
            notify("dictionary")
        reload_editor = getattr(self.settings_panel, "reload_dictionary", None)
        if callable(reload_editor):
            reload_editor()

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
        panel_refresh = getattr(self.settings_panel, "_refresh_kontext_zeile", None)
        if callable(panel_refresh):
            panel_refresh()

    def _reload_dictionary_editor(self) -> None:
        """Woerterbuch-Seite (inkl. Ignorier-Liste) nachziehen, wenn sich die Daten
        ausserhalb des Editors geaendert haben (z. B. „Ignorieren" in den Insights)."""
        reload_editor = getattr(self.settings_panel, "reload_dictionary", None)
        if callable(reload_editor):
            reload_editor()

    def show_page(self, key: str) -> None:
        key = {"text": "home", "format": "formate"}.get(key, key)
        if key in self._EINSTELLUNG:
            # Wer schon auf einer passenden Seite steht, bleibt dort.
            ziel = "" if key == "settings" else key
            if self._STATION_DER_SEITE[self.settings_panel._nav.currentRow()] != ziel:
                self.settings_panel._nav.setCurrentRow(self._EINSTELLUNG[key])
            key = "settings"
        if key == "formate":
            key = self._formate_reiter
        elif key in self._REITER:
            self._formate_reiter = key
        index = self.PAGE_KEYS.index(key) if key in self.PAGE_KEYS else 0
        # Wer die Einstellungen verlaesst, hat fertig getippt: offene Textfelder
        # jetzt uebernehmen (der Fuss verspricht „automatisch gespeichert").
        einstellungen = self.PAGE_KEYS.index("settings")
        if self._stack.currentIndex() == einstellungen and index != einstellungen:
            self.settings_panel.commit()
        self._stack.setCurrentIndex(index)
        self._markiere_seite()
        self._lade_diktate()
        if key == "home":
            self.home.refresh()
        elif key == "insights":
            self.insights.refresh()
        elif key == "profiles":
            self.profiles.refresh()
        elif key == "apps":
            self.apps.refresh()

    def _markiere_seite(self, _zeile: int = 0) -> None:
        """Station oder Kopfzeilen-Seite hervorheben, auf der man gerade steht."""
        seite = self.PAGE_KEYS[self._stack.currentIndex()]
        station = {"home": "text", "profiles": "format", "apps": "format"}.get(seite, "")
        if seite == "settings":
            station = self._STATION_DER_SEITE[max(0, self.settings_panel._nav.currentRow())]
        self.band.setze_gewaehlt(station)
        self.kopf.setze_gewaehlt("" if station else seite)
        self._ordne_rahmen()

    # -- Das Diktat im Band ---------------------------------------------------------

    def _lade_diktate(self) -> None:
        """Liste fuer die Pfeile nachziehen; das Band folgt dem neuesten Diktat, bis
        jemand ein aelteres waehlt."""
        self._diktate = self._store.recent(DIKTATE_IM_BAND)
        gewaehlt = next((e for e in self._diktate if e["id"] == self._diktat), None)
        if self._diktat_folgt or gewaehlt is None:
            gewaehlt = self._diktate[0] if self._diktate else None
        self._zeige_diktat(gewaehlt)

    def _blaettere(self, schritt: int) -> None:
        nummern = [e["id"] for e in self._diktate]
        if self._diktat not in nummern:
            return
        ziel = nummern.index(self._diktat) + schritt
        if 0 <= ziel < len(nummern):
            self._zeige_diktat(self._diktate[ziel])
            self.home.waehle(nummern[ziel])

    def _zeige_diktat(self, eintrag: dict | None) -> None:
        nummern = [e["id"] for e in self._diktate]
        nummer = eintrag["id"] if eintrag else 0
        self._diktat = nummer
        self._diktat_folgt = not nummern or nummer == nummern[0]
        stelle = nummern.index(nummer) if nummer in nummern else -1
        self.kopf.setze_diktat(wann(eintrag["ts"]) if eintrag else "",
                               0 <= stelle < len(nummern) - 1, stelle > 0)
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

    def apply_interface(self) -> None:
        """UI-Bausteine gemaess settings.interface schalten (live aus den Settings)."""
        self.home.apply_interface(self.settings.interface)
        self.insights.apply_interface(self.settings.interface)

    def _on_history_edited(self) -> None:
        """Nach dem Loeschen eines einzelnen Verlaufseintrags: Insights nachziehen."""
        self.insights.refresh()

    def refresh_data(self) -> None:
        """Nach jedem aufgezeichneten Diktat: sichtbare Seite aktualisieren."""
        if not self.isVisible():
            return
        self._lade_diktate()
        current = self._stack.currentIndex()
        if current == 0:
            self.home.refresh()
        elif current == 1:
            self.insights.refresh()
        elif current == 2:
            self.profiles.refresh()

    # -- Fenster -------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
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
        self.settings_panel.commit()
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
