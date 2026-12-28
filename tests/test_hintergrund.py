"""Der Hintergrund-Baustein: Was der Thread hält, stirbt trotzdem im Fenster-Thread.

Lässt der Thread die letzte Referenz auf ein Fenster fallen, löscht Python es dort, während
Qt im Fenster-Thread noch darauf zugreift. Der Absturz kommt dann an anderer Stelle.
"""

import gc
import threading
import time
import weakref

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QWidget

from fleech.ui import hintergrund
from fleech.ui.hintergrund import Hintergrund


def _bis(fertig):
    ende = time.monotonic() + 20
    while not fertig():
        assert time.monotonic() < ende
        QApplication.processEvents()
        time.sleep(0.002)


class _Fenster(QWidget):
    def __init__(self, frei):
        super().__init__()
        self.frei = frei

    def lies(self):
        self.frei.wait(5)
        return 7


@pytest.mark.parametrize("runde", range(5))
def test_fenster_stirbt_nie_im_thread(qapp, runde):
    frei, gestorben_in = threading.Event(), []
    fenster, bote = _Fenster(frei), Hintergrund()
    for teil in (fenster, bote):
        weakref.finalize(teil, lambda: gestorben_in.append(threading.current_thread()))
    assert bote.starte(fenster.lies, "fleech-probe")
    del fenster, bote, teil
    gc.collect()
    assert not gestorben_in                  # der Thread braucht beide noch
    frei.set()
    time.sleep(0.05)                         # er ist fertig, der Fenster-Thread noch nicht dran
    _bis(lambda: len(gestorben_in) == 2)
    assert set(gestorben_in) == {threading.main_thread()}


def test_ergebnis_kommt_und_danach_geht_es_wieder(qapp):
    bote, da = Hintergrund(), []
    bote.da.connect(da.append)
    for wert in (1, 2):
        assert bote.starte(lambda w=wert: w, "fleech-probe")
        assert not bote.starte(lambda: 0, "fleech-probe")
        _bis(lambda: not bote.laeuft)
    assert da == [1, 2]


def test_einfuehrung_schliessen_waehrend_die_modelle_kommen(qapp, tmp_path, monkeypatch):
    """Die Seite ist weg, der Abruf läuft noch: Er endet still und nichts greift ins Leere."""
    from fleech.llm import modellberater
    from fleech.ui.onboardingseiten import ki

    frei, seiten, fehler = threading.Event(), [], []
    monkeypatch.setattr(threading, "excepthook", lambda a: fehler.append(a.exc_value))
    monkeypatch.setattr(modellberater, "katalog", lambda *_a, **_k: frei.wait(5) and {})
    monkeypatch.setattr(ki.berater, "lokale_auswahl", lambda *_a: seiten.append(1) or [])

    from fleech.usersettings import UserSettings

    seite = ki.KiSeite(UserSettings(), netz=False, cache_ordner=tmp_path)
    seite._netz = True
    seite._lade_lokal()
    tot = weakref.ref(seite)
    del seite
    gc.collect()
    assert tot() is None                     # der Abruf hält die Seite nicht fest
    frei.set()
    _bis(lambda: not hintergrund._unterwegs)
    assert not fehler


def test_update_fenster_kommt_wieder_solange_es_laedt(qapp, monkeypatch):
    """Zu und wieder auf während des Ladens: dasselbe Fenster, kein zweiter Download."""
    import types

    from fleech.ui import updatedialog
    from fleech.ui.desktopapp.updatepruefung import UpdateMixin

    frei, laeufe = threading.Event(), []

    def lade(*_a, on_progress, **_k):
        laeufe.append(1)
        on_progress(5, "Lade")
        frei.wait(5)
        on_progress(90, "Lade")

    monkeypatch.setattr(updatedialog, "download_update", lade)
    monkeypatch.setattr(updatedialog, "install_update", lambda *_a: pytest.fail("nie im Test"))
    app = types.SimpleNamespace(_pending_update={"latest": "9.9.9"}, _update_file=None,
                                _update_dialog=None, _quit=lambda: None)
    oeffne = UpdateMixin.show_update_dialog
    oeffne(app)
    erster = app._update_dialog
    erster._on_button()
    erster.close()
    oeffne(app)
    assert app._update_dialog is erster and erster.isVisible()
    frei.set()
    _bis(lambda: not erster.laedt())
    assert laeufe == [1] and erster._btn.text() == "Erneut versuchen"
    erster.close()
