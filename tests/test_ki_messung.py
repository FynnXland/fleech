"""Wohin die Zeit eines KI-Aufrufs geht (`llm/messung.py`, 6.6.6).

Anlass (Analyse 2026-12-22): Dieselbe Bereinigung dauerte mal 2 s, mal 10,6 s, und
im Fleech-Protokoll stand nur die Summe. Ollama liefert die Aufteilung mit jeder
Antwort; Fleech legt sie je Aufruf im Verlauf ab und schreibt sie ins Protokoll.
Dazu: das Vorladen sagt, ob es wirklich geladen hat, und das Aufwaermen danach
schickt denselben Rumpf wie ein Diktat.
"""

import json
import logging
import time

from fleech import kiverlauf
from fleech.config import LLMEndpointConfig
from fleech.history import DictationRecord, HistoryStore
from fleech.llm import messung
from fleech.llm.client import ChatClient, ollama_preload
from fleech.llm.frist import KiFrist
from fleech.llm.mitschnitt import KiAufruf

_OLLAMA = {
    "message": {"content": "Sauber."}, "done_reason": "stop",
    "load_duration": 2_710_000_000, "prompt_eval_count": 1508,
    "prompt_eval_duration": 310_000_000, "eval_count": 120,
    "eval_duration": 950_000_000,
}


class _Antwort:
    def __init__(self, daten):
        self._roh = json.dumps(daten).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._roh


def _fake_ollama(monkeypatch, daten, ps=None, aufzeichnung=None):
    def urlopen(anfrage, timeout=None):
        url = anfrage if isinstance(anfrage, str) else anfrage.full_url
        if url.endswith("/api/ps"):
            return _Antwort(ps if ps is not None else {"models": []})
        if aufzeichnung is not None:
            aufzeichnung.append((url, json.loads(anfrage.data.decode())))
        return _Antwort(daten)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)


# -- Messung lesen ---------------------------------------------------------------------

def test_ollama_zeiten_werden_millisekunden():
    m = messung.aus_ollama(_OLLAMA)
    assert m.werte() == (2710, 1508, 310, 120, 950)
    assert "lädt 2.71 s" in m.text() and "(4865/s)" in m.text() and "(126/s)" in m.text()


def test_fehlende_oder_kaputte_felder_sind_null():
    assert messung.aus_ollama({"eval_count": "x"}).werte() == (0, 0, 0, 0, 0)
    assert "liest 0 Tok" in messung.Messung().text()
    assert "lädt" not in messung.Messung(laden_ms=12).text()   # warmes Modell


def test_cloud_liefert_nur_token():
    assert messung.aus_openai({"usage": {"prompt_tokens": 9, "completion_tokens": 4}}
                              ).werte() == (0, 9, 0, 4, 0)
    assert messung.aus_anthropic({"usage": {"input_tokens": 9, "output_tokens": 4}}
                                 ).werte() == (0, 9, 0, 4, 0)


def test_chat_merkt_sich_die_messung_und_schreibt_nur_zahlen_ins_log(monkeypatch, caplog):
    _fake_ollama(monkeypatch, _OLLAMA)
    client = ChatClient(LLMEndpointConfig(num_ctx=8192))
    with caplog.at_level(logging.INFO, logger="fleech.llm.client"):
        client.complete("GEHEIMER PROMPT", "geheimes Diktat")
    assert client.last_messung.werte() == (2710, 1508, 310, 120, 950)
    assert "1508 Tok" in caplog.text
    assert "geheim" not in caplog.text.lower() and "Sauber" not in caplog.text


def test_die_kette_landet_im_verlauf_und_ueberlebt_rueckgaengig(monkeypatch, tmp_path):
    _fake_ollama(monkeypatch, _OLLAMA)
    frist = KiFrist()
    frist.neues_diktat()
    frist.frage(ChatClient(LLMEndpointConfig(num_ctx=8192)), "SYS", "roh")
    [aufruf] = frist.mitschnitt.aufrufe
    assert (aufruf.laden_ms, aufruf.antwort_tok) == (2710, 120)

    store = HistoryStore(tmp_path / "h.db")
    store.add(DictationRecord(ts=time.time(), raw="roh", cleaned="Sauber.",
                              audio_seconds=1.0, ki=[aufruf]))
    eid = store.recent(1)[0]["id"]
    [gelesen] = store.ki_aufrufe(eid)
    assert gelesen["prompt_tok"] == 1508 and gelesen["antwort_ms"] == 950

    sicherung = store.entnehme(eid)
    assert store.ki_aufrufe(eid) == []
    assert store.lege_zurueck(sicherung)
    [zurueck] = store.ki_aufrufe(eid)
    assert {f: zurueck[f] for f in messung.FELDER} == {f: gelesen[f] for f in messung.FELDER}


def test_fehlgeschlagener_aufruf_traegt_keine_messung(monkeypatch):
    frist = KiFrist()
    frist.neues_diktat()

    class Kaputt:
        last_messung = messung.aus_ollama(_OLLAMA)    # vom vorigen Aufruf

        def complete(self, s, u):
            raise RuntimeError("HTTP 500")

    try:
        frist.frage(Kaputt(), "S", "u")
    except RuntimeError:
        pass
    [a] = frist.mitschnitt.aufrufe
    assert a.laden_ms == 0 and a.antwort_tok == 0


# -- Bestands-Datenbanken --------------------------------------------------------------

def test_alte_tabelle_bekommt_die_messspalten(tmp_path):
    pfad = tmp_path / "h.db"
    HistoryStore(pfad)
    with HistoryStore(pfad)._connect() as con:
        con.execute("DROP TABLE ki_aufrufe")
        con.executescript("""CREATE TABLE ki_aufrufe (
            id INTEGER PRIMARY KEY AUTOINCREMENT, diktat INTEGER NOT NULL,
            nr INTEGER NOT NULL, anbieter TEXT NOT NULL DEFAULT '',
            modell TEXT NOT NULL DEFAULT '', prompt TEXT NOT NULL DEFAULT '',
            eingabe TEXT NOT NULL, antwort TEXT NOT NULL DEFAULT '',
            fehler TEXT NOT NULL DEFAULT '', ms INTEGER NOT NULL DEFAULT 0,
            abgeschnitten INTEGER NOT NULL DEFAULT 0)""")
        con.execute("INSERT INTO ki_aufrufe (diktat, nr, eingabe) VALUES (1, 1, 'x')")
    store = HistoryStore(pfad)
    with store._connect() as con:
        spalten = {z[1] for z in con.execute("PRAGMA table_info(ki_aufrufe)")}
        alt = con.execute("SELECT laden_ms, antwort_tok FROM ki_aufrufe").fetchone()
    assert set(messung.FELDER) <= spalten
    assert tuple(alt) == (0, 0)


def test_sicherung_von_vor_666_laesst_sich_zuruecklegen(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    with store._connect() as con:
        kiverlauf.stelle_her(con, 7, [(1, "ollama", "m", "", "", "ein", "aus", "", 5, 0)])
        [a] = kiverlauf.fuer_diktat(con, 7)
    assert a["antwort"] == "aus" and a["laden_ms"] == 0


def test_beide_listen_der_messfelder_stimmen_ueberein():
    """`kiverlauf` kennt das llm-Paket nicht — dieser Test haelt beide zusammen."""
    assert kiverlauf.MESSFELDER == messung.FELDER
    assert all(hasattr(KiAufruf("a", "m", "s", "e"), f) for f in messung.FELDER)


# -- Vorladen und Aufwaermen -----------------------------------------------------------

def test_vorladen_sagt_ob_es_wirklich_geladen_hat(monkeypatch, caplog):
    cfg = LLMEndpointConfig(num_ctx=8192)
    _fake_ollama(monkeypatch, {"done_reason": "load"},
                 ps={"models": [{"name": cfg.model}]})
    with caplog.at_level(logging.INFO, logger="fleech.llm.client"):
        assert ollama_preload(cfg) == "warm"
    assert caplog.text == ""                     # der Minutentakt bleibt still
    _fake_ollama(monkeypatch, {"done_reason": "load"}, ps={"models": []})
    with caplog.at_level(logging.INFO, logger="fleech.llm.client"):
        assert ollama_preload(cfg) == "geladen"
    assert "geladen in" in caplog.text


def test_aufwaermen_schickt_den_rumpf_eines_diktats(monkeypatch):
    calls = []
    _fake_ollama(monkeypatch, _OLLAMA, aufzeichnung=calls)
    cfg = LLMEndpointConfig(num_ctx=8192, reasoning_effort="")
    m = messung.aufwaermen(cfg, "CLEANUP-PROMPT")
    [(url, body)] = calls
    assert url.endswith("/api/chat")
    assert body["options"]["num_ctx"] == 8192 and body["options"]["num_predict"] == 1
    assert body["think"] is False and body["keep_alive"]
    assert body["messages"][0] == {"role": "system", "content": "CLEANUP-PROMPT"}
    assert m.prompt_tok == 1508


def test_aufwaermen_nur_lokal_und_mit_prompt(monkeypatch):
    calls = []
    _fake_ollama(monkeypatch, _OLLAMA, aufzeichnung=calls)
    assert messung.aufwaermen(LLMEndpointConfig(), "") is None
    entfernt = LLMEndpointConfig(provider="openai", base_url="https://api.openai.com/v1")
    assert messung.aufwaermen(entfernt, "P") is None
    assert calls == []


def test_aufwaermen_nur_nach_echtem_laden(monkeypatch):
    """Im Minutentakt (Modell schon warm) darf die Grafikkarte nicht rechnen."""
    from fleech.ui.desktopapp import modelle

    quelle = __import__("inspect").getsource(modelle.ModelleMixin._keep_llm_warm)
    assert '== "geladen"' in quelle and "_waerme_auf" in quelle
