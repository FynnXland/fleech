"""Seite Allgemein: was zu keiner Station gehört (Bauplan, Schritt 5).

Start, Tempo, Einfügen, Benachrichtigungen, die eigenen Daten, Updates und Fehlersuche.
Ersetzt die Seiten „Allgemein“, „Datenschutz“ und „Leistung“. Die bisherige Ansicht bleibt
bis Schritt 9 erreichbar, unten auf dieser Seite.
"""

from __future__ import annotations

from functools import partial

from ... import i18n
from ...i18n import tr
from ...usersettings import TOAST_LEVELS, apply_toast_level, toast_level
from ..settings.advanced import suchergebnis, wayland_hinweis
from ..settings.allgemein import autostart_warnung, setze_autostart
from .ausserdem import Ausserdem
from .deine_daten import DeineDaten
from .hintergrund import Hintergrund
from .satz import Satz
from .satzseite import Gruppe, Satzseite, Warnzeile, notiz
from .tempo import Tempo


def _banner(settings) -> str:
    return toast_level(settings.focus)


def _setze_banner(settings, stufe: str) -> None:
    apply_toast_level(settings.focus, stufe)


class SeiteAllgemein(DeineDaten, Tempo, Satzseite):
    NAME = "seiteAllgemein"

    def __init__(self, settings, panel, verlauf):
        self._verlauf = verlauf
        super().__init__(settings, panel)

    def baue(self) -> list[Gruppe]:
        return [self._start(), self._tempo(), self._einfuegen(), self._benachrichtigungen(),
                self._daten(), self._updates(), self._fehlersuche(), self._bisherige()]

    def _start(self) -> Gruppe:
        f = self.felder
        # Sprachnamen stehen in ihrer eigenen Sprache: Wer die andere sucht, liest sie so.
        sprache = f.auswahl("general.ui_language", tr("Sprache der Oberfläche"), [
            ("auto", tr("in der Systemsprache")), ("de", "auf Deutsch"), ("en", "in English")])
        name = f.eingabe("general.display_name", tr("Name unter E-Mails"), tr("kein Name"),
                         tr("leer = kein Name"))
        self.wayland = Warnzeile()
        self.wayland.setze(wayland_hinweis())
        self.autostart_warnung = Warnzeile()
        self.neustart = Satz(tr("Das gilt nach einem Neustart von Fleech. {neustart}",
                                neustart="{neustart}"),
                             {"neustart": self._knopf(tr("Jetzt neu starten"), self._starte_neu)})
        self.eingeblendet = notiz()
        self.eingeblendet.setHidden(True)
        return Gruppe(tr("Start und Sprache"), [
            self.wayland, self._satz("oberflaeche", sprache=sprache), self.neustart,
            self._haken("autostart"), self.autostart_warnung,
            Ausserdem(tr("Name unter E-Mails, Einführung, Ausgeblendetes"), [
                self._satz("name", name=name),
                self._satz("einfuehrung", zeigen=self._knopf(tr("Einführung erneut zeigen"),
                                                             self._zeige_einfuehrung)),
                self._satz("ausgeblendet", zeigen=self._knopf(tr("Alles wieder einblenden"),
                                                              self._blende_ein)),
                self.eingeblendet])])

    def _einfuegen(self) -> Gruppe:
        rohtext = self.felder.taste("recording.undo_hotkey", tr("Rohtext einsetzen"))
        return Gruppe(tr("Einfügen"), [
            self._satz("rohtext", rohtext=rohtext),
            notiz(tr("Nur direkt danach und nur, solange du das Fenster nicht gewechselt hast. Ob "
                     "du selbst getippt hast, kann Fleech nicht erkennen. Dann lösche lieber von "
                     "Hand.")),
            self._haken("rueckkehr")])

    def _benachrichtigungen(self) -> Gruppe:
        hilfe = {"none": tr("nie"), "important": tr("nur bei Problemen"), "all": tr("bei allem")}
        erklaert = {"important": tr("Fehler und erschöpfte Kontingente beim Cloud-Anbieter."),
                    "all": tr("Auch Hinweise wie „läuft im Hintergrund“.")}
        stufe = self.felder.stufe(
            "focus.toasts_enabled", tr("Benachrichtigungen"),
            [(wert, hilfe[wert], erklaert.get(wert, "")) for wert, _text in TOAST_LEVELS],
            _banner, _setze_banner, "focus")
        return Gruppe(tr("Benachrichtigungen"), [
            self._satz("banner", stufe=stufe),
            self._satz("probe", probe=self._knopf(tr("Test-Benachrichtigung"), self._teste_banner))])

    def _updates(self) -> Gruppe:
        from ...version import version_string

        f = self.felder
        quelle = f.eingabe("advanced.update_feed_url", tr("Update-Quelle"), "GitHub",
                           tr("(leer) GitHub-Releases des Projekts"))
        self.gefunden = notiz()
        self.gefunden.setHidden(True)
        self.suchknopf = self._knopf(tr("Nach Updates suchen"), self._suche_updates)
        self._suche = Hintergrund()
        self._suche.da.connect(self._gesucht)
        return Gruppe(tr("Updates"), [
            Satz(tr("Du hast Fleech {version}.", version=version_string()), {}),
            self._satz("updates_suchen", suchen=self.suchknopf), self.gefunden,
            self._haken("updates_pruefen"), self._haken("updates_laden"),
            Ausserdem(tr("Update-Quelle"), [
                self._satz("updates_quelle", quelle=quelle),
                notiz(tr("Eine eigene HTTPS-Adresse muss auf einen JSON-Feed mit „version“, "
                         "„url“ und „sha256“ zeigen."))])])

    def _fehlersuche(self) -> Gruppe:
        from ...usersettings import SETTINGS_DIR

        return Gruppe(tr("Fehlersuche"), [
            self._haken("protokoll"),
            notiz(tr("Es liegt in {pfad}.", pfad=SETTINGS_DIR / "fleech.log")),
            self._haken("protokolltext", "datenschutz")])

    def _bisherige(self) -> Gruppe:
        """Bis die Station Format steht (Schritt 6) und die alten Seiten gehen (Schritt 9)."""
        return Gruppe(tr("Steht noch woanders"), [
            Satz(tr("KI-Anbieter, Modell und Eingriffsgrad stehen unter {ki}.", ki="{ki}"),
                 {"ki": self._knopf(tr("KI & Text"), self._zu_ki)}),
            Satz(tr("Die bisherigen Einstellungsseiten gibt es auch noch: {alt}", alt="{alt}"),
                 {"alt": self._knopf(tr("Bisherige Ansicht"), self._zur_alten_ansicht)})])

    # -- Anzeigen ----------------------------------------------------------------------------

    def fassungen(self) -> dict[str, str]:
        s = self.settings
        return {
            "rohtext": "" if s.recording.undo_hotkey else tr("Taste für den wörtlichen Text: "
                                                             "{rohtext}.", rohtext="{rohtext}"),
        }

    def refresh(self) -> None:
        super().refresh()
        g = self.settings.general
        self.neustart.setHidden(i18n.aufloesen(g.ui_language) == i18n.aktuell())
        self.autostart_warnung.setze(autostart_warnung(g.autostart))
        self._zeige_tempo()
        self._zeige_daten()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._miss()

    # -- Bedienen -----------------------------------------------------------------------------

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        if feld == "general.autostart":
            setze_autostart(self.settings, self.settings.general.autostart)
        super()._nach_bedienung(feld, abschnitt)
        if feld.startswith("general."):
            self.refresh()

    def _starte_neu(self) -> None:
        self._panel._on_changed("neustart")

    def _zeige_einfuehrung(self) -> None:
        self._panel._show_onboarding()

    def _blende_ein(self) -> None:
        self.eingeblendet.setText(self._panel._restore_cards())
        self.eingeblendet.setHidden(False)

    def _teste_banner(self) -> None:
        self._panel._test_hooks.get("toast", _nichts)()

    def _suche_updates(self) -> None:
        from ..updates import check_for_updates

        quelle = self.settings.advanced.update_feed_url or None
        if self._suche.starte(partial(check_for_updates, quelle), "fleech-updatesuche"):
            self.suchknopf.setEnabled(False)
            self._zeige_gefunden(tr("Suche …"))

    def _gesucht(self, ergebnis: dict) -> None:
        self.suchknopf.setEnabled(True)
        self._zeige_gefunden(suchergebnis(ergebnis))
        if ergebnis["status"] == "update_available":
            self._panel._test_hooks.get("open_update", _nichts)()    # Dialog mit Notizen

    def _zeige_gefunden(self, text: str) -> None:
        self.gefunden.setText(text)
        self.gefunden.setHidden(False)

    def _zu_ki(self) -> None:
        self.seite_gewuenscht.emit("KI & Text")

    def _zur_alten_ansicht(self) -> None:
        self.seite_gewuenscht.emit("Diktieren")


def _nichts(*_werte) -> None:
    """Ersatz, wenn die App keinen Rückruf anbietet (Tests)."""
