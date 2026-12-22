"""Anwendungen: welches Profil greift in welchem Programm.

Drei Spalten — Programme, Zuordnung, Detail. Die Seite fuehrt bewusst Buch
darueber, wann ein zugewiesenes Programm zuletzt gesehen wurde: Ein Tippfehler im
Prozessnamen faellt sonst nie auf, weil das Profil einfach stumm nie greift.
"""

from __future__ import annotations

import logging
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
    QWidget,
)

from ...history import HistoryStore
from ...i18n import N_, tr
from ...profiles import anzeigename as profilname
from ...usersettings import UserSettings
from ..theme import (
    ACCENT, ACCENT_DIM, AMBER, BORDER_CONTROL, BORDER_HAIRLINE, CARD, FS_KLEIN, FS_LESE,
    FS_TEXT, FS_UNTERTITEL, MUTED, NAV_ACTIVE_BG, PAGE_MARGINS, PAGE_SPACING, RADIUS_GROSS,
    RADIUS_KLEIN, RADIUS_MITTEL, ROW_HOVER, SIDEBAR, TEXT, TRACK, page_title_qss, style_button,
)
from ..settings.fusszeile import Fusszeile, speichere_und_melde
from ..widgets import RueckgaengigLeiste, _card, _no_hscroll, _passt, _suchfeld
from ...protokolltext import inhalt
from .titelregeln import RegelZeile, entferne, lege_zurueck


log = logging.getLogger(__name__)


# Ab wie vielen Tagen ohne Sichtung ein zugewiesener Prozess als verdaechtig gilt.
# Bewusst grosszuegig: eine App, die man nur monatlich braucht, soll nicht sofort
# als Fehler markiert werden — es geht um Tippfehler und umbenannte Programme.
_STALE_APP_DAYS = 30


class AppsPage(QWidget):
    """Zuordnung App → Profil, von der APP aus gedacht.

    Auf der Profilseite stand dieselbe Beziehung andersherum („welche Apps gehoeren
    zu diesem Profil?") — und damit an der falschen Stelle: Ein Profil beantwortet
    seit den Ausgabeformaten die Frage „was wird aus dem Diktat", nicht „wo".
    Gefragt wird im Alltag aber „was soll Fleech in DIESEM Programm tun?" — genau
    das ist diese Seite.

    Die Daten bleiben unveraendert: zugewiesen wird weiterhin in `profil["apps"]`,
    nur die Blickrichtung dreht sich. Keine Migration.
    """

    KEIN_PROFIL = N_("— kein Profil (Standard)")

    def __init__(self, settings: UserSettings, store: HistoryStore, on_changed=None,
                 kontext_fn=None):
        super().__init__()
        self.settings = settings
        self.store = store
        self._on_changed = on_changed or (lambda section: None)
        # Zugang zum Projekt-Gedaechtnis (gelernte Titel-Segmente, V-11). Als
        # Funktion statt als Verbindung: SQLite-Verbindungen gehoeren dem Thread,
        # der sie oeffnet — dieselbe Nahtstelle nutzt schon die Insights-Seite.
        self._kontext_fn = kontext_fn
        self._segment_cache: dict = {}
        self._loading = False

        from PySide6.QtWidgets import QComboBox, QLineEdit

        from ..chevron import apply_chevrons

        layout = QVBoxLayout(self)
        # Dieselben Masse wie Home, Insights und Profile — siehe theme.PAGE_MARGINS.
        # Diese Seite war herausgewachsen (Rand 28/24/28/20, Titel 17 pt), und beim
        # Umschalten sprang dadurch sichtbar das ganze Layout.
        layout.setContentsMargins(*PAGE_MARGINS)
        layout.setSpacing(PAGE_SPACING)
        titel = QLabel(tr("Apps"))
        titel.setStyleSheet(page_title_qss())
        layout.addWidget(titel)
        unter = QLabel(tr("Anwendung links wählen. In der Mitte, welches Profil "
                          "Fleech dort automatisch nimmt — rechts, zwischen welchen "
                          "die Profiltaste dort wechselt. Ohne Zuordnung gilt das "
                          "Standardprofil oder das, was du von Hand gewählt hast."))
        unter.setWordWrap(True)
        unter.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        layout.addWidget(unter)
        self._baue_vorschlagskarte(layout)
        self._baue_jetzt_zeile(layout)

        body = QHBoxLayout()
        body.setSpacing(PAGE_SPACING)   # 12 wie Home, Insights und Profile (war 14)
        layout.addLayout(body, 1)

        list_style = (
            f"QListWidget {{ background: transparent; border: none; outline: none;"
            f"  color: {TEXT}; font-size: {FS_LESE}pt; }}"
            f"QListWidget::item {{ padding: 7px 10px; border-radius: {RADIUS_MITTEL}px; }}"
            f"QListWidget::item:hover {{ background: {ROW_HOVER}; }}"
            f"QListWidget::item:selected {{ background: {NAV_ACTIVE_BG}; color: {ACCENT}; }}"
        )
        links, links_box = _card(tr("Anwendungen"))
        self._app_suche = _suchfeld(tr("Anwendung suchen …"))
        self._app_suche.textChanged.connect(lambda _t: self._filter_apps())
        links_box.addWidget(self._app_suche)
        self._apps = QListWidget()
        self._apps.setStyleSheet(list_style)
        _no_hscroll(self._apps)
        self._apps.currentRowChanged.connect(lambda _r: self._refresh_detail())
        links_box.addWidget(self._apps, 1)
        body.addWidget(links, 5)

        rechts, rechts_box = _card(tr("Zuordnung"))
        self._app_titel = QLabel("")
        self._app_titel.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600;")
        rechts_box.addWidget(self._app_titel)

        hinweis = QLabel(tr("Profil für diese Anwendung"))
        hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        rechts_box.addWidget(hinweis)
        self._profil_combo = QComboBox()
        self._profil_combo.setStyleSheet(apply_chevrons(
            f"QComboBox {{ background: {CARD}; color: {TEXT};"
            f"  border: 1px solid {BORDER_CONTROL}; border-radius: {RADIUS_MITTEL}px;"
            f"  padding: 6px 10px; }}"
            f"QComboBox::drop-down {{ border: none; width: 22px; }}"
            f"QComboBox::down-arrow {{ width: 11px; height: 11px;"
            f"  margin-right: 6px; image: url(__CHEV_DOWN__); }}"
            f"QComboBox QAbstractItemView {{ background: {SIDEBAR}; color: {TEXT};"
            f"  border: 1px solid {TRACK}; outline: none; padding: 4px;"
            f"  selection-background-color: {NAV_ACTIVE_BG};"
            f"  selection-color: {ACCENT}; }}"))
        self._profil_combo.currentIndexChanged.connect(self._on_profil_gewaehlt)
        rechts_box.addWidget(self._profil_combo)

        # Eigene, DRITTE Spalte: acht Profile in die Zuordnungs-Karte gequetscht
        # zeigten drei Zeilen mit Scrollbalken — man sah nicht einmal, welche
        # angehakt sind. Und es ist ohnehin eine andere Frage: „welches Profil gilt
        # hier" (Mitte) gegen „zwischen welchen kann ich hier wechseln" (rechts).
        dritte, dritte_box = _card(tr("Schnellwechsel"))
        self._app_titel2 = QLabel("")
        self._app_titel2.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600;")
        dritte_box.addWidget(self._app_titel2)
        schnell_hinweis = QLabel(tr(
            "Was die Profiltaste in dieser Anwendung durchtippt — und beim "
            "Halten zur Auswahl stellt. Alles angehakt = keine Einschränkung."))
        schnell_hinweis.setWordWrap(True)
        schnell_hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        dritte_box.addWidget(schnell_hinweis)
        self._schnell = QListWidget()
        # Ankreuz-Kaestchen im Design-System (15px, Radius 4, Akzent-Fuellung mit
        # generiertem Haken) — der Windows-Standardindikator sass hier als einziges
        # helles Element in einer dunklen Karte.
        self._schnell.setStyleSheet(apply_chevrons(
            list_style
            + f"QListWidget::indicator {{ width: 15px; height: 15px;"
              f"  border-radius: {RADIUS_KLEIN}px; border: 1.5px solid {BORDER_CONTROL};"
              f"  background: transparent; margin-right: 4px; }}"
              f"QListWidget::indicator:hover {{ border-color: {TEXT}; }}"
              f"QListWidget::indicator:checked {{ background: {ACCENT};"
              f"  border-color: {ACCENT}; image: url(__CHEV_CHECK__); }}"))
        _no_hscroll(self._schnell)
        self._schnell.itemChanged.connect(self._schnell_geaendert)
        dritte_box.addWidget(self._schnell, 1)

        rechts_box.addSpacing(8)
        regel_hinweis = QLabel(tr(
            "Ausnahmen nach Fenstertitel — derselbe Prozess trägt oft sehr "
            "verschiedene Kontexte (ein Editor mit Code, einer mit Notizen). "
            "Eine Ausnahme gewinnt gegen das Profil oben. Das × entfernt sie."))
        regel_hinweis.setWordWrap(True)
        regel_hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        rechts_box.addWidget(regel_hinweis)
        self._regeln = QListWidget()
        # Eigene Zeilen-Widgets (RegelZeile) tragen ihre Ränder selbst: Item-Padding
        # würde sie abschneiden und das × verdecken.
        self._regeln.setStyleSheet(
            list_style.replace("padding: 7px 10px;", "padding: 0px;"))
        _no_hscroll(self._regeln)
        self._regeln.setMinimumHeight(60)
        rechts_box.addWidget(self._regeln, 1)
        # Entfernen ist umkehrbar (Audit-Befund 4): dasselbe Muster wie Profile
        # und Verlauf. (Profilname, Eintrag, Stelle) der zuletzt entfernten Regel.
        self._regel_weg: tuple[str, str, int] | None = None
        self._regel_rueckgaengig = RueckgaengigLeiste(self._regel_zurueck)
        rechts_box.addWidget(self._regel_rueckgaengig)

        self._baue_titel_uebernahme(rechts_box)

        neu_row = QHBoxLayout()
        neu_row.setSpacing(6)
        self._regel_titel = QLineEdit()
        self._regel_titel.setPlaceholderText(tr("Titel …"))
        self._regel_titel.setStyleSheet(
            f"QLineEdit {{ background: {CARD}; color: {TEXT};"
            f"  border: 1px solid {BORDER_CONTROL}; border-radius: {RADIUS_MITTEL}px;"
            f"  padding: 6px 10px; font-size: {FS_LESE}pt; }}"
            f"QLineEdit:focus {{ border-color: {ACCENT}; }}")
        self._regel_titel.returnPressed.connect(self._regel_hinzufuegen)
        neu_row.addWidget(self._regel_titel, 3)
        self._regel_profil = QComboBox()
        self._regel_profil.setStyleSheet(self._profil_combo.styleSheet())
        neu_row.addWidget(self._regel_profil, 2)
        plus = style_button(QPushButton(tr("Hinzufügen")), "ghost")
        plus.clicked.connect(self._regel_hinzufuegen)
        neu_row.addWidget(plus)
        rechts_box.addLayout(neu_row)
        body.addWidget(rechts, 5)
        body.addWidget(dritte, 4)
        # Scheitert das Speichern, sagt es die Seite (bis 6.6.3 nur das Log).
        self._speicherfehler = Fusszeile(self._speichern, mit_hinweis=False)
        layout.addWidget(self._speicherfehler)
        # Namen fuer Bildschirmleser: Die Beschriftungen stehen als eigene Labels
        # ueber den Feldern und sind fuer Qt unverbunden.
        for feld, name in (
                (self._app_suche, tr("Anwendung suchen …")),
                (self._apps, tr("Anwendungen")),
                (self._profil_combo, tr("Profil für diese Anwendung")),
                (self._schnell, tr("Schnellwechsel")),
                (self._regeln, tr("Ausnahmen nach Fenstertitel")),
                (self._regel_titel, tr("Titel der neuen Ausnahme")),
                (self._regel_profil, tr("Profil der neuen Ausnahme"))):
            feld.setAccessibleName(name)

    # -- Zuordnungsvorschläge aus dem Verlauf (V-13/G-4 + H-7) ----------------------

    def _baue_vorschlagskarte(self, layout) -> None:
        """Die Karte oben: „In X hast du N Diktate gemacht. Kein Profil zugewiesen."

        Sie steht bewusst hier und nicht in den Insights (Widerspruch W-4): Die
        Regel entsteht auf dieser Seite — ein Vorschlag zwei Klicks von seiner
        Umsetzung entfernt ist ein Hinweis, kein Angebot.
        """
        from PySide6.QtWidgets import QFrame

        self._vorschlag_karte = QFrame()
        # QSS auf den Container scopen (CLAUDE.md): ein unscoped QFrame{…} malt
        # Pillen hinter jedes Kind-QLabel.
        self._vorschlag_karte.setObjectName("vorschlagKarte")
        self._vorschlag_karte.setStyleSheet(
            f"QFrame#vorschlagKarte {{ background: {CARD};"
            f"  border: 1px solid {ACCENT_DIM}; border-radius: {RADIUS_GROSS}px; }}")
        self._vorschlag_lay = QVBoxLayout(self._vorschlag_karte)
        self._vorschlag_lay.setContentsMargins(12, 10, 12, 10)
        self._vorschlag_lay.setSpacing(8)
        layout.addWidget(self._vorschlag_karte)
        self._vorschlag_karte.setVisible(False)

    def _zeige_vorschlaege(self) -> None:
        """Karte neu erheben. Ohne Vorschlag verschwindet sie ganz."""
        from .appsvorschlaege import vorschlaege

        while self._vorschlag_lay.count():
            eintrag = self._vorschlag_lay.takeAt(0)
            widget = eintrag.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        try:
            nutzung, gesamt = self.store.app_nutzung()
        except Exception:
            log.debug("App-Nutzung nicht abrufbar.", exc_info=True)
            nutzung, gesamt = [], 0
        offen = vorschlaege(nutzung, gesamt, self._items(), self._ignorierte_apps())
        for vorschlag in offen:
            self._vorschlag_lay.addWidget(self._vorschlag_zeile(vorschlag))
        self._vorschlag_karte.setVisible(bool(offen))

    def _vorschlag_zeile(self, vorschlag) -> QWidget:
        zeile = QWidget()
        lay = QVBoxLayout(zeile)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        text = QLabel(vorschlag.satz())
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt;")
        lay.addWidget(text)
        knopfreihe = QHBoxLayout()
        knopfreihe.setSpacing(6)
        for name, art in ((vorschlag.profil, "primary"),
                          (vorschlag.alternative, "ghost")):
            if not name:
                continue
            anzeige = profilname(name)
            knopf = style_button(QPushButton(
                tr("{name} zuweisen", name=anzeige) if art == "primary" else anzeige), art)
            knopf.setProperty("app", vorschlag.app)
            knopf.setProperty("profil", name)
            knopf.setToolTip(tr("Trägt {app} beim Profil „{name}“ ein — dieselbe "
                                "Regel, die du unten von Hand anlegen würdest. "
                                "Zugewiesen wird nur auf Klick.",
                                app=vorschlag.app, name=anzeige))
            # Werte am Knopf, gebundene Methode am Signal (CLAUDE.md,
            # Referenzzyklus): kein Lambda, das `self` in ein Kind-Widget zieht.
            knopf.clicked.connect(self._vorschlag_geklickt)
            knopfreihe.addWidget(knopf)
        weg = style_button(QPushButton(tr("Nicht mehr fragen")), "ghost")
        weg.setProperty("app", vorschlag.app)
        # Ehrlich, wo es weh tut: Die Liste hat (noch) keinen Editor. Ein Tooltip,
        # der auf eine Seite verweist, die es nicht gibt, ist genau die Sorte
        # Anzeige-ohne-Wirkung, gegen die diese ganze Karte gebaut ist.
        weg.setToolTip(tr("Diese Anwendung nicht mehr vorschlagen. Gilt dauerhaft; "
                          "zurückholen lässt es sich nur in der settings.json "
                          "(profiles.vorschlag_ignores). Ein Profil kannst du ihr "
                          "trotzdem jederzeit unten von Hand geben."))
        weg.clicked.connect(self._vorschlag_ignoriert)
        knopfreihe.addWidget(weg)
        knopfreihe.addStretch(1)
        lay.addLayout(knopfreihe)
        return zeile

    def _ignorierte_apps(self) -> list:
        liste = getattr(self.settings.profiles, "vorschlag_ignores", None)
        if not isinstance(liste, list):
            liste = self.settings.profiles.vorschlag_ignores = []
        return liste

    def _vorschlag_geklickt(self) -> None:
        knopf = self.sender()
        if knopf is None:
            return
        self._vorschlag_uebernehmen(str(knopf.property("app") or ""),
                                    str(knopf.property("profil") or ""))

    def _vorschlag_uebernehmen(self, app: str, profil: str) -> None:
        """Den Vorschlag zur Regel machen — dieselbe Struktur wie von Hand."""
        if not app or not profil:
            return
        self._setze_app_profil(app, profil)
        log.info("Vorschlag uebernommen: %s → Profil %s", app, profil)

    def _vorschlag_ignoriert(self) -> None:
        knopf = self.sender()
        app = str(knopf.property("app") or "") if knopf is not None else ""
        if not app:
            return
        liste = self._ignorierte_apps()
        if app.lower() not in {str(a).lower() for a in liste}:
            liste.append(app.lower())
        self._speichern()
        log.info("Zuordnungsvorschlag fuer %s abgelehnt.", app)
        self.refresh()

    # -- „Wenn du jetzt diktierst" (Vorschlag G-2) ----------------------------------

    def _baue_jetzt_zeile(self, layout) -> None:
        """Mitlaufende Zeile unter der Ueberschrift: was die Regeln JETZT ergaeben.

        Reine Anzeige. Der Takt laeuft nur, solange die Seite sichtbar ist —
        `foreground_now()` ist billig, aber ein Timer, der im Tray weiterlaeuft,
        ist trotzdem Unfug."""
        from PySide6.QtCore import QTimer

        self._letzter_fremder: tuple = ("", "")
        # Ringpuffer der zuletzt gesehenen fremden Fenster (V-11/G-3). Er haengt
        # bewusst am selben Poll: eine zweite Abfrage waere dieselbe Arbeit noch
        # einmal, nur zu einem anderen Zeitpunkt.
        self._titel_puffer: list = []
        self._titel_angebot: str = ""
        self._jetzt = QLabel("")
        self._jetzt.setWordWrap(True)
        self._jetzt.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_KLEIN}pt; background: {CARD};"
            f"  border: 1px solid {BORDER_HAIRLINE}; border-radius: {RADIUS_MITTEL}px;"
            f"  padding: 7px 10px;")
        self._jetzt.setToolTip(tr(
            "Führt die Zuordnung vor, statt sie zu behaupten: Vordergrund-App, "
            "das daraus aufgelöste Profil samt Regel, und was es am Diktat ändert. "
            "Ein Tippfehler in einer Titel-Regel fällt sonst nie auf — sie greift "
            "einfach stumm nie."))
        layout.addWidget(self._jetzt)
        # Gebundene Methode statt Lambda (CLAUDE.md, Referenzzyklus): ein Lambda mit
        # `self` als Attribut eines Kind-Objekts baut einen Zyklus.
        self._jetzt_timer = QTimer(self)
        self._jetzt_timer.setInterval(1000)
        self._jetzt_timer.timeout.connect(self._jetzt_aktualisieren)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._jetzt_aktualisieren()
        self._jetzt_timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._jetzt_timer.stop()
        self._regel_rueckgaengig_verwerfen()

    def _jetzt_aktualisieren(self) -> None:
        from .jetztzeile import beschreibe_jetzt, ist_fleech_selbst

        try:
            from ..windowsfocus import foreground_now

            app, titel = foreground_now()
        except Exception:
            log.debug("Vordergrund nicht abfragbar.", exc_info=True)
            app, titel = "", ""
        # Wer diese Seite ansieht, hat Fleech im Vordergrund. Interessant ist die
        # Anwendung, aus der er gerade kam — sonst zeigte die Zeile dauerhaft sich
        # selbst und beantwortete nie die Frage, um die es geht.
        selbst = ist_fleech_selbst(app)
        if app and not selbst:
            self._letzter_fremder = (app, titel)
            from .titelvorschlag import merke

            self._titel_puffer = merke(self._titel_puffer, app, titel)
        ziel = self._letzter_fremder if selbst else (app, titel)
        self._jetzt.setText(
            beschreibe_jetzt(self.settings, ziel[0], ziel[1], fleech_selbst=selbst))
        self._titel_angebot_aktualisieren()

    # -- Titel uebernehmen statt abtippen (V-11/G-3) --------------------------------

    def _baue_titel_uebernahme(self, box) -> None:
        """Knopf „Aktuellen Titel übernehmen" samt Angebot und Segment-Vorschlaegen.

        Bewusst ANZEIGEN statt still eintragen: Der zuletzt gesehene Titel kann
        der falsche sein (man hat zwischendurch geklickt). Das Feld bleibt
        editierbar, der Knopf fuellt es nur.
        """
        zeile = QHBoxLayout()
        zeile.setSpacing(6)
        self._titel_knopf = style_button(
            QPushButton(tr("Aktuellen Titel übernehmen")), "ghost")
        self._titel_knopf.setToolTip(tr(
            "Trägt den Fenstertitel der zuletzt im Vordergrund gewesenen fremden "
            "Anwendung unten ein — Fleech selbst zählt nicht. Der Titel bleibt "
            "danach änderbar; meist will man nur den stabilen Teil davon."))
        self._titel_knopf.clicked.connect(self._titel_uebernehmen)
        zeile.addWidget(self._titel_knopf)
        self._titel_hinweis = QLabel("")
        self._titel_hinweis.setWordWrap(True)
        self._titel_hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        zeile.addWidget(self._titel_hinweis, 1)
        box.addLayout(zeile)

        # Eigene Zeile fuer die Segment-Knoepfe: Ein ganzer Fenstertitel ist als
        # Bedingung fast immer zu genau („(866) ich habe …") — der stabile Teil
        # ist das, was man tatsaechlich eintragen will.
        self._segment_leiste = QWidget()
        self._segment_lay = QHBoxLayout(self._segment_leiste)
        self._segment_lay.setContentsMargins(0, 0, 0, 0)
        self._segment_lay.setSpacing(6)
        self._segmente_gezeigt: list = []
        box.addWidget(self._segment_leiste)
        self._segment_leiste.setVisible(False)

    def _titel_angebot_aktualisieren(self) -> None:
        """Angebot und Segment-Knoepfe auf die gewaehlte Anwendung nachziehen."""
        from .titelvorschlag import angebot, segmente

        app = self._aktuelle_app()
        titel, herkunft = angebot(getattr(self, "_titel_puffer", []), app)
        self._titel_angebot = titel
        self._titel_knopf.setEnabled(bool(app) and bool(titel))
        if not titel:
            self._titel_hinweis.setText(
                tr("Noch kein fremdes Fenster gesehen — wechsle einmal hinüber."))
        elif app and herkunft.lower() != app.lower():
            self._titel_hinweis.setText(
                tr("aus {app}: „{titel}“", app=herkunft, titel=titel))
        else:
            self._titel_hinweis.setText(tr("„{titel}“", titel=titel))
        self._zeige_segmente(segmente(getattr(self, "_titel_puffer", []), app,
                                      self._gelernte_segmente(app)))

    def _gelernte_segmente(self, app: str) -> list:
        """Was `kontext.db` fuer diesen Prozess an Titel-Segmenten gelernt hat.

        Je Anwendung einmal gemerkt: Die Anzeige laeuft im Sekundentakt, und
        jedes Mal eine SQLite-Verbindung zu oeffnen waere Dauerlast fuer eine
        Antwort, die sich zwischen zwei Diktaten nicht aendert. `refresh()` wirft
        den Merkzettel weg.

        Ohne Verbindung (Gedaechtnis aus, Datei weg) einfach leer — die Segmente
        aus dem Puffer stehen dann allein, und das ist kein Fehlerfall."""
        holen = getattr(self, "_kontext_fn", None)
        if not callable(holen) or not app:
            return []
        schluessel = app.lower()
        gemerkt = self._segment_cache.get(schluessel)
        if gemerkt is not None:
            return gemerkt
        segmente: list = []
        try:
            speicher = holen()
            if speicher is not None:
                segmente = [s for _app, s, _n in speicher.kontexte(app) if s]
        except Exception:
            log.debug("Titel-Segmente nicht abrufbar.", exc_info=True)
        self._segment_cache[schluessel] = segmente
        return segmente

    def _zeige_segmente(self, segmente: list) -> None:
        """Die Segment-Knoepfe nur neu bauen, wenn sich die Liste geaendert hat —
        der Poll laeuft jede Sekunde, und Widgets im Sekundentakt neu zu bauen
        laesst den Fokus springen."""
        if segmente == self._segmente_gezeigt:
            return
        self._segmente_gezeigt = list(segmente)
        while self._segment_lay.count():
            eintrag = self._segment_lay.takeAt(0)
            widget = eintrag.widget()
            if widget is not None:
                # Erst abhaengen, dann loeschen: `deleteLater` raeumt erst beim
                # naechsten Durchlauf der Ereignisschleife auf — bis dahin haengt
                # der alte Knopf sonst noch sichtbar am Container.
                widget.setParent(None)
                widget.deleteLater()
        for segment in segmente:
            knopf = style_button(QPushButton(segment), "ghost")
            knopf.setProperty("segment", segment)
            knopf.setToolTip(tr("Nur diesen Teil des Titels als Bedingung nehmen — "
                                "er bleibt stehen, wenn der Rest wechselt."))
            # Bewusst kein Lambda mit `self` (CLAUDE.md, Referenzzyklus): der Wert
            # haengt am Knopf, die gebundene Methode holt ihn ueber sender().
            knopf.clicked.connect(self._segment_uebernehmen)
            self._segment_lay.addWidget(knopf)
        self._segment_lay.addStretch(1)
        self._segment_leiste.setVisible(bool(segmente))

    def _titel_uebernehmen(self) -> None:
        titel = getattr(self, "_titel_angebot", "")
        if not titel:
            return
        self._regel_titel.setText(titel)
        self._regel_titel.setFocus()

    def _segment_uebernehmen(self) -> None:
        knopf = self.sender()
        segment = str(knopf.property("segment") or "") if knopf is not None else ""
        if segment:
            self._regel_titel.setText(segment)
            self._regel_titel.setFocus()

    # -- Daten ---------------------------------------------------------------------

    def _items(self) -> list:
        return [i for i in (self.settings.profiles.items or []) if isinstance(i, dict)]

    def _aktuelle_app(self) -> str:
        item = self._apps.currentItem()
        return str(item.data(Qt.UserRole)) if item is not None else ""

    def refresh(self) -> None:
        """Die Anwendungsliste neu erheben — in der Reihenfolge, die zaehlt.

        Bis 5.10.4 standen zuerst ALLE sichtbaren Fensterprozesse in
        EnumWindows-Reihenfolge, danach erst die Verlaufs-Apps (Befund G-B8): Die
        Seite sah beim Oeffnen aus wie ein Taskmanager, die meistgenutzte
        Anwendung stand irgendwo dazwischen und trug nur „laeuft", und der
        wertvollste Hinweis („noch nie gesehen" — der Tippfehler-Melder) stand ganz
        unten. Jetzt: erst die zugewiesenen Prozesse, die es gar nicht zu geben
        scheint, dann die Apps nach diktierten Woertern, dann der Rest.
        """
        from ...profiles import parse_app_rule
        from ..windowsfocus import list_visible_window_processes

        vorher = self._aktuelle_app()
        self._loading = True
        self._apps.clear()
        self._segment_cache = {}      # gelernte Segmente neu holen (V-11)
        gesehen: set = set()
        self._erhoben: list = []      # [(app, zusatz, text, hinweis)] — Anzeigequelle
        try:
            laufend = list_visible_window_processes()
        except Exception:
            log.debug("Fensterliste nicht abrufbar.", exc_info=True)
            laufend = []
        laeuft = {a.lower() for a in laufend}
        try:
            haeufig = self.store.stats().app_usage or []   # bereits nach Woertern sortiert
        except Exception:
            haeufig = []
        woerter = {str(a).lower(): w for a, w, _share in haeufig}

        # 1. Zugewiesen, aber weder laufend noch je im Verlauf: ein vertippter oder
        #    umbenannter Prozessname faellt sonst NIE auf, weil das Profil stumm nie
        #    greift. Deshalb nach ganz oben und farblich als Hinweis.
        stale = self._stale_apps()
        for profil in self._items():
            for eintrag in profil.get("apps", []):
                prozess = parse_app_rule(eintrag)[0]
                schluessel = prozess.lower()
                if not prozess or schluessel in gesehen:
                    continue
                if schluessel in laeuft or schluessel in woerter:
                    continue
                gesehen.add(schluessel)
                tage = stale.get(schluessel)
                if tage is None:
                    zusatz = tr("zugewiesen")
                elif tage:
                    zusatz = tr("seit {n} Tagen nicht gesehen", n=tage)
                else:
                    zusatz = tr("noch nie gesehen")
                self._eintrag(prozess, [zusatz], hinweis=True)

        # 2. Apps mit Verlauf, die meistbenutzte zuerst. „laeuft" ist hier ein
        #    ZUSATZ und kein eigener Eintrag mehr — vorher verlor claude.exe seine
        #    Wortzahl, nur weil es gerade lief.
        self._vorgabe_app = ""
        for app, words, _share in haeufig:
            if app.lower() in gesehen:
                continue
            gesehen.add(app.lower())
            zusaetze = ([tr("läuft")] if app.lower() in laeuft else []) + \
                       [tr("{n} Wörter diktiert", n=words)]
            self._eintrag(app, zusaetze)
            if not self._vorgabe_app:
                self._vorgabe_app = app

        # 3. Laufende Programme ohne Verlauf — der Taskmanager-Teil, jetzt zuletzt.
        for app in laufend:
            if app.lower() in gesehen:
                continue
            gesehen.add(app.lower())
            self._eintrag(app, [tr("läuft")])
        self._loading = False
        self._zeige_apps(vorher)
        # Nach der Liste, weil die Karte dieselben Zuordnungen liest: Ein gerade
        # zugewiesenes Programm darf oben nicht weiter gefragt werden.
        self._zeige_vorschlaege()

    def _stale_apps(self) -> dict:
        """{prozess_klein: tage_seit_letztem_diktat} fuer Prozesse, die weder gerade
        laufen noch in den letzten 30 Tagen als Diktat-Ziel auftauchten.

        None-Wert gibt es nicht — 0 bedeutet „noch nie gesehen"."""
        try:
            from ..windowsfocus import list_visible_window_processes

            running = {a.lower() for a in list_visible_window_processes()}
        except Exception:
            running = set()
        try:
            seen = self.store.last_seen_apps()
        except Exception:
            seen = {}
        import time as _time

        now = _time.time()
        stale = {}
        for profile in self.settings.profiles.items or []:
            if not isinstance(profile, dict):
                continue
            for entry in profile.get("apps", []):
                from ...profiles import parse_app_rule

                process = parse_app_rule(entry)[0].lower()
                if not process or process in running or process in stale:
                    continue
                ts = seen.get(process)
                if ts is None:
                    stale[process] = 0
                    continue
                days = int((now - ts) // 86400)
                if days >= _STALE_APP_DAYS:
                    stale[process] = days
        return stale

    def _eintrag(self, app: str, zusaetze: list, hinweis: bool = False) -> None:
        """Eine Zeile merken. `zusaetze` werden zusammengefasst statt zu verdraengen
        („claude.exe · läuft · 17580 Wörter diktiert") — vorher legte der erste
        Treffer den Zusatz fest und die Wortzahl fiel weg (Befund G-B8)."""
        from ...profiles import parse_app_rule

        # Nur die ALLGEMEINE Regel (ohne Titel-Bedingung) anzeigen — sonst stuende
        # links ein Profil, das nur in einem einzigen Fenster gilt, und der Pfeil
        # loege ueber den Normalfall. Titel-Ausnahmen bekommen ein eigenes Zeichen.
        profil, ausnahmen = "", 0
        for p in self._items():
            for eintrag in p.get("apps", []):
                prozess, titel = parse_app_rule(eintrag)
                if prozess.lower() != app.lower():
                    continue
                if titel:
                    ausnahmen += 1
                elif not profil:
                    profil = str(p.get("name", ""))
        zusatz = "   ·  ".join(zusaetze)
        text = f"{app}   ·  {zusatz}"
        if profil:
            text += f"   →  {profilname(profil)}"
        if ausnahmen:
            text += "   " + tr("(+{n} nach Titel)", n=ausnahmen)
        self._erhoben.append((app, zusatz, text, hinweis))

    def _refresh_detail(self) -> None:
        from ...profiles import parse_app_rule

        app = self._aktuelle_app()
        self._loading = True
        self._regeln.clear()
        self._profil_combo.clear()
        self._regel_profil.clear()
        self._profil_combo.addItem(tr(self.KEIN_PROFIL), "")
        # Bei den TITEL-Ausnahmen steht das Standardprofil bewusst zur Wahl und
        # bewusst vorn (Befund G-B8): „in diesem einen Fenster gilt wieder das
        # Normale" liess sich sonst gar nicht ausdruecken, und die Vorgabe war das
        # erste Nicht-Standard-Profil — wer einen Titel tippte und auf
        # „Hinzufügen" drueckte, legte ungewollt eine „Geschäftlich"-Regel an.
        for p in self._items():
            if p.get("default"):
                name = str(p.get("name", ""))
                self._regel_profil.addItem(profilname(name), name)
        for p in self._items():
            if not p.get("default"):
                name = str(p.get("name", ""))
                self._profil_combo.addItem(profilname(name), name)
                self._regel_profil.addItem(profilname(name), name)
        self._app_titel.setText(app or tr("Keine Anwendung gewählt"))
        self._app_titel2.setText(app or "—")
        self._profil_combo.setEnabled(bool(app))
        for w in (self._regel_titel, self._regel_profil):
            w.setEnabled(bool(app) and self._regel_profil.count() > 0)
        self._fuelle_schnellwechsel(app)
        # Das Titel-Angebot gilt je Anwendung — mit der Auswahl wechselt es mit.
        self._titel_angebot_aktualisieren()
        if not app:
            self._loading = False
            return

        gewaehlt = ""
        for p in self._items():
            for eintrag in p.get("apps", []):
                prozess, titel = parse_app_rule(eintrag)
                if prozess.lower() != app.lower():
                    continue
                if titel:
                    daten = (str(p.get("name", "")), eintrag)
                    zeile = QListWidgetItem()
                    zeile.setData(Qt.UserRole, daten)
                    widget = RegelZeile(
                        tr("Titel enthält „{titel}“   →  {profil}", titel=titel,
                           profil=profilname(daten[0])),
                        titel, partial(self._regel_entfernen_daten, daten))
                    # Nur die Höhe vorgeben: Eine Breite aus dem Hint machte die Zeile
                    # so schmal wie ihr Text, das × wanderte von Zeile zu Zeile.
                    zeile.setSizeHint(QSize(0, widget.sizeHint().height()))
                    self._regeln.addItem(zeile)
                    self._regeln.setItemWidget(zeile, widget)
                else:
                    gewaehlt = str(p.get("name", ""))
        index = self._profil_combo.findData(gewaehlt)
        self._profil_combo.setCurrentIndex(max(0, index))
        # Vorgabe der Titel-Ausnahme: das Profil, das in dieser App ohnehin gilt.
        # Eine Ausnahme praezisiert meistens die bestehende Zuordnung; ohne
        # Zuordnung bleibt das Standardprofil vorn.
        self._regel_profil.setCurrentIndex(max(0, self._regel_profil.findData(gewaehlt)))
        self._loading = False

    # -- Aenderungen ----------------------------------------------------------------

    def _on_profil_gewaehlt(self, _index: int) -> None:
        if self._loading:
            return
        app = self._aktuelle_app()
        if not app:
            return
        self._setze_app_profil(app, str(self._profil_combo.currentData() or ""))

    def _setze_app_profil(self, app: str, ziel: str) -> None:
        """Die Regel OHNE Titel-Bedingung fuer diese Anwendung setzen.

        Eine Stelle fuer beide Wege — die Auswahlliste in der Mitte und die
        Vorschlagskarte oben schreiben denselben Eintrag. Zwei Kopien waeren zwei
        Gelegenheiten, die Zuordnung unterschiedlich zu verstehen.
        """
        from ...profiles import parse_app_rule

        self._regel_rueckgaengig_verwerfen()
        # Erst ueberall entfernen (nur die Regel OHNE Titel), dann neu setzen: Eine
        # App gehoert nie zu zwei Profilen, sonst entscheidet die Listenreihenfolge
        # und niemand kann nachvollziehen, warum welches gewinnt.
        for p in self._items():
            p["apps"] = [e for e in p.get("apps", [])
                         if not (parse_app_rule(e)[0].lower() == app.lower()
                                 and not parse_app_rule(e)[1])]
        if ziel:
            for p in self._items():
                if str(p.get("name", "")) == ziel:
                    p.setdefault("apps", []).append(app)
                    break
        self._speichern()
        self._on_changed("profiles")
        log.info("App %s → Profil %s", app, ziel or "(keins)")
        self.refresh()

    # -- Schnellwechsel je App ------------------------------------------------------

    def _app_quick(self) -> dict:
        vorhanden = getattr(self.settings.profiles, "app_quick", None)
        if not isinstance(vorhanden, dict):
            vorhanden = {}
            self.settings.profiles.app_quick = vorhanden
        return vorhanden

    def _fuelle_schnellwechsel(self, app: str) -> None:
        """Ankreuzliste der global freigegebenen Profile, Haken je App.

        Angeboten werden nur Profile, die global im Schnellwechsel stehen — was
        dort ausgeblendet ist, kann eine App nicht zurueckholen. Sonst gaebe es
        zwei Schalter fuer dieselbe Frage, und der eine wuerde den anderen
        stillschweigend uebersteuern.
        """
        from ...profiles import quickswitch_profiles

        self._schnell.clear()
        namen = quickswitch_profiles(self._items())
        erlaubt = {str(n).lower()
                   for n in (self._app_quick().get((app or "").lower()) or [])}
        for name in namen:
            item = QListWidgetItem(profilname(name))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            # Ohne Eintrag ist ALLES erlaubt — dann alle Haken setzen, sonst saehe
            # eine unkonfigurierte App aus, als waere der Schnellwechsel dort leer.
            item.setCheckState(Qt.Checked if not erlaubt or name.lower() in erlaubt
                               else Qt.Unchecked)
            item.setData(Qt.UserRole, name)
            self._schnell.addItem(item)
        self._schnell.setEnabled(bool(app) and bool(namen))

    def _schnell_geaendert(self, _item) -> None:
        if self._loading:
            return
        app = self._aktuelle_app()
        if not app:
            return
        self._regel_rueckgaengig_verwerfen()
        angehakt = [str(self._schnell.item(i).data(Qt.UserRole))
                    for i in range(self._schnell.count())
                    if self._schnell.item(i).checkState() == Qt.Checked]
        speicher = self._app_quick()
        schluessel = app.lower()
        # Alle angehakt = kein Sonderfall → Eintrag entfernen statt die Vollmenge
        # zu speichern. Sonst friert die App auf dem heutigen Profilstand ein: ein
        # spaeter angelegtes Profil taucht dort nie auf, ohne dass man ahnt, warum.
        if len(angehakt) == self._schnell.count():
            speicher.pop(schluessel, None)
        else:
            # Leere Auswahl NICHT speichern — sie hiesse „hier gar kein Profil"
            # und liesse sich per Hotkey nicht mehr verlassen.
            speicher[schluessel] = angehakt or None
            if not angehakt:
                speicher.pop(schluessel, None)
        self._speichern()
        self._on_changed("profiles")
        log.info("Schnellwechsel fuer %s: %s", app,
                 ", ".join(angehakt) if angehakt else "(alle)")

    def _zeige_apps(self, auswahl: str = "") -> None:
        """Gemerkte Eintraege anzeigen, gefiltert nach dem Suchfeld.

        Getrennt von `refresh()`, weil dort die teuren Quellen stecken (Fensterliste
        per EnumWindows, Verlaufs-Statistik). Beides bei jedem Tastendruck im
        Suchfeld abzufragen waere spuerbar traege.
        """
        from PySide6.QtGui import QColor

        suche = self._app_suche.text()
        self._loading = True
        self._apps.clear()
        for app, _zusatz, text, hinweis in getattr(self, "_erhoben", []):
            # Gesucht wird ueber die GANZE Zeile, nicht nur den Prozessnamen — so
            # findet „stichpunkte" auch die Apps, die auf dieses Profil zeigen.
            if not _passt(text, suche):
                continue
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, app)
            if hinweis:
                # Zugewiesen, aber nie gesehen — das ist ein Hinweis und keine
                # gewoehnliche Zeile. Vorher stand er als schlichter Text ganz unten.
                item.setForeground(QColor(AMBER))
            self._apps.addItem(item)
        self._loading = False
        if self._apps.count():
            treffer = [i for i in range(self._apps.count())
                       if str(self._apps.item(i).data(Qt.UserRole)) == auswahl]
            if not treffer:
                # Ohne gemerkte Auswahl die MEISTGENUTZTE App vorwaehlen (Befund
                # G-B8): Zeile 0 war frueher irgendein Systemprozess, und die Seite
                # fragte beim ersten Oeffnen, welches Profil fuer das
                # NVIDIA-Overlay gelten soll.
                vorgabe = getattr(self, "_vorgabe_app", "")
                treffer = [i for i in range(self._apps.count())
                           if str(self._apps.item(i).data(Qt.UserRole)) == vorgabe]
            self._apps.setCurrentRow(treffer[0] if treffer else 0)
        self._refresh_detail()

    def _filter_apps(self) -> None:
        self._zeige_apps(self._aktuelle_app())

    def _regel_hinzufuegen(self) -> None:
        app = self._aktuelle_app()
        titel = self._regel_titel.text().strip()
        ziel = str(self._regel_profil.currentData() or "")
        if not app or not titel or not ziel:
            return
        from ...profiles import format_app_rule, parse_app_rule

        self._regel_rueckgaengig_verwerfen()
        # Dieselbe Titel-Bedingung nie zweimal: sonst haengt dieselbe App an zwei
        # Profilen und die Reihenfolge in der Liste entscheidet.
        for p in self._items():
            p["apps"] = [e for e in p.get("apps", [])
                         if not (parse_app_rule(e)[0].lower() == app.lower()
                                 and parse_app_rule(e)[1].lower() == titel.lower())]
        for p in self._items():
            if str(p.get("name", "")) == ziel:
                p.setdefault("apps", []).append(format_app_rule(app, titel))
                break
        self._speichern()
        self._on_changed("profiles")
        log.info("App %s (Titel %s) → Profil %s", app, inhalt(titel), ziel)
        self._regel_titel.clear()
        self.refresh()

    def _regel_entfernen_daten(self, daten: tuple) -> None:
        from ...profiles import parse_app_rule

        name, eintrag = daten
        stelle = entferne(self._items(), name, eintrag)
        if stelle is None:
            return
        self._regel_weg = (name, eintrag, stelle)
        self._regel_rueckgaengig.zeige(tr(
            "Ausnahme „{titel}“ entfernt.", titel=parse_app_rule(eintrag)[1]))
        self._speichern()
        self._on_changed("profiles")
        self.refresh()

    def _regel_zurueck(self) -> None:
        if self._regel_weg is None:
            return
        name, eintrag, stelle = self._regel_weg
        self._regel_rueckgaengig_verwerfen()
        if lege_zurueck(self._items(), name, eintrag, stelle):
            self._speichern()
            self._on_changed("profiles")
            self.refresh()

    def _regel_rueckgaengig_verwerfen(self) -> None:
        self._regel_weg = None
        self._regel_rueckgaengig.verwerfen()

    def _speichern(self) -> bool:
        return speichere_und_melde(self.settings, self._speicherfehler)
