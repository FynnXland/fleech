"""Station Format: jede Aktion wirklich bedient, Rückgängig, Schlüssel, Antworten der KI.

Dass Ansehen nichts ändert, prüft `test_daten_bleiben_7.py`, die Größen
`test_fenstergroessen.py`, die Logik ohne Oberfläche `test_formatlogik.py`.
"""

import copy
import json
import logging
import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QPushButton

from fleech.formatpflege import PROMPT_DATEIEN
from fleech.history import DictationRecord
from fleech.llm import kiwahl
from fleech.llm.providers import EIGENER
from fleech.prompts import save_user_prompt
from fleech.ui.weg.ausserdem import Ausserdem
from fleech.ui.weg.knopf import Knopf
from fleech.ui.weg.satz import Satz
from fleech.ui.weg.wort import Auswahl
from uihelpers import make_main_window

FORMATE = [
    {"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
    {"name": "Brief", "intervention": "strong", "tags": [], "apps": ["Word.exe"]},
    {"name": "Code", "intervention": "minimal", "tags": [],
     "apps": ["Code.exe", "Code.exe :: Notizen"], "sprache": "en"},
    {"name": "Liste", "tags": [], "apps": ["Code.exe :: Einkauf"], "mode": "summary"},
]
SCHLUESSEL = "sk-nur-ein-erfundener-test"


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    def verboten(*_a):
        raise AssertionError("Netzaufruf im Test")

    for name in ("modellliste", "ausweichmodell", "verbindungstest", "neuheitsuche"):
        monkeypatch.setattr(kiwahl, name, verboten)
    monkeypatch.setattr("fleech.ui.windowsfocus.list_visible_window_processes",
                        lambda: ["Code.exe", "Neu.exe"])
    f, _panel, store, settings, gemeldet = make_main_window(tmp_path, monkeypatch)
    settings.profiles.items[:] = copy.deepcopy(FORMATE)
    f.store, f.gemeldet, f.pfad = store, gemeldet, tmp_path / "settings.json"
    f.resize(1120, 780)
    f.show_page("format")
    yield f
    f.hide()


def _namen(f):
    return [p["name"] for p in f.settings.profiles.items]


def _apps(f, name):
    return next(p for p in f.settings.profiles.items if p["name"] == name)["apps"]


def _oeffne(f, name):
    zeile = next(z for z in f.format.formate.zeilen if z.profil["name"] == name)
    if zeile.innen is None:
        zeile.kopf.click()
    zeile.innen.mehr.oeffne()
    return zeile.innen


def _waehle(wort, wert):
    wort.oeffnet.emit()
    assert wert in [w for w, *_ in wort._optionen], wert
    wort.setze(wert)
    wort.gewaehlt.emit(wert)


def _tippe(wort, text):
    wort.oeffne()
    wort._feld.setText(text)
    QTest.keyClick(wort._feld, Qt.Key_Return)


def _saetze(wurzel):
    return [s.vorgelesen() for s in wurzel.findChildren(Satz) if s.isVisibleTo(wurzel)]


def _knopf(wurzel, text):
    return next(k for k in wurzel.findChildren(QPushButton) + wurzel.findChildren(Knopf)
                if k.text() == text and k.isVisibleTo(wurzel))


def _warte(qapp, bis):
    ende = time.monotonic() + 5
    while not bis() and time.monotonic() < ende:
        qapp.processEvents()
        time.sleep(0.005)
    assert bis()


# -- Liste ------------------------------------------------------------------------------------


def test_zeilen_sagen_wo_und_was(fenster):
    kopf = {z.profil["name"]: z.kopf.werte for z in fenster.format.formate.zeilen}
    assert list(kopf) == ["Brief", "Code", "Liste", "Standard"]        # „überall sonst“ zuletzt
    assert kopf["Code"].wo == "in Code"
    assert "Titel mit „Einkauf“ wird Liste" in kopf["Code"].was
    assert kopf["Liste"].wo == "bei bestimmten Fenstertiteln"
    assert all(w.farbe for w in kopf.values())                      # jedes trägt seinen Punkt
    assert kopf["Brief"].wo == "in Word" and kopf["Standard"].wo == "überall sonst"


def test_nur_ein_format_ist_offen_und_ein_zweiter_klick_schliesst(fenster):
    liste = fenster.format.formate
    _oeffne(fenster, "Brief")
    _oeffne(fenster, "Code")
    assert [z.profil["name"] for z in liste.zeilen if z.innen] == ["Code"]
    liste.offene().kopf.click()
    assert liste.offene() is None


def test_anlegen_benennen_ordnen_loeschen_zurueckholen(fenster, qapp):
    f = fenster
    f.show()
    f.activateWindow()
    _knopf(f.format, "Format anlegen").click()
    innen = f.format.formate.offene().innen
    assert _namen(f)[-1].startswith("Format")
    assert f.focusWidget() is innen.name                    # gleich benennen
    _tippe(innen.name, "  Rezept & Co. ")
    assert _namen(f)[-1] == "Rezept & Co."
    _tippe(innen.name, "code")                              # gibt es schon
    assert _namen(f)[-1] == "Rezept & Co." and "gibt es schon" in innen.vergeben.text()
    _waehle(innen.platz, 0)
    assert _namen(f)[:2] == ["Standard", "Rezept & Co."]
    assert f.format.formate.offene().innen is innen         # bleibt dabei offen
    stand = copy.deepcopy(f.settings.profiles.items)
    innen.weg.click()
    assert "Rezept & Co." not in _namen(f)
    leiste = f.format.formate.zurueck
    assert leiste.isVisible() and f.focusWidget() is leiste._knopf
    leiste._knopf.click()
    assert f.settings.profiles.items == stand and leiste.isHidden()


def test_geloeschtes_kommt_mit_strg_z_und_nur_bis_zum_verlassen(fenster, qapp):
    f = fenster
    f.show()
    f.activateWindow()
    qapp.processEvents()
    _oeffne(f, "Brief").weg.click()
    QTest.keyClick(f.focusWidget(), Qt.Key_Z, Qt.ControlModifier)
    assert f.settings.profiles.items == FORMATE
    _oeffne(f, "Brief").weg.click()
    f.show_page("home")
    f.show_page("format")
    assert not f.format.formate.nimm_zurueck() and "Brief" not in _namen(f)


def test_standard_laesst_sich_weder_loeschen_noch_verschieben(fenster):
    innen = _oeffne(fenster, "Standard")
    assert not hasattr(innen, "weg") and not hasattr(innen, "platz")
    assert innen.wechsel.isHidden()
    assert "Gilt in jeder App, die kein eigenes Format hat." in _saetze(innen)


def _app(f):
    """Die Teile der App, die ein Format auflösen und an der Pille zeigen."""
    import types

    from fleech.ui.desktop import DesktopApp

    app = types.SimpleNamespace(settings=f.settings, gezeigt=[], farben=[], verwaist=[],
                                _record_app="Code.exe", _record_title="")
    app.overlay = types.SimpleNamespace(show_profile=app.gezeigt.append,
                                        set_profile_color=app.farben.append)
    app.bus = types.SimpleNamespace(profil_zuruecksetzen=types.SimpleNamespace(
        emit=lambda: app.verwaist.append(1)))
    app.ziel_app_und_titel = lambda: ("Code.exe", "")
    for name in ("active_profile_name", "_profile_aktiv", "_melde_profilfarbe", "_set_profile",
                 "_app_profile_overrides"):
        setattr(app, name, types.MethodType(getattr(DesktopApp, name), app))
    return app


def test_umbenennen_behaelt_die_wahl_von_hand(fenster):
    from fleech.ui.weg.fusszeile import naechstes
    from fleech.usersettings import UserSettings

    f, s = fenster, fenster.settings
    s.profiles.active = "Brief"
    s.profiles.app_quick = {"code.exe": ["Code", "Brief"]}
    app, pfad = _app(f), f.pfad
    staende = []                                             # was je Speichern auf der Platte ist
    f.format.profil_aktiv_gewaehlt.connect(lambda name: (
        staende.append(UserSettings.load(pfad).profiles), app._set_profile(name)))

    def benenne(text):
        _tippe(_oeffne(f, s.profiles.active).name, text)

    for name in ("Schreiben", "schreiben"):                  # auch nur Groß und Klein
        benenne(name)
        assert staende[-1].active == name and staende[-1].items[1]["name"] == name
        assert staende[-1].app_quick == {"code.exe": ["Code", name]}
        prof = app._app_profile_overrides()                  # so fragt die Verarbeitung
        assert prof.name == name and prof.intervention == "strong" and not app.verwaist
        assert app.gezeigt[-1] == name and app.farben[-1]
        assert naechstes(s, "Code.exe").format == name
    benenne("CODE")                                          # gehört schon einem anderen
    assert s.profiles.items[1]["name"] == s.profiles.active == "schreiben"
    hinweis = f.format.formate.offene().innen.vergeben
    assert not hinweis.isHidden() and "gibt es schon" in hinweis.text()
    assert len(staende) == 2


def test_umbenennen_bei_ausgeschalteten_formaten_meldet_nichts_an_die_pille(fenster):
    p = fenster.settings.profiles
    p.active, p.enabled = "Brief", False
    gemeldet = []
    fenster.format.profil_aktiv_gewaehlt.connect(gemeldet.append)
    _tippe(_oeffne(fenster, "Brief").name, "Schreiben")
    assert p.active == "Schreiben" and gemeldet == []


def test_die_app_hoert_auf_die_station():
    import inspect

    from fleech.ui.desktop import DesktopApp

    quelle = inspect.getsource(DesktopApp)
    assert "self.window.format.profil_aktiv_gewaehlt.connect(self._set_profile)" in quelle


# -- Ein Format ---------------------------------------------------------------------------------


def test_jedes_wort_schreibt_sein_feld(fenster):
    innen = _oeffne(fenster, "Code")
    profil = innen.profil
    for wort, feld, wert in ((innen.form, "mode", "email"), (innen.sprache, "sprache", "auto"),
                             (innen.ziel, "zielsprache", "fr"), (innen.befehle, "command", "off"),
                             (innen.form, "mode", ""), (innen.eingriff, "intervention", "strong")):
        _waehle(wort, wert)
        assert profil[feld] == wert
    list(innen.farbe.punkte.values())[2].click()
    assert profil["color"] == list(innen.farbe.punkte)[2]
    gespeichert = type(fenster.settings).load(fenster.pfad).profiles.items
    assert gespeichert == fenster.settings.profiles.items


def test_haken_schalten_schnellwechsel_und_enter(fenster):
    from PySide6.QtWidgets import QCheckBox

    innen = _oeffne(fenster, "Code")
    innen.wechsel.findChild(QCheckBox).click()
    innen.absenden.findChild(QCheckBox).click()
    assert innen.profil["quick"] is False and innen.profil["auto_send"] is True


def test_der_eingriffsgrad_steht_nur_wo_er_wirkt(fenster):
    innen = _oeffne(fenster, "Brief")
    assert "die KI greift stark ein" in innen.dabei.vorgelesen()
    _waehle(innen.form, "email")
    assert "greift" not in innen.dabei.vorgelesen() and innen.mail.isVisibleTo(innen)
    assert innen.profil["intervention"] == "strong"          # bleibt gespeichert
    _waehle(innen.form, "")
    assert "stark" in innen.dabei.vorgelesen()


def test_anweisung_oeffnet_den_dialog_und_meldet_die_aenderung(fenster, monkeypatch):
    from fleech.ui import dialogs

    dateien = []

    class Dialog(dialogs.PromptDialog):
        def __init__(self, datei, parent):
            dateien.append(datei)
            super().__init__(datei, parent)

        def show(self):
            pass

    monkeypatch.setattr(dialogs, "PromptDialog", Dialog)
    gemeldet = []
    monkeypatch.setattr(fenster._dienst, "on_changed", gemeldet.append)
    _oeffne(fenster, "Liste").ansehen.click()
    assert dateien == [PROMPT_DATEIEN["summary"]]
    knopf = _oeffne(fenster, "Liste").ansehen
    assert knopf.text() == "Anweisung ansehen"
    save_user_prompt(PROMPT_DATEIEN["summary"], "Meine Fassung.")
    fenster.format._dialog.gespeichert.emit()
    assert gemeldet == ["prompts"] and knopf.text() == "Eigene Anweisung ansehen"
    save_user_prompt(PROMPT_DATEIEN["summary"], "")
    fenster.format._dialog.gespeichert.emit()
    assert knopf.text() == "Anweisung ansehen"


# -- Apps -------------------------------------------------------------------------------------------


def test_app_gehoert_immer_nur_einem_format(fenster):
    innen = _oeffne(fenster, "Brief")
    innen.dazu.oeffnet.emit()
    assert ("Code.exe", "Code", "Jetzt: Code") in innen.dazu._optionen
    _waehle(innen.dazu, "Code.exe")
    assert _apps(fenster, "Brief") == ["Word.exe", "Code.exe"]
    assert _apps(fenster, "Code") == ["Code.exe :: Notizen"]
    assert innen.zurueck.isVisibleTo(innen)                  # „gehörte zu Code“
    kopf = {z.profil["name"]: z.kopf.werte.wo for z in fenster.format.formate.zeilen}
    assert kopf["Brief"] == "in Word und Code" and kopf["Code"] == "bei bestimmten Fenstertiteln"
    innen.nimm_zurueck()
    assert fenster.settings.profiles.items == FORMATE


def test_app_entfernen_und_zurueckholen(fenster):
    innen = _oeffne(fenster, "Brief")
    innen.marken[0].click()
    assert _apps(fenster, "Brief") == [] and "Gilt nur, wenn du es wählst." in _saetze(innen)[1]
    innen.zurueck._knopf.click()
    assert fenster.settings.profiles.items == FORMATE


def test_ausnahme_nach_fenstertitel(fenster):
    innen = _oeffne(fenster, "Brief")
    formular = innen.ausnahme
    assert formular.app.wert() == "Word.exe" and not formular.merken.isEnabled()
    _tippe(formular.titel, "Angebot {neu}")
    _waehle(formular.format, "Liste")
    formular.merken.click()
    assert _apps(fenster, "Liste") == ["Code.exe :: Einkauf", "Word.exe :: Angebot {neu}"]
    assert any("Angebot {neu}" in s and s.endswith("gilt Liste.") for s in _saetze(innen))
    assert formular.titel.wert() == ""                       # bereit für die nächste
    marke = next(m for m in innen.zuordnung.findChildren(type(innen.marken[0]))
                 if "Angebot" in m.satzwert())
    marke.click()
    assert _apps(fenster, "Liste") == ["Code.exe :: Einkauf"]
    innen.nimm_zurueck()
    assert "Word.exe :: Angebot {neu}" in _apps(fenster, "Liste")


def test_titel_der_letzten_fenster_stehen_zur_wahl(fenster):
    innen = _oeffne(fenster, "Code")
    fenster.format.quelle.merke_fenster("Code.exe", "Einkauf - Beispiel - Editor")
    fenster.format.jetzt.aktualisiert.emit()
    knoepfe = innen.ausnahme.wahl.findChildren(Knopf)
    assert knoepfe
    knoepfe[0].click()
    assert innen.ausnahme.titel.wert()


def test_wenn_du_jetzt_diktierst(fenster, monkeypatch):
    from fleech.ui.weg.jetztzeile import jetzt_satz

    s = fenster.settings
    assert jetzt_satz(s, "Code.exe", "", "Code").endswith("gilt Code, weil die App ihm "
                                                          "zugeordnet ist.")
    assert "weil „Einkauf“ im Fenstertitel steht" in jetzt_satz(s, "Code.exe", "Einkauf", "Code")
    assert "gilt Standard, weil die App kein eigenes" in jetzt_satz(s, "x.exe", "", "X")
    s.profiles.active = "Brief"
    assert "gilt Brief, weil du es von Hand" in jetzt_satz(s, "Code.exe", "", "Code")
    s.profiles.active = "Weg"
    assert "gilt kein Format" in jetzt_satz(s, "Code.exe", "", "Code")
    assert jetzt_satz(s, "", "", "").startswith("Wechsle einmal zu einer anderen App")
    s.profiles.enabled = False
    assert jetzt_satz(s, "Code.exe", "", "Code") == ""


def test_die_jetztzeile_meint_nie_fleech_selbst_und_laeuft_nur_sichtbar(fenster, monkeypatch):
    """Wer die Seite ansieht, hat Fleech vorn. Gemeint ist die App, aus der er kam."""
    from PySide6.QtGui import QHideEvent, QShowEvent

    from fleech.ui.weg.jetztzeile import ist_fleech_selbst

    zeile, vorn = fenster.format.jetzt, ["Code.exe", "Einkauf"]
    monkeypatch.setattr("fleech.ui.windowsfocus.foreground_now", lambda: tuple(vorn))
    zeile.aktualisiere()
    vorn[:] = ["Fleech.exe", "Fleech"]
    zeile.aktualisiere()
    assert "gilt Liste, weil „Einkauf“" in zeile.text()
    assert ist_fleech_selbst("Fleech.exe") and not ist_fleech_selbst("Code.exe")
    assert not ist_fleech_selbst("")
    zeile.hideEvent(QHideEvent())
    assert not zeile.takt.isActive()
    zeile.showEvent(QShowEvent())
    assert zeile.takt.isActive()
    zeile.hideEvent(QHideEvent())


def test_vorschlag_annehmen_ablehnen_und_wieder_zulassen(fenster):
    f = fenster
    for i in range(30):
        f.store.add(DictationRecord(ts=time.time() - i, raw="a", cleaned="A.", audio_seconds=1.0,
                                    app="Neu.exe", profile="Brief"))
    f.format.refresh()
    assert "In Neu hast du 30 Diktate gemacht" in _saetze(f.format.fragen)[0]
    _knopf(f.format.fragen, "Nicht mehr fragen").click()
    assert [a.lower() for a in f.settings.profiles.vorschlag_ignores] == ["neu.exe"]
    assert f.format.fragen.isHidden() and not f.format.abgelehnt.isHidden()
    from fleech.ui.weg.marke import Marke
    f.format.abgelehnt.findChild(Marke).click()
    assert f.settings.profiles.vorschlag_ignores == []
    _knopf(f.format.fragen, "Brief zuordnen").click()
    assert _apps(f, "Brief") == ["Word.exe", "Neu.exe"] and f.format.fragen.isHidden()


def test_schnellwechsel_je_app(fenster):
    wechsel = fenster.format.appwechsel
    _waehle(wechsel.app, "Code.exe")
    assert all(h.isChecked() for h in wechsel.haken.values())
    wechsel.haken["Brief"].click()
    assert "Brief" not in fenster.settings.profiles.app_quick["code.exe"]
    for haken in list(wechsel.haken.values()):
        if haken.isChecked():
            haken.click()
    assert "code.exe" not in fenster.settings.profiles.app_quick      # wieder die ganze Auswahl
    assert all(h.isChecked() for h in wechsel.haken.values())


def test_formate_ausschalten_sagt_was_dann_gilt(fenster):
    from PySide6.QtWidgets import QCheckBox

    fenster.format._saetze["formate_an"].findChild(QCheckBox).click()
    assert not fenster.settings.profiles.enabled and not fenster.format.aus.isHidden()
    _knopf(fenster.format, "Formate einschalten").click()
    assert fenster.settings.profiles.enabled and fenster.format.aus.isHidden()


def test_sichern_und_einlesen_vergibt_keine_app_doppelt(fenster, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    ziel = tmp_path / "formate.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(ziel), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(ziel), ""))
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: QMessageBox.No)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    fenster.format._sichere()
    text = ziel.read_text(encoding="utf-8")
    assert "Brief" in text and SCHLUESSEL not in text
    fenster.settings.profiles.items[:] = [
        {"name": "Standard", "default": True, "apps": []}, {"name": "Anders", "apps": ["word.exe"]}]
    fenster.format._lies_ein()
    assert _apps(fenster, "Anders") == ["word.exe"] and _apps(fenster, "Brief") == []
    assert "Code.exe" in _apps(fenster, "Code")
    alle = [a.lower() for p in fenster.settings.profiles.items for a in p.get("apps", [])]
    assert len(alle) == len(set(alle))


# -- Beide Orte ----------------------------------------------------------------------------------------


# -- KI -------------------------------------------------------------------------------------------------


def _ki(f):
    return {k: s.vorgelesen() for k, s in f.format._saetze.items() if not s.isHidden()}


def test_saetze_passen_zum_anbieter(fenster):
    f = fenster
    assert _ki(f)["wer_formt"] == ("Den Text formt die KI auf diesem Rechner und greift dabei "
                                   "behutsam ein.")
    assert not {"schluessel", "server"} & set(_ki(f)) and "ausweichen" in _ki(f)
    _waehle(f.format.ki, "openai")
    assert "schluessel" in _ki(f) and "ausweichen" not in _ki(f)
    assert "OpenAI" in f.format.kein_schluessel.text()
    _waehle(f.format.ki, EIGENER)
    assert "server" in _ki(f) and f.format.kein_schluessel.isHidden()
    _waehle(f.format.ki, "aus")
    assert _ki(f)["wer_formt"] == "Den Text formt niemand."
    assert not {"schluessel", "server", "modell", "ki_test", "ausweichen",
                "neuere_modelle"} & set(_ki(f))


def test_schluessel_landet_nur_im_schluesselbund(fenster, schluesselbund, caplog):
    f = fenster
    caplog.set_level(logging.DEBUG)
    _waehle(f.format.ki, "openai")
    wort = f.format.schluessel
    wort.oeffne()
    assert wort._feld.echoMode() == QLineEdit.Password
    wort._feld.setText(SCHLUESSEL)
    QTest.keyClick(wort._feld, Qt.Key_Return)
    assert SCHLUESSEL in schluesselbund.daten.values()
    assert wort.satzwert() == "gespeichert" and f.format.kein_schluessel.isHidden()
    wort.oeffne()
    assert wort._feld.text() == ""                           # zeigt nie, was gespeichert ist
    wort._uebernimm()                                        # leer verlassen löscht nichts
    assert SCHLUESSEL in schluesselbund.daten.values()
    from PySide6.QtWidgets import QWidget
    for w in f.format.findChildren(QWidget):
        for text in (w.accessibleName(), w.accessibleDescription(), w.toolTip(),
                     w.text() if hasattr(w, "text") else ""):
            assert SCHLUESSEL not in text
    assert SCHLUESSEL not in caplog.text
    from fleech.usersettings import UserSettings
    assert SCHLUESSEL not in repr(UserSettings.load(f.pfad))


def test_ohne_schluesselbund_sagt_es_das(fenster, monkeypatch):
    from fleech.llm import apikeys

    monkeypatch.setattr(apikeys, "speichere", lambda *_: False)
    _waehle(fenster.format.ki, "openai")
    _tippe(fenster.format.schluessel, SCHLUESSEL)
    fenster.format.refresh()                                 # Fenster wird wieder aktiv
    assert "Kein Schlüsselbund" in fenster.format.schluessel_stand.text()
    assert not fenster.format.schluessel_stand.isHidden()
    _waehle(fenster.format.ki, "mistral")                    # gehört zum vorigen Anbieter
    assert fenster.format.schluessel_stand.isHidden()


def _ort(f, ort, bund):
    """Ein Schlüsselsatz mit gespeichertem Schlüssel: (Wort, Knopf, Satz, Folge, Meldung)."""
    if bund is not None:
        bund.set_password("Fleech", "openai", SCHLUESSEL)
    s = f.format
    if ort == "anbieter":
        _waehle(s.ki, "openai")
        return s.schluessel, s.entfernen, "schluessel", s.kein_schluessel, s.schluessel_stand
    f.settings.ki.ausweichen = "openai"
    s.refresh()
    return (s.ausweich_schluessel, s.ausweich_entfernen, "ausweich_schluessel", s.ausweich_fehlt,
            s.ausweich_stand)


@pytest.fixture
def antworte(monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    fragen = []
    antwort = [QMessageBox.Yes]
    monkeypatch.setattr(QMessageBox, "question",
                        lambda _p, _t, text, *_r: fragen.append(text) or antwort[0])
    return fragen, antwort


@pytest.mark.parametrize("ort", ["anbieter", "ausweiche"])
def test_schluessel_entfernen_nach_rueckfrage(fenster, schluesselbund, antworte, caplog, ort):
    from PySide6.QtWidgets import QMessageBox

    caplog.set_level(logging.DEBUG)
    fragen, antwort = antworte
    wort, knopf, satz, fehlt, _stand = _ort(fenster, ort, schluesselbund)
    assert not knopf.isHidden() and fehlt.isHidden() and "gespeichert" in _ki(fenster)[satz]
    antwort[0] = QMessageBox.No
    knopf.click()
    assert schluesselbund.daten and not knopf.isHidden()
    antwort[0] = QMessageBox.Yes
    knopf.click()
    assert ("unbereinigt" if ort == "anbieter" else "springt OpenAI nicht mehr ein") in fragen[-1]
    assert not schluesselbund.daten
    assert wort.satzwert() == "hier eintragen" and knopf.isHidden() and not fehlt.isHidden()
    assert SCHLUESSEL not in caplog.text and SCHLUESSEL not in "".join(fragen)


@pytest.mark.parametrize("ort", ["anbieter", "ausweiche"])
def test_scheitert_das_entfernen_steht_er_weiter_als_gespeichert_da(
        fenster, schluesselbund, antworte, monkeypatch, ort):
    def klemmt(*_):
        raise RuntimeError("gesperrt")

    wort, knopf, _satz, fehlt, stand = _ort(fenster, ort, schluesselbund)
    monkeypatch.setattr(schluesselbund, "delete_password", klemmt)
    knopf.click()
    fenster.format.refresh()                                 # die Meldung übersteht das
    assert "ließ sich nicht entfernen" in stand.text() and not stand.isHidden()
    assert wort.satzwert() == "gespeichert" and not knopf.isHidden() and fehlt.isHidden()


@pytest.mark.parametrize("ort", ["anbieter", "ausweiche"])
def test_schluessel_aus_der_umgebung_nennt_seine_herkunft(
        fenster, schluesselbund, antworte, monkeypatch, ort):
    monkeypatch.setenv("OPENAI_API_KEY", SCHLUESSEL + "-umgebung")
    wort, knopf, satz, fehlt, _stand = _ort(fenster, ort, None)
    assert "kommt aus der Umgebungsvariable OPENAI_API_KEY" in _ki(fenster)[satz]
    assert knopf.isHidden() and fehlt.isHidden() and SCHLUESSEL not in _ki(fenster)[satz]
    # Ein eigener geht vor; nach dem Entfernen gilt wieder der aus der Umgebung.
    wort, knopf, satz, fehlt, _stand = _ort(fenster, ort, schluesselbund)
    fenster.format.refresh()
    assert wort.satzwert() == "gespeichert" and not knopf.isHidden()
    knopf.click()
    assert "OPENAI_API_KEY" in antworte[0][-1] and "unbereinigt" not in antworte[0][-1]
    assert not schluesselbund.daten and fehlt.isHidden()
    assert "OPENAI_API_KEY" in _ki(fenster)[satz]


def test_modelle_laden_stellt_nichts_von_selbst_um(fenster, qapp, monkeypatch):
    f = fenster
    monkeypatch.setattr(kiwahl, "modellliste", lambda *_: (["modell-a", "modell-b"], ""))
    f.format.liste_laden.click()
    _warte(qapp, lambda: f.format.liste_laden.isEnabled())
    assert f.settings.ki.modell == "" and "2 Modelle" in f.format.modell_stand.text()
    _waehle(f.format.modell, "modell-b")
    assert f.settings.ki.modell == "modell-b"
    f.format._modell_gewaehlt("\0anderes")
    assert f.settings.ki.modell == "modell-b" and not f.format.name_satz.isHidden()
    _tippe(f.format.modellname, "eigenes-modell")
    assert f.settings.ki.modell == "eigenes-modell" and f.format.name_satz.isHidden()


def test_antwort_fuer_den_vorigen_anbieter_verhallt(fenster, qapp, monkeypatch):
    f = fenster
    monkeypatch.setattr(kiwahl, "modellliste", lambda *_: (["modell-a"], ""))
    f.format.liste_laden.click()
    _waehle(f.format.ki, "openai")
    _warte(qapp, lambda: f.format.liste_laden.isEnabled())
    assert "modell-a" not in [w for w, *_ in f.format.modell._optionen]
    assert f.format.modell_stand.isHidden()


def test_verbindung_testen_zeigt_erfolg_und_fehler(fenster, qapp, monkeypatch):
    f = fenster
    for antwort in ((True, "Antwort nach 0,4 s."), (False, "Nicht erreichbar.")):
        monkeypatch.setattr(kiwahl, "verbindungstest", lambda _s, a=antwort: lambda: a)
        f.format.testen.click()
        assert not f.format.testen.isEnabled()              # kein zweiter Test dazwischen
        _warte(qapp, lambda: f.format.testen.isEnabled())
        assert f.format.test_stand.text() == antwort[1]


def test_ausweiche_steht_nur_bei_lokaler_ki_und_ist_aus(fenster):
    seite, ki = fenster.format, fenster.settings.ki
    satz = seite._saetze["ausweichen"]
    wort = next(w for w in satz.findChildren(Auswahl) if w.name == "Wenn die lokale KI hängt")
    werte = [w for w, *_ in wort._optionen]
    assert ki.ausweichen == "" == werte[0] and "gemini" in werte and not satz.isHidden()
    assert not {"ollama", "custom", "aus"} & set(werte)
    _waehle(wort, "gemini")
    assert ki.ausweichen == "gemini" and fenster.gemeldet[-1] == "ki"
    _waehle(seite.ki, "openai")
    assert satz.isHidden()


def test_unlesbare_konfiguration_laesst_den_knopf_frei(fenster, monkeypatch):
    def kaputt(*_a):
        raise ValueError("config.yaml kaputt")

    monkeypatch.setattr(kiwahl, "verbindungstest", kaputt)
    fenster.format.testen.click()
    assert fenster.format.testen.isEnabled()
    assert "Konfiguration ließ sich nicht lesen" in fenster.format.test_stand.text()


def test_ausweichen_prueft_erst_mit_schluessel(fenster, qapp, monkeypatch):
    f = fenster
    _waehle(next(w for w in f.format.findChildren(type(f.format.ki))
                 if w.name == "Wenn die lokale KI hängt"), "openai")
    assert f.settings.ki.ausweichen == "openai" and "ausweich_schluessel" in _ki(f)
    monkeypatch.setattr(kiwahl, "ausweichmodell", lambda _i: ("klein-schnell", ""))
    _tippe(f.format.ausweich_schluessel, SCHLUESSEL)
    _warte(qapp, lambda: f.settings.ki.ausweichen_modell == "klein-schnell")
    assert "klein-schnell" in f.format.ausweich_stand.text()


def test_modellvorschlag_uebernehmen_und_ablehnen(fenster, qapp, monkeypatch):
    f, ki = fenster, fenster.settings.ki
    ki.hinweis_modell, ki.hinweis_text = "neues-modell", "Es gibt etwas Neueres."
    f.format.refresh()
    assert not f.format.vorschlag.isHidden()
    _knopf(f.format, "Nicht mehr zeigen").click()
    assert ki.hinweis_modell == "" and ki.modell == "" and f.format.vorschlag.isHidden()
    ki.hinweis_modell = "neues-modell"
    f.format.refresh()
    _knopf(f.format, "Übernehmen").click()
    assert ki.modell == "neues-modell" and ki.hinweis_modell == ""
    monkeypatch.setattr(kiwahl, "neuheitsuche", lambda _s: lambda: None)
    f.format.nachsehen.click()
    _warte(qapp, lambda: f.format.nachsehen.isEnabled())
    assert "aktuell" in f.format.neuheit_stand.text()


# -- Tastatur und Lage --------------------------------------------------------------------------------------


def test_tab_laeuft_in_lesefolge(fenster, qapp):
    f = fenster
    f.resize(1120, 900)
    f.show()
    f.activateWindow()
    for teil in f.format.findChildren(Ausserdem):
        teil.oeffne()
    _oeffne(f, "Code")
    qapp.processEvents()
    inhalt = f.format.rollbereich.widget()
    start = f.format.formate.zeilen[0].kopf
    start.setFocus(Qt.TabFocusReason)
    orte, namen = [], []
    for _ in range(90):
        w = f.focusWidget()
        if not inhalt.isAncestorOf(w):
            break
        orte.append(w.mapTo(inhalt, QPoint(0, w.height() // 2)))
        namen.append(w.accessibleName())
        QTest.keyClick(w, Qt.Key_Tab)
    assert len(orte) > 35
    for i, (a, b) in enumerate(zip(orte, orte[1:])):
        assert b.y() > a.y() - 16, f"{namen[i]} → {namen[i + 1]}"


def test_angeklickte_zeile_bleibt_unter_der_maus(fenster, qapp):
    f = fenster
    f.settings.profiles.items += [{"name": f"Beispiel {i}", "apps": []} for i in range(20)]
    f.resize(900, 600)
    f.show()
    f.format.refresh()
    qapp.processEvents()
    _oeffne(f, "Brief")
    qapp.processEvents()
    zeile = f.format.formate.zeilen[12]
    f.format.zeige_teil(zeile)
    qapp.processEvents()
    ort = f.format.rollbereich.viewport()
    vorher = zeile.kopf.mapTo(ort, QPoint(0, 0)).y()
    zeile.kopf.click()
    for _ in range(4):
        qapp.processEvents()
    assert abs(zeile.kopf.mapTo(ort, QPoint(0, 0)).y() - vorher) <= 1


def test_enter_klappt_auf(fenster, qapp):
    fenster.show()
    kopf = fenster.format.formate.zeilen[0].kopf
    assert kopf.accessibleDescription() == "zugeklappt"
    kopf.setFocus()
    QTest.keyClick(kopf, Qt.Key_Return)
    assert fenster.format.formate.offene() and kopf.accessibleDescription() == "aufgeklappt"


def test_abgebrochener_dateidialog_aendert_nichts(fenster, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    vorher = copy.deepcopy(fenster.settings.profiles)
    for frage in ("getSaveFileName", "getOpenFileName"):
        monkeypatch.setattr(QFileDialog, frage, lambda *_a, **_k: ("", ""))
    fenster.format._sichere()
    fenster.format._lies_ein()
    assert fenster.settings.profiles == vorher


def test_gespeichertes_ist_gueltiges_json(fenster):
    _tippe(_oeffne(fenster, "Brief").name, "Anschreiben")
    from fleech.usersettings import UserSettings
    assert json.dumps(UserSettings.load(fenster.pfad).profiles.items)
    assert "Anschreiben" in [p["name"] for p in UserSettings.load(fenster.pfad).profiles.items]
