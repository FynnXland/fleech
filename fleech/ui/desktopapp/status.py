"""Was das Statusfeld der Seitenleiste zeigt: Zustand der KI, Diktiertaste, Mikrofon.

Funktionen statt eines Mixins: `_keep_llm_warm` und `_unload_llms_async` werden in Tests
auf schlichten Attrappen aufgerufen, die keine Mixin-Methoden haben (wie
`vorerkennung.abschnitte_ergebnis`).
"""

from __future__ import annotations

from ...hotkey import HotkeySpec


def melde_ki(app, art: str, grund: str = "") -> None:
    """Aus jedem Thread: ueber den Bus ins Statusfeld. Ohne Bus passiert nichts."""
    signal = getattr(getattr(app, "bus", None), "ki_status", None)
    if signal is not None:
        signal.emit(art, grund)


def merke_freigabe(app, grund: str, prozess: str = "") -> None:
    """Fuer „Zuletzt freigegeben" (Einstellungen → Leistung). Nur im Speicher: Was in
    welchem Programm lief, muss nicht auf die Platte."""
    import time
    from collections import deque

    liste = app.__dict__.setdefault("_ki_freigaben", deque(maxlen=20))
    liste.append((time.time(), grund, prozess))


def spiel_grund(programm: str) -> str:
    from ...i18n import tr

    return tr("Spiel ({name})", name=(programm or "?").removesuffix(".exe"))


def taste_text(roh: str) -> str:
    try:
        return HotkeySpec.parse(roh).display()
    except (ValueError, TypeError):
        return ""


def kurzname(geraet: str) -> str:
    """„Mikrofon (Scarlett Solo USB)" → „Scarlett Solo USB": Das Wort davor steht im
    Statusfeld schon, und Windows nennt fast jedes Geraet so."""
    geraet = (geraet or "").strip()
    if geraet.endswith(")") and "(" in geraet:
        return geraet[geraet.index("(") + 1:-1].strip() or geraet
    return geraet


def zeige_geraete(app) -> None:
    """GUI-Thread: Taste, Mikrofon und — bei Cloud oder „Ohne KI" — den Anbieter."""
    from ...i18n import tr
    from ...llm.providers import AUS, anbieter

    s = app.settings
    app.window.leiste.status.setze_geraete(
        taste_text(s.recording.hotkey),
        kurzname(str(s.recording.microphone or "")) or tr("Windows-Standard"))
    eintrag = anbieter(s.ki.anbieter)
    if eintrag.id == AUS:
        melde_ki(app, "aus")
    elif not eintrag.lokal:
        melde_ki(app, "cloud", tr(eintrag.name))
