"""Hell oder dunkel? Einmal beim Start gelesen, vor dem ersten Farbwert.

Fleech folgt dem App-Thema von Windows („Einstellungen → Personalisierung → Farben“).
Ein Wechsel wirkt nach dem Neustart, wie bei der Sprache: Die Farben stehen fest in
gut 200 Stylesheets, die beim Bauen der Fenster entstehen.

Unter Linux bleibt es vorerst dunkel. `FLEECH_THEMA=hell|dunkel` geht immer vor —
für Tests und zum Ansehen beider Fassungen.
"""

from __future__ import annotations

import os
import sys

DUNKEL, HELL = "dunkel", "hell"
_SCHLUESSEL = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _windows_ist_hell() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SCHLUESSEL) as k:
            return bool(winreg.QueryValueEx(k, "AppsUseLightTheme")[0])
    except OSError:
        return False  # Wert fehlt: beim bisherigen Aussehen bleiben


def thema() -> str:
    wunsch = os.environ.get("FLEECH_THEMA", "").strip().lower()
    if wunsch in (DUNKEL, HELL):
        return wunsch
    if sys.platform == "win32" and _windows_ist_hell():
        return HELL
    return DUNKEL
