"""Die Suche in der Kopfzeile (Bauplan „Weg“, Schritt 7). Alle Diktate sind erfunden."""

import logging
import threading
import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QScrollArea

import fleech.i18n as i18n
from fleech.history import DictationRecord
from fleech.i18n import tr
from fleech.ui.weg import suche as suchmodul
from fleech.ui.weg.suchquelle import (
    DIKTATE, EINSTELLUNG, UMWEGE, WEITERE, WOERTER, ausschnitt, norm, rang, suche_diktate,
)
from fleech.ui.weg.verzeichnis import EINSTELLUNGEN
from uihelpers import make_main_window

JETZT = 1_790_000_000.0


@pytest.fixture(params=["de", "en"])
def sprache(request):
    i18n.setze(request.param)
    yield request.param


def _diktat(store, text, roh="", app="notizen.exe", ts=JETZT) -> int:
    return store.add(DictationRecord(ts=ts, raw=roh or text, cleaned=text, audio_seconds=3.0,
                                     app=app))


def _warte(bedingung, ms=20000) -> None:        # großzügig für ausgelastete Rechner
    ende = time.monotonic() + ms / 1000
    while not bedingung():
        assert time.monotonic() < ende, "kam nicht"
        QApplication.processEvents()
        time.sleep(0.002)


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    f, _panel, store, _settings, _ = make_main_window(tmp_path, monkeypatch)
    f.store = store
    f.resize(1120, 780)
    f.show()
    f.activateWindow()
    qapp.processEvents()
    yield f
    f.hide()


def _suche(f, text):
    """Tippen und warten, bis die Antwort dasteht."""
    s = f.suche
    s.schliesse()
    s.beginne()
    s.feld.setText(text)
    s._frage()
    _warte(lambda: s._stand and s._stand[0] == " ".join(text.split()) and s._stand[1] is not None)
    return s


def _treffer(s) -> list:
    return [z for z in s.liste.modell.zeilen if not isinstance(z, str)]


def _titel(s) -> list[str]:
    return [t.titel for t in _treffer(s)]


def _taste(f, taste, text="") -> None:
    ziel = f.focusWidget() or f
    QApplication.sendEvent(ziel, QKeyEvent(QEvent.KeyPress, taste, Qt.NoModifier, text))


# -- Vergleichen und Rang ----------------------------------------------------------------


def test_bindestrich_und_satzzeichen_muss_niemand_tippen():
    assert norm("Safe-Word (Befehle)") == "safeword befehle"
    for getippt in ("e-mail", "Email", "E-MAIL"):
        assert rang(norm(getippt), [norm("E-Mail")], "") == 0


def test_rang_name_vor_wortanfang_vor_irgendwo():
    namen = [norm("Lautstärke"), norm("Töne im Spiel")]
    assert rang(norm("Lautstärke"), namen, "") == 0
    assert rang(norm("laut"), namen, "") == 1
    assert rang(norm("spiel"), namen, "") == 2
    assert rang(norm("stärke"), namen, "") == 3
    assert rang(norm("är"), namen, "") is None         # zwei Buchstaben nur am Wortanfang
    assert rang(norm("töne laut"), namen, "") == 3
    assert rang(norm("töne leise"), namen, "") is None
    assert rang("", namen, "") is None


def test_ausschnitt_zeigt_die_fundstelle():
    lang = "Erst kommt sehr viel anderer Text. " * 6 + "Dann der Leuchtturm am Ende."
    assert "Leuchtturm" in ausschnitt(lang, "leuchtturm")
    assert ausschnitt(lang, "leuchtturm").startswith("… ")
    assert ausschnitt("Kurz\n\nund gut", "gut") == "Kurz und gut"


# -- Diktate -----------------------------------------------------------------------------


def test_diktate_im_text_im_rohtext_und_aus_der_app(fenster):
    st = fenster.store
    a = _diktat(st, "Der Leuchtturm steht.", ts=JETZT)
    b = _diktat(st, "Das Boot fährt.", roh="äh das boot am leuchtturm fährt", ts=JETZT + 1)
    c = _diktat(st, "Ganz etwas anderes.", app="leuchtturm.exe", ts=JETZT + 2)
    fund = suche_diktate(st, "leuchtturm", str)
    assert [t.ziel for t in fund.treffer] == [c, b, a] and fund.mehr == ()


def test_umlaute_unabhaengig_von_gross_und_klein(fenster):
    nummer = _diktat(fenster.store, "Übersicht bis morgen.")
    for getippt in ("übersicht", "Übersicht", "ÜBERSICHT"):
        assert [t.ziel for t in suche_diktate(fenster.store, getippt, str).treffer] == [nummer]


def test_mehr_treffer_als_platz_fuehren_in_den_verlauf(fenster):
    for i in range(DIKTATE + 2):
        _diktat(fenster.store, f"Birne {i}", app="obst.exe", ts=JETZT + i)
    _diktat(fenster.store, "Etwas anderes", ts=JETZT + 50)
    fenster.show_page("allgemein")
    s = _suche(fenster, "birne")
    assert _titel(s)[:DIKTATE + 1] == [f"Birne {i}" for i in range(6, 1, -1)] + [
        "Alle Diktate mit „birne“ zeigen"]
    s._oeffne(_treffer(s)[DIKTATE])
    assert fenster._stack.currentWidget() is fenster.home
    assert fenster.home.leiste.suchtext() == "birne" and len(fenster.home._treffer) == 7
    s = _suche(fenster, "obst")
    s._oeffne(next(t for t in _treffer(s) if t.titel == "Alle Diktate aus Obst zeigen"))
    assert fenster.home.leiste.app.wert() == "obst.exe" and not fenster.home.leiste.suchtext()
    assert len(fenster.home._treffer) == 7


def test_diktat_oeffnet_sich_im_verlauf(fenster):
    for i in range(3):
        _diktat(fenster.store, f"Apfel {i}", ts=JETZT + i)
    ziel = _treffer(_suche(fenster, "apfel 0"))[0]
    fenster.suche._oeffne(ziel)
    home = fenster.home
    assert home.gewaehlt == ziel.ziel and home.liste.eintrag(ziel.ziel).offen
    assert not home.leiste.aktiv()                       # geladen: kein Filter nötig
    assert home.liste.eintrag(ziel.ziel).hasFocus()


def test_altes_diktat_wird_gefiltert_statt_alles_nachzuladen(fenster):
    alt = _diktat(fenster.store, "Der alte Leuchtturm.", ts=JETZT - 9e6)
    for i in range(150):
        _diktat(fenster.store, f"Notiz {i}", ts=JETZT + i)
    fenster.show_page("allgemein")
    s = _suche(fenster, "leuchtturm")
    s._oeffne(_treffer(s)[0])
    assert fenster.home.gewaehlt == alt and fenster.home.leiste.suchtext() == "leuchtturm"
    assert len(fenster.home._treffer) == 1


# -- Einstellungen: jede ist zu finden, und der Sprung landet dort ------------------------------


def _sichtbar(f, teil) -> bool:
    """Steht es wirklich im Bild und nicht nur irgendwo auf der Rollseite?"""
    w = teil.parentWidget()
    while not isinstance(w, QScrollArea):
        w = w.parentWidget()
    ort = teil.mapTo(w.viewport(), QPoint(0, 0))
    return teil.isVisible() and 0 <= ort.y() < w.viewport().height() - 20


def _pruefe_sprung(f, schluessel, suchtext) -> None:
    station = EINSTELLUNGEN[schluessel].station
    QApplication.processEvents()
    QApplication.processEvents()
    seite = getattr(f, station)
    assert f._stack.currentWidget() is seite
    teil = seite.ziel(schluessel)
    assert _sichtbar(f, teil), f"{schluessel} nach „{suchtext}“ nicht im Bild"
    fokus = f.focusWidget()
    assert fokus is not None and seite.isAncestorOf(fokus) and fokus is not f.suche.feld
    # Im Satz selbst, oder direkt darunter, wenn der Satz nur erklärt.
    assert teil.isAncestorOf(fokus) or fokus.mapTo(seite, QPoint(0, 0)).y() > teil.mapTo(
        seite, QPoint(0, 0)).y(), f"Fokus nicht bei {schluessel}"


@pytest.mark.parametrize("station", ["stimme", "woerter", "format", "allgemein"])
def test_jede_einstellung_ist_zu_finden_und_der_sprung_landet_dort(fenster, sprache, station):
    assert {e.station for e in EINSTELLUNGEN.values()} <= {"stimme", "woerter", "format",
                                                           "allgemein"}
    wege = [(k, tr(name)) for k, e in EINSTELLUNGEN.items() if e.station == station
            for name in e.suche]
    assert {k for k, _name in wege} == {k for k, e in EINSTELLUNGEN.items()
                                        if e.station == station}, "ohne Namen findet sie niemand"
    for schluessel, name in wege:
        s = _suche(fenster, name)
        eigene = [t for t in _treffer(s) if t.art == "einstellung"]
        ziele = [t.ziel for t in eigene]
        erwartet = schluessel
        while erwartet in UMWEGE and erwartet in fenster.format._saetze and (
                fenster.format._saetze[erwartet].isHidden()):
            erwartet = UMWEGE[erwartet][0]
        assert erwartet in ziele, f"„{name}“ findet {schluessel} nicht, nur {ziele}"
        s._oeffne(eigene[ziele.index(erwartet)])
        _pruefe_sprung(fenster, erwartet, name)


def _saetze(fenster) -> dict:
    return {k: s for seite in fenster._satzseiten for k, s in seite._saetze.items()}


def test_jede_einstellung_ist_auch_ueber_ihren_satz_zu_finden(fenster, sprache):
    """„Neuer Name“ ist der Satz, wie er heute dasteht."""
    s = fenster.suche
    s.beginne()
    for schluessel, satz in _saetze(fenster).items():
        if satz.isHidden():
            continue
        gefunden = [t.ziel for _r, t in s._verzeichnis.einstellungen(satz.fuer_die_suche())]
        assert schluessel in gefunden, satz.fuer_die_suche()


@pytest.mark.parametrize("alt, neu, ziel", [
    ("Safe-Word", "Rufwort", "befehle"), ("Profil", "Format", "formate"),
    ("Hotkey", "Diktiertaste", "taste"), ("Overlay", "Pille", "pille"),
    ("Sound", "Töne", "toene"), ("Toast", "Benachrichtigungen", "banner"),
    ("API-Key", "API-Schlüssel", "wer_formt")])
def test_alter_und_neuer_name_fuehren_zum_selben_satz(fenster, alt, neu, ziel):
    for name in (alt, neu):
        s = _suche(fenster, name)
        s._zeige(*s._stand)
        s._alle = True
        s._zeige(*s._stand)
        assert ziel in [t.ziel for t in _treffer(s)], name


def test_englische_namen_in_der_englischen_oberflaeche(fenster):
    i18n.setze("en")
    for name, ziel in (("profile", "formate"), ("microphone", "mikrofon"),
                       ("dictionary", "woerter")):
        s = _suche(fenster, name)
        assert ziel in [t.ziel for t in _treffer(s)], name


def test_ueberschriften_beginnen_gross(fenster, sprache):
    _diktat(fenster.store, "Der Kompass zeigt nach Norden.")
    fenster.settings.output.dictionary[:] = ["Kompass"]
    fenster.settings.output.textbausteine[:] = ["kompass => Norden"]
    s = _suche(fenster, "kompass")
    titel = [z for z in s.liste.modell.zeilen if isinstance(z, str)]
    assert len(titel) == 3 and all(t[0].isupper() for t in titel)
    assert all(t.neben[:1].isupper() for t in _treffer(s) if t.art == "wort")


def test_frueherer_name_steht_am_rand(fenster):
    s = _suche(fenster, "safe-word")
    t = next(t for t in _treffer(s) if t.ziel == "befehle")
    assert "Rufwort" in t.titel and t.neben.startswith("Safe-Word") and "Wörter" in t.neben


def test_heisst_eine_einstellung_so_steht_sie_vor_den_diktaten(fenster):
    _diktat(fenster.store, "Das Mikrofon ist neu.")
    zeilen = _suche(fenster, "mikrofon").liste.modell.zeilen
    assert zeilen[0] == "Einstellungen" and zeilen[1].ziel == "mikrofon" and "Diktate" in zeilen
    _diktat(fenster.store, "Hinterher ist man klüger.")
    assert _suche(fenster, "hinterher").liste.modell.zeilen[0] == "Diktate"


def test_ausgeblendeter_satz_fuehrt_zur_wahl_davor(fenster):
    s = _suche(fenster, "API-Schlüssel")
    t = _treffer(s)[0]
    assert t.ziel == "wer_formt" and "Cloud-Anbieter" in t.titel
    fenster.settings.ki.anbieter = "openai"
    t = _treffer(_suche(fenster, "API-Schlüssel"))[0]
    assert t.ziel == "schluessel" and "hier eintragen" in t.titel


def test_umwege_und_weitere_kennen_nur_echte_einstellungen(fenster):
    assert set(WEITERE) <= set(EINSTELLUNGEN) and set(UMWEGE) <= set(EINSTELLUNGEN)
    ohne_satz = set(EINSTELLUNGEN) - set(_saetze(fenster))
    assert ohne_satz == {"formate", "schnellwechsel"}
    # Was je nach Wahl verschwindet, braucht einen Umweg, sonst landet der Sprung im Leeren.
    from fleech.llm.providers import ANBIETER

    versteckt = set()
    for a in ANBIETER:
        fenster.settings.ki.anbieter = a.id
        fenster.format.lies_neu()
        versteckt |= {k for k, s in _saetze(fenster).items() if s.isHidden()}
    fenster.settings.profiles.enabled = False
    fenster.format.refresh()
    versteckt |= {k for k, s in _saetze(fenster).items() if s.isHidden()}
    assert "format_wechseln" in versteckt
    assert versteckt <= set(UMWEGE), versteckt - set(UMWEGE)


def test_der_fokus_trifft_das_gesuchte_wort_im_satz(fenster):
    s = _suche(fenster, "Klangstil")
    s._oeffne(_treffer(s)[0])
    assert fenster.stimme._saetze["toene"].isAncestorOf(fenster.focusWidget())
    s = _suche(fenster, "Lautstärke")
    s._oeffne(next(t for t in _treffer(s) if t.ziel == "toene"))
    assert "Lautstärke" in fenster.focusWidget().accessibleName()


def test_weitere_einstellungen_klappen_an_ort_und_stelle_auf(fenster):
    s = _suche(fenster, "ton")
    if not any(t.art == "weitere" for t in _treffer(s)):
        s = _suche(fenster, "die")
    vorher = _treffer(s)
    i = next(i for i, t in enumerate(vorher) if t.art == "weitere")
    assert i == EINSTELLUNG
    s.liste.waehle(s.liste.modell.zeilen.index(vorher[i]))
    QTest.keyClick(s.feld, Qt.Key_Return)
    assert len(_treffer(s)) > len(vorher) and not s.liste.isHidden()
    assert s.liste.aktuell() == _treffer(s)[EINSTELLUNG]       # weiter, wo man war


def test_suchen_und_springen_aendert_keine_einstellung(fenster):
    from dataclasses import asdict
    import copy

    vorher = copy.deepcopy(asdict(fenster.settings))
    for text in ("format", "api", "pille", "name", "ton", "e-mail"):
        s = _suche(fenster, text)
        for t in _treffer(s):
            if t.art in ("einstellung", "format"):
                s = _suche(fenster, text)
                s._oeffne(t)
                QApplication.processEvents()
    fenster.show_page("home")
    assert asdict(fenster.settings) == vorher


# -- Formate, Wörter, Bausteine -----------------------------------------------------------------


def test_format_klappt_auf(fenster):
    fenster.settings.profiles.items.append(
        {"name": "Seefahrt", "apps": ["kompass.exe", "karte.exe :: Ostsee"]})
    profil = fenster.settings.profiles.items[-1]
    for getippt in ("seefahrt", "kompass", "ostsee"):
        fenster.show_page("home")
        s = _suche(fenster, getippt)
        t = next(t for t in _treffer(s) if t.art == "format")
        assert t.ziel is profil and t.titel == "Seefahrt in Kompass"
        s._oeffne(t)
        QApplication.processEvents()
        offen = fenster.format.formate.offene()
        assert offen.profil is profil and offen.kopf.hasFocus() and _sichtbar(fenster, offen.kopf)


def test_geloeschtes_format_fuehrt_zur_liste(fenster):
    s = _suche(fenster, "coding")
    t = next(t for t in _treffer(s) if t.art == "format")
    fenster.settings.profiles.items.remove(t.ziel)
    s._oeffne(t)
    assert fenster._stack.currentWidget() is fenster.format
    assert fenster.format.formate.offene() is None


def test_woerterbuch_und_bausteine(fenster):
    o = fenster.settings.output
    o.dictionary[:] = [f"Wort{i}" for i in range(40)] + ["kompas => Kompass"]
    o.textbausteine[:] = ["baustein gruß => Viele Grüße\\nvom Leuchtturm"]
    s = _suche(fenster, "kompas")
    t = next(t for t in _treffer(s) if t.art == "wort")
    assert t.titel == "„kompas“ wird „Kompass“"
    s._oeffne(t)
    QApplication.processEvents()
    liste = fenster.woerter.woerter.liste
    assert liste.hasFocus() and liste.modell.zeilen[liste.currentIndex().row()][0] == 40
    # Ganz unten in der Liste und trotzdem im Bild; kürzer als der Rest stand es vorher nicht da.
    s = _suche(fenster, "wort0")
    s._oeffne(next(t for t in _treffer(s) if t.art == "wort"))
    QApplication.processEvents()
    rolle = fenster.woerter.rollbereich
    y = liste.viewport().mapTo(rolle.viewport(), liste.visualRect(liste.currentIndex()).center()).y()
    assert liste.modell.zeilen[liste.currentIndex().row()][0] == 0
    assert 0 <= y < rolle.viewport().height()
    s = _suche(fenster, "leuchtturm")
    s._oeffne(next(t for t in _treffer(s) if t.art == "baustein"))
    QApplication.processEvents()
    assert fenster.woerter.bausteine.liste.hasFocus()


def test_viele_woerter_fuehren_zur_gefilterten_liste(fenster):
    fenster.settings.output.dictionary[:] = [f"Kompass{i}" for i in range(20)] + ["Boot"]
    s = _suche(fenster, "kompass")
    assert sum(t.art == "wort" for t in _treffer(s)) == WOERTER
    t = next(t for t in _treffer(s) if t.titel == "Alle 20 zeigen")
    s._oeffne(t)
    w = fenster.woerter.woerter
    assert w.suche.text() == "kompass" and w.liste.modell.rowCount() == 20


# -- Bedienen --------------------------------------------------------------------------------------


@pytest.mark.parametrize("folge", ["K", "F"])
@pytest.mark.parametrize("seite", ["home", "insights", "stimme", "woerter", "format", "allgemein",
                                   "settings", "profiles"])
def test_kuerzel_von_ueberall(fenster, seite, folge):
    fenster.show_page(seite)
    QApplication.processEvents()
    QTest.keySequence(fenster, f"Ctrl+{folge}")
    assert fenster.suche.feld.hasFocus() and not fenster.suche.liste.isHidden()


def test_kuerzel_auch_aus_einem_feld(fenster):
    fenster.home.leiste.suche.setFocus()
    QTest.keySequence(fenster.home.leiste.suche, "Ctrl+F")
    assert fenster.suche.feld.hasFocus()


def test_lostippen_nur_im_verlauf(fenster):
    _diktat(fenster.store, "Der Leuchtturm steht.")
    fenster.show_page("home")
    fenster.setFocus()
    _taste(fenster, Qt.Key_L, "l")
    assert fenster.suche.feld.hasFocus() and fenster.suche.feld.text() == "l"
    QTest.keyClicks(fenster.suche.feld, "eucht")
    assert fenster.suche.feld.text() == "leucht"        # nichts ging verloren
    fenster.suche.schliesse()
    # Auch aus der Liste heraus, denn dort tippt niemand.
    fenster.home.liste.eintrag(fenster.home.gewaehlt).setFocus()
    _taste(fenster, Qt.Key_Udiaeresis, "ü")
    assert fenster.suche.feld.text() == "ü"
    fenster.suche.schliesse()
    for seite in ("allgemein", "stimme", "format", "insights"):
        fenster.show_page(seite)
        fenster.setFocus()
        _taste(fenster, Qt.Key_L, "l")
        assert not fenster.suche.feld.text(), seite


def test_lostippen_nie_aus_einem_feld_oder_mit_strg(fenster):
    fenster.show_page("home")
    feld = fenster.home.leiste.suche
    feld.setFocus()
    QTest.keyClicks(feld, "ab")
    assert feld.text() == "ab" and not fenster.suche.feld.text()
    feld.setReadOnly(True)                               # nimmt Tasten nicht an, ist aber ein Feld
    _taste(fenster, Qt.Key_L, "l")
    assert not fenster.suche.feld.text()
    fenster.setFocus()
    for taste, text, dazu in ((Qt.Key_L, "\x0c", Qt.ControlModifier), (Qt.Key_L, "l", Qt.AltModifier),
                              (Qt.Key_Space, " ", Qt.NoModifier), (Qt.Key_Delete, "", Qt.NoModifier)):
        QApplication.sendEvent(fenster, QKeyEvent(QEvent.KeyPress, taste, dazu, text))
        assert not fenster.suche.feld.hasFocus()


def test_lostippen_nie_bei_offenem_menue(fenster):
    from PySide6.QtWidgets import QMenu

    fenster.show_page("home")
    fenster.setFocus()
    menue = QMenu(fenster)
    menue.addAction("eins")
    menue.popup(fenster.mapToGlobal(QPoint(50, 50)))
    assert not fenster.suche.tippe(QKeyEvent(QEvent.KeyPress, Qt.Key_L, Qt.NoModifier, "l"))
    menue.close()


def test_tastenaufnahme_behaelt_strg_k(fenster, monkeypatch):
    """Der Tastenfänger ist ein eigenes, modales Fenster: Kürzel des Hauptfensters ruhen."""
    from fleech.ui.hotkey_recorder import HotkeyRecorderDialog

    dialog = HotkeyRecorderDialog(fenster)
    assert dialog.isWindow()
    dialog.setModal(True)
    dialog.show()
    QApplication.processEvents()
    QTest.keySequence(dialog, "Ctrl+K")
    assert not fenster.suche.feld.hasFocus() and fenster.suche.liste.isHidden()
    dialog.reject()


def test_nur_mit_der_tastatur(fenster):
    for i in range(3):
        _diktat(fenster.store, f"Apfel {i}", ts=JETZT + i)
    fenster.show_page("allgemein")
    QTest.keySequence(fenster, "Ctrl+K")
    QTest.keyClicks(fenster.suche.feld, "apfel")
    s = fenster.suche
    _warte(lambda: s._stand and s._stand[0] == "apfel" and s._stand[1])
    assert s.liste.aktuell().titel == "Apfel 2"
    for taste, titel in ((Qt.Key_Down, "Apfel 1"), (Qt.Key_Down, "Apfel 0"),
                         (Qt.Key_Down, "Apfel 0"), (Qt.Key_Up, "Apfel 1"),
                         (Qt.Key_PageUp, "Apfel 2"), (Qt.Key_Up, "Apfel 2"),
                         (Qt.Key_PageDown, "Apfel 0")):
        QTest.keyClick(s.feld, taste)
        assert s.liste.aktuell().titel == titel
    assert s.feld.hasFocus()
    QTest.keyClick(s.feld, Qt.Key_Return)
    assert fenster._stack.currentWidget() is fenster.home and s.liste.isHidden()
    assert fenster.home._daten(fenster.home.gewaehlt)["cleaned"] == "Apfel 0"
    assert not s.feld.text()


def test_pfeile_ueberspringen_ueberschriften(fenster):
    _diktat(fenster.store, "Das Mikrofon ist neu.")
    s = _suche(fenster, "mikrofon")
    n = len(_treffer(s))
    gesehen = [s.liste.aktuell()]
    for _ in range(n + 2):
        QTest.keyClick(s.feld, Qt.Key_Down)
        assert not isinstance(s.liste.aktuell(), str)
        if s.liste.aktuell() != gesehen[-1]:
            gesehen.append(s.liste.aktuell())
    assert len(gesehen) == n


def test_enter_in_der_tipp_pause_oeffnet_das_getippte(fenster):
    _diktat(fenster.store, "Apfel", ts=JETZT + 5)
    ziel = _diktat(fenster.store, "Birne")
    s = _suche(fenster, "apfel")
    s.feld.setText("birne")
    QTest.keyClick(s.feld, Qt.Key_Return)              # Treffer von „apfel“ stehen noch da
    _warte(lambda: s.liste.isHidden())
    assert fenster.home.gewaehlt == ziel


def test_esc_geht_an_die_vorige_stelle_zurueck(fenster):
    fenster.show_page("stimme")
    QApplication.processEvents()
    wort = fenster.stimme.mikrofon
    wort.setFocus()
    rolle = fenster.stimme.rollbereich.verticalScrollBar().value()
    QTest.keySequence(fenster, "Ctrl+K")
    QTest.keyClicks(fenster.suche.feld, "ton")
    QTest.keyClick(fenster.suche.feld, Qt.Key_Escape)
    assert wort.hasFocus() and fenster._stack.currentWidget() is fenster.stimme
    assert fenster.stimme.rollbereich.verticalScrollBar().value() == rolle
    assert fenster.suche.liste.isHidden() and not fenster.suche.feld.text()


def test_esc_ohne_vorige_stelle_und_wenn_sie_weg_ist(fenster):
    s = fenster.suche
    if fenster.focusWidget():
        fenster.focusWidget().clearFocus()
    s.beginne()
    s.schliesse()
    assert not s.feld.hasFocus()
    kurz = QLineEdit(fenster.centralWidget())
    kurz.show()
    kurz.setFocus()
    s.beginne()
    assert s._vorher is kurz
    import shiboken6

    shiboken6.delete(kurz)
    s.schliesse()                                       # kein Absturz
    assert not s.feld.hasFocus()


def test_klick_daneben_und_tab_schliessen(fenster):
    s = _suche(fenster, "ton")
    QTest.mouseClick(s.liste.liste.viewport(), Qt.LeftButton, pos=QPoint(20, 5))   # Überschrift
    assert not s.liste.isHidden()
    QTest.mouseClick(fenster.fuss, Qt.LeftButton, pos=QPoint(300, 5))
    assert s.liste.isHidden() and not s.feld.text()
    s = _suche(fenster, "ton")
    QTest.keyClick(s.feld, Qt.Key_Tab)
    assert s.liste.isHidden() and not s.feld.hasFocus()


def test_klick_auf_einen_treffer(fenster):
    s = _suche(fenster, "mikrofon")
    reihe = s.liste.modell.index(1)
    QTest.mouseClick(s.liste.liste.viewport(), Qt.LeftButton,
                     pos=s.liste.liste.visualRect(reihe).center())
    assert fenster._stack.currentWidget() is fenster.stimme


def test_leerstand_ohne_text_und_ohne_treffer(fenster):
    s = fenster.suche
    s.beginne()
    assert "Mikrofon" in s.liste.hinweis.text() and not s.liste.hinweis.isHidden()
    s = _suche(fenster, "gibtesnicht")
    assert "„gibtesnicht“" in s.liste.hinweis.text() and s.liste.liste.isHidden()
    QTest.keyClick(s.feld, Qt.Key_Return)              # nichts zu öffnen, nichts passiert
    assert not s.liste.isHidden()
    fenster.settings.general.save_history = False
    assert "Verlauf ist ausgeschaltet" in _suche(fenster, "gibtesnicht").liste.hinweis.text()


def test_feld_nimmt_beim_oeffnen_nicht_den_fokus(fenster):
    assert not fenster.suche.feld.hasFocus() and fenster.suche.liste.isHidden()


def test_fenster_im_tray_vergisst_den_suchtext(fenster):
    s = _suche(fenster, "geheimnis")
    fenster.hide()
    QApplication.processEvents()
    assert not s.feld.text() and s.liste.isHidden() and s._stand is None


# -- Tempo und Geheimhaltung ----------------------------------------------------------------------


def test_tippen_wartet_nie_auf_den_verlauf(fenster, monkeypatch):
    """Solange der Verlauf liest, stehen Einstellungen schon da; Veraltetes verfällt."""
    frei, gefragt = threading.Event(), []

    def zaeh(store, text, _wann):
        gefragt.append(text)
        frei.wait(5)
        return suchmodul.Diktatfund([suchmodul_treffer(text)])

    def suchmodul_treffer(text):
        from fleech.ui.weg.suchquelle import Treffer

        return Treffer("diktat", f"Diktat {text}", "", 1, filter=("text", text))

    monkeypatch.setattr(suchmodul, "suche_diktate", zaeh)
    s = fenster.suche
    s.beginne()
    for text in ("m", "mi", "mikro", "mikrofon"):
        s.feld.setText(text)
        anfang = time.perf_counter()
        s._frage()
        assert time.perf_counter() - anfang < 2          # der Verlauf bräuchte 5 s
    _warte(lambda: s._stand and s._stand[0] == "mikrofon")
    assert s._stand[1] is None and "durchsucht" in s.liste.hinweis.text()
    assert any(t.ziel == "mikrofon" for t in _treffer(s))
    frei.set()
    _warte(lambda: s._stand[1] is not None)
    assert "Diktat mikrofon" in _titel(s) and "Diktat m" not in _titel(s)
    assert gefragt == ["m", "mikrofon"]                 # Zwischenstände werden übersprungen


def test_gescheiterte_suche_legt_die_naechste_nicht_lahm(fenster, monkeypatch, caplog):
    def kaputt(*_):
        raise ValueError("zwiebelturmuhr")

    with monkeypatch.context() as m:
        m.setattr(suchmodul, "suche_diktate", kaputt)
        s = _suche(fenster, "gibtesnicht")
        assert "ließ sich nicht lesen" in s.liste.hinweis.text()     # nicht „nichts gefunden“
        s = _suche(fenster, "mikrofon")                              # der Rest bleibt
        assert any(t.ziel == "mikrofon" for t in _treffer(s))
        assert "ließ sich nicht lesen" in s.liste.hinweis.text() and not s.liste.hinweis.isHidden()
    _diktat(fenster.store, "Der Leuchtturm steht.")
    assert "Der Leuchtturm steht." in _titel(_suche(fenster, "leuchtturm"))
    assert "zwiebelturmuhr" not in caplog.text


def test_unlesbarer_verlauf_ist_nicht_dasselbe_wie_nichts_gefunden(fenster, tmp_path):
    heil = fenster.store.path
    fenster.store.path = tmp_path / "gibt" / "es" / "nicht.db"
    assert "ließ sich nicht lesen" in _suche(fenster, "gibtesnicht").liste.hinweis.text()
    assert fenster.store.search("gibtesnicht") == []        # die Liste im Verlauf wie bisher
    fenster.store.path = heil
    assert "Nichts gefunden" in _suche(fenster, "gibtesnicht").liste.hinweis.text()


def test_antwort_nach_dem_schliessen_verhallt(fenster, monkeypatch):
    frei = threading.Event()
    monkeypatch.setattr(suchmodul, "suche_diktate",
                        lambda *_: frei.wait(5) and suchmodul.Diktatfund([]))
    s = fenster.suche
    s.beginne()
    s.feld.setText("x")
    s._frage()
    s.schliesse()
    frei.set()
    _warte(lambda: not s._bote.laeuft)
    assert s.liste.isHidden() and s._stand is None


def test_suchbegriff_steht_in_keinem_protokoll_und_keiner_datei(fenster, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    begriff = "zwiebelturmuhr"
    _diktat(fenster.store, "Die Glocke läutet.")
    s = _suche(fenster, begriff)
    s.schliesse()
    fenster.store.path = tmp_path / "gibt" / "es" / "nicht.db"      # auch wenn die Suche scheitert
    _suche(fenster, begriff).schliesse()
    fenster.settings.save(tmp_path / "s.json")
    from tresorhelfer import lies_text

    assert begriff not in caplog.text and begriff not in lies_text(tmp_path / "s.json")
    assert begriff not in repr(vars(s))


def test_abbau_ohne_zyklen_und_alle_filter_ab(fenster):
    s = _suche(fenster, "ton")
    s.schliesse()
    assert s._verzeichnis is None and s.liste.modell.rowCount() == 0


# -- Formate ausgeschaltet ---------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Brief", "Schnellwechsel", "Format wechseln"])
def test_die_suche_sagt_dass_formate_aus_sind(fenster, text):
    """Statt zu etwas zu springen, das gerade nicht dasteht, führt sie zum Schalter."""
    p = fenster.settings.profiles
    p.items[:] = [{"name": "Standard", "default": True, "apps": []},
                  {"name": "Brief", "apps": ["Word.exe"]}, {"name": "Liste", "apps": []}]
    p.enabled = False
    s = _suche(fenster, text)
    t = _treffer(s)[0]
    assert t.ziel == "formate_an" and "schalte" in t.titel, t
    s._oeffne(t)
    assert fenster.focusWidget() is fenster.format._saetze["formate_an"].kasten()
    p.enabled = True
    assert _treffer(_suche(fenster, text))[0].ziel != "formate_an"


def test_ruhende_formate_ueberschwemmen_die_suche_nicht(fenster):
    fenster.settings.profiles.enabled = False
    titel = [t.titel for t in _treffer(_suche(fenster, "profil"))]
    assert titel and not any("ruht" in t for t in titel)


def test_format_das_inzwischen_ruht_fuehrt_zum_schalter(fenster):
    profil = next(p for p in fenster.settings.profiles.items if not p.get("default"))
    fenster.settings.profiles.enabled = False
    fenster.show_page("format")
    fenster.format.zeige_format(profil)
    assert fenster.focusWidget() is fenster.format._saetze["formate_an"].kasten()
