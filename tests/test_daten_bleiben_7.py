"""7.0 ordnet nur die Oberflaeche neu: Formate, App-Zuordnung, Schnellwechsel, Woerterbuch
und Verlauf aus 6.x bleiben, wie sie sind (Bedingung des Nutzers, 2026-12-22)."""

import copy
import json
import time

from fleech.history import DictationRecord, HistoryStore
from fleech.usersettings import UserSettings

# Die Form eines gewachsenen Bestands: acht Profile, eins eigen benannt, eine feste App,
# eine Titel-Ausnahme, Schnellwechsel fuer eine App, Farben, alte Felder.
PROFILE = [
    {"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
    {"name": "Geschäftlich", "intervention": "strong", "tags": ["sachlich"], "apps": [],
     "command": "off", "quick": False},
    {"name": "Privat", "intervention": "minimal", "tags": [], "apps": []},
    {"name": "Mein Code", "intervention": "minimal", "tags": [], "color": "#A8CC6A",
     "apps": ["Code.exe", "Code.exe :: Notizen"], "sprache": "en"},
    {"name": "Mathe", "intervention": "standard", "tags": [], "apps": [], "color": "#AA78F0"},
    {"name": "E-Mail", "intervention": "strong", "tags": [], "apps": [], "mode": "email",
     "command": "off", "zielsprache": "en"},
    {"name": "KI-Prompt", "intervention": "standard", "tags": [], "apps": [], "mode": "prompt",
     "command": "off", "auto_send": True},
    {"name": "Stichpunkte", "intervention": "standard", "tags": [], "apps": [],
     "mode": "summary", "command": "off"},
]


def test_oberflaeche_anschauen_aendert_keine_einstellung(qapp, tmp_path, monkeypatch):
    import fleech.usersettings as us
    from fleech.ui.main_window import MainWindow
    from fleech.ui.settings_window import SettingsPanel

    pfad = tmp_path / "settings.json"
    monkeypatch.setattr(us, "SETTINGS_PATH", pfad)
    monkeypatch.setattr("fleech.ui.windowsfocus.list_visible_window_processes", lambda: [])
    pfad.write_text(json.dumps({
        "general": {"display_name": "Alex", "onboarding_done": True},
        "profiles": {"enabled": True, "active": "", "items": PROFILE,
                     "app_quick": {"code.exe": ["Mein Code", "KI-Prompt", "Stichpunkte"]}},
        "output": {"dictionary": ["Fleech", "github => GitHub"],
                   "dictionary_ignores": ["matrize => matrix"]},
        "advanced": {"llm_keep_warm": "smart", "llm_idle_unload_minutes": 10},
        "interface": {"home_show_welcome": False, "insights_show_top_words": True},
        "overlay": {"live_preview": True},
        "focus": {"gaming_exceptions": ["Demo.exe"]},
    }), encoding="utf-8")
    s = UserSettings.load(pfad)
    vorher = copy.deepcopy(s)

    store = HistoryStore(tmp_path / "history.db")
    nr = store.add(DictationRecord(ts=time.time(), raw="roh", cleaned="Sauber.",
                                   audio_seconds=2.0, app="Code.exe", profile="Mein Code"))
    panel = SettingsPanel(s, lambda _s: None, lambda: ["Mikrofon A"])
    fenster = MainWindow(s, store, panel, lambda: None)
    for seite in ("home", "profiles", "apps", "insights", "settings", "stimme", "woerter",
                  "format", "allgemein", "home"):
        fenster.show_page(seite)
        for b in (720, 1280):
            fenster.resize(b, 800)
            fenster.grab()
    for i in range(len(panel.PAGES)):
        panel._nav.setCurrentRow(i)
    panel.commit()
    s.save()
    nachher = UserSettings.load(pfad)
    for teil in ("general", "profiles", "output", "advanced", "overlay", "focus", "recording",
                 "sounds", "ki", "audio_focus", "math"):
        # last_version schreibt jeder Versionswechsel, das ist gewollt.
        a, b = vars(getattr(vorher, teil)), vars(getattr(nachher, teil))
        assert {k: v for k, v in a.items() if k != "last_version"} == \
            {k: v for k, v in b.items() if k != "last_version"}, teil
    assert nachher.profiles.items == PROFILE
    assert store.recent()[0]["id"] == nr and store.raw_text(nr) == "roh"


def test_alte_einstellungen_ohne_neue_felder_laden(tmp_path):
    pfad = tmp_path / "settings.json"
    pfad.write_text(json.dumps({"interface": {"home_show_stats": False}}), encoding="utf-8")
    s = UserSettings.load(pfad)
    assert s.interface.tipptempo == 40 and s.interface.home_show_stats is False


# Alles, was in einer gewachsenen Datei stehen kann und keine Ansicht glattziehen darf.
SONDERFAELLE = [
    {"name": "Eigenes ohne Standard davor", "apps": ["Eins.exe", "eins.exe"], "color": "#123456"},
    {"name": "Standard", "default": True, "apps": ["Fest.exe"], "intervention": "sanft"},
    {"name": "Doppelt", "apps": ["Eins.exe", "Zwei.exe :: Titel {mit} Klammern"], "tags": ["x"],
     "mode": "gedicht", "command": "vielleicht", "sprache": "la", "zielsprache": "tlh",
     "feld_von_morgen": {"tief": [1, 2]}},
    {"name": "Doppelt", "apps": [], "quick": "ja", "auto_send": 1},
    {"name": "", "apps": ["  Rand.exe  ", "", " :: nur Titel"]},
    {"apps": ["OhneName.exe"]},
    {"name": "Nur das"},
]


def test_station_format_ansehen_aendert_kein_format(qapp, tmp_path, monkeypatch, schluesselbund):
    """Jedes Format aufgeklappt, jede Auswahl geöffnet, jedes „Außerdem“ offen, gespeichert."""
    from fleech.llm import kiwahl
    from fleech.ui.weg.ausserdem import Ausserdem
    from fleech.ui.weg.eingabe import Eingabe
    from fleech.ui.weg.wort import Auswahl
    from uihelpers import make_main_window

    for name in ("modellliste", "ausweichmodell", "verbindungstest", "neuheitsuche"):
        monkeypatch.setattr(kiwahl, name, lambda *_: 1 / 0)       # Ansehen fragt niemanden
    monkeypatch.setattr("fleech.ui.windowsfocus.list_visible_window_processes",
                        lambda: ["Eins.exe", "Neu.exe"])
    schluesselbund.set_password("Fleech", "openai", "nur-ein-test")
    fenster, _panel, _store, s, _ = make_main_window(tmp_path, monkeypatch)
    pfad = tmp_path / "settings.json"
    for items in (PROFILE, SONDERFAELLE):
        s.profiles.items[:] = copy.deepcopy(items)
        s.profiles.active = "Gibt es nicht mehr"
        s.profiles.app_quick = {"eins.exe": ["Doppelt", "Gelöscht"], "leer.exe": []}
        s.profiles.vorschlag_ignores = ["Alt.exe", "alt.exe"]
        s.ki.anbieter, s.ki.modell = "anbieter-von-morgen", "modell-von-morgen"
        s.ki.ausweichen, s.ki.ausweichen_modell = "openai", "klein"
        s.ki.hinweis_modell, s.output.intervention = "neueres", "ganz-anders"
        s.save()
        vorher, datei = copy.deepcopy(s), vars(UserSettings.load(pfad).profiles)
        for enabled in (True, False):
            s.profiles.enabled = enabled
            fenster.show_page("format")
            seite = fenster.format
            seite.refresh()
            for i in range(len(seite.formate.zeilen)):
                seite.formate.zeilen[i].kopf.click()
                for teil in seite.findChildren(Ausserdem):
                    teil.oeffne()
                for wort in seite.findChildren(Auswahl):
                    wort.oeffnet.emit()
                for wort in seite.findChildren(Eingabe):
                    wort.oeffne()
                    wort._uebernimm()                    # verlassen, ohne etwas zu tippen
                seite.jetzt.aktualisiere()
                fenster.grab()
            fenster.show_page("home")
        s.profiles.enabled = True
        fenster.format.commit()
        assert s == vorher
        s.save()
        assert vars(UserSettings.load(pfad).profiles) == datei
        assert s.profiles.items == items
    assert schluesselbund.daten == {("Fleech", "openai"): "nur-ein-test"}
