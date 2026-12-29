"""Letztes Diktat noch einmal einfügen (7.11.0) und wann die Pille beim Rufwort blau wird."""

import threading
import types

import pytest

pytest.importorskip("PySide6")

from fleech.hotkey import HotkeySpec
from fleech.injection import TextInjector
from fleech.ui.desktop import DesktopApp
from fleech.ui.desktopapp import letztesdiktat
from fleech.ui.desktopapp.profil import rufwort_gilt
from fleech.usersettings import UserSettings


def _app(eintraege=(), verlauf=True, gemerkt=""):
    a = types.SimpleNamespace(eingefuegt=[], tracker=[], hinweise=[], toene=[])
    s = UserSettings()
    s.general.save_history = verlauf
    a.settings, a._zuletzt_geliefert, a._undo_candidate = s, gemerkt, ("alt", "roh", 0)
    a.store = types.SimpleNamespace(recent=lambda n: list(eintraege)[:n])
    a._process_lock = threading.Lock()
    a.bus = types.SimpleNamespace(hinweis=types.SimpleNamespace(emit=a.hinweise.append))
    a.notifier = types.SimpleNamespace(sound=a.toene.append)
    a.pipeline = types.SimpleNamespace(
        injector=types.SimpleNamespace(fuege_am_cursor_ein=a.eingefuegt.append),
        tracker=types.SimpleNamespace(sync_window=lambda: a.tracker.append("fenster"),
                                      record_append=a.tracker.append))
    a._letzter_text = lambda: DesktopApp._letzter_text(a)
    return a


@pytest.fixture
def losgelassen(monkeypatch):
    monkeypatch.setattr(letztesdiktat, "warte_auf_loslassen", lambda: True)


def test_juengstes_diktat_kommt_an_den_cursor(losgelassen):
    a = _app([{"cleaned": "Neu."}, {"cleaned": "Alt."}], gemerkt="anders")
    DesktopApp._fuege_letztes_ein(a)
    assert a.eingefuegt == ["Neu."] and a.tracker == ["fenster", "Neu."]
    assert a.toene == ["commit"] and not a.hinweise
    assert a._undo_candidate is None        # sonst loeschte „Rohtext einsetzen“ falsch viel


def test_ohne_verlauf_aus_dem_speicher_und_geloeschtes_bleibt_weg(losgelassen):
    a = _app(verlauf=False, gemerkt="Gemerkt.")
    DesktopApp._fuege_letztes_ein(a)
    assert a.eingefuegt == ["Gemerkt."]
    b = _app([], gemerkt="Geloescht.")
    DesktopApp._fuege_letztes_ein(b)
    assert not b.eingefuegt and len(b.hinweise) == 1


def test_gehaltene_tasten_fuegen_nichts_ein(monkeypatch):
    monkeypatch.setattr(letztesdiktat, "warte_auf_loslassen", lambda: False)
    a = _app([{"cleaned": "Neu."}])
    DesktopApp._fuege_letztes_ein(a)
    assert not a.eingefuegt and len(a.hinweise) == 1 and not a._process_lock.locked()


def test_warten_auf_das_loslassen():
    zustaende = iter([{"ctrl", "alt"}, {"alt"}, set()])
    assert letztesdiktat.warte_auf_loslassen(lambda: next(zustaende))
    assert not letztesdiktat.warte_auf_loslassen(lambda: {"alt"}, frist_s=0.05)
    assert letztesdiktat.warte_auf_loslassen(lambda: None)


def test_laufendes_diktat_geht_vor():
    a = _app([{"cleaned": "Neu."}])
    a._process_lock.acquire()
    DesktopApp._letztes_diktat_einfuegen(a)
    assert not a.eingefuegt and len(a.hinweise) == 1


@pytest.mark.parametrize("nimmt_auf, erwartet", [(False, 1), (True, 0)])
def test_taste(nimmt_auf, erwartet):
    gerufen = []
    a = types.SimpleNamespace(
        controller=types.SimpleNamespace(active=nimmt_auf, press=gerufen.append),
        recorder=types.SimpleNamespace(recording=nimmt_auf),
        _letztes_diktat_einfuegen=lambda: gerufen.append(1))
    DesktopApp._on_hotkey_activate(a, "paste_last")
    assert len(gerufen) == erwartet


def test_vorgabe_ist_gebunden_und_kollidiert_nicht():
    gebunden = {}
    r = UserSettings().recording
    a = types.SimpleNamespace(settings=types.SimpleNamespace(recording=r),
                              hotkeys=types.SimpleNamespace(set_bindings=gebunden.update))
    DesktopApp._apply_hotkey_bindings(a)
    assert gebunden["paste_last"] == HotkeySpec("insert", frozenset({"ctrl", "alt"}))
    assert len({b.serialize() for b in gebunden.values()}) == len(gebunden)


def test_einfuegen_springt_nicht_ins_alte_feld_zurueck(monkeypatch):
    inj = TextInjector(paste_delay_ms=0)
    folge = []
    for name, tun in {"_clipboard_has_text": lambda: False, "_get_clipboard": lambda: "Neu.",
                      "_set_clipboard": folge.append, "_paste_keystroke": lambda: folge.append("V"),
                      "_restore_focus": lambda: folge.append("ALTES FELD")}.items():
        monkeypatch.setattr(inj, name, tun)
    inj.fuege_am_cursor_ein("Neu.")
    assert folge == ["Neu.", "V"]
    inj.inject("Neu.")
    assert "ALTES FELD" in folge            # ein Diktat kehrt weiter zurueck


# -- Rufwort und blaue Pille -----------------------------------------------------------------


def _blau(text="kimono mach das kürzer", an=True, format_="", modus="", oneshot=False):
    s, blau = UserSettings(), []
    s.output.command_enabled = an
    s.profiles.enabled = True
    s.profiles.items = [{"name": "Probe", "command": format_, "mode": modus}]
    s.profiles.active = "Probe"
    a = types.SimpleNamespace(
        settings=s, _prompt_oneshot=oneshot, _record_app="", _record_title="",
        overlay=types.SimpleNamespace(show_live_text=lambda t: None, set_command_armed=blau.append),
        pipeline=types.SimpleNamespace(trigger_word="Kimono"))
    DesktopApp._on_preview_text(a, text)
    assert not blau or rufwort_gilt(a)
    return bool(blau)


@pytest.mark.parametrize("lage, blau", [
    ({}, True), ({"an": False}, False), ({"format_": "off"}, False),
    ({"an": False, "format_": "on"}, True), ({"oneshot": True}, False),
    ({"modus": "email"}, False), ({"text": "zwei Kimonos im Schrank"}, False)])
def test_pille_wird_nur_blau_wenn_der_befehl_auch_wirkt(lage, blau):
    assert _blau(**lage) is blau


def test_abgeschaltete_befehle_nehmen_formaten_das_rufwort_nicht_weg():
    s = UserSettings()
    s.output.command_enabled = False
    a = types.SimpleNamespace(settings=s, _base_trigger_word="Kimono",
                              pipeline=types.SimpleNamespace(trigger_word="Kimono", ki_aus=False))
    DesktopApp._apply_trigger_word(a)
    assert a.pipeline.trigger_word == "Kimono"
