"""Die Verlaufsseite 7.0: Liste und Detail nebeneinander, Auswahl, Wartezeit, Tageszeile."""

import time

import pytest

from fleech import gruende
from fleech.history import DictationRecord, HistoryStore
from fleech.kennzahlen import Kennzahlen
from fleech.llm.mitschnitt import KiAufruf
from fleech.ui.pages.tageszeile import werte
from fleech.ui.pages.verlaufdetail import VerlaufDetail, unterschied, zeitanteile
from fleech.ui.pages.verlaufzeile import zeilen_in
from fleech.usersettings import UserSettings


def _aufruf(laden=9, lesen=80, schreiben=400):
    return KiAufruf(anbieter="ollama", modell="gemma4:e2b", system="S", eingabe="e", antwort="a",
                    fehler="", ms=500, laden_ms=laden, prompt_ms=lesen, antwort_ms=schreiben)


def _fuelle(store, n=5, **kw):
    jetzt = time.time()
    return [store.add(DictationRecord(
        ts=jetzt - i * 30, raw=f"ähm text {i}", cleaned=f"Text {i}.", audio_seconds=3.0,
        app="Code.exe", stt_ms=200, llm_ms=500, ki=[_aufruf()], **kw)) for i in range(n)]


@pytest.fixture
def seite(qapp, tmp_path):
    from fleech.ui.pages.home import HomePage

    store = HistoryStore(tmp_path / "h.db")
    s = HomePage(UserSettings(), store)
    s.nummern = _fuelle(store)
    s.resize(1100, 700)
    s.refresh()
    s._ordne()
    return s


def _gewaehlt(s):
    return [z.entry_id for z in zeilen_in(s._timeline_holder) if z.gewaehlt]


# -- Auswahl ---------------------------------------------------------------------------------

def test_neuestes_diktat_steht_im_detail_und_folgt_nach(seite):
    assert _gewaehlt(seite) == [seite.nummern[0]] and seite._detail.nummer == seite.nummern[0]
    neu = seite.store.add(DictationRecord(ts=time.time() + 5, raw="x", cleaned="Neu.",
                                          audio_seconds=1.0))
    seite.refresh()
    assert seite._detail.nummer == neu


def test_eine_aeltere_auswahl_bleibt_beim_naechsten_diktat(seite):
    alt = seite.nummern[2]
    seite._waehle(alt)
    seite.store.add(DictationRecord(ts=time.time() + 5, raw="x", cleaned="Neu.",
                                    audio_seconds=1.0))
    seite.refresh()
    assert _gewaehlt(seite) == [alt] and seite._detail.nummer == alt


def test_nach_dem_loeschen_rueckt_der_nachbar_nach(seite):
    a, b, c, d, e = seite.nummern
    seite._waehle(b)
    seite._delete_entry(b)
    assert seite._detail.nummer == c
    seite._waehle(e)
    seite._delete_entry(e)                 # der letzte: dann der davor
    assert seite._detail.nummer == d


def test_leerer_verlauf_und_leere_suche(seite):
    seite.filter.suche.setText("gibtesnicht")
    assert seite._detail.nummer == 0 and not seite._detail._leer.isHidden()
    seite.filter.suche.setText("")
    assert seite._detail.nummer == seite.nummern[0]


def test_suche_wartet_eine_tipp_pause_ab(seite, qapp):
    """200 Zeilen bei jedem Buchstaben neu zu bauen, machte das Tippen zaeh."""
    gemeldet = []
    seite.filter.geaendert.connect(lambda: gemeldet.append(1))
    seite.show()
    for text in ("t", "te", "tex"):
        seite.filter.suche.setText(text)
    assert not gemeldet and seite.filter._pause.isActive()
    seite.hide()                         # wegblaettern verschluckt die Eingabe nicht
    assert gemeldet == [1] and not seite.filter._pause.isActive()


def test_strg_c_kopiert_das_gewaehlte_diktat(seite, zwischenablage):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    QTest.keyClick(zeilen_in(seite._timeline_holder)[1], Qt.Key_C, Qt.ControlModifier)
    assert zwischenablage == ["Text 1."]


# -- Eine oder zwei Spalten ------------------------------------------------------------------

def test_schmal_tritt_das_detail_an_die_stelle_der_liste(seite):
    seite.resize(600, 500)
    seite._ordne()
    assert not seite._inhalt.isHidden() and seite._detail.isHidden()
    zeilen_in(seite._timeline_holder)[1].clicked.emit()
    assert seite._inhalt.isHidden() and not seite._detail.isHidden()
    assert not seite._detail._zurueck.isHidden()
    seite._detail._zurueck.click()
    assert not seite._inhalt.isHidden() and seite._detail.isHidden()
    seite.resize(1100, 700)
    seite._ordne()
    assert not seite._inhalt.isHidden() and not seite._detail.isHidden()
    assert seite._detail._zurueck.isHidden()


def test_pfeiltasten_oeffnen_schmal_nichts(seite):
    """Waehlen ist nicht oeffnen: Sonst verschwaende beim Blaettern die Liste."""
    seite.resize(600, 500)
    seite._ordne()
    zeilen_in(seite._timeline_holder)[1].fokussiert.emit(seite.nummern[1])
    assert not seite._inhalt.isHidden()


# -- Detail ----------------------------------------------------------------------------------

def _text(d):
    from PySide6.QtGui import QTextDocumentFragment
    from PySide6.QtWidgets import QLabel

    return " | ".join(QTextDocumentFragment.fromHtml(w.text()).toPlainText()
                      for w in d.findChildren(QLabel) if not w.isHidden())


def test_detail_zeigt_profil_fenster_grund_und_verworfenes(qapp):
    d = VerlaufDetail()
    d.zeige({"id": 1, "ts": time.time(), "cleaned": "Der bereinigte Text.", "app": "Code.exe",
             "mode": "cleanup", "words": 3, "reason": gruende.OLLAMA, "profile": "Coding",
             "title": "pipeline.py — Fleech", "dropped": "Go Go Go and or"},
            "der bereinigte text")
    for teil in ("Coding", "pipeline.py — Fleech", gruende.OLLAMA, "Go Go Go and or",
                 "der bereinigte text", "· Code"):
        assert teil in _text(d), teil


def test_detail_ohne_angaben_zeigt_keine_leeren_zeilen(qapp):
    d = VerlaufDetail()
    d.zeige({"id": 1, "ts": time.time(), "cleaned": "Alles gut.", "app": "", "words": 2})
    assert d._grund.isHidden() and d._gesprochen.isHidden() and d._verworfen.isHidden()
    assert d._zeit.isHidden() and d._ton.isHidden() and d._ki.isHidden()


def test_diktiertes_html_bleibt_text(qapp):
    d = VerlaufDetail()
    d.zeige({"id": 1, "ts": time.time(), "cleaned": "Nimm <b>fett</b> & <script>", "words": 3})
    assert "Nimm <b>fett</b> & <script>" in _text(d)


def test_unterschied_zaehlt_fuellwoerter_und_aenderungen():
    assert unterschied("ähm das ist äh gut", "Das ist gut") == "2 Füllwörter entfernt"
    assert unterschied("das ist gud", "Das ist gut") == "1 Wort geändert"
    assert unterschied("gleich", "gleich") == ""


def test_zeitanteile_trennen_laden_lesen_und_schreiben():
    e = {"stt_ms": 200, "llm_ms": 5000}
    a = {"laden_ms": 4000, "prompt_ms": 100, "antwort_ms": 800}
    assert [(t, ms) for t, ms, _f in zeitanteile(e, [a])] == [
        ("Erkennung", 200), ("KI lädt", 4000), ("KI liest", 100), ("KI schreibt", 800),
        ("Übriges", 100)]
    # Ein warmes Modell meldet rund 10 ms „Laden" — das ist keines.
    warm = zeitanteile({"stt_ms": 200, "llm_ms": 520},
                       [{"laden_ms": 10, "prompt_ms": 100, "antwort_ms": 400}])
    assert "KI lädt" not in [t for t, *_ in warm]
    # Vor 6.6.6 gab es keine Einzelwerte.
    assert [(t, ms) for t, ms, _f in zeitanteile({"stt_ms": 200, "llm_ms": 700}, [])] == [
        ("Erkennung", 200), ("KI", 700)]


# -- Tageszeile ------------------------------------------------------------------------------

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


def test_tageszeile_ohne_diktat_behauptet_keine_messung():
    assert [z for z, _t in werte(Kennzahlen())] == ["0", "0", "–", "–"]
    zahlen = werte(Kennzahlen(42, 1840, 700, 34, 800, 1400))
    assert zahlen[1][0] == "1.840" and zahlen[3] == (
        "0,8 s", "Wartezeit im Median · 9 von 10 unter 1,4 s")
    assert werte(Kennzahlen(1, 1, 1, 1, 100, 100))[0] == ("1", "Diktat heute")
