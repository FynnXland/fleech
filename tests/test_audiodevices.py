"""PortAudios Geraeteliste nachziehen, wenn Windows ein Mikrofon dazubekommt.

Real am 2026-11-20: Ein per USB eingesteckter DualSense meldete sein
Kopfhoerermikrofon an, die MME-Nummern rutschten, und Fleechs alter Index fuer das
Scarlett oeffnete ab da das Controller-Mikrofon, also Stille. Diese Tests spielen
genau diesen Ablauf mit einem nachgebauten sounddevice durch.
"""

import pytest

from fleech import audio, audiodevices

MAPPER = "Microsoft Soundmapper - Input"
VORHER = ("Mikrofon (Scarlett Solo USB)", "CABLE Output (VB-Audio Virtual ")
NACHHER = ("Kopfhörermikrofon (2- DualSense",) + VORHER


def _geraete(namen):
    liste = [{"name": MAPPER, "hostapi": 0, "max_input_channels": 2}]
    liste += [{"name": n, "hostapi": 0, "max_input_channels": 2} for n in namen]
    # Dasselbe Scarlett unter WASAPI: macht den Namen mehrdeutig wie unter Windows.
    liste.append({"name": "Mikrofon (Scarlett Solo USB)", "hostapi": 1,
                  "max_input_channels": 2})
    return liste


class _Strom:
    def __init__(self):
        self.closed = False


class _Ton:
    def __init__(self):
        self.stream = _Strom()


class FakeSd:
    """sounddevice im Kleinen: Die Liste aendert sich erst beim Neueinlesen."""

    class default:
        hostapi = 0

    def __init__(self, namen, windows):
        self._liste = _geraete(namen)
        self._windows = windows      # was PortAudio beim naechsten Einlesen saehe
        self.neu_eingelesen = 0
        self.ton_gestoppt = 0
        self._last_callback = None

    def query_hostapis(self):
        return [{"name": "MME"}, {"name": "Windows WASAPI"}]

    def query_devices(self):
        return self._liste

    def stop(self):
        self.ton_gestoppt += 1
        if self._last_callback is not None:
            self._last_callback.stream.closed = True

    def _terminate(self):
        self._liste = None

    def _initialize(self):
        self._liste = _geraete(self._windows)
        self.neu_eingelesen += 1


@pytest.fixture(autouse=True)
def _frischer_stand(monkeypatch):
    monkeypatch.setattr(audiodevices, "_vergeblich", None)
    monkeypatch.setattr(audiodevices, "_offen", audiodevices.weakref.WeakSet())


def _windows_meldet(monkeypatch, namen):
    monkeypatch.setattr(audiodevices, "windows_mikrofone", lambda: tuple(namen))


def test_unveraenderte_geraete_lesen_nicht_neu_ein(monkeypatch):
    sd = FakeSd(VORHER, VORHER)
    _windows_meldet(monkeypatch, VORHER)
    assert audiodevices.aktuell_halten(sd) is False
    assert sd.neu_eingelesen == 0


def test_neues_mikrofon_liest_neu_ein(monkeypatch):
    sd = FakeSd(VORHER, NACHHER)
    _windows_meldet(monkeypatch, NACHHER)
    assert audiodevices.aktuell_halten(sd) is True
    assert sd.neu_eingelesen == 1
    assert audiodevices.portaudio_mikrofone(sd) == NACHHER
    # Danach passt alles: kein zweites Neueinlesen beim naechsten Diktat.
    assert audiodevices.aktuell_halten(sd) is False
    assert sd.neu_eingelesen == 1


def test_der_name_findet_nach_dem_einstecken_das_richtige_geraet(monkeypatch):
    """Der eigentliche Fehler: Vorher kam Index 1 heraus, das ist jetzt der DualSense."""
    monkeypatch.setattr(audio.sys, "platform", "win32")
    sd = FakeSd(VORHER, NACHHER)
    monkeypatch.setitem(__import__("sys").modules, "sounddevice", sd)
    _windows_meldet(monkeypatch, VORHER)
    assert audio.resolve_input_device("Mikrofon (Scarlett Solo USB)") == 1

    _windows_meldet(monkeypatch, NACHHER)    # Controller eingesteckt
    index = audio.resolve_input_device("Mikrofon (Scarlett Solo USB)")
    assert sd.query_devices()[index]["name"] == "Mikrofon (Scarlett Solo USB)"
    assert index == 2


def test_offener_eigener_strom_verhindert_das_neueinlesen(monkeypatch):
    sd = FakeSd(VORHER, NACHHER)
    _windows_meldet(monkeypatch, NACHHER)
    strom = audiodevices.merke(_Strom())
    assert audiodevices.aktuell_halten(sd) is False
    assert sd.neu_eingelesen == 0
    strom.closed = True                      # Aufnahme vorbei → jetzt darf es
    assert audiodevices.aktuell_halten(sd) is True


def test_ein_laufender_ton_wird_vorher_geschlossen(monkeypatch):
    """Sonst zeigte sd.play's Strom nach dem Neustart auf freigegebenen Speicher."""
    sd = FakeSd(VORHER, NACHHER)
    sd._last_callback = _Ton()
    _windows_meldet(monkeypatch, NACHHER)
    assert audiodevices.aktuell_halten(sd) is True
    assert sd.ton_gestoppt == 1
    assert sd._last_callback.stream.closed


def test_vergebliches_neueinlesen_wiederholt_sich_nicht(monkeypatch):
    """Kennt winmm ein Geraet, das PortAudio auslaesst, passen die Listen nie."""
    sd = FakeSd(VORHER, VORHER)              # PortAudio sieht das neue Geraet nicht
    _windows_meldet(monkeypatch, NACHHER)
    assert audiodevices.aktuell_halten(sd) is True
    assert audiodevices.aktuell_halten(sd) is False
    assert sd.neu_eingelesen == 1


def test_ohne_windows_liste_passiert_nichts(monkeypatch):
    sd = FakeSd(VORHER, NACHHER)
    monkeypatch.setattr(audiodevices, "windows_mikrofone", lambda: None)
    assert audiodevices.aktuell_halten(sd) is False
    assert sd.neu_eingelesen == 0


def test_recorder_meldet_seinen_strom_an(monkeypatch):
    erzeugt = []

    class _Sd:
        class PortAudioError(Exception):
            pass

        def InputStream(self, **_):
            erzeugt.append(_Strom())
            return erzeugt[-1]

    rec = audio.Recorder()
    strom = rec._open_stream(_Sd(), None, 16000)
    assert strom in audiodevices._offen


def test_winmm_liste_ist_auf_windows_lesbar():
    namen = audiodevices.windows_mikrofone()
    if __import__("sys").platform == "win32":
        assert isinstance(namen, tuple)
    else:
        assert namen is None
