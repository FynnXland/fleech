"""Gesprochene Befehle: was das Modell verwechselt, gleicht der Code ab (2026-12-29).

Die Antworten sind echte Muster von gemma4:e2b und gemma3:4b-text an erfundenen Texten."""

import json

import pytest

from fleech.document import KONTEXT_ZEICHEN
from fleech.sprachcheck import ueberwiegend_englisch
from pipelinehelpers import AUDIO, FakeLLM, make_pipeline

DOK = "Hallo Anna, wir treffen uns am Dienstag im Büro. Der Zug hatte Verspätung."
NEU = DOK.replace("Dienstag", "Mittwoch")


class Feld:
    def __init__(self, text):
        self.text = text

    def inject(self, text, **_):
        self.text += text
        return True

    def replace_tail(self, n, text):
        self.text = self.text[:len(self.text) - n] + text


def befehl(gesprochen, append="", scope="whole_document", replacement="", dok=DOK):
    antwort = json.dumps({"append_text": append, "replace_scope": scope,
                          "replacement": replacement}, ensure_ascii=False)
    p, _, _ = make_pipeline(gesprochen, command_llm=FakeLLM(reply=antwort))
    p.injector = Feld(dok)
    if dok:
        p.tracker.record_append(dok)
    p.process(AUDIO, 16000)
    return p.injector.text


def test_vorhandener_text_im_anhaengefeld_verdoppelt_nichts():
    assert befehl("Redax, ändere Dienstag in Mittwoch.", DOK, "whole_document", NEU) == NEU


@pytest.mark.parametrize("scope", ["last_sentence", "dictated", "last_paragraph"])
def test_ganzer_text_statt_letztem_satz_ersetzt_den_ganzen(scope):
    assert befehl("Redax, ändere Dienstag in Mittwoch.", "", scope, NEU) == NEU


def test_uebersetzung_des_ganzen_textes_unter_falschem_bereich():
    englisch = "Hello Anna, we are meeting on Tuesday at the office. The train was late."
    assert befehl("Redax, übersetze das ins Englische.", "", "last_sentence", englisch) == englisch


def test_ein_einzelner_satz_bleibt_ein_einzelner_satz():
    neu = "Der Zug war leider verspätet."
    assert befehl("Redax, mach den letzten Satz höflicher.", "", "last_sentence", neu) == \
        DOK.replace("Der Zug hatte Verspätung.", neu)


@pytest.mark.parametrize("satz", ["Redax, lösch den letzten Satz.",
                                  "Redax lösche bitte den letzten Satz"])
def test_letzten_satz_loeschen_braucht_die_antwort_nicht(satz):
    rest = "Hallo Anna, wir treffen uns am Dienstag im Büro."
    assert befehl(satz, DOK, "last_sentence", rest).strip() == rest


def test_neue_fassung_im_falschen_feld_geht_nicht_verloren():
    assert befehl("Redax, ändere Dienstag in Mittwoch.", NEU, "whole_document", "") == NEU


def test_nur_das_neue_umgeschrieben_laesst_das_alte_stehen():
    text = befehl("Lösch die alte Datei vom Server. Redax, mach das höflicher.",
                  "", "whole_document", "Bitte lösch die alte Datei vom Server.")
    assert text == DOK + " Bitte lösch die alte Datei vom Server."


def test_antwort_mit_altem_und_neuem_text_verdoppelt_das_alte_nicht():
    text = befehl("Und die Präsentation machen wir danach. Redax, mach das höflicher.", "",
                  "dictated", DOK + " Die Präsentation machen wir bitte danach.")
    assert text == DOK + " Die Präsentation machen wir bitte danach."


def test_uebersetzt_wird_nur_das_neue():
    text = befehl("Wir sehen uns dann morgen früh. Redax, übersetze das ins Englische.",
                  "", "whole_document", "See you tomorrow morning then.")
    assert text == DOK + " See you tomorrow morning then."


def test_fehlt_das_neue_in_der_antwort_kommt_es_trotzdem_an():
    text = befehl("Milch, Brot und Eier kaufen. Redax, mach eine Liste daraus.",
                  "Milch, Brot und Eier kaufen.", "whole_document", DOK)
    assert text.startswith(DOK) and text.count("Hallo Anna") == 1


def test_langer_text_verliert_seinen_anfang_nicht():
    lang = " ".join(f"Satz {i} steht hier." for i in range(400))
    gesehen = lang[-KONTEXT_ZEICHEN:]
    neu = befehl("Redax, ersetze steht durch liegt.", "", "whole_document",
                 gesehen.replace("steht", "liegt"), dok=lang)
    assert neu.startswith("Satz 0 steht hier.") and neu.endswith("Satz 399 liegt hier.")


@pytest.mark.parametrize("text, erwartet", [
    ("Can you please check whether the build is green and then merge it", True),
    ("so um I talked to the client yesterday and they want it by Friday", True),
    ("The meeting is moved to Thursday, no wait, Friday at three.", True),
    ("Schreib dem Team: The deployment is done, please test the login page.", False),
    ("Der Build is broken and we need to fix it, sag das dem Team bitte.", False),
    ("So was ist das denn für ein Service, das will ich nicht.", False),
    ("Machine Learning und Deep Learning sind the way to go", False),
    ("The End", False), ("", False)])
def test_englisches_diktat_bei_deutscher_einstellung(text, erwartet):
    assert ueberwiegend_englisch(text) is erwartet
