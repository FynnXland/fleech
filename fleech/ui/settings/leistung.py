"""Seite „Leistung": wie schnell Fleech antwortet und wie viel Speicher es dafuer haelt.

Neu in 7.0. Die Warmhaltung der KI stand bis dahin als „smart" und „Im Leerlauf entladen
nach" unter „Mehr Optionen", obwohl sie entscheidet, ob ein Diktat sofort oder nach
Sekunden da ist. Jetzt drei Stufen mit ihrem Preis, darunter die gemessene Belegung und
warum die KI zuletzt freigegeben wurde.
"""

from __future__ import annotations

import datetime as _dt
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QLabel, QPushButton, QRadioButton,
    QVBoxLayout, QWidget,
)

from ...i18n import dezimal, tr
from ..theme import (
    ACCENT, AKZENT_FLAECHE, BORDER_HAIRLINE, FONT_MONO, FS_KLEIN, FS_TEXT,
    FS_UNTERTITEL, MUTED, RADIUS_GROSS, TEXT, TEXT_2, style_button,
)
from ..umbruch import Umbruch
from ..widgets import UsageBar, radio_qss
from .common import hint
from .mehr import angleichen, bereich

IMMER, AUSGEWOGEN, SPARSAM = "immer", "ausgewogen", "sparsam"
SPARSAM_MIN, AUSGEWOGEN_MIN = 3, 30


def stufe(advanced) -> str:
    """Die Stufe zu den gespeicherten Werten; "" = von Hand auf „kein Warmhalten"."""
    if advanced.llm_keep_warm == "always":
        return IMMER
    if advanced.llm_keep_warm != "smart":
        return ""
    return SPARSAM if int(advanced.llm_idle_unload_minutes) <= SPARSAM_MIN else AUSGEWOGEN


def setze_stufe(advanced, wahl: str) -> None:
    advanced.llm_keep_warm = "always" if wahl == IMMER else "smart"
    if wahl != IMMER:
        advanced.llm_idle_unload_minutes = SPARSAM_MIN if wahl == SPARSAM else AUSGEWOGEN_MIN


def gb(n: int | None) -> str:
    return tr("nicht messbar") if n is None else dezimal(n / 1024 ** 3, 1) + " GB"


def _titel(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {TEXT}; font-size: {FS_UNTERTITEL}pt; font-weight: 600;"
                      f" padding-top: 12px;")
    return lab


class _Karte(QFrame):
    """Eine Stufe: Radioknopf, was sie tut, was sie kostet. Die ganze Flaeche klickt."""

    def __init__(self, titel: str, satz: str, preis: str):
        super().__init__()
        self.setObjectName("stufe")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(5)
        self.knopf = QRadioButton(titel)
        self.knopf.setStyleSheet(radio_qss() + "QRadioButton { font-weight: 600; }")
        self.satz, self.preis = QLabel(satz), QLabel(preis)
        for lab, farbe, pt in ((self.satz, TEXT_2, FS_TEXT), (self.preis, MUTED, FS_KLEIN)):
            lab.setWordWrap(True)
            lab.setStyleSheet(f"color: {farbe}; font-size: {pt}pt;")
        lay.addWidget(self.knopf)
        lay.addWidget(self.satz)
        lay.addWidget(self.preis)
        lay.addStretch(1)
        self.knopf.toggled.connect(self._male)
        self._male(False)

    def _male(self, an: bool) -> None:
        self.setStyleSheet(
            f"QFrame#stufe {{ border: 1px solid {ACCENT if an else BORDER_HAIRLINE};"
            f"  border-radius: {RADIUS_GROSS}px;"
            f"  background: {AKZENT_FLAECHE if an else 'transparent'}; }}")

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.knopf.click()


class Bereitschaft(QWidget):
    """Die drei Stufen, nebeneinander oder untereinander."""

    gewaehlt = Signal(str)

    def __init__(self, advanced):
        super().__init__()
        self._advanced = advanced
        self._gitter = QGridLayout(self)
        self._gitter.setContentsMargins(0, 0, 0, 0)
        self._gitter.setSpacing(10)
        self.karten = {
            IMMER: _Karte(tr("Immer bereit"), tr("Die KI bleibt geladen. Jedes Diktat ist "
                                                 "gleich schnell."),
                          tr("Hält dauerhaft rund 3 GB Grafikspeicher, auch im Spiel.")),
            AUSGEWOGEN: _Karte(tr("Ausgewogen (empfohlen)"), "",
                               tr("Danach lädt die nächste Aufnahme sie neu, meist in 2–3 s, "
                                  "während du sprichst.")),
            SPARSAM: _Karte(tr("Sparsam"), tr("Gibt den Speicher schon nach 3 Minuten ohne "
                                              "Diktat frei, und bei Spielen."),
                            tr("Kurze Diktate nach einer Pause warten oft einige Sekunden.")),
        }
        self._gruppe = QButtonGroup(self)
        for schluessel, karte in self.karten.items():
            karte.knopf.setProperty("stufe", schluessel)
            self._gruppe.addButton(karte.knopf)
            karte.knopf.clicked.connect(self._geklickt)
        self._spalten = 0
        self._ordne(3)
        self.zeige()

    def zeige(self) -> None:
        """Karten auf den gespeicherten Stand — auch wenn „Mehr Optionen" ihn aenderte."""
        self.karten[AUSGEWOGEN].satz.setText(tr(
            "Gibt den Speicher nach {n} Minuten ohne Diktat frei, und bei Spielen.",
            n=max(SPARSAM_MIN + 1, int(self._advanced.llm_idle_unload_minutes))
            if stufe(self._advanced) == AUSGEWOGEN else AUSGEWOGEN_MIN))
        jetzt = stufe(self._advanced)
        self._gruppe.setExclusive(False)
        for schluessel, karte in self.karten.items():
            karte.knopf.setChecked(schluessel == jetzt)
        self._gruppe.setExclusive(True)

    def _geklickt(self) -> None:
        wahl = str(self.sender().property("stufe"))
        if wahl != stufe(self._advanced):
            setze_stufe(self._advanced, wahl)
            self.gewaehlt.emit(wahl)
        self.zeige()

    def _ordne(self, spalten: int) -> None:
        if spalten == self._spalten:
            return
        self._spalten = spalten
        for i, karte in enumerate(self.karten.values()):
            self._gitter.removeWidget(karte)
            self._gitter.addWidget(karte, i // spalten, i % spalten)
        for s in range(3):
            self._gitter.setColumnStretch(s, 1 if s < spalten else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne(3 if self.width() >= 560 else 1)


class _Bruecke(QObject):
    """Messwert aus dem Hintergrund-Thread in den GUI-Thread."""

    da = Signal(object)


class Belegung(QWidget):
    """„Gerade belegt": gemessen beim Anzeigen und auf Knopfdruck."""

    def __init__(self, messen=None):
        super().__init__()
        from ...speicherbedarf import messe

        self._messen = messen or messe
        self._bruecke = _Bruecke()
        self._bruecke.da.connect(self.zeige)
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setHorizontalSpacing(12)
        lay.setVerticalSpacing(8)
        self._zeilen = []
        for i, name in enumerate((tr("Spracherkennung"), tr("KI"))):
            lab = QLabel(name)
            lab.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt;")
            balken, wert = UsageBar(), QLabel("…")
            wert.setStyleSheet(
                f"color: {TEXT}; font-size: {FS_KLEIN}pt; font-family: '{FONT_MONO}';")
            wert.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(lab, i, 0)
            lay.addWidget(balken, i, 1)
            lay.addWidget(wert, i, 2)
            self._zeilen.append((balken, wert))
        lay.setColumnStretch(1, 1)
        self._satz = hint("")
        lay.addWidget(self._satz, 2, 0, 1, 3)
        neu = style_button(QPushButton(tr("Neu messen")), "ghost")
        neu.clicked.connect(self.messe)
        lay.addWidget(neu, 3, 0, Qt.AlignLeft)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.messe()

    def messe(self) -> None:
        bruecke, messen = self._bruecke, self._messen
        threading.Thread(target=lambda: bruecke.da.emit(messen()), daemon=True,
                         name="fleech-speicher").start()

    def zeige(self, stand) -> None:
        # Ohne Gesamtgroesse sagen die Balken nur, wer von beiden mehr belegt.
        bezug = stand.gpu_gesamt or max(stand.fleech_gpu or 0, stand.ki_gpu or 0) or 1
        for (balken, wert), n in zip(self._zeilen, (stand.fleech_gpu, stand.ki_gpu)):
            balken.setHidden(n is None)
            balken.set_share((n or 0) / bezug)
            wert.setText(gb(n))
        teile = []
        if stand.gpu_gesamt:
            teile.append(tr("Grafikspeicher, von {gesamt} insgesamt.", gesamt=gb(stand.gpu_gesamt)))
        elif stand.fleech_gpu is not None:
            teile.append(tr("Grafikspeicher."))
        teile.append(tr("Arbeitsspeicher: Fleech {a}, KI {b}.",
                        a=gb(stand.fleech_ram), b=gb(stand.ki_ram)))
        self._satz.setText(" ".join(teile))


class Freigaben(QWidget):
    """Wann und warum die KI zuletzt freigegeben wurde — mit „Das ist kein Spiel"."""

    def __init__(self, panel):
        super().__init__()
        self._panel = panel
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.zeige()

    def zeige(self) -> None:
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            w.setParent(None)
            w.deleteLater()
        holen = self._panel._leistung_hooks.get("freigaben")
        eintraege = list(holen())[-5:][::-1] if callable(holen) else []
        if not eintraege:
            self._lay.addWidget(hint(tr("Seit dem Start nicht freigegeben.")))
            return
        ausnahmen = {p.lower() for p in self._panel.settings.focus.gaming_exceptions}
        for wann, grund, prozess in eintraege:
            zeile = QWidget()
            reihe = Umbruch(zeile, 10, 4)
            zeit = QLabel(_dt.datetime.fromtimestamp(wann).strftime("%H:%M"))
            zeit.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;"
                               f" font-family: '{FONT_MONO}'; padding: 5px 0;")
            text = QLabel(grund)
            text.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt; padding: 4px 0;")
            reihe.addWidget(zeit)
            reihe.addWidget(text)
            if prozess and prozess.lower() in ausnahmen:
                reihe.addWidget(hint(tr("gilt nicht mehr als Spiel")))
            elif prozess:
                knopf = style_button(QPushButton(tr("Das ist kein Spiel")))
                knopf.setProperty("prozess", prozess)
                knopf.clicked.connect(self._kein_spiel)
                reihe.addWidget(knopf)
            self._lay.addWidget(zeile)

    def _kein_spiel(self) -> None:
        prozess = str(self.sender().property("prozess"))
        liste = self._panel.settings.focus.gaming_exceptions
        if prozess.lower() not in {p.lower() for p in liste}:
            liste.append(prozess)
            self._panel._changed("focus")
            feld = getattr(self._panel, "_ausnahmen_feld", None)
            if feld is not None:
                feld.setText(", ".join(liste))
        self.zeige()


def build(panel) -> None:
    s = panel.settings
    seite, form = panel._page()
    form.addRow(hint(tr("Wie schnell Fleech antwortet und wie viel Speicher es dafür hält.")))
    mehr = bereich(seite, form)
    form.addRow(_titel(tr("Bereitschaft der KI")))
    panel._bereitschaft = Bereitschaft(s.advanced)
    panel._bereitschaft.gewaehlt.connect(panel._bereitschaft_gewaehlt)
    form.addRow(panel._bereitschaft)
    form.addRow(hint(tr("Gilt für die lokale KI (Ollama). Bei einem Cloud-Anbieter oder „Ohne KI“ "
                        "wird nichts geladen.")))
    form.addRow(_titel(tr("Gerade belegt")))
    form.addRow(Belegung())
    form.addRow(_titel(tr("Zuletzt freigegeben")))
    form.addRow(Freigaben(panel))
    form.addRow(_titel(tr("Beim Sprechen")))
    panel._check(form, tr("Live-Vorschau in der Pille"), s.overlay.live_preview, "overlay",
                 lambda v: setattr(s.overlay, "live_preview", v),
                 tr("Zeigt beim Sprechen grob mit, was erkannt wird. Braucht ein zweites kleines "
                    "Modell, rund 0,5 GB Grafikspeicher."))

    panel._leerlauf_box = panel._combo(
        mehr, tr("Im Leerlauf entladen nach"),
        [(3, tr("3 Minuten")), (10, tr("10 Minuten")), (30, tr("30 Minuten (empfohlen)")),
         (45, tr("45 Minuten"))],
        int(s.advanced.llm_idle_unload_minutes), "warmhold",
        lambda v: setattr(s.advanced, "llm_idle_unload_minutes", int(v)),
        hint_text=tr("Feineinstellung für „Ausgewogen“ und „Sparsam“. „Immer bereit“ entlädt nie."))
    panel._leerlauf_box.currentIndexChanged.connect(lambda _i, b=panel._bereitschaft: b.zeige())
    panel._check(mehr, tr("Spracherkennung auf der Grafikkarte"), s.advanced.prefer_gpu,
                 "stt_device", lambda v: setattr(s.advanced, "prefer_gpu", v),
                 tr("Deutlich schneller. Aus = auf dem Prozessor rechnen."))
    angleichen(form, mehr)


def folgt(panel) -> None:
    """Nach dem Klick auf eine Stufe die Feineinstellung nachziehen, ohne neu zu melden."""
    box = getattr(panel, "_leerlauf_box", None)
    if box is None:
        return
    box.blockSignals(True)
    box.setCurrentIndex(max(0, box.findData(int(panel.settings.advanced.llm_idle_unload_minutes))))
    box.blockSignals(False)
