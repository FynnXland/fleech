"""Kennzahlen eines Zeitraums aus dem Verlauf: Diktate, Woerter, Zeitersparnis, Wartezeit.

Kennt weder Pfade noch Verbindung — `history.py` reicht die offene Verbindung herein,
wie bei `kiverlauf.py`. Gezaehlt werden nur Diktate, die noch im Verlauf stehen: Fuer
abgelaufene gibt es nur Tagessummen (`tagesbilanz`), keine Wartezeiten.
"""

from __future__ import annotations

import datetime as _dt
import math
from collections import defaultdict
from dataclasses import dataclass

# Annahme fuer „gespart gegenueber Tippen": Woerter pro Minute auf der Tastatur. 40 ist
# ein ueblicher Wert fuer geuebte Schreiber; in der Statistik einstellbar.
TIPPTEMPO = 40


@dataclass(frozen=True)
class Kennzahlen:
    diktate: int = 0
    woerter: int = 0
    sprechsekunden: float = 0.0
    wartesekunden: float = 0.0        # Summe
    wartezeit_ms: int = 0             # Median je Diktat
    wartezeit_p90_ms: int = 0         # neun von zehn waren hoechstens so lang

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
        "SELECT stt_ms + llm_ms FROM dictations" + wo + (" AND " if wo else " WHERE ")
        + "stt_ms + llm_ms > 0", werte))
    return Kennzahlen(n, woerter, float(sekunden), sum(warten) / 1000,
                      perzentil(warten, 0.5), perzentil(warten, 0.9))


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
            "SELECT date(ts, 'unixepoch', 'localtime'), stt_ms + llm_ms FROM dictations "
            "WHERE ts >= ? AND stt_ms + llm_ms > 0", (float(seit),)):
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
            "GROUP BY a.diktat, a.modell HAVING SUM(a.laden_ms) < 500", (float(seit or 0),)):
        gruppen[modell].append(ms)
        letzte[modell] = max(letzte.get(modell, 0), ts)
    return sorted((Modellwert(m, len(w), perzentil(sorted(w), 0.5), letzte[m])
                   for m, w in gruppen.items()), key=lambda m: -m.zuletzt)
