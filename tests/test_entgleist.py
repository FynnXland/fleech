"""Die KI liefert einen Beispielsatz statt des Diktats: zweiter Versuch ohne Beispiele (7.11.0)."""

from pathlib import Path

import pytest

from fleech import entgleist, gruende
from fleech.llm import modellprompt as mp
from fleech.prompts import load_prompt
from pipelinehelpers import AUDIO, FakeLLM, make_pipeline

PROMPT = load_prompt(Path(__file__).resolve().parent.parent / "prompts", "cleanup-gemma4")
ROH = ("also die Lampe im Flur flackert seit gestern und der Elektriker kommt "
       "vermutlich erst am Freitag vorbei")
SAUBER = ("Also die Lampe im Flur flackert seit gestern, und der Elektriker kommt "
          "vermutlich erst am Freitag vorbei.")
GELECKT = "Wir sollten das, wir müssen das Login erst fixen, bevor wir weitermachen."
ERFUNDEN = "Hier sind fünf Ideen: Wandern, Baden, Museum, Radtour und Kochkurs."


@pytest.mark.parametrize("antwort, grund", [
    (SAUBER, ""), (GELECKT, gruende.PROMPT_BEISPIEL), (f"{SAUBER} {GELECKT}", gruende.PROMPT_BEISPIEL),
    (ERFUNDEN, gruende.AUSGEFUEHRT)])
def test_grund(antwort, grund):
    assert entgleist.pruefe(ROH, antwort, PROMPT) == grund


def test_jedes_beispiel_faellt_auf_gesprochen_wie_bereinigt():
    for paar in mp.zerlege(PROMPT)[1]:
        for satz in paar:
            if len(satz.split()) >= 6:
                assert entgleist.pruefe(ROH, satz, PROMPT), satz


def test_wirklich_gesagtes_ist_kein_leck():
    assert entgleist.pruefe(GELECKT, GELECKT, PROMPT) == ""


@pytest.mark.parametrize("erste", [GELECKT, ERFUNDEN])
def test_zweiter_versuch_ohne_beispiele(erste):
    gefragt = []
    text, system, grund = entgleist.heile(ROH, erste, PROMPT,
                                          lambda s: gefragt.append(s) or SAUBER)
    assert (text, grund) == (SAUBER, "")
    assert gefragt == [system] and mp.AUF not in system and "[Roh]" not in system


@pytest.mark.parametrize("zweite", ["", GELECKT, ERFUNDEN])
def test_misslingt_auch_der_zweite_bleibt_der_grund(zweite):
    gefragt = []
    _t, system, grund = entgleist.heile(ROH, GELECKT, PROMPT,
                                        lambda s: gefragt.append(s) or zweite)
    assert grund == gruende.PROMPT_BEISPIEL and system == PROMPT and len(gefragt) == 1


def test_gute_antwort_und_prompt_ohne_beispielrunden_fragen_nicht_nach():
    def nie(_s):
        raise AssertionError("unnoetiger zweiter Aufruf")
    assert entgleist.heile(ROH, SAUBER, PROMPT, nie)[2] == ""
    assert entgleist.heile(ROH, ERFUNDEN, "Nur ein Auftrag.", nie)[2] == gruende.AUSGEFUEHRT


class _LeckendesLLM(FakeLLM):
    """Wie gemma4: mit Beispielrunden kommt ein Beispielsatz, ohne sie der Text."""

    def __init__(self, ohne):
        super().__init__(ohne)
        self.ohne, self.systeme = ohne, []

    def complete(self, system_prompt, user_text, *a, **kw):
        self.systeme.append(system_prompt)
        return GELECKT if mp.AUF in system_prompt else self.ohne


@pytest.mark.parametrize("ohne, status, grund", [
    (SAUBER, "ok", ""), (GELECKT, "fallback", gruende.PROMPT_BEISPIEL)])
def test_pipeline(ohne, status, grund):
    llm = _LeckendesLLM(ohne)
    p, injector = make_pipeline(ROH, llm)[:2]
    p.cleanup_prompt, p.cleanup_prompt_en = PROMPT, ""
    assert p.process(AUDIO, 16000) == status
    assert p.last_reason == grund and len(llm.systeme) == 2
    assert "Login" not in p.last_injected and "Elektriker" in p.last_injected
