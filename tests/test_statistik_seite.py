"""Kennzahlen und Diagramm der Statistik; die Seite prüft `test_weg_statistik.py`."""

import datetime as dt
import time

import pytest

from fleech.history import DictationRecord, HistoryStore
from fleech.kennzahlen import Tageswert
from fleech.llm.mitschnitt import KiAufruf
from fleech.ui.pages.wartezeitdiagramm import WartezeitDiagramm, oberkante, satz

HEUTE = dt.date(2026, 12, 23)


def _tag(tag, n=5, median=800, p90=1400):
    return Tageswert(tag, n, median, p90)


def _ki(modell, ms, laden=9, fehler=""):
    return KiAufruf(anbieter="ollama", modell=modell, system="S", eingabe="e", antwort="a",
                    fehler=fehler, ms=ms, laden_ms=laden)


@pytest.fixture
def store(tmp_path):
    return HistoryStore(tmp_path / "h.db")


def _diktat(store, ts=None, stt=100, llm=500, ki=(), **kw):
    return store.add(DictationRecord(ts=ts or time.time(), raw="a b", cleaned="A b.",
                                     audio_seconds=2.0, stt_ms=stt, llm_ms=llm, ki=list(ki), **kw))


def test_wartezeit_je_tag_laesst_leere_tage_weg(store):
    mittag = dt.datetime.combine(dt.date.today(), dt.time(12)).timestamp()
    for ms in (300, 500, 900):
        _diktat(store, mittag, llm=ms)
    _diktat(store, mittag - 3 * 86400, llm=2000)
    _diktat(store, mittag - 86400, stt=0, llm=0)          # kein Messwert
    werte = store.wartezeit_je_tag(mittag - 10 * 86400)
    assert [(w.diktate, w.median_ms, w.p90_ms) for w in werte] == [(1, 2100, 2100), (3, 600, 1000)]
    assert werte[1].tag == dt.date.today()


def test_tempo_je_modell_ohne_kaltstarts_und_fehler(store):
    jetzt = time.time()
    for ms in (900, 1000, 1100):
        _diktat(store, jetzt - 100, ki=[_ki("gemma3", ms)])
    _diktat(store, jetzt, ki=[_ki("gemma4", 300)])
    _diktat(store, jetzt, ki=[_ki("gemma4", 9000, laden=8000)])       # erst geladen
    _diktat(store, jetzt, ki=[_ki("gemma4", 7000, fehler="Zeit")])
    assert [(m.modell, m.diktate, m.median_ms) for m in store.je_modell()] == [
        ("gemma4", 1, 300), ("gemma3", 3, 1000)]
    assert [m.modell for m in store.je_modell(jetzt - 10)] == ["gemma4"]


def test_achse_deckt_die_mediane_und_kappt_ausreisser():
    werte = [_tag(HEUTE - dt.timedelta(days=i)) for i in range(20)] + [_tag(HEUTE, p90=48000)]
    assert 1.4 <= oberkante(werte) <= 2
    assert oberkante([_tag(HEUTE, median=5000, p90=5200)]) >= 5.2
    assert oberkante([]) == 1.0


def test_diagramm_zeigt_tag_unter_der_maus(qapp):
    d = WartezeitDiagramm()
    d.resize(700, 190)
    d.zeige([_tag(HEUTE), _tag(HEUTE - dt.timedelta(days=9), n=1)], 14, heute=HEUTE)
    assert d._tag_bei(d._x(13)) == HEUTE
    assert d._tag_bei(d._x(8)) is None                    # kein Diktat, kein Tooltip
    assert "Median 0,8 s · höchstens 1,4 s" in satz(_tag(HEUTE))
    assert "Median 0,8 s · 9 von 10 höchstens 1,4 s" in satz(_tag(HEUTE, n=10))
    assert satz(_tag(HEUTE, n=1)).endswith("\n0,8 s")
    assert "1 Diktat" in d.accessibleDescription()
    assert not d.grab().isNull()
