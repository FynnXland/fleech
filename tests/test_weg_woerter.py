"""Station Wörter: Listen ändern sich sofort, umkehrbar, und beide Orte sagen dasselbe.

Ob jedes Feld eine Bedienung hat, prüft `test_einstellungen_bedienbar.py`, die Größen
`test_fenstergroessen.py`.
"""

import gc
import time
import weakref

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QMessageBox

from fleech.kontext import KontextSpeicher
from fleech.ui.weg.ausserdem import Ausserdem
from fleech.ui.weg.eingabe import Eingabe
from fleech.ui.weg.listenquelle import Bausteinquelle, Listenquelle
from fleech.ui.weg.wort import Auswahl
from fleech.ui.weg.wortliste import KURZ
from fleech.usersettings import OutputSettings, UserSettings
from uihelpers import make_main_window

WOERTER = ["# Projekte", "Kubernetes", "gitt hab => GitHub", "halb =>"]


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    f, panel, _store, settings, gemeldet = make_main_window(tmp_path, monkeypatch)
    f.gemeldet = gemeldet
    settings.output.dictionary[:] = WOERTER
    settings.output.dictionary_usage["github"] = 44
    f.show_page("woerter")
    yield f
    f.hide()


def _satz(fenster, schluessel) -> str:
    return fenster.woerter._saetze[schluessel].vorgelesen()


def _texte(liste) -> list[str]:
    m = liste.liste.modell
    return [m.data(m.index(i), Qt.AccessibleTextRole) for i in range(m.rowCount())]


def _waehle(fenster, name, wert):
    wort = next(w for w in fenster.woerter.findChildren(Auswahl) if w.name == name)
    wort.setze(wert)
    wort.gewaehlt.emit(wert)


# -- Quelle, ohne Fenster ---------------------------------------------------------------------


def test_quelle_liest_und_schreibt_die_alten_zeilen():
    o = OutputSettings()
    o.dictionary[:] = WOERTER
    q = Listenquelle(o)
    assert [(z.links, z.rechts, z.stumm) for z in q.zeilen()] == [
        ("", "# Projekte", True), ("", "Kubernetes", False), ("gitt hab", "GitHub", False),
        ("", "halb =>", True)]
    regeln = o.dictionary
    q.merke("  fliech ", " Fleech  App")
    q.merke("", "Kubernetes Cluster", 1)
    assert regeln == ["# Projekte", "Kubernetes Cluster", "gitt hab => GitHub", "halb =>",
                      "fliech => Fleech App"]


def test_quelle_lehnt_ab_was_die_liste_verfaelschen_wuerde():
    o = OutputSettings()
    o.dictionary[:] = WOERTER
    q = Listenquelle(o)
    assert q.pruefe("", "kubernetes")                    # steht schon da
    assert not q.pruefe("", "kubernetes", ausser=1)      # sich selbst darf man ändern
    assert q.pruefe("a => b", "c") and q.pruefe("", "a => b") and q.pruefe("", "# Notiz")
    assert q.pruefe("etwas", "")
    assert not q.pruefe("kuber netes", "Kubernetes")


def test_zweite_ersetzung_fuer_dasselbe_wort_wird_abgelehnt():
    """Es wirkt nur die erste, die zweite stünde nutzlos da."""
    from fleech.dictionary import apply_dictionary, parse_dictionary

    o = OutputSettings()
    o.dictionary[:] = ["klot => Claude", "klot => Klotz", "# klopp => Notiz"]
    assert apply_dictionary("klot", parse_dictionary(o.dictionary)[1]) == "Claude"
    q = Listenquelle(o)
    assert "„Claude“" in q.pruefe(" KLOT ", "Klotz GmbH")
    assert not q.pruefe("klopp", "Klopper")              # Notizen zählen nicht
    # Schon gespeicherte Doppelte bleiben, wie sie sind, und lassen sich ändern.
    assert not q.pruefe("klot", "Claude Code", ausser=0)
    assert not q.pruefe("klot", "Klotzig", ausser=1)
    assert q.pruefe("klot", "Neu")
    assert o.dictionary == ["klot => Claude", "klot => Klotz", "# klopp => Notiz"]


def test_bausteine_behalten_zeilenumbrueche_in_beide_richtungen():
    from fleech.textbausteine import lies

    o = OutputSettings()
    q = Bausteinquelle(o)
    q.merke("Baustein Gruß", "Viele Grüße\nAlex => Beispiel")
    assert o.textbausteine == ["Baustein Gruß => Viele Grüße\\nAlex => Beispiel"]
    zeile = q.zeilen()[0]
    assert (zeile.links, zeile.rechts) == ("Baustein Gruß", "Viele Grüße\nAlex => Beispiel")
    assert lies(o.textbausteine) == [("Baustein Gruß", "Viele Grüße\nAlex => Beispiel")]
    assert q.pruefe("baustein gruß", "anderer Text")     # nur das erste Kürzel würde wirken


# -- Liste ----------------------------------------------------------------------------------------


def test_neueste_zuerst_mit_zaehler_und_stummen_zeilen(fenster):
    assert _texte(fenster.woerter.woerter) == [
        "halb =>, unvollständig, wirkt nicht", "„gitt hab“ wird „GitHub“, 44-mal geschrieben",
        "Kubernetes", "# Projekte, Notiz, wirkt nicht"]


def test_eintragen_speichert_sofort(fenster):
    neu = fenster.woerter.woerter.neu
    assert not neu.merken.isEnabled()
    neu.rechts.setText("Fleech")
    neu.links.setText("fliech")
    QTest.keyClick(neu.links, Qt.Key_Return)
    assert UserSettings.load().output.dictionary[-1] == "fliech => Fleech"
    assert "dictionary" in fenster.gemeldet
    assert neu.rechts.text() == "" and _texte(fenster.woerter.woerter)[0].startswith("„fliech“")


def test_doppeltes_wird_gesagt_statt_still_verschluckt(fenster):
    neu = fenster.woerter.woerter.neu
    neu.rechts.setText("kubernetes")
    neu.merken.click()
    assert neu.hinweis.text() == "Das steht schon in der Liste." and not neu.hinweis.isHidden()
    assert neu.rechts.text() == "kubernetes"             # nichts Getipptes geht verloren
    assert fenster.settings.output.dictionary == WOERTER
    neu.rechts.setText("kubernetes 2")
    assert neu.hinweis.isHidden()


def test_aendern_entfernen_und_mehrfach_zurueck(fenster, qapp):
    liste = fenster.woerter.woerter
    liste._oeffne(2)
    assert liste._formular.links.text() == "gitt hab"
    liste._formular.links.setText("git hab")
    liste._formular.merken.click()
    stand = ["# Projekte", "Kubernetes", "git hab => GitHub", "halb =>"]
    assert fenster.settings.output.dictionary == stand
    liste.entferne(2)
    liste.entferne(0)
    assert UserSettings.load().output.dictionary == ["Kubernetes", "halb =>"]
    assert _texte(liste)[-1].startswith("„# Projekte“ entfernt.")
    liste.nimm_zurueck()
    liste.nimm_zurueck()
    assert UserSettings.load().output.dictionary == stand
    assert not any("entfernt" in t for t in _texte(liste))
    liste.nimm_zurueck()                                 # nichts mehr da: kein Fehler


def test_rueckgaengig_verfaellt_wenn_sich_die_liste_anders_aendert(fenster):
    liste = fenster.woerter.woerter
    liste.entferne(0)
    liste.neu.rechts.setText("Neues")
    liste.neu.merken.click()
    assert not any("entfernt" in t for t in _texte(liste)) and not liste._geloescht


def test_letzten_eintrag_entfernen_und_zurueck(fenster):
    fenster.settings.output.textbausteine[:] = ["Baustein A => Text"]
    liste = fenster.woerter.bausteine
    fenster.show()
    liste.refresh()
    liste.entferne(0)
    assert len(_texte(liste)) == 1 and "Enter macht das rückgängig" in _texte(liste)[0]
    liste.nimm_zurueck()
    assert _texte(liste) == ["„Baustein A“ wird „Text“"]
    liste.entferne(0)
    fenster.show_page("home")                            # Seite verlassen: endgültig
    fenster.show_page("woerter")
    assert liste.liste.isHidden() and liste._hinweis.text() == "Noch keine Textbausteine."


def _im_bild(fenster, ansicht, reihe) -> bool:
    r = ansicht.visualRect(ansicht.modell.index(reihe))
    fach = fenster.woerter.rollbereich.viewport()
    oben = ansicht.viewport().mapTo(fach, r.topLeft()).y()
    return oben >= 0 and oben + r.height() <= fach.height()


def test_rueckgaengig_steht_wo_die_zeile_war(fenster, qapp):
    """800 Einträge, weit unten einen entfernen: Die Zeile „Rückgängig“ ist im Bild, und
    ringsum bleibt alles auf den Punkt stehen."""
    woerter = [f"falsch{i} => Begriff{i}" for i in range(800)]
    fenster.settings.output.dictionary[:] = woerter
    fenster.resize(1120, 780)
    fenster.show()
    liste, rollen = fenster.woerter.woerter, fenster.woerter.rollbereich.verticalScrollBar()
    ansicht = liste.liste
    liste.refresh()
    liste.mehr.click()
    qapp.processEvents()
    rollen.setValue(20000)
    qapp.processEvents()
    fach, stand = fenster.woerter.rollbereich.viewport(), rollen.value()
    punkt = ansicht.viewport().mapFrom(fach, QPoint(300, fach.height() // 2))
    reihe = ansicht.indexAt(punkt).row()
    kreuz = ansicht.kreuz(ansicht.visualRect(ansicht.modell.index(reihe))).center()
    nachbarn = _texte(liste)[reihe - 3:reihe] + _texte(liste)[reihe + 1:reihe + 4]
    QTest.mouseClick(ansicht.viewport(), Qt.LeftButton, pos=kreuz)
    qapp.processEvents()
    assert len(fenster.settings.output.dictionary) == 799
    assert rollen.value() == stand and _im_bild(fenster, ansicht, reihe)
    assert "entfernt" in _texte(liste)[reihe]
    assert _texte(liste)[reihe - 3:reihe] + _texte(liste)[reihe + 1:reihe + 4] == nachbarn
    QTest.mouseClick(ansicht.viewport(), Qt.LeftButton, pos=kreuz)   # hastiger zweiter Klick
    assert len(fenster.settings.output.dictionary) == 799
    QTest.mouseClick(ansicht.viewport(), Qt.LeftButton, pos=QPoint(60, kreuz.y()))
    qapp.processEvents()
    assert fenster.settings.output.dictionary == woerter
    assert rollen.value() == stand and _im_bild(fenster, ansicht, reihe)


def test_mit_tasten_mehrere_entfernen_und_zurueckholen(fenster, qapp):
    woerter = [f"Begriff{i}" for i in range(60)]
    fenster.settings.output.dictionary[:] = woerter
    fenster.show()
    liste, ansicht = fenster.woerter.woerter, fenster.woerter.woerter.liste
    liste.refresh()
    liste.mehr.click()
    qapp.processEvents()
    ansicht.setFocus()
    for _ in range(20):
        QTest.keyClick(ansicht, Qt.Key_Down)
    for _ in range(3):                                   # Entf, Entf, Entf nimmt drei
        QTest.keyClick(ansicht, Qt.Key_Delete)
        qapp.processEvents()
        assert _im_bild(fenster, ansicht, ansicht.currentIndex().row())
    assert len(fenster.settings.output.dictionary) == 57
    QTest.keyClick(ansicht, Qt.Key_Up)                   # auf „… entfernt. Rückgängig“
    QTest.keyClick(ansicht, Qt.Key_Return)
    assert len(fenster.settings.output.dictionary) == 58
    fenster.woerter.rollbereich.verticalScrollBar().setValue(0)
    QTest.keyClick(ansicht, Qt.Key_Z, Qt.ControlModifier)
    qapp.processEvents()
    assert _im_bild(fenster, ansicht, ansicht.currentIndex().row())   # Strg+Z zeigt, was kam
    QTest.keyClick(ansicht, Qt.Key_Z, Qt.ControlModifier)
    assert fenster.settings.output.dictionary == woerter


def test_gekuerzte_liste_verrutscht_beim_entfernen_nicht(fenster, qapp):
    fenster.settings.output.dictionary[:] = [f"Begriff{i}" for i in range(KURZ + 1)]
    liste = fenster.woerter.woerter
    liste.refresh()
    hoehe = liste.liste.height()
    liste.entferne(4)
    assert liste.liste.height() == hoehe and not liste.suche.isHidden()
    assert liste.liste.modell.rowCount() == KURZ


def test_maus_und_tastatur(fenster, qapp):
    fenster.resize(1120, 780)
    fenster.show()
    fenster.activateWindow()
    liste = fenster.woerter.woerter
    ansicht = liste.liste
    fenster.woerter.zeige_teil(liste)
    qapp.processEvents()
    ansicht.setFocus()
    QTest.keyClick(ansicht, Qt.Key_Down)                 # „gitt hab“
    QTest.keyClick(ansicht, Qt.Key_Return)
    assert liste._formular is not None and fenster.focusWidget() is liste._formular.rechts
    QTest.keyClick(liste._formular.rechts, Qt.Key_Escape)
    assert liste._formular is None and fenster.focusWidget() is ansicht
    QTest.keyClick(ansicht, Qt.Key_Delete)
    assert "gitt hab => GitHub" not in fenster.settings.output.dictionary
    QTest.keyClick(ansicht, Qt.Key_Z, Qt.ControlModifier)
    assert fenster.settings.output.dictionary == WOERTER
    qapp.processEvents()
    r = ansicht.visualRect(ansicht.modell.index(0))
    QTest.mouseClick(ansicht.viewport(), Qt.LeftButton, pos=ansicht.kreuz(r).center())
    assert fenster.settings.output.dictionary == WOERTER[:-1]
    qapp.processEvents()
    QTest.mouseClick(ansicht.viewport(), Qt.LeftButton, pos=QPoint(60, 36 + 18))
    assert liste._formular.stelle == 2


def test_als_text_bearbeiten_behaelt_alles(fenster):
    liste = fenster.woerter.woerter
    liste.text.click()
    feld = liste._textfeld.feld
    assert feld.toPlainText().splitlines() == WOERTER
    assert liste.liste.isHidden() and liste.neu.isHidden()
    assert fenster.settings.output.dictionary == WOERTER  # Ansehen ändert nichts
    feld.setPlainText("Eins\nZwei => Drei")
    fenster.show_page("home")                            # Verlassen schreibt fest
    assert UserSettings.load().output.dictionary == ["Eins", "Zwei => Drei"]
    fenster.show_page("woerter")
    liste.text.click()
    assert _texte(liste) == ["„Zwei“ wird „Drei“", "Eins"]


def test_hunderte_eintraege_bleiben_fluessig(fenster, qapp):
    fenster.settings.output.dictionary[:] = [f"falsch{i} => Begriff{i}" for i in range(1500)]
    fenster.show()
    liste = fenster.woerter.woerter
    start = time.perf_counter()
    liste.refresh()
    assert liste.liste.modell.rowCount() == KURZ and liste.mehr.text() == "Alle 1500 zeigen"
    liste.mehr.click()
    qapp.processEvents()
    fenster.grab()
    liste.suche.setText("begriff77")
    qapp.processEvents()
    assert liste.liste.modell.rowCount() == 11
    assert time.perf_counter() - start < 1.5             # gemessen: rund 0,05 s
    liste.entferne(77)                                   # Stelle in der Liste, nicht im Treffer
    assert "falsch77 => Begriff77" not in fenster.settings.output.dictionary
    liste.suche.setText("gibt es nicht")
    assert liste._hinweis.text() == "Nichts gefunden."


def test_einsprechen_haengt_die_zeile_an(fenster, monkeypatch):
    from fleech.ui import dialogs

    gefragt, gehoert = [], ["gitter hub => GitHub"]

    class Probe:
        def __init__(self, begriff, probe_fn, _eltern):
            gefragt.append(begriff)
            assert probe_fn is fenster._dienst.wortprobe_fn
            self.vorschlag = gehoert[0]

        def exec(self):
            return True

        def deleteLater(self):
            pass

    monkeypatch.setattr(dialogs, "WortprobeDialog", Probe)
    fenster.woerter.woerter._oeffne(2)
    fenster.woerter.woerter._tat("einsprechen")
    assert gefragt == ["GitHub"]
    assert UserSettings.load().output.dictionary[-1] == "gitter hub => GitHub"
    # Sagt das Einsprechen etwas, das schon anders ersetzt wird, steht der Grund da.
    gehoert[0] = "gitt hab => Gitte"
    fenster.woerter._sprich_ein("Gitte")
    neu = fenster.woerter.woerter.neu
    assert "steht schon „GitHub“" in neu.hinweis.text() and neu.rechts.text() == "Gitte"
    assert UserSettings.load().output.dictionary[-1] == "gitter hub => GitHub"


# -- Gelerntes ------------------------------------------------------------------------------------------


@pytest.fixture
def speicher(fenster, tmp_path, monkeypatch):
    s = KontextSpeicher(tmp_path / "kontext.db")
    for _ in range(3):
        s.lerne("code.exe", "Beispielprojekt", "Wir nutzen PySide6")
    s.lerne("comet.exe", "", "PySide6 und der MCP-Server")
    fenster.woerter.gelernt.quelle._hole = lambda: s
    fenster.woerter.refresh()
    return s


def test_gelerntes_einzeln_vergessen_und_zurueck(fenster, speicher):
    liste = fenster.woerter.gelernt
    vorher = speicher.alle_begriffe()
    assert len(vorher) == 2 and "bisher 2" in _satz(fenster, "gedaechtnis")
    assert _texte(liste)[0].startswith("PySide6")        # das Häufigste oben
    liste.entferne(1)
    assert [b for b, _n in speicher.alle_begriffe()] == ["MCP-Server"]
    assert "bisher 1" in _satz(fenster, "gedaechtnis")
    liste.nimm_zurueck()
    assert speicher.alle_begriffe() == vorher


def test_alles_gelernte_vergessen_fragt_nach(fenster, speicher, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    fenster.woerter.alles_vergessen.click()
    assert len(speicher.alle_begriffe()) == 2
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    fenster.woerter.alles_vergessen.click()
    assert speicher.alle_begriffe() == [] and fenster.settings.output.dictionary == WOERTER


# -- Sätze --------------------------------------------------------------------------------------------------


def test_saetze_nennen_was_gilt(fenster):
    assert _satz(fenster, "sprache") == "Du sprichst Deutsch. Fleech erkennt das mit Whisper."
    assert "Rufwort Kimono führt" in _satz(fenster, "befehle")
    s = fenster.settings
    s.output.trigger_word, s.ki.anbieter = "Bonsai", "aus"
    fenster.woerter.refresh()
    assert _satz(fenster, "befehle").startswith("Nach dem Rufwort Bonsai führt")
    assert "abgeschaltet" in _satz(fenster, "befehle")
    s.advanced.stt_modell = "ein Modell von morgen"      # unbekannt: anzeigen und behalten
    fenster.woerter.refresh()
    fenster.woerter.commit()
    assert "ein Modell von morgen" in _satz(fenster, "sprache")
    assert s.advanced.stt_modell == "ein Modell von morgen"


def test_erkennung_waehlen_meldet_den_abschnitt_und_erklaert_nano(fenster):
    _waehle(fenster, "Spracherkennung", "nano")
    assert "stt_modell" in fenster.gemeldet
    assert "Nano kennt deine Wörter" in fenster.woerter.umfang.text()
    _waehle(fenster, "Spracherkennung", "standard")
    assert fenster.woerter.umfang.isHidden()
    fenster.woerter._saetze["grafikkarte"].findChild(QCheckBox).click()
    assert "stt_device" in fenster.gemeldet and not fenster.settings.advanced.prefer_gpu


def test_rufwort_schreiben_verwerfen_und_leeren(fenster, qapp):
    wort = fenster.woerter.findChild(Eingabe)
    o = fenster.settings.output
    for tippen, taste, erwartet, gezeigt in (
            ("Bonsai", Qt.Key_Return, "Bonsai", "Bonsai"),
            ("Verworfen", Qt.Key_Escape, "Bonsai", "Bonsai"),
            ("", Qt.Key_Return, "", "Kimono")):          # leer = das mitgelieferte Wort
        wort.click()
        wort._feld.setText(tippen)
        QTest.keyClick(wort._feld, taste)
        qapp.processEvents()
        assert UserSettings.load().output.trigger_word == o.trigger_word == erwartet
        assert f"Rufwort {gezeigt} führt" in _satz(fenster, "befehle")


def test_oeffnen_aendert_nichts(fenster):
    from bedienprobe import flach

    vorher = flach(fenster.settings)
    for teil in fenster.woerter.findChildren(Ausserdem):
        teil.oeffne()
    fenster.woerter.refresh()
    fenster.show_page("home")
    assert flach(fenster.settings) == vorher


def test_tab_laeuft_in_lesefolge(fenster, qapp):
    fenster.settings.output.dictionary[:] = [f"Begriff {i}" for i in range(12)]
    fenster.show_page("woerter")
    fenster.show()
    for teil in fenster.woerter.findChildren(Ausserdem):
        teil.oeffne()
    fenster.woerter.woerter._oeffne(6)
    fenster.resize(1120, 780)
    qapp.processEvents()
    inhalt = fenster.woerter.rollbereich.widget()
    w = next(a for a in fenster.woerter.findChildren(Auswahl) if a.name == "Diktiersprache")
    orte = []
    while inhalt.isAncestorOf(w):
        if w.focusPolicy() & Qt.TabFocus and w.isEnabled() and w.isVisibleTo(inhalt) \
                and w.focusProxy() is None:
            ort = w.mapTo(inhalt, QPoint(0, 0))
            orte.append((ort.y(), ort.x(), w.accessibleName() or w.text()))
        w = w.nextInFocusChain()
    assert len(orte) > 20
    for a, b in zip(orte, orte[1:]):
        assert b[0] > a[0] - 40 and (b[0] > a[0] + 40 or b[1] > a[1] or b[0] > a[0]), (a, b)
    assert all(name for _y, _x, name in orte), orte


def test_station_stirbt_ohne_ringe(qapp, tmp_path, monkeypatch):
    from fleech.ui.weg.station_woerter import StationWoerter

    _f, panel, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    settings.output.dictionary[:] = WOERTER
    gc.collect()
    gc.disable()
    try:
        station = StationWoerter(settings, panel)
        station.woerter._oeffne(1)
        station.woerter._wechsle_ansicht()
        verweis = weakref.ref(station)
        del station
        assert verweis() is None
    finally:
        gc.enable()


def test_rufwort_vorgabe_kommt_aus_der_konfiguration(monkeypatch):
    import types

    from fleech.ui.weg.station_woerter import rufwort_vorgabe

    befehl = types.SimpleNamespace(command=types.SimpleNamespace(trigger_word="Ananas"))
    monkeypatch.setattr("fleech.config.load_config", lambda *_a, **_k: befehl)
    assert rufwort_vorgabe() == "Ananas"
    monkeypatch.setattr("fleech.config.load_config", lambda *_a, **_k: 1 / 0)
    assert rufwort_vorgabe() == "Kimono"                # unlesbar: die feste Vorgabe
