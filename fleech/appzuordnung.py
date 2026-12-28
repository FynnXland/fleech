"""Was gilt in welcher App: Format, Ausnahmen nach Fenstertitel, Schnellwechsel. Ohne Qt.

Stand bis 7.5.0 in der Seite „Apps“ selbst. Gespeichert wird beim Format: `profil["apps"]`
enthält „prozess“ oder „prozess :: titel“ (`profiles.format_app_rule`). Welche Regel beim
Diktieren gewinnt, entscheidet allein `profiles.profil_fuer_app`.
"""

from __future__ import annotations

from typing import NamedTuple

from .profiles import format_app_rule, parse_app_rule, quickswitch_profiles

# Ab wie vielen Tagen ohne Sichtung eine zugewiesene App als verdächtig gilt. Bewusst
# großzügig: Es geht um Tippfehler und umbenannte Programme, nicht um seltene.
VERSCHOLLEN_TAGE = 30


def _profile(items) -> list[dict]:
    return [p for p in items or [] if isinstance(p, dict)]


# -- Lesen ---------------------------------------------------------------------------------


class Ausnahme(NamedTuple):
    format: str          # gespeicherter Name
    titel: str
    eintrag: str         # so, wie er in `apps` steht


def regeln_der_app(items, app: str) -> tuple[str, str, list[Ausnahme]]:
    """(erstes Format ohne Titel-Bedingung, letztes, Ausnahmen). Erstes und letztes sind nur
    dann verschieden, wenn die Datei von Hand geändert wurde; `weise_app_zu` räumt auf."""
    feste, ausnahmen = [], []
    for p in _profile(items):
        for eintrag in p.get("apps", []):
            prozess, titel = parse_app_rule(eintrag)
            if prozess.lower() != app.lower():
                continue
            name = str(p.get("name", ""))
            if titel:
                ausnahmen.append(Ausnahme(name, titel, eintrag))
            else:
                feste.append(name)
    return (feste[0], feste[-1], ausnahmen) if feste else ("", "", ausnahmen)


def zugewiesene(items) -> list[str]:
    """Alle Prozessnamen aus den Regeln, jeder einmal, in Listenreihenfolge."""
    namen: dict[str, str] = {}
    for p in _profile(items):
        for eintrag in p.get("apps", []):
            prozess = parse_app_rule(eintrag)[0]
            if prozess:
                namen.setdefault(prozess.lower(), prozess)
    return list(namen.values())


def verschollene(items, laufend, gesehen: dict, jetzt: float) -> dict[str, int]:
    """{prozess_klein: Tage seit dem letzten Diktat} für zugewiesene Apps, die weder laufen
    noch in den letzten `VERSCHOLLEN_TAGE` vorkamen. 0 heißt „noch nie gesehen“."""
    laeuft = {a.lower() for a in laufend}
    raus = {}
    for name in zugewiesene(items):
        schluessel = name.lower()
        if schluessel in laeuft:
            continue
        zuletzt = gesehen.get(schluessel)
        tage = 0 if zuletzt is None else int((jetzt - zuletzt) // 86400)
        if zuletzt is None or tage >= VERSCHOLLEN_TAGE:
            raus[schluessel] = tage
    return raus


def waehlbare(haeufig, laufend, schon, hoechstens: int = 20) -> list[str]:
    """Apps zum Zuordnen: die meistbenutzten zuerst, dann die laufenden."""
    weg = {a.lower() for a in schon}
    raus: dict[str, str] = {}
    for name in [*haeufig, *laufend]:
        if name.lower() not in weg:
            raus.setdefault(name.lower(), name)
    return list(raus.values())[:hoechstens]


# -- Ausnahmen nach Fenstertitel --------------------------------------------------------------


def setze_ausnahme(items, app: str, titel: str, ziel: str) -> bool:
    """Dieselbe Titel-Bedingung gibt es nie zweimal: Sonst hinge dieselbe App an zwei
    Formaten, und die Reihenfolge der Liste entschiede."""
    profile = _profile(items)
    treffer = next((p for p in profile if str(p.get("name", "")) == ziel), None)
    if not app or not titel or treffer is None:
        return False
    gleich = (app.lower(), titel.lower())
    for p in profile:
        p["apps"] = [e for e in p.get("apps", [])
                     if tuple(t.lower() for t in parse_app_rule(e)) != gleich]
    treffer.setdefault("apps", []).append(format_app_rule(app, titel))
    return True


def entferne(items, name: str, eintrag: str) -> int | None:
    """Ausnahme aus dem Format nehmen. Rückgabe: ihre Stelle in `apps`, damit
    `lege_zurueck` sie genau dort wieder einsetzt; None, wenn es sie nicht gab."""
    for profil in _profile(items):
        if str(profil.get("name", "")) != name:
            continue
        apps = profil.get("apps", [])
        if eintrag in apps:
            stelle = apps.index(eintrag)
            apps.pop(stelle)
            return stelle
        return None
    return None


def lege_zurueck(items, name: str, eintrag: str, stelle: int) -> bool:
    """Gegenstück zu `entferne`. False, wenn das Format inzwischen fehlt."""
    for profil in _profile(items):
        if str(profil.get("name", "")) == name:
            apps = profil.setdefault("apps", [])
            if eintrag not in apps:
                apps.insert(min(stelle, len(apps)), eintrag)
            return True
    return False


# -- Schnellwechsel je App -----------------------------------------------------------------------


def _app_quick(profile) -> dict:
    # Nur lesen: Ansehen darf auch an einer verunglückten Datei nichts ändern.
    vorhanden = getattr(profile, "app_quick", None)
    return vorhanden if isinstance(vorhanden, dict) else {}


def schnellwechsel(profile, app: str) -> list[tuple[str, bool]]:
    """(Format, angehakt) für jedes Format, das überhaupt im Schnellwechsel steht. Was dort
    ausgeblendet ist, kann eine App nicht zurückholen: Zwei Schalter für dieselbe Frage
    übersteuerten sich sonst stillschweigend. Ohne Eintrag für die App gilt alles."""
    erlaubt = {str(n).lower() for n in (_app_quick(profile).get(app.lower()) or [])}
    return [(n, not erlaubt or n.lower() in erlaubt) for n in quickswitch_profiles(profile.items)]


def setze_schnellwechsel(profile, app: str, angehakt: list[str]) -> None:
    speicher = profile.app_quick = _app_quick(profile)
    # Alles angehakt ist kein Sonderfall, sonst fröre die App auf dem heutigen Stand ein, und
    # ein später angelegtes Format tauchte dort nie auf. Nichts angehakt hieße „hier gar kein
    # Format“ und ließe sich mit der Taste nicht mehr verlassen.
    if angehakt and len(angehakt) < len(quickswitch_profiles(profile.items)):
        speicher[app.lower()] = angehakt
    else:
        speicher.pop(app.lower(), None)


# -- Abgelehnte Vorschläge --------------------------------------------------------------------------


def abgelehnte(profile) -> list:
    liste = getattr(profile, "vorschlag_ignores", None)
    return liste if isinstance(liste, list) else []


def lehne_ab(profile, app: str) -> None:
    liste = profile.vorschlag_ignores = abgelehnte(profile)
    if app.lower() not in {str(a).lower() for a in liste}:
        liste.append(app.lower())


def frag_wieder(profile, app: str) -> None:
    """Gegenstück zu `lehne_ab`."""
    profile.vorschlag_ignores = [a for a in abgelehnte(profile)
                                 if str(a).lower() != app.lower()]


# -- Rückgängig -----------------------------------------------------------------------------------------


def merke_apps(items) -> list[tuple[dict, list | None]]:
    """Alle Zuordnungen, wie sie gerade sind. Eine App umzuhängen, ändert zwei Formate."""
    return [(p, list(p["apps"]) if isinstance(p.get("apps"), list) else None)
            for p in _profile(items)]


def setze_apps(stand: list[tuple[dict, list | None]]) -> None:
    for profil, apps in stand:
        if apps is None:
            profil.pop("apps", None)
        else:
            profil["apps"] = list(apps)
