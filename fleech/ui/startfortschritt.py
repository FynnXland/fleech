"""Wie weit der Start ist — ohne Qt, damit es sich pruefen laesst.

Der Balken luegt nicht: Einen ganzen Abschnitt gibt es erst, wenn der Schritt wirklich
fertig ist. Dazwischen naehert er sich dessen Ende nur an, damit man sieht, dass etwas
passiert — wie lange ein Modell genau laedt, weiss vorher niemand.
"""

from __future__ import annotations

import math
import time

from ..i18n import N_, tr

# Schluessel → (Text, Anteil am Balken, uebliche Dauer in s)
SCHRITTE = {
    "daten": (N_("Deine Daten werden geöffnet …"), 6, 0.5),
    "fenster": (N_("Fenster werden aufgebaut …"), 24, 3.0),
    "erkennung": (N_("Die Spracherkennung wird geladen …"), 40, 7.0),
    "ki": (N_("Die KI wird geladen …"), 30, 9.0),
}


class Startfortschritt:
    def __init__(self, uhr=time.monotonic):
        self._uhr = uhr
        self._beginn: dict[str, float] = {}
        self._fertig: set[str] = set()
        self.erkennung_ok = True

    def beginne(self, schritt: str) -> None:
        self._beginn.setdefault(schritt, self._uhr())

    def beende(self, schritt: str) -> None:
        self._fertig.add(schritt)

    @property
    def alles_fertig(self) -> bool:
        return self._fertig >= set(SCHRITTE)

    def anteil(self) -> float:
        summe = 0.0
        for name, (_text, gewicht, dauer) in SCHRITTE.items():
            if name in self._fertig:
                summe += gewicht
            elif name in self._beginn:
                t = self._uhr() - self._beginn[name]
                summe += gewicht * 0.9 * (1 - math.exp(-t / dauer))
        return summe / sum(g for _, g, _ in SCHRITTE.values())

    def text(self, taste: str = "") -> str:
        """Immer genau eine Zeile: was gerade laeuft."""
        offen = [n for n in SCHRITTE if n not in self._fertig]
        if not offen:
            if not self.erkennung_ok:
                return tr("Die Spracherkennung ließ sich nicht laden.")
            return tr("Bereit. Diktieren mit {taste}.", taste=taste) if taste else tr("Bereit.")
        if offen == ["ki"] and self.erkennung_ok:
            return tr("Du kannst schon diktieren. Die KI wird noch geladen …")
        return tr(SCHRITTE[offen[0]][0])
