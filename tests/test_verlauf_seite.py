"""Wartezeit und Kennzahlen eines Diktats bzw. Zeitraums, ohne Fenster."""

import pytest

from fleech.history import DictationRecord, HistoryStore
from fleech.kennzahlen import Kennzahlen
from fleech.ui.weg.einzelheiten import zeitanteile


def test_zeitanteile_trennen_laden_lesen_und_schreiben():
    e = {"stt_ms": 200, "llm_ms": 5000}
    a = {"laden_ms": 4000, "prompt_ms": 100, "antwort_ms": 800}
    assert [(t, ms) for t, ms in zeitanteile(e, [a])] == [
        ("Erkennung", 200), ("KI lädt", 4000), ("KI liest", 100), ("KI schreibt", 800),
        ("Übriges", 100)]
    # Ein warmes Modell meldet rund 10 ms „Laden" — das ist keines.
    warm = zeitanteile({"stt_ms": 200, "llm_ms": 520},
                       [{"laden_ms": 10, "prompt_ms": 100, "antwort_ms": 400}])
    assert "KI lädt" not in [t for t, _ms in warm]
    # Vor 6.6.6 gab es keine Einzelwerte.
    assert [(t, ms) for t, ms in zeitanteile({"stt_ms": 200, "llm_ms": 700}, [])] == [
        ("Erkennung", 200), ("KI", 700)]


def test_kennzahlen_des_zeitraums(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    for i, llm in enumerate((300, 400, 500, 9000)):
        store.add(DictationRecord(ts=1000 + i, raw="a", cleaned="wort " * 40, audio_seconds=10.0,
                                  stt_ms=100, llm_ms=llm))
    k = store.kennzahlen(1000)
    assert (k.diktate, k.woerter, k.wartezeit_ms, k.wartezeit_p90_ms) == (4, 160, 500, 9100)
    assert k.gespart(40) == pytest.approx(4 * 60 - 40 - 10.6)
    assert store.kennzahlen(1002).diktate == 2 and store.kennzahlen(1000, 1002).diktate == 2
    assert store.kennzahlen(5000) == Kennzahlen()
