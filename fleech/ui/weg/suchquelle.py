"""Was die Suche findet und in welcher Reihenfolge. Ohne Qt.

Einstellungen kommen aus dem Verzeichnis, Formate und Wörter aus `settings`, Diktate über
`history.search()`. Suchbegriffe stehen nur im Arbeitsspeicher: Hier wird nichts
protokolliert und nichts gespeichert.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from ...i18n import N_, tr
from ...profiles import parse_app_rule
from .diktatbild import app_name
from .listenquelle import Bausteinquelle, Listenquelle
from .verzeichnis import EINSTELLUNGEN

DIKTATE, WOERTER, EINSTELLUNG = 5, 5, 6     # so viele stehen ungefragt da
_APPS = 3
_AUSSCHNITT = 160

STATIONEN = {"stimme": N_("Stimme"), "woerter": N_("Wörter"), "format": N_("Format"),
             "allgemein": N_("Allgemein")}

# Frühere und geläufige Namen, die nirgends mehr zu lesen sind. Sie gelten in beiden Sprachen
# und werden nie angezeigt, darum ohne `tr()`.
WEITERE = {
    "taste": "hotkey shortcut tastenkürzel push to talk",
    "mikrofon": "mic microphone",
    "pille": "overlay",
    "toene": "sound sounds",
    "spiele": "gaming fullscreen vollbild",
    "nicht_stoeren": "dnd do not disturb",
    "sprache": "language stt",
    "woerter": "dictionary vokabular",
    "bausteine": "snippets",
    "befehle": "safeword trigger",
    "formate_an": "profil profile deaktivieren abschalten aktivieren",
    "formate": "profil profile app-profil",
    "schnellwechsel": "profil profile",
    "wer_formt": "ki ai llm provider modell cloud",
    "schluessel": "api-key",
    "modell": "llm",
    "oberflaeche": "language ui",
    "banner": "toast notification",
    "verlauf": "history datenschutz",
    "autostart": "autostart",
}

# Diese Sätze stehen nur da, wenn etwas anderes gewählt ist. Gefunden werden sie immer; der
# Treffer sagt dann, was fehlt, und führt zu dem Satz, an dem man es wählt.
UMWEGE = {
    "schluessel": ("wer_formt", N_("Einen API-Schlüssel braucht erst ein Cloud-Anbieter. "
                                   "Wähl ihn hier.")),
    "server": ("wer_formt", N_("Eine Adresse braucht erst ein eigener Server. Wähl ihn hier.")),
    "modell": ("wer_formt", N_("Ein Modell gibt es erst, wenn eine KI den Text formt.")),
    "ki_test": ("wer_formt", N_("Testen lässt sich erst, wenn eine KI den Text formt.")),
    "neuere_modelle": ("wer_formt", N_("Nach neueren Modellen sieht Fleech nicht bei „niemand“ "
                                       "und nicht bei einem eigenen Server.")),
    "ausweichen": ("wer_formt", N_("Ausweichen gibt es nur für die KI auf diesem Rechner.")),
    "ausweich_schluessel": ("ausweichen", N_("Dieser Schlüssel ist erst nötig, wenn ein "
                                             "Cloud-Anbieter einspringen soll.")),
    "format_wechseln": ("formate_an", N_("Zu wechseln gibt es nichts, solange Formate "
                                         "ausgeschaltet sind. Hier schaltest du sie ein.")),
    "schnellwechsel": ("formate_an", N_("Den Schnellwechsel gibt es nur, wenn Formate "
                                        "eingeschaltet sind. Das geht hier.")),
}


def _gross(text: str) -> str:
    """„Wörter“ und „Diktate“ stehen im englischen Katalog klein, für hinter einer Zahl."""
    return text[:1].upper() + text[1:]


def _station(schluessel: str) -> str:
    return _gross(tr(STATIONEN[schluessel]))


class Treffer(NamedTuple):
    art: str             # diktat, einstellung, format, wort, baustein, seite, alle, weitere
    titel: str
    neben: str = ""      # klein am rechten Rand
    ziel: object = None  # wohin: Schlüssel, Nummer, Eintrag … je nach `art`
    zeit: float = 0.0    # bei Diktaten
    filter: tuple = ()   # („text“|„app“, Wert): damit zeigt der Verlauf es sicher


class Gruppe(NamedTuple):
    titel: str
    treffer: list


# -- Vergleichen --------------------------------------------------------------------------


def norm(text: str) -> str:
    """„Safe-Word (Befehle)“ → „safeword befehle“: Bindestriche und Satzzeichen tippt niemand."""
    return " ".join(re.sub(r"[^\w\s/=>#@.+]", "", text.casefold().replace("…", " ")).split())


def rang(frage: str, namen: list[str], text: str) -> int | None:
    """0 = heißt genau so, 1 = beginnt so, 2 = ein Wort im Namen beginnt so, 3 = alle Wörter
    kommen vor, None = kein Treffer. `namen` und `text` sind schon `norm()`."""
    if not frage:
        return None
    if frage in namen:
        return 0
    if any(n.startswith(frage) for n in namen):
        return 1
    if any(f" {frage}" in f" {n}" for n in namen):
        return 2
    heu = f" {' '.join(namen)} {text}"
    # Ab drei Zeichen auch mitten im Wort: „lautstärke“ soll „Restlautstärke“ finden.
    if all(f" {t}" in heu or (len(t) >= 3 and t in heu) for t in frage.split()):
        return 3
    return None


def ausschnitt(text: str, frage: str) -> str:
    """Eine Zeile um die Fundstelle: In einem langen Diktat stünde sie sonst nicht da."""
    text = " ".join(text.split())
    stelle = text.casefold().find(frage.casefold())
    if stelle > 40:
        anfang = text.rfind(" ", 0, stelle - 20) + 1
        text = "… " + text[anfang:]
    return text[:_AUSSCHNITT]


# -- Einstellungen, Formate, Wörter ------------------------------------------------------------


# Was auf der Statistik steht und niemand unter ihrem Namen sucht
_IN_DER_STATISTIK = (
    N_("Wo die Zeit bleibt"), N_("Wo es hakte"), N_("Vorschläge"), N_("Wartezeit je Tag"),
    N_("Tipptempo in Wörtern pro Minute"), N_("Tempo je KI-Modell"), N_("Serie"),
    N_("Deine Muster"), N_("Speicher"))


class _Eintrag(NamedTuple):
    treffer: Treffer
    namen: list          # norm(), für den Rang
    text: str            # norm(), alles Übrige
    lesbar: list         # Namen, wie sie dastehen; [] = keine
    umweg: bool = False  # der Titel ist eine Erklärung


class Verzeichnis:
    """Alles außer Diktaten, einmal gelesen, wenn jemand zu suchen beginnt."""

    def __init__(self, settings, saetze: dict, formatkoepfe: list):
        """`saetze`: Schlüssel → (Satz mit den jetzigen Werten, steht er da?), `formatkoepfe`:
        (Eintrag in `settings`, `Kopfzeile`)."""
        self._einstellungen = [self._einstellung(k, saetze) for k in EINSTELLUNGEN]
        self._einstellungen.append(_Eintrag(
            Treffer("seite", tr("Statistik"), "", "insights"),
            [norm(tr("Statistik")), "insights", "auswertung"],
            norm(" ".join(tr(n) for n in _IN_DER_STATISTIK)), []))
        self._formate = [self._format(p, k) for p, k in formatkoepfe]
        self._woerter = self._liste("wort", Listenquelle(settings.output))
        self._bausteine = self._liste("baustein", Bausteinquelle(settings.output))

    @staticmethod
    def _einstellung(schluessel: str, saetze: dict) -> _Eintrag:
        e = EINSTELLUNGEN[schluessel]
        gewoehnlich = " ".join(re.sub(r"\{\w*\}", " ", tr(e.satz)).split())
        titel, da = saetze.get(schluessel, (gewoehnlich, True))
        ziel, umweg = schluessel, False
        while not da and ziel in UMWEGE:
            if not umweg:
                titel, umweg = tr(UMWEGE[ziel][1]), True
            ziel = UMWEGE[ziel][0]
            da = saetze.get(ziel, ("", True))[1]
        namen = [tr(n) for n in e.suche]
        weitere = WEITERE.get(schluessel, "")
        return _Eintrag(Treffer("einstellung", titel, _station(e.station), ziel),
                        [norm(n) for n in namen],
                        norm(f"{titel} {gewoehnlich} {tr(STATIONEN[e.station])} {weitere}"),
                        namen, umweg)

    @staticmethod
    def _format(profil: dict, kopf) -> _Eintrag:
        regeln = [parse_app_rule(a) for a in profil.get("apps") or []]
        apps = " ".join(f"{app_name(app)} {titel}" for app, titel in regeln)
        treffer = Treffer("format", f"{kopf.name} {kopf.wo}", tr("Format"), profil)
        if kopf.ruht:
            treffer = Treffer("einstellung", tr("„{name}“ ruht, Formate sind ausgeschaltet. Hier "
                                                "schaltest du sie ein.", name=kopf.name),
                              tr("Format"), "formate_an")
            # Nur unter dem eigenen Namen und seinen Apps, sonst stünde siebenmal dasselbe da.
            return _Eintrag(treffer, [norm(kopf.name)], norm(apps), [])
        return _Eintrag(treffer,
                        [norm(kopf.name)],
                        norm(f"{tr('Format')} {tr('Formate')} profil {kopf.wo} {kopf.was} {apps}"),
                        [])

    @staticmethod
    def _liste(art: str, quelle) -> list[_Eintrag]:
        raus = []
        for i, (z, roh) in enumerate(zip(quelle.zeilen(), quelle.roh())):
            rechts = " ".join(z.rechts.split())
            titel = (tr(quelle.ERSATZ, links=z.links, rechts=rechts[:_AUSSCHNITT]) if z.links
                     else rechts)
            raus.append(_Eintrag(Treffer(art, titel, _station("woerter"), (i, roh)),
                                 [norm(z.rechts), norm(z.links)], "", []))
        return raus

    # -- Finden ------------------------------------------------------------------------------

    @staticmethod
    def _finde(eintraege: list[_Eintrag], text: str) -> list[tuple[int, Treffer]]:
        frage = norm(text)
        raus = []
        for e in eintraege:
            r = rang(frage, e.namen, e.text)
            if r is None:
                continue
            t = e.treffer
            if t.art == "einstellung" and frage not in norm(t.titel):
                # Steht das Gesuchte nicht im Satz, sagt der Rand, unter welchem Namen er passt.
                name = min(e.lesbar, default="", key=lambda n: _naehe(frage, norm(n)))
                if name and rang(frage, [norm(name)], "") is not None:
                    t = t._replace(neben=f"{name}, {t.neben}")
            raus.append((r, t))
        return sorted(raus, key=lambda p: p[0])          # stabil: sonst Reihenfolge der Seite

    def einstellungen(self, text: str) -> list[tuple[int, Treffer]]:
        return self._finde(self._formate + self._einstellungen, text)

    def woerter(self, text: str) -> list[Treffer]:
        return [t for _r, t in self._finde(self._woerter, text)]

    def bausteine(self, text: str) -> list[Treffer]:
        return [t for _r, t in self._finde(self._bausteine, text)]


def _naehe(frage: str, name: str) -> tuple:
    r = rang(frage, [name], "")
    return (9 if r is None else r, len(name))


# -- Diktate --------------------------------------------------------------------------------


class Diktatfund(NamedTuple):
    treffer: list
    mehr: tuple = ()     # Filter, mit dem der Verlauf alle zeigt; () = es sind schon alle
    unlesbar: bool = False                   # dann sagt eine leere Liste nichts


def _schreibweisen(text: str) -> list[str]:
    """`history.search` unterscheidet bei Umlauten Groß und Klein (SQLite kennt nur ASCII)."""
    if text.isascii():
        return [text]
    return list(dict.fromkeys([text, text.lower(), text[:1].upper() + text[1:].lower(),
                               text.title()]))


def suche_diktate(store, text: str, wann) -> Diktatfund:
    """Diktate, in denen es steht, und solche aus einer App dieses Namens; neueste zuerst.

    Liest den ganzen Verlauf und gehört in den Hintergrund. `wann(zeitpunkt)` → „11:18“.
    Lässt er sich nicht lesen, kommt die Ausnahme heraus."""
    funde: dict[int, tuple[dict, tuple]] = {}
    voll = ()
    for form in _schreibweisen(text):
        geholt = store.search(text=form, limit=DIKTATE + 1, laut=True)
        if len(geholt) > DIKTATE:
            voll = voll or ("text", form)
        for e in geholt:
            funde.setdefault(e["id"], (e, ("text", form)))
    frage = norm(text)
    if len(frage) >= 2:
        apps = [a for a in store.last_seen_apps()
                if rang(frage, [norm(app_name(a))], "") in (0, 1, 2)][:_APPS]
        for app in apps:
            geholt = store.search(app=app, limit=DIKTATE + 1, laut=True)
            if len(geholt) > DIKTATE:
                voll = voll or ("app", app)
            for e in geholt:
                funde.setdefault(e["id"], (e, ("app", app)))
    neueste = sorted(funde.values(), key=lambda p: -p[0]["ts"])
    if not voll and len(neueste) > DIKTATE:
        voll = neueste[0][1]
    return Diktatfund([
        Treffer("diktat", ausschnitt(str(e["cleaned"] or ""), text), wann(e["ts"]), e["id"],
                e["ts"], filter_) for e, filter_ in neueste[:DIKTATE]], voll)


# -- Zusammen -------------------------------------------------------------------------------


def gruppen(verzeichnis: Verzeichnis, text: str, diktate: Diktatfund,
            alle_einstellungen: bool = False) -> list[Gruppe]:
    """Diktate, Einstellungen, Wörter, Bausteine. Heißt eine Einstellung so, steht sie oben."""
    raus = []
    liste = list(diktate.treffer)
    if diktate.mehr:
        art, wert = diktate.mehr
        liste.append(Treffer("alle", tr("Alle Diktate mit „{suche}“ zeigen", suche=wert)
                             if art == "text" else
                             tr("Alle Diktate aus {app} zeigen", app=app_name(wert)),
                             filter=diktate.mehr))
    if liste:
        raus.append(Gruppe(_gross(tr("Diktate")), liste))
    gefunden = verzeichnis.einstellungen(text)
    liste = [t for _r, t in gefunden]
    if len(liste) > EINSTELLUNG + 1 and not alle_einstellungen:
        rest = len(liste) - EINSTELLUNG
        liste = liste[:EINSTELLUNG] + [Treffer("weitere", tr("{n} weitere Einstellungen", n=rest))]
    if liste:
        raus.insert(0 if gefunden[0][0] <= 1 else 1, Gruppe(tr("Einstellungen"), liste))
    for titel, art, liste in ((tr("Deine Wörter"), "wort", verzeichnis.woerter(text)),
                              (tr("Textbausteine"), "baustein", verzeichnis.bausteine(text))):
        if len(liste) > WOERTER:
            liste = liste[:WOERTER] + [Treffer("alle", tr("Alle {n} zeigen", n=len(liste)),
                                               filter=(art, text))]
        if liste:
            raus.append(Gruppe(titel, liste))
    return raus
