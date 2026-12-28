"""Die Oberflaeche haelt in jeder Fenstergroesse (Bedingung des Nutzers, 2026-12-22).

Geprueft wird je Seite von der Mindestgroesse bis zu einem grossen Fenster: Nichts ist
breiter als sein Platz, und Geschwister in einer Reihe ueberlappen sich nicht.
"""

import pytest
from PySide6.QtCore import QPoint, QRect

from fleech.ui.main_window import MINDESTGROESSE
from uihelpers import make_main_window

GROESSEN = [MINDESTGROESSE, (860, 600), (1010, 640), (1100, 700), (1280, 800), (1920, 1080)]


def _ueberlaeufe(wurzel) -> list[str]:
    """Sichtbare Widgets, die rechts oder links aus der Seite ragen (Scrollbereiche
    duerfen senkrecht mehr Inhalt haben, waagerecht nicht)."""
    from PySide6.QtWidgets import QWidget

    funde = []
    for w in wurzel.findChildren(QWidget):
        if not w.isVisibleTo(wurzel) or w.width() <= 0:
            continue
        links = w.mapTo(wurzel, QPoint(0, 0)).x()
        if links < 0 or links + w.width() > wurzel.width():
            funde.append(f"{type(w).__name__} {w.objectName()} {links}+{w.width()} > {wurzel.width()}")
    return funde


def _ueberlappungen(wurzel) -> list[str]:
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

    funde = []
    for lay in wurzel.findChildren(QHBoxLayout) + wurzel.findChildren(QVBoxLayout):
        teile = [(lay.itemAt(i).widget(), lay.itemAt(i).geometry()) for i in range(lay.count())
                 if lay.itemAt(i).widget() is not None]
        teile = [(w, g) for w, g in teile if w.isVisibleTo(wurzel) and not g.isEmpty()]
        for i, (a, ga) in enumerate(teile):
            for b, gb in teile[i + 1:]:
                schnitt = QRect(ga).intersected(gb)
                if schnitt.width() > 1 and schnitt.height() > 1:
                    funde.append(f"{type(a).__name__} über {type(b).__name__} in "
                                 f"{type(lay.parentWidget()).__name__}")
    return funde


SEITEN = ["home", "profiles", "apps", "insights", "stimme"]


@pytest.fixture(params=["de", "en"])
def sprache(request):
    """Englisch ist mal kuerzer, mal laenger — beides muss passen."""
    import fleech.i18n as i18n

    vorher = i18n.aktuell()
    i18n.setze(request.param)
    yield request.param
    i18n.setze(vorher)


@pytest.mark.parametrize("seite", SEITEN)
def test_nichts_laeuft_ueber(qapp, tmp_path, monkeypatch, sprache, seite):
    fenster, *_ = make_main_window(tmp_path, monkeypatch, with_data=True)
    fenster.show_page(seite)
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(3):
            fenster.grab()
            qapp.processEvents()
        assert (fenster.width(), fenster.height()) == (b, h), "Mindestbreite einer Seite zu groß"
        for fund in _ueberlaeufe(fenster) + _ueberlappungen(fenster):
            probleme.append(f"{b}x{h}: {fund}")
    assert not probleme, "\n".join(probleme[:20])


def test_geraetename_ohne_das_windows_wort():
    from fleech.ui.desktopapp.status import kurzname, taste_text

    assert kurzname("Mikrofon (Scarlett Solo USB)") == "Scarlett Solo USB"
    assert kurzname("") == "" and kurzname("Yeti") == "Yeti"
    assert taste_text("f9") == "F9" and taste_text("") == ""


def test_jede_einstellungsseite_haelt_auch_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    from PySide6.QtWidgets import QPushButton

    fenster, panel, *_ = make_main_window(tmp_path, monkeypatch)
    fenster.show_page("settings")
    for knopf in panel.findChildren(QPushButton, "mehrOptionen"):
        knopf.click()
    probleme = []
    for b, h in (MINDESTGROESSE, (1010, 640), (1280, 800)):
        fenster.resize(b, h)
        for i, name in enumerate(panel.PAGES):
            panel._nav.setCurrentRow(i)
            for _ in range(3):
                fenster.grab()
                qapp.processEvents()
            assert fenster.width() == b
            for fund in _ueberlaeufe(fenster) + _ueberlappungen(fenster):
                probleme.append(f"{b}x{h} {name}: {fund}")
    assert not probleme, "\n".join(probleme[:20])


def test_station_stimme_haelt_auch_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Mit langem Mikrofonnamen und doppelter Taste: das Breiteste, was dort stehen kann."""
    from fleech.ui.weg.ausserdem import Ausserdem

    fenster, _panel, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    settings.recording.microphone = "Mikrofonarray (Beispielhersteller High Definition Audio)"
    settings.recording.hotkey = settings.recording.pause_hotkey = "ctrl+alt+shift+page_down"
    settings.overlay.visibility, settings.overlay.position = "auto_hide", "custom"
    fenster.show_page("stimme")
    for teil in fenster.stimme.findChildren(Ausserdem):
        teil.oeffne()
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(3):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        probleme += [f"{b}x{h}: {fund}" for fund in
                     _ueberlaeufe(fenster.stimme) + _ueberlappungen(fenster.stimme)]
    assert not probleme, "\n".join(probleme[:20])


def test_schmal_wird_die_seitenliste_zur_auswahl(qapp, tmp_path, monkeypatch):
    fenster, panel, *_ = make_main_window(tmp_path, monkeypatch)
    fenster.show_page("settings")
    fenster.resize(760, 600)
    fenster.grab()
    assert panel._leiste.isHidden() and not panel._auswahl.isHidden()
    panel._auswahl_box.setCurrentIndex(5)
    assert panel._pages.currentIndex() == 5 and panel._nav.currentRow() == 5
    fenster.resize(1280, 800)
    fenster.grab()
    assert not panel._leiste.isHidden() and panel._auswahl.isHidden()


def test_spaltenkoepfe_passen_in_ihre_spalte(qapp):
    """Der Kopf wird gemalt, nicht gelayoutet — dort faellt ein zu langes Wort nur im
    Bild auf („SCHNELLWECHS…", 7.0)."""
    from PySide6.QtGui import QFont, QFontMetrics

    from fleech.ui.pages import apps, profiles
    from fleech.ui.spaltenliste import _schrift
    from fleech.ui.theme import FS_KLEIN

    fm = QFontMetrics(_schrift(FS_KLEIN, gewicht=QFont.DemiBold))
    for spalte in profiles._spalten() + apps._spalten():
        assert fm.horizontalAdvance(spalte.titel) <= spalte.breite, spalte.titel
