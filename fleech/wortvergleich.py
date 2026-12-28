"""Gesprochen gegen eingefügt, Wort für Wort — was gestrichen und was geändert wurde.

Ohne Qt und ohne Datenbank: Das Band zeichnet daraus seine Spur, der Verlauf seine
Markierungen. Groß- und Kleinschreibung und Satzzeichen zählen nicht als Änderung;
die setzt Fleech bei jedem Diktat.
"""

from __future__ import annotations

import difflib
from typing import NamedTuple

# Ab so vielen Wörtern zählt Tempo mehr als die letzte Genauigkeit.
LANG = 400


class Vergleich(NamedTuple):
    gehoert: list[tuple[str, bool]]      # (Wort, gestrichen?) in der Folge der Rohfassung
    eingefuegt: list[tuple[str, bool]]   # (Wort, von Fleech geändert?) im fertigen Text

    @property
    def gestrichen(self) -> int:
        return sum(weg for _wort, weg in self.gehoert)

    @property
    def geaendert(self) -> int:
        return sum(neu for _wort, neu in self.eingefuegt)


def _kern(wort: str) -> str:
    """Woran zwei Wörter als dasselbe erkannt werden."""
    return "".join(z for z in wort.casefold() if z.isalnum()) or wort


def vergleiche(roh: str, sauber: str) -> Vergleich:
    """Ein ersetztes Wort ist geändert, nicht gestrichen: Es steht ja etwas dafür da.
    Fallen bei einer Ersetzung Wörter weg („heute Abend, nein, morgen" → „morgen"),
    gelten die überzähligen vorn als gestrichen."""
    a, b = (roh or "").split(), (sauber or "").split()
    weg, neu = [False] * len(a), [False] * len(b)
    # Sehr häufige Wörter machen den genauen Vergleich langer Diktate langsam (gemessen:
    # 1,8 s bei 900 Wörtern voller Wiederholungen). Dort dienen sie nicht als Anker.
    folge = difflib.SequenceMatcher(a=[_kern(w) for w in a], b=[_kern(w) for w in b],
                                    autojunk=len(b) > LANG)
    for art, a1, a2, b1, b2 in folge.get_opcodes():
        if art == "equal":
            continue
        for i in range(b1, b2):
            neu[i] = True
        for i in range(a1, a2 - (b2 - b1)):
            weg[i] = True
    return Vergleich(list(zip(a, weg)), list(zip(b, neu)))
