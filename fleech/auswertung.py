"""Alles, was die Statistik zu einem Zeitraum zeigt, in einem Rutsch gelesen. Ohne Qt.

Rechnet über den ganzen Verlauf und gehört in den Hintergrund. Gezählt und gemessen wird in
`kennzahlen.py` und `history.py`; hier steht nur, was zusammengehört.
"""

from __future__ import annotations

import datetime as _dt
import logging
import time
from dataclasses import dataclass

from .history import HistoryStore, Stats
from .kennzahlen import Messwerte
from .varianten import vorschlaege

log = logging.getLogger(__name__)

TAGE = {"day": 1, "week": 7, "month": 30, "all": None}
# So viele Tage zeigt das Diagramm. „Heute“ allein wäre ein einzelner Punkt.
DIAGRAMMTAGE = {"day": 14, "week": 14, "month": 30, "all": 90}
# So viele Vorschläge werden geholt; was davon schon entschieden ist, fällt beim Zeigen weg.
VORRAT = 12


def seit(zeitraum: str, jetzt: float | None = None) -> float | None:
    """Beginn des Zeitraums, None = alles. „Heute“ heißt seit Mitternacht, nicht 24 Stunden."""
    jetzt = time.time() if jetzt is None else jetzt
    if zeitraum == "day":
        return _dt.datetime.combine(_dt.date.fromtimestamp(jetzt), _dt.time()).timestamp()
    tage = TAGE.get(zeitraum)
    return jetzt - tage * 86400 if tage else None


@dataclass(frozen=True)
class Auswertung:
    zeitraum: str
    stats: Stats
    werte: Messwerte
    formate: dict           # Name → Diktate, "" = ohne Angabe
    befehle: list           # (Art, Anzahl)
    varianten: list         # `varianten.Variantenfrage`
    korrekturen: list       # (falsch, richtig, Anzahl)
    trend: tuple            # `HistoryStore.fallback_trend`
    bestand: dict

    @property
    def diktate(self) -> int:
        """Diktate, die noch im Verlauf stehen. Nur für sie gibt es Zeiten und Gründe."""
        return self.werte.zahlen.diktate

    @property
    def abgelaufen(self) -> int:
        """Diktate jenseits der Aufbewahrung: Von ihnen sind nur Zahlen geblieben."""
        return self.stats.total_dictations - self.diktate


def _gedaechtnis(kontext_fn):
    try:
        return kontext_fn() if kontext_fn is not None else None
    except Exception:
        log.debug("Gedächtnis für Varianten nicht lesbar.", exc_info=True)
        return None


def lies(store: HistoryStore, zeitraum: str, kontext_fn=None) -> Auswertung:
    """Lässt sich der Verlauf nicht lesen, kommt die Ausnahme heraus."""
    ab = seit(zeitraum)
    werte = store.messwerte(ab, time.time() - DIAGRAMMTAGE[zeitraum] * 86400)
    return Auswertung(
        zeitraum, store.stats(since=ab), werte, store.format_nutzung(ab or 0),
        store.command_kinds(since=ab), vorschlaege(store, _gedaechtnis(kontext_fn), limit=VORRAT),
        store.top_corrections(limit=VORRAT), store.fallback_trend(), store.bestand())
