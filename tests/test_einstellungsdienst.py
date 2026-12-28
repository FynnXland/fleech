"""Speichern und anwenden ohne Oberfläche, dazu die Zeile, die einen Fehlschlag meldet."""

import errno

import pytest

from fleech.ui import autostart
from fleech.ui.einstellungsdienst import Einstellungsdienst, setze_autostart
from fleech.usersettings import UserSettings


@pytest.fixture
def dienst(qapp, tmp_path, monkeypatch):
    import fleech.usersettings as us

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    gemeldet = []
    d = Einstellungsdienst(UserSettings(), gemeldet.append, lambda: [])
    d.gemeldet = gemeldet
    return d


def test_uebernehmen_speichert_und_meldet_den_abschnitt(dienst):
    dienst.settings.sounds.volume = 0.25
    dienst.uebernimm("sounds")
    assert dienst.gemeldet == ["sounds"] and not dienst.gescheitert
    assert UserSettings.load().sounds.volume == 0.25


def test_fehlschlag_bleibt_gemerkt_bis_es_klappt(dienst, monkeypatch):
    """Die Änderung gilt trotzdem: Die App erfährt sie, nur die Datei fehlt."""
    import fleech.einstellungsdatei as datei

    def gesperrt(*_a, **_k):
        raise PermissionError("gesperrt")

    with monkeypatch.context() as m:
        m.setattr(datei.os, "replace", gesperrt)
        dienst.uebernimm("general")
        assert dienst.gescheitert and dienst.gemeldet == ["general"]
        assert dienst.versuche_erneut() is False
    assert dienst.versuche_erneut() is True and not dienst.gescheitert


def test_erneut_zieht_einen_verschluckten_autostart_nach(dienst, monkeypatch):
    an = []
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: False)
    monkeypatch.setattr(autostart, "set_autostart", an.append)
    dienst.settings.general.autostart = True
    dienst.versuche_erneut()
    assert an == [True]


def test_fehlgeschlagener_autostart_loescht_den_wunsch_nicht(monkeypatch):
    """Der reale Fehler: Scheiterte das Schreiben einmal, setzte Fleech den Wunsch auf
    False — und der nächste Start LÖSCHTE den Eintrag dann aktiv."""
    monkeypatch.setattr(autostart, "set_autostart", lambda _an: False)
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: False)
    monkeypatch.setattr(autostart, "blocked_by_system", lambda: False)
    s = UserSettings()
    assert "Antivirus" in setze_autostart(s, True) and s.general.autostart is True
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: True)
    assert setze_autostart(s, True) == ""
    monkeypatch.setattr(autostart, "blocked_by_system", lambda: True)
    assert "Task-Manager" in setze_autostart(s, True)


def test_pille_bearbeiten_meldet_nur_wechsel(dienst):
    laeuft, gehoert = [], []
    dienst.pille_in_arbeit.connect(gehoert.append)
    dienst.schalte_pille_um()                          # ohne App dahinter: nichts
    dienst.overlay_hooks = {"edit_toggle": lambda: laeuft.append(1) or len(laeuft) % 2 == 1}
    dienst.schalte_pille_um()
    dienst.setze_pille_in_arbeit(True)
    dienst.setze_pille_in_arbeit(False)
    assert gehoert == [True, False]


def test_fuss_nennt_den_grund_und_schweigt_sonst(qapp):
    from fleech.ui.weg.speicherfuss import Speicherfuss, fehlergrund

    assert "gesperrt" in fehlergrund(PermissionError())
    assert "Platz" in fehlergrund(OSError(errno.ENOSPC, "voll"))
    assert "schreiben" in fehlergrund(ValueError())
    versucht = []
    fuss = Speicherfuss(lambda: versucht.append(1))
    assert fuss.isHidden()
    fuss.melde(False, PermissionError())
    assert not fuss.isHidden() and "gesperrt" in fuss._fehler.text()
    fuss._erneut.click()
    fuss.melde(True)
    assert versucht == [1] and fuss.isHidden()
