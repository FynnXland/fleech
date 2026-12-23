"""Der Verlauf nennt das Modell und spielt die Tonaufnahme ab (6.6.8)."""

import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from fleech.history import DictationRecord, HistoryStore
from fleech.llm.mitschnitt import KiAufruf
from fleech.ui import tonwiedergabe
from fleech.ui.pages.anzeigetext import dauer, modelle
from fleech.ui.pages.verlaufbestand import bestand_zeile

RATE = 16000
TON = np.zeros(RATE, np.float32)


def _ki(modell, fehler=""):
    return KiAufruf(anbieter="ollama", modell=modell, system="S", eingabe="e",
                    antwort="" if fehler else "a", fehler=fehler, ms=5)


def _diktat(store, ki=(), stt="", ton=False):
    nr = store.add(DictationRecord(ts=time.time(), raw="roh", cleaned="Sauber.",
                                   audio_seconds=66.0, stt_modell=stt, ki=list(ki)))
    if ton:
        assert store.ton.speichere(nr, TON, RATE)
    return nr


@pytest.fixture
def strom(monkeypatch):
    """Ausgabestrom ohne Lautsprecher."""
    class Strom:
        def __init__(self): self.active, self.closed = True, False
        def close(self): self.active, self.closed = False, True

    alle = []

    def oeffne(audio, rate):
        alle.append(Strom())
        tonwiedergabe._strom = alle[-1]
        return alle[-1]

    monkeypatch.setattr(tonwiedergabe, "_oeffne", oeffne)
    yield alle
    tonwiedergabe.stoppe()


# -- Daten ---------------------------------------------------------------------------------

def test_zeile_nennt_das_modell_dessen_antwort_zaehlte(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    ohne = _diktat(store)
    eins = _diktat(store, [_ki("gemma4:e2b")], stt="large-v3-turbo")
    ausweiche = _diktat(store, [_ki("gemma4:e2b", "Zeit"), _ki("claude-haiku")])
    for zeilen in (store.recent(), store.search("roh")):
        z = {e["id"]: e for e in zeilen}
        assert z[ohne]["ki_modell"] == "" and z[ohne]["stt_modell"] == ""
        assert (z[eins]["ki_modell"], z[eins]["stt_modell"]) == ("gemma4:e2b", "large-v3-turbo")
        assert z[ausweiche]["ki_modell"] == "claude-haiku"


def test_alte_datenbank_bekommt_die_spalte(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    nr = _diktat(store, [_ki("gemma3:4b-text")])
    with store._connect() as con:
        con.execute("ALTER TABLE dictations DROP COLUMN stt_modell")
    zeile = HistoryStore(tmp_path / "h.db").recent()[0]
    assert zeile["id"] == nr and zeile["stt_modell"] == ""
    assert zeile["ki_modell"] == "gemma3:4b-text"          # rueckwirkend bekannt


def test_ton_je_zeile_und_none_ohne_jede_aufnahme(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    a = _diktat(store)
    assert store.recent()[0]["ton"] is None
    b = _diktat(store, ton=True)
    assert {e["id"]: e["ton"] for e in store.recent()} == {a: False, b: True}


def test_texte():
    assert [dauer(s) for s in (0, 7.4, 540, 3725)] == ["0:00", "0:07", "9:00", "1:02:05"]
    assert modelle({"ki_modell": "gemma4:e2b", "stt_modell": "firma/large-de"}) == \
        "KI gemma4:e2b · Erkennung large-de"
    assert modelle({}) == ""
    zeile = bestand_zeile({"diktate": 3, "aufnahmen": 2, "ton_bytes": 2048}, 90)
    assert "2 Aufnahmen (2 KB)" in zeile
    assert "Aufnahme" not in bestand_zeile({"diktate": 3}, 90)


# -- Wiedergabe ------------------------------------------------------------------------------

def test_an_aus_und_wechsel(qapp, strom):
    w = tonwiedergabe.TonWiedergabe(lambda nr: (TON, RATE))
    gemeldet = []
    w.geaendert.connect(gemeldet.append)
    w.umschalten(3)
    w.umschalten(4)
    assert strom[0].closed and w.nummer == 4
    w.umschalten(4)
    assert strom[1].closed and gemeldet == [3, 0, 4, 0]


def test_zu_ende_gespielt_raeumt_auf(qapp, strom):
    w = tonwiedergabe.TonWiedergabe(lambda nr: (TON, RATE))
    w.umschalten(3)
    strom[0].active = False
    w._pruefe()
    assert w.nummer == 0 and strom[0].closed and not w._takt.isActive()


def test_diktat_stoppt_die_wiedergabe_aus_einem_fremden_thread(qapp, strom):
    w = tonwiedergabe.TonWiedergabe(lambda nr: (TON, RATE))
    w.umschalten(3)
    t = threading.Thread(target=tonwiedergabe.stoppe)
    t.start(); t.join()
    assert strom[0].closed
    w._pruefe()
    assert w.nummer == 0


def test_aufnahmestart_haelt_an_bevor_das_mikrofon_aufgeht():
    import inspect

    from fleech.ui.desktop import DesktopApp

    quelle = inspect.getsource(DesktopApp._on_record_start)
    assert quelle.index("tonwiedergabe.stoppe()") < quelle.index("self.recorder.start()")


@pytest.mark.parametrize("lies", [lambda nr: None, lambda nr: 1 / 0])
def test_fehlende_oder_kaputte_aufnahme_wird_gemeldet(qapp, strom, lies):
    w = tonwiedergabe.TonWiedergabe(lies)
    fehler = []
    w.fehlgeschlagen.connect(lambda: fehler.append(1))
    w.umschalten(3)
    assert fehler == [1] and w.nummer == 0


# -- Seite -----------------------------------------------------------------------------------

@pytest.fixture
def seite(qapp, tmp_path, strom):
    from fleech.ui.pages.home import HomePage
    from fleech.usersettings import UserSettings

    store = HistoryStore(tmp_path / "h.db")
    ohne = _diktat(store, [_ki("gemma3:4b-text")])
    mit = _diktat(store, [_ki("gemma4:e2b")], stt="large-v3-turbo", ton=True)
    s = HomePage(UserSettings(), store)
    s.refresh()
    return s, ohne, mit


def _zeilen(s):
    from fleech.ui.pages.verlaufzeile import zeilen_in

    return {z.entry_id: z for z in zeilen_in(s._timeline_holder)}


def test_zeile_zeigt_modell_und_abspielknopf(seite):
    s, ohne, mit = seite
    z = _zeilen(s)
    assert z[mit]._modell._full == "gemma4:e2b" and "large-v3-turbo" in z[mit].toolTip()
    assert not z[mit]._ton_btn.isHidden() and z[ohne]._ton_btn.isHidden()
    z[mit]._ton_btn.click()
    assert s.wiedergabe.nummer == mit and z[mit]._ton_btn.toolTip() == "Wiedergabe anhalten"
    s.refresh()                                   # neues Diktat waehrend der Wiedergabe
    assert _zeilen(s)[mit]._ton_btn.toolTip() == "Wiedergabe anhalten"


def test_schmale_zeile_gibt_den_platz_dem_text(qapp):
    from fleech.ui.pages.verlaufzeile import HistoryEntryRow

    z = HistoryEntryRow({"id": 1, "ts": time.time(), "cleaned": "Text", "ton": True,
                         "ki_modell": "gemma4:e2b"}, lambda nr: None)
    z.resize(360, 36); z.grab()
    assert z._modell.isHidden()
    z.resize(700, 36); z.grab()
    assert not z._modell.isHidden()


def test_loeschen_und_verlassen_halten_an(seite, strom):
    s, _ohne, mit = seite
    s.wiedergabe.umschalten(mit)
    s._delete_entry(mit)
    assert strom[-1].closed and s.wiedergabe.nummer == 0
    s._loeschen_zurueck()
    s.wiedergabe.umschalten(mit)
    s.hide(); s.hideEvent(__import__("PySide6.QtGui", fromlist=["QHideEvent"]).QHideEvent())
    assert strom[-1].closed


def test_menue_und_dialog_bieten_die_aufnahme_an(seite, monkeypatch):
    from fleech.ui.dialogs import TranscriptDetailDialog

    s, ohne, mit = seite
    e = {x["id"]: x for x in s.store.recent()}
    texte = lambda x: [a.text() for a in s._baue_eintrag_menue(x).actions()]
    assert "Aufnahme anhören" in texte(e[mit]) and "Aufnahme anhören" not in texte(e[ohne])
    monkeypatch.setattr(TranscriptDetailDialog, "show", lambda self: None)
    s._open_entry(e[mit])
    knopf = s._detail_dialog._ton_btn
    assert knopf.text() == "Aufnahme anhören (1:06)"
    knopf.click()
    assert s.wiedergabe.nummer == mit and knopf.text() == "Wiedergabe anhalten"
    s._open_entry(e[ohne])
    assert s._detail_dialog._ton_btn is None


def test_nach_dem_speichern_wird_der_verlauf_neu_gezeichnet(tmp_path):
    from fleech.ui.desktopapp.datenschutz import DatenschutzMixin

    gemeldet = []
    app = SimpleNamespace(
        store=HistoryStore(tmp_path / "h.db"),
        bus=SimpleNamespace(history_changed=SimpleNamespace(emit=lambda: gemeldet.append(1))))
    DatenschutzMixin._speichere_ton(app, 1, TON, RATE)
    assert gemeldet == [1] and app.store.ton.nummern() == {1}
