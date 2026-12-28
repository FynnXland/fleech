"""Die Sätze der Statistik: was die Zahlen heißen. Ohne Fenster prüfbar.

Behauptet wird nur, was gemessen ist: Bei wenigen Diktaten gibt es kein „neun von zehn“, und
fehlt ein Messwert, steht dabei, für wie viele Diktate es ihn gibt.
"""

from __future__ import annotations

import datetime as _dt
import logging
import random

from ...auswertung import DIAGRAMMTAGE, TAGE, Auswertung
from ...i18n import N_, dezimal, tr
from ...kennzahlen import NEUN_VON_ZEHN_AB, Tageswert
from ...milestones import word_milestone
from ..pages.anzeigetext import datum, ganzzahl
from ..pages.wartezeitdiagramm import satz as tagessatz
from ..widgets import _dauer

log = logging.getLogger(__name__)

ZEITRAEUME = (("day", N_("Heute")), ("week", N_("7 Tage")), ("month", N_("30 Tage")),
              ("all", N_("Alle")))

TAGESZEITEN = {
    "morgens": N_("morgens (5–11 Uhr)"),
    "mittags": N_("mittags (11–14 Uhr)"),
    "nachmittags": N_("nachmittags (14–18 Uhr)"),
    "abends": N_("abends (18–23 Uhr)"),
    "nachts": N_("nachts (23–5 Uhr)"),
}
# `history.Stats.productive_weekday` liefert den deutschen Namen, übersetzt wird beim Anzeigen.
WOCHENTAGE = (N_("Montag"), N_("Dienstag"), N_("Mittwoch"), N_("Donnerstag"),
              N_("Freitag"), N_("Samstag"), N_("Sonntag"))


def diktate(n: int) -> str:
    return tr("1 Diktat") if n == 1 else tr("{n} Diktate", n=ganzzahl(n))


def woerter(n: int) -> str:
    return tr("1 Wort") if n == 1 else tr("{n} Wörter", n=ganzzahl(n))


def sekunden(ms: int) -> str:
    """„1,1 Sekunden“, nie 0,0."""
    return tr("{n} Sekunden", n=dezimal(max(50.1, ms) / 1000, 1))


def kurz(ms: int) -> str:
    return dezimal(max(5.1, ms) / 1000, 2 if ms < 9995 else 1) + " s"


# -- Die Antwort oben ------------------------------------------------------------------------


def antwort(a: Auswertung) -> tuple[str, dict]:
    """(Satz mit Platzhaltern, Werte): Die Seite setzt die Werte fett."""
    z = a.werte.zahlen
    if not a.diktate:
        if a.abgelaufen:
            return tr("Von den Diktaten dieses Zeitraums sind nur noch Anzahl, Wörter und "
                      "Sprechzeit da."), {}
        return (tr("Heute hast du noch nicht diktiert.") if a.zeitraum == "day"
                else tr("In diesem Zeitraum gibt es keine Diktate.")), {}
    werte = {"mitte": sekunden(z.wartezeit_ms), "hoechstens": sekunden(z.wartezeit_p90_ms)}
    if not z.gemessen:
        satz, werte = tr("Für diesen Zeitraum hat Fleech keine Zeiten gemessen."), {}
    elif z.gemessen == 1:
        satz = tr("Dein Text stand {mitte} nach dem Loslassen da.")
        del werte["hoechstens"]
    elif z.gemessen < NEUN_VON_ZEHN_AB:
        satz = tr("Meist steht dein Text {mitte} nach dem Loslassen da, spätestens "
                  "nach {hoechstens}.")
    else:
        satz = tr("Meist steht dein Text {mitte} nach dem Loslassen da, bei neun von zehn "
                  "Diktaten nach höchstens {hoechstens}.")
    return f"{satz} {_glatt_satz(a.werte.glatt, a.diktate)}", werte


def _glatt_satz(glatt: int, von: int) -> str:
    if von == 1:
        return tr("Es kam glatt an.") if glatt else tr("Glatt lief es nicht.")
    if glatt == von:
        return tr("Alle {n} kamen glatt an.", n=ganzzahl(von))
    if not glatt:
        return tr("Keins von {n} kam glatt an.", n=ganzzahl(von))
    if von < 200:
        return tr("{glatt} von {n} kamen glatt an.", glatt=glatt, n=von)
    # Abgerundet: „100 von 100“ stünde sonst da, obwohl es bei einem hakte.
    return tr("{glatt} von {n} kamen glatt an.", glatt=max(1, glatt * 100 // von), n=100)


def grundlage(a: Auswertung) -> str:
    """Kleingedrucktes unter der Antwort: worauf sie beruht."""
    if not a.diktate:
        return ""
    # Kam alles glatt an, gibt es „Wo es hakte“ nicht, auf das der Satz zeigt.
    saetze = [tr("Glatt heißt: Unten bei „Wo es hakte“ steht nichts dazu.")] if a.werte.haken else []
    if a.werte.zahlen.gemessen < a.diktate:
        saetze.append(tr("Zeiten gibt es für {n} von {alle} Diktaten.",
                         n=ganzzahl(a.werte.zahlen.gemessen), alle=ganzzahl(a.diktate)))
    if a.abgelaufen:
        saetze.append(tr("Von {n} älteren ist die Aufbewahrung abgelaufen, sie zählen nur bei "
                         "Anzahl, Wörtern und Sprechzeit mit.", n=ganzzahl(a.abgelaufen)))
    return " ".join(saetze)


# -- Band --------------------------------------------------------------------------------------


def bandangaben(a: Auswertung | None) -> dict[str, tuple[str, str]]:
    """Station → (lang für Bildschirmleser, kurz fürs Band)."""
    if a is None:
        return {}
    n, teile, s = a.stats.total_dictations, a.werte.anteile, a.stats
    raus = {"stimme": (f"{diktate(n)}, {woerter(s.total_words)}", diktate(n))}
    if teile["erkennen"].gemessen:
        ms = teile["erkennen"].median_ms
        raus["woerter"] = (tr("Erkennen {zeit}", zeit=sekunden(ms)), kurz(ms))
    if teile["ki"].gemessen:
        ms = teile["ki"].median_ms
        raus["format"] = (tr("KI {zeit}", zeit=sekunden(ms)), kurz(ms))
    if a.diktate:
        prozent = a.werte.glatt * 100 // a.diktate
        raus["text"] = (_glatt_satz(a.werte.glatt, a.diktate), tr("{n} % glatt", n=prozent))
    return raus


# -- Wo die Zeit bleibt -------------------------------------------------------------------------

SCHRITTE = (("erkennen", N_("Erkennen")), ("ki", N_("KI")), ("einfuegen", N_("Einfügen")))


def zeitschritte(a: Auswertung) -> list[tuple[str, int]]:
    """(Name, Median in ms), nur was gemessen ist."""
    teile = a.werte.anteile
    return [(tr(name), teile[k].median_ms) for k, name in SCHRITTE if teile[k].gemessen]


def zeitgrundlage(a: Auswertung) -> str:
    teile, alle = a.werte.anteile, ganzzahl(a.diktate)
    saetze = [tr("Jeweils der mittlere Wert.")]
    if teile["ki"].gemessen < teile["erkennen"].gemessen:
        saetze.append(tr("Die KI lief bei {n} von {alle} Diktaten.",
                         n=ganzzahl(teile["ki"].gemessen), alle=alle))
    n = teile["einfuegen"].gemessen
    if not n:
        saetze.append(tr("Wie lange das Einfügen dauert, misst Fleech erst bei neuen Diktaten."))
    elif n < a.diktate:
        saetze.append(tr("Das Einfügen ist bei {n} von {alle} Diktaten gemessen.",
                         n=ganzzahl(n), alle=alle))
    return " ".join(saetze)


def tageswert(w: Tageswert) -> str:
    """Ein Tag im Diagramm als Zeile, ohne Maus zu lesen."""
    return tagessatz(w).replace("\n", " · ")


def tageserklaerung(a: Auswertung) -> str:
    return tr("Die letzten {n} Tage. Der Punkt ist der mittlere Wert eines Tages, der Strich "
              "reicht bis zu dem, den neun von zehn Diktaten nicht überschritten. Kurze Striche "
              "heißen: Es läuft gleichmäßig. Tage ohne Diktat bleiben leer.",
              n=DIAGRAMMTAGE[a.zeitraum])


# -- Wo es hakte ----------------------------------------------------------------------------------


def trendwarnung(trend: tuple) -> str:
    """Nur bei genug Diktaten und deutlichem Anstieg, sonst wäre jede Schwankung ein Alarm."""
    jetzt, davor, gesehen = trend
    if gesehen < 5 or jetzt < 0.25 or jetzt <= davor * 1.5:
        return ""
    return tr("In den letzten drei Tagen kamen {jetzt} % unbereinigt an, in den drei Tagen davor "
              "{davor} %. Läuft die KI noch, und stimmt das Modell?",
              jetzt=round(jetzt * 100), davor=round(davor * 100))


# -- Was du gesprochen hast ---------------------------------------------------------------------------


def gesprochen(a: Auswertung) -> list[str]:
    s = a.stats
    teile = [tr("{diktate}, zusammen {woerter}.", diktate=diktate(s.total_dictations),
                woerter=woerter(s.total_words))]
    if s.total_audio_seconds > 0:
        teile.append(tr("Gesprochen hast du {zeit}, im Schnitt {n} Wörter pro Minute.",
                        zeit=_dauer(s.total_audio_seconds), n=round(s.wpm)))
    if s.corrected_words:
        teile.append(tr("Fleech hat {woerter} verbessert oder entfernt.",
                        woerter=woerter(s.corrected_words)))
    return teile


def ersparnis(a: Auswertung, tipptempo: int) -> str:
    """Satz mit dem Platzhalter {tempo}. Die Annahme steht dabei, sonst wäre die Zahl eine
    Behauptung."""
    gespart = a.werte.zahlen.gespart(tipptempo)
    if gespart < 1:
        return tr("Wenn du {tempo} Wörter pro Minute tippst, hat dir das noch keine Zeit gespart.")
    return tr("Wenn du {tempo} Wörter pro Minute tippst, hat dir das {zeit} gespart.",
              tempo="{tempo}", zeit=_dauer(gespart))


def buchvergleich(a: Auswertung) -> str:
    """Wechselt nur, wenn wirklich 1000 Wörter dazugekommen sind (fester Seed)."""
    n = int(a.stats.lifetime_words or 0)
    satz = word_milestone(n, rng=random.Random(n // 1000))
    return satz[:1].upper() + satz[1:]


# -- Zugeklappt --------------------------------------------------------------------------------------------


def serie(stats) -> str:
    if not stats.longest_streak:
        return ""
    jetzt = (tr("Gerade 1 Tag in Folge.") if stats.streak == 1
             else tr("Gerade {n} Tage in Folge.", n=stats.streak))
    return jetzt + " " + (tr("Die längste Serie war 1 Tag.") if stats.longest_streak == 1
                          else tr("Die längste Serie waren {n} Tage.", n=stats.longest_streak))


def kalendertext(je_tag: dict) -> str:
    """Was der Kalender nur mit Farbe zeigt."""
    if not je_tag:
        return ""
    tag, n = max(je_tag.items(), key=lambda p: (p[1], p[0]))
    return tr("Ein Kästchen je Tag, je kräftiger, desto mehr. Am meisten waren es am {tag}: "
              "{diktate}.", tag=datum(_dt.date.fromisoformat(tag)), diktate=diktate(n))


def muster(a: Auswertung) -> str:
    """Tageszeit erst ab zwei Tagen, Wochentag erst ab sieben: „Heute“ hat nur einen."""
    s, tage = a.stats, TAGE[a.zeitraum] or 10_000
    saetze = []
    if s.productive_daypart and tage >= 2:
        saetze.append(tr("Du diktierst am meisten {zeit}.",
                         zeit=tr(TAGESZEITEN.get(s.productive_daypart, s.productive_daypart))))
    if s.productive_weekday and tage >= 7:
        saetze.append(tr("Dein aktivster Wochentag ist {tag}.", tag=tr(s.productive_weekday)))
    if not saetze:
        saetze.append(tr("Für ein Muster reicht ein längerer Zeitraum.") if s.productive_daypart
                      else tr("Für ein Muster sind es noch zu wenige Diktate."))
    if a.befehle:
        # Die Befehlsarten stammen aus `commands.classify_command` (deutsch).
        saetze.append(tr("Befehle: {teile}", teile=" · ".join(
            f"{tr(name)} {n}×" for name, n in a.befehle)))
    return " ".join(saetze)


def wegnamen() -> tuple:
    """Beschriftung der Routing-Stufen.

    „schnelles Modell / großes Modell" behauptet ein zweites, kleineres Modell, das es seit
    v3.5.0 nicht mehr gibt (cleanup_fast ist BEWUSST dasselbe, siehe config.yaml). Solange das
    so ist, heissen die Stufen „kurzer Weg" (weniger Pruefung) und „voller Weg".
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


def verarbeitung(stats) -> str:
    """Welche Wege die Diktate nahmen und wie viele als Rohtext ankamen."""
    anteile = stats.tier_shares or {}
    if not anteile:
        return ""
    return " · ".join([", ".join(f"{round(anteile[k] * 100)} % {name}"
                                 for k, name in wegnamen() if k in anteile),
                       tr("{n} % als Rohtext", n=round(stats.fallback_rate * 100))])
