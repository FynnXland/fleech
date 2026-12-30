"""Rechner erkennen, Passendes vorschlagen, nie selbst umstellen (7.12.0)."""

import threading
import types

import pytest

from fleech import empfehlung as emp
from fleech import hookvorrang, rechner
from fleech.empfehlung import AUS, GROSS, KLEIN, Aenderung, Befund, Erfahrung
from fleech.rechner import Rechner, Tempo
from fleech.usersettings import UserSettings

SCHNELL, LANGSAM = Tempo(350, 24), Tempo(134, 8.4)          # gemessen, siehe `empfehlung.py`
STARK = Rechner("i7", 16, 31.8, "RTX 4070", 12.0, True)
VIER_GB = Rechner("i5", 6, 15.9, "GTX 1650", 4.0, True)
RADEON = Rechner("Ryzen", 8, 31.8, "Radeon RX 7800 XT", 16.0, False)
LAPTOP = Rechner("i5", 4, 15.8)
KLEINER_LAPTOP = Rechner("i3", 4, 7.8)


@pytest.mark.parametrize("r, tempo, nano, ki", [
    (STARK, None, False, GROSS),
    (VIER_GB, None, True, KLEIN),
    (RADEON, None, True, GROSS),
    (LAPTOP, SCHNELL, True, GROSS),
    (LAPTOP, LANGSAM, True, AUS),
    (LAPTOP, None, True, None),                    # noch nicht gemessen: zur KI nichts sagen
    (KLEINER_LAPTOP, SCHNELL, True, AUS),          # 8 GB: Die KI allein nähme 5
    (Rechner("alt", 2, 15.8), None, True, AUS),
    (Rechner("i7", 8, 31.8, "GTX 1050", 2.0, True), LANGSAM, True, AUS),
    (Rechner(), None, True, None),                 # nichts lesbar
])
def test_was_zu_welchem_rechner_passt(r, tempo, nano, ki):
    assert emp.empfehle(r, tempo) == emp.Empfehlung(nano, ki)


def test_echte_diktate_schlagen_die_vorhersage():
    assert emp.empfehle(LAPTOP, SCHNELL, Erfahrung(ki_langsam=True)).ki == AUS
    assert emp.empfehle(LAPTOP, LANGSAM, Erfahrung(ki_langsam=False, ki_flott=True)).ki is None
    # Auf einer großen Karte heißt langsam: Sie ist gerade voll. Die KI bleibt.
    assert emp.empfehle(STARK, None, Erfahrung(ki_langsam=True)).ki == GROSS
    assert emp.empfehle(STARK, None, Erfahrung(erkennung_langsam=True)).nano


def test_erfahrung_braucht_genug_diktate_und_misst_an_der_laenge():
    assert emp.erfahrung([(20, 9000, False)] * 3, [(5, 9000)] * 3) == Erfahrung()
    e = emp.erfahrung([(20, 1000, True)] * 2 + [(20, 800, False)] * 2, [(5, 6000)] * 4)
    assert e.ki_langsam is False and e.erkennung_langsam     # die Hälfte ging gut
    assert emp.erfahrung([(20, 1, True)] * 3 + [(20, 800, False)], []).ki_langsam
    assert emp.erfahrung([(500, 4000, False)] * 4, []).ki_flott      # lang darf dauern
    assert emp.erfahrung([], [(300, 20000)] * 9).erkennung_langsam is None


def _einstellungen(**ki):
    s = UserSettings()
    s.general.onboarding_done = True
    for name, wert in ki.items():
        setattr(s.ki, name, wert)
    return s


def test_vorgeschlagen_wird_nur_leichteres():
    s = _einstellungen()
    assert emp.aenderung(s, emp.Empfehlung(True, AUS), GROSS, True) == Aenderung(True, AUS)
    assert not emp.aenderung(s, emp.Empfehlung(False, GROSS), "gemma3:12b", False)
    assert emp.aenderung(s, emp.Empfehlung(False, GROSS), "gemma3:4b-text", True).ki == GROSS
    s.advanced.stt_modell = "nano"
    assert not emp.aenderung(s, emp.Empfehlung(False, None), GROSS, False)
    assert not emp.aenderung(s, emp.Empfehlung(True, KLEIN), KLEIN, False)


@pytest.mark.parametrize("anbieter", ["openai", AUS])
def test_cloud_und_ohne_ki_bleiben(anbieter):
    s = _einstellungen(anbieter=anbieter)
    assert emp.aenderung(s, emp.Empfehlung(True, AUS), "x", True) == Aenderung(nano=True)


def test_nano_nur_fuer_sprachen_die_es_kann():
    s = _einstellungen()
    for sprache, geht in (("de", True), ("auto", True), ("sv", False)):
        s.general.language = sprache
        assert emp.aenderung(s, emp.Empfehlung(True, None), GROSS, True).nano is geht


def test_ohne_karte_bleibt_ein_kern_frei():
    assert emp.ki_threads(LAPTOP) == 3 and emp.ki_threads(Rechner("x", 24, 64)) == 8
    assert emp.ki_threads(STARK) == 0 and emp.ki_threads(Rechner()) == 0


def test_jeder_ollama_aufruf_nennt_dieselben_kerne(monkeypatch):
    """Weicht einer ab, laedt Ollama das Modell vor jedem Diktat neu."""
    from fleech.config import AppConfig
    from fleech.llm.client import ladeoptionen

    s, cfg = _einstellungen(), AppConfig()
    s.apply_to(cfg)
    assert "num_thread" not in ladeoptionen(cfg.llm_cleanup)
    s.rechner.ki_threads = 3
    s.apply_to(cfg)
    for ep in (cfg.llm_cleanup, cfg.llm_cleanup_fast, cfg.llm_command):
        assert ladeoptionen(ep)["num_thread"] == 3

    import io
    import json
    import urllib.request

    from fleech.llm import ChatClient
    from fleech.llm.client import ollama_preload
    from fleech.llm.messung import aufwaermen

    gesendet = []

    class Antwort(io.BytesIO):
        status = 200

    def urlopen(anfrage, timeout=None):
        if getattr(anfrage, "data", None):
            gesendet.append(json.loads(anfrage.data)["options"])
        return Antwort(b'{"message": {"content": "ok"}, "models": []}')

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    ollama_preload(cfg.llm_cleanup)
    aufwaermen(cfg.llm_cleanup, "S")
    ChatClient(cfg.llm_cleanup).complete("S", "u")
    assert [(o["num_ctx"], o["num_thread"]) for o in gesendet] == [(8192, 3)] * 3


def test_untersuche_misst_nur_wenn_es_ruhig_ist(monkeypatch):
    monkeypatch.setattr(rechner, "lies", lambda: LAPTOP)
    monkeypatch.setattr(rechner, "probe", lambda kerne: SCHNELL)
    ruhe = iter([False, False, True])
    monkeypatch.setattr(rechner, "ruhig", lambda: next(ruhe))
    assert emp.untersuche(versuche=1).tempo is None
    assert emp.untersuche(versuche=2).tempo == SCHNELL
    # gemerkt: kein zweites Mal; nach einem Umbau schon
    assert emp.untersuche((LAPTOP.kennung(), LANGSAM)).tempo == LANGSAM
    with pytest.raises(StopIteration):
        emp.untersuche(("anderer", LANGSAM))


def test_letzte_zeiten_aus_dem_verlauf(tmp_path):
    from fleech import gruende
    from fleech.history import DictationRecord, HistoryStore
    from fleech.llm.mitschnitt import KiAufruf

    store = HistoryStore(tmp_path / "h.db")

    def diktat(modell, ms, laden=0, fehler="", grund=""):
        store.add(DictationRecord(
            ts=1000.0, raw="a b c", cleaned="a b c", audio_seconds=5.0, stt_ms=700, llm_ms=ms, reason=grund,
            stt_modell="nano", ki=[KiAufruf("ollama", modell, "s", "e", ms=ms,
                                            laden_ms=laden, fehler=fehler)]))

    diktat("m", 9000, laden=8000)
    diktat("m", 6000, fehler="Zeitgrenze überschritten", grund=gruende.KI_FRIST)
    diktat("m", 5, fehler="URLError")                        # Ollama aus: sagt nichts übers Tempo
    diktat("anderes", 400)
    ki, erkannt = store.letzte_zeiten("m", "nano", 0, 10)
    assert sorted((ms, gerissen) for _w, ms, gerissen in ki) == [(1000, False), (6000, True)]
    assert erkannt == [(5.0, 700)] * 4
    assert store.letzte_zeiten("m", "large-v3-turbo", 0, 10)[1] == []


def test_eingebaute_grafik_zaehlt_nicht(monkeypatch):
    from fleech import speicherbedarf

    monkeypatch.setattr(speicherbedarf, "_nvidia", lambda *a: [])
    monkeypatch.setattr(rechner, "cuda_rechenarten", lambda: set())
    monkeypatch.setattr(rechner.sys, "platform", "win32")
    karten = [("AMD Radeon(TM) Graphics", 8.0), ("AMD Radeon 780M Graphics", 8.0),
              ("Intel(R) UHD Graphics 770", 2.0), ("Intel(R) Iris(R) Xe Graphics", 2.0)]
    monkeypatch.setattr(rechner, "_prozessor", lambda: "x")
    monkeypatch.setattr(rechner, "_karten_windows", lambda: karten)
    assert rechner.lies().karte_gb == 0
    monkeypatch.setattr(rechner, "_karten_windows",
                        lambda: karten + [("AMD Radeon RX 6600", 8.0), ("Intel(R) Arc(TM) A770 Graphics", 16.0)])
    assert rechner.lies().karte == "Intel(R) Arc(TM) A770 Graphics"


def test_lies_und_probe_auf_diesem_rechner():
    r = rechner.lies()
    assert r.kerne >= 1 and r.ram_gb > 0.5
    t = rechner.probe(2)
    assert t.gflops > 0 and t.gb_s > 0


@pytest.mark.parametrize("kann, art", [
    ({"int8_float16", "int8_float32", "float32"}, "int8_float16"),
    ({"int8_float32", "float32"}, "int8_float32"),           # GTX 10xx: kein float16
    ({"float32"}, "float32"), (set(), "int8")])
def test_rechenart_richtet_sich_nach_der_karte(monkeypatch, kann, art):
    from fleech.stt.faster_whisper_stt import waehle_rechenart

    monkeypatch.setattr(rechner, "cuda_rechenarten", lambda: kann)
    assert waehle_rechenart("auto", "auto") == art


@pytest.mark.skipif("sys.platform != 'win32'")
def test_tastatur_thread_bekommt_vorrang():
    ende = threading.Event()
    faden = threading.Thread(target=ende.wait, daemon=True)
    faden.start()
    try:
        assert hookvorrang.vorrang(faden) == 0
        assert hookvorrang.gib_vorrang(faden)
        assert hookvorrang.vorrang(faden) == hookvorrang.HOECHSTER
    finally:
        ende.set()
    assert not hookvorrang.gib_vorrang(object())


# -- Wache und Fenster ----------------------------------------------------------------------

pytest.importorskip("PySide6")


@pytest.fixture
def app(qapp):
    from fleech.config import AppConfig
    from fleech.ui.desktopapp.rechnerwache import RechnerMixin
    from fleech.ui.state import AppState

    class App(RechnerMixin):
        _was_gaming = False

        def __init__(self):
            self.settings, self.config = _einstellungen(), AppConfig()
            self.bus = types.SimpleNamespace(state=AppState.IDLE)
            self.store = types.SimpleNamespace(letzte_zeiten=lambda *a: ([], []))
            self.geaendert, self.auftraege = [], []
            self._rechner_bote = types.SimpleNamespace(
                starte=lambda fn, name: self.auftraege.append(fn))

        _on_setting_changed = property(lambda self: self.geaendert.append)
        _einfuehrung_offen = staticmethod(lambda: False)
        _ki_lokal = staticmethod(lambda: True)
        _llm_endpoints = lambda self: [self.config.llm_cleanup]      # noqa: E731

    a = App()
    yield a
    if a._rechner_dialog is not None:
        a._rechner_dialog.close()


def test_vorschlag_stellt_erst_auf_klick_um(app):
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    d = app._rechner_dialog
    assert d.isVisible() and not d.ja.isHidden() and not app.geaendert
    assert app.settings.ki.anbieter == "ollama" and app.config.llm_cleanup.num_thread == 3
    d.ja.click()
    assert app.geaendert == ["stt_modell", "ki"]
    assert (app.settings.ki.anbieter, app.settings.advanced.stt_modell) == (AUS, "nano")
    assert d.ja.isHidden() and not d.fertig.isHidden()


def test_abgelehnt_heisst_abgelehnt_der_knopf_geht_trotzdem(app):
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    app._rechner_dialog.nein.click()
    app._rechner_gezeigt = False                              # nächste Sitzung
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    assert not app._rechner_dialog.isVisible() and not app.geaendert
    app.zeige_rechner()
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    assert app._rechner_dialog.isVisible() and not app._rechner_dialog.ja.isHidden()


def test_je_sitzung_ein_fenster_und_nie_beim_diktat(app):
    from fleech.ui.state import AppState

    app.bus.state = AppState.LISTENING
    app._pruefe_rechner()
    assert not app.auftraege
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    assert app._rechner_dialog is None                        # fing während der Prüfung an
    app.bus.state = AppState.IDLE
    app._pruefe_rechner()
    assert len(app.auftraege) == 1
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    app._rechner_dialog.close()                               # X = später
    app._rechner_geprueft(Befund(LAPTOP, LANGSAM))
    assert not app._rechner_dialog.isVisible() and not app.settings.rechner.abgelehnt


def test_starker_rechner_wird_nie_gefragt(app):
    app._rechner_geprueft(Befund(STARK, None, Erfahrung(ki_langsam=True)))
    assert app._rechner_dialog is None and app.config.llm_cleanup.num_thread == 0


def test_neuer_rechner_vergisst_tempo_und_absage(app):
    from fleech.ui.desktopapp.rechnerwache import gemerkt, merke

    merke(app.settings, Befund(LAPTOP, LANGSAM))
    app.settings.rechner.abgelehnt.append("nano|aus")
    assert gemerkt(app.settings) == (LAPTOP.kennung(), LANGSAM)
    assert not merke(app.settings, Befund(LAPTOP, LANGSAM))
    merke(app.settings, Befund(RADEON))
    assert gemerkt(app.settings) == (RADEON.kennung(), None) and not app.settings.rechner.abgelehnt


# -- Einführung -----------------------------------------------------------------------------


def _seite(fertig=False):
    from fleech.ui.onboardingseiten.ki import KiSeite

    s = _einstellungen()
    s.general.onboarding_done = fertig
    return KiSeite(s, netz=False), s


def test_erststart_waehlt_das_passende_vor(qapp):
    seite, s = _seite()
    seite.rechner_da(Befund(KLEINER_LAPTOP))
    assert seite.weg() == AUS and "empfohlen" in seite._aus.text()
    assert "empfohlen" not in seite._lokal.text()
    assert seite.waehle_erkennung() and s.advanced.stt_modell == "nano"
    seite, s = _seite()
    seite.rechner_da(Befund(VIER_GB))
    assert (seite.weg(), seite.modell()) == ("ollama", KLEIN)
    seite, s = _seite()
    seite.rechner_da(Befund(STARK))
    assert seite.weg() == "ollama" and not seite.waehle_erkennung()


def test_eigene_wahl_und_alte_einstellungen_bleiben(qapp):
    seite, _s = _seite()
    seite._cloud.click()
    seite.rechner_da(Befund(KLEINER_LAPTOP))
    assert seite.weg() not in (AUS, "ollama")
    seite, s = _seite(fertig=True)
    seite.rechner_da(Befund(KLEINER_LAPTOP))
    assert seite.weg() == "ollama" and not seite.waehle_erkennung()
    assert s.advanced.stt_modell == "standard"
