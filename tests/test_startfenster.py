"""Startfenster: ein Bild, eine Zeile, ein Balken — und es drängt sich nicht vor."""

import pytest

from fleech.ui.startfortschritt import SCHRITTE, Startfortschritt


class _Uhr:
    t = 0.0

    def __call__(self):
        return self.t


def test_balken_waechst_und_ist_erst_am_ende_voll():
    uhr = _Uhr()
    s = Startfortschritt(uhr)
    werte = [s.anteil()]
    for name in SCHRITTE:
        s.beginne(name)
        uhr.t += 60                       # auch nach einer Minute kein ganzer Abschnitt
        werte.append(s.anteil())
        assert werte[-1] < 1.0
        s.beende(name)
        werte.append(s.anteil())
    assert werte == sorted(werte) and werte[0] == 0.0
    assert werte[-1] == pytest.approx(1.0)


def test_text_nennt_was_gerade_laeuft():
    s = Startfortschritt(_Uhr())
    assert "Daten" in s.text()
    s.beende("daten")
    s.beende("fenster")
    assert "Spracherkennung" in s.text()
    s.beende("erkennung")
    assert "schon diktieren" in s.text()   # die KI ist zum Loslegen nicht nötig
    s.beende("ki")
    assert "F9" in s.text("F9")


def test_ki_vor_der_erkennung_fertig():
    s = Startfortschritt(_Uhr())
    for name in ("daten", "fenster", "ki"):
        s.beende(name)
    assert "Spracherkennung" in s.text() and not s.alles_fertig


@pytest.fixture
def fenster(qapp):
    from fleech.ui.startfenster import Startfenster

    f = Startfenster()
    yield f
    f.close()


def test_laesst_sich_wegschieben(fenster):
    """Nicht „immer im Vordergrund“, minimierbar, und es nimmt keinen Fokus."""
    from PySide6.QtCore import Qt

    art = fenster.windowFlags()
    assert not art & Qt.WindowStaysOnTopHint
    assert art & Qt.WindowMinimizeButtonHint and art & Qt.WindowCloseButtonHint
    assert fenster.testAttribute(Qt.WA_ShowWithoutActivating)
    fenster.zeige()
    fenster._weiter.click()
    assert not fenster.isVisible()


@pytest.mark.parametrize("ki", [True, False])
def test_folgt_dem_laden_und_geht_von_selbst(fenster, ki):
    from fleech.ui.state import StateBus

    bus = StateBus()
    fenster.beende("daten")
    fenster.beende("fenster")
    fenster.verbinde(bus, ki_erwartet=ki, taste="F9")
    bus.erkennung_geladen.emit(True)
    if ki:
        bus.ki_status.emit("laedt", "")
        assert not fenster.stand.alles_fertig
        bus.ki_status.emit("bereit", "")
    assert fenster.stand.alles_fertig
    assert fenster._zeile.text() == "Bereit. Diktieren mit F9."
    assert 0 < fenster._ende.remainingTime() <= 1600


def test_fehlende_erkennung_wird_gesagt(fenster):
    from fleech.ui.state import StateBus

    bus = StateBus()
    fenster.beende("daten")
    fenster.beende("fenster")
    fenster.verbinde(bus, ki_erwartet=False, taste="F9")
    bus.erkennung_geladen.emit(False)
    assert "nicht laden" in fenster._zeile.text()


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_texte_passen_ins_fenster(fenster, sprache):
    import fleech.i18n as i18n

    i18n.setze(sprache)
    fm = fenster._zeile.fontMetrics()
    s = Startfortschritt(_Uhr())
    for name in (*SCHRITTE, None):
        assert fm.horizontalAdvance(s.text("Strg+Umschalt+Leertaste")) <= fenster.width() - 64
        if name:
            s.beende(name)
