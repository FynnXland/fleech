"""Formate beschreiben, anlegen, umbenennen und löschen — ohne Qt.

Stand bis 7.5.0 in der Seite „Formate“ selbst. Jetzt arbeiten die Seite und die Station
Format mit denselben Funktionen und ändern dieselben Einträge in `settings.profiles.items`.
Ein Format ist dort ein Dict (intern „Profil“, siehe `profiles.py`). Was darin steht und
hier niemand kennt, bleibt unangetastet.
"""

from __future__ import annotations

from enum import Enum

from .i18n import tr
from .profiles import anzeigename, parse_app_rule, profile_mode, profile_zielsprache
from .uebersetzung import anzeigename as sprachname

NUTZUNG_TAGE = 30

# Ausgabeform → Datei mit der Anweisung an die KI.
PROMPT_DATEIEN = {"": "cleanup", "summary": "summary", "email": "email",
                  "prompt": "prompt_engineer"}


def name_von(profil: dict) -> str:
    return anzeigename(str(profil.get("name", "") or "")) or tr("Format")


def beschreibung(profil: dict) -> str:
    """Was aus dem Diktat wird, in drei Worten."""
    text = {"email": tr("Anrede, Absätze, Gruß"), "summary": tr("gegliederte Liste"),
            "prompt": tr("klarer Auftrag an eine KI")}.get(profile_mode(profil))
    if text is None:
        text = {"minimal": tr("wie gesprochen, ohne KI"), "strong": tr("stark geglättet")}.get(
            str(profil.get("intervention") or ""), tr("bereinigt, fast wortgetreu"))
    ziel = profile_zielsprache(profil)
    return text + (" · " + tr("übersetzt in {sprache}", sprache=sprachname(ziel)) if ziel else "")


def feste_apps(profil: dict) -> tuple[list, int]:
    """(Apps, in denen es immer gilt; Zahl der Ausnahmen nach Fenstertitel)."""
    regeln = [parse_app_rule(e) for e in profil.get("apps", [])]
    return [a for a, titel in regeln if a and not titel], sum(1 for _a, t in regeln if t)


def benutzt(profil: dict, nutzung: dict) -> int:
    """`nutzung` kommt aus `HistoryStore.format_nutzung`."""
    # Diktate ohne Angabe liefen mit den allgemeinen Vorgaben, also Standard.
    return nutzung.get(str(profil.get("name", "")), 0) + (
        nutzung.get("", 0) if profil.get("default") else 0)


def unbenutzte(items: list, nutzung: dict) -> list[dict]:
    return [p for p in items
            if isinstance(p, dict) and not p.get("default") and not benutzt(p, nutzung)]


def aufzaehlung(namen: list[str], hoechstens: int = 3) -> str:
    if len(namen) > hoechstens:
        n = hoechstens - 1
        return tr("{namen} und {n} weiteren", namen=", ".join(namen[:n]), n=len(namen) - n)
    if len(namen) < 2:
        return "".join(namen)
    return tr("{namen} und {letzter}", namen=", ".join(namen[:-1]), letzter=namen[-1])


def unbenutzt_satz(items: list, nutzung: dict) -> str:
    """„Unter diesem Namen“: Der Verlauf kennt ein umbenanntes Format nur beim alten."""
    namen = [name_von(p) for p in unbenutzte(items, nutzung)]
    if not namen:
        return ""
    werte = {"tage": NUTZUNG_TAGE, "namen": aufzaehlung(namen, 6)}
    if len(namen) == 1:
        return tr("Unter diesem Namen in den letzten {tage} Tagen nicht benutzt: {namen}.", **werte)
    return tr("Unter diesen Namen in den letzten {tage} Tagen nicht benutzt: {namen}.", **werte)


class Umbenannt(Enum):
    NEIN = "nein"                # nichts geändert
    VERGEBEN = "vergeben"        # abgelehnt: So heißt schon ein anderes Format
    NAME = "name"
    MIT_WAHL = "mit wahl"        # auch `active` heißt jetzt anders: der App melden


def benenne_um(profile, profil: dict, text: str) -> Umbenannt:
    """Namen ändern und mitziehen, was das Format beim Namen kennt: den Schnellwechsel je App
    und die Wahl von Hand. `profile` ist `settings.profiles`; gespeichert wird einmal danach.

    Tragen zwei gespeicherte Formate denselben Namen, bleiben die Verweise beim anderen.
    Eine Vorgabe steht übersetzt im Feld; genau diese Anzeige zurückzuschreiben, brächte den
    übersetzten Namen in die Einstellungen."""
    neu, alt = text.strip(), str(profil.get("name", "") or "")
    if not neu or neu in (alt, name_von(profil)):
        return Umbenannt.NEIN
    if not name_frei(profile.items, neu, ausser=profil):
        return Umbenannt.VERGEBEN
    andere = [str(p.get("name", "") or "") for p in profile.items
              if isinstance(p, dict) and p is not profil]
    # Die Wahl von Hand sucht die App buchstabengetreu, den Schnellwechsel ohne Groß und Klein.
    gewaehlt = bool(alt) and profile.active == alt and alt not in andere
    profil["name"] = neu
    if gewaehlt:
        profile.active = neu
    klein = alt.lower()
    if alt and klein not in (n.lower() for n in andere) and isinstance(profile.app_quick, dict):
        for namen in profile.app_quick.values():
            if isinstance(namen, list):
                namen[:] = [neu if str(n).lower() == klein else n for n in namen]
    return Umbenannt.MIT_WAHL if gewaehlt else Umbenannt.NAME


def name_frei(items: list, name: str, ausser: dict | None = None) -> bool:
    """Schnellwechsel und Wahl von Hand kennen ein Format nur beim Namen; zwei gleiche
    wären dort nicht zu unterscheiden."""
    gesucht = name.strip().lower()
    return not any(gesucht in (str(p.get("name", "")).strip().lower(), name_von(p).lower())
                   for p in items if isinstance(p, dict) and p is not ausser)


def lege_an(items: list) -> int:
    """Ein neues Format ans Ende; Rückgabe: seine Stelle."""
    n = len(items)
    while not name_frei(items, tr("Format {n}", n=n)):
        n += 1
    items.append({"name": tr("Format {n}", n=n), "intervention": "standard",
                  "tags": [], "apps": []})
    return len(items) - 1


def loesche(items: list, stelle: int) -> dict | None:
    """Das gelöschte Format, samt Apps und Farbe. Standard lässt sich nicht löschen."""
    if 0 <= stelle < len(items) and not items[stelle].get("default"):
        return items.pop(stelle)
    return None


def lege_zurueck(items: list, stelle: int, profil: dict) -> int:
    """Gegenstück zu `loesche`; Rückgabe: wo es jetzt steht."""
    stelle = min(stelle, len(items))
    items.insert(stelle, profil)
    return stelle


def geordnete(items: list) -> list[dict]:
    """Alle Formate außer Standard, in der Reihenfolge des Schnellwechsels."""
    return [p for p in items if isinstance(p, dict) and not p.get("default")]


def verschiebe(items: list, profil: dict, platz: int) -> bool:
    """`profil` unter den geordneten Formaten an `platz` (ab 0) setzen. Standard und alles,
    was hier niemand kennt, bleibt, wo es steht."""
    reihe = geordnete(items)
    alt = next((i for i, p in enumerate(reihe) if p is profil), None)
    platz = max(0, min(platz, len(reihe) - 1))
    if alt is None or alt == platz:
        return False
    stellen = [i for i, p in enumerate(items) if any(p is r for r in reihe)]
    reihe.insert(platz, reihe.pop(alt))
    for stelle, p in zip(stellen, reihe):
        items[stelle] = p
    return True
