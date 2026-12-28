"""Verzeichnis der Einstellungen: welcher Satz welches Feld ändert und wo er steht.

Die Stationen bauen ihre Sätze daraus, die Suche (Bauplan, Schritt 7) findet sie darüber.
Ohne Qt. Noch steht hier nur, was schon umgezogen ist; Wörter, Format und Allgemein folgen.
"""

from __future__ import annotations

from typing import NamedTuple

from ...i18n import N_

HAKEN = ""      # Schlüssel für das Kästchen vor dem Satz


class Einstellung(NamedTuple):
    satz: str
    felder: dict[str, str]        # Platzhalter im Satz → „bereich.feld“ in `usersettings`
    station: str
    suche: tuple[str, ...]        # bisherige Bezeichnungen und Wörter, die jemand tippen würde


def _stimme(satz: str, felder: dict[str, str], *suche: str) -> Einstellung:
    return Einstellung(satz, felder, "stimme", suche)


EINSTELLUNGEN: dict[str, Einstellung] = {
    # -- Taste
    "taste": _stimme(
        N_("Zum Diktieren {taste} {modus}."),
        {"taste": "recording.hotkey", "modus": "recording.mode"},
        N_("Diktiertaste"), N_("Bedienmodus"), N_("Tastenkombination")),
    "pause": _stimme(
        N_("Pause und weiter mit {pause}. Solange nimmt Fleech nichts auf."),
        {"pause": "recording.pause_hotkey"}, N_("Pause")),
    "sprechpause": _stimme(
        N_("Beim Anstupsen endet das Diktat nach {stille} Stille."),
        {"stille": "freihand.stille_s"}, N_("Sprechpause bis Ende")),
    # -- Mikrofon
    "mikrofon": _stimme(
        N_("Fleech hört auf {mikrofon}."),
        {"mikrofon": "recording.microphone"}, N_("Mikrofon"), N_("Headset")),
    "gesperrt": _stimme(
        N_("Nie als Mikrofon benutzen, je Zeile ein Teil des Namens. "
           "Geräte wie Stereomix erkennt Fleech selbst."),
        {"liste": "recording.blocked_devices"}, N_("Gesperrte Geräte")),
    # -- Während du sprichst
    "andere_apps": _stimme(
        N_("Andere Apps werden {fokus}, auf {rest}."),
        {"fokus": "audio_focus.mode", "rest": "audio_focus.duck_level"},
        N_("Fokus-Modus"), N_("Restlautstärke anderer Apps"), N_("Musik leiser")),
    "pille": _stimme(
        N_("Die Pille erscheint {wann}, {platz}, Größe {groesse}. Stört sie beim "
           "Diktieren, zieh sie beiseite: Danach ist sie wieder hier."),
        {"wann": "overlay.visibility", "platz": "overlay.position", "groesse": "overlay.size"},
        N_("Sichtbarkeit"), N_("Position"), N_("Größe"), N_("Pille verstecken")),
    "pille_dauer": _stimme(
        N_("Bei „kurz danach“ bleibt sie noch {dauer} stehen."),
        {"dauer": "overlay.auto_hide_seconds"}, N_("Auto-Hide nach")),
    "pille_bildschirm": _stimme(
        N_("Die Pille folgt dem Bildschirm mit der Maus."),
        {HAKEN: "overlay.follow_mouse_screen"}, N_("Folgt dem Maus-Bildschirm")),
    "pille_text": _stimme(
        N_("Über der Pille steht kurz der erkannte Text."),
        {HAKEN: "overlay.show_transcript"}, N_("Erkannten Text über der Pille zeigen")),
    "pille_klicks": _stimme(
        N_("Mausklicks gehen durch die Pille hindurch, auch durch ✕, ✓ und Pause. "
           "Ziehen lässt sie sich dann nur mit „Pille bearbeiten“."),
        {HAKEN: "overlay.click_through"}, N_("Click-Through")),
    "pille_aussehen": _stimme(
        N_("Deckkraft {deckkraft}, Innenabstand {rand}, Knöpfe {knoepfe}."),
        {"deckkraft": "overlay.opacity", "rand": "overlay.edge_left",
         "knoepfe": "overlay.separate_islands"},
        N_("Transparenz"), N_("Pillen-Rand"), N_("Rand-Buttons")),
    "pille_pegel": _stimme(
        N_("Die Pegelanzeige schlägt mit {pegel} Stärke aus. Das ändert nur die Anzeige, "
           "nicht die Aufnahme."),
        {"pegel": "overlay.level_gain"}, N_("Pegel-Empfindlichkeit")),
    "toene": _stimme(
        N_("Töne spielen, {laut} laut, Klang {klang}."),
        {HAKEN: "sounds.enabled", "laut": "sounds.volume", "klang": "sounds.preset"},
        N_("Töne"), N_("Lautstärke"), N_("Klangstil")),
    "einzelne_toene": _stimme(
        N_("Zu hören bei: {start} {stopp} {eingefuegt} {fehler}"),
        {"start": "sounds.start", "stopp": "sounds.stop", "eingefuegt": "sounds.commit",
         "fehler": "sounds.error"},
        N_("Start der Aufnahme"), N_("Stopp der Aufnahme"), N_("Text eingefügt"),
        N_("Fehler/Fallback")),
    # -- Spiele und Ruhe
    "spiele": _stimme(
        N_("Spiele und Vollbild erkennen: Dann erscheint die Pille {spielpille}, und Töne "
           "spielen mit {spiellaut} ihrer Lautstärke."),
        {HAKEN: "focus.gaming_detection", "spielpille": "focus.gaming_overlay",
         "spiellaut": "focus.gaming_sound_factor"},
        N_("Vollbild-/Spiel-Erkennung"), N_("Pille im Spiel"),
        N_("Fleech-eigene Töne im Spiel")),
    "kein_spiel": _stimme(
        N_("Nie als Spiel behandeln, mehrere Programme mit Komma getrennt."),
        {"liste": "focus.gaming_exceptions"}, N_("Ausnahmen (Prozesse)")),
    "nicht_stoeren": _stimme(
        N_("„Nicht stören“ von Windows beachten: Dann zeigt Fleech nur Wichtiges."),
        {HAKEN: "focus.respect_dnd"}, N_("„Nicht stören“ von Windows beachten")),
    "stumm": _stimme(
        N_("Bei „Nicht stören“ auch keine Töne spielen."),
        {HAKEN: "focus.dnd_mute_sounds"}, N_("Töne bei „Nicht stören“ stumm")),
    "wichtiger_ton": _stimme(
        N_("Wichtige Benachrichtigungen kommen mit einem Ton."),
        {HAKEN: "focus.notification_sounds"}, N_("Ton bei wichtigen Benachrichtigungen")),
}
