"""Profile: Ausgabeformat, Stil, Sprache und Zuordnung je Profil.

Die breiteste Seite der App — drei Spalten, in denen fast jede Einstellung eines
Profils erreichbar ist. Den System-Prompt dahinter zeigt und aendert der
`PromptDialog`.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout, QWidget,
)

from ...history import HistoryStore
from ...i18n import N_, tr
from ...profiles import anzeigename as profilname
from ...profiles import (
    APP_STANDARD, PROFILE_FORMATS, PROFILE_SPRACHEN, PROFIL_FARBEN,
    ensure_default_profile, profile_color, profile_command_mode,
    profile_in_quickswitch, profile_mode, profile_sprache, profile_zielsprache,
    profile_zielsprachen,
)
from ...usersettings import UserSettings
from ..chevron import apply_chevrons
from ..dialogs import PromptDialog
from ..theme import (
    ACCENT, BORDER_CONTROL, CARD, FS_KLEIN, FS_LESE, FS_TEXT, FS_UNTERTITEL, MODUS_FARBEN,
    MUTED, NAV_ACTIVE_BG, PAGE_MARGINS, PAGE_SPACING, RADIUS_KLEIN, RADIUS_MITTEL, ROW_HOVER,
    SIDEBAR, TEXT, TRACK, page_title_qss, rund, style_button,
)
from ..settings.fusszeile import Fusszeile, speichere_und_melde
from ..widgets import HelpBadge, RueckgaengigLeiste, _card, _no_hscroll, _passt, _suchfeld

log = logging.getLogger(__name__)

# Design-System: Zeilen 7/10-Padding, Radius 8; Hover eine Flaechenstufe heller.
_LIST_QSS = (
    f"QListWidget {{ background: transparent; border: none; outline: none;"
    f"  color: {TEXT}; font-size: {FS_LESE}pt; }}"
    f"QListWidget::item {{ padding: 7px 10px; border-radius: {RADIUS_MITTEL}px; }}"
    f"QListWidget::item:hover {{ background: {ROW_HOVER}; }}"
    f"QListWidget::item:selected {{ background: {NAV_ACTIVE_BG}; color: {ACCENT}; }}"
)
# Checkbox im Design-System: 15px, Radius 4, BORDER_CONTROL-Rahmen (3:1) → Akzent-Fuellung mit
# dunklem Haken (generiertes Icon, QSS kann keinen Haken zeichnen).
_CB_QSS = (
    f"QCheckBox {{ color: {TEXT}; font-size: {FS_LESE}pt; spacing: 8px; }}"
    f"QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: {RADIUS_KLEIN}px;"
    f"  border: 1.5px solid {BORDER_CONTROL}; background: transparent; }}"
    f"QCheckBox::indicator:hover {{ border-color: {TEXT}; }}"
    f"QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};"
    f"  image: url(__CHEV_CHECK__); }}"
    f"QCheckBox:disabled {{ color: {MUTED}; }}"
)
# Combobox im dunklen Karten-Kontext: geschlossenes Feld UND aufgeklappte Liste in
# Brand-Farben, damit das Dropdown nicht im Windows-Hell-Stil aufpoppt.
_COMBO_QSS = (
    f"QComboBox {{ background: {CARD}; color: {TEXT};"
    f"  border: 1px solid {BORDER_CONTROL};"
    f"  border-radius: {RADIUS_MITTEL}px; padding: 5px 10px; font-size: {FS_LESE}pt; }}"
    f"QComboBox:hover {{ background: {ROW_HOVER}; }}"
    f"QComboBox::drop-down {{ border: none; width: 22px; }}"
    f"QComboBox::down-arrow {{ width: 11px; height: 11px; margin-right: 6px;"
    f"  image: url(__CHEV_DOWN__); }}"
    f"QComboBox QAbstractItemView {{ background: {SIDEBAR}; color: {TEXT};"
    f"  border: 1px solid {TRACK}; outline: none; padding: 4px;"
    f"  selection-background-color: {NAV_ACTIVE_BG}; selection-color: {ACCENT}; }}"
    f"QComboBox QAbstractItemView::item {{ min-height: 24px; padding: 4px 8px;"
    f"  border-radius: {RADIUS_KLEIN}px; }}"
)


def _abschnitt(text: str, tip: str) -> QWidget:
    """Kleine Abschnitts-Ueberschrift + „?"-Badge.

    Ersetzt die frueheren dauerhaft sichtbaren Erklaertexte — konsistent mit den
    Einstellungen, wo die Erklaerung ebenfalls im Hover steckt."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 4, 0, 0)
    lay.setSpacing(6)
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt; font-weight: 600;")
    lay.addWidget(lab)
    lay.addWidget(HelpBadge(tip))
    lay.addStretch(1)
    return w


class ProfilesPage(QWidget):
    """App-Profile: pro Ziel-App automatisch Eingriffsgrad + Stil-Tags fahren.

    Drei Spalten: laufende/haeufige Apps (links) → Doppelklick weist sie dem
    gewaehlten Profil (Mitte) zu; rechts das Detail mit Eingriffsgrad, Stil-Tags
    und zugewiesenen Apps (Doppelklick entfernt). Das Standardprofil ("Alle")
    ist der Fallback fuer alle nicht zugewiesenen Apps. Der grosse Toggle rechts
    neben der Ueberschrift schaltet Profile global — aus = alles ausgegraut.
    """

    # „Jetzt aktiv" von Hand gewaehlt. Die Seite schreibt `profiles.active` NICHT
    # allein: Zum Profilwechsel gehoeren Ring und Kapsel an der Pille, und eine
    # Seite fasst das Overlay nicht an. Dieses Signal ist dieselbe Nahtstelle, die
    # auch die Auswahlliste am Profil-Hotkey nimmt (`_set_profile`).
    profil_aktiv_gewaehlt = Signal(str)

    _INTERVENTION_LABELS = [("", N_("Wie Einstellungen (KI & Text)")),
                            ("minimal", N_("Minimal (kein LLM-Eingriff)")),
                            ("standard", N_("Standard")),
                            ("strong", N_("Strong (starke Glättung)"))]

    def __init__(self, settings: UserSettings, store: HistoryStore, on_changed=None):
        super().__init__()
        self.settings = settings
        self.store = store
        self._on_changed = on_changed or (lambda section: None)
        self._loading = False
        ensure_default_profile(self.settings.profiles.items)
        # Scheitert das Speichern, sagt es die Seite (bis 6.6.3 nur das Log).
        self._speicherfehler = Fusszeile(self._save, mit_hinweis=False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*PAGE_MARGINS)
        outer.setSpacing(PAGE_SPACING)
        self._baue_kopf(outer)

        # Alles unterhalb des Kopfes lebt in einem Container, der bei global-aus
        # komplett deaktiviert (ausgegraut, nicht klickbar) wird.
        self._body = QWidget()
        body = QHBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        outer.addWidget(self._body, 1)
        body.addWidget(self._baue_profil_spalte(), 1)
        body.addWidget(self._baue_detail_spalte(), 1)

        self._apply_body_enabled(settings.profiles.enabled)
        outer.addWidget(self._speicherfehler)
        self._benenne_felder()

    # -- Aufbau der Seite -------------------------------------------------------------
    #
    # Je Abschnitt eine Methode. Vorher war das EIN Konstruktor mit 276 Zeilen — die
    # letzte Altlast aus der Aufteilung des Hauptfensters. Die Trennung ist die
    # gleiche wie auf dem Bildschirm: Kopfzeile, linke Spalte, rechte Spalte.

    def _baue_kopf(self, outer) -> None:
        """Titelzeile mit dem grossen globalen Schalter, darunter die Einordnung."""
        head = QHBoxLayout()
        title = QLabel(tr("Profile"))
        title.setStyleSheet(page_title_qss())
        head.addWidget(title)
        head.addStretch(1)
        # Grosser globaler Schalter, rechtsbuendig in der Titelzeile. Bis 6.6.2 ein
        # Kaestchen ohne Text, erklaert nur im Tooltip — fuer Screenreader und fuer
        # jeden, der nicht darueberfaehrt, war unklar, was es schaltet.
        self._global_cb = QCheckBox(tr("Profile verwenden"))
        self._global_cb.setChecked(self.settings.profiles.enabled)
        self._global_cb.setCursor(Qt.PointingHandCursor)
        self._global_cb.setStyleSheet(apply_chevrons(
            f"QCheckBox {{ color: {TEXT}; font-size: {FS_LESE}pt; spacing: 8px; }}"
            f"QCheckBox::indicator {{ width: 22px; height: 22px; border-radius: {RADIUS_KLEIN}px;"
            f"  border: 1.5px solid {BORDER_CONTROL}; background: transparent; }}"
            f"QCheckBox::indicator:hover {{ border-color: {TEXT}; }}"
            f"QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};"
            f"  image: url(__CHEV_CHECK__); }}"
        ))
        self._global_cb.toggled.connect(self._on_global_toggled)
        head.addWidget(self._global_cb)
        outer.addLayout(head)
        hint = QLabel(tr("Ein Profil bestimmt, was aus dem Diktat wird. Welche App "
                         "welches Profil bekommt, steht auf der Seite „Apps“ — hier "
                         "gilt „Alle“ als Standard."))
        hint.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        hint.setWordWrap(True)
        outer.addWidget(hint)
        self._baue_jetzt_aktiv(outer)
        outer.addSpacing(6)

    def _baue_jetzt_aktiv(self, outer) -> None:
        """„Jetzt aktiv": das Profil VOR dem Diktat waehlen (Befund E-4/G-B5).

        Bis 5.10.4 ging das nur ueber den Punkt an der Pille — und der nimmt
        Klicks nur waehrend einer laufenden Aufnahme an — oder ueber den
        Profil-Hotkey, der von Haus aus unbelegt ist. Sein eigener Tooltip
        verwies dabei auf „die Profilseite", die es gar nicht konnte. Jetzt kann
        sie es.
        """
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        beschriftung = QLabel(tr("Jetzt aktiv"))
        beschriftung.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        zeile.addWidget(beschriftung)
        self._aktiv_combo = QComboBox()
        self._aktiv_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        self._aktiv_combo.setMinimumWidth(220)
        self._aktiv_combo.setToolTip(tr(
            "Gilt fuer alle folgenden Diktate, bis du es aenderst — auch nach "
            "einem Neustart. „App-Standard“ heißt: es gilt, was auf der Seite "
            "„Apps“ für die jeweilige Anwendung hinterlegt ist."
        ))
        self._aktiv_combo.currentIndexChanged.connect(self._on_aktiv_gewaehlt)
        zeile.addWidget(self._aktiv_combo)
        zeile.addWidget(HelpBadge(tr(
            "Dasselbe, was die Profiltaste und der Punkt an der Pille tun — nur "
            "ohne laufende Aufnahme. Das Standardprofil steht bewusst nicht zur "
            "Wahl: Von Hand gewählt legte es die App-Zuordnung still, dafür gibt "
            "es „App-Standard“.")))
        zeile.addStretch(1)
        outer.addLayout(zeile)
        self._fuelle_aktiv_combo()

    def _fuelle_aktiv_combo(self) -> None:
        """Auswahlliste „Jetzt aktiv" mit dem gespeicherten Stand fuellen.

        Ohne das Standardprofil (Befund G-B1) — es von Hand zu waehlen sah aus wie
        „App-Standard", legte aber die App-Zuordnung still."""
        vorher = self._loading
        self._loading = True
        self._aktiv_combo.clear()
        self._aktiv_combo.addItem(profilname(APP_STANDARD), "")
        for profile in self._items():
            if isinstance(profile, dict) and not profile.get("default"):
                name = str(profile.get("name", ""))
                if name:
                    self._aktiv_combo.addItem(profilname(name), name)
        aktiv = str(getattr(self.settings.profiles, "active", "") or "")
        index = self._aktiv_combo.findData(aktiv)
        self._aktiv_combo.setCurrentIndex(max(0, index))
        self._loading = vorher

    def _on_aktiv_gewaehlt(self, _index: int) -> None:
        if self._loading:
            return
        name = str(self._aktiv_combo.currentData() or "")
        # Bewusst BEIDES: selbst schreiben (die Seite darf nicht davon abhaengen,
        # dass jemand am Signal haengt — sonst zeigte sie eine Wahl, die nirgends
        # ankommt) und melden, damit Ring und Kapsel an der Pille nachziehen.
        self.settings.profiles.active = name
        self._save()
        self._on_changed("profiles")
        self.profil_aktiv_gewaehlt.emit(name)
        log.info("Profil ueber die Profilseite gewaehlt: %s", name or APP_STANDARD)

    def _baue_profil_spalte(self) -> QWidget:
        """Links: Profil-Liste (Klick = Auswahl) mit Suche und Hinzufuegen/Loeschen.

        Die frueher hier stehende App-Spalte ist mit v4.7.0 auf die eigene Seite
        „Apps" gewandert: Ein Profil beantwortet „was wird aus dem Diktat", die
        Frage „wo gilt das" gehoert zur App, nicht zum Profil."""
        frame, box = _card(tr("Profile"))
        self._profil_suche = _suchfeld(tr("Profil suchen …"))
        self._profil_suche.textChanged.connect(
            lambda _t: self._refresh_profiles(keep_row=True))
        box.addWidget(self._profil_suche)
        self._profiles_list = QListWidget()
        self._profiles_list.setStyleSheet(_LIST_QSS)
        _no_hscroll(self._profiles_list)
        self._profiles_list.currentRowChanged.connect(lambda _r: self._refresh_detail())
        box.addWidget(self._profiles_list, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        add_btn = style_button(QPushButton(tr("Hinzufügen")))
        add_btn.clicked.connect(self._add_profile)
        del_btn = style_button(QPushButton(tr("Löschen")), "ghost")
        del_btn.clicked.connect(self._delete_profile)
        row.addWidget(add_btn, 1)
        row.addWidget(del_btn)
        box.addLayout(row)
        # Loeschen ohne Rueckfrage, aber umkehrbar (Premium-UX RF-4). Bis 6.6.2 war
        # ein Profil samt App-Zuordnungen mit einem Klick endgueltig weg.
        self._geloescht: tuple[int, dict] | None = None
        self._rueckgaengig = RueckgaengigLeiste(self._loeschen_zurueck)
        box.addWidget(self._rueckgaengig)
        kuerzel = QShortcut(QKeySequence.Undo, self)
        kuerzel.setContext(Qt.WidgetWithChildrenShortcut)
        kuerzel.activated.connect(self._loeschen_zurueck)
        # Sichern und Zurueckholen (Vorschlag G-6, Befund G-B10): Profile leben
        # sonst nur in der settings.json — und die einzige App-Konfiguration, die
        # je angelegt wurde, ist daraus zweimal verschwunden.
        sicher_row = QHBoxLayout()
        sicher_row.setSpacing(8)
        export_btn = style_button(QPushButton(tr("Profile exportieren …")), "ghost")
        export_btn.setToolTip(tr(
            "Schreibt Profile und Schnellwechsel in eine JSON-Datei. Bewusst nur "
            "das — Mikrofon und alle anderen Einstellungen "
            "bleiben draußen, damit man die Datei weitergeben kann."))
        export_btn.clicked.connect(self._profile_exportieren)
        import_btn = style_button(QPushButton(tr("Profile importieren …")), "ghost")
        import_btn.setToolTip(tr(
            "Liest so eine Datei wieder ein. Additiv: Unbekannte Profile kommen "
            "dazu, gleichnamige nur nach Rückfrage — gelöscht wird nie etwas."))
        import_btn.clicked.connect(self._profile_importieren)
        sicher_row.addWidget(export_btn, 1)
        sicher_row.addWidget(import_btn, 1)
        box.addLayout(sicher_row)
        return frame

    # -- Sichern und Zurueckholen (V-10/G-6) -------------------------------------

    def _profile_exportieren(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        from ...profilexport import export_daten, schreibe

        pfad, _filter = QFileDialog.getSaveFileName(
            self, tr("Profile exportieren"), "fleech-profile.json",
            tr("Fleech-Profile (*.json)"))
        if not pfad:
            return
        try:
            schreibe(pfad, export_daten(self.settings))
        except Exception as fehler:
            log.exception("Profil-Export fehlgeschlagen: %s", pfad)
            QMessageBox.warning(self, tr("Export fehlgeschlagen"), str(fehler))
            return
        log.info("Profile exportiert nach %s", pfad)
        QMessageBox.information(
            self, tr("Profile exportiert"),
            tr("{n} Profile stehen jetzt in\n{pfad}",
               n=len(self.settings.profiles.items), pfad=pfad))

    def _profile_importieren(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        from ...profilexport import importiere, lies, namenskonflikte

        pfad, _filter = QFileDialog.getOpenFileName(
            self, tr("Profile importieren"), "", tr("Fleech-Profile (*.json)"))
        if not pfad:
            return
        try:
            daten = lies(pfad)
        except ValueError as fehler:
            QMessageBox.warning(self, tr("Import nicht möglich"), str(fehler))
            return
        # Rueckfrage NUR bei echtem Konflikt: Wer nichts ueberschreibt, soll auch
        # nicht gefragt werden — sonst klickt man die Frage irgendwann blind weg.
        konflikte = namenskonflikte(self.settings, daten)
        ersetzen = False
        if konflikte:
            antwort = QMessageBox.question(
                self, tr("Gleichnamige Profile ersetzen?"),
                tr("Diese Profile gibt es hier schon:\n\n{liste}\n\n"
                   "Ja = mit der Datei überschreiben.\n"
                   "Nein = so lassen, nur die unbekannten ergänzen.",
                   liste="\n".join(f"·  {profilname(n)}" for n in konflikte)))
            ersetzen = antwort == QMessageBox.Yes
        self._rueckgaengig_verwerfen()
        bericht = importiere(self.settings, daten, ersetzen)
        self._save()
        self._on_changed("profiles")
        self.refresh()
        QMessageBox.information(self, tr("Profile importiert"), bericht.satz())

    def _baue_detail_spalte(self) -> QWidget:
        """Rechts: alles zum gewaehlten Profil — Name, Ausgabeformat, Farbe,
        Schnellwechsel, darunter der ausklappbare erweiterte Block."""
        frame, box = _card(tr("Details"))
        self._baue_detail_kopf(box)
        self._baue_format_und_farbe(box)

        self._quick_cb = QCheckBox(tr("Im Schnellwechsel zeigen"))
        self._quick_cb.setCursor(Qt.PointingHandCursor)
        self._quick_cb.setStyleSheet(apply_chevrons(_CB_QSS))
        self._quick_cb.setToolTip(tr(
            "Punkt in der Pille, Profiltaste und Auswahlliste gehen nur durch "
            "diese Profile. Wer viele pflegt, aber im Alltag zwischen zweien "
            "wechselt, blendet den Rest hier aus. Das Standardprofil läuft nie "
            "mit — dafür gibt es die Station „App-Standard“ am Ende des Zyklus, "
            "die zusätzlich die App-Zuordnung zulässt."
        ))
        self._quick_cb.toggled.connect(self._on_quick_toggled)
        box.addWidget(self._quick_cb)

        self._baue_erweitert(frame, box)
        return frame

    def _baue_detail_kopf(self, box) -> None:
        """Der Titel ist ein Eingabefeld: Klick hinein → Profil umbenennen.

        Sieht wie eine Ueberschrift aus, verhaelt sich wie ein Feld (Enter oder
        Fokusverlust uebernimmt)."""
        self._detail_title = QLineEdit("")
        self._detail_title.setFrame(False)
        self._detail_title.setStyleSheet(
            f"QLineEdit {{ color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600;"
            f"  background: transparent; border: none; padding: 0; }}"
            f"QLineEdit:focus {{ border-bottom: 1px solid {ACCENT}; }}"
        )
        self._detail_title.setToolTip(tr("Zum Umbenennen anklicken, Enter übernimmt"))
        self._detail_title.editingFinished.connect(self._on_rename_profile)
        title_row = QWidget()
        trow = QHBoxLayout(title_row)
        trow.setContentsMargins(0, 0, 0, 0)
        trow.setSpacing(6)
        trow.addWidget(self._detail_title, 1)
        trow.addWidget(HelpBadge(tr("Name anklicken und tippen — Enter benennt das Profil um.")))
        box.addWidget(title_row)

    def _baue_format_und_farbe(self, box) -> None:
        """Ausgabeformat samt Prompt-Knopf, darunter die Farbreihe."""
        # Ausgabeformat: die Einstellung, die aus einem Profil mehr macht als eine
        # Glaettungsstufe. Der frueher entfernte „Modus-Slot" ist damit zurueck —
        # diesmal mit einem Zweck, den man beim Diktieren sofort merkt.
        box.addWidget(_abschnitt(
            tr("Ausgabeformat"), tr("Was aus dem Diktat wird. „Diktat“ = bereinigter "
                                    "Text wie gesprochen. „E-Mail“ und „KI-Prompt“ "
                                    "formulieren um: Anrede und Absätze bzw. knappe "
                                    "Stichpunkte für eine KI."),
        ))
        self._profile_format_combo = QComboBox()
        self._profile_format_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        for value, label in PROFILE_FORMATS:
            self._profile_format_combo.addItem(tr(label), value)
        self._profile_format_combo.currentIndexChanged.connect(
            self._on_profile_format_changed
        )
        box.addWidget(self._profile_format_combo)
        # Der Prompt hinter dem Format — sichtbar und aenderbar. Bis 5.1.0 war er
        # eine Blackbox: Man sah, DASS ein Profil anders formuliert, aber nie warum.
        self._prompt_btn = style_button(QPushButton(tr("Prompt ansehen …")), "ghost")
        self._prompt_btn.clicked.connect(self._prompt_bearbeiten)
        box.addWidget(self._prompt_btn)

        # Zielsprache (6.5.0): oben bei den Grundeinstellungen und nicht im
        # erweiterten Block — wer ein Profil fuer Englisch anlegt, sucht genau das.
        box.addWidget(_abschnitt(
            tr("Übersetzen in"), tr("Der fertige Text wird nach der Bereinigung in "
                                    "diese Sprache übersetzt — du diktierst weiter in "
                                    "deiner Sprache. Braucht ein KI-Modell; klappt die "
                                    "Übersetzung nicht, kommt der Text unübersetzt und "
                                    "der Verlauf sagt, warum."),
        ))
        self._zielsprache_combo = QComboBox()
        self._zielsprache_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        for value, label in profile_zielsprachen():
            self._zielsprache_combo.addItem(tr(label), value)
        self._zielsprache_combo.currentIndexChanged.connect(self._on_zielsprache_changed)
        box.addWidget(self._zielsprache_combo)

        # Farbe des Profils — die Wiedererkennung in der Liste UND am Punkt der
        # Pille. Eine Reihe zum Antippen statt eines Aufklappmenues: Es sind acht
        # Werte, und die Farbe selbst IST die Beschriftung.
        box.addWidget(_abschnitt(
            tr("Farbe"), tr("Der Punkt vor dem Namen — und der Ring am linken Knopf "
                            "der Pille, solange dieses Profil aktiv ist. So sieht man "
                            "beim Diktieren, welches Profil gerade greift, ohne "
                            "hinzuklicken."),
        ))
        self._farb_reihe = QWidget()
        farb_lay = QHBoxLayout(self._farb_reihe)
        farb_lay.setContentsMargins(0, 2, 0, 4)
        farb_lay.setSpacing(8)
        self._farb_knoepfe = []
        for wert, bezeichnung in PROFIL_FARBEN:
            knopf = QPushButton()
            knopf.setCheckable(True)
            knopf.setCursor(Qt.PointingHandCursor)
            knopf.setFixedSize(24, 24)
            knopf.setToolTip(tr(bezeichnung))
            knopf.setAccessibleName(tr(bezeichnung))   # sonst ein namenloser Knopf
            knopf.setProperty("farbe", wert)
            knopf.setStyleSheet(self._farb_knopf_qss(wert, False))
            # WICHTIG (CLAUDE.md, Referenzzyklus-Crash): nur den reinen Wert
            # fangen, niemals `self` — ein Lambda mit self als Attribut eines
            # Kind-Widgets baut einen Zyklus, und die Widgets sterben dann per GC
            # in undefinierter Reihenfolge.
            _wert = wert
            knopf.clicked.connect(lambda _=False, w=_wert: self._farbe_gewaehlt(w))
            farb_lay.addWidget(knopf)
            self._farb_knoepfe.append(knopf)
        farb_lay.addStretch(1)
        box.addWidget(self._farb_reihe)

    def _baue_erweitert(self, frame, box) -> None:
        """Alles, was der Normalfall NICHT braucht — Eingriff, Safe-Word, Absenden.

        Der Umschalter unten blendet den Block aus; ein Profil besteht dann aus Name,
        Ausgabeformat und Schnellwechsel. Die App-Zuweisung steckt bewusst NICHT hier,
        sondern auf der Seite „Apps": Profile sind seit den Ausgabeformaten in erster
        Linie eine Wahl beim Sprechen, nicht eine Automatik nach Prozessnamen.
        """
        self._advanced_box = QWidget()
        adv = QVBoxLayout(self._advanced_box)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.setSpacing(box.spacing())
        box.addWidget(self._advanced_box, 1)

        adv.addWidget(_abschnitt(
            tr("Eingriff"), tr("Wie stark die KI das Diktat glättet. „Wie "
                               "Einstellungen“ = globaler Wert aus Einstellungen → "
                               "KI & Text."),
        ))
        self._intervention_combo = QComboBox()
        self._intervention_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        for value, label in self._INTERVENTION_LABELS:
            self._intervention_combo.addItem(tr(label), value)
        self._intervention_combo.currentIndexChanged.connect(self._on_intervention_changed)
        adv.addWidget(self._intervention_combo)

        # Diktiersprache je Profil. Der Wirkungspfad steht seit 5.4.0 vollstaendig
        # (profile_sprache → ProfileOverrides.sprache → desktop._setze_sprache) und
        # ist getestet — nur einstellen konnte man sie nirgends ausser von Hand in
        # der settings.json (Befund G-B6). Genau die Trennung, fuer die Profile da
        # sind: deutscher Prompt im Chat, englischer Kommentar in der IDE.
        adv.addWidget(_abschnitt(
            tr("Sprache"), tr("In welcher Sprache in diesen Apps diktiert wird. „Wie "
                              "Einstellungen“ = globaler Wert aus Einstellungen → "
                              "Allgemein. „Automatisch erkennen“ kostet Genauigkeit "
                              "bei kurzen Diktaten."),
        ))
        self._profile_sprache_combo = QComboBox()
        self._profile_sprache_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        for value, label in PROFILE_SPRACHEN:
            self._profile_sprache_combo.addItem(tr(label), value)
        self._profile_sprache_combo.currentIndexChanged.connect(
            self._on_profile_sprache_changed
        )
        adv.addWidget(self._profile_sprache_combo)

        # Gesprochenes Safe-Word je Profil: im Meeting/Grossraum unpassend und
        # zufaellig ausloesbar. Der »-Knopf in der Pille bleibt immer verfuegbar.
        adv.addWidget(_abschnitt(
            tr("Safe-Word (gesprochen)"), tr("Ob in diesen Apps ein gesprochenes "
                                             "Safe-Word Befehle auslöst. Der »-Knopf "
                                             "in der Pille funktioniert immer."),
        ))
        self._profile_command_combo = QComboBox()
        self._profile_command_combo.setStyleSheet(apply_chevrons(_COMBO_QSS))
        for value, label in (("", tr("Wie Einstellungen (KI & Text)")),
                             ("on", tr("An — gesprochenes Safe-Word erlaubt")),
                             ("off", tr("Aus — nur über den »-Knopf"))):
            self._profile_command_combo.addItem(label, value)
        self._profile_command_combo.currentIndexChanged.connect(
            self._on_profile_command_changed
        )
        adv.addWidget(self._profile_command_combo)

        # Der Stil-Tag-Editor ist mit v3.7.2 entfallen. Die Profilseite beantwortet
        # jetzt genau eine Frage — „in welcher App wie stark eingreifen" — statt
        # nebenbei noch Stilvorgaben und Modus-Slots anzubieten, die in der Praxis
        # leer blieben. Das Feld `tags` bleibt in den Settings erhalten (alte
        # settings.json laden unveraendert) und wirkt weiter, falls jemand es dort
        # von Hand pflegt; die Pipeline nimmt es unveraendert entgegen.

        adv.addWidget(_abschnitt(
            tr("Nachricht absenden"), tr("Nach dem Einfügen zusätzlich Enter drücken "
                                         "— praktisch in KI-Chats, gefährlich in "
                                         "E-Mails."),
        ))
        self._autosend_cb = QCheckBox(tr("Diktat direkt abschicken"))
        self._autosend_cb.setStyleSheet(apply_chevrons(_CB_QSS))
        self._autosend_cb.setCursor(Qt.PointingHandCursor)
        self._autosend_cb.setToolTip(tr(
            "Gilt nur für die diesem Profil zugewiesenen Apps und nur bei einem "
            "normalen Diktat — nach einem Befehl oder einem Rohtext-Rückfall wird "
            "nie automatisch gesendet. Beim Ausgabeformat „E-Mail“ greift der "
            "Haken bewusst nicht: Eine Mail, die sich selbst abschickt, ist der "
            "eine Fall, in dem ein Versehen echte Folgen hat."
        ))
        self._autosend_cb.toggled.connect(self._on_autosend_toggled)
        adv.addWidget(self._autosend_cb)

        # Ohne diesen Dehnungs-Platzhalter verteilt Qt den freien Platz GLEICHMAESSIG
        # zwischen allen Zeilen, sobald der erweiterte Block (mit der App-Liste, die
        # den Raum bisher aufgefangen hat) versteckt ist: Beschriftungen standen dann
        # weit von ihren Bedienelementen entfernt und die Karte sah leer aus.
        # WICHTIG in die AEUSSERE Karte — im erweiterten Container waere der
        # Platzhalter mit versteckt.
        frame.layout().addStretch(1)

        self._advanced_cb = QCheckBox(tr("Erweiterte Einstellungen"))
        self._advanced_cb.setCursor(Qt.PointingHandCursor)
        self._advanced_cb.setStyleSheet(apply_chevrons(_CB_QSS))
        self._advanced_cb.setToolTip(tr(
            "Zeigt Eingriffsgrad, Safe-Word und automatisches Absenden. Ohne "
            "das besteht ein Profil aus Name, Ausgabeformat und Schnellwechsel "
            "— für die meisten genug. Welche App welches Profil bekommt, steht "
            "auf der Seite „Apps“."
        ))
        self._advanced_cb.setChecked(bool(self.settings.interface.profiles_advanced))
        self._advanced_cb.toggled.connect(self._on_advanced_toggled)
        frame.layout().addWidget(self._advanced_cb)
        self._advanced_box.setVisible(self._advanced_cb.isChecked())

        # Der Funktions-Balken (Mathe-Funktion) ist mit v3.7.4 entfallen: Er
        # schaltete dasselbe Feld wie die Formel-Erkennung in den Einstellungen —
        # zwei Schalter fuer einen Wert, an zwei weit auseinanderliegenden Orten.
        # Auf der Profilseite hatte er ohnehin nichts zu suchen: Er galt global,
        # unabhaengig von jedem Profil.


    # -- Datenzugriff -----------------------------------------------------------------

    def _items(self) -> list:
        return self.settings.profiles.items

    def _current_index(self) -> int:
        """Index in `items` — aus dem Item, NICHT aus der Zeilennummer.

        Mit dem Suchfeld sind das zwei verschiedene Dinge: Zeile 0 einer gefilterten
        Liste kann Profil 5 sein. Wer hier die Zeilennummer nimmt, benennt oder
        loescht stillschweigend das falsche Profil.
        """
        item = self._profiles_list.currentItem()
        if item is None:
            return -1
        wert = item.data(Qt.UserRole)
        return int(wert) if isinstance(wert, int) else -1

    def _current_profile(self) -> dict | None:
        index = self._current_index()
        items = self._items()
        return items[index] if 0 <= index < len(items) else None

    def _save(self) -> bool:
        return speichere_und_melde(self.settings, self._speicherfehler)

    # -- Aufbau/Refresh ------------------------------------------------------------------

    def refresh(self) -> None:
        ensure_default_profile(self._items())
        self._refresh_profiles(keep_row=True)

    # BEWUSST OHNE die Brand-Akzentfarbe (ACCENT): die steht im ganzen Programm
    # fuer „ausgewaehlt". Als Kategoriefarbe gelesen wirkte der E-Mail-Punkt wie
    # eine Markierung — genau so wurde es gemeldet.
    _MODE_DOT_COLORS = MODUS_FARBEN
    # Kurzform des Ausgabeformats hinter dem Namen. Beantwortet die Frage „was macht
    # dieses Profil?" in der LISTE — vorher musste man jedes Profil anklicken.
    # („Formeln" ist hier entfallen — das Format gab es nur in der Liste, nie im
    #  Code; siehe Befund E-14 in fleech/profiles.py.)
    _MODE_KURZ = {"email": N_("E-Mail"), "prompt": N_("KI-Prompt"),
                  "summary": N_("Stichpunkte")}

    @staticmethod
    def _mode_dot_icon(color: str) -> QIcon:
        """Kleiner gefuellter Punkt in der Modus-Farbe — dieselbe Sprache wie der
        Status-Punkt im Overlay (violett = Mathe, amber = KI-Prompting)."""
        pm = QPixmap(16, 16)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(8, 8), 4, 4)
        p.end()
        return QIcon(pm)

    def _refresh_profiles(self, keep_row: bool = False) -> None:
        previous = self._current_index() if keep_row else 0
        suche = self._profil_suche.text()
        self._loading = True
        self._profiles_list.clear()
        for index, profile in enumerate(self._items()):
            name = profilname(str(profile.get("name", "") or "")) or tr("Profil")
            if profile.get("default"):
                name += "  " + tr("(„Alle“)")
            kurz = tr(self._MODE_KURZ.get(profile_mode(profile), ""))
            # „E-Mail · E-Mail" ist keine Zusatzinfo, sondern Laerm: Die
            # Standardprofile heissen wie ihr Format. Nur anhaengen, wenn der
            # Name das Format NICHT schon sagt.
            if kurz and kurz.lower() not in name.lower():
                name += f"   ·  {kurz}"
            if not profile_in_quickswitch(profile):
                # Ausgeblendete Profile bleiben sichtbar, aber erkennbar: sonst
                # sucht man spaeter, warum der Schnellwechsel eines auslaesst.
                name += "   " + tr("(nicht im Schnellwechsel)")
            if not _passt(name, suche):
                continue
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, index)
            # JEDES Profil bekommt seinen Punkt. Vorher trugen nur die vier
            # Format-Profile einen, und in der Liste sah es aus, als fehle bei
            # den anderen etwas — gemeldet genau so.
            item.setIcon(self._mode_dot_icon(profile_color(profile)))
            self._profiles_list.addItem(item)
        self._loading = False
        if self._profiles_list.count():
            zeilen = [i for i in range(self._profiles_list.count())
                      if self._profiles_list.item(i).data(Qt.UserRole) == previous]
            self._profiles_list.setCurrentRow(zeilen[0] if zeilen else 0)
        self._refresh_detail()
        # Umbenannte, neue und geloeschte Profile muessen auch oben in „Jetzt
        # aktiv" stimmen — sonst zeigt die Zeile einen Namen, den es nicht mehr gibt.
        self._fuelle_aktiv_combo()

    def _refresh_detail(self) -> None:
        profile = self._current_profile()
        self._loading = True
        if profile is None:
            self._detail_title.setText("")
            self._detail_title.setEnabled(False)
            self._profile_command_combo.setCurrentIndex(0)
            self._profile_sprache_combo.setCurrentIndex(0)
            self._zielsprache_combo.setCurrentIndex(0)
            self._refresh_farb_reihe(None)
            self._loading = False
            return
        self._detail_title.setEnabled(True)
        self._detail_title.setText(self._anzeigename(profile))
        self._refresh_farb_reihe(profile)
        self._profile_command_combo.setCurrentIndex(
            ["", "on", "off"].index(profile_command_mode(profile))
        )
        sprachen = [v for v, _l in PROFILE_SPRACHEN]
        self._profile_sprache_combo.setCurrentIndex(
            sprachen.index(profile_sprache(profile))
        )
        ziele = [v for v, _l in profile_zielsprachen()]
        self._zielsprache_combo.setCurrentIndex(ziele.index(profile_zielsprache(profile)))
        self._autosend_cb.setChecked(bool(profile.get("auto_send", False)))
        values = [v for v, _l in self._INTERVENTION_LABELS]
        current = profile.get("intervention", "")
        self._intervention_combo.setCurrentIndex(
            values.index(current) if current in values else 0
        )
        formate = [v for v, _l in PROFILE_FORMATS]
        fmt = profile_mode(profile)
        self._profile_format_combo.setCurrentIndex(
            formate.index(fmt) if fmt in formate else 0
        )
        self._aktualisiere_prompt_knopf(fmt)
        self._quick_cb.setChecked(profile_in_quickswitch(profile))
        # Das Standardprofil laeuft im Schnellwechsel nicht mehr mit (Befund G-B1)
        # — dann darf der Haken hier auch nicht so tun, als koenne man das waehlen.
        ist_standard = bool(profile.get("default"))
        self._quick_cb.setEnabled(not ist_standard)
        if ist_standard:
            self._quick_cb.setChecked(False)
        self._loading = False

    # -- Interaktionen ---------------------------------------------------------------------

    def _apply_body_enabled(self, on: bool) -> None:
        """Bei global-aus den GESAMTEN Bereich unter dem Kopf klar sichtbar ausgrauen:
        nicht nur deaktivieren (Qt graut nur dezent), sondern zusaetzlich per
        Opacity-Effekt deutlich abdunkeln. Effekt nur im Aus-Zustand setzen — im
        Normalbetrieb kein Effekt (verhindert Render-Eigenheiten beim Scrollen)."""
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        self._body.setEnabled(on)
        # „Jetzt aktiv" steht im Kopf und bliebe sonst bedienbar, obwohl ein
        # Profilwechsel bei global-aus nichts bewirkt (Befund G-B11).
        self._aktiv_combo.setEnabled(on)
        if on:
            self._body.setGraphicsEffect(None)
        else:
            effect = QGraphicsOpacityEffect(self._body)
            effect.setOpacity(0.30)
            self._body.setGraphicsEffect(effect)

    def _on_global_toggled(self, on: bool) -> None:
        self.settings.profiles.enabled = on
        self._apply_body_enabled(on)
        self._save()


    def _on_autosend_toggled(self, on: bool) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["auto_send"] = bool(on)
            self._save()

    def _on_profile_sprache_changed(self, _index: int) -> None:
        """Diktiersprache des Profils (Befund G-B6). "" = wie Einstellungen."""
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["sprache"] = self._profile_sprache_combo.currentData()
            self._save()

    def _on_zielsprache_changed(self, _index: int) -> None:
        """Zielsprache des Profils. "" = nicht uebersetzen."""
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["zielsprache"] = self._zielsprache_combo.currentData()
            self._save()

    def _on_profile_command_changed(self, _index: int) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["command"] = self._profile_command_combo.currentData()
            self._save()


    # -- Prompt hinter dem Ausgabeformat (F4a) -----------------------------------------

    # Format → Prompt-Datei. „Formeln" fehlt bewusst: Der Formel-Parser arbeitet
    # deterministisch ohne Modell, es gibt dort keinen Prompt zum Ansehen.
    _FORMAT_PROMPTS = {"": "cleanup", "summary": "summary", "email": "email",
                       "prompt": "prompt_engineer"}

    def _aktualisiere_prompt_knopf(self, fmt: str) -> None:
        datei = self._FORMAT_PROMPTS.get(fmt or "")
        self._prompt_btn.setEnabled(bool(datei))
        if not datei:
            self._prompt_btn.setText(tr("Kein Prompt (Formeln laufen ohne Modell)"))
            return
        from ...prompts import user_prompt_path

        eigen = user_prompt_path(datei).is_file()
        self._prompt_btn.setText(
            tr("Prompt bearbeiten  ·  eigene Fassung") if eigen else tr("Prompt ansehen …"))

    def _prompt_bearbeiten(self) -> None:
        profile = self._current_profile()
        if profile is None:
            return
        datei = self._FORMAT_PROMPTS.get(profile_mode(profile) or "")
        if not datei:
            return
        # Referenz halten, sonst raeumt der GC den Dialog sofort wieder ab.
        self._prompt_dialog = PromptDialog(datei, self)
        self._prompt_dialog.gespeichert.connect(
            lambda: (self._aktualisiere_prompt_knopf(profile_mode(profile)),
                     self._on_changed("prompts")))
        self._prompt_dialog.show()

    def _on_rename_profile(self) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        name = self._detail_title.text().strip()
        # Der Titel zeigt Vorgaben übersetzt (`profilname`). Steht dort noch genau
        # diese Anzeige, wurde nichts umbenannt — sonst schriebe ein bloßer
        # Fokuswechsel den übersetzten Namen in die Einstellungen.
        if profile is None or not name or name in (profile.get("name"),
                                                   self._anzeigename(profile)):
            return
        self._rueckgaengig_verwerfen()
        profile["name"] = name
        self._save()
        self._refresh_profiles(keep_row=True)

    def _on_advanced_toggled(self, checked: bool) -> None:
        self._advanced_box.setVisible(bool(checked))
        if self._loading:
            return
        self.settings.interface.profiles_advanced = bool(checked)
        self._save()

    def _on_quick_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["quick"] = bool(checked)
            self._save()
            self._refresh_profiles(keep_row=True)

    def _on_profile_format_changed(self, _index: int) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["mode"] = self._profile_format_combo.currentData()
            self._save()

    def _on_intervention_changed(self, _index: int) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["intervention"] = self._intervention_combo.currentData()
            self._save()

    def _add_profile(self) -> None:
        self._rueckgaengig_verwerfen()
        items = self._items()
        items.append({"name": tr("Profil {n}", n=len(items)), "intervention": "standard",
                      "tags": [], "apps": []})
        self._save()
        # Suche leeren: Sonst legt man bei aktivem Filter ein Profil an, das die
        # Suche nicht trifft — es waere sofort unsichtbar und wirkte wie ein
        # fehlgeschlagener Klick.
        if self._profil_suche.text():
            self._loading = True
            self._profil_suche.clear()
            self._loading = False
        self._refresh_profiles()
        self._profiles_list.setCurrentRow(self._profiles_list.count() - 1)

    def _delete_profile(self) -> None:
        row = self._current_index()
        items = self._items()
        if 0 <= row < len(items) and not items[row].get("default"):
            profil = items.pop(row)   # das Standardprofil ist nicht loeschbar
            self._geloescht = (row, profil)
            self._save()
            self._refresh_profiles()
            self._rueckgaengig.zeige(tr("„{name}“ gelöscht.", name=self._anzeigename(profil)))
            self._on_changed("profiles")

    # -- Farbe des Profils ------------------------------------------------------------

    @staticmethod
    def _farb_knopf_qss(farbe: str, gewaehlt: bool) -> str:
        """Runder Farbknopf. Gewaehlt = heller Ring aussen herum.

        Der Ring liegt AUSSEN und faerbt nicht die Flaeche: Waere die Auswahl ein
        Haken oder eine Aufhellung, wuerde man die Farbe selbst nicht mehr richtig
        sehen — und genau die soll man ja beurteilen."""
        rand = (f"border: 2px solid {TEXT};" if gewaehlt
                else "border: 1px solid rgba(255,255,255,0.10);")
        return (f"QPushButton {{ background: {farbe}; border-radius: {rund(24)}px; {rand} }}"
                f"QPushButton:hover {{ border: 2px solid rgba(232,232,236,0.55); }}")

    def _farbe_gewaehlt(self, farbe: str) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is None:
            return
        profile["color"] = farbe
        self._save()
        self._refresh_profiles(keep_row=True)
        # Die Pille zeigt den Ring des AKTIVEN Profils — hat man gerade dessen
        # Farbe geaendert, soll das sofort sichtbar sein und nicht erst beim
        # naechsten Profilwechsel.
        self._on_changed("profiles")

    @staticmethod
    def _anzeigename(profile: dict) -> str:
        return profilname(str(profile.get("name", "") or "")) or tr("Profil")

    def _refresh_farb_reihe(self, profile: dict | None) -> None:
        """Markiert den Knopf der aktuellen Farbe.

        Ohne gesetztes `color` ist das die Farbe, die das Profil ohnehin traegt
        (aus Format oder Name) — der Punkt in der Liste und die Markierung hier
        zeigen dann dasselbe, was sonst wie ein Fehler aussaehe."""
        aktuell = profile_color(profile) if profile else ""
        for knopf in self._farb_knoepfe:
            wert = knopf.property("farbe")
            knopf.setChecked(wert == aktuell)
            knopf.setStyleSheet(self._farb_knopf_qss(wert, wert == aktuell))

    # -- Rueckgaengig nach dem Loeschen ----------------------------------------------

    def _loeschen_zurueck(self) -> None:
        """Das zuletzt geloeschte Profil an seine alte Stelle zurueck — mit allen
        App-Zuordnungen, Farbe und Einstellungen (es ist dasselbe Dict)."""
        if self._geloescht is None:
            return
        row, profil = self._geloescht
        self._rueckgaengig_verwerfen()
        items = self._items()
        row = min(row, len(items))
        items.insert(row, profil)
        self._save()
        if self._profil_suche.text():
            self._loading = True
            self._profil_suche.clear()
            self._loading = False
        self._refresh_profiles()
        zeilen = [i for i in range(self._profiles_list.count())
                  if self._profiles_list.item(i).data(Qt.UserRole) == row]
        if zeilen:
            self._profiles_list.setCurrentRow(zeilen[0])
        self._on_changed("profiles")

    def _rueckgaengig_verwerfen(self) -> None:
        self._geloescht = None
        self._rueckgaengig.verwerfen()

    def hideEvent(self, event) -> None:
        # Wer die Seite verlaesst, hat sich entschieden — kommt er zurueck, soll
        # keine alte Leiste mehr eine Loeschung anbieten, an die er nicht denkt.
        self._rueckgaengig_verwerfen()
        super().hideEvent(event)

    def _benenne_felder(self) -> None:
        """Namen fuer Bildschirmleser. Die Beschriftungen stehen hier als eigene
        Labels ueber den Feldern (`_abschnitt`), fuer Qt unverbunden — darum
        ausdruecklich, mit denselben Texten."""
        for feld, name in (
                (self._aktiv_combo, tr("Jetzt aktiv")),
                (self._profil_suche, tr("Profil suchen …")),
                (self._profiles_list, tr("Profile")),
                (self._detail_title, tr("Profilname")),
                (self._profile_format_combo, tr("Ausgabeformat")),
                (self._zielsprache_combo, tr("Übersetzen in")),
                (self._intervention_combo, tr("Eingriff")),
                (self._profile_sprache_combo, tr("Sprache")),
                (self._profile_command_combo, tr("Safe-Word (gesprochen)"))):
            feld.setAccessibleName(name)
