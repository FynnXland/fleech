"""„Tempo und Speicher“ auf der Seite Allgemein: wie lange die lokale KI geladen bleibt und
was gerade belegt ist."""

from __future__ import annotations

from ...i18n import dezimal, tr
from ...llm.providers import AUS, ki_lokal
from ..hintergrund import Hintergrund
from .ausserdem import Ausserdem
from .freigaben import Freigaben
from .satzseite import Gruppe, notiz

IMMER, NIE = "always", "off"


def bereitschaft(settings):
    """Die Auswahl zu den zwei gespeicherten Werten: "always", "off" oder Minuten."""
    a = settings.advanced
    return int(a.llm_idle_unload_minutes) if a.llm_keep_warm == "smart" else a.llm_keep_warm


def setze_bereitschaft(settings, wahl) -> None:
    a = settings.advanced
    if isinstance(wahl, int):
        a.llm_keep_warm, a.llm_idle_unload_minutes = "smart", wahl
    else:
        a.llm_keep_warm = wahl


def dauer(wahl) -> str:
    if wahl == IMMER:
        return tr("dauerhaft")
    return tr("{n} Minuten lang", n=wahl) if isinstance(wahl, int) else tr("nicht")


def gb(n: int | None) -> str:
    return tr("nicht messbar") if n is None else dezimal(n / 1024 ** 3, 1) + " GB"


def belegung_satz(stand) -> str:
    if stand.fleech_gpu is None and stand.ki_gpu is None:
        grafik = tr("Der Grafikspeicher lässt sich hier nicht messen.")
    else:
        werte = {"a": gb(stand.fleech_gpu), "b": gb(stand.ki_gpu)}
        grafik = (tr("Grafikspeicher gerade: {a} für die Spracherkennung, {b} für die KI, von "
                     "{gesamt}.", gesamt=gb(stand.gpu_gesamt), **werte) if stand.gpu_gesamt
                  else tr("Grafikspeicher gerade: {a} für die Spracherkennung, {b} für die KI.",
                          **werte))
    return grafik + " " + tr("Arbeitsspeicher: Fleech {a}, KI {b}.",
                             a=gb(stand.fleech_ram), b=gb(stand.ki_ram))


class Tempo:
    """Mixin für `SeiteAllgemein`."""

    def _tempo(self) -> Gruppe:
        wort = self.felder.stufe("advanced.llm_keep_warm", tr("Bereitschaft der KI"), [
            (IMMER, dauer(IMMER), tr("Jedes Diktat ist gleich schnell. Hält dauerhaft rund 3 GB "
                                     "Grafikspeicher, auch im Spiel.")),
            (45, dauer(45)),
            (30, dauer(30), tr("Empfohlen. Danach lädt die nächste Aufnahme sie neu, meist in "
                               "2–3 s, während du sprichst.")),
            (10, dauer(10)),
            (3, dauer(3), tr("Spart Speicher. Kurze Diktate nach einer Pause warten oft einige "
                             "Sekunden."))],
            bereitschaft, setze_bereitschaft, "warmhold", fremd=dauer)
        self.ki_woanders, self.belegung = notiz(), notiz(tr("Belegung wird gemessen …"))
        self._messung = Hintergrund()
        self._messung.da.connect(self._gemessen)
        return Gruppe(tr("Tempo und Speicher"), [
            self._satz("rechner", pruefen=self._knopf(tr("Rechner prüfen"), self._pruefe_rechner)),
            notiz(tr("Fleech sieht nach, was dein Rechner kann, und schlägt vor, welche "
                     "Spracherkennung und welche KI dazu passen.")),
            self._satz("bereitschaft", dauer=wort), self.ki_woanders,
            notiz(tr("Sobald ein Spiel im Vordergrund ist, wird der Speicher frei, außer bei „dauerhaft“.")),
            self.belegung,
            Ausserdem(tr("Neu messen, wann die KI zuletzt weichen musste"), [
                self._satz("messen", messen=self._knopf(tr("Neu messen"), self._miss)),
                notiz(tr("Zuletzt freigegeben:")), Freigaben(self._dienst)])])

    def _zeige_tempo(self) -> None:
        s = self.settings
        text = ("" if ki_lokal(s) else
                tr("Gerade ohne Wirkung: Die KI ist abgeschaltet.") if s.ki.anbieter == AUS else
                tr("Gerade ohne Wirkung: Deine KI läuft beim Cloud-Anbieter."))
        self.ki_woanders.setText(text)
        self.ki_woanders.setHidden(not text)

    def _pruefe_rechner(self) -> None:
        self._dienst.leistung_hooks.get("rechner", lambda: None)()

    def _miss(self) -> None:
        from ...speicherbedarf import messe

        self._messung.starte(messe, "fleech-speicher")

    def _gemessen(self, stand) -> None:
        self.belegung.setText(belegung_satz(stand))
