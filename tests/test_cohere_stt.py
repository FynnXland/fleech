"""Erkennung mit Nano (`fleech/stt/cohere_stt.py`) — ohne Modell und Grafikkarte: `transcribe_cpp`
ist eine Attrappe. Was sie festhaelt, sind die gemessenen Bedingungen: Rauschen, Threads, Rueckfall."""

import sys
import types

import numpy as np
import pytest

from fleech.config import STTConfig
from fleech.stt import cohere_stt, create_stt
from fleech.stt.lokal import ModellFehlt, modellordner
from fleech.stt.modellwahl import NANO


class Fehler(Exception):
    pass


class Abgeschnitten(Fehler):
    partial_result = types.SimpleNamespace(text="nur der Anfang", words=[])


def wort(text, a, b):
    return types.SimpleNamespace(text=text, t0_ms=a, t1_ms=b)


@pytest.fixture
def nano(monkeypatch):
    """(baue, laeufe, geladen): `baue(device)` liefert die Engine, `laeufe` sammelt die Aufrufe."""
    laeufe, geladen, scheitert = [], [], {}

    class Sitzung:
        def __init__(self, weg, n):
            self.weg = weg
            geladen.append((weg, n))

        def run(self, ton, **opt):
            laeufe.append((self.weg, ton, opt))
            if self.weg in scheitert:
                raise scheitert[self.weg]
            return types.SimpleNamespace(text=" Hallo  Welt. ", words=[
                wort("Hallo", 0, 300), wort("Welt.", 320, 700), wort("Und", 900, 1000),
                wort("dann", 2000, 2300)])

    class Model:
        def __init__(self, pfad, backend):
            if ("laden", backend) in scheitert:
                raise Fehler("kein Vulkan")
            self.weg = backend
            self.device = types.SimpleNamespace(
                device_type="cpu" if backend == "cpu" else "gpu", description=backend)

        def session(self, n_threads):
            return Sitzung(self.weg, n_threads)

    monkeypatch.setitem(sys.modules, "transcribe_cpp", types.SimpleNamespace(
        Model=Model, TranscribeError=Fehler, OutputTruncated=Abgeschnitten))
    monkeypatch.setattr(cohere_stt, "modelldatei", lambda: "nano.gguf")

    def baue(device="auto"):
        engine = create_stt(STTConfig(model_size=NANO, device=device))
        assert isinstance(engine, cohere_stt.CohereSTT)
        return engine
    return baue, laeufe, geladen, scheitert


def test_stiller_ton_bekommt_leises_rauschen(nano):
    """Auf lauter Nullen erfand das Modell 244 Woerter in 40 s (2026-12-27 gemessen)."""
    baue, laeufe, *_ = nano
    assert baue().transcribe(np.zeros(16000, dtype=np.float32), 16000) == "Hallo Welt."
    ton = laeufe[0][1]
    assert ton.dtype == np.float32 and np.count_nonzero(ton) > 15000
    assert 0.5e-5 < float(ton.std()) < 2e-5          # -100 dB: unhoerbar
    # Gleicher Ton, gleicher Text: das Rauschen ist jedes Mal dasselbe.
    assert np.array_equal(cohere_stt.mit_rauschen(np.zeros(99, dtype=np.float32)),
                          cohere_stt.mit_rauschen(np.zeros(99, dtype=np.float32)))


def test_lange_pausen_werden_gekuerzt_und_sprache_bleibt():
    """Nach 15 s Stille fehlte der Satz danach. Gekuerzt wird nur die Pause."""
    sr = 16000
    ton = np.zeros(40 * sr, dtype=np.float32)
    stuecke = [(10 * sr, 12 * sr), (15 * sr, 16 * sr), (31 * sr, 33 * sr)]
    for wert, (a, b) in enumerate(stuecke, 1):
        ton[a:b] = wert
    kurz = cohere_stt.kuerze_pausen(ton, lambda _a: [{"start": a, "end": b} for a, b in stuecke])
    # 10 s davor, 15 s dazwischen und 7 s danach schrumpfen auf je 2 s; die 3-s-Pause bleibt.
    assert kurz.size == (2 + 2 + 3 + 1 + 2 + 2 + 2) * sr
    assert [int((kurz == w).sum()) for w in (1, 2, 3)] == [2 * sr, sr, 2 * sr]


def test_ohne_erkannte_sprache_bleibt_der_ton_ganz():
    ton = np.ones(10 * 16000, dtype=np.float32)
    assert cohere_stt.kuerze_pausen(ton, lambda _a: []) is ton
    assert cohere_stt.kuerze_pausen(ton[:100], None).size == 100


def test_hoechstens_sechs_threads(nano, monkeypatch):
    baue, _, geladen, _ = nano
    monkeypatch.setattr(cohere_stt.os, "cpu_count", lambda: 24)
    baue().load()
    monkeypatch.setattr(cohere_stt.os, "cpu_count", lambda: 4)
    baue().load()
    assert [n for _w, n in geladen] == [6, 2]


@pytest.mark.parametrize("gesetzt, erwartet", [("de", "de"), ("en", "en"), ("auto", None),
                                               ("", None), ("sv", None)])
def test_sprache(nano, gesetzt, erwartet):
    baue, laeufe, *_ = nano
    engine = baue()
    engine.cfg.language = gesetzt
    engine.transcribe(np.ones(16000, dtype=np.float32), 16000)
    assert laeufe[0][2]["language"] == erwartet


def test_abschnitt_nimmt_seine_eigene_sprache(nano):
    baue, laeufe, *_ = nano
    assert baue().transcribe_abschnitt(np.ones(9, dtype=np.float32), "Hinweis", "en") == ("Hallo Welt.", "")
    baue().transcribe_abschnitt(np.ones(9, dtype=np.float32), None, "")
    assert [x[2]["language"] for x in laeufe] == ["en", None]


def test_ohne_grafikkarte_geht_es_auf_dem_prozessor_weiter(nano):
    baue, laeufe, _, scheitert = nano
    scheitert[("laden", "auto")] = True
    engine = baue()
    engine.transcribe(np.ones(16000, dtype=np.float32), 16000)
    assert laeufe[0][0] == "cpu" and engine.auf_prozessor and engine.vorschau_takt_s > 1


def test_volle_grafikkarte_mitten_im_diktat(nano):
    baue, laeufe, _, scheitert = nano
    scheitert["auto"] = Fehler("out of device memory")
    engine = baue()
    assert engine.transcribe(np.ones(16000, dtype=np.float32), 16000) == "Hallo Welt."
    assert [x[0] for x in laeufe] == ["auto", "cpu"] and engine.auf_prozessor


def test_fehler_auf_dem_prozessor_wird_nicht_verschluckt(nano):
    baue, _, _, scheitert = nano
    scheitert["cpu"] = Fehler("kaputt")
    with pytest.raises(Fehler):
        baue("cpu").transcribe(np.ones(16000, dtype=np.float32), 16000)


def test_abgeschnittene_ausgabe_liefert_den_anfang(nano):
    baue, _, _, scheitert = nano
    scheitert["auto"] = Abgeschnitten()
    assert baue().transcribe(np.ones(16000, dtype=np.float32), 16000) == "nur der Anfang"


def test_vorschau_buendelt_an_satzende_und_luecke(nano):
    baue, *_ = nano
    stuecke = baue().transcribe_segments(np.ones(16000, dtype=np.float32))
    assert [(s.text, s.start, s.end) for s in stuecke] == [
        ("Hallo Welt.", 0.0, 0.7), ("Und", 0.9, 1.0), ("dann", 2.0, 2.3)]


def test_vorschau_nutzt_das_diktat_modell(nano):
    from fleech.ui.desktopapp.modelle import ModelleMixin

    engine = nano[0]()
    app = types.SimpleNamespace(pipeline=types.SimpleNamespace(stt=engine), _preview_model=None)
    assert ModelleMixin._ensure_preview_model(app) is engine


def test_fehlende_oder_halbe_datei_heisst_modell_fehlt(tmp_path, monkeypatch):
    from huggingface_hub import constants

    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))
    with pytest.raises(ModellFehlt):
        modellordner(NANO)
    ordner = tmp_path / ("models--" + cohere_stt.REPO.replace("/", "--")) / "snapshots" / cohere_stt.FASSUNG
    ordner.mkdir(parents=True)
    (ordner / cohere_stt.DATEI).write_bytes(b"halb")
    with pytest.raises(ModellFehlt):
        modellordner(NANO)
    monkeypatch.setattr(cohere_stt, "GROESSE", 4)
    assert modellordner(NANO) == str(ordner)
