"""Beim Aufbau darf kein Baustein als eigenes Fenster aufblitzen.

Wer ein Widget ohne Elternfenster sichtbar schaltet (`setHidden(False)`, `setVisible(True)`),
bekommt von Qt ein echtes, winziges Fenster. Bis 7.1.2 passierte das je Verlaufszeile mit
Tonaufnahme — beim Start flackerte es, bis alle Zeilen standen.
"""

import time

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QWidget


class _Fensterwache(QObject):
    def __init__(self):
        super().__init__()
        self.funde = []

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow():
            text = getattr(obj, "text", lambda: "")()
            self.funde.append(f"{type(obj).__name__} {text[:40]!r}")
        return False


@pytest.fixture
def wache(qapp):
    w = _Fensterwache()
    qapp.installEventFilter(w)
    yield w
    qapp.removeEventFilter(w)


@pytest.mark.parametrize("notiert", [True, False])
def test_hauptfenster_mit_gefuelltem_verlauf(qapp, wache, tmp_path, notiert):
    from fleech.history import DictationRecord, HistoryStore
    from fleech.ui.main_window import MainWindow
    from fleech.ui.settings_window import SettingsPanel
    from fleech.usersettings import UserSettings

    store = HistoryStore(tmp_path / "h.db")
    for n in range(4):
        nr = store.add(DictationRecord(
            ts=time.time() - n * 60, raw="ähm ein satz", cleaned="Ein Satz.", audio_seconds=2.0,
            app="Code.exe", mode="cleanup", reason="Ollama nicht erreichbar" if n else ""))
        if n < 3:
            store.ton.speichere(nr, np.zeros(1600, np.float32), 16000)
    s = UserSettings()
    s.general.wiederherstellung_notiert = notiert
    s.overlay.live_preview = True
    panel = SettingsPanel(s, lambda *_: None, lambda: ["Mikrofon A"])
    fenster = MainWindow(s, store, panel, lambda: None)
    for seite in ("home", "insights", "profiles", "apps", "settings", "stimme", "woerter",
                  "allgemein", "format"):
        fenster.show_page(seite)
    liste = fenster.format.formate                    # Inneres entsteht erst beim Aufklappen
    for zeile in list(liste.zeilen):
        zeile.kopf.click()
    liste.lege_an()
    liste.offene().innen.weg.click()
    liste.nimm_zurueck()
    fenster.refresh_data()
    assert not wache.funde, wache.funde


def test_statistik_in_jedem_zustand(qapp, wache, tmp_path, monkeypatch):
    import statistikproben
    from fleech.ui.weg.ausserdem import Ausserdem
    from uihelpers import make_main_window, warte_statistik

    fenster, _p, store, settings, _ = make_main_window(tmp_path, monkeypatch)
    seite = fenster.insights

    def frisch():
        seite.refresh()
        warte_statistik(seite)

    fenster.show_page("insights")
    warte_statistik(fenster)                          # noch kein Diktat
    settings.general.save_history = False
    frisch()
    statistikproben.fuelle(store)
    frisch()
    for teil in seite.findChildren(Ausserdem):
        teil.oeffne()
    for knopf in (0, -1):
        seite.vorschlaege.reihen.zeilen[0].knoepfe[knopf].click()
    seite.vorschlaege.nimm_zurueck()
    seite._zeige_warten()
    store.path = tmp_path / "gibt" / "es" / "nicht.db"
    frisch()
    assert not wache.funde, wache.funde


def test_einfuehrung_und_dialoge(qapp, wache):
    from fleech.ui.kiaustauschdialog import KiAustauschDialog
    from fleech.ui.nachbearbeitungdialog import NachbearbeitungDialog
    from fleech.ui.onboarding import OnboardingDialog
    from fleech.usersettings import UserSettings

    OnboardingDialog(UserSettings(), lambda: ["Mikrofon A"], audio=False, netz=False)
    KiAustauschDialog([{"nr": 1, "modell": "m", "anbieter": "ollama", "ms": 1, "eingabe": "e",
                        "antwort": "a", "system": "s"}])
    NachbearbeitungDialog("ein satz", "E-Mail").zeige_ergebnis("Ein Satz.")
    assert not wache.funde, wache.funde
