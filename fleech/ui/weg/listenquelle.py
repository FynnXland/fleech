"""Woher eine Liste an der Station Wörter ihre Einträge hat und wie sie sie ändert. Ohne Qt.

Gespeichert bleibt alles, wie es ist: rohe Zeilen in `settings.output` („Begriff“,
„falsch => richtig“, „Kürzel => Text“) und das Gelernte in `kontext.db`. Zeilen, die
Fleech nicht auswertet (Notizen mit „#“), bleiben sichtbar und erhalten.
"""

from __future__ import annotations

from typing import NamedTuple

from ...i18n import N_, tr


class Zeile(NamedTuple):
    links: str           # was Fleech hört; "" bei einem einfachen Begriff
    rechts: str          # was dasteht
    neben: str = ""      # klein am Rand
    stumm: bool = False  # wirkt nicht (Notiz, unvollständig)


class Listenquelle:
    """Eine Liste roher Zeilen in `settings.output`."""

    PFEIL = "=>"
    # Beschriftung der Felder: was dasteht, was gehört wird
    FELDER = (N_("Richtig geschrieben"), N_("Fleech versteht stattdessen (falls bekannt)"))
    ERSATZ = N_("„{links}“ wird „{rechts}“")
    links_noetig = False
    mehrzeilig = False
    neu_moeglich = True
    als_text = N_("Eine Zeile je Eintrag: „Begriff“ oder „falsch => richtig“.")

    def __init__(self, output, feld: str = "dictionary"):
        self._output, self._feld = output, feld

    def roh(self) -> list[str]:
        return [str(z) for z in getattr(self._output, self._feld)]

    def setze_roh(self, zeilen: list[str]) -> None:
        # Dieselbe Liste weiterbenutzen: Andere Stellen hängen ihre Regeln an sie an.
        getattr(self._output, self._feld)[:] = zeilen

    def zeilen(self) -> list[Zeile]:
        return [self.lies(z) for z in self.roh()]

    def lies(self, roh: str) -> Zeile:
        roh = roh.strip()
        if roh.startswith("#"):
            return Zeile("", roh, tr("Notiz, wirkt nicht"), True)
        if self.PFEIL in roh:
            links, _, rechts = roh.partition(self.PFEIL)
            if links.strip() and rechts.strip():
                return Zeile(links.strip(), rechts.strip(), self._benutzt(rechts))
            return Zeile("", roh, tr("unvollständig, wirkt nicht"), True)
        return Zeile("", roh, self._benutzt(roh))

    def _benutzt(self, begriff: str) -> str:
        n = int(self._output.dictionary_usage.get(begriff.strip().lower(), 0))
        return tr("{n}-mal geschrieben", n=n) if n else ""

    def schreibe(self, links: str, rechts: str) -> str:
        links, rechts = " ".join(links.split()), self._text(rechts)
        return f"{links} {self.PFEIL} {rechts}" if links else rechts

    @staticmethod
    def _text(rechts: str) -> str:
        return " ".join(rechts.split())

    def pruefe(self, links: str, rechts: str, ausser: int = -1) -> str:
        """Warum sich das nicht merken lässt; "" = geht."""
        links, rechts = links.strip(), rechts.strip()
        if not rechts or (self.links_noetig and not links):
            return tr("Es fehlt noch etwas.")
        if self.PFEIL in links or (self.PFEIL in rechts and not self.mehrzeilig):
            return tr("„=>“ geht hier nicht: Es trennt die beiden Seiten in der Liste.")
        if links.startswith("#") or (not links and rechts.startswith("#") and ausser < 0):
            return tr("Mit „#“ am Anfang wäre es nur eine Notiz.")
        neu, gehoert = self.schreibe(links, rechts).lower(), " ".join(links.lower().split())
        bisher = self.lies(self.roh()[ausser]).links if ausser >= 0 else ""
        if " ".join(bisher.lower().split()) == gehoert:
            gehoert = ""              # ein schon gespeichertes Doppel bleibt änderbar
        for i, roh in enumerate(self.roh()):
            if i == ausser:
                continue
            if roh.strip().lower() == neu:
                return tr("Das steht schon in der Liste.")
            zeile = self.lies(roh)
            # Zweimal dasselbe links: Es wirkt nur die Zeile, die weiter oben steht
            # (`dictionary.apply_dictionary`, `textbausteine.zerlege`).
            if gehoert and not zeile.stumm and " ".join(zeile.links.lower().split()) == gehoert:
                return tr("Für „{links}“ steht schon „{rechts}“ in der Liste. Ändere lieber "
                          "diesen Eintrag.", links=zeile.links,
                          rechts=zeile.rechts.splitlines()[0])
        return ""

    def merke(self, links: str, rechts: str, stelle: int = -1) -> None:
        zeilen = self.roh()
        if 0 <= stelle < len(zeilen):
            zeilen[stelle] = self.schreibe(links, rechts)
        else:
            zeilen.append(self.schreibe(links, rechts))
        self.setze_roh(zeilen)

    def entnimm(self, stelle: int):
        zeilen = self.roh()
        roh = zeilen.pop(stelle)
        self.setze_roh(zeilen)
        return stelle, roh

    def lege_zurueck(self, sicherung) -> None:
        stelle, roh = sicherung
        zeilen = self.roh()
        zeilen.insert(min(stelle, len(zeilen)), roh)
        self.setze_roh(zeilen)


class Bausteinquelle(Listenquelle):
    FELDER = (N_("Text, der dann dasteht"), N_("Kürzel, das du sagst"))
    links_noetig = True
    mehrzeilig = True
    als_text = N_("Eine Zeile je Eintrag: „Kürzel => Text“. „\\n“ im Text ist eine neue Zeile.")

    def __init__(self, output):
        super().__init__(output, "textbausteine")

    def lies(self, roh: str) -> Zeile:
        zeile = super().lies(roh)
        if not zeile.stumm and not zeile.links:        # ohne Kürzel löst nichts aus
            return Zeile("", zeile.rechts, tr("unvollständig, wirkt nicht"), True)
        return zeile._replace(neben=zeile.neben if zeile.stumm else "",
                              rechts=zeile.rechts.replace("\\n", "\n"))

    @staticmethod
    def _text(rechts: str) -> str:
        return "\\n".join(z.rstrip() for z in rechts.strip().splitlines())


class Ignorierquelle(Listenquelle):
    neu_moeglich = False
    ERSATZ = N_("„{links}“ nicht durch „{rechts}“ ersetzen")

    def __init__(self, output):
        super().__init__(output, "dictionary_ignores")

    def _benutzt(self, begriff: str) -> str:
        return ""


class Gelerntquelle:
    """Begriffe aus dem Gedächtnis (`kontext.py`). Hier lässt sich nur vergessen."""

    neu_moeglich = False
    als_text = ""

    def __init__(self, speicher_fn):
        self._hole = speicher_fn
        self._begriffe: list[tuple[str, int]] = []

    def zeilen(self) -> list[Zeile]:
        speicher = self._hole()
        # Seltenes zuerst: Gezeigt wird von unten, das Häufigste steht dann oben.
        self._begriffe = speicher.alle_begriffe()[::-1] if speicher is not None else []
        return [Zeile("", b, tr("{n}-mal gehört", n=n)) for b, n in self._begriffe]

    def entnimm(self, stelle: int):
        speicher = self._hole()
        return speicher.entnehme(self._begriffe[stelle][0]) if speicher is not None else []

    def lege_zurueck(self, sicherung) -> None:
        speicher = self._hole()
        if speicher is not None:
            speicher.lege_zurueck(sicherung)

    def vergiss_alles(self) -> int:
        speicher = self._hole()
        return speicher.vergiss() if speicher is not None else 0
