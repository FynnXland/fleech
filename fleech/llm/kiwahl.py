"""Die Wahl der KI in den Einstellungen: umstellen, Modelle erfragen, testen. Ohne Qt.

Die bisherige Seite „KI & Text“ und die Station Format benutzen dieselben Funktionen. Was
ins Netz geht, läuft beim Aufrufer im Hintergrund und gibt einen Satz zurück, der sich
anzeigen lässt. Schlüssel liest und schreibt nur `apikeys`; hier steht nie einer im Log.
"""

from __future__ import annotations

import datetime
import logging
import time

from ..i18n import dezimal, tr
from . import apikeys
from .providers import OLLAMA, anbieter, modelle_abrufen

log = logging.getLogger(__name__)


# -- Umstellen ------------------------------------------------------------------------------


def waehle_anbieter(ki, ident: str) -> None:
    ki.anbieter = ident
    ki.modell = ""                                   # Modellnamen gelten je Anbieter
    ki.hinweis_modell = ki.hinweis_text = ""         # galt dem alten


def waehle_ausweiche(ki, ident: str) -> None:
    ki.ausweichen = ident
    ki.ausweichen_modell = ""


def nimm_vorschlag(ki) -> None:
    ki.modell = ki.hinweis_modell
    ki.hinweis_modell = ki.hinweis_text = ""


def lehne_vorschlag_ab(ki) -> None:
    if ki.hinweis_modell and ki.hinweis_modell not in ki.ignoriert:
        ki.ignoriert.append(ki.hinweis_modell)
    ki.hinweis_modell = ki.hinweis_text = ""


def merke_befund(ki, befund) -> None:
    """Ergebnis des Modellberaters; None = nichts Neueres."""
    ki.geprueft_am = datetime.date.today().isoformat()
    ki.hinweis_modell, ki.hinweis_text = (befund.neuer, befund.grund) if befund else ("", "")


# -- Fragen, die ins Netz gehen ----------------------------------------------------------------


def fehlertext(exc: Exception, lokal: bool = False) -> str:
    """Netz- und HTTP-Fehler in einen Satz, der sagt, was zu tun ist.

    `lokal`: der Anbieter ist Ollama auf diesem Rechner. Dort fuehrte „Internet
    oder Adresse prüfen" in die Irre (bis 6.6.2) — das Netz ist nie schuld, fast
    immer laeuft Ollama nicht oder das Modell fehlt."""
    code = getattr(exc, "code", None)
    if lokal and code == 404:
        return tr("Dieses Modell ist in Ollama nicht installiert.")
    if lokal and (isinstance(exc, TimeoutError)
                  or isinstance(getattr(exc, "reason", None), TimeoutError)):
        # Ollama laeuft, braucht aber laenger — meist laedt es gerade das Modell.
        return tr("Ollama antwortet zu langsam, vermutlich lädt es gerade das Modell. "
                  "Gleich noch einmal versuchen.")
    if lokal and not code:
        return tr("Ollama antwortet nicht. Ollama starten und erneut versuchen.")
    if code in (401, 403):
        return tr("Schlüssel abgelehnt — bitte prüfen.")
    if code == 404:
        return tr("Adresse oder Modell nicht gefunden.")
    if code == 429:
        return tr("Kontingent erschöpft oder zu viele Anfragen.")
    if code:
        return tr("Der Dienst antwortete mit Fehler {code}.", code=code)
    return tr("Keine Verbindung — Internet oder Adresse prüfen.")


def modellliste(ident: str, adresse: str = "") -> tuple[list, str]:
    """(Namen, Fehlertext): was dieser Schlüssel beim Anbieter nutzen darf."""
    eintrag = anbieter(ident)
    try:
        return modelle_abrufen(eintrag, apikeys.lies(eintrag.id), adresse), ""
    except Exception as exc:
        log.info("Modellliste von %s nicht abrufbar: %s", eintrag.id, exc)
        return [], fehlertext(exc, lokal=eintrag.id == OLLAMA)


def ausweichmodell(ident: str) -> tuple[str, str]:
    """(schnellstes Modell, Fehlertext); prüft nebenbei den Schlüssel."""
    from .frist import ausweich_modell

    eintrag = anbieter(ident)
    try:
        return ausweich_modell(eintrag, modelle_abrufen(eintrag, apikeys.lies(eintrag.id))), ""
    except Exception as exc:
        log.info("Ausweiche %s nicht pruefbar: %s", eintrag.id, exc)
        return "", fehlertext(exc)


def _konfiguration(settings):
    from ..config import load_config

    konfig = load_config()
    settings.apply_to(konfig)
    return konfig


def verbindungstest(settings):
    """→ `teste()`, das (ok, Satz) liefert. Wirft, wenn die Konfiguration unlesbar ist."""
    from . import ChatClient

    endpunkt = _konfiguration(settings).llm_cleanup
    lokal = anbieter(settings.ki.anbieter).id == OLLAMA

    def teste() -> tuple[bool, str]:
        t0 = time.perf_counter()
        try:
            antwort = ChatClient(endpunkt).complete("Antworte nur mit dem Wort OK.", "Test")
        except Exception as exc:
            log.info("KI-Test fehlgeschlagen (%s): %s", endpunkt.provider, exc)
            return False, fehlertext(exc, lokal=lokal)
        if not antwort.strip():
            return False, tr("Leere Antwort erhalten.")
        return True, tr("Verbunden — {modell} antwortete in {sekunden} s.", modell=endpunkt.model,
                        sekunden=dezimal(time.perf_counter() - t0, 1))

    return teste


def neuheitsuche(settings):
    """→ `suche()`, das einen Befund des Modellberaters liefert oder None."""
    modell = _konfiguration(settings).llm_cleanup.model
    ident, adresse = settings.ki.anbieter, settings.ki.adresse

    def suche():
        try:
            from ..platformpaths import user_data_dir
            from . import modellberater as berater

            daten = berater.katalog(user_data_dir(), netz=True)
            return berater.pruefe(ident, modell, apikeys.lies(ident), adresse, daten)
        except Exception:
            log.info("Modellpruefung von Hand fehlgeschlagen.", exc_info=True)
            return None

    return suche
