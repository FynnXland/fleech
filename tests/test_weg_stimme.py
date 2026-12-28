"""Station Stimme: Sätze passen zum Wert, gespeichert wird sofort, und beide Orte sagen dasselbe.

Ob jedes Feld eine Bedienung hat, prüft `test_einstellungen_bedienbar.py`, die Größen
`test_fenstergroessen.py`.
"""

import gc
import weakref

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QListWidget, QSlider

from fleech.hotkey import HotkeySpec
from fleech.i18n import setze
from fleech.ui.hotkey_recorder import HotkeyField
from fleech.ui.weg.ausserdem import Ausserdem
from fleech.ui.weg.station_stimme import sekunden
from fleech.ui.weg.wort import Auswahl, Regler, Taste
from uihelpers import make_main_window


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    f, panel, _store, settings, gemeldet = make_main_window(tmp_path, monkeypatch)
    f.gemeldet = gemeldet
    f.show_page("stimme")
    yield f
    f.hide()


def _wort(fenster, art, name):
    return next(w for w in fenster.stimme.findChildren(art) if w.name == name)


def _waehle(wort, wert):
    wort.setze(wert)
    (wort.gewaehlt if isinstance(wort, Auswahl) else wort.verstellt).emit(wert)


def _satz(fenster, schluessel) -> str:
    return fenster.stimme._saetze[schluessel].vorgelesen()


def _alte_auswahl(fenster, seite, wert) -> QComboBox:
    panel = fenster.settings_panel
    return next(b for b in panel._pages.widget(panel.PAGES.index(seite)).findChildren(QComboBox)
                if b.findData(wert) >= 0)


# -- Sätze -------------------------------------------------------------------------------------


def test_vorgaben_lesen_sich_als_saetze(fenster):
    assert _satz(fenster, "taste") == "Zum Diktieren F9 halten."
    assert _satz(fenster, "pause").startswith("Pause und weiter mit Strg + Alt + Leertaste.")
    assert _satz(fenster, "mikrofon") == "Fleech hört auf das Standardmikrofon des Systems."
    assert _satz(fenster, "andere_apps") == "Andere Apps werden leiser, auf 25 %."
    assert _satz(fenster, "pille").startswith(
        "Die Pille erscheint nur beim Diktieren, rechts am Bildschirmrand, Größe normal.")
    assert _satz(fenster, "sprechpause") == "Beim Anstupsen endet das Diktat nach 2 Sekunden Stille."


def test_werte_die_holpern_bekommen_ihren_eigenen_satz(fenster):
    _waehle(_wort(fenster, Auswahl, "Fokus-Modus"), "pure_mic")
    assert _satz(fenster, "andere_apps") == "Andere Apps bleiben so laut, wie sie sind."
    _waehle(_wort(fenster, Auswahl, "Fokus-Modus"), "hard_focus")
    assert _satz(fenster, "andere_apps") == "Andere Apps werden viel leiser, auf ein Drittel von 25 %."
    _waehle(fenster.stimme.wann, "off")
    assert _satz(fenster, "pille") == "Die Pille erscheint nie."
    _waehle(fenster.stimme.wann, "always")
    assert "Bildschirmrand" in _satz(fenster, "pille")
    s = fenster.settings
    s.recording.hotkey = s.recording.pause_hotkey = ""
    fenster.stimme.refresh()
    assert _satz(fenster, "taste") == "Zum Diktieren Taste wählen."
    assert _satz(fenster, "pause") == "Pause und weiter: Taste wählen."


def test_platz_nennt_auch_den_selbst_gewaehlten(fenster):
    s = fenster.settings.overlay
    assert [o[0] for o in fenster.stimme.platz._optionen] == [
        "right_center", "left_center", "top_center", "bottom_center"]
    for platz, text in (("custom", "wo du sie hingezogen hast"),
                        ("bottom_right", "unten rechts in der Ecke")):
        s.position = platz
        fenster.stimme.refresh()
        assert fenster.stimme.platz.satzwert() == text


def test_sekunden_ohne_unnoetige_stellen():
    assert [sekunden(n) for n in (100, 200, 250, 425)] == [
        "1 Sekunde", "2 Sekunden", "2,5 Sekunden", "4,25 Sekunden"]
    setze("en")
    assert sekunden(250) == "2.5 seconds"


# -- Speichern und Anwenden ----------------------------------------------------------------------


@pytest.mark.parametrize("name,wert,abschnitt", [
    ("Bedienmodus", "toggle", "recording"), ("Mikrofon", "Mikrofon A", "microphone"),
    ("Fokus-Modus", "pure_mic", "audio_focus"), ("Größe der Pille", "large", "overlay"),
    ("Innenabstand der Pille", "roomy", "overlay"), ("Klangstil", "click", "sounds"),
    ("Pille im Spiel", "hidden", "focus")])
def test_jede_aenderung_speichert_und_meldet_ihren_abschnitt(fenster, name, wert, abschnitt):
    from fleech.usersettings import UserSettings

    fenster.gemeldet.clear()
    wort = _wort(fenster, Auswahl, name)
    wort.oeffnet.emit()                       # das Mikrofon liest seine Liste erst jetzt
    assert wert in [o[0] for o in wort._optionen]
    _waehle(wort, wert)
    assert fenster.gemeldet == [abschnitt]
    from bedienprobe import flach
    import fleech.usersettings as us

    assert flach(UserSettings.load(us.SETTINGS_PATH))["recording.mode"] == \
        flach(fenster.settings)["recording.mode"]
    assert flach(UserSettings.load(us.SETTINGS_PATH))["overlay.size"] == \
        flach(fenster.settings)["overlay.size"]


def test_oeffnen_aendert_nichts(fenster):
    """Auch Werte, die der Regler nicht trifft, bleiben, bis sie jemand verstellt."""
    from bedienprobe import flach

    s = fenster.settings
    s.freihand.stille_s, s.audio_focus.duck_level, s.overlay.auto_hide_seconds = 2.3, 0.333, 90.0
    s.focus.gaming_overlay, s.overlay.edge_left = "compact", 9
    vorher = flach(s)
    fenster.gemeldet.clear()
    for _ in range(2):
        fenster.show_page("home")
        fenster.show_page("stimme")
    assert flach(s) == vorher and fenster.gemeldet == []


def test_gescheitertes_speichern_steht_an_der_station(fenster, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(type(fenster.settings), "save", lambda *_a, **_k: False)
        _waehle(_wort(fenster, Auswahl, "Bedienmodus"), "toggle")
        assert fenster.stimme._fuss.zeigt_fehler() and not fenster.stimme._fuss.isHidden()
    fenster.stimme._fuss._erneut.click()
    assert not fenster.stimme._fuss.zeigt_fehler()


def test_getippte_liste_gilt_auch_ohne_enter_beim_verlassen(fenster):
    from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

    fenster.stimme.findChild(QPlainTextEdit).setPlainText("CABLE\n\n  Loopback ")
    fenster.stimme.findChild(QLineEdit).setText("mpv.exe, ,vlc.exe")
    fenster.stimme.refresh()                 # darf halb Getipptes nicht überschreiben
    fenster.show_page("home")
    assert fenster.settings.recording.blocked_devices == ["CABLE", "Loopback"]
    assert fenster.settings.focus.gaming_exceptions == ["mpv.exe", "vlc.exe"]


def test_doppelte_taste_warnt_an_beiden_stellen_und_verschwindet_wieder(fenster):
    s = fenster.stimme
    s.taste.setze(HotkeySpec.parse("ctrl+alt+space"))
    s.taste.belegt.emit(s.taste.spec())
    assert "Pause" in s.taste.hinweis() and "Diktat" in s.pause.hinweis()
    assert "belegt" in s._saetze["pause"].findChild(Taste).accessibleDescription()
    s.taste.setze(HotkeySpec.parse("f9"))
    s.taste.belegt.emit(s.taste.spec())
    assert not s.taste.hinweis() and not s.pause.hinweis()
    # Auch gegen Tasten, die (noch) auf der alten Seite stehen
    s.taste.setze(HotkeySpec.parse(fenster.settings.recording.undo_hotkey))
    assert "Rohtext" in s.taste.hinweis()


# -- Zwei Orte, ein Wert -----------------------------------------------------------------------------


def test_alte_seite_zeigt_was_an_der_station_geaendert_wurde(fenster):
    panel = fenster.settings_panel
    _waehle(_wort(fenster, Auswahl, "Bedienmodus"), "nudge")
    _waehle(fenster.stimme.wann, "auto_hide")
    _waehle(_wort(fenster, Regler, "Restlautstärke anderer Apps"), 60)
    fenster.stimme.taste.belegt.emit(HotkeySpec.parse("f8"))
    fenster.show_page("settings")
    assert _alte_auswahl(fenster, "Diktieren", "nudge").currentData() == "nudge"
    assert _alte_auswahl(fenster, "Pille & Töne", "auto_hide").currentData() == "auto_hide"
    ruhe = panel._pages.widget(panel.PAGES.index("Ruhe & Spiele"))
    assert ruhe.findChildren(QSlider)[0].value() == 60
    tasten = panel._pages.widget(0).findChildren(HotkeyField)
    assert tasten[0].spec().serialize() == "f8"
    assert panel._pages.count() == len(panel.PAGES)


def test_station_zeigt_was_auf_der_alten_seite_geaendert_wurde(fenster):
    fenster.show_page("settings")
    box = _alte_auswahl(fenster, "Diktieren", "nudge")
    box.setCurrentIndex(box.findData("toggle"))
    fenster.show_page("stimme")
    assert "umschalten" in _satz(fenster, "taste")


def test_alte_seiten_bleiben_stehen_wenn_sich_nichts_geaendert_hat(fenster):
    panel = fenster.settings_panel
    fenster.show_page("settings")
    seiten = [panel._pages.widget(i) for i in range(panel._pages.count())]
    box = _alte_auswahl(fenster, "Diktieren", "nudge")
    box.setCurrentIndex(box.findData("toggle"))       # eigene Änderung ist kein Grund
    fenster.settings.overlay.x = 77                   # die Pille wandert mit der Maus
    fenster.show_page("home")
    fenster.show_page("settings")
    assert [panel._pages.widget(i) for i in range(panel._pages.count())] == seiten


def test_neu_gebaute_seite_speichert_weiter_und_sagt_wo_man_ist(fenster, qapp):
    from PySide6.QtWidgets import QLabel, QPlainTextEdit

    panel = fenster.settings_panel
    for wert in ("toggle", "hold", "nudge"):          # mehrmals neu bauen
        fenster.show_page("stimme")
        _waehle(_wort(fenster, Auswahl, "Bedienmodus"), wert)
        fenster.show_page("settings")
        qapp.processEvents()
        gc.collect()
    assert [panel._pages.widget(i).findChildren(QLabel)[0].text()
            for i in range(8)] == [p for p in panel.PAGES]
    panel._pages.widget(0).findChild(QPlainTextEdit).setPlainText("Loopback")
    panel.commit()
    assert fenster.settings.recording.blocked_devices == ["Loopback"]


def test_pille_bearbeiten_heisst_ueberall_gleich(fenster):
    panel, laeuft = fenster.settings_panel, []
    panel._overlay_hooks = {"edit_toggle": lambda: laeuft.append(1) or len(laeuft) % 2 == 1}
    fenster.stimme.bearbeiten.click()
    assert fenster.stimme.bearbeiten.text() == "Fertig – Position speichern"
    _waehle(fenster.stimme.wann, "always")
    fenster.show_page("settings")                     # Seite neu gebaut, Zustand bleibt
    assert panel._overlay_edit_btn.text() == "Fertig – Position speichern"
    panel.set_overlay_editing(False)                  # Fenster ging zu
    assert fenster.stimme.bearbeiten.text() == "Pille bearbeiten"


# -- Wege und Bedienung ---------------------------------------------------------------------------------


def test_stimme_oeffnet_die_station_und_fuehrt_zum_rest(fenster):
    fenster.show_page("home")
    fenster.band.stationen["stimme"].click()
    assert fenster._stack.currentWidget() is fenster.stimme
    assert fenster.band.stationen["stimme"].isChecked()
    assert fenster.band.height() == 36
    from PySide6.QtWidgets import QPushButton

    # Nur die Tasten für Format und KI-Prompt fehlen noch, sie kommen mit der Station Format.
    next(b for b in fenster.stimme.findChildren(QPushButton) if b.text() == "Diktieren").click()
    panel = fenster.settings_panel
    assert fenster._stack.currentWidget() is panel
    assert panel.PAGES[panel._nav.currentRow()] == "Diktieren"
    assert not [b for b in fenster.stimme.findChildren(QPushButton) if "Ruhe" in b.text()]


def test_nur_mit_der_tastatur(fenster, qapp):
    fenster.show()
    fenster.activateWindow()
    qapp.processEvents()
    modus = _wort(fenster, Auswahl, "Bedienmodus")
    fenster.stimme.taste.setFocus()
    QTest.keyClick(fenster.stimme.taste, Qt.Key_Tab)
    assert fenster.focusWidget() is modus
    QTest.keyClick(modus, Qt.Key_Return)
    liste = modus.findChild(QListWidget)
    QTest.keyClick(liste, Qt.Key_Down)
    QTest.keyClick(liste, Qt.Key_Return)
    assert fenster.settings.recording.mode == "toggle"


def test_tab_laeuft_in_lesefolge_durch_die_ganze_station(fenster, qapp):
    fenster.show()
    for teil in fenster.stimme.findChildren(Ausserdem):
        teil.oeffne()
    fenster.resize(1120, 780)
    qapp.processEvents()
    inhalt = fenster.stimme.rollbereich.widget()
    w, orte = fenster.stimme.taste, []
    while inhalt.isAncestorOf(w):
        if w.focusPolicy() & Qt.TabFocus and w.isVisibleTo(inhalt):
            ort = w.mapTo(inhalt, w.rect().center())
            orte.append((round(ort.y() / 14), ort.x(), w.accessibleName() or w.text()))
        w = w.nextInFocusChain()
    assert len(orte) > 35
    for a, b in zip(orte, orte[1:]):
        assert b[0] > a[0] - 1 and (b[0] > a[0] + 1 or b[1] > a[1] or b[0] > a[0]), (a, b)
    assert all(name for _y, _x, name in orte)


def test_station_stirbt_ohne_ringe(qapp, tmp_path, monkeypatch):
    """Kein Bedienelement darf die Station festhalten (CLAUDE.md, Referenzzyklus-Crash)."""
    from fleech.ui.weg.station_stimme import StationStimme

    _f, panel, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    gc.collect()
    gc.disable()
    try:
        station = StationStimme(settings, panel)
        verweis = weakref.ref(station)
        del station
        assert verweis() is None
    finally:
        gc.enable()


def test_alte_seiten_und_station_sind_nicht_ueber_das_mikrofon_verschieden(fenster):
    """Ein abgezogenes Mikrofon bleibt an der Station lesbar statt still zu wechseln."""
    fenster.settings.recording.microphone = "Headset, gerade abgezogen"
    fenster.stimme.refresh()
    assert "Headset, gerade abgezogen" in _satz(fenster, "mikrofon")
