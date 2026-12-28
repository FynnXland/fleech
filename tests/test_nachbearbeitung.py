"""F3 — ein gespeichertes Diktat nachträglich anders bereinigen.

Der Anlass: falsches Profil erwischt. Statt neu zu diktieren wird das ROHTRANSKRIPT
noch einmal durch dieselbe Pipeline geschickt — inklusive aller Guards.
"""

import types

from fleech.llm.frist import KiFrist
from fleech.pipeline import Pipeline


def _pipe(**kw):
    """Pipeline-Attrappe mit genau den Feldern, die reprocess anfasst."""
    fake = types.SimpleNamespace(
        _finalize=lambda t: t,
        _cleanup=lambda raw, *a, **k: (f"bereinigt:{raw}", False),
        _format_text=lambda raw, fmt: f"{fmt}:{raw}",
        frist=KiFrist(),
    )
    for k, v in kw.items():
        setattr(fake, k, v)
    return fake


# -- Der Kern: es wird auf dem ROHTEXT aufgesetzt --------------------------------------


def test_neu_bereinigen_nutzt_das_rohtranskript():
    fake = _pipe()
    assert Pipeline.reprocess(fake, "das ist der rohe text", "email") == \
        "email:das ist der rohe text"


def test_standardformat_laeuft_ueber_das_normale_cleanup():
    fake = _pipe()
    assert Pipeline.reprocess(fake, "roher text", "") == "bereinigt:roher text"


def test_unbekanntes_format_faellt_auf_cleanup_zurueck():
    """Ein Profil kann gelöscht worden sein — dann darf nichts hängen."""
    fake = _pipe()
    assert Pipeline.reprocess(fake, "roher text", "gibtsnicht") == "bereinigt:roher text"


def test_gescheitertes_format_verliert_den_text_nicht():
    """Modell weg, Prompt-Datei fehlt: dann kommt das normale Cleanup — nie nichts."""
    fake = _pipe(_format_text=lambda raw, fmt: "")
    assert Pipeline.reprocess(fake, "roher text", "email") == "bereinigt:roher text"


def test_leerer_rohtext_gibt_leer_zurueck():
    fake = _pipe()
    assert Pipeline.reprocess(fake, "", "email") == ""
    assert Pipeline.reprocess(fake, "   ", "email") == ""
    assert Pipeline.reprocess(fake, None, "email") == ""


def test_ausnahme_wird_gefangen():
    """Ein Fehler in der Nachbearbeitung darf die App nicht mitreißen — der
    Verlaufseintrag bleibt ohnehin unangetastet."""
    def kaputt(*a, **k):
        raise RuntimeError("Modell weg")

    fake = _pipe(_cleanup=kaputt, _format_text=kaputt)
    assert Pipeline.reprocess(fake, "roher text", "email") == ""


def test_reprocess_fuegt_nichts_ein():
    """Der entscheidende Unterschied zum Diktat: Das Ergebnis geht NICHT ins
    Zielfeld. Wer im Verlauf rechtsklickt, steht im Fleech-Fenster — blind ins
    zuletzt benutzte Feld zu schreiben ist die Fehlerklasse, aus der die
    Cursor-Regeln stammen."""
    eingefuegt = []
    fake = _pipe(_inject_append=eingefuegt.append,
                 injector=types.SimpleNamespace(inject=eingefuegt.append))
    Pipeline.reprocess(fake, "roher text", "email")
    assert eingefuegt == []


# -- Die Oberfläche --------------------------------------------------------------------


def test_ergebnis_landet_in_der_zwischenablage(qapp, monkeypatch, zwischenablage):
    from fleech.ui.desktop import DesktopApp

    gemeldet = []
    ans_fenster = []
    fake = types.SimpleNamespace(
        _flash_status=gemeldet.append,
        _melde_nachbearbeitung=lambda t, g: ans_fenster.append((t, g)),
    )
    DesktopApp._on_reprocessed(fake, "Sehr geehrte Damen und Herren, …", "E-Mail")
    assert zwischenablage[-1].startswith("Sehr geehrte")
    assert "E-Mail" in gemeldet[0]
    # Das Fortschritts-Fenster bekommt denselben Text — ohne diesen Weg blieb der
    # Erfolg unsichtbar (die Pille zeigt ihn nur waehrend einer Verarbeitung).
    assert ans_fenster == [("Sehr geehrte Damen und Herren, …", "")]


def test_gescheiterte_nachbearbeitung_meldet_sich_ehrlich(qapp):
    from fleech.ui.desktop import DesktopApp

    gemeldet = []
    ans_fenster = []
    fake = types.SimpleNamespace(
        _flash_status=gemeldet.append,
        _melde_nachbearbeitung=lambda t, g: ans_fenster.append((t, g)),
    )
    DesktopApp._on_reprocessed(fake, "", "E-Mail", "Die lokale KI antwortet nicht.")
    assert "fehlgeschlagen" in gemeldet[0]
    assert "unverändert" in gemeldet[0]
    # Der GRUND reist mit: „fehlgeschlagen" allein sagt nicht, was zu tun ist.
    assert ans_fenster == [("", "Die lokale KI antwortet nicht.")]


def test_waehrend_eines_diktats_wird_nicht_nachbearbeitet(qapp):
    """Zwei Läufe gleichzeitig würden denselben DocumentTracker beschreiben."""
    import threading

    from fleech.ui.desktop import DesktopApp

    lock = threading.Lock()
    lock.acquire()
    gesendet = []
    bus = types.SimpleNamespace(
        reprocessed=types.SimpleNamespace(emit=lambda *a: gesendet.append(a)))
    fake = types.SimpleNamespace(_process_lock=lock, bus=bus)
    DesktopApp._reprocess_entry(fake, "roh", "email", "E-Mail")
    # Beantwortet wird ueber DASSELBE Signal wie ein Erfolg. Ein stilles `return`
    # liesse das Fortschritts-Fenster endlos laufen — das war der ganze Fehler.
    assert len(gesendet) == 1
    text, name, grund = gesendet[0]
    assert text == "" and name == "E-Mail" and "Diktat läuft" in grund
    lock.release()


# -- Das Fortschritts-Fenster ----------------------------------------------------------

def _dialog(qapp, roh="roher text", name="KI-Prompt"):
    from fleech.ui.nachbearbeitungdialog import NachbearbeitungDialog

    return NachbearbeitungDialog(roh, name, {"ts": 0, "app": "Code.exe"})


def test_fenster_zeigt_sofort_den_rohtext_und_dass_es_laeuft(qapp):
    """Der Kern der Sache: Zwischen Klick und Ergebnis darf der Bildschirm nicht
    schweigen. Vorher lief die Rueckmeldung ueber die Pille, und die zeigt
    Zwischenschritte nur waehrend einer Verarbeitung — beim Nachbearbeiten aus dem
    Verlauf also nie."""
    d = _dialog(qapp)
    assert not d._balken.isHidden()
    assert d._balken.maximum() == 0          # unbestimmt: die Dauer kennt niemand
    assert "wird neu bereinigt" in d._ergebnis.toPlainText()
    assert not d._kopieren.isEnabled()       # es gibt noch nichts zu kopieren
    d.close()


def test_fenster_setzt_das_ergebnis_ein(qapp):
    d = _dialog(qapp)
    d.zeige_ergebnis("Der fertige Prompt.")
    assert d._balken.isHidden()
    assert d._ergebnis.toPlainText() == "Der fertige Prompt."
    assert d._kopieren.isEnabled()
    # Dass automatisch kopiert wurde, muss dastehen — ungesagt war es Teil des Problems.
    assert "Zwischenablage" in d._hinweis.text()
    d.close()


def test_fenster_nennt_den_grund_statt_nur_zu_scheitern(qapp):
    d = _dialog(qapp)
    d.zeige_fehler("Die lokale KI antwortet nicht.")
    assert d._balken.isHidden()
    assert "lokale KI" in d._ergebnis.toPlainText()
    assert not d._kopieren.isEnabled()
    d.close()


def test_fenster_haelt_auch_einen_eintrag_ohne_zeitstempel_aus(qapp):
    """Altbestand hat keinen vollstaendigen Eintrag — das Fenster IST die
    Rueckmeldung und darf daran nicht scheitern."""
    from fleech.ui.nachbearbeitungdialog import NachbearbeitungDialog

    d = NachbearbeitungDialog("roh", "E-Mail", {})
    assert "wird neu bereinigt" in d._ergebnis.toPlainText()
    d.close()
