"""Welche Erkennung und welche KI passen zu diesem Rechner? Ohne Qt.

Gemessen am 2026-12-30 ohne Grafikkarte, mit vier schnellen / vier langsamen Kernen:

    Whisper turbo, 8 s Ton         6,1 / 15,2 s      Nano            0,6 / 1,7 s
    gemma4:e2b, 25 / 110 Wörter    1,0 + 4,3 s /     qwen3.5:2b      5,7 + 10,3 s /
                                   7,7 + 27 s                        23,6 + 49,7 s

Daraus folgen drei Dinge:
- Ohne passende Karte gehört die Erkennung zu Nano, auch auf einem schnellen Prozessor.
- Ein kleineres KI-Modell spart dort Speicher, aber keine Zeit. Es hilft nur auf einer
  kleinen Grafikkarte. Ist der Prozessor zu langsam, hilft allein „Ohne KI".
- Vorhersagen irren. Deshalb zählt, sobald genug Diktate da sind, was wirklich gemessen wurde
  (`Erfahrung`), außer auf einer großen Karte: Dort heißt langsam, dass sie gerade voll ist.

Vorgeschlagen wird immer nur etwas Leichteres, umgestellt wird nie von selbst.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .i18n import dezimal, tr
from .llm.frist import frist_s
from .llm.providers import AUS, OLLAMA
from . import rechner as _rechner
from .rechner import Rechner, Tempo

GROSS, KLEIN = "gemma4:e2b", "qwen3.5:2b-q4_K_M"

KARTE_GROSS_GB = 5.5       # Whisper 1,0 + gemma4 3,0 + Bildschirm; eine „6-GB-Karte" meldet 5,9
KARTE_KLEIN_GB = 3.5       # Nano 0,6 + qwen 2,4
RAM_FUER_KI_GB = 15.0      # die KI belegt ohne Karte 5,1 GB: erst ab 16 GB bleibt genug übrig
GFLOPS_MIN, GB_S_MIN = 160.0, 15.0      # dazwischen lagen: zu langsam 134 + 8, brauchbar 171 + 20
KERNE_MIN = 4              # nur, solange die Tempoprobe fehlt

ERFAHRUNG_AB = 4           # so viele Diktate, bevor die Messung die Vorhersage schlägt
TAGE, HOECHSTENS = 14, 10  # und diese zählen: die letzten zehn aus zwei Wochen
_LANGSAM, _FLOTT = 0.6, 0.35    # Anteil an der Zeitgrenze des Diktats
_ERKENNEN_LANGSAM_MS = 4000
_KURZ_S = 60.0             # lange Aufnahmen dürfen dauern


@dataclass(frozen=True)
class Erfahrung:
    """Was die letzten Diktate mit den jetzigen Modellen zeigten; None = zu wenige."""
    ki_langsam: bool | None = None
    ki_flott: bool | None = None
    erkennung_langsam: bool | None = None


@dataclass(frozen=True)
class Empfehlung:
    nano: bool = False
    ki: str | None = None      # GROSS, KLEIN, AUS oder None = dazu lässt sich nichts sagen


@dataclass(frozen=True)
class Aenderung:
    nano: bool = False
    ki: str = ""               # "" = bleibt, AUS oder ein Modell

    def __bool__(self) -> bool:
        return self.nano or bool(self.ki)

    def schluessel(self) -> str:
        """Woran sich Fleech merkt, dass jemand genau das nicht wollte."""
        return f"{'nano' if self.nano else ''}|{self.ki}"


def _median(werte: list) -> float:
    return sorted(werte)[(len(werte) - 1) // 2]


def erfahrung(ki_werte, erkennung_werte) -> Erfahrung:
    """ki_werte: (Wörter, ms ohne Laden, Zeitgrenze gerissen), erkennung_werte: (Ton in s, ms)."""
    anteile = [1.0 if gerissen else ms / 1000 / frist_s(woerter)
               for woerter, ms, gerissen in ki_werte]
    kurz = [ms for sekunden, ms in erkennung_werte if sekunden <= _KURZ_S]
    ki = _median(anteile) if len(anteile) >= ERFAHRUNG_AB else None
    return Erfahrung(
        None if ki is None else ki > _LANGSAM, None if ki is None else ki < _FLOTT,
        _median(kurz) > _ERKENNEN_LANGSAM_MS if len(kurz) >= ERFAHRUNG_AB else None)


def _ki_ohne_karte(r: Rechner, tempo: Tempo | None) -> str | None:
    if r.ram_gb and r.ram_gb < RAM_FUER_KI_GB:
        return AUS
    if tempo is None or not tempo.gflops:
        return AUS if 0 < r.kerne < KERNE_MIN else None
    schnell = tempo.gflops >= GFLOPS_MIN and tempo.gb_s >= GB_S_MIN
    return GROSS if schnell else AUS


def empfehle(r: Rechner, tempo: Tempo | None = None,
             e: Erfahrung = Erfahrung()) -> Empfehlung:
    if r.cuda and r.karte_gb >= KARTE_GROSS_GB:
        return Empfehlung(nano=bool(e.erkennung_langsam), ki=GROSS)
    if r.karte_gb >= KARTE_GROSS_GB:
        ki = GROSS
    elif r.karte_gb >= KARTE_KLEIN_GB:
        ki = KLEIN
    else:
        ki = _ki_ohne_karte(r, tempo)
    if e.ki_langsam:
        ki = AUS
    elif e.ki_flott:
        ki = None                          # läuft gut: nichts dagegen sagen
    # Eine kleine NVIDIA-Karte schafft Whisper, aber nicht Whisper und die KI zusammen.
    return Empfehlung(nano=True, ki=ki)


def _nano_kann(sprache: str) -> bool:
    from .stt.cohere_stt import SPRACHEN

    sprache = (sprache or "").lower()[:2]
    return sprache in SPRACHEN or sprache in ("", "au")          # „auto"


def aenderung(settings, empf: Empfehlung, modell: str, ohne_karte: bool) -> Aenderung:
    """Was an den jetzigen Einstellungen zu schwer ist. `modell`: das gerade benutzte."""
    nano = (empf.nano and settings.advanced.stt_modell != "nano"
            and _nano_kann(settings.general.language))
    ki = ""
    if settings.ki.anbieter == OLLAMA:
        if empf.ki == AUS or (empf.ki == KLEIN and modell != KLEIN):
            ki = empf.ki
        elif empf.ki == GROSS and ohne_karte and modell != GROSS:
            ki = GROSS                     # auf dem Prozessor ist es das schnellste von allen
    return Aenderung(nano, ki)


@dataclass(frozen=True)
class Befund:
    rechner: Rechner
    tempo: Tempo | None = None
    erfahrung: Erfahrung = Erfahrung()


def untersuche(gemerkt: tuple = ("", None), rechner: Rechner | None = None, zeiten=None,
               modell: str = "", erkennung: str = "", versuche: int = 1) -> Befund:
    """Im Hintergrund: nachsehen, was da ist, und wenn nötig das Tempo messen.

    gemerkt: (Kennung, Tempo) vom letzten Mal. zeiten: `HistoryStore.letzte_zeiten`. Gemessen
    wird nur, wenn der Rechner gerade nichts zu tun hat, sonst gälte er für immer als langsam."""
    r = rechner or _rechner.lies()
    tempo = gemerkt[1] if gemerkt[0] == r.kennung() else None
    if tempo is None and ohne_karte(r):
        for _ in range(versuche):
            if _rechner.ruhig():
                gemessen = _rechner.probe(r.kerne)
                tempo = gemessen if gemessen.gflops else None
                break
    werte = ([], [])
    if zeiten is not None:
        werte = zeiten(modell, erkennung, time.time() - TAGE * 86400, HOECHSTENS)
    return Befund(r, tempo, erfahrung(*werte))


def ohne_karte(r: Rechner) -> bool:
    return r.karte_gb < KARTE_KLEIN_GB


def ki_threads(r: Rechner) -> int:
    """Wie viele Kerne die lokale KI nehmen darf; 0 = Ollama entscheidet (mit Grafikkarte).

    Einer bleibt frei, sonst ruckelt der ganze Rechner, solange sie schreibt. Gemessen kostet
    das auf vier schnellen Kernen ein Fünftel Tempo, auf vier langsamen halbiert es die
    Wartezeit sogar (110 Wörter: 14,5 statt 27 s)."""
    return max(1, min(8, r.kerne - 1)) if r.kerne and ohne_karte(r) else 0


def uebernimm(settings, a: Aenderung) -> list[str]:
    """Schreibt die Änderung in die Einstellungen; gibt die geänderten Abschnitte zurück."""
    abschnitte = []
    if a.nano:
        settings.advanced.stt_modell = "nano"
        abschnitte.append("stt_modell")
    if a.ki == AUS:
        settings.ki.anbieter, settings.ki.modell = AUS, ""
        abschnitte.append("ki")
    elif a.ki:
        settings.ki.modell = a.ki
        abschnitte.append("ki")
    return abschnitte


# -- Sätze ------------------------------------------------------------------------------------


def rechner_satz(r: Rechner) -> str:
    teile = [tr("{n} Kerne", n=r.kerne)] if r.kerne else []
    if r.ram_gb:
        teile.append(tr("{n} GB Arbeitsspeicher", n=round(r.ram_gb)))
    if r.karte_gb >= 1:
        teile.append(tr("{karte} mit {gb} GB", karte=r.karte, gb=dezimal(r.karte_gb, 0)))
    else:
        teile.append(tr("keine eigene Grafikkarte"))
    return " · ".join(teile)


def warum_ki(r: Rechner, a: Aenderung) -> str:
    """Ein Satz, warum an der KI etwas zu ändern ist; "" = nichts."""
    if a.ki == AUS and ohne_karte(r) and 0 < r.ram_gb < RAM_FUER_KI_GB:
        return tr("Die lokale KI braucht hier rund 5 GB Arbeitsspeicher. Dann bleibt für deine "
                  "anderen Programme zu wenig.")
    if a.ki == AUS:
        return tr("Die lokale KI ist für diesen Rechner zu langsam. Sie lastet ihn aus, und oft "
                  "ist die Zeitgrenze erreicht, bevor sie fertig ist.")
    if a.ki == KLEIN:
        return tr("Für das große KI-Modell reicht der Speicher deiner Grafikkarte nicht.")
    if a.ki:
        return tr("Ohne passende Grafikkarte ist {modell} das schnellste KI-Modell.", modell=a.ki)
    return ""


def folge_ki(a: Aenderung) -> str:
    """Was sich dadurch ändert."""
    if a.ki == AUS:
        return tr("Ohne KI: Füllwörter wie „äh“ fallen weiter weg. Versprecher bleiben stehen, "
                  "und Befehle mit dem Rufwort sowie Formate wie E-Mail ruhen. Mit einem "
                  "Cloud-Anbieter bekommst du beides zurück.")
    if a.ki:
        from .llm.modellberater import mitgelieferter_katalog, ollama_modelle

        gb = next((m.groesse_gb for m in ollama_modelle(mitgelieferter_katalog())
                   if m.modell == a.ki), 0.0)
        return tr("KI-Modell {modell}: Fleech lädt es einmal, wenn es noch fehlt (etwa {gb} GB).",
                  modell=a.ki, gb=dezimal(gb, 1))
    return ""


def warum_nano(r: Rechner) -> str:
    if not r.cuda:
        return tr("Whisper rechnet hier auf dem Prozessor. Schon ein kurzer Satz braucht dann "
                  "mehrere Sekunden und lastet den Rechner aus.")
    if r.karte_gb < KARTE_GROSS_GB:
        return tr("Whisper und die KI passen zusammen nicht in den Speicher deiner Grafikkarte.")
    return tr("Whisper brauchte bei deinen letzten Diktaten mehrere Sekunden.")


def folge_nano() -> str:
    return (tr("Spracherkennung Nano: rund zehnmal so schnell und mindestens so genau, einmal "
               "0,5 GB Download. Dein Wörterbuch ersetzt weiter falsche Schreibweisen, hilft "
               "aber nicht mehr schon beim Hören."))
