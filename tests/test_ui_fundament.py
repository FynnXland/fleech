"""Fundament der Oberflaeche (6.6.3): ehrliche Speichermeldung, Loeschen mit
Rueckgaengig, verstaendliche Ollama-Fehler, gesperrte Knoepfe waehrend der
Arbeit, sichtbarer Tastaturfokus, benannte Felder.

Teil der Qt-Smoke-Tests (offscreen, siehe conftest.py).
"""

import pytest

pytest.importorskip("PySide6")

from uihelpers import make_main_window


# -- Speichern ---------------------------------------------------------------------

def test_save_meldet_erfolg_und_grund(tmp_path, monkeypatch):
    import fleech.einstellungsdatei as datei
    import fleech.usersettings as us

    s = us.UserSettings()
    assert s.save(tmp_path / "a.json") is True
    assert us.letzter_speicherfehler() is None

    def gesperrt(*_a, **_k):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(datei.os, "replace", gesperrt)
    assert s.save(tmp_path / "a.json") is False
    assert isinstance(us.letzter_speicherfehler(), PermissionError)


def test_speicherfehler_steht_im_fuss_und_erneut_versuchen_heilt(qapp, tmp_path, monkeypatch):
    """Bis 6.6.2 zeigte der Fuss „Gespeichert ✓", auch wenn nichts geschrieben war."""
    import fleech.einstellungsdatei as datei

    _w, panel, _st, _s, _c = make_main_window(tmp_path, monkeypatch)
    echt = datei.os.replace

    def gesperrt(*_a, **_k):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(datei.os, "replace", gesperrt)
    panel._changed("general")
    assert panel._fuss.zeigt_fehler()
    assert "gesperrt" in panel._fuss._fehler.text()
    assert not panel._fuss._erneut.isHidden()

    monkeypatch.setattr(datei.os, "replace", echt)
    panel._fuss._erneut.click()
    assert not panel._fuss.zeigt_fehler()
    assert panel._fuss._erneut.isHidden()


def test_fehlergrund_nach_art():
    import errno

    from fleech.ui.settings.fusszeile import fehlergrund

    assert "gesperrt" in fehlergrund(PermissionError())
    assert "Platz" in fehlergrund(OSError(errno.ENOSPC, "voll"))
    assert "schreiben" in fehlergrund(ValueError())


def test_verlassen_der_einstellungen_uebernimmt_offene_felder(qapp, tmp_path, monkeypatch):
    """Der Fuss verspricht „automatisch gespeichert" — auch ohne Enter im Feld."""
    from PySide6.QtWidgets import QLineEdit

    window, panel, _st, settings, _c = make_main_window(tmp_path, monkeypatch)
    window.show_page("settings")
    feld = next(le for le in panel.findChildren(QLineEdit)
                if le.placeholderText().startswith("leer = Windows"))
    feld.setText("Alex")
    assert settings.general.display_name == ""
    window.show_page("home")
    assert settings.general.display_name == "Alex"


# -- Profil loeschen mit Rueckgaengig -----------------------------------------------

def _profilseite(qapp, tmp_path, monkeypatch):
    window, _p, _st, settings, _c = make_main_window(tmp_path, monkeypatch)
    seite = window.profiles
    seite._add_profile()
    profil = settings.profiles.items[-1]
    profil["apps"] = ["Code.exe", "WINWORD.EXE"]
    profil["color"] = "#AA78F0"
    return seite, settings, profil


def test_geloeschtes_profil_kommt_samt_apps_an_seine_stelle_zurueck(qapp, tmp_path, monkeypatch):
    seite, settings, profil = _profilseite(qapp, tmp_path, monkeypatch)
    index = settings.profiles.items.index(profil)
    seite._refresh_profiles()
    zeile = next(i for i in range(seite._profiles_list.count())
                 if seite._profiles_list.item(i).data(0x0100) == index)
    seite._profiles_list.setCurrentRow(zeile)

    seite._delete_profile()
    assert profil not in settings.profiles.items
    assert seite._rueckgaengig.offen()
    assert "gelöscht" in seite._rueckgaengig._text.text()

    seite._loeschen_zurueck()
    assert settings.profiles.items[index] is profil
    assert profil["apps"] == ["Code.exe", "WINWORD.EXE"]
    assert not seite._rueckgaengig.offen()
    assert seite._current_profile() is profil


def test_weitere_aenderung_verwirft_das_rueckgaengig(qapp, tmp_path, monkeypatch):
    seite, settings, profil = _profilseite(qapp, tmp_path, monkeypatch)
    seite._profiles_list.setCurrentRow(seite._profiles_list.count() - 1)
    seite._delete_profile()
    assert seite._rueckgaengig.offen()

    seite._add_profile()
    assert not seite._rueckgaengig.offen()
    anzahl = len(settings.profiles.items)
    seite._loeschen_zurueck()                       # nichts mehr zurueckzuholen
    assert len(settings.profiles.items) == anzahl
    assert profil not in settings.profiles.items


def test_standardprofil_bleibt_unloeschbar(qapp, tmp_path, monkeypatch):
    window, _p, _st, settings, _c = make_main_window(tmp_path, monkeypatch)
    seite = window.profiles
    seite._refresh_profiles()
    zeile = next(i for i in range(seite._profiles_list.count())
                 if settings.profiles.items[seite._profiles_list.item(i).data(0x0100)]
                 .get("default"))
    seite._profiles_list.setCurrentRow(zeile)
    vorher = len(settings.profiles.items)
    seite._delete_profile()
    assert len(settings.profiles.items) == vorher
    assert not seite._rueckgaengig.offen()


def test_globaler_profilschalter_traegt_text(qapp, tmp_path, monkeypatch):
    window, *_ = make_main_window(tmp_path, monkeypatch)
    assert window.profiles._global_cb.text() == "Formate verwenden"


# -- KI: Ollama-Fehler und gesperrte Knoepfe ---------------------------------------

def test_ollama_fehler_nennen_ollama_statt_internet():
    import io
    import urllib.error

    from fleech.ui.settings.ki import fehlertext

    weg = urllib.error.URLError("connection refused")
    assert "Ollama" in fehlertext(weg, lokal=True)
    assert "Internet" not in fehlertext(weg, lokal=True)
    nicht_da = urllib.error.HTTPError("u", 404, "not found", {}, io.BytesIO(b""))
    assert "nicht installiert" in fehlertext(nicht_da, lokal=True)
    langsam = urllib.error.URLError(TimeoutError("timed out"))
    assert "lädt" in fehlertext(langsam, lokal=True)
    assert "lädt" in fehlertext(TimeoutError(), lokal=True)
    # Cloud bleibt beim bisherigen Satz
    assert "Verbindung" in fehlertext(weg)


def test_test_knopf_bleibt_gesperrt_bis_die_antwort_kommt(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    import fleech.ui.settings.ki as ki

    class KeinThread:
        def __init__(self, *a, **k):
            pass

        def start(self):
            pass

    monkeypatch.setattr(ki.threading, "Thread", KeinThread)
    _w, panel, *_ = make_main_window(tmp_path, monkeypatch)
    knoepfe = {b.text(): b for b in panel.findChildren(QPushButton)}
    test, liste = knoepfe["Verbindung testen"], knoepfe["Liste laden"]

    test.click()
    assert not test.isEnabled()
    panel._ki_bruecke.test.emit(False, "x")
    assert test.isEnabled()

    liste.click()
    assert not liste.isEnabled()
    panel._ki_bruecke.modelle.emit([], "x")
    assert liste.isEnabled()


def test_kaputte_konfiguration_laesst_den_test_knopf_frei(qapp, tmp_path, monkeypatch):
    """Scheitert schon das Lesen der Konfiguration, kommt nie ein Signal — der
    Knopf darf dann gar nicht erst gesperrt werden."""
    from PySide6.QtWidgets import QLabel, QPushButton

    import fleech.config as config

    def kaputt():
        raise ValueError("config.yaml kaputt")

    monkeypatch.setattr(config, "load_config", kaputt)
    _w, panel, *_ = make_main_window(tmp_path, monkeypatch)
    test = next(b for b in panel.findChildren(QPushButton)
                if b.text() == "Verbindung testen")
    test.click()
    assert test.isEnabled()
    assert any("Konfiguration" in lab.text() for lab in panel.findChildren(QLabel))


# -- Zugaenglichkeit -----------------------------------------------------------------

def test_hilfe_badge_ist_per_tastatur_erreichbar_und_gross_genug(qapp):
    from PySide6.QtCore import Qt

    from fleech.ui.widgets import HelpBadge

    badge = HelpBadge("Erklärung")
    assert badge.width() >= 24 and badge.height() >= 24     # WCAG 2.5.8
    assert badge.focusPolicy() & Qt.TabFocus
    assert badge.accessibleName() == "Hilfe"


def test_formularfelder_tragen_den_namen_ihrer_zeile(qapp):
    from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QPushButton, QWidget

    from fleech.ui.widgets import benenne_felder

    wurzel = QWidget()
    form = QFormLayout(wurzel)
    auswahl = QComboBox()
    knopf = QPushButton("Ändern")
    form.addRow(QLabel("Mikrofon"), auswahl)
    form.addRow(QLabel("Aktion"), knopf)
    assert benenne_felder(wurzel) == 1
    assert auswahl.accessibleName() == "Mikrofon"
    assert knopf.accessibleName() == ""


def test_kein_feld_der_einstellungen_bleibt_namenlos(qapp, tmp_path, monkeypatch):
    """Das CHANGELOG verspricht: Bildschirmleser lesen zu jedem Feld seine
    Bezeichnung vor. Auch Zeilen mit Layout (Auswahl + Knopf) zaehlen."""
    from PySide6.QtWidgets import (
        QAbstractButton, QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit,
        QPlainTextEdit, QSlider, QTextEdit, QWidget,
    )

    _w, panel, *_ = make_main_window(tmp_path, monkeypatch)
    typen = (QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit, QPlainTextEdit,
             QSlider, QTextEdit)
    namenlos = []
    for w in panel.findChildren(QWidget):
        if not isinstance(w, typen):
            continue
        if isinstance(w, QLineEdit) and isinstance(w.parentWidget(),
                                                   (QComboBox, QAbstractSpinBox)):
            continue          # Innenleben einer Auswahl/Spinbox, nicht eigenes Feld
        if w.accessibleName() or (isinstance(w, QAbstractButton) and w.text().strip()):
            continue
        namenlos.append(f"{type(w).__name__} {w.toolTip()[:40]!r}")
    assert not namenlos, namenlos


def test_hilfe_oeffnet_mit_leertaste_und_enter(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from fleech.ui.widgets import HelpBadge

    badge = HelpBadge("Erklärung")
    gezeigt = []
    badge._zeige = lambda: gezeigt.append(True)
    QTest.keyClick(badge, Qt.Key_Space)
    QTest.keyClick(badge, Qt.Key_Return)
    assert len(gezeigt) == 2


def test_fokusring_bei_tab_ja_bei_klick_nein(qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

    from fleech.ui.fokusring import installiere

    ring = installiere(qapp)
    fenster = QWidget()
    lay = QVBoxLayout(fenster)
    erster, zweiter = QPushButton("Erster"), QPushButton("Zweiter")
    lay.addWidget(erster)
    lay.addWidget(zweiter)
    fenster.show()
    fenster.activateWindow()
    if not QTest.qWaitForWindowActive(fenster):
        pytest.skip("Fenster wird auf dieser Plattform nicht aktiv")
    erster.setFocus(Qt.OtherFocusReason)

    QTest.keyClick(fenster, Qt.Key_Tab)
    qapp.processEvents()
    assert zweiter.hasFocus()
    assert ring.sichtbar()
    assert ring.ring().geometry().contains(zweiter.geometry())

    QTest.mouseClick(erster, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    qapp.processEvents()
    assert erster.hasFocus()
    assert not ring.sichtbar()
    fenster.close()


def test_fokusring_loescht_kein_fenster_mitten_im_fokuswechsel(qapp):
    """Der Ring hielt das letzte Fenster als Einziger fest und liess es im Signal
    `focusChanged` los: Qt griff danach noch darauf zu (Heap beschaedigt, 7.7.0)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

    from fleech.ui.fokusring import installiere

    def baue():
        fenster = QWidget()
        lay = QVBoxLayout(fenster)
        knopf = QPushButton("Knopf")
        lay.addWidget(knopf)
        fenster.show()
        qapp.processEvents()
        fenster.setAttribute(Qt.WA_KeyboardFocusChange, True)      # als kaeme der Fokus per Tab
        return fenster, knopf

    ring = installiere(qapp)
    neu, neu_knopf = baue()
    alt, alt_knopf = baue()
    weg = []
    alt.destroyed.connect(lambda *_: weg.append(True))
    ring._fokus_gewechselt(None, alt_knopf)
    assert alt in ring._beobachtet
    del alt, alt_knopf
    assert not weg                    # nur noch der Ring haelt es
    ring._fokus_gewechselt(None, neu_knopf)
    assert not weg                    # noch im Signal: Qt braucht das alte Fenster
    qapp.processEvents()
    assert weg                        # danach wird es wirklich frei
    ring._loesen()
    neu.close()


# -- Schritt 3: ein Löschmuster für alles Einzelne (6.6.4) ---------------------------

def _diktat(store, text, ki=()):
    import time

    from fleech.history import DictationRecord

    store.add(DictationRecord(ts=time.time(), raw=f"äh {text}", cleaned=text,
                              audio_seconds=2.0, app="Code.exe", reason="kurz",
                              profile="Coding", title="Fenster", ki=list(ki)))
    return store.recent(1)[0]["id"]


def test_verlaufseintrag_kommt_vollstaendig_mit_alter_nummer_zurueck(tmp_path):
    from fleech.history import HistoryStore
    from fleech.llm.mitschnitt import KiAufruf

    store = HistoryStore(tmp_path / "h.db")
    aufruf = KiAufruf(anbieter="ollama", modell="gemma3:4b", system="SYS",
                      eingabe="roh", antwort="Sauber.")
    nr = _diktat(store, "Erster Text.", ki=[aufruf])
    _diktat(store, "Zweiter Text.")
    vorher = store.ki_aufrufe(nr)
    assert vorher and vorher[0]["system"] == "SYS"

    sicherung = store.entnehme(nr)
    assert sicherung is not None
    assert [e["id"] for e in store.recent(10)] != [] and nr not in [e["id"] for e in store.recent(10)]
    assert store.ki_aufrufe(nr) == []

    assert store.lege_zurueck(sicherung) is True
    zurueck = next(e for e in store.recent(10) if e["id"] == nr)
    assert (zurueck["cleaned"], zurueck["profile"], zurueck["title"]) == \
        ("Erster Text.", "Coding", "Fenster")
    assert store.raw_text(nr) == "äh Erster Text."
    assert store.ki_aufrufe(nr) == vorher
    assert store.entnehme(99999) is None


def test_titelregel_daten_zuruecklegen_an_alter_stelle():
    from fleech.appzuordnung import entferne, lege_zurueck

    items = [{"name": "Coding", "apps": ["Code.exe", "Code.exe :: Fleech", "WINWORD.EXE"]}]
    stelle = entferne(items, "Coding", "Code.exe :: Fleech")
    assert stelle == 1 and items[0]["apps"] == ["Code.exe", "WINWORD.EXE"]
    assert entferne(items, "Coding", "gibtsnicht") is None
    assert lege_zurueck(items, "Coding", "Code.exe :: Fleech", stelle)
    assert items[0]["apps"] == ["Code.exe", "Code.exe :: Fleech", "WINWORD.EXE"]
    assert not lege_zurueck(items, "Weg", "x", 0)


def test_profil_und_apps_seite_melden_speicherfehler(qapp, tmp_path, monkeypatch):
    import fleech.einstellungsdatei as datei

    window, *_ = make_main_window(tmp_path, monkeypatch)
    for seite in (window.profiles, window.apps):
        assert seite._speicherfehler.isHidden()            # still, solange alles klappt

    def gesperrt(*_a, **_k):
        raise PermissionError("gesperrt")

    echt = datei.os.replace
    monkeypatch.setattr(datei.os, "replace", gesperrt)
    window.profiles._add_profile()
    window.apps._speichern()
    for seite in (window.profiles, window.apps):
        assert not seite._speicherfehler.isHidden()
        assert "gesperrt" in seite._speicherfehler._fehler.text()

    monkeypatch.setattr(datei.os, "replace", echt)
    window.profiles._speicherfehler._erneut.click()
    window.apps._speicherfehler._erneut.click()
    for seite in (window.profiles, window.apps):
        assert seite._speicherfehler.isHidden()


def _namenlose_felder(wurzel):
    from PySide6.QtWidgets import (
        QAbstractButton, QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit,
        QListWidget, QPlainTextEdit, QRadioButton, QSlider, QTextEdit, QWidget,
    )

    typen = (QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit, QPlainTextEdit,
             QSlider, QTextEdit, QListWidget, QRadioButton)
    namenlos = []
    for w in wurzel.findChildren(QWidget):
        if not isinstance(w, typen):
            continue
        if isinstance(w, QLineEdit) and isinstance(w.parentWidget(),
                                                   (QComboBox, QAbstractSpinBox)):
            continue
        if w.accessibleName() or (isinstance(w, QAbstractButton) and w.text().strip()):
            continue
        namenlos.append(f"{type(w).__name__} {w.toolTip()[:40]!r}")
    return namenlos


def test_seiten_und_einfuehrung_benennen_ihre_felder(qapp, tmp_path, monkeypatch):
    from fleech.ui.onboarding import OnboardingDialog

    window, _p, _st, settings, _c = make_main_window(tmp_path, monkeypatch)
    for seite in (window.home, window.profiles, window.apps):
        assert not _namenlose_felder(seite), type(seite).__name__
    farben = [k.accessibleName() for k in window.profiles._farb_knoepfe]
    assert all(farben) and "Violett" in farben
    dialog = OnboardingDialog(settings, lambda: ["Mikrofon A"])
    assert not _namenlose_felder(dialog)
    dialog.deleteLater()


# -- 6.6.5: Verlauf per Tastatur ------------------------------------------------------

