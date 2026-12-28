"""Pille beim Diktieren beiseiteschieben: gilt nur fuer dieses Diktat."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from fleech.ui.overlay_qt import OverlayWindow
from fleech.ui.state import AppState
from fleech.usersettings import UserSettings


@pytest.fixture
def pille(qapp):
    s = UserSettings().overlay
    s.live_preview = True
    s.position = "bottom_center"
    gespeichert = []
    o = OverlayWindow(s, on_geometry_changed=lambda: gespeichert.append(True))
    o.gespeichert = gespeichert
    yield o
    o.close()


def _maus(o, art, punkt):
    knopf = Qt.NoButton if art == QEvent.MouseMove else Qt.LeftButton
    gedrueckt = Qt.NoButton if art == QEvent.MouseButtonRelease else Qt.LeftButton
    ereignis = QMouseEvent(art, QPointF(5, 5), QPointF(punkt), knopf, gedrueckt, Qt.NoModifier)
    {QEvent.MouseButtonPress: o.mousePressEvent, QEvent.MouseMove: o.mouseMoveEvent,
     QEvent.MouseButtonRelease: o.mouseReleaseEvent}[art](ereignis)


def _ziehe(o, dx, dy, loslassen=True):
    start = o.pos() + QPoint(5, 5)
    _maus(o, QEvent.MouseButtonPress, start)
    _maus(o, QEvent.MouseMove, start + QPoint(dx, dy))
    if loslassen:
        _maus(o, QEvent.MouseButtonRelease, start + QPoint(dx, dy))


def _platz(o):
    return o.settings.position, o.settings.x, o.settings.y


def test_nach_dem_diktat_steht_die_pille_wieder_am_eingestellten_platz(pille):
    zuhause, platz = pille.pos(), _platz(pille)
    pille.set_app_state(AppState.LISTENING)
    _ziehe(pille, -90, -170)
    assert pille.pos() != zuhause
    weg = pille.pos()
    pille.set_app_state(AppState.PROCESSING)
    assert pille.pos() == weg            # erst wenn das Diktat durch ist
    pille.set_app_state(AppState.IDLE)
    assert pille.pos() == zuhause
    assert _platz(pille) == platz        # nichts davon wurde gemerkt …
    assert not pille.gespeichert         # … und nichts gespeichert


def test_diktat_endet_mitten_im_ziehen(pille):
    zuhause = pille.pos()
    pille.set_app_state(AppState.LISTENING)
    _ziehe(pille, -90, -170, loslassen=False)
    pille.set_app_state(AppState.IDLE)
    _maus(pille, QEvent.MouseMove, zuhause + QPoint(-200, -200))
    _maus(pille, QEvent.MouseButtonRelease, zuhause + QPoint(-200, -200))
    assert pille.pos() == zuhause


def test_klick_ohne_bewegung_aendert_nichts(pille):
    platz = _platz(pille)
    pille.set_app_state(AppState.LISTENING)
    _ziehe(pille, 0, 0)
    assert _platz(pille) == platz and not pille.gespeichert


def test_bearbeiten_legt_den_platz_weiterhin_fest(pille):
    pille.toggle_edit_mode()
    _ziehe(pille, -90, -170)
    neu = pille.pos()
    pille.toggle_edit_mode()
    assert _platz(pille) == ("custom", neu.x(), neu.y())
    assert pille.gespeichert
    pille.set_app_state(AppState.LISTENING)
    _ziehe(pille, 60, 60)
    pille.set_app_state(AppState.IDLE)
    assert pille.pos() == neu            # auch ein eigener Platz ist ein fester Platz


def test_blase_wandert_mit_hin_und_zurueck(pille):
    pille.set_app_state(AppState.LISTENING)
    pille.show_live_text("hallo das ist die vorschau")
    anfang = pille._caption.pos()
    versatz = anfang - pille.pos()
    _ziehe(pille, -90, -170)
    assert pille._caption.pos() - pille.pos() == versatz
    pille.set_app_state(AppState.PROCESSING)
    pille.show_transcript("Hallo, das ist die Vorschau.")
    pille.set_app_state(AppState.IDLE)
    assert not pille._caption.isHidden()
    mitte = pille._caption.frameGeometry().center().x()
    assert abs(mitte - pille.frameGeometry().center().x()) <= 1


def test_folgt_dem_mausmonitor_nicht_solange_beiseitegeschoben(pille, monkeypatch):
    gerufen = []
    monkeypatch.setattr(pille, "_move_to_screen", gerufen.append)
    monkeypatch.setattr("fleech.ui.overlaypille.geometrie.QApplication.screenAt",
                        lambda _p: object())
    pille._weggeschoben = True
    pille._follow_mouse_screen_tick()
    assert not gerufen
    pille._weggeschoben = False
    pille._follow_mouse_screen_tick()
    assert gerufen
