"""Seite Allgemein: Sätze passen zum Wert, Löschen fragt, langsame Dinge halten nichts an.

Ob jedes Feld eine Bedienung hat, prüft `test_einstellungen_bedienbar.py`, die Größen
`test_fenstergroessen.py`.
"""

import gc
import time
import weakref

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QMessageBox

from fleech.history import DictationRecord
from fleech.speicherbedarf import Stand
from fleech.ui import autostart
from fleech.ui.weg import tempo
from fleech.ui.weg.ausserdem import Ausserdem
from fleech.ui.weg.wort import Auswahl
from fleech.usersettings import UserSettings
from uihelpers import make_main_window

TAG = 86400


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr("fleech.speicherbedarf.messe", lambda: Stand())
    f, panel, store, settings, gemeldet = make_main_window(tmp_path, monkeypatch)
    f.gemeldet, f.store = gemeldet, store
    f.show_page("allgemein")
    yield f
    f.hide()


def _satz(fenster, schluessel) -> str:
    return fenster.allgemein._saetze[schluessel].vorgelesen()


def _wort(fenster, name):
    return next(w for w in fenster.allgemein.findChildren(Auswahl) if w.name == name)


def _waehle(wort, wert):
    wort.setze(wert)
    wort.gewaehlt.emit(wert)


def _hake(fenster, schluessel):
    fenster.allgemein._saetze[schluessel].findChild(QCheckBox).click()


def _warte(qapp, bis):
    ende = time.monotonic() + 5
    while not bis() and time.monotonic() < ende:
        qapp.processEvents()
        time.sleep(0.005)
    assert bis()


# -- Sätze -----------------------------------------------------------------------------------


def test_vorgaben_lesen_sich_als_saetze(fenster):
    assert _satz(fenster, "oberflaeche") == "Fleech zeigt sich in der Systemsprache."
    assert _satz(fenster, "name") == "Unter Diktaten im Format „E-Mail“ steht: kein Name."
    assert _satz(fenster, "bereitschaft") == (
        "Nach einem Diktat bleibt die lokale KI 30 Minuten lang geladen.")
    assert _satz(fenster, "banner") == "Benachrichtigungen zeigt Fleech bei allem."
    assert "und 90 Tage aufheben" in _satz(fenster, "verlauf")
    assert _satz(fenster, "updates_quelle") == "Updates kommen von GitHub."


def test_unbekannte_werte_stehen_da_und_bleiben(fenster):
    s = fenster.settings
    s.general.verlauf_tage, s.general.ui_language = 45, "fr"
    s.advanced.llm_idle_unload_minutes, s.recording.undo_hotkey = 17, ""
    fenster.allgemein.refresh()
    fenster.show_page("home")
    fenster.show_page("allgemein")
    assert "und 45 Tage aufheben" in _satz(fenster, "verlauf")
    assert "17 Minuten lang" in _satz(fenster, "bereitschaft")
    assert "fr" in _satz(fenster, "oberflaeche")
    assert _satz(fenster, "rohtext") == "Taste für den wörtlichen Text: Taste wählen."
    s.advanced.llm_keep_warm = "off"
    fenster.allgemein.refresh()
    assert _satz(fenster, "bereitschaft").endswith("nicht geladen.")
    assert (s.general.verlauf_tage, s.general.ui_language, s.advanced.llm_idle_unload_minutes,
            s.advanced.llm_keep_warm) == (45, "fr", 17, "off")


def test_bereitschaft_nennt_beide_felder(fenster):
    a = fenster.settings.advanced
    wort = _wort(fenster, "Bereitschaft der KI")
    _waehle(wort, "always")
    assert (a.llm_keep_warm, a.llm_idle_unload_minutes) == ("always", 30)
    _waehle(wort, 10)
    assert (a.llm_keep_warm, a.llm_idle_unload_minutes) == ("smart", 10)
    assert fenster.gemeldet[-1] == "warmhold"


@pytest.mark.parametrize("anbieter,teil", [("ollama", ""), ("aus", "abgeschaltet"),
                                           ("openai", "Cloud")])
def test_bereitschaft_sagt_wenn_sie_nichts_bewirkt(fenster, anbieter, teil):
    fenster.settings.ki.anbieter = anbieter
    fenster.allgemein.refresh()
    feld = fenster.allgemein.ki_woanders
    assert teil in feld.text() and feld.isHidden() == (not teil)


def test_neustart_steht_nur_da_wenn_er_noetig_ist(fenster):
    seite = fenster.allgemein
    assert seite.neustart.isHidden()
    _waehle(_wort(fenster, "Sprache der Oberfläche"), "en")
    assert not seite.neustart.isHidden()
    seite._starte_neu()
    assert fenster.gemeldet[-1] == "neustart"
    _waehle(_wort(fenster, "Sprache der Oberfläche"), "de")
    assert seite.neustart.isHidden()


def test_autostart_meldet_wenn_windows_nicht_mitmacht(fenster, monkeypatch):
    geschrieben = []
    monkeypatch.setattr(autostart, "set_autostart", geschrieben.append)
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: False)
    _hake(fenster, "autostart")
    warnung = fenster.allgemein.autostart_warnung
    assert geschrieben == [True] and not warnung.isHidden() and "Antivirus" in warnung.text()
    assert UserSettings.load().general.autostart is True      # der Wunsch bleibt gemerkt
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: True)
    monkeypatch.setattr(autostart, "blocked_by_system", lambda: True)
    fenster.allgemein.refresh()
    assert "Task-Manager" in warnung.text()
    _hake(fenster, "autostart")
    assert geschrieben == [True, False] and warnung.isHidden()


# -- Deine Daten ------------------------------------------------------------------------------------


def _diktat(store, alter_tage):
    store.add(DictationRecord(ts=time.time() - alter_tage * TAG, raw="ein Satz",
                              cleaned="Ein Satz.", audio_seconds=1.0, app="probe.exe"))


def test_kuerzere_frist_fragt_wenn_dabei_etwas_verschwindet(fenster, monkeypatch):
    for alter in (5, 40, 60):
        _diktat(fenster.store, alter)
    gefragt = []
    antwort = [QMessageBox.No]
    monkeypatch.setattr(QMessageBox, "question",
                        lambda _w, _t, text: gefragt.append(text) or antwort[0])
    wort = fenster.allgemein.frist
    _waehle(wort, 30)
    assert "2 Diktate sind älter als 30 Tage" in gefragt[0]
    assert fenster.settings.general.verlauf_tage == 90 and wort.wert() == 90
    assert "datenschutz" not in fenster.gemeldet
    antwort[0] = QMessageBox.Yes
    _waehle(wort, 30)
    assert UserSettings.load().general.verlauf_tage == 30 and fenster.gemeldet[-1] == "datenschutz"


def test_laengere_frist_und_leerer_verlauf_fragen_nicht(fenster, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a: pytest.fail("fragt ohne Grund"))
    for tage in (30, 180, 0):
        _waehle(fenster.allgemein.frist, tage)
        assert fenster.settings.general.verlauf_tage == tage
    _diktat(fenster.store, 500)
    _waehle(fenster.allgemein.frist, 0)


def test_gezaehlt_wird_genau_was_aufbewahren_loescht(tmp_path):
    from fleech.history import HistoryStore

    store = HistoryStore(tmp_path / "h.db")
    jetzt = time.time()
    for alter in (1, 29.9, 30.1, 200):
        _diktat(store, alter)
    assert store.aelter_als(0) == 0
    vorher = store.aelter_als(30, jetzt)
    store.aufbewahrung_tage = 30
    assert vorher == store.aufbewahren(jetzt) == 2


def test_code_warnung_verschwindet_wenn_er_notiert_ist(fenster, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from fleech.ui import tresordialoge

    class Dialog(QDialog):
        def __init__(self, parent=None, on_notiert=None):
            super().__init__(parent)
            self._fertig = on_notiert

        def exec(self):
            self._fertig()

    monkeypatch.setattr(tresordialoge, "CodeDialog", Dialog)
    seite = fenster.allgemein
    assert not seite.code_offen.isHidden()
    seite._zeige_code()
    assert seite.code_offen.isHidden()
    assert UserSettings.load().general.wiederherstellung_notiert is True


def test_verlauf_und_aufnahmen_loeschen_nur_nach_rueckfrage(fenster, monkeypatch):
    import numpy as np

    from fleech.tonarchiv import TonArchiv

    gerufen = []
    fenster.settings_panel._on_clear_history = lambda: gerufen.append(1)   # fragt selbst nach
    fenster.allgemein.verlauf_weg.click()
    assert gerufen == [1]
    TonArchiv().speichere(1, np.zeros(1600, np.float32), 16000)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    fenster.allgemein.ton_weg.click()
    assert TonArchiv().bestand()[0] == 1 and fenster.allgemein.ton_bestand.text().startswith("1 ")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    fenster.allgemein.ton_weg.click()
    assert TonArchiv().bestand()[0] == 0
    assert fenster.allgemein.ton_bestand.text() == "Keine Aufnahmen gespeichert."


# -- Im Hintergrund -----------------------------------------------------------------------------------


def test_updatesuche_haelt_das_fenster_nicht_an(fenster, qapp, monkeypatch):
    import threading

    from fleech.ui import updates

    frei, geoeffnet = threading.Event(), []
    monkeypatch.setattr(updates, "check_for_updates",
                        lambda _q: frei.wait(5) and {"status": "update_available", "latest": "9.9.9"})
    fenster.settings_panel._test_hooks = {"open_update": lambda: geoeffnet.append(1)}
    seite = fenster.allgemein
    seite.suchknopf.click()
    assert seite.gefunden.text() == "Suche …" and not seite.suchknopf.isEnabled()
    frei.set()
    _warte(qapp, seite.suchknopf.isEnabled)
    assert "9.9.9" in seite.gefunden.text() and geoeffnet == [1]


def test_belegung_sagt_nichts_erfundenes():
    g = 1024 ** 3
    assert tempo.belegung_satz(Stand(g, 2 * g)).startswith("Der Grafikspeicher lässt sich hier")
    voll = tempo.belegung_satz(Stand(g, 2 * g, 2 * g, 3 * g, 12 * g))
    assert "2,0 GB für die Spracherkennung, 3,0 GB für die KI, von 12,0 GB." in voll
    assert "nicht messbar für die KI" in tempo.belegung_satz(Stand(g, g, g, None))


def test_belegung_wird_beim_zeigen_gemessen(fenster, qapp, monkeypatch):
    g = 1024 ** 3
    monkeypatch.setattr("fleech.speicherbedarf.messe", lambda: Stand(g, g, g, g, 8 * g))
    fenster.show()
    _warte(qapp, lambda: "von 8,0 GB" in fenster.allgemein.belegung.text())


# -- Wege --------------------------------------------------------------------------------------------------


def test_wege_von_und_zu_der_seite(fenster, qapp):
    fenster.resize(1120, 780)
    fenster.show()
    fenster._oeffne_datenschutz()                     # „Verlauf einschalten …“ im leeren Verlauf
    qapp.processEvents()
    seite = fenster.allgemein
    oben = seite.daten.mapTo(seite.rollbereich.viewport(), QPoint(0, 0)).y()
    assert fenster._stack.currentWidget() is seite and 0 <= oben < 40
    panel = fenster.settings_panel
    for tat, name in ((seite._zu_einstellungen, "Diktieren"), (seite._zu_formaten, "")):
        fenster.show_page("allgemein")
        tat()
        assert fenster._stack.currentWidget() is (panel if name else fenster.profiles)
        assert not name or panel.PAGES[panel._nav.currentRow()] == name


def test_beide_ansichten_zeigen_denselben_stand(fenster):
    panel = fenster.settings_panel
    _hake(fenster, "updates_pruefen")
    fenster.settings.general.display_name = "Alex Beispiel"
    fenster.show_page("settings")
    haken = panel._pages.widget(7).findChildren(QCheckBox)
    assert next(h for h in haken if h.accessibleName() == "Automatisch nach Updates suchen"
                or "Automatisch" in h.text()).isChecked() is False
    name = next(f for f in panel._pages.widget(7).findChildren(QLineEdit)
                if f.text() == "Alex Beispiel")
    name.setText("Kim Muster")
    fenster.show_page("allgemein")
    assert "Kim Muster" in _satz(fenster, "name")


def test_erneut_speichern_schreibt_keine_alten_textfelder(fenster):
    """Die alte Seite kennt noch den vorigen Namen; „Erneut versuchen“ darf ihn nicht
    zurückschreiben."""
    fenster.settings.general.display_name = "Alex Beispiel"
    fenster.settings.output.trigger_word = "Bonsai"
    fenster.allgemein._erneut()
    neu = UserSettings.load()
    assert (neu.general.display_name, neu.output.trigger_word) == ("Alex Beispiel", "Bonsai")


def test_ausgeblendetes_kommt_zurueck(fenster):
    from dataclasses import fields

    ui = fenster.settings.interface
    name = next(f.name for f in fields(ui) if "_show_" in f.name)
    setattr(ui, name, False)
    fenster.allgemein._blende_ein()
    assert getattr(ui, name) is True and "wieder eingeblendet" in fenster.allgemein.eingeblendet.text()


def test_oeffnen_aendert_nichts(fenster):
    from bedienprobe import flach

    vorher = flach(fenster.settings)
    for teil in fenster.allgemein.findChildren(Ausserdem):
        teil.oeffne()
    fenster.allgemein.refresh()
    fenster.show_page("home")
    assert flach(fenster.settings) == vorher


def test_tab_laeuft_in_lesefolge(fenster, qapp):
    fenster.show()
    for teil in fenster.allgemein.findChildren(Ausserdem):
        teil.oeffne()
    fenster.resize(1120, 780)
    qapp.processEvents()
    inhalt = fenster.allgemein.rollbereich.widget()
    w, orte = _wort(fenster, "Sprache der Oberfläche"), []
    while inhalt.isAncestorOf(w):
        if w.focusPolicy() & Qt.TabFocus and w.isEnabled() and w.isVisibleTo(inhalt):
            ort = w.mapTo(inhalt, w.rect().center())
            orte.append((ort.y(), ort.x(), w.accessibleName() or w.text()))
        w = w.nextInFocusChain()
    assert len(orte) > 22
    for a, b in zip(orte, orte[1:]):
        assert b[0] > a[0] + 12 or (abs(b[0] - a[0]) <= 12 and b[1] > a[1]), (a, b)
    assert all(name for _y, _x, name in orte), orte


def test_seite_stirbt_ohne_ringe(qapp, tmp_path, monkeypatch):
    from fleech.ui.weg.seite_allgemein import SeiteAllgemein

    _f, panel, store, settings, _ = make_main_window(tmp_path, monkeypatch)
    gc.collect()
    gc.disable()
    try:
        seite = SeiteAllgemein(settings, panel, store)
        verweis = weakref.ref(seite)
        del seite
        assert verweis() is None
    finally:
        gc.enable()
