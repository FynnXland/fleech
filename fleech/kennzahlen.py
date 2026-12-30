"""Kennzahlen eines Zeitraums aus dem Verlauf: Diktate, Woerter, Zeitersparnis, Wartezeit.

Kennt weder Pfade noch Verbindung — `history.py` reicht die offene Verbindung herein,
wie bei `kiverlauf.py`. Gezaehlt werden nur Diktate, die noch im Verlauf stehen: Fuer
abgelaufene gibt es nur Tagessummen (`tagesbilanz`), keine Wartezeiten.
"""

from __future__ import annotations

import datetime as _dt
import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import gruende

# Annahme fuer „gespart gegenueber Tippen": Woerter pro Minute auf der Tastatur. 40 ist
# ein ueblicher Wert fuer geuebte Schreiber; in der Statistik einstellbar.
TIPPTEMPO = 40

# Vom Loslassen bis zum Text, soweit gemessen. Das Einfuegen misst Fleech erst spaeter mit;
# aeltere Diktate tragen dort 0, bei ihnen fehlen also einige Hundertstel.
_WARTEN = "(stt_ms + llm_ms + einfuegen_ms)"

# Ab dieser Ladezeit (ms) musste die KI erst geladen werden. Auch ein geladenes Modell
# meldet einige Millisekunden.
LADEN_AB_MS = 500
_LADEN = "(SELECT COALESCE(SUM(laden_ms), 0) FROM ki_aufrufe a WHERE a.diktat = dictations.id)"


@dataclass(frozen=True)
class Kennzahlen:
    diktate: int = 0
    woerter: int = 0
    sprechsekunden: float = 0.0
    wartesekunden: float = 0.0        # Summe
    wartezeit_ms: int = 0             # Median je Diktat
    wartezeit_p90_ms: int = 0         # neun von zehn waren hoechstens so lang
    gemessen: int = 0                 # Diktate mit Wartezeit

    def gespart(self, tipptempo: int = TIPPTEMPO) -> float:
        """Sekunden, die Tippen laenger gedauert haette. Nie negativ: Wer langsam
        spricht, hat nichts verloren, was hier stehen muesste."""
        tippen = self.woerter / max(1, tipptempo) * 60
        return max(0.0, tippen - self.sprechsekunden - self.wartesekunden)


def perzentil(sortiert: list, q: float) -> int:
    """Nearest-rank auf einer BEREITS sortierten Liste. Median und p90 statt
    Mittelwert: Der ueberzeichnet kurze, haeufige Faelle durch seltene Kaltstarts."""
    if not sortiert:
        return 0
    return int(sortiert[max(0, min(len(sortiert), math.ceil(q * len(sortiert))) - 1)])


def zeitraum(con, von: float | None = None, bis: float | None = None) -> Kennzahlen:
    teile, werte = [], []
    if von is not None:
        teile.append("ts >= ?")
        werte.append(float(von))
    if bis is not None:
        teile.append("ts < ?")
        werte.append(float(bis))
    wo = " WHERE " + " AND ".join(teile) if teile else ""
    n, woerter, sekunden = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(words), 0), COALESCE(SUM(audio_seconds), 0) "
        "FROM dictations" + wo, werte).fetchone()
    warten = sorted(z[0] for z in con.execute(
        f"SELECT {_WARTEN} FROM dictations" + wo + (" AND " if wo else " WHERE ")
        + _WARTEN + " > 0", werte))
    return Kennzahlen(n, woerter, float(sekunden), sum(warten) / 1000,
                      perzentil(warten, 0.5), perzentil(warten, 0.9), len(warten))


@dataclass(frozen=True)
class Anteil:
    median_ms: int = 0
    gemessen: int = 0                 # in so vielen Diktaten


def anteile(con, seit: float | None = None) -> dict[str, Anteil]:
    """Wohin die Wartezeit geht: je Schritt der Median ueber die Diktate, in denen er
    gemessen ist. Was nie gemessen wurde, hat `gemessen` 0 und keinen Wert."""
    raus = {}
    for name, spalte in (("erkennen", "stt_ms"), ("ki", "llm_ms"), ("einfuegen", "einfuegen_ms")):
        werte = [z[0] for z in con.execute(
            f"SELECT {spalte} FROM dictations WHERE {spalte} > 0 AND ts >= ? ORDER BY {spalte}",
            (float(seit or 0),))]
        raus[name] = Anteil(perzentil(werte, 0.5), len(werte))
    return raus


def haken(con, seit: float | None = None) -> tuple[int, list[tuple[str, int]]]:
    """(glatt angekommene Diktate, [(Grund, Diktate mit diesem Grund)], haeufigste zuerst).

    Glatt heisst: kein Grund im Verlauf, nicht unbereinigt eingefuegt und die KI musste
    nicht erst geladen werden. Ein Diktat kann mehrere Gruende haben, je Grund zaehlt es
    einmal."""
    glatt, zaehler = 0, Counter()
    for grund, status, laden in con.execute(
            f"SELECT reason, status, {_LADEN} FROM dictations WHERE ts >= ?",
            (float(seit or 0),)):
        hier = {gruende.schluessel(t) for t in grund.split(gruende.TRENNER) if t.strip()}
        if not hier and status == "fallback":
            hier.add(gruende.OHNE_ANGABE)
        if laden >= LADEN_AB_MS:
            hier.add(gruende.KI_GELADEN)
        glatt += not hier
        zaehler.update(hier)
    return glatt, sorted(zaehler.items(), key=lambda p: (-p[1], p[0]))


def haken_bedingung(grund: str) -> tuple[str, list]:
    """Die SQL-Bedingung zu einem Grund aus `haken`: genau die Diktate, die er zaehlt."""
    if grund == gruende.KI_GELADEN:
        return f"{_LADEN} >= ?", [LADEN_AB_MS]
    if grund == gruende.OHNE_ANGABE:
        return "status = 'fallback' AND TRIM(reason) = ''", []
    # `instr` statt LIKE: kein Zeichen im Grund ist dort ein Platzhalter.
    return "instr(? || reason, ?) > 0", [gruende.TRENNER, gruende.TRENNER + grund]


# Darunter waere „neun von zehn“ einfach das langsamste.
NEUN_VON_ZEHN_AB = 10


@dataclass(frozen=True)
class Tageswert:
    tag: _dt.date
    diktate: int
    median_ms: int
    p90_ms: int


def wartezeit_je_tag(con, seit: float) -> list[Tageswert]:
    """Median und p90 der Wartezeit je Kalendertag, aeltester zuerst. Tage ohne
    Messwert fehlen — sie sind nicht null Sekunden lang."""
    tage = defaultdict(list)
    for tag, ms in con.execute(
            f"SELECT date(ts, 'unixepoch', 'localtime'), {_WARTEN} FROM dictations "
            f"WHERE ts >= ? AND {_WARTEN} > 0", (float(seit),)):
        tage[tag].append(ms)
    return [Tageswert(_dt.date.fromisoformat(tag), len(w), perzentil(sorted(w), 0.5),
                      perzentil(sorted(w), 0.9)) for tag, w in sorted(tage.items())]


@dataclass(frozen=True)
class Modellwert:
    modell: str
    diktate: int
    median_ms: int                    # nur die KI, ohne Erkennung
    zuletzt: float


def je_modell(con, seit: float | None = None) -> list[Modellwert]:
    """Tempo je KI-Modell, das zuletzt benutzte zuerst — der Vergleich nach einem
    Modellwechsel. Diktate, bei denen die KI erst geladen wurde, zaehlen nicht: Sie
    messen die Festplatte, nicht das Modell."""
    gruppen: dict[str, list] = defaultdict(list)
    letzte: dict[str, float] = {}
    for modell, ms, ts in con.execute(
            "SELECT a.modell, SUM(a.ms), d.ts FROM ki_aufrufe a "
            "JOIN dictations d ON d.id = a.diktat "
            "WHERE a.fehler = '' AND a.modell != '' AND a.ms > 0 AND d.ts >= ? "
            "GROUP BY a.diktat, a.modell HAVING SUM(a.laden_ms) < ?",
            (float(seit or 0), LADEN_AB_MS)):
        gruppen[modell].append(ms)
        letzte[modell] = max(letzte.get(modell, 0), ts)
    return sorted((Modellwert(m, len(w), perzentil(sorted(w), 0.5), letzte[m])
                   for m, w in gruppen.items()), key=lambda m: -m.zuletzt)


def letzte_zeiten(con, modell: str, erkennung: str, seit: float, n: int) -> tuple[list, list]:
    """Rohwerte fuer `empfehlung.erfahrung`, nur von den gerade benutzten Modellen:
    ([(Woerter, KI-ms ohne Laden, Zeitgrenze gerissen)], [(Ton in s, Erkennungs-ms)])."""
    ki = [(w, max(0, ms - laden), gruende.KI_FRIST in grund) for w, ms, laden, grund in con.execute(
        "SELECT d.words, SUM(a.ms), SUM(a.laden_ms), d.reason FROM ki_aufrufe a "
        "JOIN dictations d ON d.id = a.diktat WHERE a.modell = ? AND d.ts >= ? "
        "GROUP BY a.diktat HAVING SUM(a.fehler != '') = 0 OR instr(d.reason, ?) > 0 "
        "ORDER BY d.ts DESC LIMIT ?", (modell, float(seit), gruende.KI_FRIST, n))]
    erkannt = con.execute(
        "SELECT audio_seconds, stt_ms FROM dictations WHERE stt_modell = ? AND stt_ms > 0 "
        "AND ts >= ? ORDER BY ts DESC LIMIT ?", (erkennung, float(seit), n)).fetchall()
    return ki, [tuple(z) for z in erkannt]


@dataclass(frozen=True)
class Messwerte:
    zahlen: Kennzahlen
    anteile: dict
    glatt: int
    haken: list
    tage: list
    modelle: list


def messwerte(con, seit: float | None, tage_seit: float) -> Messwerte:
    glatt, gezaehlt = haken(con, seit)
    return Messwerte(zeitraum(con, seit), anteile(con, seit), glatt, gezaehlt,
                     wartezeit_je_tag(con, tage_seit), je_modell(con, seit))
