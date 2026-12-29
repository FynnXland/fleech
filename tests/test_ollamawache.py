"""Ollama verschwindet, steht still oder ist zu alt: Fleech merkt es und hilft (7.10.0)."""

import subprocess
import types
import urllib.error

import pytest

from fleech import ollama_setup, provisioning
from fleech.llm import client, schlank
from fleech.llm.frist import KiFrist
from fleech.ui.desktopapp import ollamawache
from fleech.ui.state import AppState
from fleech.usersettings import UserSettings

BASE = "http://127.0.0.1:11434"


def _ep(modell="gemma4:e2b", base=BASE):
    return types.SimpleNamespace(model=modell, base_url=base, provider="ollama")


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(ollamawache, "pruefe", ollamawache.echtes_pruefe)
    s = UserSettings()
    s.general.onboarding_done = True
    lagen, status = [], []
    signal = lambda liste: types.SimpleNamespace(emit=lambda *a: liste.append(a[0]))  # noqa: E731
    return types.SimpleNamespace(
        settings=s, _einfuehrung_offen=lambda: False, lagen=lagen, status=status,
        pipeline=types.SimpleNamespace(frist=KiFrist()),
        bus=types.SimpleNamespace(ki_status=signal(status), ollama_lage=signal(lagen)))


def _lage(monkeypatch, weg=True, da=True, startet=True):
    starts = []
    monkeypatch.setattr(ollama_setup, "dienst_weg", lambda *a, **k: weg)
    monkeypatch.setattr(ollama_setup, "binary_present", lambda: da)
    monkeypatch.setattr(ollama_setup, "starte", lambda *a, **k: starts.append(1) or startet)
    return starts


def test_laeuft_ollama_passiert_nichts(app, monkeypatch):
    starts = _lage(monkeypatch, weg=False)
    assert ollamawache.pruefe(app, [_ep()]) and not starts and not app.lagen


def test_installiert_aber_aus_wird_von_selbst_gestartet(app, monkeypatch):
    starts = _lage(monkeypatch)
    app.pipeline.frist._weg_bis = float("inf")
    assert ollamawache.pruefe(app, [_ep()])
    assert starts == [1] and app.status == ["startet"] and not app.lagen
    assert app.pipeline.frist._weg_bis == 0.0            # das naechste Diktat fragt wieder


def test_fehlt_ollama_kommt_die_meldung_und_nie_eine_installation(app, monkeypatch):
    starts = _lage(monkeypatch, da=False)
    monkeypatch.setattr(ollama_setup, "install", lambda *a, **k: pytest.fail("ungefragt"))
    assert not ollamawache.pruefe(app, [_ep()])
    assert app.lagen == ["fehlt"] and app.status == ["fehlt"] and not starts


def test_startet_es_nicht_hoert_fleech_nach_drei_versuchen_auf(app, monkeypatch):
    starts = _lage(monkeypatch, startet=False)
    for _ in range(5):
        assert not ollamawache.pruefe(app, [_ep()])
    assert len(starts) == 3 and set(app.lagen) == {"startet_nicht"}


@pytest.mark.parametrize("endpunkt", [_ep(base="https://api.example.com"), None])
def test_fremder_server_und_cloud_gehen_die_wache_nichts_an(app, monkeypatch, endpunkt):
    _lage(monkeypatch, da=False)
    assert ollamawache.pruefe(app, [endpunkt] if endpunkt else []) and not app.lagen


def test_waehrend_der_einfuehrung_ist_ruhe(app, monkeypatch):
    _lage(monkeypatch, da=False)
    app.settings.general.onboarding_done = False
    assert ollamawache.pruefe(app, [_ep()]) and not app.lagen


@pytest.mark.parametrize("fehler, weg", [
    (urllib.error.URLError(ConnectionRefusedError()), True),
    (urllib.error.URLError(TimeoutError()), False), (TimeoutError(), False)])
def test_ein_ueberlastetes_ollama_gilt_nicht_als_weg(monkeypatch, fehler, weg):
    def urlopen(*a, **k):
        raise fehler
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(ollama_setup, "_frage_dienst", ollama_setup.echtes_frage_dienst)
    assert ollama_setup.dienst_weg() is weg and not ollama_setup.service_running()


# -- Diktate warten nicht mehr auf ein fehlendes Ollama ------------------------------------


def test_nach_dem_ersten_fehlschlag_wird_nicht_mehr_angeklopft():
    class Weg:
        cfg = _ep()
        rufe = 0

        def complete(self, system, user):
            Weg.rufe += 1
            raise urllib.error.URLError(ConnectionRefusedError())

    f = KiFrist()
    for _ in range(3):
        with pytest.raises(OSError):
            f.frage(Weg(), "S", "U")
    assert Weg.rufe == 1
    f.dienst_da()
    with pytest.raises(OSError):
        f.frage(Weg(), "S", "U")
    assert Weg.rufe == 2


# -- Einrichten: starten, zu alt, frisch installiert ohne Modell ------------------------------


def _runner(**kw):
    gemeldet = []
    r = provisioning.SetupRunner(endpoints=[_ep()], stt_model="x", base_url=BASE,
                                 on_state=lambda *a: gemeldet.append(a[:2]), **kw)
    r._schritt_stt = lambda: True
    return r, gemeldet


def test_einrichtung_startet_ein_installiertes_ollama(monkeypatch):
    starts = _lage(monkeypatch)
    monkeypatch.setattr(ollama_setup, "service_running", lambda *a, **k: False)
    assert _runner()[0]._schritt_ollama() and starts == [1]


@pytest.mark.parametrize("klick", [True, False])
def test_zu_altes_ollama_wird_nur_auf_klick_aktualisiert(monkeypatch, klick):
    antworten = [schlank.Ergebnis("", fehler="pull model manifest: 412: requires a newer version of Ollama"),
                 schlank.Ergebnis("gemma4:e2b")]
    updates = []
    monkeypatch.setattr(ollama_setup, "service_running", lambda *a, **k: True)
    monkeypatch.setattr(ollama_setup, "install_available", lambda: True)
    monkeypatch.setattr(ollama_setup, "aktualisiere", lambda *a, **k: updates.append(1) or True)
    monkeypatch.setattr(client, "ollama_installed_models", lambda *a, **k: set())
    monkeypatch.setattr(schlank, "besorge", lambda *a, **k: antworten.pop(0))
    r, gemeldet = _runner(auf_klick=klick)
    assert r.run() is klick
    assert updates == ([1] if klick else [])
    assert ("llm:gemma4:e2b", "done" if klick else "failed") in gemeldet


def test_frisch_installiert_ohne_modell_laedt_trotzdem(monkeypatch):
    """Bis 7.9.0 galt „keine Modelle" als „laeuft nicht": Nach einer Neuinstallation von
    Ollama wurde das Sprachmodell nie geladen."""
    monkeypatch.setattr(client, "ollama_installed_models", lambda *a, **k: set())
    monkeypatch.setattr(ollama_setup, "service_running", lambda *a, **k: True)
    monkeypatch.setattr(schlank, "besorge", lambda base, m, **k: schlank.Ergebnis(m))
    assert client.ensure_ollama_models([_ep()]) == ["gemma4:e2b"]


def test_installation_mit_verwaistem_eintrag_versucht_force(monkeypatch):
    rufe = []

    def run(cmd, **k):
        rufe.append(cmd)
        return subprocess.CompletedProcess(cmd, 0 if "--force" in cmd else 1, "", "")

    monkeypatch.setattr(ollama_setup, "install_available", lambda: True)
    monkeypatch.setattr(ollama_setup, "binary_present", lambda: False)
    monkeypatch.setattr(ollama_setup.subprocess, "run", run)
    assert ollama_setup.install() and len(rufe) == 2 and "--force" in rufe[1]


def test_ollama_startet_ohne_fleechs_nvidia_ordner(monkeypatch, tmp_path):
    exe = tmp_path / "ollama.exe"
    exe.touch()
    (tmp_path / "ollama app.exe").touch()
    eigen = tmp_path / "nvidia" / "cublas" / "bin"
    import os
    monkeypatch.setenv("PATH", os.pathsep.join([str(eigen), "C:/Windows"]))
    gesehen = {}
    monkeypatch.setattr(ollama_setup, "programm", lambda: exe)
    monkeypatch.setattr(ollama_setup.subprocess, "Popen",
                        lambda cmd, **k: gesehen.update(cmd=cmd, **k))
    monkeypatch.setattr(ollama_setup, "warte_auf_dienst", lambda *a, **k: True)
    assert ollama_setup.echtes_starte()
    assert gesehen["cmd"][0].endswith("ollama app.exe") and gesehen["cmd"][1] == "--hide"
    assert gesehen["env"]["PATH"] == "C:/Windows"


# -- Fenster ----------------------------------------------------------------------------


@pytest.fixture
def mixin(app):
    class App(ollamawache.OllamaMixin):
        pass
    a = App()
    a.__dict__.update(app.__dict__)
    a.bus = types.SimpleNamespace(state=AppState.IDLE)
    a.gezeigt, a.gemeldet = [], []
    a.zeige_ollama_hilfe = lambda: a.gezeigt.append(1)
    a.tray = types.SimpleNamespace(notify=lambda *x: a.gemeldet.append(x))
    return a


def test_das_fenster_kommt_einmal_und_nie_waehrend_eines_diktats(mixin):
    mixin.bus.state = AppState.LISTENING
    mixin._on_ollama_lage("fehlt")
    assert not mixin.gezeigt
    mixin.bus.state = AppState.IDLE
    mixin._on_ollama_lage("fehlt")
    mixin._on_ollama_lage("fehlt")
    assert len(mixin.gezeigt) == len(mixin.gemeldet) == 1


@pytest.mark.parametrize("modell, auf_platte, erwartet", [
    ("gemma3:4b-text", False, "gemma4:e2b"), ("gemma3:4b-text", True, "gemma3:4b-text"),
    ("qwen3.5:9b", False, "qwen3.5:9b")])
def test_ist_das_alte_vorgabemodell_auch_weg_kommt_das_neue(mixin, monkeypatch, modell,
                                                            auf_platte, erwartet):
    monkeypatch.setattr(schlank, "liegt_auf_platte", lambda m: auf_platte)
    mixin.settings.ki.modell, mixin._ollama_art = modell, "fehlt"
    endpunkte, neu = mixin._reparaturmodell([_ep(modell)])
    assert [e.model for e in endpunkte] == [erwartet] and neu is (modell != erwartet)


@pytest.mark.parametrize("art", ["fehlt", "startet_nicht", "zu_alt"])
def test_fenster_laesst_sich_bedienen_und_nimmt_keinen_fokus(qapp, monkeypatch, art):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton

    from fleech.ui.ollamadialog import OllamaDialog

    monkeypatch.setattr(ollama_setup, "status", lambda *a, **k: "missing")
    monkeypatch.setattr(ollama_setup, "install_available", lambda: True)
    ohne = []
    d = OllamaDialog(art, [_ep()], "large-v3-turbo", BASE, ohne_ki=lambda: ohne.append(1),
                     nachsehen=False)
    assert d.testAttribute(Qt.WA_ShowWithoutActivating) and not d.isModal()
    assert not any(k.autoDefault() for k in d.findChildren(QPushButton))
    assert d.seite.wartet_auf_ollama() and d.seite._btn.isEnabled()
    d.ohne.click()
    assert ohne == [1]


def test_beheben_steht_nur_da_wenn_ollama_fehlt(qapp):
    from fleech.ui.weg.fusszeile import Fusszeile

    f = Fusszeile(UserSettings(), vordergrund=lambda: ("", ""))
    for art, versteckt in (("bereit", True), ("startet", True), ("fehlt", False), ("bereit", True)):
        f.setze_ki(art)
        assert f.beheben.isHidden() is versteckt


def test_zu_altes_ollama_wird_nicht_jede_minute_neu_versucht(app):
    assert ollamawache.darf_laden(app)
    ollamawache.melde_downloadfehler(app, "pull model manifest: 412: newer version of Ollama")
    assert app.lagen == ["zu_alt"] and not ollamawache.darf_laden(app)


def test_andere_downloadfehler_oeffnen_kein_fenster(app):
    ollamawache.melde_downloadfehler(app, "connection reset by peer")
    assert not app.lagen and ollamawache.darf_laden(app)


# -- Vorgabemodell -------------------------------------------------------------------------


@pytest.mark.parametrize("version, fertig, anbieter, modell, danach", [
    ("7.9.0", True, "ollama", "", "gemma3:4b-text"),       # behaelt, was es hatte
    ("", True, "ollama", "", "gemma3:4b-text"),
    ("7.10.0", True, "ollama", "", ""),                    # hat die neue Vorgabe
    ("7.9.0", False, "ollama", "", ""),                    # noch nichts geladen
    ("7.9.0", True, "ollama", "qwen3.5:9b", "qwen3.5:9b"),
    ("7.9.0", True, "aus", "", "")])
def test_bestandsnutzer_behalten_ihr_modell(tmp_path, version, fertig, anbieter, modell, danach):
    pfad = tmp_path / "settings.json"
    s = UserSettings()
    s.general.last_version, s.general.onboarding_done = version, fertig
    s.ki.anbieter, s.ki.modell = anbieter, modell
    s.save(pfad)
    assert UserSettings.load(pfad).ki.modell == danach


def test_neue_nutzer_bekommen_gemma4():
    from fleech.config import load_config
    from fleech.llm import modellberater as berater
    from fleech.llm.providers import OLLAMA, anbieter

    k = load_config()
    assert {k.llm_cleanup.model, k.llm_cleanup_fast.model, k.llm_command.model,
            anbieter(OLLAMA).modell,
            berater.empfohlenes_modell("ollama", berater.mitgelieferter_katalog())} == {"gemma4:e2b"}
