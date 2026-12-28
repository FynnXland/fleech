"""Kopfzeile, Band und Fußzeile: Navigation, Diktat im Band, nächstes Format."""

import types

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from fleech.ui.main_window import MINDESTGROESSE
from fleech.ui.state import AppState
from fleech.ui.weg.diktatbild import app_name, bild, pegel
from fleech.ui.weg.fusszeile import Fusszeile, ki_satz, naechstes
from fleech.ui.weg.wortspur import fasse_zusammen, lege_striche
from fleech.usersettings import UserSettings
from uihelpers import make_main_window


# -- Rechnung ohne Fenster ----------------------------------------------------------------


def test_bild_nennt_nur_was_es_weiss():
    b = bild({"cleaned": "Bis morgen.", "audio_seconds": 3.2, "app": "thunderbird.exe",
              "mode": "cleanup", "profile": ""}, "äh bis morgen")
    assert (b.laenge, b.laenge_kurz, b.woerter, b.app) == \
        ("3 Sekunden", "3 s", "3 gehört, 1 gestrichen", "Thunderbird")
    assert b.format == "ohne Format" and b.pegel == ()
    leer = bild(None)
    assert not (leer.laenge or leer.woerter or leer.format or leer.app)
    assert app_name("VS Code.EXE") == "VS Code" and app_name("") == ""


def test_pegel_folgt_der_lautstaerke_und_blaest_stille_nicht_auf():
    laut = np.random.default_rng(1).normal(0, 0.2, 48000).astype(np.float32)
    laut[:24000] = 0
    werte = pegel(laut, 10)
    assert max(werte[:5]) == 0 and min(werte[5:]) > 0.8
    assert set(pegel(np.full(16000, 1e-6, np.float32), 10)) == {0.0}
    assert pegel(np.zeros(3, np.float32), 10) == ()


def test_zusammenfassen_trifft_immer_die_anzahl():
    for n in (1, 7, 96, 200):
        assert len(fasse_zusammen(tuple(range(96)), n)) == n
    assert len(set(fasse_zusammen((), 5))) == 1        # ohne Aufnahme gleich hoch


def test_striche_bleiben_im_feld_auch_bei_langen_diktaten():
    for anzahl in (0, 1, 40, 2000):
        striche = lege_striche([6] * anzahl, 200, 4)
        assert all(x >= 0 and x + b <= 200.01 and zeile < 4 for _i, zeile, x, b in striche)
    assert len(lege_striche([6] * 40, 200, 4)) == 40


def _einstellungen(**profile):
    s = UserSettings()
    s.profiles.items = [{"name": "Standard", "default": True, "apps": []},
                        {"name": "E-Mail", "apps": ["thunderbird.exe"]}]
    for name, wert in profile.items():
        setattr(s.profiles, name, wert)
    return s


def test_naechstes_format_nennt_den_grund():
    s = _einstellungen()
    vorn = naechstes(s, "thunderbird.exe")
    assert vorn.format == "E-Mail" and vorn.satz.endswith("{format}, weil Thunderbird vorn ist.")
    assert "zuletzt vorn war" in naechstes(s, "thunderbird.exe", zuletzt=True).satz
    ohne = naechstes(s, "notepad.exe")
    assert ohne.format == "Standard" and "weil" not in ohne.satz
    assert "von Hand" in naechstes(_einstellungen(active="E-Mail"), "notepad.exe").satz
    aus = naechstes(_einstellungen(enabled=False), "thunderbird.exe")
    assert aus.format == "" and "ausgeschaltet" in aus.satz


def test_geladene_ki_ist_keine_nachricht():
    assert ki_satz("bereit") == "" and ki_satz("cloud", "OpenAI") == ""
    assert ki_satz("frei", "Spiel (VeloPlay)") == "KI ruht: Spiel (VeloPlay)."
    assert ki_satz("fehlt") == "Ollama antwortet nicht."


# -- Fußzeile ----------------------------------------------------------------------------


def _fuss(app="thunderbird.exe", **profile):
    fuss = Fusszeile(_einstellungen(**profile), vordergrund=lambda: (app, ""))
    fuss.resize(1100, 42)
    fuss.setze_geraete("F9", "Studiomikrofon USB")
    fuss.aktualisiere()
    return fuss


def test_fusszeile_sagt_zustand_format_und_taste(qapp):
    fuss = _fuss()
    assert fuss.accessibleName() == \
        "Bereit. Das nächste Diktat wird E-Mail, weil Thunderbird vorn ist."
    assert fuss._rechts.text() == "F9 halten" and "Studiomikrofon" in fuss._rechts.toolTip()
    fuss.setze_ki("laedt")
    fuss.setze_zustand(AppState.LISTENING)
    assert fuss._lage.text() == "Nimmt auf. KI lädt …"


def test_fleech_selbst_ist_nie_das_ziel(qapp):
    vorn = ["thunderbird.exe"]
    fuss = Fusszeile(_einstellungen(), vordergrund=lambda: (vorn[0], ""))
    fuss.aktualisiere()
    vorn[0] = "Fleech.exe"
    fuss.aktualisiere()
    assert "weil Thunderbird zuletzt vorn war" in fuss.accessibleName()


def test_format_waehlen_und_zurueck_auf_automatisch(qapp):
    fuss = _fuss()
    gewaehlt = []

    def setze(name):
        gewaehlt.append(name)
        fuss._settings.profiles.active = name

    fuss.format_gewaehlt.connect(setze)
    fuss.wort.gewaehlt.emit("Standard")
    assert gewaehlt == ["Standard"] and "von Hand" in fuss.accessibleName()
    assert fuss.wort.wert() == "Standard"
    assert [o[0] for o in fuss.wort._optionen] == ["", "Standard", "E-Mail"]


def test_verworfen_bietet_doch_erkennen_bis_zum_naechsten_diktat(qapp):
    fuss = _fuss()
    fuss.zeige_verworfen(True)
    assert not fuss.knopf.isHidden() and fuss.wort.isHidden()
    fuss.setze_zustand(AppState.IDLE)                 # kommt beim Verwerfen selbst
    assert not fuss.knopf.isHidden()
    fuss.setze_zustand(AppState.LISTENING)
    assert fuss.knopf.isHidden() and not fuss.wort.isHidden()


# -- Im Fenster --------------------------------------------------------------------------


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    return make_main_window(tmp_path, monkeypatch, with_data=True)[0]


def _gewaehlt(fenster) -> str:
    offen = [k for k, s in fenster.band.stationen.items() if s.isChecked()]
    offen += [k for k, s in fenster.kopf.seiten.items() if s.isChecked()]
    assert len(offen) == 1, offen
    return offen[0]


def test_jede_station_fuehrt_zu_ihrer_seite(fenster):
    assert _gewaehlt(fenster) == "text"
    for station, seite, zeile in (("stimme", "stimme", None), ("woerter", "woerter", None),
                                  ("format", "format", None), ("text", "home", None)):
        fenster.band.stationen[station].click()
        assert fenster.PAGE_KEYS[fenster._stack.currentIndex()] == seite
        if zeile is not None:
            assert fenster.settings_panel._nav.currentRow() == zeile
        assert _gewaehlt(fenster) == station
    fenster.kopf.seiten["insights"].click()
    assert _gewaehlt(fenster) == "insights"
    fenster.kopf.seiten["allgemein"].click()
    assert fenster._stack.currentWidget() is fenster.allgemein
    assert _gewaehlt(fenster) == "allgemein"


def test_bisherige_ansichten_gehoeren_zu_allgemein(fenster):
    for seite in ("profiles", "apps", "formate", "settings"):
        fenster.show_page(seite)
        assert _gewaehlt(fenster) == "allgemein"
    for zeile in range(len(fenster.settings_panel.PAGES)):
        fenster.settings_panel._nav.setCurrentRow(zeile)
        assert _gewaehlt(fenster) == "allgemein"
    fenster.settings_panel._nav.setCurrentRow(3)       # wer auf einer Seite steht, bleibt dort
    fenster.show_page("home")
    fenster.show_page("settings")
    assert fenster.settings_panel._nav.currentRow() == 3


def test_blaettern_nimmt_verlauf_und_band_mit(fenster):
    kopf = fenster.kopf
    neueste = fenster._diktat
    assert kopf.aelter.isEnabled() and not kopf.neuer.isEnabled()
    kopf.aelter.click()
    assert fenster._diktat != neueste and fenster.home.gewaehlt == fenster._diktat
    assert "Eintrag 1" in fenster.band.stationen["text"]._bild.text
    kopf.aelter.click()
    assert not kopf.aelter.isEnabled()
    fenster.refresh_data()
    assert "Eintrag 2" in fenster.band.stationen["text"]._bild.text   # springt nicht zurück
    kopf.neuer.click()
    kopf.neuer.click()
    assert fenster._diktat == neueste


def test_neues_diktat_erscheint_im_band(fenster, monkeypatch):
    import time

    from fleech.history import DictationRecord

    fenster.show_page("allgemein")
    monkeypatch.setattr(type(fenster), "isVisible", lambda self: True)
    nr = fenster._store.add(DictationRecord(
        ts=time.time() + 5, raw="ganz neu", cleaned="Ganz neu.", audio_seconds=2, app="a.exe"))
    fenster.ton_fn = lambda nummer: np.ones(16000, np.float32) if nummer == nr else None
    fenster.refresh_data()
    station = fenster.band.stationen["stimme"]
    assert fenster._diktat == nr and station._bild.pegel
    assert station.accessibleName() == "Stimme: 2 Sekunden"


def test_ohne_diktate_bleibt_das_band_leer(qapp, tmp_path, monkeypatch):
    fenster = make_main_window(tmp_path, monkeypatch)[0]
    fenster.grab()
    assert fenster.kopf._wann.text() == "Noch kein Diktat"
    assert fenster.kopf.aelter.isHidden()
    assert fenster.band.stationen["woerter"].accessibleName() == "Wörter"


def test_kleines_fenster_gehoert_den_diktaten(fenster, qapp):
    def rahmen(b, h):
        fenster.resize(b, h)
        fenster.grab()
        qapp.processEvents()
        return [t.height() for t in (fenster.kopf, fenster.band, fenster.fuss)]

    assert sum(rahmen(*MINDESTGROESSE)) <= 130
    assert rahmen(860, 700) == [44, 78, 42]
    assert rahmen(1120, 780) == [48, 98, 42]


def test_band_ist_nur_beim_verlauf_offen(fenster, qapp):
    """Nutzer, 2026-12-28: Auf der Statistik nahm die Übersicht die halbe Ansicht weg."""
    fenster.resize(1120, 780)
    offen = fenster.band.height()
    for seite in ("insights", "allgemein", "settings", "stimme", "woerter", "format", "apps"):
        fenster.show_page(seite)
        assert fenster.band.height() == 36 and fenster.kopf.klappe.isHidden(), seite
        fenster.grab()
    fenster.show_page("home")
    assert fenster.band.height() == offen and not fenster.kopf.klappe.isHidden()


def test_eingeklappt_bleibt_eingeklappt(fenster):
    from fleech.usersettings import UserSettings as Einst

    fenster.resize(1120, 780)
    offen = fenster.band.height()
    fenster.kopf.klappe.click()
    assert fenster.band.height() == 36
    assert fenster.kopf.klappe.accessibleName() == "Übersicht ausklappen"
    assert Einst.load().interface.band_zu is True          # überlebt den Neustart
    fenster.show_page("insights")
    fenster.show_page("home")
    assert fenster.band.height() == 36
    fenster.kopf.klappe.click()
    assert fenster.band.height() == offen and Einst.load().interface.band_zu is False


def test_band_mit_der_tastatur(fenster, qapp):
    station = fenster.band.stationen["format"]
    QTest.keyClick(station, Qt.Key_Return)
    assert _gewaehlt(fenster) == "format"
    from PySide6.QtGui import QShortcut

    tasten = {k.key().toString() for k in fenster.findChildren(QShortcut)}
    assert {"Alt+1", "Alt+2", "Alt+3", "Alt+4"} <= tasten


# -- Doch erkennen -----------------------------------------------------------------------


def _app():
    from fleech.ui.desktop import DesktopApp

    app = types.SimpleNamespace(gezeigt=[], lauf=[], zustand=[])
    app.window = types.SimpleNamespace(
        fuss=types.SimpleNamespace(zeige_verworfen=app.gezeigt.append))
    app.bus = types.SimpleNamespace(set_state=lambda *a: app.zustand.append(a[0]))
    app._process = lambda audio, **k: app.lauf.append((len(audio), k))
    return app, DesktopApp


def test_verworfene_aufnahme_wird_nur_in_die_ablage_erkannt():
    import threading

    from fleech.ui.desktopapp.verworfen import merke_verworfen

    app, DesktopApp = _app()
    merke_verworfen(app, np.zeros(0, np.float32))
    assert app.gezeigt == [False] and app._verworfene_aufnahme is None
    merke_verworfen(app, np.zeros(800, np.float32))
    DesktopApp._doch_erkennen(app)
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(0.2)
    assert app.lauf == [(800, {"nur_ablage": True})]
    assert app._verworfene_aufnahme is None and app.gezeigt[-1] is False
    DesktopApp._doch_erkennen(app)                      # nichts mehr da
    assert len(app.lauf) == 1


def test_injector_tippt_bei_nur_ablage_nichts():
    from fleech.injection import TextInjector

    injector, ablage = TextInjector(), []
    injector._set_clipboard = ablage.append
    injector._get_clipboard = lambda: ablage[-1]
    injector._paste_keystroke = lambda: pytest.fail("darf nicht einfügen")
    injector.nur_ablage = True
    assert injector.inject("Doch noch da.") is False
    assert ablage == ["Doch noch da."]


def test_nur_ablage_gilt_genau_einen_lauf():
    import threading

    from fleech.ui.desktop import DesktopApp

    injector, gesehen = types.SimpleNamespace(nur_ablage=False), []
    app = types.SimpleNamespace(
        _process_lock=threading.Lock(), _llms_unloaded=False, bus=None,
        pipeline=types.SimpleNamespace(injector=injector),
        _process_locked=lambda *a, **k: gesehen.append((injector.nur_ablage, k)))
    DesktopApp._process(app, b"x", nur_ablage=True)
    DesktopApp._process(app, b"x")
    assert gesehen == [(True, {"nur_ablage": True}), (False, {})]
    assert injector.nur_ablage is False


# -- Verlauf im Fenster ------------------------------------------------------------------


def test_leere_suche_laesst_das_band_stehen(fenster):
    vorher = fenster.band.stationen["text"]._bild
    fenster.home.leiste.suche.setText("gibtesnicht")
    fenster.home._gefiltert()
    assert fenster.home.liste.eintraege() == []
    assert fenster.band.stationen["text"]._bild is vorher


def test_geloeschtes_diktat_verschwindet_aus_dem_band(fenster):
    erstes = fenster._diktat
    fenster.home.loesche(erstes)
    assert fenster._diktat not in (0, erstes)
    assert "Eintrag 1" in fenster.band.stationen["text"]._bild.text
    fenster.home.nimm_zurueck()
    assert fenster._diktat == erstes and not fenster.kopf.neuer.isEnabled()


def test_wort_merken_wirkt_im_woerterbuch_und_geht_ganz_zurueck(fenster):
    regeln = fenster.settings.output.dictionary
    vorher = list(regeln)
    nummer = fenster._diktat
    fenster.home._verbessere(nummer, 0, "Eintrag", "Notiz", True)
    assert "Eintrag => Notiz" in regeln
    assert "Eintrag => Notiz" in fenster.settings_panel._dictionary_editor.toPlainText()
    assert fenster.band.stationen["text"]._bild.text.startswith("Notiz 0")
    fenster.home.nimm_zurueck()
    assert list(regeln) == vorher
    assert "Notiz" not in fenster.settings_panel._dictionary_editor.toPlainText()
    assert fenster.band.stationen["text"]._bild.text.startswith("Eintrag 0")


def test_vorhandene_regel_bleibt_beim_rueckgaengig(fenster):
    fenster.settings.output.dictionary.append("Eintrag => Notiz")
    assert fenster._add_dictionary_rule("Eintrag", "Notiz") is None


def test_aufbewahren_oeffnet_den_datenschutz(fenster):
    fenster.home._oeffne_aufbewahren()
    assert fenster._stack.currentWidget() is fenster.allgemein      # Gruppe „Deine Daten“


def test_langes_diktat_steht_in_der_kleinen_schrift(fenster):
    import time

    from fleech.history import DictationRecord
    from fleech.ui.theme import FS_WORT, FS_WORT_GROSS

    fenster.resize(1120, 780)
    fenster.grab()
    offen = fenster.home.liste.eintrag(fenster._diktat)
    assert offen._textgroesse()[0] == FS_WORT_GROSS
    fenster._store.add(DictationRecord(ts=time.time() + 9, raw="wort " * 90,
                                       cleaned="Wort " * 90, audio_seconds=40, app="a.exe"))
    fenster.home.refresh()
    assert fenster.home.liste.eintrag(fenster._diktat)._textgroesse()[0] == FS_WORT
