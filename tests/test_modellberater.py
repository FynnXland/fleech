"""Modellberater (6.2.0): Gibt es fuer die gewaehlte KI ein neueres Modell?

Kein Test spricht ein echtes Netz an: `urlopen` und die Registry-Abfrage werden
ersetzt, der Schluesselbund ist ein Dict (conftest.schluesselbund).
"""

import datetime
import io
import json
import urllib.error

import pytest

from fleech.llm.schlank import bevorzugt

from fleech.llm import modellberater as berater


class _Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# -- Versionen lesen ---------------------------------------------------------------------


@pytest.mark.parametrize("name,familie,version", [
    ("claude-haiku-4-5-20251001", {"claude", "haiku"}, (4, 5)),
    ("claude-3-5-haiku-20241022", {"claude", "haiku"}, (3, 5)),
    ("gpt-4o-mini-2024-07-18", {"gpt", "mini"}, (4,)),
    ("gpt-4.1-mini", {"gpt", "mini"}, (4, 1)),
    ("gemini-2.5-flash-lite", {"gemini", "flash", "lite"}, (2, 5)),
    ("llama-3.3-70b-versatile", {"llama", "70b", "versatile"}, (3, 3)),
    ("gemini-3.0-flash", {"gemini", "flash"}, (3,)),
])
def test_zerlege(name, familie, version):
    f, v, vorschau = berater.zerlege(name)
    assert (set(f), v, vorschau) == (familie, version, False)


def test_neuester_verwandter_bleibt_in_der_klasse():
    """Neuer heisst: gleiche Familie und Preisstufe. „nano" ist nicht „mini", und
    ein Vorschau-Modell verschwindet oft wieder."""
    namen = ["gpt-4o-mini", "gpt-4o-mini-2024-07-18", "gpt-5-mini",
             "gpt-5-mini-2025-08-07", "gpt-5-nano", "gpt-6-mini-preview", "o4-mini"]
    assert berater.neuester_verwandter("gpt-4o-mini", namen) == "gpt-5-mini"
    assert berater.neuester_verwandter("gpt-5-mini", namen) == ""
    assert berater.neuester_verwandter("mistral-small-latest", ["mistral-small-2603"]) == ""
    assert berater.neuester_verwandter(
        "claude-haiku-4-5", ["claude-haiku-4-5-20251001", "claude-sonnet-5",
                             "claude-haiku-5-20260801"]) == "claude-haiku-5-20260801"


def test_ollama_generationen():
    assert berater.ollama_generation_groesser("gemma4:e4b", "gemma3:4b")
    assert not berater.ollama_generation_groesser("gemma3:12b", "gemma3:4b")
    assert not berater.ollama_generation_groesser("qwen4:4b", "gemma3:4b")


# -- Katalog -------------------------------------------------------------------------------


def test_mitgelieferter_katalog_hat_eine_gemessene_empfehlung():
    daten = berater.mitgelieferter_katalog()
    modelle = berater.ollama_modelle(daten)
    empfohlen = [m for m in modelle if m.empfohlen]
    assert len(empfohlen) == 1 and empfohlen[0].gemessen
    assert berater.empfohlenes_modell("ollama", daten) == bevorzugt(empfohlen[0].modell)
    assert berater.empfohlenes_modell("ollama", daten) == "gemma4:e2b"
    assert berater.empfohlenes_modell("anthropic", daten)


@pytest.mark.parametrize("version, erwartet", [("7.9.0", "gemma3:4b-text"),
                                               ("7.10.0", "gemma4:e2b"), ("8.0.0", "gemma4:e2b")])
def test_neue_empfehlung_gilt_erst_ab_ihrer_version(monkeypatch, version, erwartet):
    """Den Katalog lesen auch alte Fassungen; dort verdoppeln Befehle mit gemma4 den Text."""
    monkeypatch.setattr(berater, "APP_VERSION", version)
    daten = berater.mitgelieferter_katalog()
    assert berater.empfohlenes_modell("ollama", daten) == erwartet
    # So lasen es Fassungen bis 7.9.0, die `empfohlen_ab` nicht kennen.
    assert [m["modell"] for m in daten["ollama"] if m.get("empfohlen")] == ["gemma3:4b"]


def test_alter_zwischenspeicher_ueberstimmt_das_update_nicht(tmp_path):
    alt = {"stand": "2026-12-23", "ollama": [{"modell": "gemma3:4b", "empfohlen": True}]}
    (tmp_path / berater._CACHE_NAME).write_text(json.dumps(alt), encoding="utf-8")
    assert berater.empfohlenes_modell("ollama", berater.katalog(tmp_path)) == "gemma4:e2b"


def test_katalog_netz_zwischenspeicher_rueckfall(tmp_path, monkeypatch):
    neu = {"stand": "2099-01-01", "ollama": [{"modell": "x:1b", "empfohlen": True}]}
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda url, timeout=None: _Antwort(json.dumps(neu).encode()))
    assert berater.katalog(tmp_path, netz=True)["stand"] == "2099-01-01"

    def kein_netz(url, timeout=None):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", kein_netz)
    # Ohne Netz: der zuletzt geladene Stand, nicht die alte mitgelieferte Kopie.
    assert berater.katalog(tmp_path, netz=True)["stand"] == "2099-01-01"
    assert berater.katalog(tmp_path / "leer", netz=True) == berater.mitgelieferter_katalog()


def test_kaputter_katalog_vom_netz_wird_nicht_uebernommen(tmp_path, monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda url, timeout=None: _Antwort(b'{"ollama": "kaputt"}'))
    assert berater.katalog(tmp_path, netz=True) == berater.mitgelieferter_katalog()
    assert not (tmp_path / "modelle-katalog.json").exists()


# -- Pruefung -------------------------------------------------------------------------------


def test_ollama_katalog_empfehlung_schlaegt_registry(monkeypatch):
    daten = {"ollama": [{"modell": "gemma3:4b"},
                        {"modell": "qwen4:4b", "empfohlen": True, "groesse_gb": 2.9,
                         "ersetzt": ["gemma3:4b"]}]}
    monkeypatch.setattr(berater, "ollama_nachfolger", lambda *a, **k: pytest.fail("Netz"))
    befund = berater.pruefe("ollama", "gemma3:4b", daten=daten)
    assert befund.neuer == "qwen4:4b" and befund.gemessen
    assert "2,9 GB" in befund.grund


def test_ollama_gemessene_generation_nennt_den_messbefund(monkeypatch):
    """Steht die neue Generation gemessen im Katalog, nennt der Hinweis das
    konkrete Tag und das Messergebnis — nicht „noch nicht gemessen"."""
    daten = {"ollama": [{"modell": "gemma3:4b", "empfohlen": True, "groesse_gb": 3.3},
                        {"modell": "gemma4:e2b", "groesse_gb": 3.0, "gemessen": True,
                         "notiz": "An 40 echten Diktaten gemessen."}]}
    monkeypatch.setattr(berater, "registry_groesse_gb",
                        lambda name, timeout=6.0: 3.0 if name == "gemma4:latest" else None)
    befund = berater.pruefe("ollama", "gemma3:4b-text", daten=daten)
    assert befund.neuer == "gemma4:e2b" and befund.gemessen
    assert "gemessen" in befund.grund


def test_auch_gemessen_kein_vielfaches_der_schlanken_fassung(monkeypatch):
    """gemma4:e4b (6,6 GB) ist gemessen, aber mehr als das 2,5-Fache der schlanken
    Fassung (2,5 GB) — wer Speicher sparen will, bekommt es nicht vorgeschlagen."""
    monkeypatch.setattr(berater, "registry_groesse_gb",
                        lambda name, timeout=6.0: 6.6 if name == "gemma4:latest" else None)
    daten = berater.mitgelieferter_katalog()
    # Die kleine Schwester (4,6 GB) passt und kommt zuerst — ohne sie bleibt nichts.
    assert berater.pruefe("ollama", "gemma3:4b-text", daten=daten).neuer == "gemma4:e2b"
    daten["ollama"] = [m for m in daten["ollama"] if m["modell"] != "gemma4:e2b"]
    assert berater.pruefe("ollama", "gemma3:4b-text", daten=daten) is None


def test_ollama_neue_generation_aus_der_registry(monkeypatch):
    daten = {"ollama": [{"modell": "gemma3:4b", "empfohlen": True, "groesse_gb": 3.3}]}
    monkeypatch.setattr(berater, "registry_groesse_gb",
                        lambda name, timeout=6.0: 3.0 if name == "gemma4:latest" else None)
    befund = berater.pruefe("ollama", "gemma3:4b-text", daten=daten)
    assert befund.neuer == "gemma4"
    assert not befund.gemessen
    assert "3,0 GB statt 2,5 GB" in befund.grund   # Groesse der schlanken Fassung
    # Mehr als das 2,5-Fache der schlanken Fassung ist eine andere Rechnerklasse.
    monkeypatch.setattr(berater, "registry_groesse_gb",
                        lambda name, timeout=6.0: 6.6 if name == "gemma4:latest" else None)
    assert berater.pruefe("ollama", "gemma3:4b-text", daten=daten) is None


def test_ollama_riesige_nachfolger_werden_nicht_vorgeschlagen(monkeypatch):
    """Live gefunden: llama3.2:3b (2 GB) → llama4 hat 67 GB. Das ist keine
    Alternative, sondern ein anderer Rechner."""
    groessen = {"llama3.2:3b": 2.0, "llama4:latest": 67.4}
    monkeypatch.setattr(berater, "registry_groesse_gb",
                        lambda name, timeout=6.0: groessen.get(name))
    assert berater.pruefe("ollama", "llama3.2:3b", daten={"ollama": []}) is None


def test_ollama_nichts_neues(monkeypatch):
    monkeypatch.setattr(berater, "registry_groesse_gb", lambda name, timeout=6.0: None)
    assert berater.pruefe("ollama", "gemma4:e2b",
                          daten=berater.mitgelieferter_katalog()) is None
    assert berater.pruefe("ollama", "", daten=berater.mitgelieferter_katalog()) is None


@pytest.mark.parametrize("bisher", ["gemma3:4b-text", "gemma3:4b"])
def test_bestandsnutzer_bekommen_das_neue_vorgabemodell_vorgeschlagen(monkeypatch, bisher):
    monkeypatch.setattr(berater, "registry_groesse_gb", lambda *a, **k: pytest.fail("Netz"))
    befund = berater.pruefe("ollama", bisher, daten=berater.mitgelieferter_katalog())
    assert befund.neuer == "gemma4:e2b" and befund.gemessen and "4,6 GB" in befund.grund


def test_ollama_original_bekommt_die_schlanke_fassung_vorgeschlagen(monkeypatch):
    """Wer gemma3:4b fest eingestellt hat, erfaehrt von der schlanken Fassung —
    umgestellt wird nicht von selbst."""
    monkeypatch.setattr(berater, "registry_groesse_gb", lambda *a, **k: pytest.fail("Netz"))
    daten = {"ollama": [{"modell": "gemma3:4b", "empfohlen": True, "groesse_gb": 3.3}]}
    befund = berater.pruefe("ollama", "gemma3:4b", daten=daten)
    assert befund.neuer == "gemma3:4b-text" and befund.gemessen
    assert "ohne den Bildteil" in befund.grund and "0,8 GB" in befund.grund


def test_cloud_neueres_und_abgeschaltetes_modell(monkeypatch):
    liste = {"data": [{"id": "gpt-4o-mini"}, {"id": "gpt-5-mini"}, {"id": "gpt-5-nano"}]}
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: _Antwort(json.dumps(liste).encode()))
    befund = berater.pruefe("openai", "gpt-4o-mini", schluessel="k", daten={})
    assert befund.neuer == "gpt-5-mini"

    # Das eigene Modell gibt es nicht mehr: Vorschlag aus der Liste.
    befund = berater.pruefe("openai", "gpt-3.5-turbo", schluessel="k", daten={})
    assert befund is not None and "nicht mehr" in befund.grund


def test_cloud_ohne_schluessel_oder_netz_kein_befund(monkeypatch):
    assert berater.pruefe("openai", "gpt-4o-mini", schluessel="") is None

    def kaputt(req, timeout=None):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", kaputt)
    assert berater.pruefe("openai", "gpt-4o-mini", schluessel="k") is None
    assert berater.pruefe("aus", "") is None
    assert berater.pruefe("custom", "irgendwas") is None


# -- Auswahllisten ---------------------------------------------------------------------------


def test_lokale_auswahl_ohne_doppelte():
    daten = berater.mitgelieferter_katalog()
    liste = berater.lokale_auswahl(
        daten, {"gemma3:4b", "gemma3:4b-text", "llama3.2:3b", "nomic-embed-text"},
        ("gemma4", 6.6))
    namen = [w.modell for w in liste]
    # Die Empfehlung vorn; die schlanke Fassung steht vor ihrem Original und sagt, was sie ist.
    assert namen[:3] == ["gemma4:e2b", "gemma3:4b-text", "gemma3:4b"]
    assert "empfohlen" in liste[0].label and "installiert" not in liste[0].label
    assert "2,5 GB" in liste[1].label and "Bildteil" in liste[1].notiz
    assert all("empfohlen" not in w.label and "installiert" in w.label for w in liste[1:3])
    assert namen.count("gemma3:4b-text") == 1
    assert "llama3.2:3b" in namen
    assert "nomic-embed-text" not in namen          # kann keinen Text bereinigen
    assert "gemma4" not in namen                    # steht als gemma4:e4b schon drin
    leer = berater.lokale_auswahl({"ollama": []}, (), ("gemma4", 6.6))
    assert [w.modell for w in leer] == ["gemma4"]


def test_cloud_auswahl_empfehlung_oben_neueres_darunter():
    eintraege, empfohlen, neuer = berater.cloud_auswahl(
        "openai", ["gpt-5-nano", "gpt-4o-mini", "gpt-5-mini"],
        berater.mitgelieferter_katalog())
    assert (empfohlen, neuer) == ("gpt-4o-mini", "gpt-5-mini")
    assert [w.modell for w in eintraege] == ["gpt-4o-mini", "gpt-5-mini", "gpt-5-nano"]


# -- Wochentakt in der App -------------------------------------------------------------------


def test_faellig():
    from fleech.ui.desktopapp.modellpruefung import faellig

    heute = datetime.date(2026, 10, 6)
    assert faellig("", heute)
    assert faellig("Unsinn", heute)
    assert not faellig("2026-10-01", heute)
    assert faellig("2026-09-29", heute)


class _App:
    """Gerade genug DesktopApp fuer den Mixin."""

    def __init__(self):
        from fleech.ui.desktopapp.modellpruefung import ModellpruefungMixin
        from fleech.usersettings import UserSettings

        self.settings = UserSettings()
        self.settings.save = lambda path=None: None
        self.gemeldet = []
        app = self

        class Tray:
            def notify(self, titel, text):
                app.gemeldet.append(text)

        self.tray = Tray()
        self._on = ModellpruefungMixin._on_modell_hinweis.__get__(self)


def test_befund_wird_vermerkt_und_einmal_gemeldet():
    app = _App()
    befund = berater.Befund("openai", "gpt-4o-mini", "gpt-5-mini", "Neuer: gpt-5-mini.")
    app._on(befund)
    assert app.settings.ki.hinweis_modell == "gpt-5-mini"
    assert app.settings.ki.geprueft_am == datetime.date.today().isoformat()
    assert len(app.gemeldet) == 1
    app._on(befund)                                 # derselbe Vorschlag: still
    assert len(app.gemeldet) == 1
    app._on(None)                                   # erledigt: Hinweis weg
    assert app.settings.ki.hinweis_modell == ""


def test_ignorierter_vorschlag_bleibt_still():
    app = _App()
    app.settings.ki.ignoriert = ["gpt-5-mini"]
    app._on(berater.Befund("openai", "gpt-4o-mini", "gpt-5-mini", "x"))
    assert app.gemeldet == [] and app.settings.ki.hinweis_modell == ""


# -- Englische Oberflaeche (6.6.0) --------------------------------------------------------


def test_jede_katalognotiz_ist_uebersetzbar():
    """Die Notizen in modelle.json werden angezeigt (Modellwahl, Vorschlag). Der
    Katalog bleibt deutsch und formatgleich; uebersetzt wird ueber die Liste
    `KATALOG_NOTIZEN`. Wer eine Notiz aendert, traegt sie dort mit ein."""
    daten = berater.mitgelieferter_katalog()
    fehlen = [m.notiz for m in berater.ollama_modelle(daten)
              if m.notiz and m.notiz not in berater.KATALOG_NOTIZEN]
    assert not fehlen, fehlen


def test_auswahl_und_vorschlag_auf_englisch():
    import fleech.i18n as i18n

    i18n.setze("en")
    try:
        wahl = berater.lokale_auswahl(berater.mitgelieferter_katalog(), {"gemma3:4b"})
        texte = " ".join(f"{w.label} {w.notiz}" for w in wahl)
        assert "recommended" in texte and "installed" in texte
        assert "empfohlen" not in texte and "Diktaten" not in texte
        assert "2.5\xa0GB" in texte or "2.5 GB" in texte
        eintraege, _, _ = berater.cloud_auswahl("openai", ["gpt-4o-mini", "gpt-5-mini"], {})
        assert eintraege[0].label == "gpt-4o-mini · recommended"
        assert eintraege[1].label == "gpt-5-mini · newer"
    finally:
        i18n.setze("de")
