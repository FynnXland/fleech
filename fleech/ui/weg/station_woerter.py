"""Station Wörter: was Fleech versteht und wie es geschrieben wird (Bauplan, Schritt 5).

Begriffe, Bausteine und Gelerntes sind Listen (`wortliste.py`), alles andere Sätze.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

from ...i18n import N_, tr
from ...kontext import oeffne
from ...llm.providers import AUS
from ...usersettings import apply_math_level, math_level
from .ausserdem import Ausserdem
from .listenquelle import Bausteinquelle, Gelerntquelle, Ignorierquelle, Listenquelle
from .satz import Satz
from .satzseite import Gruppe, Satzseite, notiz
from .wortliste import Wortliste

ERKENNUNG_HILFE = {
    "standard": N_("Whisper turbo — kennt dein Wörterbuch schon beim Zuhören."),
    "nano": N_("Cohere Transcribe 2 Nano: im Test schneller und genauer, "
               "braucht weniger Grafikspeicher und läuft auch ohne Grafikkarte. "
               "Dein Wörterbuch wirkt nur über Ersetzungen („falsch => richtig“), "
               "nicht schon beim Zuhören. Einmaliger Download, 0,5 GB."),
    "deutsch": N_("Dasselbe Modell, auf deutsche Sprache nachtrainiert: im "
                  "Test weniger Fehler und keine erfundenen Schlusssätze. "
                  "Einmaliger Download, 1,6 GB. Für englische Diktate "
                  "„Whisper“ wählen."),
}


def priming_satz(output) -> str:
    """„X von Y Begriffen werden vorab genannt" — nur, wenn das Limit greift."""
    from ...dictionary import parse_dictionary, primed_terms

    try:
        begriffe, _regeln = parse_dictionary(output.dictionary)
        aktiv = len(primed_terms(begriffe, output.dictionary_usage))
    except Exception:
        return ""
    if len(begriffe) <= aktiv:
        return ""
    return tr("{active} von {total} Begriffen werden der Erkennung vorab genannt — "
              "bevorzugt die, die du tatsächlich benutzt. Ersetzungsregeln "
              "(„falsch => richtig“) greifen immer, unabhängig davon.",
              active=aktiv, total=len(begriffe))


def _formeln(settings) -> str:
    return math_level(settings.math)


def _setze_formeln(settings, stufe: str) -> None:
    apply_math_level(settings.math, stufe)


def rufwort_vorgabe() -> str:
    """Das Wort, das ohne eigene Wahl gilt."""
    try:
        from ...config import load_config

        return load_config().command.trigger_word or "Kimono"
    except Exception:
        return "Kimono"


class StationWoerter(Satzseite):
    NAME = "stationWoerter"

    def baue(self) -> list[Gruppe]:
        return [self._sprache(), self._woerter(), self._bausteine(), self._zeichen()]

    def _sprache(self) -> Gruppe:
        f = self.felder
        sprache = f.auswahl("general.language", tr("Diktiersprache"), [
            ("de", tr("Deutsch")), ("en", tr("Englisch")),
            ("auto", tr("mehrere Sprachen"),
             tr("Fleech erkennt bei jedem Diktat selbst, welche es ist."))])
        erkennung = f.auswahl("advanced.stt_modell", tr("Spracherkennung"), [
            ("standard", "Whisper", tr(ERKENNUNG_HILFE["standard"])),
            ("nano", "Nano", tr(ERKENNUNG_HILFE["nano"])),
            ("deutsch", tr("Whisper für Deutsch"), tr(ERKENNUNG_HILFE["deutsch"]))],
            "stt_modell")
        return Gruppe(tr("Sprache"), [
            self._satz("sprache", sprache=sprache, erkennung=erkennung),
            Ausserdem(tr("Grafikkarte, Vorschau beim Sprechen"), [
                self._haken("grafikkarte", "stt_device"), self._haken("vorschau")])])

    def _woerter(self) -> Gruppe:
        o = self.settings.output
        self.woerter = Wortliste(
            Listenquelle(o), tr("Deine Wörter"),
            tr("Noch keine Einträge. Trag Namen und Fachwörter ein, die Fleech falsch schreibt."),
            einsprechbar=self._dienst.wortprobe_fn is not None)
        self.woerter.geaendert.connect(self._liste_geaendert)
        self.woerter.einsprechen.connect(self._sprich_ein)
        self.umfang = notiz()
        self.ignoriert = Wortliste(Ignorierquelle(o), tr("Nie vorschlagen"),
                                   tr("Bisher hast du nichts abgelehnt."))
        self.ignoriert.geaendert.connect(self._liste_geaendert)
        self.gelernt = Wortliste(Gelerntquelle(oeffne), tr("Gelerntes"),
                                 tr("Noch nichts gelernt — das kommt mit den ersten Diktaten."))
        self.gelernt.geaendert.connect(self._gelerntes_geaendert)
        self.alles_vergessen = self._knopf(tr("Alles Gelernte vergessen …"), self._vergiss_alles,
                                           "danger")
        return Gruppe(tr("Deine Wörter"), [
            self._satz("woerter"), self.woerter, self.umfang,
            self._haken("gedaechtnis", "output"),
            Ausserdem(tr("Gelerntes ansehen und vergessen, abgelehnte Vorschläge"), [
                notiz(tr("Gelernt werden nur Schreibweisen mit Großbuchstaben im Wort, Ziffern "
                         "oder Punkten, etwa „PySide6“. Genutzt wird ein Begriff ab dem zweiten "
                         "Mal in demselben Programm. An die KI gehen sie nicht.")),
                self.gelernt, Satz("{vergessen}", {"vergessen": self.alles_vergessen}),
                self._satz("ignoriert"), self.ignoriert])])

    def _bausteine(self) -> Gruppe:
        self.bausteine = Wortliste(Bausteinquelle(self.settings.output), tr("Textbausteine"),
                                   tr("Noch keine Textbausteine."))
        self.bausteine.geaendert.connect(self._liste_geaendert)
        return Gruppe(tr("Textbausteine"), [
            self._satz("bausteine"),
            notiz(tr("Nimm am besten zwei Wörter, die du sonst nie sagst, etwa „Baustein "
                     "Signatur“. Bausteine gelten im normalen Diktat, nicht in E-Mail-, "
                     "Stichpunkt- und Prompt-Formaten.")),
            self.bausteine])

    def _zeichen(self) -> Gruppe:
        f = self.felder
        rufwort = f.eingabe("output.trigger_word", tr("Rufwort"), rufwort_vorgabe())
        formeln = f.stufe("math.enabled", tr("Formel-Erkennung"), [
            ("auto", tr("als Formel"), tr(
                "Gesprochene Formeln werden im Fließtext erkannt und als LaTeX "
                "geschrieben — vollständig auf diesem Rechner, ohne Umschalten. "
                "Mehrdeutige Ausdrücke werden nach den üblichen Vorrangregeln "
                "übersetzt und in der Vorschau als „geraten“ markiert; sprich "
                "„Klammer auf … Klammer zu“ mit, wenn es eindeutig sein soll.")),
            ("off", tr("als normalen Text"))], _formeln, _setze_formeln, "math")
        return Gruppe(tr("Zeichen und Befehle"), [
            self._haken("zeichen"), self._haken("befehle", rufwort=rufwort),
            self._satz("formeln", formeln=formeln)])

    # -- Anzeigen -------------------------------------------------------------------------------

    def fassungen(self) -> dict[str, str]:
        s = self.settings
        n = len(self.gelernt.quelle._begriffe)
        return {
            "befehle": tr("Nach dem Rufwort {rufwort} führt Fleech Befehle aus. Das braucht die "
                          "KI, und die ist gerade abgeschaltet.") if s.ki.anbieter == AUS else "",
            "gedaechtnis": (tr("Fachbegriffe aus deinen Apps merken und beim Erkennen nutzen, "
                               "bisher {n}.", n=n) if n else ""),
        }

    def refresh(self) -> None:
        for liste in (self.woerter, self.bausteine, self.ignoriert, self.gelernt):
            liste.refresh()
        self._zeige_umfang()
        super().refresh()

    # -- Für die Suche ------------------------------------------------------------------------

    def _suchliste(self, art: str) -> Wortliste:
        return self.woerter if art == "wort" else self.bausteine

    def zeige_eintrag(self, art: str, stelle: int, roh: str) -> None:
        liste = self._suchliste(art)
        liste.zeige_eintrag(stelle, roh)
        self.rolle_zu(liste)
        # Noch einmal, wenn die ganz aufgeklappte Liste ihre Höhe hat: Vorher rollt es zu kurz.
        QTimer.singleShot(0, liste, partial(liste.zeige_eintrag, stelle, roh))

    def zeige_gefilterte(self, art: str, text: str) -> None:
        liste = self._suchliste(art)
        liste.zeige_gefilterte(text)
        self.rolle_zu(liste)

    def _zeige_umfang(self) -> None:
        text = priming_satz(self.settings.output)
        if self.settings.advanced.stt_modell == "nano":
            text = tr("Nano kennt deine Wörter beim Zuhören nicht. Es wirken nur Einträge, bei "
                      "denen steht, was Fleech stattdessen versteht.")
        self.umfang.setText(text)
        self.umfang.setHidden(not text)

    # -- Bedienen -------------------------------------------------------------------------------

    def _nach_bedienung(self, feld: str, abschnitt: str) -> None:
        super()._nach_bedienung(feld, abschnitt)
        self._zeige_umfang()

    def _liste_geaendert(self) -> None:
        self._speichere("dictionary")
        self._zeige_umfang()

    def _gelerntes_geaendert(self) -> None:
        self._passe_saetze_an()

    def _vergiss_alles(self) -> None:
        n = len(self.gelernt.quelle.zeilen())
        if n and QMessageBox.question(
                self.window(), tr("Alles Gelernte vergessen"),
                tr("{n} gelernte Begriffe vergessen? Das lässt sich nicht zurücknehmen. Deine "
                   "eigenen Wörter bleiben.", n=n)) == QMessageBox.Yes:
            self.gelernt.quelle.vergiss_alles()
            self.gelernt.refresh()
            self._gelerntes_geaendert()

    def _sprich_ein(self, begriff: str) -> None:
        from ..dialogs import WortprobeDialog

        dialog = WortprobeDialog(begriff, self._dienst.wortprobe_fn, self.window())
        if dialog.exec() and dialog.vorschlag:       # „gehört => gemeint“
            self.woerter.nimm_auf(dialog.vorschlag)
        dialog.deleteLater()

    def commit(self) -> None:
        super().commit()
        for liste in (self.woerter, self.bausteine, self.ignoriert):
            liste.schreibe_offenes()
