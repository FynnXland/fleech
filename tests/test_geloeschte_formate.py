"""Ein gelöschtes Format bleibt gelöscht (7.7.0).

Bis 7.6.0 legte schon das Öffnen der Formate-Seite E-Mail, KI-Prompt und Stichpunkte wieder
an, wenn kein Format diese Ausgabeform hatte. Nachgelegt wird jetzt nur einmal, beim Laden
einer Datei von vor 5.12.0; erkennbar daran, dass ihr `general.last_version` fehlt.
"""

import copy
import json

import pytest

from fleech import formatpflege, profilexport
from fleech.profiles import _default_profiles, ensure_default_profile
from fleech.usersettings import UserSettings
from fleech.version import APP_VERSION

FORMEN = {"email": "E-Mail", "prompt": "KI-Prompt", "summary": "Stichpunkte"}


def _namen(s) -> list:
    return [p["name"] for p in s.profiles.items]


def _schreibe(pfad, daten: dict) -> None:
    pfad.write_text(json.dumps(daten), encoding="utf-8")      # Klartext wie vor 6.3.0


@pytest.fixture
def pfad(tmp_path):
    return tmp_path / "settings.json"


@pytest.fixture
def alt(pfad):
    """Eine Datei von vor 5.12.0, ohne die drei umformulierenden Formate."""
    _schreibe(pfad, {"general": {"onboarding_done": True}, "profiles": {"items": [
        {"name": "Standard", "default": True}, {"name": "Beruf", "apps": ["outlook.exe"]}]}})
    return pfad


def test_neue_installation_hat_alle(pfad):
    s = UserSettings.load(pfad)
    assert s.profiles.items == _default_profiles()
    assert s.save(pfad)
    assert UserSettings.load(pfad).profiles.items == _default_profiles()


@pytest.mark.parametrize("weg", [*FORMEN, "alle"])
def test_geloescht_bleibt_geloescht(qapp, tmp_path, monkeypatch, pfad, weg):
    from uihelpers import make_main_window

    s = UserSettings.load(pfad)
    for form in FORMEN if weg == "alle" else [weg]:
        formatpflege.loesche(s.profiles.items, _namen(s).index(FORMEN[form]))
    erwartet = copy.deepcopy(s.profiles.items)
    s.save(pfad)
    for _ in range(2):
        s = UserSettings.load(pfad)
        assert s.profiles.items == erwartet
        fenster, _panel, _store, gezeigt, _ = make_main_window(tmp_path, monkeypatch)
        gezeigt.profiles.items[:] = s.profiles.items
        for seite in ("profiles", "apps", "format", "profiles"):
            fenster.show_page(seite)
        assert gezeigt.profiles.items == erwartet
        s.save(pfad)


def test_alte_datei_bekommt_sie_einmal(alt):
    s = UserSettings.load(alt)
    assert _namen(s) == ["Standard", "Beruf", "E-Mail", "KI-Prompt", "Stichpunkte"]
    assert s.general.last_version == APP_VERSION
    s.profiles.items[:] = [p for p in s.profiles.items if p["name"] != "E-Mail"]
    s.save(alt)
    s = UserSettings.load(alt)
    assert _namen(s) == ["Standard", "Beruf", "KI-Prompt", "Stichpunkte"]


def test_alte_datei_ohne_speichern_sammelt_nichts_an(alt):
    """Zweimal laden, ohne dass gespeichert wurde: jedes Mal dieselbe Liste."""
    assert _namen(UserSettings.load(alt)) == _namen(UserSettings.load(alt))
    s = UserSettings.load(alt)
    s.save(alt)
    assert _namen(UserSettings.load(alt)) == _namen(s)


def test_belegte_form_zaehlt_auch_unter_anderem_namen(pfad):
    _schreibe(pfad, {"profiles": {"items": [{"name": "Standard", "default": True},
                                            {"name": "Post", "mode": "email"}]}})
    assert _namen(UserSettings.load(pfad)) == ["Standard", "Post", "KI-Prompt", "Stichpunkte"]


def test_geheilt_aus_der_sicherung_kommt_nichts_dazu(pfad):
    s = UserSettings.load(pfad)
    s.general.onboarding_done = True
    s.output.dictionary[:] = ["Beispielwort"]
    s.profiles.items[:] = [p for p in s.profiles.items if p["name"] != "E-Mail"]
    s.save(pfad)
    s.save(pfad)                                   # die Sicherung trägt jetzt denselben Stand
    erwartet = copy.deepcopy(s.profiles.items)
    for kaputt in ("{halb", None, "vorgaben"):     # unlesbar, fehlend, auf Werk zurückgesetzt
        if kaputt is None:
            pfad.unlink()
        elif kaputt == "vorgaben":
            _schreibe(pfad, {"general": {}})
        else:
            pfad.write_text(kaputt, encoding="utf-8")
        assert UserSettings.load(pfad).profiles.items == erwartet, kaputt


def test_alte_sicherung_wird_beim_heilen_einmal_ergaenzt(alt):
    alt.replace(alt.with_name(alt.name + ".bak"))
    alt.write_text("{halb", encoding="utf-8")
    s = UserSettings.load(alt)
    assert _namen(s) == ["Standard", "Beruf", "E-Mail", "KI-Prompt", "Stichpunkte"]


def test_unlesbar_und_ohne_sicherung_gelten_die_vorgaben(pfad):
    pfad.write_text("{halb", encoding="utf-8")
    assert UserSettings.load(pfad).profiles.items == _default_profiles()


def test_eigener_bestand_bleibt_feld_fuer_feld(pfad):
    """Acht Formate mit eigenen Namen, Farben, Regeln und unbekannten Feldern."""
    acht = [{"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
            {"name": "Büro", "intervention": "strong", "tags": ["sachlich"], "command": "off",
             "apps": ["beispiel.exe", {"app": "code.exe", "title": "Notizen"}]},
            {"name": "Privat", "intervention": "minimal", "tags": [], "apps": []},
            {"name": "Code", "intervention": "minimal", "tags": [], "apps": ["code.exe"]},
            {"name": "Rechnen", "intervention": "standard", "color": "#AA78F0", "apps": []},
            {"name": "Post", "mode": "email", "apps": [], "translate": "en"},
            {"name": "Auftrag", "mode": "prompt", "auto_send": True, "apps": []},
            {"name": "Liste", "mode": "summary", "quick": False, "apps": [], "neues_feld": 1}]
    _schreibe(pfad, {"general": {"last_version": "7.6.0"}, "profiles": {"items": acht}})
    s = UserSettings.load(pfad)
    assert s.profiles.items == acht
    ensure_default_profile(s.profiles.items)       # was die alte Seite noch tut
    assert s.profiles.items == acht
    s.save(pfad)
    assert UserSettings.load(pfad).profiles.items == acht


def test_einlesen_legt_nichts_nach_aber_repariert_standard(pfad):
    s = UserSettings.load(pfad)
    s.profiles.items[:] = [{"name": "Beruf", "apps": []}]
    profilexport.importiere(s, {"items": [{"name": "Neu", "intervention": "minimal"}]})
    assert _namen(s) == ["Standard", "Beruf", "Neu"]
