"""Hauptfenster auf Englisch (6.6.0): Anzeigetexte aus gespeicherten Werten.

Gespeichert bleibt deutsch — übersetzt wird beim Anzeigen. Die Fallen dabei:
Tausendertrenner und Datum folgen der Sprache, Nutzertext bleibt unberührt, und
ein übersetzt angezeigter Profilname darf nie in die Einstellungen zurückwandern.
"""

import datetime as dt

import pytest

import fleech.i18n as i18n


@pytest.fixture
def englisch(monkeypatch):
    def setze(katalog):
        monkeypatch.setattr(i18n, "lade_katalog", lambda s: dict(katalog))
        i18n.setze("en")
    return setze


def test_zahl_und_datum_folgen_der_sprache(englisch):
    from fleech.ui.anzeigetext import datum, ganzzahl

    assert ganzzahl(74245) == "74.245"
    assert datum(dt.date(2026, 11, 3)) == "03.11.2026"
    englisch({})
    assert ganzzahl(74245) == "74,245"
    assert datum(dt.date(2026, 11, 3)) == "Nov 3, 2026"


def test_uebersetzter_formatname_wandert_nicht_in_die_einstellungen(
        qapp, tmp_path, monkeypatch, englisch):
    """Der Name am offenen Format ist ein Eingabefeld. Zeigt es „Business“ und verliert den
    Fokus, darf daraus kein Umbenennen werden."""
    from uihelpers import make_main_window

    englisch({"Geschäftlich": "Business"})
    fenster, _dienst, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    fenster.show_page("format")
    zeile = next(z for z in fenster.format.formate.zeilen if z.profil["name"] == "Geschäftlich")
    zeile.kopf.click()
    wort = zeile.innen.name
    assert wort.wert() == "Business"
    wort.oeffne()
    wort._uebernimm()
    assert "Geschäftlich" in [p["name"] for p in settings.profiles.items]
    wort.oeffne()
    wort._feld.setText("Kunden")
    wort._uebernimm()
    namen = [p["name"] for p in settings.profiles.items]
    assert "Kunden" in namen and "Geschäftlich" not in namen
