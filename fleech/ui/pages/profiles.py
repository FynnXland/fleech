"""Reiter „Formate": was aus dem Diktat wird, und in welchen Apps das automatisch gilt.

Intern heissen Formate weiter Profile (`fleech/profiles.py`, settings.json) — bestehende
Einstellungen gelten unveraendert. Den System-Prompt dahinter zeigt und aendert der
`PromptDialog`; die Sicht von der App aus steht im Reiter „Apps" (`apps.py`).
"""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout, QWidget,
)

from ...history import HistoryStore
from ...i18n import N_, tr
from ...profiles import anzeigename as profilname
from ...profiles import (
    APP_STANDARD, PROFILE_FORMATS, PROFILE_SPRACHEN, PROFIL_FARBEN,
    ensure_default_profile, parse_app_rule, profile_color, profile_command_mode,
    profile_in_quickswitch, profile_mode, profile_sprache, profile_zielsprache,
    profile_zielsprachen, weise_app_zu,
)
from ...uebersetzung import anzeigename as sprachname
from ...usersettings import UserSettings
from ..dialogs import PromptDialog
from ..theme import (
    ACCENT, BORDER_CONTROL, FS_KLEIN, FS_TEXT, FS_UNTERTITEL, MUTED, PAGE_MARGINS,
    PAGE_SPACING, TEXT, TEXT_2, rund, style_button,
)
from ..settings.fusszeile import Fusszeile, speichere_und_melde
from ..spaltenliste import ZEILE, Spalte, Spaltenkopf, richte_ein
from ..umbruch import Umbruch
from ..widgets import (
    HelpBadge, RueckgaengigLeiste, _link_button, _passt, _suchfeld, checkbox_qss, combo_qss,
    menue_qss,
)
from ..zweispalter import DetailSpalte, Zweispalter
from .formatkopf import AppChips, FormatKopf, JetztLeiste

log = logging.getLogger(__name__)

NUTZUNG_TAGE = 30


def _spalten() -> list:
    return [Spalte(tr("AUTOMATISCH IN"), 170, 560),
            Spalte(tr("SCHNELLWECHSEL"), 126, 610),
            Spalte(tr("30 TAGE"), 64, 380, mono=True)]


def beschreibung(profil: dict) -> str:
    """Was aus dem Diktat wird, in drei Worten — ohne Qt pruefbar."""
    text = {"email": tr("Anrede, Absätze, Gruß"), "summary": tr("gegliederte Liste"),
            "prompt": tr("klarer Auftrag an eine KI")}.get(profile_mode(profil))
    if text is None:
        text = {"minimal": tr("wie gesprochen, ohne KI"), "strong": tr("stark geglättet")}.get(
            str(profil.get("intervention") or ""), tr("bereinigt, fast wortgetreu"))
    ziel = profile_zielsprache(profil)
    return text + (" · " + tr("übersetzt in {sprache}", sprache=sprachname(ziel)) if ziel else "")


def feste_apps(profil: dict) -> tuple[list, int]:
    """(Apps, in denen es immer gilt; Zahl der Ausnahmen nach Fenstertitel)."""
    regeln = [parse_app_rule(e) for e in profil.get("apps", [])]
    return [a for a, titel in regeln if a and not titel], sum(1 for _a, t in regeln if t)


def _abschnitt(text: str, tip: str) -> QWidget:
    """Kleine Abschnitts-Ueberschrift + „?"-Badge.

    Ersetzt die frueheren dauerhaft sichtbaren Erklaertexte — konsistent mit den
    Einstellungen, wo die Erklaerung ebenfalls im Hover steckt."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 4, 0, 0)
    lay.setSpacing(4)
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt; font-weight: 500;")
    lay.addWidget(lab)
    lay.addWidget(HelpBadge(tip))
    lay.addStretch(1)
    return w


class ProfilesPage(Zweispalter):
    """Links alle Formate, rechts das gewaehlte. Standard gilt ueberall, wo keins
    zugeordnet ist."""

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
        super().__init__(DetailSpalte())
        self.settings = settings
        self.store = store
        self._on_changed = on_changed or (lambda section: None)
        self._loading = False
        ensure_default_profile(self.settings.profiles.items)
        # Scheitert das Speichern, sagt es die Seite (bis 6.6.3 nur das Log).
        self._speicherfehler = Fusszeile(self._save, mit_hinweis=False)

        links = QVBoxLayout(self._inhalt)
        links.setContentsMargins(*PAGE_MARGINS)
        links.setSpacing(PAGE_SPACING)
        self.kopf = FormatKopf("profiles", tr(
            "Ein Format bestimmt, was aus deinem Diktat wird. Es gilt automatisch in den "
            "Apps, die du ihm gibst, sonst gilt Standard. Mit der Formattaste wechselst du "
            "zwischen den Formaten im Schnellwechsel."), settings.profiles.enabled)
        self._global_cb = self.kopf.schalter
        self._global_cb.toggled.connect(self._on_global_toggled)
        links.addWidget(self.kopf)
        self._jetzt = JetztLeiste(settings)
        links.addWidget(self._jetzt)
        self._baue_jetzt_aktiv(links)

        # Alles, was bei ausgeschalteten Formaten nichts bewirkt, ist dann gesperrt.
        self._body = QWidget()
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)
        links.addWidget(self._body, 1)
        self._baue_liste(body)
        self._baue_detail(self._detail.lay)
        self._apply_body_enabled(settings.profiles.enabled)
        links.addWidget(self._speicherfehler)
        self._benenne_felder()

    # -- Aufbau der Seite -------------------------------------------------------------

    def _baue_jetzt_aktiv(self, outer) -> None:
        """„Gilt gerade": das Format VOR dem Diktat waehlen (Befund E-4/G-B5).

        Bis 5.10.4 ging das nur ueber den Punkt an der Pille — und der nimmt
        Klicks nur waehrend einer laufenden Aufnahme an — oder ueber die
        Formattaste, die von Haus aus unbelegt ist."""
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        beschriftung = QLabel(tr("Gilt gerade"))
        beschriftung.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt;")
        zeile.addWidget(beschriftung)
        self._aktiv_combo = QComboBox()
        self._aktiv_combo.setStyleSheet(combo_qss())
        self._aktiv_combo.setMinimumWidth(200)
        self._aktiv_combo.currentIndexChanged.connect(self._on_aktiv_gewaehlt)
        zeile.addWidget(self._aktiv_combo)
        zeile.addWidget(HelpBadge(tr(
            "„App-Standard“: Es gilt, was der jeweiligen App zugeordnet ist. Wählst du "
            "ein Format, gilt es überall, bis du es änderst — auch nach einem Neustart. "
            "Dasselbe tun die Formattaste und der Punkt an der Pille.")))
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

    def _baue_liste(self, box) -> None:
        """Die Liste mit Suche, darunter Sichern und Zurueckholen."""
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        self._profil_suche = _suchfeld(tr("Format suchen …"))
        self._profil_suche.textChanged.connect(
            lambda _t: self._refresh_profiles(keep_row=True))
        zeile.addWidget(self._profil_suche, 1)
        neu = style_button(QPushButton(tr("Format anlegen")))
        neu.clicked.connect(self._add_profile)
        zeile.addWidget(neu)
        box.addLayout(zeile)
        # Loeschen ohne Rueckfrage, aber umkehrbar (Premium-UX RF-4). Bis 6.6.2 war
        # ein Profil samt App-Zuordnungen mit einem Klick endgueltig weg.
        self._geloescht: tuple[int, dict] | None = None
        self._rueckgaengig = RueckgaengigLeiste(self._loeschen_zurueck)
        box.addWidget(self._rueckgaengig)
        self._kuerzel(QKeySequence.Undo, self._loeschen_zurueck)
        self._profiles_list = QListWidget()
        delegate = richte_ein(self._profiles_list, _spalten())
        self._profiles_list.currentRowChanged.connect(lambda _r: self._refresh_detail())
        # Klick und Enter oeffnen (schmal: anstelle der Liste), Pfeile waehlen nur.
        self._profiles_list.itemClicked.connect(self._geoeffnet)
        self._profiles_list.itemActivated.connect(self._geoeffnet)
        box.addWidget(Spaltenkopf(tr("FORMAT"), delegate, self._profiles_list))
        box.addWidget(self._profiles_list, 1)
        self._unbenutzt = QLabel("")
        self._unbenutzt.setWordWrap(True)
        self._unbenutzt.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        box.addWidget(self._unbenutzt)
        # Sichern und Zurueckholen (Vorschlag G-6, Befund G-B10): Profile leben
        # sonst nur in der settings.json — und die einzige App-Konfiguration, die
        # je angelegt wurde, ist daraus zweimal verschwunden.
        fuss = QWidget()
        reihe = Umbruch(fuss)
        export_btn = style_button(QPushButton(tr("Formate exportieren …")), "ghost")
        export_btn.setToolTip(tr(
            "Schreibt Formate und Schnellwechsel in eine JSON-Datei. Bewusst nur "
            "das — Mikrofon und alle anderen Einstellungen "
            "bleiben draußen, damit man die Datei weitergeben kann."))
        export_btn.clicked.connect(self._profile_exportieren)
        import_btn = style_button(QPushButton(tr("Formate importieren …")), "ghost")
        import_btn.setToolTip(tr(
            "Liest so eine Datei wieder ein. Additiv: Unbekannte Formate kommen "
            "dazu, gleichnamige nur nach Rückfrage — gelöscht wird nie etwas."))
        import_btn.clicked.connect(self._profile_importieren)
        reihe.addWidget(export_btn)
        reihe.addWidget(import_btn)
        box.addWidget(fuss)

    def _geoeffnet(self, _item) -> None:
        self._oeffne_detail()

    def _hat_detail(self) -> bool:
        return self._current_profile() is not None

    def _fokus_zur_liste(self) -> None:
        self._profiles_list.setFocus()

    # -- Sichern und Zurueckholen (V-10/G-6) -------------------------------------

    def _profile_exportieren(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        from ...profilexport import export_daten, schreibe

        pfad, _filter = QFileDialog.getSaveFileName(
            self, tr("Formate exportieren"), "fleech-formate.json",
            tr("Fleech-Formate (*.json)"))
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
            self, tr("Formate exportiert"),
            tr("{n} Formate stehen jetzt in\n{pfad}",
               n=len(self.settings.profiles.items), pfad=pfad))

    def _profile_importieren(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        from ...profilexport import importiere, lies, namenskonflikte

        pfad, _filter = QFileDialog.getOpenFileName(
            self, tr("Formate importieren"), "", tr("Fleech-Formate (*.json)"))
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
                self, tr("Gleichnamige Formate ersetzen?"),
                tr("Diese Formate gibt es hier schon:\n\n{liste}\n\n"
                   "Ja = mit der Datei überschreiben.\n"
                   "Nein = so lassen, nur die unbekannten ergänzen.",
                   liste="\n".join(f"·  {profilname(n)}" for n in konflikte)))
            ersetzen = antwort == QMessageBox.Yes
        self._rueckgaengig_verwerfen()
        bericht = importiere(self.settings, daten, ersetzen)
        self._save()
        self._on_changed("profiles")
        self.refresh()
        QMessageBox.information(self, tr("Formate importiert"), bericht.satz())

    def _baue_detail(self, box) -> None:
        """Rechts: was daraus wird, wo es gilt, Schnellwechsel — und unter „Mehr" der Rest."""
        box.setSpacing(8)
        self._baue_detail_kopf(box)
        box.addWidget(_abschnitt(
            tr("Was daraus wird"), tr("„Diktat“ ist bereinigter Text wie gesprochen. "
                                      "„E-Mail“, „Stichpunkte“ und „KI-Prompt“ formulieren um.")))
        self._profile_format_combo = self._combo(
            box, [(v, tr(n)) for v, n in PROFILE_FORMATS], self._on_profile_format_changed)
        # Der Prompt hinter dem Format — sichtbar und aenderbar. Bis 5.1.0 war er
        # eine Blackbox: Man sah, DASS ein Profil anders formuliert, aber nie warum.
        self._prompt_btn = _link_button("")
        self._prompt_btn.clicked.connect(self._prompt_bearbeiten)
        box.addWidget(self._prompt_btn, 0, Qt.AlignLeft)

        box.addWidget(_abschnitt(
            tr("Automatisch in"), tr("In diesen Apps gilt das Format, ohne dass du etwas "
                                     "umstellst. Was in einer App noch gilt — Schnellwechsel, "
                                     "Ausnahmen nach Fenstertitel — steht im Reiter „Apps“.")))
        self._chips = AppChips()
        self._chips.entfernen.connect(self._app_entfernen)
        self._chips.hinzufuegen.connect(self._app_menue_zeigen)
        box.addWidget(self._chips)
        self._wo = QLabel("")
        self._wo.setWordWrap(True)
        self._wo.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        box.addWidget(self._wo)

        box.addSpacing(4)
        self._quick_cb = QCheckBox(tr("Im Schnellwechsel"))
        self._quick_cb.setCursor(Qt.PointingHandCursor)
        self._quick_cb.setStyleSheet(checkbox_qss())
        self._quick_cb.setToolTip(tr(
            "Der Punkt an der Pille und die Formattaste gehen nur durch diese Formate. "
            "Standard läuft nie mit — dafür gibt es „App-Standard“ am Ende der Runde."))
        self._quick_cb.toggled.connect(self._on_quick_toggled)
        box.addWidget(self._quick_cb)

        box.addWidget(_abschnitt(
            tr("Übersetzen in"), tr("Der fertige Text wird nach der Bereinigung in "
                                    "diese Sprache übersetzt — du diktierst weiter in "
                                    "deiner Sprache. Braucht ein KI-Modell; klappt die "
                                    "Übersetzung nicht, kommt der Text unübersetzt und "
                                    "der Verlauf sagt, warum.")))
        self._zielsprache_combo = self._combo(
            box, [(v, tr(n)) for v, n in profile_zielsprachen()], self._on_zielsprache_changed)
        box.addSpacing(6)
        self._baue_erweitert(box)
        box.addStretch(1)
        self._loeschen_btn = style_button(QPushButton(tr("Format löschen")), "danger")
        self._loeschen_btn.clicked.connect(self._delete_profile)
        box.addWidget(self._loeschen_btn, 0, Qt.AlignLeft)

    @staticmethod
    def _combo(box, werte: list, ziel) -> QComboBox:
        combo = QComboBox()
        combo.setStyleSheet(combo_qss())
        # Der laengste Eintrag darf die Spalte nicht breiter machen, als sie ist.
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(12)
        for wert, name in werte:
            combo.addItem(name, wert)
        combo.currentIndexChanged.connect(ziel)
        box.addWidget(combo)
        return combo

    def _baue_detail_kopf(self, box) -> None:
        """Der Titel ist ein Eingabefeld: Klick hinein → umbenennen (Enter oder
        Fokusverlust uebernimmt)."""
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        self._detail_punkt = QLabel()
        self._detail_punkt.setFixedSize(10, 10)
        zeile.addWidget(self._detail_punkt)
        self._detail_title = QLineEdit("")
        self._detail_title.setFrame(False)
        self._detail_title.setStyleSheet(
            f"QLineEdit {{ color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600;"
            f"  background: transparent; border: none; border-bottom: 1px solid transparent;"
            f"  padding: 2px 0; }}"
            f"QLineEdit:hover {{ border-bottom: 1px solid {BORDER_CONTROL}; }}"
            f"QLineEdit:focus {{ border-bottom: 1px solid {ACCENT}; }}"
        )
        self._detail_title.setToolTip(tr("Zum Umbenennen anklicken, Enter übernimmt"))
        self._detail_title.editingFinished.connect(self._on_rename_profile)
        zeile.addWidget(self._detail_title, 1)
        box.addLayout(zeile)

    def _baue_farben(self, box) -> None:
        """Eine Reihe zum Antippen statt eines Aufklappmenues: Die Farbe selbst IST
        die Beschriftung."""
        box.addWidget(_abschnitt(
            tr("Farbe"), tr("Der Punkt vor dem Namen — und der Ring am linken Knopf "
                            "der Pille, solange dieses Format gilt. So siehst du beim "
                            "Diktieren, welches gerade greift.")))
        self._farb_reihe = QWidget()
        farb_lay = Umbruch(self._farb_reihe)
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
            # WICHTIG (CLAUDE.md, Referenzzyklus-Crash): nur den reinen Wert fangen.
            _wert = wert
            knopf.clicked.connect(lambda _=False, w=_wert: self._farbe_gewaehlt(w))
            farb_lay.addWidget(knopf)
            self._farb_knoepfe.append(knopf)
        box.addWidget(self._farb_reihe)

    def _baue_erweitert(self, box) -> None:
        """Alles, was der Normalfall NICHT braucht, hinter „Mehr"."""
        self._mehr_btn = _link_button("")
        self._mehr_btn.clicked.connect(self._mehr_umschalten)
        box.addWidget(self._mehr_btn, 0, Qt.AlignLeft)
        self._advanced_box = QWidget()
        adv = QVBoxLayout(self._advanced_box)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.setSpacing(8)
        box.addWidget(self._advanced_box)
        self._baue_farben(adv)

        adv.addWidget(_abschnitt(
            tr("Eingriff"), tr("Wie stark die KI das Diktat glättet. „Wie "
                               "Einstellungen“ = globaler Wert aus Einstellungen → "
                               "KI & Text.")))
        self._intervention_combo = self._combo(
            adv, [(v, tr(n)) for v, n in self._INTERVENTION_LABELS],
            self._on_intervention_changed)
        # Diktiersprache je Profil (Befund G-B6): deutscher Prompt im Chat, englischer
        # Kommentar in der IDE.
        adv.addWidget(_abschnitt(
            tr("Diktiersprache"), tr("In welcher Sprache du bei diesem Format sprichst. „Wie "
                                     "Einstellungen“ = globaler Wert aus Einstellungen → "
                                     "Diktieren. „Automatisch erkennen“ kostet Genauigkeit "
                                     "bei kurzen Diktaten.")))
        self._profile_sprache_combo = self._combo(
            adv, [(v, tr(n)) for v, n in PROFILE_SPRACHEN], self._on_profile_sprache_changed)
        # Gesprochenes Safe-Word je Profil: im Meeting/Grossraum unpassend und
        # zufaellig ausloesbar. Der »-Knopf in der Pille bleibt immer verfuegbar.
        adv.addWidget(_abschnitt(
            tr("Safe-Word (gesprochen)"), tr("Ob ein gesprochenes Safe-Word bei diesem Format "
                                             "Befehle auslöst. Der »-Knopf "
                                             "in der Pille funktioniert immer.")))
        self._profile_command_combo = self._combo(
            adv, [("", tr("Wie Einstellungen (KI & Text)")),
                  ("on", tr("An — gesprochenes Safe-Word erlaubt")),
                  ("off", tr("Aus — nur über den »-Knopf"))], self._on_profile_command_changed)
        adv.addWidget(_abschnitt(
            tr("Nachricht absenden"), tr("Nach dem Einfügen zusätzlich Enter drücken "
                                         "— praktisch in KI-Chats, gefährlich in "
                                         "E-Mails.")))
        self._autosend_cb = QCheckBox(tr("Diktat direkt abschicken"))
        self._autosend_cb.setStyleSheet(checkbox_qss())
        self._autosend_cb.setCursor(Qt.PointingHandCursor)
        self._autosend_cb.setToolTip(tr(
            "Nur bei einem normalen Diktat — nach einem Befehl oder einem Rohtext-Rückfall "
            "wird nie automatisch gesendet. Bei „E-Mail“ greift der Haken bewusst nicht: "
            "Eine Mail, die sich selbst abschickt, ist der eine Fall, in dem ein Versehen "
            "echte Folgen hat."
        ))
        self._autosend_cb.toggled.connect(self._on_autosend_toggled)
        adv.addWidget(self._autosend_cb)
        self._zeige_mehr(bool(self.settings.interface.profiles_advanced))

    def _zeige_mehr(self, an: bool) -> None:
        self._advanced_box.setHidden(not an)
        self._mehr_btn.setText(
            tr("Weniger ▾") if an else tr("Mehr: Farbe, Eingriff, Sprache, Absenden ▸"))

    def _mehr_umschalten(self) -> None:
        an = self._advanced_box.isHidden()
        self._zeige_mehr(an)
        self.settings.interface.profiles_advanced = an
        self._save()

    # -- Apps des Formats -------------------------------------------------------------

    def _app_entfernen(self, app: str) -> None:
        weise_app_zu(self._items(), app, "")
        self._apps_geaendert()

    def _app_hinzufuegen(self, app: str) -> None:
        profil = self._current_profile()
        if profil is not None and app:
            weise_app_zu(self._items(), app, str(profil.get("name", "")))
            self._apps_geaendert()

    def _apps_geaendert(self) -> None:
        self._save()
        self._refresh_profiles(keep_row=True)
        self._on_changed("profiles")

    def _app_auswahl(self) -> list[str]:
        """Apps zum Zuordnen: die meistbenutzten zuerst, dann die laufenden."""
        from ..windowsfocus import list_visible_window_processes

        schon = {a.lower() for a in feste_apps(self._current_profile() or {})[0]}
        namen = [a for a, _w, _s in self.store.stats().app_usage or []]
        try:
            namen += list_visible_window_processes()
        except Exception:
            log.debug("Fensterliste nicht abrufbar.", exc_info=True)
        raus: dict = {}
        for name in namen:
            if name.lower() not in schon:
                raus.setdefault(name.lower(), name)
        return list(raus.values())[:20]

    def _app_menue_zeigen(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        menue = QMenu(self)
        menue.setStyleSheet(menue_qss())
        for app in self._app_auswahl():
            menue.addAction(app.removesuffix(".exe")).setData(app)
        gewaehlt = menue.exec(pos)
        if gewaehlt is not None:
            self._app_hinzufuegen(str(gewaehlt.data()))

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
        self._global_cb.setChecked(self.settings.profiles.enabled)   # Reiter „Apps" schaltet mit
        self._refresh_profiles(keep_row=True)

    # Kurzform des Ausgabeformats im Vorlesetext der Zeile. Beantwortet „was macht
    # dieses Format?" auch fuer Bildschirmleser.
    _MODE_KURZ = {"email": N_("E-Mail"), "prompt": N_("KI-Prompt"),
                  "summary": N_("Stichpunkte")}

    def _refresh_profiles(self, keep_row: bool = False) -> None:
        previous = self._current_index() if keep_row else 0
        suche = self._profil_suche.text()
        nutzung = self.store.format_nutzung(time.time() - NUTZUNG_TAGE * 86400)
        self._loading = True
        self._profiles_list.clear()
        for index, profile in enumerate(self._items()):
            name = profilname(str(profile.get("name", "") or "")) or tr("Format")
            if profile.get("default"):
                name += "  " + tr("(überall sonst)")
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
            item.setData(ZEILE, self._zeilendaten(profile, nutzung))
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

        self._melde_unbenutzte(nutzung)

    def _zeilendaten(self, profil: dict, nutzung: dict) -> dict:
        """Was die Zeile zeigt (`spaltenliste.ZEILE`)."""
        standard = bool(profil.get("default"))
        apps, ausnahmen = feste_apps(profil)
        wo = ", ".join(a.removesuffix(".exe") for a in apps)
        if ausnahmen:
            wo = (wo + " " if wo else "") + tr("(+{n} nach Titel)", n=ausnahmen)
        n = self._benutzt(profil, nutzung)
        schnell = not standard and profile_in_quickswitch(profil)
        return {"name": self._anzeigename(profil), "zusatz": beschreibung(profil),
                "punkt": profile_color(profil),
                "werte": [tr("überall sonst") if standard else wo or "–",
                          tr("✓ im Wechsel") if schnell else "–",
                          f"{n}×" if n else tr("nie")],
                "gedaempft": [i for i, leer in enumerate(
                    (not standard and not wo, not schnell, not n)) if leer]}

    @staticmethod
    def _benutzt(profil: dict, nutzung: dict) -> int:
        # Diktate ohne Angabe liefen mit den allgemeinen Vorgaben — also Standard.
        return nutzung.get(str(profil.get("name", "")), 0) + (
            nutzung.get("", 0) if profil.get("default") else 0)

    def _melde_unbenutzte(self, nutzung: dict) -> None:
        n = sum(1 for p in self._items()
                if isinstance(p, dict) and not p.get("default") and not self._benutzt(p, nutzung))
        self._unbenutzt.setText(
            "" if not n else
            tr("1 Format hast du in den letzten {tage} Tagen nicht benutzt.", tage=NUTZUNG_TAGE)
            if n == 1 else
            tr("{n} Formate hast du in den letzten {tage} Tagen nicht benutzt.",
               n=n, tage=NUTZUNG_TAGE))
        self._unbenutzt.setHidden(not n)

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
            self._chips.zeige([], False)
            self._wo.setText("")
            self._loading = False
            return
        self._detail_title.setEnabled(True)
        self._detail_title.setText(self._anzeigename(profile))
        self._detail_title.setCursorPosition(0)
        self._refresh_farb_reihe(profile)
        self._zeige_apps_des_formats(profile)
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

    def _zeige_apps_des_formats(self, profile: dict) -> None:
        standard = bool(profile.get("default"))
        apps, ausnahmen = feste_apps(profile)
        self._detail_punkt.setStyleSheet(
            f"background: {profile_color(profile)}; border-radius: {rund(10)}px;")
        self._chips.setHidden(standard)
        self._chips.zeige(apps, True)
        satz = tr("Überall, wo kein anderes Format zugeordnet ist.") if standard else ""
        if ausnahmen:
            satz = tr("Dazu {n} Ausnahmen nach Fenstertitel, siehe Reiter „Apps“.", n=ausnahmen) \
                if ausnahmen > 1 else tr("Dazu eine Ausnahme nach Fenstertitel, siehe Reiter „Apps“.")
        self._wo.setText(satz)
        self._wo.setHidden(not satz)
        self._loeschen_btn.setHidden(standard)

    # -- Interaktionen ---------------------------------------------------------------------

    def _apply_body_enabled(self, on: bool) -> None:
        """Bei global-aus den GESAMTEN Bereich unter dem Kopf klar sichtbar ausgrauen:
        nicht nur deaktivieren (Qt graut nur dezent), sondern zusaetzlich per
        Opacity-Effekt deutlich abdunkeln. Effekt nur im Aus-Zustand setzen — im
        Normalbetrieb kein Effekt (verhindert Render-Eigenheiten beim Scrollen)."""
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        self._body.setEnabled(on)
        self._detail.setEnabled(on)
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
            self._refresh_profiles(keep_row=True)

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
            self._prompt_btn.setText(tr("Keine Anweisung (Formeln laufen ohne Modell)"))
            return
        from ...prompts import user_prompt_path

        eigen = user_prompt_path(datei).is_file()
        self._prompt_btn.setText(
            tr("Anweisung an die KI bearbeiten · eigene Fassung") if eigen else tr("Anweisung an die KI ansehen …"))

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
            self._refresh_profiles(keep_row=True)

    def _on_intervention_changed(self, _index: int) -> None:
        if self._loading:
            return
        profile = self._current_profile()
        if profile is not None:
            profile["intervention"] = self._intervention_combo.currentData()
            self._save()
            self._refresh_profiles(keep_row=True)

    def _add_profile(self) -> None:
        self._rueckgaengig_verwerfen()
        items = self._items()
        items.append({"name": tr("Format {n}", n=len(items)), "intervention": "standard",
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
        self._oeffne_detail()

    def _delete_profile(self) -> None:
        row = self._current_index()
        items = self._items()
        if 0 <= row < len(items) and not items[row].get("default"):
            profil = items.pop(row)   # das Standardprofil ist nicht loeschbar
            self._geloescht = (row, profil)
            self._detail_offen = False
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
        return profilname(str(profile.get("name", "") or "")) or tr("Format")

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
                (self._aktiv_combo, tr("Gilt gerade")),
                (self._profil_suche, tr("Format suchen …")),
                (self._profiles_list, tr("Formate")),
                (self._detail_title, tr("Name des Formats")),
                (self._profile_format_combo, tr("Was daraus wird")),
                (self._zielsprache_combo, tr("Übersetzen in")),
                (self._intervention_combo, tr("Eingriff")),
                (self._profile_sprache_combo, tr("Diktiersprache")),
                (self._profile_command_combo, tr("Safe-Word (gesprochen)"))):
            feld.setAccessibleName(name)
