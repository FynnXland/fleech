"""Die Statistik (Bauplan, Schritt 8): eine Antwort in Sätzen, darunter, woran sie liegt.

Offen steht, was zu etwas führt: Wartezeit, wo es hakte, Vorschläge. Der Rest ist zugeklappt.
Gerechnet wird im Hintergrund. Wer den Zeitraum wechselt, bekommt nie die Antwort auf die
vorige Frage, und beim Nachrechnen bleibt stehen, was dasteht.

Kennt weder Fenster noch andere Seiten: `einstellung_gewuenscht` und `diktate_gewuenscht`
führt das Hauptfenster aus.
"""

from __future__ import annotations

import html
import logging
from functools import partial

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ... import auswertung
from ...gruende import anzeige, kurzform
from ...i18n import dezimal, tr
from ...profiles import anzeigename
from ..anzeigetext import ganzzahl
from .verlaufbestand import bestand_zeile
from .wartezeitdiagramm import WartezeitDiagramm
from ..hintergrund import Hintergrund
from ..theme import BG, FS_WORT_GROSS
from ..widgets import StreakCalendar
from . import statistiksaetze as saetze
from .ausserdem import Ausserdem
from .hakstellen import ABHILFE
from .knopf import Knopf
from .leerstand import Leerstand
from .masse import SCHMAL_UNTER
from .satz import Satz
from .satzseite import RAND, RAND_SCHMAL, Warnzeile
from .statistikteile import Abschnitt, Reihen, Zeile, Zeitband, balkenzeile, nebentext, text
from .tempo import belegung_satz
from .vorschlaege import Vorschlaege, mal
from .wort import Regler
from .zeitraumwahl import Zeitraumwahl

log = logging.getLogger(__name__)

BREITE = 960
_LANGSAM = 300           # ms, danach steht da, dass gerechnet wird
_GRUENDE = 5             # so viele stehen offen da
_LISTE = 6


class SeiteStatistik(QWidget):
    geaendert = Signal()                         # neuer Zeitraum oder neue Zahlen
    einstellung_gewuenscht = Signal(str, str)    # Schlüssel im Verzeichnis, Name des Worts
    diktate_gewuenscht = Signal(str, str)        # Grund, Zeitraum

    def __init__(self, store, settings, on_add_rule=None, kontext_fn=None,
                 gibt_es=None):
        """`gibt_es(schluessel)`: Steht diese Einstellung gerade da? Sonst fehlt der Knopf."""
        super().__init__()
        self.store, self._settings = store, settings
        self._kontext_fn, self._gibt_es = kontext_fn, gibt_es
        self.stand: auswertung.Auswertung | None = None
        self._nummer = 0                 # der letzten Frage; ältere Antworten verfallen
        self._offen = False              # wartet, bis die laufende fertig ist
        self._schmal: bool | None = None
        self._bote, self._messung = Hintergrund(), Hintergrund()
        self._bote.da.connect(self._gerechnet)
        self._messung.da.connect(self._gemessen)
        self._langsam = QTimer(self)
        self._langsam.setSingleShot(True)
        self._langsam.setInterval(_LANGSAM)
        self._langsam.timeout.connect(self._zeige_warten)

        self.setObjectName("statistik")
        self.setStyleSheet(f"QWidget#statistik, QWidget#statistikInhalt {{ background: {BG}; }}")
        self.wahl = Zeitraumwahl()       # steht in der Kopfzeile
        self.wahl.setze(self.zeitraum())
        self.wahl.gewaehlt.connect(self.setze_zeitraum)
        self._baue(on_add_rule)
        self._zeige_nur(None)
        self._ordne()

    # -- Aufbau -------------------------------------------------------------------------------

    def _baue(self, on_add_rule) -> None:
        self.antwort = text(pt=FS_WORT_GROSS)
        self.antwort.setTextFormat(Qt.RichText)
        self.grundlage = nebentext()
        self.grundlage.setContentsMargins(0, 6, 0, 0)
        self.aus = Satz(tr("Der Verlauf ist ausgeschaltet, neue Diktate kommen hier nicht dazu. "
                           "{knopf}"), {"knopf": self._einschalter()})
        self.zeitband, self.zeitgrundlage = Zeitband(), nebentext()
        self.zeit = Abschnitt(tr("Wo die Zeit bleibt"), [self.zeitband, self.zeitgrundlage])
        self.warnung, self.gruende, self.weitere = Warnzeile(), Reihen(), Reihen()
        self.hakte = Abschnitt(tr("Wo es hakte"), [self.warnung, self.gruende, self.weitere])
        self.vorschlaege = Vorschlaege(self._settings, on_add_rule)
        self.vorschlag = Abschnitt(tr("Vorschläge"), [self.vorschlaege])
        self.diagramm, self.tageserklaerung = WartezeitDiagramm(), nebentext()
        self.tageswerte = nebentext()
        self.tage = Abschnitt(tr("Wartezeit je Tag"), [
            self.tageserklaerung, self.diagramm,
            Ausserdem(tr("Die Werte als Liste"), [self.tageswerte])])
        self.gesprochen, self.buch = text(), nebentext()
        self.tempo = Regler(tr("Tipptempo in Wörtern pro Minute"), self._tipptempo(), 10, 150,
                            str, schritt=5)
        self.tempo.verstellt.connect(self._tipptempo_geaendert)
        self.gespart = Satz("{tempo}", {"tempo": self.tempo})
        self.sprechen = Abschnitt(tr("Was du gesprochen hast"),
                                  [self.gesprochen, self.gespart, self.buch])
        self.mehr = self._baue_mehr()

        self._teile = [self.aus, self.antwort, self.grundlage, self.zeit, self.hakte,
                       self.vorschlag, self.tage, self.sprechen, self.mehr]
        spalte = QWidget()
        spalte.setMaximumWidth(BREITE)
        kasten = QVBoxLayout(spalte)
        kasten.setContentsMargins(0, 0, 0, 0)
        kasten.setSpacing(0)
        for teil in self._teile:
            kasten.addWidget(teil)
        kasten.addStretch(1)
        self._kasten = kasten
        self._meldung: QWidget | None = None
        inhalt = QWidget()
        inhalt.setObjectName("statistikInhalt")
        self._lay = QHBoxLayout(inhalt)
        self._lay.addWidget(spalte, 1)
        self._lay.addStretch(0)
        self.rollbereich = QScrollArea()
        self.rollbereich.setWidgetResizable(True)
        self.rollbereich.setFrameShape(QFrame.NoFrame)
        self.rollbereich.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rollbereich.setFocusPolicy(Qt.NoFocus)
        self.rollbereich.setWidget(inhalt)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.addWidget(self.rollbereich)

    def _baue_mehr(self) -> Ausserdem:
        self.formate, self.apps, self.modelle = Reihen(), Reihen(), Reihen()
        self.verarbeitung, self.serientext, self.muster = nebentext(), text(), text()
        self.kalender = StreakCalendar()
        self.kalender.setAccessibleName(tr("Diktate je Tag, letzte 14 Wochen"))
        self.kalendertext = nebentext()
        self.speicher, self.bestand = nebentext(tr("Belegung wird gemessen …")), nebentext()
        self.serie = Abschnitt(tr("Serie"), [self.serientext, self.kalender, self.kalendertext], 24)
        mehr = Ausserdem(tr("Formate, Apps, Tempo je KI-Modell, Serie, Muster, Speicher"), [
            Abschnitt(tr("Formate"), [self.formate], 24),
            Abschnitt(tr("Apps"), [self.apps], 24),
            Abschnitt(tr("Tempo je KI-Modell"), [
                nebentext(tr("Der mittlere Wert der KI-Zeit, ohne Diktate, bei denen sie erst "
                             "geladen werden musste.")), self.modelle, self.verarbeitung], 24),
            self.serie,
            Abschnitt(tr("Deine Muster"), [self.muster], 24),
            Abschnitt(tr("Speicher"), [self.speicher, self.bestand], 24)])
        mehr.zeile.clicked.connect(self._miss)
        return mehr

    def _einschalter(self) -> Knopf:
        knopf = Knopf(tr("Verlauf einschalten …"), "", "rahmen")
        knopf.clicked.connect(self._zum_verlauf)
        return knopf

    # -- Zeitraum -----------------------------------------------------------------------------

    def zeitraum(self) -> str:
        gemerkt = self._settings.interface.insights_range
        return gemerkt if gemerkt in auswertung.TAGE else "all"

    def setze_zeitraum(self, zeitraum: str) -> None:
        if zeitraum == self.zeitraum():
            return
        self._settings.interface.insights_range = zeitraum
        self._settings.save()
        self.refresh()
        self.rollbereich.verticalScrollBar().setValue(0)

    def bandangaben(self) -> dict:
        """Was das Band über den Zeitraum sagt; leer, solange die Zahlen nicht dazu passen."""
        passt = self.stand is not None and self.stand.zeitraum == self.zeitraum()
        return saetze.bandangaben(self.stand if passt else None)

    # -- Rechnen ------------------------------------------------------------------------------

    def refresh(self) -> None:
        self._nummer += 1
        self.wahl.setze(self.zeitraum())
        if self.stand is None or self.stand.zeitraum != self.zeitraum():
            self._langsam.start()
            self.geaendert.emit()
        self._schick()

    def _schick(self) -> None:
        frage = partial(_rechne, self.store, self._nummer, self.zeitraum(), self._kontext_fn)
        self._offen = not self._bote.starte(frage, "fleech-statistik")

    def _gerechnet(self, ergebnis: tuple) -> None:
        if self._offen:
            self._schick()
        nummer, stand = ergebnis
        if nummer != self._nummer:
            return
        self._langsam.stop()
        if stand is None:
            self._zeige_fehler()
            return
        self.stand = stand
        self._zeige()
        self.geaendert.emit()

    # -- Zeigen -------------------------------------------------------------------------------

    def _zeige_nur(self, meldung: QWidget | None) -> None:
        """Statt der Zahlen eine Meldung; None = weder noch."""
        if self._meldung is not None:
            self._kasten.removeWidget(self._meldung)
            self._meldung.setHidden(True)
            self._meldung.deleteLater()
        self._meldung = meldung
        for teil in self._teile:
            teil.setHidden(True)
        if meldung is not None:
            self._kasten.insertWidget(0, meldung)
            meldung.setHidden(False)
            if isinstance(meldung, Leerstand):
                meldung.layout().setContentsMargins(0, 0, 0, 0)

    def _zeige_warten(self) -> None:
        self._zeige_nur(nebentext(tr("Wird gerechnet …")))

    def _zeige_fehler(self) -> None:
        """Alte Zahlen stehen zu lassen, hieße, sie für neue auszugeben."""
        self.stand = None
        leer = Leerstand(tr("Der Verlauf ließ sich nicht lesen."),
                         tr("Deshalb gibt es gerade keine Zahlen. Gelöscht ist nichts. Was "
                            "schiefging, steht im Protokoll."), tr("Noch einmal versuchen"))
        leer.getan.connect(self.refresh)
        self._zeige_nur(leer)
        self.geaendert.emit()

    def _zeige_leer(self) -> None:
        if self._settings.general.save_history:
            leer = Leerstand(tr("Noch gibt es nichts auszuwerten."),
                             tr("Nach dem ersten Diktat steht hier, wie schnell dein Text da ist "
                                "und wo es hakt."))
        else:
            leer = Leerstand(tr("Der Verlauf ist ausgeschaltet."),
                             tr("Die Statistik rechnet nur mit Diktaten, die Fleech behält. "
                                "Eingeschaltet liegen sie nur auf diesem Rechner, verschlüsselt."),
                             tr("Verlauf einschalten …"))
            leer.getan.connect(self._zum_verlauf)
        self._zeige_nur(leer)

    def _zeige(self) -> None:
        a = self.stand
        if not a.stats.daily_counts:             # über alle Zeiten kein einziges
            self._zeige_leer()
            return
        self._zeige_nur(None)
        an = self._settings.general.save_history
        self.aus.setHidden(an)
        self.antwort.setContentsMargins(0, 0 if an else 16, 0, 0)
        satz, werte = saetze.antwort(a)
        self.antwort.setText(html.escape(satz).format(
            **{k: f"<span style='font-weight:600'>{html.escape(w)}</span>"
               for k, w in werte.items()}))
        self.antwort.setAccessibleName(satz.format(**werte))
        self.antwort.setHidden(False)
        self._setze(self.grundlage, saetze.grundlage(a))
        self._zeige_zeit(a)
        self._zeige_haken(a)
        self.vorschlaege.zeige(a.varianten, a.korrekturen)
        self.vorschlag.setHidden(self.vorschlaege.leer())
        self._zeige_tage(a)
        self._zeige_sprechen(a)
        self._zeige_mehr(a)
        self.mehr.setHidden(False)
        self._ordne_zeilen()

    @staticmethod
    def _setze(feld, inhalt: str) -> None:
        feld.setText(inhalt)
        feld.setHidden(not inhalt)

    def _zeige_zeit(self, a) -> None:
        schritte = saetze.zeitschritte(a)
        self.zeit.setHidden(not schritte)
        self.zeitband.setze(schritte)
        self.zeitgrundlage.setText(saetze.zeitgrundlage(a))

    def _zeige_haken(self, a) -> None:
        warnung = saetze.trendwarnung(a.trend)
        self.warnung.setze(warnung)
        self.hakte.setHidden(not a.werte.haken and not warnung)
        geht = {h.einstellung: self._gibt_es is None or self._gibt_es(h.einstellung)
                for h in (ABHILFE.get(g) for g, _n in a.werte.haken) if h is not None}
        zeilen = [self._hakzeile(g, n, geht) for g, n in a.werte.haken]
        self.gruende.setze(zeilen[:_GRUENDE])
        rest = a.werte.haken[_GRUENDE:]
        offen = any(isinstance(w, Ausserdem) and w.offen() for w in self.weitere.zeilen)
        self.weitere.setze([Ausserdem(", ".join(f"{kurzform(g)} {mal(n)}" for g, n in rest),
                                      zeilen[_GRUENDE:])] if rest else [])
        if rest and offen:
            self.weitere.zeilen[0].oeffne()

    def _hakzeile(self, grund: str, anzahl: int, geht: dict) -> Zeile:
        satz = anzeige(grund)
        satz = satz[:1].upper() + satz[1:]
        zeigen = Knopf(tr("Diktate zeigen"), "", "leise")
        zeigen.setProperty("grund", grund)       # am Knopf statt in einem Lambda (Zyklus)
        zeigen.setAccessibleName(tr("{name}: {wert}", name=tr("Diktate zeigen"), wert=satz))
        zeigen.clicked.connect(self._zeige_diktate)
        knoepfe = [zeigen]
        abhilfe = ABHILFE.get(grund)
        if abhilfe is not None and geht[abhilfe.einstellung]:
            knopf = Knopf(tr(abhilfe.knopf), "", "rahmen")
            knopf.setProperty("grund", grund)
            knopf.setAccessibleDescription(satz)
            knopf.clicked.connect(self._zur_einstellung)
            knoepfe.append(knopf)
        return Zeile(mal(anzahl), satz + ("" if satz.endswith(")") else "."), knoepfe)

    def _zeige_tage(self, a) -> None:
        self.tage.setHidden(not a.werte.tage)
        self.diagramm.zeige(a.werte.tage, auswertung.DIAGRAMMTAGE[a.zeitraum])
        self.tageserklaerung.setText(saetze.tageserklaerung(a))
        self.tageswerte.setText("\n".join(saetze.tageswert(w) for w in reversed(a.werte.tage)))

    def _zeige_sprechen(self, a) -> None:
        self.sprechen.setHidden(not a.stats.total_dictations)
        self.gesprochen.setText(" ".join(saetze.gesprochen(a)))
        self.tempo.setze(self._tipptempo())
        self.gespart.setze_text(saetze.ersparnis(a, self._tipptempo()))
        self.gespart.setHidden(not a.diktate)
        self._setze(self.buch, saetze.buchvergleich(a))

    def _zeige_mehr(self, a) -> None:
        formate = dict(a.formate)
        ohne = formate.pop("", 0)                # liefen mit den allgemeinen Vorgaben
        if ohne:
            formate["Standard"] = formate.get("Standard", 0) + ohne
        rang = sorted(formate.items(), key=lambda e: -e[1])
        self._liste(self.formate, [(anzeigename(n), z / rang[0][1], f"{ganzzahl(z)}×")
                                   for n, z in rang])
        self._liste(self.apps, [(app.removesuffix(".exe"), teil, f"{saetze.woerter(w)}, "
                                 + tr("{n} %", n=round(teil * 100)))
                                for app, w, teil in a.stats.app_usage or []])
        modelle = a.werte.modelle[:_LISTE]
        langsam = max((m.median_ms for m in modelle), default=1) or 1
        self._liste(self.modelle, [
            (f"{m.modell} ({ganzzahl(m.diktate)})", m.median_ms / langsam,
             dezimal(m.median_ms / 1000, 2) + " s") for m in modelle])
        self._setze(self.verarbeitung, saetze.verarbeitung(a.stats))
        self.kalender.set_data(a.stats.daily_counts)
        self.kalendertext.setText(saetze.kalendertext(a.stats.daily_counts))
        self.serientext.setText(saetze.serie(a.stats))
        self.muster.setText(saetze.muster(a))
        self.bestand.setText(bestand_zeile(a.bestand, self._settings.general.verlauf_tage))

    def _liste(self, reihen: Reihen, zeilen: list) -> None:
        """Die ersten offen, der Rest hinter „Außerdem“."""
        rest = [balkenzeile(*z) for z in zeilen[_LISTE:]]
        offen = any(isinstance(w, Ausserdem) and w.offen() for w in reihen.zeilen)
        reihen.setze([balkenzeile(*z) for z in zeilen[:_LISTE]]
                     + ([Ausserdem(tr("{n} weitere", n=len(rest)), rest)] if rest else [])
                     or [nebentext(tr("In diesem Zeitraum gibt es dazu keine Werte."))])
        if rest and offen:
            reihen.zeilen[-1].oeffne()

    def _miss(self) -> None:
        if self.mehr.offen():
            from ...speicherbedarf import messe

            self._messung.starte(messe, "fleech-speicher")

    def _gemessen(self, stand) -> None:
        self.speicher.setText(belegung_satz(stand))

    # -- Bedienen -----------------------------------------------------------------------------

    def _tipptempo(self) -> int:
        return int(self._settings.interface.tipptempo or 40)

    def _tipptempo_geaendert(self, wert: int) -> None:
        self._settings.interface.tipptempo = int(wert)
        self._settings.save()
        self.gespart.setze_text(saetze.ersparnis(self.stand, wert))

    def _zeige_diktate(self) -> None:
        self.diktate_gewuenscht.emit(str(self.sender().property("grund")), self.zeitraum())

    def _zur_einstellung(self) -> None:
        abhilfe = ABHILFE[str(self.sender().property("grund"))]
        self.einstellung_gewuenscht.emit(abhilfe.einstellung, tr(abhilfe.wort))

    def _zum_verlauf(self) -> None:
        self.einstellung_gewuenscht.emit("verlauf", "")

    # -- Größe --------------------------------------------------------------------------------

    def _ordne(self) -> None:
        schmal = self.width() < SCHMAL_UNTER
        if schmal == self._schmal:
            return
        self._schmal = schmal
        rand = RAND_SCHMAL if schmal else RAND
        self._lay.setContentsMargins(rand, 18, rand, 24)
        luft = 24 if schmal else 32
        for teil in (self.zeit, self.hakte, self.vorschlag, self.tage, self.sprechen):
            teil.kasten.setContentsMargins(0, luft, 0, 0)
        self.mehr.layout().setContentsMargins(0, luft // 2, 0, 0)
        self._ordne_zeilen()

    def _ordne_zeilen(self) -> None:
        for zeile in self.hakte.findChildren(Zeile):
            zeile.ordne(self._schmal)
        self.vorschlaege.ordne(self._schmal)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne()


def _rechne(store, nummer: int, zeitraum: str, kontext_fn) -> tuple:
    """Läuft im Hintergrund und kommt immer zurück, sonst wartete die nächste Frage ewig."""
    try:
        return nummer, auswertung.lies(store, zeitraum, kontext_fn)
    except Exception:
        log.exception("Statistik nicht berechenbar.")
        return nummer, None
