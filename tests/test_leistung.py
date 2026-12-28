"""Gemessener Speicher und die Gruende, warum die KI ihn zuletzt freigab."""

from fleech import speicherbedarf as sb
from fleech.ui.weg.freigaben import Freigaben
from fleech.usersettings import UserSettings

def test_messung_zaehlt_nur_fleech_und_die_ki(monkeypatch):
    monkeypatch.setattr(sb, "_prozesse", lambda: ({1}, {7, 8}, 100, 200))
    monkeypatch.setattr(sb, "_gpu_je_prozess", lambda: {1: 10, 7: 20, 8: 5, 99: 1000})
    monkeypatch.setattr(sb, "_gpu_gesamt", lambda: 4096)
    assert sb.messe() == sb.Stand(100, 200, 10, 25, 4096)
    monkeypatch.setattr(sb, "_gpu_je_prozess", lambda: 1 / 0)
    assert sb.messe() == sb.Stand(100, 200)
    assert sb._ist_ki("llama-server.exe") and not sb._ist_ki("ollama app.exe")


def test_kein_spiel_legt_eine_ausnahme_an(qapp, tmp_path, monkeypatch):
    import fleech.usersettings as us
    from fleech.ui.einstellungsdienst import Einstellungsdienst
    from PySide6.QtWidgets import QPushButton

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    s, gemeldet = UserSettings(), []
    dienst = Einstellungsdienst(s, gemeldet.append, lambda: [], leistung_hooks={
        "freigaben": lambda: [(0, "länger nicht diktiert", ""), (0, "Spiel (Demo)", "Demo.exe")]})
    liste = Freigaben(dienst)
    liste.zeige()
    knopf, = liste.findChildren(QPushButton)
    knopf.click()
    assert s.focus.gaming_exceptions == ["Demo.exe"] and "focus" in gemeldet
    assert not [k for k in liste.findChildren(QPushButton) if k.parent() is not None]


def test_freigaben_merken_grund_und_programm():
    import types

    from fleech.ui.desktopapp.status import merke_freigabe

    app = types.SimpleNamespace()
    merke_freigabe(app, "Spiel (Demo)", "Demo.exe")
    assert [(g, p) for _t, g, p in app._ki_freigaben] == [("Spiel (Demo)", "Demo.exe")]
