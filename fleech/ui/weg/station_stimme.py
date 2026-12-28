"""Station Stimme: Taste, Mikrofon, Pille, Töne und Ruhe — als Sätze (Bauplan, Schritt 5).

Ersetzt die Zeilen von „Diktieren“, „Pille & Töne“ und „Ruhe & Spiele“, soweit sie zur
Stimme gehören. Die alten Seiten gibt es noch; beide zeigen denselben Stand, weil beide
beim Öffnen aus `settings` lesen (`refresh` hier, `settings/nachziehen.py` dort).
Gespeichert wird weiter über das `SettingsPanel`.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...i18n import N_, dezimal, tr
from ...usersettings import (
    OVERLAY_COMPACTNESS, apply_overlay_compactness, letzter_speicherfehler, overlay_compactness,
)
from ..settings.fusszeile import Fusszeile
from ..theme import BG, FS_WORT, TEXT, style_button
from .ausserdem import Ausserdem
from .bindung import Bindungen
from .masse import SCHMAL_UNTER
from .satz import HOECHSTBREITE, Satz
from .verzeichnis import EINSTELLUNGEN
from .wort import Auswahl

TITELSPALTE = 200
RAND, RAND_SCHMAL = 24, 16

PLAETZE = (("right_center", N_("rechts am Bildschirmrand")),
           ("left_center", N_("links am Bildschirmrand")),
           ("top_center", N_("oben am Bildschirmrand")),
           ("bottom_center", N_("unten am Bildschirmrand")))
# Nur gezeigt, wenn es gerade so ist: Wählen lässt sich das nicht, nur ziehen.
WEITERE_PLAETZE = {"custom": N_("wo du sie hingezogen hast"),
                   "bottom_right": N_("unten rechts in der Ecke")}


def sekunden(hundertstel: int) -> str:
    wert = hundertstel / 100
    if wert == 1:
        return tr("1 Sekunde")
    stellen = 0 if hundertstel % 100 == 0 else 1 if hundertstel % 10 == 0 else 2
    return tr("{n} Sekunden", n=dezimal(wert, stellen))


class Gruppe(QWidget):
    """Überschrift und ihre Sätze: nebeneinander, im schmalen Fenster untereinander."""

    def __init__(self, titel: str, teile: list[QWidget]):
        super().__init__()
        self._lay = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._titel = QLabel(titel)
        self._titel.setIndent(0)
        self._titel.setWordWrap(True)
        self._titel.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._titel.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_WORT}pt; font-weight: 600; padding-top: 8px;")
        spalte = QWidget()
        spalte.setMaximumWidth(HOECHSTBREITE)
        innen = QVBoxLayout(spalte)
        innen.setContentsMargins(0, 0, 0, 0)
        innen.setSpacing(4)
        for teil in teile:
            innen.addWidget(teil)
        innen.addStretch(1)
        self._lay.addWidget(self._titel)
        self._lay.addWidget(spalte, 1)
        self._lay.addStretch(0)

    def ordne(self, schmal: bool) -> None:
        self._lay.setDirection(QBoxLayout.TopToBottom if schmal else QBoxLayout.LeftToRight)
        self._lay.setSpacing(2 if schmal else 24)
        self._titel.setMinimumWidth(0 if schmal else TITELSPALTE)
        self._titel.setMaximumWidth(HOECHSTBREITE if schmal else TITELSPALTE)


class StationStimme(QWidget):
    seite_gewuenscht = Signal(str)       # Name einer der alten Einstellungsseiten

    def __init__(self, settings, panel):
        super().__init__()
        self.settings, self._panel = settings, panel
        self._saetze: dict[str, Satz] = {}
        self._schmal: bool | None = None
        self.setObjectName("stationStimme")
        self.setStyleSheet(f"QWidget#stationStimme, QWidget#stimmeInhalt {{ background: {BG}; }}")
        self.felder = Bindungen(settings, panel._hotkey_capture_guard, self)
        self.felder.geaendert.connect(self._nach_bedienung)

        self._gruppen = [self._taste(), self._mikrofon(), self._sprechen(), self._ruhe(),
                         self._woanders()]
        inhalt = QWidget()
        inhalt.setObjectName("stimmeInhalt")
        self._lay = QVBoxLayout(inhalt)
        self._lay.setSpacing(28)
        for gruppe in self._gruppen:
            self._lay.addWidget(gruppe)
        self._lay.addStretch(1)
        self.rollbereich = QScrollArea()
        self.rollbereich.setWidgetResizable(True)
        self.rollbereich.setFrameShape(QFrame.NoFrame)
        self.rollbereich.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rollbereich.setFocusPolicy(Qt.NoFocus)
        self.rollbereich.setWidget(inhalt)
        self._fuss = Fusszeile(self._erneut, mit_hinweis=False)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        aussen.addWidget(self.rollbereich, 1)
        aussen.addWidget(self._fuss)
        panel.pille_in_arbeit.connect(self._zeige_bearbeiten)
        self.refresh()
        self._ordne()

    # -- Aufbau ------------------------------------------------------------------------

    def _satz(self, schluessel: str, **woerter: QWidget) -> Satz:
        satz = self._saetze[schluessel] = Satz(tr(EINSTELLUNGEN[schluessel].satz), woerter)
        return satz

    def _haken(self, schluessel: str, **woerter: QWidget) -> Satz:
        satz = self._saetze[schluessel] = self.felder.haken(schluessel, woerter)
        return satz

    @staticmethod
    def _knopf(text: str, tat) -> QPushButton:
        knopf = style_button(QPushButton(text.replace("&", "&&")))   # „&“ wäre ein Kürzel
        knopf.clicked.connect(tat)               # gebundene Methode, kein Lambda
        return knopf

    def _taste(self) -> Gruppe:
        f = self.felder
        self.taste = f.taste("recording.hotkey", tr("Diktiertaste"))
        modus = f.auswahl("recording.mode", tr("Bedienmodus"), [
            ("hold", tr("halten"), tr("Taste halten = aufnehmen, loslassen = fertig.")),
            ("toggle", tr("umschalten"), tr("Einmal drücken = Start, nochmal = fertig.")),
            ("nudge", tr("anstupsen"), tr("Einmal drücken = Start. Hörst du auf zu reden, "
                                          "ist das Diktat fertig."))])
        self.pause = f.taste("recording.pause_hotkey", tr("Pause"))
        stille = f.regler("freihand.stille_s", tr("Sprechpause bis Ende"), 100, 400, sekunden, 50)
        return Gruppe(tr("Taste"), [
            self._satz("taste", taste=self.taste, modus=modus),
            Ausserdem(tr("Pause, Sprechpause beim Anstupsen"), [
                self._satz("pause", pause=self.pause),
                self._satz("sprechpause", stille=stille)])])

    def _mikrofon(self) -> Gruppe:
        f = self.felder
        self.mikrofon = f.auswahl("recording.microphone", tr("Mikrofon"), self._mikrofone(()),
                                  "microphone")
        self.mikrofon.oeffnet.connect(self._lies_mikrofone)
        return Gruppe(tr("Mikrofon"), [
            self._satz("mikrofon", mikrofon=self.mikrofon),
            Ausserdem(tr("gesperrte Geräte"), [
                f.textfeld("gesperrt", "\n", "CABLE Output\nVoicemeeter", "microphone")])])

    @staticmethod
    def _mikrofone(namen) -> list:
        return [(None, tr("das Standardmikrofon des Systems"))] + [(n, n) for n in namen]

    def _lies_mikrofone(self) -> None:
        # Erst beim Aufklappen: So steht auch ein eben eingestecktes Mikrofon da.
        self.mikrofon.setze_optionen(self._mikrofone(self._panel._list_microphones()))

    def _sprechen(self) -> Gruppe:
        f = self.felder
        fokus = f.auswahl("audio_focus.mode", tr("Fokus-Modus"), [
            ("soft_duck", tr("leiser"), tr("Andere Apps werden beim Aufnehmen leiser gestellt.")),
            ("hard_focus", tr("viel leiser"),
             tr("Nur noch ein Drittel der eingestellten Lautstärke.")),
            ("pure_mic", tr("so laut, wie sie sind"),
             tr("Andere Apps bleiben unverändert laut."))])
        rest = f.regler("audio_focus.duck_level", tr("Restlautstärke anderer Apps"), 0, 100)
        self.wann = f.auswahl("overlay.visibility", tr("Sichtbarkeit der Pille"), [
            ("during_activity", tr("nur beim Diktieren")),
            ("auto_hide", tr("beim Diktieren und kurz danach")),
            ("always", tr("immer")), ("off", tr("nie"))])
        # Den Platz setzt die Pille selbst (sie kennt den Bildschirm), nicht `Bindungen`.
        self.platz = Auswahl(tr("Position der Pille"), [], None)
        self.platz.gewaehlt.connect(self._platz_gewaehlt)
        groesse = f.auswahl("overlay.size", tr("Größe der Pille"), [
            ("compact", tr("klein")), ("normal", tr("normal")), ("large", tr("groß"))])
        laut = f.regler("sounds.volume", tr("Lautstärke der Töne"), 0, 100)
        klang = f.auswahl("sounds.preset", tr("Klangstil"), [
            ("warm", tr("warm")), ("chimes", tr("klassisch")), ("click", tr("knapp"))])
        einzeln = {"start": f.hakenwort("sounds.start", tr("Start")),
                   "stopp": f.hakenwort("sounds.stop", tr("Stopp")),
                   "eingefuegt": f.hakenwort("sounds.commit", tr("Eingefügt")),
                   "fehler": f.hakenwort("sounds.error", tr("Fehler"))}
        return Gruppe(tr("Während du sprichst"), [
            self._satz("andere_apps", fokus=fokus, rest=rest),
            self._satz("pille", wann=self.wann, platz=self.platz, groesse=groesse),
            Ausserdem(tr("Pille selbst hinziehen, Bildschirm, Text darüber, Durchklicken, "
                         "Aussehen"), self._pille_genauer()),
            self._haken("toene", laut=laut, klang=klang),
            Ausserdem(tr("einzelne Töne, Ton testen"), [
                self._satz("einzelne_toene", **einzeln),
                Satz("{testen}", {"testen": self._knopf(tr("Ton testen"), self._teste_ton)})])])

    def _pille_genauer(self) -> list[QWidget]:
        f = self.felder
        self.bearbeiten = self._knopf(tr("Pille bearbeiten"), self._bearbeite_pille)
        zurueck = self._knopf(tr("Position zurücksetzen"), self._setze_pille_zurueck)
        dauer = f.regler("overlay.auto_hide_seconds", tr("Dauer der Pille danach"), 50, 6000,
                         sekunden, 50)
        deckkraft = f.regler("overlay.opacity", tr("Deckkraft der Pille"), 20, 100)
        # Eine Stufe steht für vier Felder; welche gilt, sagt `overlay_compactness`.
        self.rand = Auswahl(tr("Innenabstand der Pille"),
                            [(stufe, tr(text).lower()) for stufe, text in OVERLAY_COMPACTNESS], None)
        self.rand.gewaehlt.connect(self._rand_gewaehlt)
        knoepfe = f.auswahl("overlay.separate_islands", tr("Knöpfe der Pille"), [
            (True, tr("daneben"), tr("Eigener Hintergrund (getrennte Inseln)")),
            (False, tr("in der Pille"), tr("In einer durchgehenden Pille"))])
        pegel = f.regler("overlay.level_gain", tr("Pegel-Empfindlichkeit"), 20, 300)
        return [Satz("{bearbeiten} {zurueck}", {"bearbeiten": self.bearbeiten,
                                                "zurueck": zurueck}),
                self._satz("pille_dauer", dauer=dauer),
                self._haken("pille_bildschirm"), self._haken("pille_text"),
                self._haken("pille_klicks"),
                self._satz("pille_aussehen", deckkraft=deckkraft, rand=self.rand,
                           knoepfe=knoepfe),
                self._satz("pille_pegel", pegel=pegel)]

    def _ruhe(self) -> Gruppe:
        f = self.felder
        # „compact“ aus älteren Versionen wirkt genau wie „nur beim Diktieren“.
        spielpille = f.auswahl("focus.gaming_overlay", tr("Pille im Spiel"), [
            ("activity_only", tr("nur beim Diktieren")), ("hidden", tr("nicht")),
            ("unchanged", tr("wie sonst"))],
            lesen=lambda v: "activity_only" if v == "compact" else v)
        spiellaut = f.regler("focus.gaming_sound_factor", tr("Fleech-eigene Töne im Spiel"), 0, 100)
        return Gruppe(tr("Spiele und Ruhe"), [
            self._haken("spiele", spielpille=spielpille, spiellaut=spiellaut),
            self._haken("nicht_stoeren"),
            Ausserdem(tr("Ausnahmen für Spiele, Töne bei „Nicht stören“, Ton bei Wichtigem"), [
                f.textfeld("kein_spiel", ",", "mpv.exe, vlc.exe"),
                self._haken("stumm"), self._haken("wichtiger_ton")])])

    def _woanders(self) -> Gruppe:
        """Bis die Stationen Wörter und Format stehen: Hier hätte man das bisher gesucht."""
        return Gruppe(tr("Steht noch woanders"), [Satz(
            tr("Diktiersprache, Spracherkennung und weitere Tasten stehen unter {diktieren}, "
               "Benachrichtigungen von Windows unter {ruhe}."),
            {"diktieren": self._knopf(tr("Diktieren"), self._zu_diktieren),
             "ruhe": self._knopf(tr("Ruhe & Spiele"), self._zu_ruhe)})])

    # -- Anzeigen ----------------------------------------------------------------------

    def refresh(self) -> None:
        """Den gespeicherten Stand zeigen: Tray, Einführung und alte Seiten ändern ihn auch."""
        self.felder.lade()
        o = self.settings.overlay
        optionen = [(k, tr(text)) for k, text in PLAETZE]
        if o.position in WEITERE_PLAETZE:
            optionen.append((o.position, tr(WEITERE_PLAETZE[o.position])))
        self.platz.setze_optionen(optionen)
        self.platz.setze(o.position or "right_center")
        self.rand.setze(overlay_compactness(o))
        self._passe_saetze_an()

    def _passe_saetze_an(self) -> None:
        """Satzbau für Werte, mit denen der gewöhnliche Satz holpert."""
        s = self.settings
        fassungen = {
            "taste": "" if s.recording.hotkey else tr("Zum Diktieren {taste}."),
            "pause": "" if s.recording.pause_hotkey else tr("Pause und weiter: {pause}."),
            "andere_apps": {
                "pure_mic": tr("Andere Apps bleiben {fokus}."),
                "hard_focus": tr("Andere Apps werden {fokus}, auf ein Drittel von {rest}."),
            }.get(s.audio_focus.mode, ""),
            "pille": tr("Die Pille erscheint {wann}.") if s.overlay.visibility == "off" else "",
        }
        for schluessel, text in fassungen.items():
            self._saetze[schluessel].setze_text(text or tr(EINSTELLUNGEN[schluessel].satz))

    def _zeige_bearbeiten(self, laeuft: bool) -> None:
        self.bearbeiten.setText(tr("Fertig – Position speichern") if laeuft
                                else tr("Pille bearbeiten"))
        self.refresh()

    # -- Bedienen -----------------------------------------------------------------------

    def _speichere(self, abschnitt: str) -> None:
        self._panel.uebernimm(abschnitt)
        self._melde_speichern()

    def _melde_speichern(self) -> None:
        gescheitert = self._panel._fuss.zeigt_fehler()
        self._fuss.melde(not gescheitert, letzter_speicherfehler() if gescheitert else None)

    def _erneut(self) -> None:
        self._panel._save_now()
        self._melde_speichern()

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        self._speichere(abschnitt)
        if feld.endswith("hotkey"):
            self.felder.lade()           # die Warnung „bereits belegt“ steht an beiden Tasten
        self._passe_saetze_an()

    def _platz_gewaehlt(self, platz: str) -> None:
        self._panel._overlay_hooks.get("apply_preset", _nichts)(platz)
        self.refresh()

    def _rand_gewaehlt(self, stufe: str) -> None:
        apply_overlay_compactness(self.settings.overlay, stufe)
        self._speichere("overlay")

    def _bearbeite_pille(self) -> None:
        self._panel._on_overlay_edit_clicked()

    def _setze_pille_zurueck(self) -> None:
        self._panel._overlay_hooks.get("reset", _nichts)()
        self.refresh()

    def _teste_ton(self) -> None:
        self._panel._test_hooks.get("sound", _nichts)()

    def _zu_diktieren(self) -> None:
        self.seite_gewuenscht.emit("Diktieren")

    def _zu_ruhe(self) -> None:
        self.seite_gewuenscht.emit("Ruhe & Spiele")

    def commit(self) -> None:
        """Offene Textfelder festschreiben (Seite verlassen, Fenster schließen)."""
        self.felder.schreibe_offenes()

    # -- Qt -----------------------------------------------------------------------------

    def _ordne(self) -> None:
        schmal = self.width() < SCHMAL_UNTER
        if schmal == self._schmal:
            return
        self._schmal = schmal
        rand = RAND_SCHMAL if schmal else RAND
        self._lay.setContentsMargins(rand, 10, rand, 24)
        self._lay.setSpacing(18 if schmal else 28)
        for gruppe in self._gruppen:
            gruppe.ordne(schmal)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # Aus dem Tray lässt sich die Pille abschalten, während das Fenster offen ist.
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and self.isVisible():
            self.refresh()


def _nichts(*_werte) -> None:
    """Ersatz, wenn die App keinen Rückruf anbietet (Tests)."""
