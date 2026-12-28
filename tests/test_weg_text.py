"""Station Text: Diktate lesen, finden, verbessern, löschen — alles, was der Verlauf kann."""

import datetime as dt
import time

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QEnterEvent, QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

import textproben
from fleech.history import DictationRecord, HistoryStore
from fleech.ui.weg.eintrag import Eintrag, app_name, masse, wohin
from fleech.ui.weg.einzelheiten import aenderung, angaben
from fleech.ui.weg.station_text import SCHUB, StationText, geaenderte_stellen
from fleech.ui.weg.worttext import Worttext, ersetze_stelle, stellen
from fleech.usersettings import UserSettings


@pytest.fixture
def store(tmp_path):
    return HistoryStore(tmp_path / "h.db")


class _Rahmen(QWidget):
    """Das Hauptfenster in klein: oben ein Rahmen, darunter die Seite."""

    def __init__(self, seite, breite, hoehe, rahmen):
        super().__init__()
        self.seite = seite
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, rahmen, 0, 0)
        lay.addWidget(seite)
        self.resize(breite, hoehe)


def _baue(store, breite=1120, hoehe=780, rahmen=220, **kw):
    seite = StationText(UserSettings(), store, **kw)
    seite.rahmen = _Rahmen(seite, breite, hoehe, rahmen)
    seite.refresh()
    seite.rahmen.grab()
    return seite


@pytest.fixture
def seite(qapp, store):
    nummern = textproben.fuelle(store)
    s = _baue(store)
    s.nummern = nummern
    yield s
    s.rahmen.hide()


@pytest.fixture
def gezeigt(seite, qapp):
    """Dieselbe Seite in einem gezeigten Fenster: für Fokus und Tastatur."""
    seite.rahmen.show()
    seite.rahmen.activateWindow()
    qapp.processEvents()
    return seite


def _offen(s) -> Eintrag:
    offene = [e for e in s.liste.eintraege() if e.offen]
    assert len(offene) == 1 and offene[0].nummer == s.gewaehlt
    return offene[0]


def _diktat(store, text, vor_sekunden=0.0, **kw):
    return store.add(DictationRecord(ts=time.time() - vor_sekunden, raw=kw.pop("raw", text),
                                     cleaned=text, audio_seconds=2.0, **kw))


# -- Verlaufsspeicher -----------------------------------------------------------------------

def _zeile(store, nummer):
    with store._connect() as con:
        return con.execute("SELECT * FROM dictations WHERE id = ?", (nummer,)).fetchone()


def test_text_aendern_laesst_den_rohtext_stehen_und_geht_zurueck(store):
    nummer = _diktat(store, "Das Metabasis läuft.", raw="ähm das metabasis läuft")
    vorher = _zeile(store, nummer)
    assert store.setze_text(nummer, "Das neue Metabase läuft.") == "Das Metabasis läuft."
    eintrag = store.recent()[0]
    assert eintrag["cleaned"] == "Das neue Metabase läuft." and eintrag["words"] == 4
    assert store.raw_text(nummer) == "ähm das metabasis läuft"
    store.setze_text(nummer, "Das Metabasis läuft.")
    assert _zeile(store, nummer) == vorher


def test_text_eines_unbekannten_diktats_aendert_nichts(store):
    assert store.setze_text(99, "x") is None and store.recent() == []


# -- Wörter im Text ----------------------------------------------------------------------------

def test_stellen_kennen_das_wort_ohne_satzzeichen():
    text = "„Hallo“, C++ und geht's – ja (Karte)."
    assert [s.kern for s in stellen(text)] == ["Hallo", "C++", "und", "geht's", "", "ja", "Karte"]
    assert len(stellen(text)) == len(text.split())
    assert ersetze_stelle(text, 6, "Skizze") == "„Hallo“, C++ und geht's – ja (Skizze)."


def test_geaenderte_stellen_sehen_auch_grossschreibung():
    assert geaenderte_stellen("auf github liegt", "auf GitHub liegt") == {1}
    assert geaenderte_stellen("nimm Claude heute", "nimm Claude Code heute") == {2}


def _worttext(text, breite=400):
    w = Worttext("Text", 12, 24)
    w.setze(text)
    w.resize(breite, w.heightForWidth(breite))
    w.grab()
    w.gemeldet = []
    w.wort_gewaehlt.connect(lambda n, t: w.gemeldet.append((n, t)))
    return w


def _mitte(w, nummer) -> QPoint:
    c = w._cursor(nummer)
    ende = w.cursorRect(c)
    c.setPosition(c.anchor())
    return (w.cursorRect(c).center() + ende.center()) / 2


def test_klick_meldet_das_wort_auch_hinter_einem_emoji(qapp):
    """Qt zählt ein Emoji als zwei Zeichen, Python als eins."""
    w = _worttext("Klasse 🎉🎉 gemacht, danke")
    QTest.mouseClick(w.viewport(), Qt.LeftButton, pos=_mitte(w, 2))
    assert w.gemeldet == [(2, "gemacht")]


def test_markieren_ist_kein_klick(qapp):
    w = _worttext("eins zwei drei vier")
    QTest.mousePress(w.viewport(), Qt.LeftButton, pos=_mitte(w, 0))
    QTest.mouseMove(w.viewport(), _mitte(w, 2))
    QTest.mouseRelease(w.viewport(), Qt.LeftButton, pos=_mitte(w, 2))
    assert not w.gemeldet


def test_diktiertes_html_bleibt_text(qapp):
    w = _worttext("Nimm <b>fett</b> & <script>")
    assert w.toPlainText() == "Nimm <b>fett</b> & <script>" == w.text()


def test_pfeile_wandern_von_wort_zu_wort_und_enter_meldet(qapp):
    w = _worttext("• eins zwei drei\n\nvier fünf", breite=600)
    w.setFocus()
    w.focusInEvent(QFocusEvent(QEvent.FocusIn))
    assert w.zeiger() == 1                       # das Aufzählungszeichen ist kein Wort
    QTest.keyClick(w, Qt.Key_Right)
    assert w.zeiger() == 2
    QTest.keyClick(w, Qt.Key_Down)               # über die Leerzeile hinweg
    assert w.zeiger() == 5
    QTest.keyClick(w, Qt.Key_Up)
    assert w.zeiger() == 2
    QTest.keyClick(w, Qt.Key_End)
    QTest.keyClick(w, Qt.Key_Return)
    assert w.gemeldet == [(5, "fünf")]


def test_pfeil_runter_trifft_auch_hinter_aufzaehlungszeichen(qapp):
    w = _worttext("• eins\n• zwei\n\n• drei", breite=600)
    w._zeiger = 1
    for ziel in (3, 5, 5):
        QTest.keyClick(w, Qt.Key_Down)
        assert w.zeiger() == ziel
    for ziel in (3, 1, 1):
        QTest.keyClick(w, Qt.Key_Up)
        assert w.zeiger() == ziel


def test_hoehe_stimmt_schon_vor_dem_ersten_anzeigen(qapp):
    """Das Feld brach beim Messen auf seine alte Breite um; darunter klaffte ein Loch."""
    text = "ein paar Wörter mehr als in eine Zeile passen " * 3
    w = Worttext("Text", 12, 24)
    w.setze(text)
    vorher = w.heightForWidth(700)
    w.resize(700, vorher)
    w.grab()
    assert w.heightForWidth(700) == vorher < 5 * 24


# -- Liste und Auswahl ----------------------------------------------------------------------------

def test_neuestes_diktat_ist_offen_und_folgt_nach(seite, store):
    assert seite.gewaehlt == seite.nummern[0] and _offen(seite).text.text() == textproben.TEXT
    neu = _diktat(store, "Neu.", -5)
    seite.refresh()
    assert _offen(seite).nummer == neu


def test_eine_aeltere_auswahl_bleibt_beim_naechsten_diktat(seite, store):
    alt = seite.nummern[2]
    seite.waehle(alt)
    _diktat(store, "Neu.", -5)
    seite.refresh()
    assert _offen(seite).nummer == alt


def test_die_auswahl_wird_gemeldet_mit_dem_eintrag_aus_recent(seite, store):
    gemeldet = []
    seite.diktat_gewaehlt.connect(gemeldet.append)
    seite.refresh()
    assert gemeldet == []                        # nichts Neues, nichts zu melden
    seite.waehle(seite.nummern[1])
    assert gemeldet == [store.recent()[1]]
    store.clear()
    seite.refresh()
    assert gemeldet[-1] is None and seite.gewaehlt == 0


def test_klick_oeffnet_an_ort_und_stelle(seite):
    ziel = seite.liste.eintrag(seite.nummern[3])
    balken = seite.liste.verticalScrollBar()
    vorher = ziel.y() - balken.value()
    QTest.mouseClick(ziel, Qt.LeftButton, pos=QPoint(200, 10))
    assert _offen(seite) is ziel
    # Darüber ging ein hohes Diktat zu: Das angeklickte darf nicht wegspringen.
    assert balken.value() == 0 or ziel.y() - balken.value() <= vorher


def test_waehle_laedt_bis_zum_gesuchten_diktat_nach(qapp, store):
    nummern = textproben.fuelle(store, 130, ton=False)
    s = _baue(store)
    assert len(s.liste.eintraege()) == SCHUB
    assert s.waehle(nummern[120]) and _offen(s).nummer == nummern[120]
    assert not s.waehle(4711)


def test_nachladen_bringt_jedes_diktat_genau_einmal(qapp, store):
    """Auch wenn mehrere Diktate denselben Zeitpunkt tragen."""
    ts = time.time() - 60
    for i in range(130):
        store.add(DictationRecord(ts=ts - (i // 7), raw="r", cleaned=f"Nr {i}",
                                  audio_seconds=1.0))
    s = _baue(store)
    while s._lade_mehr():
        pass
    nummern = [e.nummer for e in s.liste.eintraege()]
    assert len(nummern) == len(set(nummern)) == 130 and s._alles_da


def test_neuzeichnen_behaelt_die_eintraege_und_die_stelle(qapp, store):
    textproben.fuelle(store, 60, ton=False)
    s = _baue(store)
    s.waehle(s._treffer[5]["id"])
    alt = s.liste.eintraege()
    balken = s.liste.verticalScrollBar()
    balken.setValue(900)
    oben, abstand = s.liste.anker()
    _diktat(store, "Neu.", -5)
    s.refresh()
    assert s.liste.eintraege()[1:20] == alt[:19]
    assert s.liste.anker() == (oben, abstand)


def test_tageskoepfe_stehen_nur_ueber_aelteren_tagen(qapp, store):
    mittag = dt.datetime.combine(dt.date.today(), dt.time(0, 0, 30)).timestamp()
    for her in (0, 86400, 5 * 86400):
        store.add(DictationRecord(ts=mittag - her, raw="r", cleaned="Text.", audio_seconds=1.0))
    s = _baue(store)
    koepfe = [w.text() for w in s.liste._reihe if isinstance(w, QLabel)]
    assert koepfe[0] == "Gestern" and len(koepfe) == 2 and "Heute" not in koepfe


# -- Kopieren, Menü, Anhören -------------------------------------------------------------------------

def test_strg_c_und_knopf_kopieren_und_quittieren(seite, zwischenablage):
    e = _offen(seite)
    QTest.keyClick(e, Qt.Key_C, Qt.ControlModifier)
    assert zwischenablage == [textproben.TEXT] and e.knoepfe["kopieren"].quittung() == "Kopiert"
    e.knoepfe["roh"].click()
    assert zwischenablage[-1] == textproben.ROH


def test_markierter_teil_wird_allein_kopiert(seite, zwischenablage):
    text = _offen(seite).text
    text.setTextCursor(text._cursor(5))
    QTest.keyClick(text, Qt.Key_C, Qt.ControlModifier)
    assert zwischenablage == ["Metabasis"]


def test_kopieren_auf_einem_zugeklappten_diktat_oeffnet_es_nicht(seite, zwischenablage):
    zu = seite.liste.eintrag(seite.nummern[1])
    zu.enterEvent(QEnterEvent(QPoint(5, 5), QPoint(5, 5), QPoint(5, 5)))
    zu._schnell.click()
    assert zwischenablage[0].startswith("Rückruf") and not zu.offen


def test_menue_bietet_alles_an(seite):
    menu = seite._baue_eintrag_menue(seite.nummern[0])
    texte = [a.text() for a in menu.actions() if a.text()]
    assert texte == ["Neu formen als …", "Text kopieren", "Rohtext kopieren", "Anhören",
                     "Mehr", "Löschen"]
    ohne_ton = seite._baue_eintrag_menue(seite.nummern[5])
    assert "Anhören" not in [a.text() for a in ohne_ton.actions()]


def test_anhoeren_nur_mit_aufnahme(seite, monkeypatch):
    gespielt = []
    monkeypatch.setattr(seite.wiedergabe, "umschalten", gespielt.append)
    e = _offen(seite)
    e.knoepfe["ton"].click()
    assert gespielt == [seite.nummern[0]]
    seite.wiedergabe.geaendert.emit(seite.nummern[0])
    assert e.knoepfe["ton"].text() == "Anhalten"
    seite.waehle(seite.nummern[5])
    assert _offen(seite).knoepfe["ton"].isHidden()


def test_neu_formen_zeigt_erst_das_fenster_und_gibt_dann_den_rohtext_weiter(qapp, store):
    nummer = textproben.fuelle(store, 1)[0]
    auftraege = []
    s = _baue(store, on_reprocess=lambda *a: auftraege.append(
        (a, s._nachbearbeitung_dialog.isVisible())))
    menu = s._formen_menue(nummer, s._menue())
    next(a for a in menu.actions() if a.text() == "E-Mail").trigger()
    assert auftraege == [((textproben.ROH, "email", "E-Mail"), True)]
    s.melde_nachbearbeitung("Fertig.", "")
    s._nachbearbeitung_dialog.close()


def test_ohne_rohtext_wird_nicht_neu_geformt_aber_es_steht_da_warum(qapp, store):
    nummer = _diktat(store, "Text", raw="")
    auftraege = []
    s = _baue(store, on_reprocess=lambda *a: auftraege.append(a))
    s._forme_neu(nummer, "email", "E-Mail")
    assert not auftraege and s._nachbearbeitung_dialog is not None
    s._nachbearbeitung_dialog.close()


# -- Einzelheiten ---------------------------------------------------------------------------------------

def test_mehr_zeigt_was_dahinter_steckt(seite, store):
    e = _offen(seite)
    e.knoepfe["mehr"].click()
    gesprochen = e.einzelheiten.gesprochen
    assert gesprochen.text() == textproben.ROH and len(gesprochen._weg) == 5
    texte = " | ".join(w.text() for w in e.einzelheiten.findChildren(QLabel))
    for teil in ("Vielen Dank.", "5 gestrichen, 1 geändert", "0,73 s", "gemma4:e2b",
                 "large-v3-turbo", "Neue Nachricht", "0:14 gesprochen"):
        assert teil in texte, teil
    # Neben dem gesprochenen Text sind Fleechs Änderungen im fertigen markiert.
    assert [e.text._stellen[n].kern for n in e.text.marken()] == ["schicke"]
    assert not e.einzelheiten.ki.isHidden()
    seite.schritt(1)
    assert _offen(seite).einzelheiten is not None        # bleibt beim Blättern offen
    _offen(seite).knoepfe["mehr"].click()
    assert _offen(seite).einzelheiten is None and not _offen(seite).text.marken()


def test_angaben_ohne_wissen_bleiben_weg():
    eintrag = {"id": 1, "cleaned": "Gut.", "words": 1}
    assert angaben(eintrag, "", []) == [("Umfang", "1 Wort")]
    assert aenderung("Das ist gut", "das ist gut.") == ""


def test_grund_steht_am_eintrag_und_im_offenen_diktat(seite):
    from fleech.ui.weg.eintrag import Warnung

    zu = seite.liste.eintrag(seite.nummern[2])
    assert "KI zu langsam" in zu.accessibleName()
    seite.waehle(seite.nummern[2])
    assert "KI zu langsam" in zu.findChild(Warnung).text


def test_wohin_nennt_format_und_app():
    assert wohin({"profile": "Standard", "app": "Code.exe"}) == ("Standard", "Code")
    assert wohin({"mode": "email", "app": ""}) == ("E-Mail", "")
    assert app_name("thunderbird.exe") == "Thunderbird"


# -- Suchen, filtern, sichern ----------------------------------------------------------------------------

def test_suche_und_leere_treffer(seite):
    seite.leiste.suche.setText("metabasis")
    assert [e.nummer for e in seite.liste.eintraege()] == [seite.nummern[0]]
    seite.leiste.suche.setText("gibtesnicht")
    leer = seite.liste._fuss
    assert not seite.liste.eintraege() and "gibtesnicht" in leer.texte[0].text()
    leer.knopf.click()
    assert len(seite.liste.eintraege()) == len(seite.nummern) and not seite.leiste.aktiv()


def test_suche_wartet_eine_tipp_pause_ab(gezeigt):
    gemeldet = []
    gezeigt.leiste.geaendert.connect(lambda: gemeldet.append(1))
    for text in ("t", "te", "tex"):
        gezeigt.leiste.suche.setText(text)
    assert not gemeldet and gezeigt.leiste._pause.isActive()
    gezeigt.rahmen.hide()                 # wegblättern verschluckt die Eingabe nicht
    assert gemeldet == [1]


def test_app_und_zeitraum_wirken_zusammen(seite):
    werte = [o[0] for o in seite.leiste.app._optionen]
    assert werte[0] == "" and "thunderbird.exe" in werte
    seite.leiste.app.setze("thunderbird.exe")
    seite.leiste.app.gewaehlt.emit("thunderbird.exe")
    assert {e.eintrag["app"] for e in seite.liste.eintraege()} == {"thunderbird.exe"}
    assert len(seite.liste.eintraege()) == 2
    seite.leiste.zeitraum.setze("day")
    seite._gefiltert()
    assert len(seite.liste.eintraege()) <= 1


def test_nur_heute_beginnt_um_mitternacht(seite):
    seite.leiste.zeitraum.setze("day")
    assert dt.datetime.fromtimestamp(seite.leiste.von()).time() == dt.time(0, 0)
    assert seite.leiste.satz.vorgelesen() == "Zeigt nur heute aus allen Apps"


def test_sichern_nimmt_was_der_satz_nennt_nicht_nur_geladenes(qapp, store, tmp_path):
    textproben.fuelle(store, 70, ton=False)
    s = _baue(store)
    assert len(s.liste.eintraege()) == SCHUB and len(s._alle_gezeigten()) == 70
    s.leiste.suche.setText("Metabasis")
    datei = tmp_path / "verlauf.md"
    assert s._schreibe_markdown(datei, s._alle_gezeigten())
    text = datei.read_text(encoding="utf-8")
    assert text.count("Metabasis") == 8 and "Steuerbüro" not in text
    assert "unverschlüsselt" in s.leiste.sichern_knopf.toolTip()


# -- Leerstände -------------------------------------------------------------------------------------------

def test_leerer_und_ausgeschalteter_verlauf(qapp, store):
    gerufen = []
    s = _baue(store, on_aufbewahren=lambda: gerufen.append(1))
    assert "Hier landet" in s.liste._fuss.texte[0].text() and s.liste._fuss.knopf.isHidden()
    s.settings.general.save_history = False
    s.refresh()
    assert "ausgeschaltet" in s.liste._fuss.texte[0].text()
    s.liste._fuss.knopf.click()
    s.leiste.aufbewahren_knopf.click()
    assert gerufen == [1, 1]


def test_bestand_steht_am_ende(seite):
    assert "9 Diktate" in seite.liste._fuss.text()
    assert seite.liste._fuss.height() >= 50
    seite.settings.general.save_history = False
    seite.refresh()
    assert "nicht aufbewahrt" in seite.liste._fuss.text()


def test_ohne_ziel_gibt_es_keinen_knopf_zum_aufbewahren(seite):
    assert seite.leiste.aufbewahren_knopf.isHidden()


# -- Löschen ------------------------------------------------------------------------------------------------

def test_nach_dem_loeschen_rueckt_der_nachbar_nach(seite):
    seite.waehle(seite.nummern[1])
    seite.loesche(seite.nummern[1])
    assert seite.gewaehlt == seite.nummern[2]
    seite.waehle(seite.nummern[-1])
    seite.loesche(seite.nummern[-1])
    assert seite.gewaehlt == seite.nummern[-2]


def test_geloeschtes_kommt_am_stueck_zurueck(seite, store):
    vorher = store.recent()
    for n in seite.nummern[:3]:
        seite.loesche(n)
    assert "3 Diktate gelöscht" in seite._rueckgaengig._text.text()
    seite.nimm_zurueck()
    assert store.recent() == vorher and not seite._rueckgaengig.offen()


def test_wegblaettern_verwirft_das_rueckgaengig(gezeigt, store):
    gezeigt.loesche(gezeigt.nummern[0])
    gezeigt.rahmen.hide()
    assert not gezeigt._zurueck and not gezeigt._rueckgaengig.offen()
    gezeigt.nimm_zurueck()
    assert len(store.recent()) == len(gezeigt.nummern) - 1


def test_fokus_nach_dem_loeschen_bleibt_in_der_liste(gezeigt, qapp):
    _offen(gezeigt).setFocus()
    for _ in range(2):
        QTest.keyClick(gezeigt.rahmen.focusWidget(), Qt.Key_Delete)
        qapp.processEvents()
        assert gezeigt.rahmen.focusWidget() is _offen(gezeigt)
    _offen(gezeigt).knoepfe["loeschen"].setFocus()
    _offen(gezeigt).knoepfe["loeschen"].click()
    assert gezeigt.rahmen.focusWidget() is _offen(gezeigt)


def test_pfeiltasten_blaettern_mit_fokus(gezeigt):
    _offen(gezeigt).setFocus()
    QTest.keyClick(gezeigt.rahmen.focusWidget(), Qt.Key_Down)
    assert gezeigt.gewaehlt == gezeigt.nummern[1]
    assert gezeigt.rahmen.focusWidget() is _offen(gezeigt)
    QTest.keyClick(gezeigt.rahmen.focusWidget(), Qt.Key_Up)
    QTest.keyClick(gezeigt.rahmen.focusWidget(), Qt.Key_Up)      # oben ist Schluss
    assert gezeigt.gewaehlt == gezeigt.nummern[0]


def test_tab_haelt_nur_am_offenen_diktat(seite):
    halte = [e for e in seite.liste.eintraege() if e.focusPolicy() & Qt.TabFocus]
    assert halte == [_offen(seite)]


# -- Wort verbessern -----------------------------------------------------------------------------------------

@pytest.fixture
def lernend(qapp, store):
    """Seite mit einem Wörterbuch, das nur eine Liste ist."""
    nummern = textproben.fuelle(store)
    regeln, geaendert = [], []

    def merke(falsch, richtig):
        regeln.append((falsch, richtig))
        return lambda: regeln.remove((falsch, richtig))

    s = _baue(store, on_regel=merke, on_change=lambda: geaendert.append(1))
    s.nummern, s.regeln, s.geaendert = nummern, regeln, geaendert
    return s


def _verbessere(s, stelle, richtig):
    e = _offen(s)
    e.text._melde(stelle)
    e.besser.feld.setText(richtig)
    return e


def test_merken_aendert_text_und_woerterbuch_und_geht_zurueck(lernend, store):
    e = _verbessere(lernend, 5, "Metabase")
    assert "ab jetzt immer „Metabase“" in e.besser.hinweis.text()
    e.besser.feld.returnPressed.emit()
    assert lernend.regeln == [("Metabasis", "Metabase")]
    assert "aus Metabase ist" in store.recent()[0]["cleaned"]
    assert store.raw_text(e.nummer) == textproben.ROH
    assert e.besser is None and e.text.marken() == {5} and lernend.geaendert
    lernend.nimm_zurueck()
    assert lernend.regeln == [] and store.recent()[0]["cleaned"] == textproben.TEXT
    assert not e.text.marken()


def test_nur_an_dieser_stelle_legt_keine_regel_an(lernend, store):
    nummer = _diktat(store, "Die Karte und die Mappe.", -5)
    lernend.refresh()
    _verbessere(lernend, 3, "eine").besser.hier.click()
    assert store.recent()[0]["cleaned"] == "Die Karte und eine Mappe."
    assert lernend.regeln == [] and lernend.gewaehlt == nummer


def test_ein_allerweltswort_wird_nicht_aus_versehen_zur_regel(qapp, store):
    for i in range(12):
        _diktat(store, f"Das ist die Nummer {i}.", i * 60)
    regeln = []
    s = _baue(store, on_regel=lambda *a: regeln.append(a))
    e = _verbessere(s, 2, "eine")
    assert "11 anderen Diktaten" in e.besser.hinweis.text()
    e.besser.feld.returnPressed.emit()               # Enter nimmt die Hauptaktion
    assert regeln == [] and store.recent()[0]["cleaned"] == "Das ist eine Nummer 0."


def test_ohne_woerterbuch_gilt_es_nur_hier(seite):
    e = _verbessere(seite, 5, "Metabase")
    assert e.besser.merken.isHidden() and e.besser.hier.art == "haupt"


def test_unveraendert_oder_leer_laesst_sich_nichts_merken(lernend):
    e = _verbessere(lernend, 5, "Metabasis")
    assert not e.besser.merken.isEnabled()
    e.besser.feld.setText("  ")
    assert not e.besser.merken.isEnabled() and not e.besser.hier.isEnabled()
    e.besser.feld.setText("a => b")
    assert not e.besser.merken.isEnabled()
    e.besser.feld.returnPressed.emit()
    assert lernend.regeln == []


def test_gescheitertes_speichern_steht_am_feld(lernend, store, monkeypatch):
    monkeypatch.setattr(store, "setze_text", lambda *_: None)
    e = _verbessere(lernend, 5, "Metabase")
    e.besser.merken.click()
    assert "nicht speichern" in e.besser.hinweis.text() and lernend.regeln == []


def test_ein_neues_diktat_unterbricht_keine_verbesserung(lernend, store):
    e = _verbessere(lernend, 5, "Meta")
    _diktat(store, "Kam dazwischen.", -5)
    lernend.refresh()
    assert _offen(lernend) is e and e.besser.feld.text() == "Meta"


def test_verbessern_und_loeschen_gehen_nacheinander_zurueck(lernend, store):
    _verbessere(lernend, 5, "Metabase").besser.merken.click()
    lernend.loesche(lernend.nummern[0])
    lernend.nimm_zurueck()
    assert "Metabase" in store.recent()[0]["cleaned"]
    assert "Gemerkt" in lernend._rueckgaengig._text.text()
    lernend.nimm_zurueck()
    assert store.recent()[0]["cleaned"] == textproben.TEXT and lernend.regeln == []


def test_nach_dem_merken_steht_der_fokus_wieder_im_text(gezeigt, qapp):
    e = _offen(gezeigt)
    e.setFocus()
    QTest.keyClick(e, Qt.Key_Return)
    assert gezeigt.rahmen.focusWidget() is e.text
    QTest.keyClick(e.text, Qt.Key_Return)
    assert gezeigt.rahmen.focusWidget() is e.besser.feld
    QTest.keyClick(e.besser.feld, Qt.Key_Escape)
    assert e.besser is None and gezeigt.rahmen.focusWidget() is e.text
    QTest.keyClick(e.text, Qt.Key_Escape)
    assert gezeigt.rahmen.focusWidget() is e


# -- Größen ---------------------------------------------------------------------------------------------------

@pytest.fixture(params=["de", "en"])
def sprache(request):
    import fleech.i18n as i18n

    i18n.setze(request.param)
    return request.param


GROESSEN = [(720, 520, 130), (860, 600, 130), (959, 700, 180), (960, 700, 220),
            (1120, 780, 220), (1920, 1080, 220)]


def _ragt_heraus(wurzel) -> list[str]:
    funde = []
    for w in wurzel.findChildren(QWidget):
        if not w.isVisibleTo(wurzel) or w.width() <= 0 or w.parentWidget() is None:
            continue
        x = w.mapTo(wurzel, QPoint(0, 0)).x()
        if x < 0 or x + w.width() > wurzel.width():
            funde.append(f"{type(w).__name__} {x}+{w.width()}")
    return funde


@pytest.mark.parametrize("breite,hoehe,rahmen", GROESSEN)
def test_nichts_laeuft_ueber(qapp, store, sprache, breite, hoehe, rahmen):
    textproben.fuelle(store)
    lang = _diktat(store, "https://beispiel.test/" + "sehrlangerpfad/" * 20 + " Ende", -5,
                   app="EineAppMitAusgesprochenLangemNamen.exe", profile="Mein eigenes langes Format")
    s = _baue(store, breite, hoehe, rahmen, on_regel=lambda *_: None, on_aufbewahren=int)
    for nummer in (lang, s._treffer[1]["id"], s._treffer[3]["id"]):
        s.waehle(nummer)
        if _offen(s).einzelheiten is None:
            s._schalte_mehr(nummer)
        s._wort_gewaehlt(nummer, 0, _offen(s).text._stellen[0].kern)
        for _ in range(2):
            s.rahmen.grab()
            qapp.processEvents()
        assert s.rahmen.width() == breite
        assert not _ragt_heraus(s.rahmen), _ragt_heraus(s.rahmen)
        # Untereinander, ohne Überlappung und ohne Lücke
        teile = _offen(s)._teile
        for a, b in zip(teile, teile[1:]):
            assert 0 < b.y() - (a.y() + a.height()) <= 20
    reihe = s.liste._reihe
    assert all(b.y() == a.y() + a.height() for a, b in zip(reihe, reihe[1:]))
    lay = s.leiste.findChild(QHBoxLayout)
    felder = [lay.itemAt(i).widget() for i in range(lay.count()) if lay.itemAt(i).widget()]
    felder = [w for w in felder if not w.isHidden()]
    assert all(b.x() >= a.x() + a.width() for a, b in zip(felder, felder[1:]))


def test_drei_ganze_diktate_bei_kleinstem_fenster(qapp, store, sprache):
    """Kopf, Band und Fuß sind dort zusammen 130 px hoch."""
    textproben.fuelle(store)
    s = _baue(store, 720, 520, 130)
    dritter = s.liste.eintraege()[2]
    assert dritter.y() + dritter.height() <= s.liste.viewport().height()


def test_schmal_steht_die_app_ueber_dem_text():
    assert masse(959).schmal and not masse(960).schmal


def test_nichts_blitzt_auf(qapp, store):
    """Kein Teil wird sichtbar, bevor es im Fenster sitzt."""
    from test_kein_aufblitzen import _Fensterwache

    textproben.fuelle(store)
    wache = _Fensterwache()
    qapp.installEventFilter(wache)
    try:
        s = _baue(store, on_regel=lambda *_: None, on_aufbewahren=int)
        s._schalte_mehr(s.gewaehlt)
        s._wort_gewaehlt(s.gewaehlt, 5, "Metabasis")
        s.schritt(1)
        s.loesche(s.gewaehlt)
        s.leiste.suche.setText("gibtesnicht")
    finally:
        qapp.removeEventFilter(wache)
    assert not wache.funde, wache.funde
