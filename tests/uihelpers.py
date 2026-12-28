"""Gemeinsame Helfer der Qt-Smoke-Tests.

Liegt neben den Testdateien, damit mehrere Gruppen dasselbe Hauptfenster
aufbauen koennen, ohne den Aufbau zu kopieren.
"""

from fleech.usersettings import UserSettings
from fleech.version import APP_VERSION


def warte_statistik(fenster_oder_seite):
    """Die Statistik rechnet im Hintergrund; hier warten, bis dasteht, was gefragt war."""
    import time

    from PySide6.QtWidgets import QApplication

    seite = getattr(fenster_oder_seite, "insights", fenster_oder_seite)
    ende = time.monotonic() + 20
    while seite._bote.laeuft or seite._offen:
        assert time.monotonic() < ende, "Statistik kam nicht"
        QApplication.processEvents()
        time.sleep(0.002)
    return seite


def make_main_window(tmp_path, monkeypatch, with_data=False):
    import time

    import fleech.usersettings as us

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    from fleech.history import DictationRecord, HistoryStore
    from fleech.ui.einstellungsdienst import Einstellungsdienst
    from fleech.ui.main_window import MainWindow

    settings = UserSettings()
    # Wie in der App, dort kommen sie immer aus `load()`: Ohne Version gälte eine
    # gespeicherte Datei beim nächsten Laden als eine von vor 5.12.0.
    settings.general.last_version = APP_VERSION
    store = HistoryStore(tmp_path / "history.db")
    if with_data:
        for i, app_name in enumerate(("Code.exe", "comet.exe", "Code.exe")):
            store.add(DictationRecord(
                ts=time.time() - i * 3600, raw=f"also äh eintrag {i} halt",
                cleaned=f"Eintrag {i} ist fertig geworden.", audio_seconds=3.0,
                app=app_name,
            ))
    changed = []
    dienst = Einstellungsdienst(settings, changed.append, lambda: ["Mikrofon A"])
    window = MainWindow(settings, store, dienst, lambda: changed.append("tray"))
    return window, dienst, store, settings, changed
