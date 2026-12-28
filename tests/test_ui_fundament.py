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


# -- Profil loeschen mit Rueckgaengig -----------------------------------------------

# -- KI: Ollama-Fehler und gesperrte Knoepfe ---------------------------------------

def test_ollama_fehler_nennen_ollama_statt_internet():
    import io
    import urllib.error

    from fleech.llm.kiwahl import fehlertext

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


# -- Zugaenglichkeit -----------------------------------------------------------------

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
    window.show_page("format")
    for zeile in list(window.format.formate.zeilen):        # ihr Inneres entsteht beim Aufklappen
        zeile.kopf.click()
        assert not _namenlose_felder(window.format)
    for name in window.PAGE_KEYS:
        assert not _namenlose_felder(getattr(window, name)), name
    dialog = OnboardingDialog(settings, lambda: ["Mikrofon A"])
    assert not _namenlose_felder(dialog)
    dialog.deleteLater()


# -- 6.6.5: Verlauf per Tastatur ------------------------------------------------------
