"""Formate ausgeschaltet: Überall gilt Standard, alles andere ruht und bleibt gespeichert."""

import copy
import types
from dataclasses import asdict

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from fleech.profiles import ProfileOverrides, geltendes
from fleech.ui.desktop import DesktopApp
from fleech.ui.weg.fusszeile import naechstes
from fleech.ui.weg.jetztzeile import jetzt_satz
from fleech.usersettings import UserSettings
from test_weg_format import _namen, _oeffne, _saetze
from test_weg_format import fenster  # noqa: F401

STANDARD = {"name": "Standard", "default": True, "intervention": "strong", "tags": ["freundlich"],
            "apps": [], "sprache": "en", "zielsprache": "fr", "command": "off", "auto_send": True}
FORMATE = [STANDARD,
           {"name": "Brief", "intervention": "minimal", "apps": ["Word.exe"]},
           {"name": "Liste", "mode": "summary", "apps": ["Code.exe :: Einkauf"]}]
WERTE = ProfileOverrides(name="Standard", intervention="strong", style_hints=["freundlich"],
                         command="off", auto_send=True, sprache="en", zielsprache="fr")


def _app(items=FORMATE, app="", titel="", **profile):
    """So viel von `DesktopApp`, wie Verarbeitung und Pille dafür brauchen."""
    s = UserSettings()
    s.profiles.items = copy.deepcopy(items)
    for name, wert in profile.items():
        setattr(s.profiles, name, wert)
    fake = types.SimpleNamespace(settings=s, _record_app=app, _record_title=titel, farben=[],
                                 gezeigt=[], zurueckgesetzt=[])
    fake.bus = types.SimpleNamespace(profil_zuruecksetzen=types.SimpleNamespace(
        emit=lambda: fake.zurueckgesetzt.append(1)))
    fake.overlay = types.SimpleNamespace(show_profile=fake.gezeigt.append,
                                         set_profile_color=fake.farben.append)
    fake.ziel_app_und_titel = lambda: (app, titel)
    fake.active_profile_name = lambda: DesktopApp.active_profile_name(fake)
    fake._profile_aktiv = lambda: DesktopApp._profile_aktiv(fake)
    return fake


# -- Was gilt -----------------------------------------------------------------------------------


@pytest.mark.parametrize("fall", [
    {"app": "Word.exe"}, {"app": "Code.exe", "titel": "Einkauf"}, {"active": "Brief"},
    {"active": "Gibt es nicht mehr"}, {}], ids=["App", "Titel", "Hand", "verwaist", "nichts"])
def test_ausgeschaltet_gilt_ueberall_standard_mit_seinen_werten(qapp, fall):
    app = _app(enabled=False, **fall)
    prof = DesktopApp._app_profile_overrides(app)
    assert prof == WERTE and prof.name == "Standard"
    assert app.zurueckgesetzt == []                       # auch die Handwahl ruht nur
    assert app.settings.profiles.active == fall.get("active", "")


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("active", ["", "Brief", "Liste"])
@pytest.mark.parametrize("ziel", [("Word.exe", ""), ("Code.exe", "Einkauf"), ("Neu.exe", "")])
def test_anzeige_und_wirkung_nennen_dasselbe_format(qapp, enabled, active, ziel):
    app = _app(app=ziel[0], titel=ziel[1], enabled=enabled, active=active)
    wirkt = DesktopApp._app_profile_overrides(app).name
    assert DesktopApp.active_profile_name(app) == wirkt
    assert naechstes(app.settings, *ziel).format == wirkt
    assert geltendes(app.settings.profiles, *ziel).profil["name"] == wirkt
    satz = jetzt_satz(app.settings, *ziel, "Beispiel")
    assert f"gilt {wirkt}," in satz if enabled else satz == ""


def test_ohne_standardformat_bleibt_der_sichere_rueckfall(qapp):
    ohne = [{k: w for k, w in STANDARD.items() if k != "default"}, *FORMATE[1:]]
    for items in (ohne, FORMATE[1:], []):
        app = _app(items, app="Word.exe", enabled=False, active="Brief")
        prof = DesktopApp._app_profile_overrides(app)
        assert prof == ProfileOverrides() and prof.name == ""
        assert naechstes(app.settings, "Word.exe").fest


def test_an_aus_an_aendert_nichts(qapp):
    app = _app(app="Word.exe", active="Liste", app_quick={"word.exe": ["Brief"]})
    vorher = asdict(app.settings.profiles)
    for an in (False, True):
        app.settings.profiles.enabled = an
        DesktopApp._app_profile_overrides(app)
        DesktopApp._melde_profilfarbe(app)
    assert asdict(app.settings.profiles) == vorher
    assert DesktopApp._app_profile_overrides(app).name == "Liste"
    assert app.farben[0] == "" and app.farben[1]          # Ring nur, solange es etwas zu zeigen gibt


def test_langes_druecken_der_wechseltaste_sagt_es_auch(qapp):
    app = _app(enabled=False)
    app.profile_names = lambda: pytest.fail("die Liste darf nicht aufgehen")
    DesktopApp.show_profile_picker(app)
    assert app.gezeigt == ["Formate sind ausgeschaltet"]


# -- Station Format -------------------------------------------------------------------------------


def _schalte(f):
    QTest.keyClick(f.format._saetze["formate_an"].kasten(), Qt.Key_Space)


def test_schalter_steht_oben_und_raeumt_die_seite_auf(fenster):  # noqa: F811
    f, seite, p = fenster, fenster.format, fenster.settings.profiles
    p.active, p.app_quick = "Brief", {"code.exe": ["Brief"]}
    p.vorschlag_ignores = ["alt.exe"]
    seite.sichern.oeffne()
    seite.refresh()
    vorher = asdict(p)
    assert _saetze(seite)[0] == "Je nach App ein eigenes Format verwenden."
    assert seite.ruhe.isHidden() and len(seite.formate.zeilen) == 4
    _schalte(f)
    assert not p.enabled and f.gemeldet[-1] == "profiles"
    assert seite.ruhe.text() == ("Jedes Diktat bekommt „Standard“. Deine 3 anderen Formate ruhen "
                                 "und bleiben gespeichert.")
    assert [z.profil["name"] for z in seite.formate.zeilen] == ["Standard"]
    assert seite.formate.zeilen[0].kopf.werte.wo == "überall"
    for weg in (seite.jetzt, seite.fragen, seite.formate.fuss, seite.formate.unbenutzt,
                seite.appwechsel, seite.abgelehnt, seite._saetze["format_wechseln"]):
        assert weg.isHidden()
    for bleibt in ("ki_prompt", "formate_sichern", "formate_einlesen"):
        assert seite._saetze[bleibt].isVisibleTo(seite)
    _schalte(f)
    assert asdict(p) == vorher and len(seite.formate.zeilen) == 4
    for da in (seite.jetzt, seite.formate.fuss, seite.appwechsel, seite.abgelehnt,
               seite._saetze["format_wechseln"]):
        assert not da.isHidden()
    assert UserSettings.load(f.pfad).profiles == p


def test_standard_bleibt_ausgeschaltet_bearbeitbar(fenster):  # noqa: F811
    _schalte(fenster)
    innen = _oeffne(fenster, "Standard")
    for weg in (innen.zuordnung, innen.farbsatz, innen.ausnahme, innen.fraglich):
        assert weg.isHidden()
    innen.eingriff.gewaehlt.emit("strong")
    assert fenster.settings.profiles.items[0]["intervention"] == "strong"
    assert "Name, Enter, Rufwort" in innen.mehr.zeile._inhalt
    _schalte(fenster)
    assert fenster.format.formate.offene().innen is innen
    assert not innen.zuordnung.isHidden() and not innen.farbsatz.isHidden()


@pytest.mark.parametrize("anzahl, satz", [
    (0, "Jedes Diktat bekommt „Standard“."),
    (1, "Jedes Diktat bekommt „Standard“. Dein anderes Format ruht und bleibt gespeichert.")])
def test_der_satz_zaehlt_richtig(fenster, anzahl, satz):  # noqa: F811
    del fenster.settings.profiles.items[1 + anzahl:]
    _schalte(fenster)
    assert fenster.format.ruhe.text() == satz


def test_ohne_standardformat_verspricht_die_seite_keines(fenster):  # noqa: F811
    del fenster.settings.profiles.items[0]
    _schalte(fenster)
    assert fenster.format.ruhe.text().startswith("Für jedes Diktat gilt, was unter „KI“")
    assert fenster.format.formate.zeilen == [] and _namen(fenster) == ["Brief", "Code", "Liste"]


def test_geloescht_und_dann_ausgeschaltet_laesst_nichts_haengen(fenster):  # noqa: F811
    innen = _oeffne(fenster, "Liste")
    innen.weg.click()
    _schalte(fenster)
    assert fenster.format.formate.zurueck.isHidden() and not fenster.format.formate.nimm_zurueck()
    assert _namen(fenster) == ["Standard", "Brief", "Code"]


def test_die_fusszeile_bietet_ausgeschaltet_keine_wahl(fenster):  # noqa: F811
    fuss, p = fenster.fuss, fenster.settings.profiles
    fuss._vordergrund = lambda: ("Word.exe", "")
    fuss.aktualisiere()
    assert not fuss.wort.isHidden() and fuss.wort.satzwert() == "Brief"
    p.enabled = False
    fuss.aktualisiere()
    assert fuss.wort.isHidden()
    assert fuss.accessibleName().endswith("Das nächste Diktat wird Standard.")
