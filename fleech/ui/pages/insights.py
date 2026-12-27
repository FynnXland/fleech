"""Statistik: was das Diktieren bringt, wie gleichmaessig es laeuft, wo es hakt.

Alles lokal aus der eigenen Historie gerechnet. Reihenfolge nach Nutzen: erst die
Zahlen, dann Vorschlaege mit Handlung, dann die Wartezeit je Tag, dann Nutzung und
Rueckfaelle. Die Liste „Häufigste Wörter" gibt es seit 7.0 nicht mehr: Sie zeigte vor
allem Grussformeln.
"""

from __future__ import annotations

import logging
import random
import time as _time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox, QVBoxLayout,
    QWidget,
)

from ...history import HistoryStore
from ...i18n import N_, dezimal, tr
from ...milestones import word_milestone
from ...profiles import anzeigename as profilname
from .anzeigetext import ganzzahl
from .vorschlagskarte import VorschlaegeMixin
from .wartezeitdiagramm import WartezeitDiagramm
from ..theme import (
    ACCENT_HELL, AKZENT_FLAECHE, BORDER_HAIRLINE, FONT_MONO, FS_KLEIN,
    FS_TEXT, FS_UNTERTITEL, FS_ZAHL, MUTED, PAGE_MARGINS, RADIUS_MITTEL, TEXT,
    TEXT_2, page_title_qss,
)
from ..umbruch import Umbruch
from ..widgets import (
    StreakCalendar, UsageBar, _ElidedLabel, _dauer, _diktierzeit_text, enable_card_hiding,
)

log = logging.getLogger(__name__)


def _tier_names() -> tuple:
    """Beschriftung der Routing-Stufen fuer die "Verarbeitung"-Karte.

    A-2/E-10: „schnelles Modell / großes Modell" behauptet ein zweites, kleineres
    Modell, das es seit v3.5.0 nicht mehr gibt (cleanup_fast ist BEWUSST dasselbe
    Modell wie cleanup, siehe config.yaml). Solange das so ist, heissen die Stufen
    ehrlich „kurzer Weg" (weniger Pruefung) und „voller Weg" — taucht kuenftig ein
    wirklich anderes, schnelleres Modell auf, tragen sie wieder die alten Namen.
    """
    gleich = True
    try:
        from ...config import load_config

        cfg = load_config()
        gleich = cfg.llm_cleanup.model == cfg.llm_cleanup_fast.model
    except Exception:
        log.debug("Konfiguration fuer Routing-Beschriftung nicht lesbar.", exc_info=True)
    if gleich:
        return (("trivial", tr("ohne KI")), ("simple", tr("kurzer Weg")),
                ("complex", tr("voller Weg")))
    return (("trivial", tr("ohne KI")), ("simple", tr("schnelles Modell")),
            ("complex", tr("großes Modell")))


def _processing_summary(stats) -> str:
    """Zeile unter dem Diagramm: Erkennung, KI, Wege und Rueckfallquote.

    Median statt Mittelwert (F-B4): Der ueberzeichnet den Normalfall durch seltene
    Kaltstarts nach oben UND wird durch Diktate ohne Modelllauf (`llm_ms=0`) nach unten
    verzerrt — zwei Fehler, die sich gegenseitig verwischen."""
    if not stats.stt_median_ms and not (stats.tier_shares or {}):
        return tr("Noch keine Daten — Latenzen werden ab dem nächsten Diktat erfasst.")
    teile = []
    if stats.stt_median_ms:
        teile.append(tr("{s} s Erkennung (Median)", s=dezimal(stats.stt_median_ms / 1000)))
    if stats.llm_median_ms:
        teile.append(tr("{s} s KI-Bereinigung (Median)", s=dezimal(stats.llm_median_ms / 1000)))
    shares = stats.tier_shares or {}
    if shares:
        teile.append(", ".join(f"{round(shares[key] * 100)} % {label}"
                               for key, label in _tier_names() if key in shares))
    teile.append(tr("{n} % als Rohtext", n=round(stats.fallback_rate * 100)))
    return " · ".join(teile)


def _kurz(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
    return lab


# Anzeigetexte fuer history.Stats.productive_daypart ("Deine Muster"-Karte).
_DAYPART_LABELS = {
    "morgens": N_("morgens (5–11 Uhr)"),
    "mittags": N_("mittags (11–14 Uhr)"),
    "nachmittags": N_("nachmittags (14–18 Uhr)"),
    "abends": N_("abends (18–23 Uhr)"),
    "nachts": N_("nachts (23–5 Uhr)"),
}

# `history.Stats.productive_weekday` liefert den deutschen Namen — übersetzt wird
# beim Anzeigen. Die Liste markiert die Namen für den Sprachkatalog.
_WOCHENTAGE = (N_("Montag"), N_("Dienstag"), N_("Mittwoch"), N_("Donnerstag"),
               N_("Freitag"), N_("Samstag"), N_("Sonntag"))


# Zeitraeume der Insights: (Schluessel, Beschriftung, Tage | None fuer „alles").
# Bewusst kurz gehalten — vier Knoepfe passen in die Kopfzeile, sieben nicht.
INSIGHT_RANGES = (("day", N_("Heute")), ("week", N_("7 Tage")),
                  ("month", N_("30 Tage")), ("all", N_("Alle")))


_RANGE_DAYS = {"day": 1, "week": 7, "month": 30, "all": None}


# So viele Tage zeigt das Diagramm je Zeitraum. „Heute" allein waere ein einzelner
# Punkt — der sagt nichts darueber, ob es gleichmaessig laeuft.
_DIAGRAMM_TAGE = {"day": 14, "week": 14, "month": 30, "all": 90}


def _abschnitt(titel: str, satz: str = "") -> tuple[QFrame, QVBoxLayout]:
    """Ein Abschnitt der Seite: Haarlinie, Ueberschrift, Inhalt — keine Karte in einer Karte."""
    rahmen = QFrame()
    rahmen.setObjectName("abschnitt")
    rahmen.setStyleSheet(
        f"QFrame#abschnitt {{ border: none; border-top: 1px solid {BORDER_HAIRLINE}; }}")
    box = QVBoxLayout(rahmen)
    box.setContentsMargins(0, 14, 0, 8)
    box.setSpacing(6)
    kopf = QLabel(titel)
    kopf.setStyleSheet(
        f"color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600; border: none;")
    box.addWidget(kopf)
    if satz:
        box.addWidget(_nebentext(satz))
    return rahmen, box


def _nebentext(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt; border: none;")
    return lab


def _balkenzeile(name: str, anteil: float, wert: str) -> QWidget:
    zeile = QWidget()
    h = QHBoxLayout(zeile)
    h.setContentsMargins(0, 2, 0, 2)
    h.setSpacing(12)
    links = _ElidedLabel()
    links.setFixedWidth(180)
    links.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt; border: none;")
    links.setFullText(name)
    links.setToolTip(name)
    balken = UsageBar()
    balken.set_share(anteil)
    rechts = QLabel(wert)
    rechts.setMinimumWidth(56)
    rechts.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    rechts.setStyleSheet(f"color: {TEXT}; font-size: {FS_KLEIN}pt; font-family: '{FONT_MONO}';"
                         f" border: none;")
    h.addWidget(links)
    h.addWidget(balken, 1)
    h.addWidget(rechts)
    return zeile


class InsightsPage(VorschlaegeMixin, QWidget):
    ZWEI_SPALTEN_AB = 720

    def __init__(self, store: HistoryStore, on_add_rule=None, settings=None,
                 on_ignored=None, kontext_fn=None):
        """on_add_rule: Callable(falsch, richtig) — uebernimmt einen erkannten
        Korrektur-Fehler als Woerterbuch-Regel (Ein-Klick aus der Vorschlags-Karte).
        settings: UserSettings — fuer bereits vorhandene Regeln und die Ignorier-
        Liste (None = alle Vorschlaege zeigen, z. B. in Tests).
        on_ignored: Callable() — nach einem „Ignorieren"-Klick, damit der Editor
        der Ignorier-Liste in den Einstellungen nachzieht.
        kontext_fn: Callable() -> KontextSpeicher|None — zweite Quelle der
        Schreibvarianten-Frage (V-14). Gereicht statt selbst geoeffnet, damit die
        Seite nicht ungefragt an die Datei des Nutzers geht (Tests, Fixtures)."""
        self._on_add_rule = on_add_rule
        self._settings = settings
        self._on_ignored = on_ignored
        self._kontext_fn = kontext_fn
        super().__init__()
        self.store = store
        self._stats = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*PAGE_MARGINS)
        outer.setSpacing(12)
        self._range = self._stored_range()
        self._baue_kopf(outer)
        # Die Seite scrollt: Im kleinen Fenster soll nichts gestaucht werden.
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        innen = QWidget()
        self._box = QVBoxLayout(innen)
        self._box.setContentsMargins(0, 0, 10, 0)
        self._box.setSpacing(6)
        self._scroll.setWidget(innen)
        outer.addWidget(self._scroll, 1)
        self._baue_zahlen(self._box)
        self._advice_frame, self._advice_box = _abschnitt(tr("Vorschläge"))
        self._advice_rows: list[QWidget] = []
        self._advice_allowed = True
        self._box.addWidget(self._advice_frame)
        self._baue_wartezeit(self._box)
        self._baue_spalten(self._box)
        self._box.addStretch(1)

    def _baue_kopf(self, outer) -> None:
        head = QHBoxLayout()
        title = QLabel(tr("Statistik"))
        title.setStyleSheet(page_title_qss())
        head.addWidget(title)
        head.addStretch(1)
        gruppe = QFrame()
        gruppe.setObjectName("zeitraum")
        gruppe.setAccessibleName(tr("Zeitraum"))
        gruppe.setStyleSheet(f"QFrame#zeitraum {{ border: 1px solid {BORDER_HAIRLINE};"
                             f"  border-radius: {RADIUS_MITTEL}px; }}")
        knoepfe = QHBoxLayout(gruppe)
        knoepfe.setContentsMargins(1, 1, 1, 1)
        knoepfe.setSpacing(0)
        self._range_buttons: dict[str, QPushButton] = {}
        for key, label in INSIGHT_RANGES:
            btn = QPushButton(tr(label))
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setProperty("range_key", key)   # KEIN Lambda mit self — Referenzzyklus
            btn.clicked.connect(self._on_range_clicked)
            self._range_buttons[key] = btn
            knoepfe.addWidget(btn)
        head.addWidget(gruppe)
        outer.addLayout(head)
        self._apply_range_styles()

    def _baue_zahlen(self, box) -> None:
        halter = QWidget()
        reihe = Umbruch(halter, 36, 12)
        self._zahlen: dict[str, tuple[QLabel, QLabel]] = {}
        for schluessel in ("diktate", "woerter", "gespart", "wartezeit", "tempo", "korrekturen"):
            feld = QWidget()
            f = QVBoxLayout(feld)
            f.setContentsMargins(0, 0, 0, 0)
            f.setSpacing(0)
            wert, name = QLabel(""), QLabel("")
            wert.setStyleSheet(f"color: {TEXT}; font-size: {FS_ZAHL}pt; font-family: '{FONT_MONO}';")
            name.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
            f.addWidget(wert)
            f.addWidget(name)
            reihe.addWidget(feld)
            self._zahlen[schluessel] = (wert, name)
        self._words_value = self._zahlen["woerter"][0]
        box.addWidget(halter)
        self._local_label = _nebentext()
        box.addWidget(self._local_label)
        # Die Annahme hinter „gespart" steht daneben und laesst sich aendern — sonst
        # waere die Zahl eine Behauptung.
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        zeile.addWidget(_kurz(tr("„Gespart“ nimmt an, du tippst")))
        self._tippen = QSpinBox()
        self._tippen.setRange(10, 150)
        self._tippen.setSingleStep(5)
        self._tippen.setAccessibleName(tr("Tipptempo in Wörtern pro Minute"))
        self._tippen.setValue(self._tipptempo())
        self._tippen.valueChanged.connect(self._tipptempo_geaendert)
        zeile.addWidget(self._tippen)
        zeile.addWidget(_kurz(tr("Wörter pro Minute.")))
        zeile.addStretch(1)
        box.addLayout(zeile)
        box.addSpacing(6)

    def _baue_wartezeit(self, box) -> None:
        self._processing_frame, b = _abschnitt(tr("Wartezeit je Tag"), tr(
            "Vom Loslassen der Taste bis zum Text. Der Punkt ist der Median, der Strich "
            "reicht bis zu dem Wert, unter dem neun von zehn Diktaten lagen. Kurze Striche "
            "heißen: Es läuft gleichmäßig."))
        self._diagramm = WartezeitDiagramm()
        b.addWidget(self._diagramm)
        self._processing_label = _nebentext()
        b.addWidget(self._processing_label)
        box.addWidget(self._processing_frame)

    def _baue_spalten(self, box) -> None:
        """Paare nebeneinander, im schmalen Fenster untereinander (`_ordne`)."""
        self._formate_frame, self._formate_box = _abschnitt(tr("Formate"))
        self._usage_frame, self._usage_box = _abschnitt(tr("Apps"))
        self._modell_frame, self._modell_box = _abschnitt(
            tr("Tempo je KI-Modell"), tr("Median der KI-Zeit, ohne Diktate, bei denen sie "
                                         "erst geladen werden musste."))
        self._gruende_frame, self._gruende_box = _abschnitt(
            tr("Wo es hakte"), tr("Wie oft ein Diktat nicht glatt lief, und warum. Den "
                                  "Einzelfall zeigt der Verlauf."))
        self._streak_frame, streak_box = _abschnitt(tr("Serie"))
        self._calendar = StreakCalendar()
        streak_box.addWidget(self._calendar)
        self._streak_label = _nebentext()
        streak_box.addWidget(self._streak_label)
        self._pattern_frame, pattern_box = _abschnitt(tr("Deine Muster"))
        self._pattern_label = QLabel("")
        self._pattern_label.setWordWrap(True)
        self._pattern_label.setStyleSheet(
            f"color: {TEXT_2}; font-size: {FS_TEXT}pt; border: none;")
        pattern_box.addWidget(self._pattern_label)
        self._teile = [self._formate_frame, self._usage_frame, self._modell_frame,
                       self._gruende_frame, self._streak_frame, self._pattern_frame]
        for _f, b in ((None, self._formate_box), (None, self._usage_box),
                      (None, self._modell_box), (None, self._gruende_box),
                      (None, streak_box), (None, pattern_box)):
            b.setAlignment(Qt.AlignTop)
        halter = QWidget()
        self._gitter = QGridLayout(halter)
        self._gitter.setContentsMargins(0, 0, 0, 0)
        self._gitter.setHorizontalSpacing(36)
        self._gitter.setVerticalSpacing(6)
        box.addWidget(halter)
        self._spalten = 0
        self._zeilen: dict[str, list] = {k: [] for k in ("formate", "apps", "modelle", "gruende")}
        self._ordne(2)

    def _ordne(self, spalten: int) -> None:
        if spalten == self._spalten:
            return
        self._spalten = spalten
        for teil in self._teile:
            self._gitter.removeWidget(teil)
        for i, teil in enumerate(self._teile):
            self._gitter.addWidget(teil, i // spalten, i % spalten)
        for s in range(2):
            self._gitter.setColumnStretch(s, 1 if s < spalten else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne(2 if self.width() >= self.ZWEI_SPALTEN_AB else 1)

    # -- Annahme „Tipptempo" ----------------------------------------------------------

    def _tipptempo(self) -> int:
        return int(getattr(getattr(self._settings, "interface", None), "tipptempo", 40) or 40)

    def _tipptempo_geaendert(self, wert: int) -> None:
        if self._settings is not None:
            self._settings.interface.tipptempo = int(wert)
            self._settings.save()
        self._zeige_zahlen()

    def apply_interface(self, ui) -> None:
        """Bausteine gemaess InterfaceSettings ein-/ausblenden."""
        self._usage_frame.setVisible(ui.insights_show_app_usage)
        self._streak_frame.setVisible(ui.insights_show_streak)
        self._pattern_frame.setVisible(ui.insights_show_patterns)
        self._processing_frame.setVisible(ui.insights_show_processing)
        self._advice_allowed = getattr(ui, "insights_show_advice", True)
        self._update_advice_visibility()

    def enable_hiding(self, settings, on_changed) -> None:
        """Jede Karte per Rechtsklick ausblendbar machen (statt Checkbox-Liste)."""
        for frame, title, attr in (
            (self._usage_frame, tr("Apps"), "insights_show_app_usage"),
            (self._streak_frame, tr("Serie"), "insights_show_streak"),
            (self._pattern_frame, tr("Deine Muster"), "insights_show_patterns"),
            (self._processing_frame, tr("Wartezeit je Tag"), "insights_show_processing"),
            (self._advice_frame, tr("Vorschläge"), "insights_show_advice"),
        ):
            enable_card_hiding(frame, title, attr, settings, on_changed)

    def _stored_range(self) -> str:
        gemerkt = getattr(getattr(self._settings, "interface", None),
                          "insights_range", "all")
        return gemerkt if gemerkt in _RANGE_DAYS else "all"

    def _on_range_clicked(self) -> None:
        """Zeitraum umgeschaltet. Der Schluessel haengt am Button (setProperty),
        NICHT in einem Lambda — ein Lambda mit `self` in einem Kind-Widget baut
        einen Referenzzyklus, an dem Qt schon einmal sporadisch abgestuerzt ist."""
        sender = self.sender()
        key = sender.property("range_key") if sender is not None else None
        if key not in _RANGE_DAYS:
            return
        self._range = key
        if self._settings is not None:
            try:
                self._settings.interface.insights_range = key
                self._settings.save()
            except Exception:
                log.debug("Zeitraum konnte nicht gespeichert werden.", exc_info=True)
        self._apply_range_styles()
        self.refresh()

    def _apply_range_styles(self) -> None:
        for key, btn in self._range_buttons.items():
            aktiv = key == self._range
            btn.setChecked(aktiv)
            btn.setStyleSheet(
                f"QPushButton {{ background: {AKZENT_FLAECHE if aktiv else 'transparent'};"
                f"  color: {ACCENT_HELL if aktiv else TEXT_2}; border: none;"
                f"  border-radius: {RADIUS_MITTEL - 1}px; padding: 0 11px;"
                f"  font-size: {FS_TEXT}pt; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}"
            )

    def _range_since(self) -> float | None:
        tage = _RANGE_DAYS.get(self._range)
        return None if not tage else _time.time() - tage * 86400

    def _range_days(self) -> int | None:
        """Laenge des gewaehlten Zeitraums in Tagen — None = "Alle" (gesamter
        Verlauf, NICHT "kurz"). Steuert, ab wann ein Muster-Satz ueberhaupt eine
        Aussage ist (F-B7): Ein Wochentag-Satz auf "Heute" waere Tautologie."""
        return _RANGE_DAYS.get(self._range)

    def _commands_line(self) -> str:
        """Eine Zeile fuer "Deine Muster": welche Befehlsart wird benutzt, im
        gewaehlten Zeitraum. Ersetzt die fruehere eigene "Befehle"-Karte (Bahn F/I:
        8 Befehle in 1399 Diktaten belegten dort ein Drittel einer Reihe und
        ignorierten obendrein den Zeitraum)."""
        try:
            kinds = self.store.command_kinds(since=self._range_since())
        except Exception:
            kinds = []
        if not kinds:
            return ""
        # Die Befehlsarten stammen aus `commands.classify_command` (deutsch).
        teile = " · ".join(f"{tr(name)} {count}×" for name, count in kinds)
        return "\n" + tr("Befehle: {teile}", teile=teile)

    def _zeige_zahlen(self) -> None:
        """Die Reihe oben. Eigene Methode, weil auch das Tipptempo sie aendert."""
        seit = self._range_since()
        stats, k = self._stats, self.store.kennzahlen(seit)
        warten = k.wartezeit_ms > 0
        werte = {
            "diktate": (ganzzahl(stats.total_dictations), tr("Diktate")),
            "woerter": (ganzzahl(stats.total_words), tr("Wörter")),
            "gespart": (_dauer(k.gespart(self._tipptempo())), tr("gespart gegenüber Tippen")),
            "wartezeit": (dezimal(k.wartezeit_ms / 1000, 1) + " s" if warten else "–",
                          tr("Wartezeit im Median · 9 von 10 unter {n} s",
                             n=dezimal(max(50, k.wartezeit_p90_ms) / 1000, 1)) if warten
                          else tr("Wartezeit im Median")),
            "tempo": (str(round(stats.wpm)), tr("Wörter pro Minute gesprochen")),
            "korrekturen": (ganzzahl(stats.corrected_words), tr("Wörter korrigiert oder entfernt")),
        }
        for schluessel, (wert, name) in werte.items():
            self._zahlen[schluessel][0].setText(wert)
            self._zahlen[schluessel][1].setText(name)

    def _zeige_liste(self, name: str, box, eintraege: list, leer: str) -> None:
        """Balkenzeilen ersetzen: [(Name, Anteil 0..1, Wert)]."""
        for zeile in self._zeilen[name]:
            box.removeWidget(zeile)
            zeile.hide()
            zeile.deleteLater()
        neu = [_balkenzeile(*e) for e in eintraege] or [_nebentext(leer)]
        for zeile in neu:
            box.addWidget(zeile)
        self._zeilen[name] = neu

    def _zeige_listen(self, seit: float | None) -> None:
        nutzung = self.store.format_nutzung(seit or 0)
        ohne = nutzung.pop("", 0)
        if ohne:
            nutzung["Standard"] = nutzung.get("Standard", 0) + ohne
        rang = sorted(nutzung.items(), key=lambda e: -e[1])[:6]
        meiste = rang[0][1] if rang else 1
        self._zeige_liste("formate", self._formate_box, [
            (profilname(n), z / meiste, f"{ganzzahl(z)}×") for n, z in rang], tr("Noch keine Daten."))
        self._zeige_liste("apps", self._usage_box, [
            (app.removesuffix(".exe"), anteil, f"{round(anteil * 100)} %")
            for app, _w, anteil in (self._stats.app_usage or [])[:6]], tr("Noch keine Daten."))
        modelle = self.store.je_modell(seit)[:5]
        langsam = max((m.median_ms for m in modelle), default=1) or 1
        self._zeige_liste("modelle", self._modell_box, [
            (f"{m.modell} ({ganzzahl(m.diktate)})", m.median_ms / langsam,
             dezimal(m.median_ms / 1000, 2) + " s") for m in modelle],
            tr("Noch keine Messwerte in diesem Zeitraum."))
        self._zeige_gruende(self.store.reasons(since=seit))

    def _zeige_gruende(self, zaehler) -> None:
        from collections import Counter

        from ...gruende import kurzform

        # Kurzform statt vollem Satz: In einer Aufzaehlung zaehlt die
        # Unterscheidbarkeit; den ganzen Grund zeigt der Verlauf.
        kurz: Counter = Counter()
        for grund, anzahl in (zaehler or {}).items():
            kurz[kurzform(grund)] += anzahl
        rang = kurz.most_common(5)
        self._zeige_liste("gruende", self._gruende_box, [
            (n, z / rang[0][1], f"{ganzzahl(z)}×") for n, z in rang],
            tr("In diesem Zeitraum lief alles glatt."))

    def refresh(self) -> None:
        seit = self._range_since()
        self._stats = stats = self.store.stats(since=seit)
        self._zeige_zahlen()
        self._streak_label.setText(tr(
            "Aktuell {n} Tage · längste Serie {laengste} Tage",
            n=stats.streak, laengste=stats.longest_streak)
            + " · " + _diktierzeit_text(stats))
        self._calendar.set_data(stats.daily_counts or {})
        tage = _DIAGRAMM_TAGE[self._range]
        self._diagramm.zeige(self.store.wartezeit_je_tag(_time.time() - tage * 86400), tage)
        self._zeige_listen(seit)
        # Der feste Seed (`lifetime // 1000`) sorgt dafuer, dass der Vergleich nur
        # wechselt, wenn wirklich 1000 Woerter dazugekommen sind (F-B2/F-B3).
        lifetime = int(stats.lifetime_words or 0)
        self._local_label.setText(word_milestone(lifetime, rng=random.Random(lifetime // 1000)))

        # Wochentag-/Tageszeit-Satz erst ab einem Zeitraum, der ueberhaupt eine
        # Aussage zulaesst (F-B7): "Heute" hat nur einen Wochentag — die Aussage
        # waere eine Tautologie, kein Muster.
        range_days = self._range_days()
        zeigt_tageszeit = bool(stats.productive_daypart) and \
            (range_days is None or range_days >= 2)
        zeigt_wochentag = bool(stats.productive_weekday) and \
            (range_days is None or range_days >= 7)
        if zeigt_tageszeit or zeigt_wochentag:
            saetze = []
            if zeigt_tageszeit:
                zeit = _DAYPART_LABELS.get(stats.productive_daypart,
                                           stats.productive_daypart)
                saetze.append(tr("Du diktierst am meisten {zeit}.", zeit=tr(zeit)))
            if zeigt_wochentag:
                saetze.append(tr("Dein aktivster Wochentag ist {tag}.",
                                 tag=tr(stats.productive_weekday)))
            pattern_text = " ".join(saetze)
        elif stats.productive_daypart or stats.productive_weekday:
            # Genug Diktate insgesamt fuer ein Muster, aber der gewaehlte Zeitraum
            # ist zu kurz dafuer — ein anderer Grund als "noch nicht genug Diktate".
            pattern_text = tr("Für diesen Zeitraum noch kein verlässliches Muster — "
                              "ein längerer Zeitraum zeigt mehr.")
        else:
            pattern_text = tr(
                "Noch nicht genug Diktate für eine Auswertung — nach ein paar Tagen "
                "zeigen wir dir hier, wann du am produktivsten bist."
            )
        self._pattern_label.setText(pattern_text + self._commands_line())

        self._processing_label.setText(_processing_summary(stats))
        self._refresh_advice()
