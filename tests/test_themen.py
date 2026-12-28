"""Hell und dunkel: Auswahl beim Start, gleiche Token, unveränderte Pille."""

import ast
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fleech.ui import themenwahl

UI = Path(__file__).resolve().parents[1] / "fleech" / "ui"


def lade_theme(thema: str):
    """`theme.py` ein zweites Mal laden, im gewünschten Thema — ohne das Modul zu
    berühren, aus dem die übrigen Tests ihre Farben haben."""
    vorher = os.environ.get("FLEECH_THEMA")
    os.environ["FLEECH_THEMA"] = thema
    try:
        spec = importlib.util.spec_from_file_location(f"fleech.ui._theme_{thema}", UI / "theme.py")
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return modul
    finally:
        if vorher is None:
            os.environ.pop("FLEECH_THEMA")
        else:
            os.environ["FLEECH_THEMA"] = vorher


def test_folgt_windows(monkeypatch):
    monkeypatch.delenv("FLEECH_THEMA", raising=False)
    monkeypatch.setattr(themenwahl.sys, "platform", "win32")
    monkeypatch.setattr(themenwahl, "_windows_ist_hell", lambda: True)
    assert themenwahl.thema() == "hell"
    monkeypatch.setattr(themenwahl, "_windows_ist_hell", lambda: False)
    assert themenwahl.thema() == "dunkel"


def test_ohne_windows_bleibt_es_dunkel(monkeypatch):
    monkeypatch.delenv("FLEECH_THEMA", raising=False)
    monkeypatch.setattr(themenwahl.sys, "platform", "linux")
    assert themenwahl.thema() == "dunkel"


def test_fehlender_windows_wert_ist_kein_fehler(monkeypatch):
    winreg = pytest.importorskip("winreg")

    def fehlt(*_a):
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "OpenKey", fehlt)
    assert themenwahl._windows_ist_hell() is False


def test_themen_unterscheiden_sich_und_die_pille_nicht():
    d, h = lade_theme("dunkel"), lade_theme("hell")
    assert d.BG != h.BG and d.TEXT != h.TEXT
    for name in ("PILLE_AKZENT", "PILLE_TEXT", "PILLE_TOENUNG", "TRAY_RUHE", "TRAY_ARBEIT",
                 "AUFNAHME", "FEHLER_SYMBOL", "MODUS_FARBEN"):
        assert getattr(d, name) == getattr(h, name), name


def test_pille_und_tray_nehmen_nur_themenfeste_werte():
    """Sonst stünde im hellen Thema dunkle Schrift auf der dunklen Pille."""
    d, h = lade_theme("dunkel"), lade_theme("hell")
    dateien = [*(UI / "overlaypille").glob("*.py"), UI / "overlay_qt.py",
               UI / "profilepicker.py", UI / "tray.py"]
    wechselnd = []
    for pfad in dateien:
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.ImportFrom) and (knoten.module or "").endswith("theme"):
                for n in knoten.names:
                    wert = getattr(d, n.name)
                    if isinstance(wert, (str, dict)) and wert != getattr(h, n.name):
                        wechselnd.append(f"{pfad.name}: {n.name}")
    assert not wechselnd, wechselnd


def test_gesperrte_pillenknoepfe_haengen_nicht_an_der_fensterpalette(qapp):
    """Qt graut Symbole anhand der App-Palette aus — ✕, ✓ und ⏸ sahen dadurch im hellen
    Thema anders aus als im dunklen."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QIcon, QPalette

    from fleech.ui.overlaypille.bausteine import _glyph_icon

    vorher, bilder = QPalette(qapp.palette()), []
    try:
        for grund in ("#000000", "#FFFFFF"):
            pal = QPalette(vorher)
            pal.setColor(QPalette.Window, QColor(grund))
            qapp.setPalette(pal)
            bilder.append(_glyph_icon("check").pixmap(QSize(24, 24), QIcon.Disabled).toImage())
    finally:
        qapp.setPalette(vorher)
    assert bilder[0] == bilder[1]


def test_helles_thema_kommt_in_der_oberflaeche_an():
    """Eigener Prozess: Die Farben stehen nach dem ersten Import fest."""
    code = ("from PySide6.QtWidgets import QApplication; app = QApplication([]);"
            "from fleech.ui import grundstil; grundstil.wende_an(app);"
            "from PySide6.QtGui import QPalette; p = app.palette();"
            "print(p.color(QPalette.Window).lightness(), p.color(QPalette.Text).lightness())")
    umgebung = dict(os.environ, FLEECH_THEMA="hell", QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", code], cwd=UI.parents[1], env=umgebung,
                       capture_output=True, text=True, timeout=60)
    grund, schrift = map(int, r.stdout.split()[-2:])
    assert grund > 200 and schrift < 60, r.stderr
