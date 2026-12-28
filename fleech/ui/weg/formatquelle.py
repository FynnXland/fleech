"""Was die Station Format zeigt: Formate, ihre Apps und was dort zur Wahl steht. Ohne Qt.

Liest `settings.profiles` und den Verlauf, schreibt nichts. Geändert wird über
`formatpflege` und `appzuordnung`.
"""

from __future__ import annotations

import logging
import time
from typing import NamedTuple

from ... import appzuordnung as zuordnung
from ... import formatpflege as pflege
from ...formatpflege import aufzaehlung
from ...i18n import tr
from ...profiles import anzeigename, profile_color
from .appsvorschlaege import vorschlaege
from .titelvorschlag import angebot, merke, segmente
from .diktatbild import app_name

log = logging.getLogger(__name__)

TITEL_KURZ = 40


def klammern(text: str) -> str:
    """Fremder Text in einem Satz: Seine geschweiften Klammern sind keine Platzhalter."""
    return text.replace("{", "{{").replace("}", "}}")


def kurz(text: str, laenge: int = TITEL_KURZ) -> str:
    return text if len(text) <= laenge else text[:laenge - 1].rstrip() + "…"


class Kopfzeile(NamedTuple):
    name: str
    wo: str
    was: str
    farbe: str
    ruht: bool = False       # Formate sind aus, dieses gilt deshalb nirgends


class Formatquelle:
    def __init__(self, settings, store, laufende, gedaechtnis=None):
        """`laufende()` → Prozessnamen offener Fenster, `gedaechtnis()` → `KontextSpeicher`."""
        self.settings, self.store = settings, store
        self._laufende, self._gedaechtnis = laufende, gedaechtnis
        self.fenster: list = []                      # zuletzt gesehene, neueste zuerst
        self.nutzung: dict = {}
        self.verschollen: dict[str, int] = {}
        self._gelernt: dict[str, list] = {}

    @property
    def items(self) -> list:
        return self.settings.profiles.items

    @property
    def aus(self) -> bool:
        """Formate sind ausgeschaltet: Überall gilt Standard, alles andere ruht."""
        return not self.settings.profiles.enabled

    def lies(self) -> None:
        """Verlauf und offene Fenster neu ansehen."""
        self._gelernt = {}
        self.nutzung = self.store.format_nutzung(time.time() - pflege.NUTZUNG_TAGE * 86400)
        self.verschollen = zuordnung.verschollene(
            self.items, self.laufende(), self.store.last_seen_apps(), time.time())

    def laufende(self) -> list[str]:
        try:
            return self._laufende()
        except Exception:
            log.debug("Fensterliste nicht abrufbar.", exc_info=True)
            return []

    # -- Formate ----------------------------------------------------------------------------

    def formate(self) -> list[dict]:
        """In der Reihenfolge des Schnellwechsels, Standard („überall sonst“) am Ende."""
        return pflege.geordnete(self.items) + [
            p for p in self.items if isinstance(p, dict) and p.get("default")]

    def geltende(self) -> list[dict]:
        """Was die Liste zeigt: alle, oder nur Standard, solange Formate aus sind."""
        return [p for p in self.formate() if p.get("default") or not self.aus]

    def ruhe_satz(self) -> str:
        """Was gilt, solange Formate aus sind, und dass nichts verloren ist."""
        name = next((pflege.name_von(p) for p in self.geltende()), "")
        n = len(self.formate()) - len(self.geltende())
        satz = (tr("Jedes Diktat bekommt „{name}“.", name=name) if name else
                tr("Für jedes Diktat gilt, was unter „KI“ und bei „Wörter“ steht."))
        if n:
            satz += " " + (tr("Dein anderes Format ruht und bleibt gespeichert.") if n == 1 else
                           tr("Deine {n} anderen Formate ruhen und bleiben gespeichert.", n=n))
        return satz

    def ausnahmen(self, profil: dict) -> list[tuple[str, zuordnung.Ausnahme]]:
        """(App, Ausnahme): was hierher führt, und was von hier wegführt."""
        eigene = {a.lower() for a in pflege.feste_apps(profil)[0]}
        name, raus = str(profil.get("name", "")), []
        for app in zuordnung.zugewiesene(self.items):
            fest, _letztes, regeln = zuordnung.regeln_der_app(self.items, app)
            hier = app.lower() in eigene or (profil.get("default") and not fest)
            raus += [(app, r) for r in regeln if hier or r.format == name]
        return raus

    def kopf(self, profil: dict) -> Kopfzeile:
        apps, titel = pflege.feste_apps(profil)
        if profil.get("default"):
            wo = tr("überall") if self.aus else tr("überall sonst")
        elif apps:
            wo = tr("in {apps}", apps=aufzaehlung([app_name(a) for a in apps]))
        else:
            wo = tr("bei bestimmten Fenstertiteln") if titel else tr("nur von Hand")
        was = pflege.beschreibung(profil)
        teile = [was[:1].upper() + was[1:]]
        if self.aus:                                 # Apps und Fenstertitel zählen gerade nicht
            return Kopfzeile(pflege.name_von(profil), wo, teile[0], profile_color(profil),
                             not profil.get("default"))
        teile += [tr("Titel mit „{titel}“ wird {format}", titel=kurz(r.titel, 24),
                     format=anzeigename(r.format))
                  for _app, r in self.ausnahmen(profil) if r.format != profil.get("name")][:1]
        fraglich = [app_name(a) for a in apps if self.verschollen.get(a.lower()) == 0]
        if fraglich:
            teile.append(tr("{app} noch nie gesehen", app=fraglich[0]))
        return Kopfzeile(pflege.name_von(profil), wo, ". ".join(teile), profile_color(profil))

    def fraglich(self, profil: dict) -> str:
        """Ein Satz zu Apps, die Fleech lange nicht gesehen hat: meist ein anderer Name."""
        apps = [(app_name(a), self.verschollen.get(a.lower())) for a in pflege.feste_apps(profil)[0]]
        nie = [name for name, tage in apps if tage == 0]
        lange = [name for name, tage in apps if tage]
        saetze = []
        if nie:
            saetze.append(tr("Noch nie gesehen: {apps}. Vielleicht heißt das Programm inzwischen "
                             "anders.", apps=aufzaehlung(nie)))
        if lange:
            saetze.append(tr("Seit über {n} Tagen nicht gesehen: {apps}.",
                             n=zuordnung.VERSCHOLLEN_TAGE, apps=aufzaehlung(lange)))
        return "\n".join(saetze)

    def lange_unbenutzt(self) -> str:
        return pflege.unbenutzt_satz(self.items, self.nutzung)

    # -- Apps ---------------------------------------------------------------------------------

    def apps(self, ohne=(), erst=()) -> list[tuple[str, str, str]]:
        """(Prozess, Name, wohin er heute gehört) zum Auswählen."""
        haeufig = [a for a, _worte, _s in self.store.stats().app_usage or []]
        bekannt = zuordnung.waehlbare([*erst, *haeufig], [
            *self.laufende(), *zuordnung.zugewiesene(self.items)], ohne, 40)
        raus = []
        for app in bekannt:
            fest = zuordnung.regeln_der_app(self.items, app)[0]
            raus.append((app, app_name(app), tr("Jetzt: {format}", format=anzeigename(fest))
                         if fest else ""))
        return raus

    def vorschlaege(self) -> list:
        if self.aus:
            return []
        return vorschlaege(*self.store.app_nutzung(), self.items,
                           zuordnung.abgelehnte(self.settings.profiles))

    # -- Fenstertitel ---------------------------------------------------------------------------

    def merke_fenster(self, app: str, titel: str) -> None:
        self.fenster = merke(self.fenster, app, titel)

    def titel_zur_wahl(self, app: str) -> list[str]:
        """Der feste Teil des Titels zuerst: Ein ganzer Titel ist fast immer zu genau."""
        ganzer, herkunft = angebot(self.fenster, app)
        raus = segmente(self.fenster, app, self._gelernte(app)) if app else []
        if ganzer and herkunft.lower() == app.lower():
            raus.append(ganzer)
        klein = [t.lower() for t in raus]
        return [t for i, t in enumerate(raus) if t.lower() not in klein[:i]]

    def _gelernte(self, app: str) -> list:
        if app.lower() not in self._gelernt:
            gelernt: list = []
            try:
                speicher = self._gedaechtnis() if self._gedaechtnis else None
                if speicher is not None:
                    gelernt = [s for _app, s, _n in speicher.kontexte(app) if s]
            except Exception:
                log.debug("Titel-Segmente nicht abrufbar.", exc_info=True)
            self._gelernt[app.lower()] = gelernt
        return self._gelernt[app.lower()]
