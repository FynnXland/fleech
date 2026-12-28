"""Station Stimme: Taste, Mikrofon, Pille, Töne und Ruhe — als Sätze (Bauplan, Schritt 5).

Ersetzt die Zeilen von „Diktieren“, „Pille & Töne“ und „Ruhe & Spiele“, soweit sie zur
Stimme gehören. Die alten Seiten gibt es noch; beide zeigen denselben Stand, weil beide
beim Öffnen aus `settings` lesen (`refresh` hier, `settings/nachziehen.py` dort).
Gespeichert wird weiter über das `SettingsPanel`.
"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ...i18n import N_, dezimal, tr
from ...usersettings import (
    OVERLAY_COMPACTNESS, apply_overlay_compactness, overlay_compactness,
)
from .ausserdem import Ausserdem
from .satz import Satz
from .satzseite import Gruppe, Satzseite
from .wort import Auswahl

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


class StationStimme(Satzseite):
    NAME = "stationStimme"

    def __init__(self, settings, panel):
        super().__init__(settings, panel)
        panel.pille_in_arbeit.connect(self._zeige_bearbeiten)

    # -- Aufbau ------------------------------------------------------------------------

    def baue(self) -> list[Gruppe]:
        return [self._taste(), self._mikrofon(), self._sprechen(), self._ruhe(), self._woanders()]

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
        """Bis die Station Format steht (Bauplan, Schritt 6)."""
        return Gruppe(tr("Steht noch woanders"), [Satz(
            tr("Die Tasten für „Format wechseln“ und „KI-Prompt“ stehen unter {diktieren}."),
            {"diktieren": self._knopf(tr("Diktieren"), self._zu_diktieren)})])

    # -- Anzeigen ----------------------------------------------------------------------

    def refresh(self) -> None:
        o = self.settings.overlay
        optionen = [(k, tr(text)) for k, text in PLAETZE]
        if o.position in WEITERE_PLAETZE:
            optionen.append((o.position, tr(WEITERE_PLAETZE[o.position])))
        self.platz.setze_optionen(optionen)
        self.platz.setze(o.position or "right_center")
        self.rand.setze(overlay_compactness(o))
        super().refresh()

    def fassungen(self) -> dict[str, str]:
        s = self.settings
        return {
            "taste": "" if s.recording.hotkey else tr("Zum Diktieren {taste}."),
            "pause": "" if s.recording.pause_hotkey else tr("Pause und weiter: {pause}."),
            "andere_apps": {
                "pure_mic": tr("Andere Apps bleiben {fokus}."),
                "hard_focus": tr("Andere Apps werden {fokus}, auf ein Drittel von {rest}."),
            }.get(s.audio_focus.mode, ""),
            "pille": tr("Die Pille erscheint {wann}.") if s.overlay.visibility == "off" else "",
        }

    def _zeige_bearbeiten(self, laeuft: bool) -> None:
        self.bearbeiten.setText(tr("Fertig – Position speichern") if laeuft
                                else tr("Pille bearbeiten"))
        self.refresh()

    # -- Bedienen -----------------------------------------------------------------------

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        super()._nach_bedienung(feld, abschnitt)
        if feld.endswith("hotkey"):
            self.felder.lade()           # die Warnung „bereits belegt“ steht an beiden Tasten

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


def _nichts(*_werte) -> None:
    """Ersatz, wenn die App keinen Rückruf anbietet (Tests)."""
