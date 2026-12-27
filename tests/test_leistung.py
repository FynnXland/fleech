"""Einstellungen → Leistung: drei Stufen, gemessener Speicher, Gruende der Freigabe."""

import pytest

from fleech import speicherbedarf as sb
from fleech.ui.settings.leistung import (
    AUSGEWOGEN, IMMER, SPARSAM, Belegung, Bereitschaft, Freigaben, gb, setze_stufe, stufe,
)
from fleech.usersettings import UserSettings

GB = 1024 ** 3


@pytest.mark.parametrize("warm, minuten, erwartet", [
    ("always", 10, IMMER), ("smart", 30, AUSGEWOGEN), ("smart", 10, AUSGEWOGEN),
    ("smart", 3, SPARSAM), ("off", 30, "")])
def test_gespeicherte_werte_ergeben_eine_stufe(warm, minuten, erwartet):
    a = UserSettings().advanced
    a.llm_keep_warm, a.llm_idle_unload_minutes = warm, minuten
    assert stufe(a) == erwartet


def test_stufe_setzen_und_zurueck():
    a = UserSettings().advanced
    for wahl in (IMMER, SPARSAM, AUSGEWOGEN):
        setze_stufe(a, wahl)
        assert stufe(a) == wahl
    assert (a.llm_keep_warm, a.llm_idle_unload_minutes) == ("smart", 30)


def test_klick_auf_die_schon_gewaehlte_stufe_aendert_die_minuten_nicht(qapp):
    """Wer 10 Minuten eingestellt hat, ist auf „Ausgewogen" — ein Klick darauf darf die
    eigene Zahl nicht still auf 30 setzen."""
    a = UserSettings().advanced
    a.llm_idle_unload_minutes = 10
    b = Bereitschaft(a)
    gemeldet = []
    b.gewaehlt.connect(gemeldet.append)
    assert "10 Minuten" in b.karten[AUSGEWOGEN].satz.text()
    b.karten[AUSGEWOGEN].knopf.click()
    assert a.llm_idle_unload_minutes == 10 and not gemeldet
    b.karten[IMMER].knopf.click()
    assert a.llm_keep_warm == "always" and gemeldet == [IMMER]
    assert b.karten[IMMER].knopf.isChecked() and not b.karten[AUSGEWOGEN].knopf.isChecked()


def test_belegung_zeigt_messwerte_und_gibt_nichts_vor(qapp):
    b = Belegung(messen=lambda: sb.Stand())
    b.zeige(sb.Stand(GB // 2, GB, 2 * GB, 3 * GB, 12 * GB))
    assert [w.text() for _b, w in b._zeilen] == ["2,0 GB", "3,0 GB"]
    assert b._zeilen[1][0].share == 0.25 and "12,0 GB" in b._satz.text()
    b.zeige(sb.Stand(GB, GB))
    assert [w.text() for _b, w in b._zeilen] == ["nicht messbar"] * 2
    assert gb(None) == "nicht messbar"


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
    from fleech.ui.settings_window import SettingsPanel
    from PySide6.QtWidgets import QPushButton

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    s, gemeldet = UserSettings(), []
    panel = SettingsPanel(s, gemeldet.append, lambda: [], leistung_hooks={
        "freigaben": lambda: [(0, "länger nicht diktiert", ""), (0, "Spiel (Demo)", "Demo.exe")]})
    liste = panel.findChild(Freigaben)
    liste.zeige()
    knopf, = liste.findChildren(QPushButton)
    knopf.click()
    assert s.focus.gaming_exceptions == ["Demo.exe"] and "focus" in gemeldet
    assert "Demo.exe" in panel._ausnahmen_feld.text()
    assert not [k for k in liste.findChildren(QPushButton) if k.parent() is not None]


def test_freigaben_merken_grund_und_programm():
    import types

    from fleech.ui.desktopapp.status import merke_freigabe

    app = types.SimpleNamespace()
    merke_freigabe(app, "Spiel (Demo)", "Demo.exe")
    assert [(g, p) for _t, g, p in app._ki_freigaben] == [("Spiel (Demo)", "Demo.exe")]
