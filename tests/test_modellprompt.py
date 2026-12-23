"""Eigener Cleanup-Prompt je Modell und Beispiele als Gespraechsrunden (6.6.7).

Modelltest 2026-12-23: gemma4:e2b brauchte einen eigenen Prompt, um wortgetreu zu
bleiben; gemma3 wurde mit demselben schlechter. Dazu der Neuversuch, wenn Ollama den
Modellprozess beim Laden verliert.
"""

import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from fleech.bloecke import beispielsaetze
from fleech.config import LLMEndpointConfig
from fleech.llm import modellprompt as mp
from fleech.llm.client import ChatClient
from fleech.prompts import load_prompt
from fleech.textutils import TRANSCRIPT_OPEN, wrap_transcript
from pipelinehelpers import AUDIO, CLEAN_NONTRIVIAL, RAW_NONTRIVIAL, FakeLLM, make_pipeline

WERK = Path(__file__).resolve().parent.parent / "prompts"
BLOCK = f"Auftrag.\n\n{mp.AUF}\n[Roh]: ähm eins\n[Sauber]: Eins.\n\n[Roh]: zwei\n[Sauber]: Zwei.\n{mp.ZU}\n"


def _llm(modell):
    return SimpleNamespace(cfg=SimpleNamespace(model=modell))


def test_ohne_beispielblock_bleibt_es_bei_zwei_nachrichten():
    assert mp.nachrichten("SYS", "hallo") == [
        {"role": "system", "content": "SYS"}, {"role": "user", "content": "hallo"}]


def test_beispiele_werden_runden_im_rahmen_des_diktats():
    n = mp.nachrichten(BLOCK + "\nZusatz.", "U")
    assert [x["role"] for x in n] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert n[0]["content"] == "Auftrag.\n\nZusatz."          # Angehaengtes geht nicht verloren
    assert n[1]["content"] == wrap_transcript("ähm eins") and n[2]["content"] == "Eins."
    assert n[-1]["content"] == "U"


def test_mitgelieferte_fassung_ist_vollstaendig_lesbar():
    for datei in mp.FASSUNGEN.values():
        text = load_prompt(WERK, datei)
        system, paare = mp.zerlege(text)
        assert len(paare) == text.count("[Roh]:") >= 8       # keines faellt still durch
        assert mp.AUF not in system and TRANSCRIPT_OPEN in system
        assert len(beispielsaetze(text)) >= 8                # der Leck-Check sieht sie


def test_nur_das_gemessene_modell_bekommt_seine_fassung():
    prompts = {"gemma4:e2b": "G4"}
    assert mp.fuer(_llm("gemma4:e2b"), prompts, "ALLG") == "G4"
    assert mp.fuer(_llm("gemma4:e2b-it-q4_K_M"), prompts, "ALLG") == "G4"
    assert mp.fuer(_llm("gemma3:4b-text"), prompts, "ALLG") == "ALLG"
    assert mp.fuer(None, prompts, "ALLG") == "ALLG"


@pytest.mark.parametrize("sprache, zusatz, erwartet", [
    ("de", False, "G4"), ("de", True, "ALLG"), ("en", False, "EN")])
def test_sprache_und_stil_gehen_vor(sprache, zusatz, erwartet):
    p = SimpleNamespace(sprache=sprache, cleanup_prompt="ALLG", cleanup_prompt_en="EN",
                        modell_prompts={"gemma4:e2b": "G4"})
    assert mp.waehle(p, _llm("gemma4:e2b"), zusatz) == erwartet


def test_fehlende_datei_im_eigenen_ordner_ist_kein_fehler():
    def lies(name):
        raise FileNotFoundError(name)
    assert mp.lade(lies) == {}


def test_eigener_prompt_des_nutzers_gilt_auch_fuer_gemma4(monkeypatch, tmp_path):
    from fleech import prompts
    from fleech.config import load_config
    from fleech.pipeline_factory import build_pipeline
    from fleech.usersettings import UserSettings

    monkeypatch.setattr(prompts, "USER_PROMPTS_DIR", tmp_path)
    injector = SimpleNamespace(inject=lambda *a, **k: True)
    assert build_pipeline(load_config(), UserSettings(), injector).modell_prompts
    (tmp_path / "cleanup.md").write_text("Mein Prompt.", encoding="utf-8")
    assert build_pipeline(load_config(), UserSettings(), injector).modell_prompts == {}


def test_pipeline_schickt_dem_modell_seinen_prompt():
    class G4(FakeLLM):
        cfg = SimpleNamespace(provider="ollama", model="gemma4:e2b")

    p, llm, _ = make_pipeline(RAW_NONTRIVIAL, G4(reply=CLEAN_NONTRIVIAL))
    p.modell_prompts = {"gemma4:e2b": "G4-PROMPT"}
    p.process(AUDIO, 16000)
    assert llm.calls[0][0].startswith("G4-PROMPT")


# -- Neuversuch beim Laden ---------------------------------------------------------------

def _ollama(monkeypatch, *antworten):
    folge, rufe = list(antworten), []

    class R:
        def __init__(self, d): self.d = d
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.d).encode()

    def urlopen(req, timeout=None):
        rufe.append(json.loads(req.data))
        a = folge.pop(0)
        if isinstance(a, tuple):
            raise urllib.error.HTTPError(req.full_url, a[0], "Fehler", {},
                                         io.BytesIO(json.dumps({"error": a[1]}).encode()))
        return R(a)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", lambda s: None)
    return rufe


GUT = {"message": {"content": "Gut."}, "done_reason": "stop"}
TOT = (500, "llama-server process has terminated: exit status 0xc0000409")


def test_ladefehler_wird_einmal_wiederholt(monkeypatch):
    rufe = _ollama(monkeypatch, TOT, GUT)
    assert ChatClient(LLMEndpointConfig()).complete("S", "u") == "Gut."
    assert len(rufe) == 2


def test_zweimal_gescheitert_meldet_den_grund(monkeypatch):
    rufe = _ollama(monkeypatch, TOT, TOT)
    with pytest.raises(urllib.error.HTTPError) as e:
        ChatClient(LLMEndpointConfig()).complete("S", "u")
    assert len(rufe) == 2 and "terminated" in e.value.msg


def test_andere_500er_werden_nicht_wiederholt(monkeypatch):
    rufe = _ollama(monkeypatch, (500, "CUDA out of memory"))
    with pytest.raises(urllib.error.HTTPError) as e:
        ChatClient(LLMEndpointConfig()).complete("S", "u")
    assert len(rufe) == 1 and e.value.msg.count("out of memory") == 1
