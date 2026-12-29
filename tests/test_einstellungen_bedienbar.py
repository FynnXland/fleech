"""Beim Umbau der Einstellungen geht nichts verloren (Bauplan „Weg“, Schritt 5).

`BEDIENBAR` hält fest, welche Felder sich vor dem Umbau (7.3.0) in den Einstellungen ändern
ließen. Fehlt danach eines, bricht der Test und nennt es. Ein neues Feld mit Bedienung
gehört hier eingetragen; entfernt wird nur, was der Nutzer ausdrücklich nicht mehr will.
"""

import pytest

pytest.importorskip("PySide6")

from bedienprobe import aenderbare_felder, flach
from uihelpers import make_main_window

BEDIENBAR = {
    "general": "autostart display_name language save_history ton_speichern ui_language "
               "verlauf_tage",
    "recording": "blocked_devices hotkey microphone mode paste_last_hotkey pause_hotkey profile_hotkey "
                 "prompt_toggle_hotkey undo_hotkey",
    "freihand": "stille_s",
    "audio_focus": "duck_level mode",
    "math": "auto_latex enabled",
    "overlay": "auto_hide_seconds click_through edge_bottom edge_left edge_right edge_top "
               "follow_mouse_screen level_gain live_preview opacity separate_islands "
               "show_transcript size visibility",
    "sounds": "commit enabled error preset start stop volume",
    "focus": "dnd_mute_sounds gaming_detection gaming_exceptions gaming_overlay "
             "gaming_sound_factor notification_sounds respect_dnd toast_background_info "
             "toast_critical_always toast_long_processing toast_provider_quota toasts_enabled",
    "output": "command_enabled dictionary dictionary_ignores intervention restore_focus "
              "spoken_symbols textbausteine trigger_word",
    "advanced": "auto_update_check auto_update_download debug_logging kontext_lernen "
                "llm_idle_unload_minutes llm_keep_warm prefer_gpu protokoll_inhalte stt_modell "
                "update_feed_url",
    "ki": "adresse anbieter ausweichen modell modelle_pruefen",
}
FELDER = {f"{bereich}.{f}" for bereich, namen in BEDIENBAR.items() for f in namen.split()}

# Knöpfe, die nichts in `usersettings` schreiben, sondern über die App wirken.
KNOEPFE = {"preset:right_center", "preset:left_center", "preset:top_center",
           "preset:bottom_center", "reset", "edit", "toast", "sound"}


@pytest.fixture
def app(qapp, tmp_path, monkeypatch):
    fenster, dienst, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    fenster.gerufen = gerufen = []
    dienst.overlay_hooks = {
        "edit_toggle": lambda: gerufen.append("edit") or len(gerufen) % 2 == 1,
        "reset": lambda: gerufen.append("reset"),
        "apply_preset": lambda k: gerufen.append(f"preset:{k}")}
    dienst.test_hooks = {"toast": lambda: gerufen.append("toast"),
                         "sound": lambda: gerufen.append("sound")}
    yield fenster, dienst, settings
    fenster.hide()


def test_jede_einstellung_behaelt_eine_bedienung(app):
    """Welche Station welches Feld ändert, halten die Tests darunter durch Bedienen fest;
    zusammen ist das alles, was sich je einstellen ließ, und nichts zweimal."""
    orte = (STIMME, WOERTER, ALLGEMEIN, FORMAT)
    assert FELDER <= set(flach(app[2])), "Feld gibt es nicht mehr"
    assert set().union(*orte) == FELDER
    assert sum(map(len, orte)) == len(FELDER)


# Was davon an der Station Stimme steht. Diktiersprache, Spracherkennung und die Tasten für
# Format, Prompt und Rohtext gehören zu anderen Stationen, Windows-Banner zu Allgemein.
STIMME = {f for f in FELDER if f.split(".")[0] in ("freihand", "audio_focus", "sounds")} | {
    f"recording.{f}" for f in ("blocked_devices", "hotkey", "microphone", "mode",
                               "pause_hotkey")} | {
    f for f in FELDER if f.startswith("overlay.")} - {"overlay.live_preview"} | {
    f for f in FELDER if f.startswith("focus.") and ".toast" not in f}


# Seit Schritt 5 an der Station Wörter.
WOERTER = {"general.language", "advanced.stt_modell", "advanced.prefer_gpu",
           "advanced.kontext_lernen", "overlay.live_preview", "math.auto_latex", "math.enabled"} | {
    f"output.{f}" for f in ("dictionary", "dictionary_ignores", "textbausteine", "spoken_symbols",
                            "command_enabled", "trigger_word")}


# Seit Schritt 5 auf der Seite Allgemein.
ALLGEMEIN = {f for f in FELDER if f.startswith(("general.", "focus.toast"))} \
    - {"general.language"} | {"recording.undo_hotkey", "recording.paste_last_hotkey",
                                      "output.restore_focus"} | {
    f"advanced.{f}" for f in ("auto_update_check", "auto_update_download", "debug_logging",
                              "llm_idle_unload_minutes", "llm_keep_warm", "protokoll_inhalte",
                              "update_feed_url")}
# Seit Schritt 6 an der Station Format; die Formate selbst prüft `test_weg_format.py`.
FORMAT = {f for f in FELDER if f.startswith("ki.")} | {
    "output.intervention", "recording.profile_hotkey", "recording.prompt_toggle_hotkey"}


def test_seite_allgemein_aendert_alles_uebrige(app):
    fenster, _dienst, settings = app
    seite = fenster.allgemein
    assert aenderbare_felder(seite, settings, seite.commit) == ALLGEMEIN


def test_station_format_aendert_ki_eingriff_und_tasten(app, monkeypatch):
    from fleech.llm import kiwahl

    monkeypatch.setattr(kiwahl, "ausweichmodell", lambda _ident: ("probe-klein", ""))
    fenster, _dienst, settings = app
    seite = fenster.format
    gefunden = aenderbare_felder(seite, settings, seite.commit)
    assert {f for f in gefunden if not f.startswith("profiles.")} == FORMAT
    assert "profiles.enabled" in gefunden


def test_station_woerter_aendert_alles_was_zu_den_woertern_gehoert(app):
    fenster, _dienst, settings = app
    settings.output.dictionary_ignores[:] = ["kimano => kimono"]
    woerter = fenster.woerter
    woerter.refresh()
    assert aenderbare_felder(woerter, settings, woerter.commit) == WOERTER


def test_station_stimme_aendert_alles_was_zur_stimme_gehoert(app):
    fenster, _dienst, settings = app
    stimme = fenster.stimme
    assert aenderbare_felder(stimme, settings, stimme.commit) == STIMME


def test_knoepfe_der_pille_des_tons_und_der_benachrichtigung_wirken(app):
    from PySide6.QtWidgets import QPushButton

    fenster, _dienst, _settings = app
    aenderbare_felder(fenster.stimme, fenster.settings, fenster.stimme.commit)
    for knopf in fenster.stimme.findChildren(QPushButton):
        knopf.click()
    assert set(fenster.gerufen) == KNOEPFE - {"toast"}
    fenster.gerufen.clear()
    next(k for k in fenster.allgemein.findChildren(QPushButton)
         if k.text() == "Test-Benachrichtigung").click()
    assert fenster.gerufen == ["toast"]


def test_verzeichnis_und_station_nennen_dieselben_felder(app):
    from fleech.ui.weg.verzeichnis import EINSTELLUNGEN

    felder = [f for e in EINSTELLUNGEN.values() for f in e.felder.values()]
    assert len(felder) == len(set(felder)), "ein Feld steht in zwei Sätzen"
    # Vier Ränder sind eine Stufe, den Platz setzt die Pille selbst.
    # Benachrichtigungen sind eine Stufe aus fünf Feldern.
    erwartet = (FELDER | {"profiles.enabled"}) - {
        f for f in FELDER if f.startswith("focus.toast_")} - {"overlay.edge_right", "overlay.edge_top",
                                     "overlay.edge_bottom", "math.auto_latex"}
    assert set(felder) == erwartet | {"overlay.position"}
    assert set(felder) <= set(flach(app[2]))
