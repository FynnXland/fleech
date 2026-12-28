"""Station Format: Formate mit ihren Apps, wer formt und die Tasten dazu (Bauplan, Schritt 6).

Einträge ändern `formatpflege` und `appzuordnung`.
Ansehen ändert nichts: Geschrieben wird nur, was jemand bedient.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ... import appzuordnung as zuordnung
from ...i18n import tr
from ...profiles import anzeigename, weise_app_zu
from .. import formatdatei
from .appwechsel import Appwechsel
from .ausserdem import Ausserdem
from .diktatbild import app_name
from .formatliste import Formatliste
from .formatquelle import Formatquelle, klammern
from .jetztleiste import Jetztleiste
from .ki_saetze import KiSaetze
from .marke import Marke
from .satz import Satz
from .satzseite import Gruppe, Satzseite, notiz
from .tabfolge import ordne


def _laufende() -> list[str]:
    from ..windowsfocus import list_visible_window_processes

    return list_visible_window_processes()


class StationFormat(KiSaetze, Satzseite):
    NAME = "stationFormat"
    # Ring und Kapsel an der Pille ziehen nach; die Station fasst sie nicht an.
    profil_aktiv_gewaehlt = Signal(str)

    def __init__(self, settings, dienst, verlauf, gedaechtnis=None):
        self.quelle = Formatquelle(settings, verlauf, _laufende, gedaechtnis)
        self._ki_boten()
        super().__init__(settings, dienst)

    # -- Aufbau -----------------------------------------------------------------------------

    def baue(self) -> list[Gruppe]:
        self.tasten = self._tasten()
        return [self._formate(), self._wer_formt(), self.tasten]

    def _formate(self) -> Gruppe:
        self.ruhe = notiz()
        self.jetzt = Jetztleiste(self.settings)
        self.jetzt.gesehen.connect(self.quelle.merke_fenster)
        self.jetzt.aktualisiert.connect(self._zeige_titel)
        self.fragen = QWidget()
        self._fragen = QVBoxLayout(self.fragen)
        self._fragen.setContentsMargins(0, 0, 0, 8)
        self._fragen.setSpacing(0)
        self._gefragt_nach: list | None = None
        self.formate = Formatliste(self.quelle)
        self.formate.geaendert.connect(self._formate_geaendert)
        self.formate.anweisung.connect(self._zeige_anweisung)
        self.formate.wahl_umbenannt.connect(self._melde_wahl)
        self.formate.klappt.connect(self._merke_lage)
        self.formate.geklappt.connect(self._halte_lage)
        self.formate.gelandet.connect(self._rolle_zu)
        self.formate.umgebaut.connect(self._ordne_tab)
        return Gruppe(tr("Formate"), [self._haken("formate_an", "profiles"), self.ruhe,
                                      self.jetzt, self.fragen, self.formate])

    def _tasten(self) -> Gruppe:
        f = self.felder
        self.wechsel = f.taste("recording.profile_hotkey", tr("Format wechseln"))
        self.prompt = f.taste("recording.prompt_toggle_hotkey", tr("KI-Prompt"))
        self.appwechsel = Appwechsel(self.quelle)
        self.appwechsel.geaendert.connect(self._formate_geaendert)
        self.appwechsel.umgebaut.connect(self._ordne_tab)
        self.abgelehnt = QWidget()
        self._abgelehnt = QVBoxLayout(self.abgelehnt)
        self._abgelehnt.setContentsMargins(0, 0, 0, 0)
        self._abgelehnt_gezeigt: list | None = None
        self.sichern = Ausserdem("", [
            self.appwechsel,
            self._satz("formate_sichern", sichern=self._knopf(tr("Formate sichern …"),
                                                              self._sichere)),
            self._satz("formate_einlesen", einlesen=self._knopf(tr("Formate einlesen …"),
                                                                self._lies_ein)),
            self.abgelehnt])
        return Gruppe(tr("Wechseln und sichern"), [
            self._satz("format_wechseln", taste=self.wechsel),
            self._satz("ki_prompt", taste=self.prompt), self.sichern])

    # -- Anzeigen ------------------------------------------------------------------------------

    def fassungen(self) -> dict[str, str]:
        r = self.settings.recording
        return {
            **self._ki_fassungen(),
            "format_wechseln": "" if r.profile_hotkey else tr("Taste zum Wechseln: {taste}."),
            "ki_prompt": "" if r.prompt_toggle_hotkey else tr("Taste für „nur dieses Diktat als "
                                                              "KI-Prompt“: {taste}."),
        }

    def refresh(self) -> None:
        self.quelle.lies()
        self._zeige_formate()
        self._zeige_ki()
        super().refresh()

    def _zeige_formate(self) -> None:
        aus = self.quelle.aus
        self.ruhe.setText(self.quelle.ruhe_satz() if aus else "")
        self.ruhe.setHidden(not aus)
        for teil in (self.jetzt, self._saetze["format_wechseln"], self.appwechsel):
            teil.setHidden(aus)
        self.tasten.setze_titel(tr("KI-Prompt und sichern") if aus else
                                tr("Wechseln und sichern"))
        self.sichern.zeile.setze_inhalt(tr("Formate sichern, einlesen") if aus else tr(
            "Schnellwechsel je App, Formate sichern, einlesen"))
        self.formate.refresh()
        self.appwechsel.refresh()
        self._zeige_fragen()
        self._zeige_abgelehnte()
        self.jetzt.aktualisiere()
        self._ordne_tab()

    def _ordne_tab(self) -> None:
        ordne(self.rollbereich.widget())

    def _zeige_fragen(self) -> None:
        offen = self.quelle.vorschlaege()
        if offen == self._gefragt_nach:
            return
        self._gefragt_nach = offen
        _leere(self._fragen)
        for v in offen:
            self._fragen.addWidget(Satz(klammern(
                replace(v, app=app_name(v.app)).satz())))
            woerter = {}
            for i, name in enumerate(n for n in (v.profil, v.alternative) if n):
                knopf = self._knopf(tr("{name} zuordnen", name=anzeigename(name)), self._ordne_zu)
                knopf.setProperty("antwort", (v.app, name))
                woerter[f"f{i}"] = knopf
            nie = self._knopf(tr("Nicht mehr fragen"), self._frag_nie)
            nie.setProperty("antwort", (v.app, ""))
            nie.setToolTip(tr("Zurückholen lässt sich das unten bei „Wechseln und sichern“."))
            woerter["nie"] = nie
            self._fragen.addWidget(Satz(" ".join(f"{{{n}}}" for n in woerter), woerter))
        self.fragen.setHidden(not offen)

    def _zeige_abgelehnte(self) -> None:
        apps = [] if self.quelle.aus else [
            str(a) for a in zuordnung.abgelehnte(self.settings.profiles)]
        if apps == self._abgelehnt_gezeigt:
            return
        self._abgelehnt_gezeigt = apps
        _leere(self._abgelehnt)
        woerter = {f"a{i}": Marke(app_name(a), a) for i, a in enumerate(apps)}
        for marke in woerter.values():
            marke.weg.connect(self._frag_wieder)
        if woerter:
            self._abgelehnt.addWidget(Satz(
                tr("Für diese Apps schlägt Fleech kein Format mehr vor: {apps}",
                   apps=" ".join(f"{{{n}}}" for n in woerter)), woerter))
        self.abgelehnt.setHidden(not woerter)

    def _zeige_titel(self) -> None:
        offen = self.formate.offene()
        if offen is not None and offen.innen.mehr.offen():
            offen.innen.ausnahme.zeige_titel()

    # -- Für die Suche ------------------------------------------------------------------------

    def lies_neu(self) -> None:
        self._zeige_ki()                 # welche KI-Sätze dastehen, hängt am Anbieter
        super().lies_neu()

    def suchsaetze(self) -> dict[str, tuple[str, bool]]:
        saetze, an = super().suchsaetze(), not self.quelle.aus
        saetze["format_wechseln"] = (saetze["format_wechseln"][0], an)
        if not an:
            saetze["schnellwechsel"] = ("", False)       # steht als eigener Baustein da
        return saetze

    def formatkoepfe(self) -> list:
        return [(p, self.quelle.kopf(p)) for p in self.quelle.formate()]

    def ziel(self, schluessel: str) -> QWidget:
        return {"formate": self.formate, "schnellwechsel": self.appwechsel}.get(
            schluessel) or super().ziel(schluessel)

    def zeige_format(self, profil: dict) -> None:
        """Aufgeklappt, Fokus auf der Kopfzeile. Gibt es das Format nicht mehr, bleibt es bei
        der Liste. Ruht es, führt der Weg zu dem Haken, der es weckt."""
        if self.quelle.kopf(profil).ruht:
            self.springe("formate_an")
            return
        zeile = self.formate.klappe_auf(profil)
        teil = zeile or self.formate
        (zeile.kopf if zeile else self).setFocus(Qt.TabFocusReason)
        self.rolle_zu(teil)

    # -- Rollen ----------------------------------------------------------------------------------

    def _y(self, teil: QWidget) -> int:
        inhalt = self.rollbereich.widget()
        inhalt.layout().activate()
        return teil.mapTo(inhalt, QPoint(0, 0)).y()

    def _merke_lage(self, kopf) -> None:
        self._lage = self._y(kopf) - self.rollbereich.verticalScrollBar().value()

    def _halte_lage(self, kopf) -> None:
        """Klappt darüber eine Zeile zu, bleibt die angeklickte unter der Maus."""
        self._halte = (kopf, self._lage)
        self._stell_lage()
        QTimer.singleShot(0, self._stell_lage)       # Höhen stehen erst nach dem Umbruch fest

    def _stell_lage(self) -> None:
        kopf, lage = self._halte
        self.rollbereich.widget().adjustSize()
        self.rollbereich.verticalScrollBar().setValue(self._y(kopf) - lage)

    def _rolle_zu(self, teil: QWidget) -> None:
        self._ziel = teil
        QTimer.singleShot(0, self._zeige_ziel)

    def _zeige_ziel(self) -> None:
        ziel, self._ziel = self._ziel, None
        if ziel is not None:
            self.rollbereich.widget().adjustSize()
            leiste, y = self.rollbereich.verticalScrollBar(), self._y(ziel)
            hoehe = self.rollbereich.viewport().height()
            if y < leiste.value() or y + min(ziel.height(), hoehe) > leiste.value() + hoehe:
                leiste.setValue(y - 10)

    # -- Bedienen ----------------------------------------------------------------------------------

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        super()._nach_bedienung(feld, abschnitt)
        if feld.endswith("hotkey"):
            self.felder.lade()           # die Warnung „bereits belegt“ steht an beiden Tasten
        elif feld == "profiles.enabled":
            self._zeige_formate()
        elif feld.startswith("ki."):
            self._ki_bedient(feld)

    def _formate_geaendert(self) -> None:
        self._speichere("profiles")
        self.quelle.lies()
        self._zeige_formate()

    def _melde_wahl(self) -> None:
        if self.settings.profiles.enabled:           # sonst sagt die Pille nur „ausgeschaltet“
            self.profil_aktiv_gewaehlt.emit(self.settings.profiles.active)

    def _ordne_zu(self) -> None:
        app, name = self.sender().property("antwort")
        weise_app_zu(self.quelle.items, app, name)
        self._formate_geaendert()

    def _frag_nie(self) -> None:
        zuordnung.lehne_ab(self.settings.profiles, self.sender().property("antwort")[0])
        self._formate_geaendert()

    def _frag_wieder(self, app: str) -> None:
        zuordnung.frag_wieder(self.settings.profiles, app)
        self._formate_geaendert()

    def _zeige_anweisung(self, datei: str) -> None:
        from ..dialogs import PromptDialog

        self._dialog = PromptDialog(datei, self)     # Referenz halten, er ist nicht modal
        self._dialog.gespeichert.connect(self._anweisung_gespeichert)
        self._dialog.show()

    def _anweisung_gespeichert(self) -> None:
        self.formate.refresh()           # der Knopf nennt eine eigene Fassung
        self._dienst.on_changed("prompts")

    def _sichere(self) -> None:
        formatdatei.sichere(self.settings, self.window())

    def _lies_ein(self) -> None:
        bericht = formatdatei.lies_ein(self.settings, self.window())
        if bericht is not None:
            self.formate.verlassen()
            self._formate_geaendert()
            formatdatei.melde(bericht, self.window())

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.formate.verlassen()


def _leere(lay) -> None:
    while lay.count():
        alt = lay.takeAt(0).widget()
        alt.setHidden(True)
        alt.deleteLater()                # nicht sofort: Es meldet sich vielleicht gerade
