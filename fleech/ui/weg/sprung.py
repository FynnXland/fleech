"""Vom Treffer der Suche an seine Stelle: Seite öffnen, aufklappen, hinrollen, Fokus setzen."""

from __future__ import annotations

from .suchquelle import Treffer
from .verzeichnis import EINSTELLUNGEN


def inhalt(satzseiten) -> tuple[dict, list]:
    """Was die Suche über die Seiten wissen muss: ihre Sätze mit den jetzigen Werten und die
    Formate. Liest die gespeicherten Werte neu, geändert wird nichts."""
    saetze: dict = {}
    koepfe: list = []
    for seite in satzseiten:
        saetze.update(seite.suchsaetze())
        koepfe += seite.formatkoepfe()
    return saetze, koepfe


def steht_da(fenster, schluessel: str) -> bool:
    """Gibt es diese Einstellung mit den jetzigen Werten? „Ausweichen“ etwa nur bei lokaler KI."""
    return getattr(fenster, EINSTELLUNGEN[schluessel].station).suchsaetze()[schluessel][1]


def zur_einstellung(fenster, schluessel: str, wort: str) -> None:
    zu(fenster, Treffer("einstellung", "", ziel=schluessel), wort)


def zu_hakenden(fenster, grund: str, zeitraum: str) -> None:
    """Der Verlauf mit genau den Diktaten, die ein Grund der Statistik zählt."""
    fenster.show_page("home")
    fenster.home.zeige_gefilterte("grund", grund, zeitraum)


def zu(fenster, treffer: Treffer, suchtext: str) -> None:
    art, ziel = treffer.art, treffer.ziel
    if art == "seite":
        fenster.show_page(ziel)
    elif art == "einstellung":
        station = EINSTELLUNGEN[ziel].station
        fenster.show_page(station)
        getattr(fenster, station).springe(ziel, suchtext)
    elif art == "format":
        fenster.show_page("format")
        fenster.format.zeige_format(ziel)
    elif art in ("wort", "baustein"):
        fenster.show_page("woerter")
        fenster.woerter.zeige_eintrag(art, *ziel)
    elif art == "diktat":
        fenster.show_page("home")
        fenster.home.zeige_fund(ziel, *treffer.filter)
    elif treffer.filter[0] in ("wort", "baustein"):
        fenster.show_page("woerter")
        fenster.woerter.zeige_gefilterte(*treffer.filter)
    else:
        fenster.show_page("home")
        fenster.home.zeige_gefilterte(*treffer.filter)
