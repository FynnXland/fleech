"""Tonaufnahmen je Diktat (`fleech/tonarchiv.py`, 6.6.7): nur auf Wunsch, nur
verschluesselt, und nie laenger als der Verlaufseintrag."""

import time
from types import SimpleNamespace

import numpy as np
import pytest

from fleech import tresor
from fleech.history import DictationRecord, HistoryStore
from fleech.tonarchiv import TonArchiv
from fleech.usersettings import UserSettings

RATE = 16000
TON = (0.3 * np.sin(np.linspace(0, 900, RATE + 123))).astype(np.float32)


def _diktat(store, ts=None):
    nr = store.add(DictationRecord(ts=ts or time.time(), raw="roh", cleaned="Sauber.",
                                   audio_seconds=1.0))
    assert store.ton.speichere(nr, TON, RATE)
    return nr


def test_hin_und_zurueck_verlustfrei_und_verschluesselt(tmp_path):
    a = TonArchiv(tmp_path / "ton")
    assert a.bestand() == (0, 0) and a.lies(1) is None
    a.speichere(1, TON, RATE)
    audio, rate = a.lies(1)
    assert rate == RATE and len(audio) == len(TON)
    assert np.abs(audio - TON).max() < 1e-4
    roh = (tmp_path / "ton" / "1.ton").read_bytes()
    assert tresor.ist_umschlag(roh) and b"fLaC" not in roh


def test_unverschluesselte_oder_veraenderte_datei_wird_abgelehnt(tmp_path):
    a = TonArchiv(tmp_path)
    a.speichere(1, TON, RATE)
    roh = a.umschlag(1)
    a.lege_ab(1, roh[:-1] + bytes([roh[-1] ^ 1]))
    with pytest.raises(tresor.Unlesbar):
        a.lies(1)
    a.lege_ab(2, b"fLaC klartext")
    with pytest.raises(tresor.Unlesbar):
        a.lies(2)


def test_ton_geht_mit_dem_diktat_und_kommt_mit_rueckgaengig_wieder(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    bleibt, weg = _diktat(store), _diktat(store)
    sicherung = store.entnehme(weg)
    assert store.ton.lies(weg) is None and store.ton.lies(bleibt) is not None
    assert store.lege_zurueck(sicherung)
    assert len(store.ton.lies(weg)[0]) == len(TON)
    store.delete(weg)
    assert store.ton.bestand()[0] == 1
    store.clear()
    assert store.ton.bestand() == (0, 0)


def test_aufbewahrungsfrist_nimmt_den_ton_mit(tmp_path):
    store = HistoryStore(tmp_path / "h.db", aufbewahrung_tage=30)
    neu = _diktat(store)
    alt = _diktat(store, time.time() - 40 * 86400)
    store.aufbewahren()
    assert store.ton.lies(alt) is None and store.ton.lies(neu) is not None


def test_ueber_der_grenze_gehen_die_aeltesten(tmp_path):
    a = TonArchiv(tmp_path)
    a.speichere(9, TON, RATE)
    a.grenze = int(a.bestand()[1] * 2.5)
    for nr in (10, 11, 12):               # 9 < 10: nach Zahl, nicht nach Buchstaben
        a.speichere(nr, TON, RATE)
    assert sorted(a._dateien()) == [11, 12]


def test_fehler_beim_speichern_stoert_nicht(tmp_path, monkeypatch):
    monkeypatch.setattr(tresor, "schuetze", lambda *a: (_ for _ in ()).throw(OSError("voll")))
    assert TonArchiv(tmp_path).speichere(1, TON, RATE) is False


@pytest.mark.parametrize("an, nummer, erwartet", [(False, 5, 0), (True, None, 0), (True, 5, 1)])
def test_ohne_schalter_kommt_kein_ton_auf_die_platte(tmp_path, monkeypatch, an, nummer, erwartet):
    from fleech.ui.desktopapp import datenschutz

    class Sofort:
        def __init__(self, target, args, **_): self.start = lambda: target(*args)

    monkeypatch.setattr(datenschutz.threading, "Thread", Sofort)
    s = UserSettings()
    assert s.general.ton_speichern is False          # Vorgabe
    s.general.ton_speichern = an
    app = SimpleNamespace(settings=s, store=SimpleNamespace(ton=TonArchiv(tmp_path / "ton")),
                          config=SimpleNamespace(audio=SimpleNamespace(samplerate=RATE)),
                          bus=SimpleNamespace(history_changed=SimpleNamespace(emit=lambda: None)))
    app._speichere_ton = lambda *a: datenschutz.DatenschutzMixin._speichere_ton(app, *a)
    datenschutz.DatenschutzMixin._hebe_ton_auf(app, nummer, TON)
    assert app.store.ton.bestand()[0] == erwartet


def test_bestandstext():
    from fleech.ui.settings.datenschutz import ton_bestand

    assert ton_bestand(0, 0) == "Keine Aufnahmen gespeichert."
    assert ton_bestand(1, 2048) == "1 Aufnahme · 2 KB"
    assert ton_bestand(12, 9 * 1024 ** 2).startswith("12 Aufnahmen · 9")
