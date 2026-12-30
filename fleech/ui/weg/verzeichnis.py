"""Verzeichnis der Einstellungen: welcher Satz welches Feld ändert und wo er steht.

Die Stationen bauen ihre Sätze daraus, die Suche (Bauplan, Schritt 7) findet sie darüber.
Ohne Qt. Einträge ohne Feld sind Taten („Verlauf löschen“) oder stehen bei jedem Format
einzeln: Auch sie soll die Suche finden.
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


def _woerter(satz: str, felder: dict[str, str], *suche: str) -> Einstellung:
    return Einstellung(satz, felder, "woerter", suche)


def _format(satz: str, felder: dict[str, str], *suche: str) -> Einstellung:
    return Einstellung(satz, felder, "format", suche)


def _allgemein(satz: str, felder: dict[str, str], *suche: str) -> Einstellung:
    return Einstellung(satz, felder, "allgemein", suche)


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
    # -- Wörter: Sprache
    "sprache": _woerter(
        N_("Du sprichst {sprache}. Fleech erkennt das mit {erkennung}."),
        {"sprache": "general.language", "erkennung": "advanced.stt_modell"},
        N_("Diktiersprache"), N_("Spracherkennung"), N_("Whisper"), N_("Nano"),
        N_("Automatisch (mehrsprachig)")),
    "grafikkarte": _woerter(
        N_("Auf der Grafikkarte erkennen. Ohne Haken rechnet der Prozessor, das dauert "
           "deutlich länger."),
        {HAKEN: "advanced.prefer_gpu"}, N_("Spracherkennung auf der Grafikkarte"), N_("GPU")),
    "vorschau": _woerter(
        N_("Schon beim Sprechen grob über der Pille zeigen, was ankommt. Das braucht ein "
           "zweites kleines Modell, rund 0,5 GB Grafikspeicher."),
        {HAKEN: "overlay.live_preview"}, N_("Live-Vorschau in der Pille")),
    # -- Wörter: deine Wörter
    "woerter": _woerter(
        N_("Diese Schreibweisen kennt Fleech. Klick auf einen Eintrag, um "
           "ihn zu ändern."),
        {"liste": "output.dictionary"}, N_("Wörterbuch"), N_("Eintrag einsprechen"),
        N_("Textersetzung"), N_("Eigennamen")),
    "gedaechtnis": _woerter(
        N_("Fachbegriffe aus deinen Apps merken und beim Erkennen nutzen."),
        {HAKEN: "advanced.kontext_lernen"}, N_("Gedächtnis"), N_("Gelerntes"),
        N_("Gelerntes vergessen")),
    "ignoriert": _woerter(
        N_("Diese Ersetzungen hast du abgelehnt, Fleech schlägt sie nicht mehr vor. "
           "Entfernst du eine, darf sie wieder kommen."),
        {"liste": "output.dictionary_ignores"}, N_("Ignoriert")),
    "bausteine": _woerter(
        N_("Sagst du das Kürzel, steht genau dieser Text da, ohne KI und Zeichen für Zeichen."),
        {"liste": "output.textbausteine"}, N_("Textbausteine"), N_("Kürzel"), N_("Signatur")),
    # -- Wörter: Zeichen und Befehle
    "zeichen": _woerter(
        N_("Aus „Slash Hunter“ wird „/Hunter“. Das gilt auch für Backslash, Hashtag und "
           "Klammeraffe, wenn noch ein Wort folgt."),
        {HAKEN: "output.spoken_symbols"}, N_("Gesprochene Zeichen schreiben")),
    "befehle": _woerter(
        N_("Nach dem Rufwort {rufwort} führt Fleech Befehle aus, etwa „mach das formeller“."),
        {HAKEN: "output.command_enabled", "rufwort": "output.trigger_word"},
        N_("Safe-Word (Befehle)"), N_("Safe-Word-Befehle aktiv"), N_("Rufwort")),
    "formeln": _woerter(
        N_("Gesprochene Formeln schreibt Fleech {formeln}."),
        {"formeln": "math.enabled"}, N_("Formel-Erkennung"), N_("Mathe"), N_("LaTeX")),
    # -- Format: Formate und Apps
    "formate_an": _format(
        N_("Je nach App ein eigenes Format verwenden."),
        {HAKEN: "profiles.enabled"}, N_("Formate verwenden"), N_("Formate ausschalten")),
    "formate": _format(
        N_("Ein Format bestimmt, was aus deinem Diktat wird und in welchen Apps das gilt. "
           "Klick eins an, um es zu ändern."), {},
        N_("Formate"), N_("Format anlegen"), N_("Apps"), N_("Farbe"), N_("Fenstertitel"),
        N_("Übersetzen in"), N_("Anweisung an die KI ansehen …"),
        N_("Diktat direkt abschicken"), N_("Safe-Word (gesprochen)")),
    "schnellwechsel": _format(
        N_("In {app} bietet der Schnellwechsel nur an, was hier angehakt ist."), {},
        N_("Schnellwechsel")),
    # -- Format: KI
    "wer_formt": _format(
        N_("Den Text formt {ki} und greift dabei {eingriff} ein."),
        {"ki": "ki.anbieter", "eingriff": "output.intervention"},
        N_("Anbieter"), N_("Eingriffsgrad"), "Ollama", "OpenAI", N_("Ohne KI")),
    "schluessel": _format(
        N_("Dein Schlüssel für den Anbieter: {schluessel} {anlegen} {entfernen}"), {},
        N_("API-Schlüssel"), N_("Schlüssel entfernen")),
    "server": _format(
        N_("Der Server steht unter {adresse}."), {"adresse": "ki.adresse"},
        N_("Server-Adresse")),
    "modell": _format(
        N_("Modell: {modell}. {laden}"), {"modell": "ki.modell"}, N_("Modell"),
        N_("Liste laden")),
    "ki_test": _format(N_("Antwortet die KI? {testen}"), {}, N_("Verbindung testen")),
    "ausweichen": _format(
        N_("Antwortet die KI auf diesem Rechner nicht rechtzeitig, {ausweichen}."),
        {"ausweichen": "ki.ausweichen"}, N_("Wenn die lokale KI hängt")),
    "ausweich_schluessel": _format(
        N_("Dein Schlüssel dafür: {schluessel} {anlegen} {entfernen}"), {}, N_("Schlüssel dafür")),
    "neuere_modelle": _format(
        N_("Einmal in der Woche nach besseren Modellen sehen, umgestellt wird nie von selbst. "
           "{nachsehen}"),
        {HAKEN: "ki.modelle_pruefen"}, N_("Neuere Modelle"), N_("Wöchentlich nachsehen")),
    # -- Format: wechseln und sichern
    "format_wechseln": _format(
        N_("Format wechseln mit {taste}. Länger halten zeigt die Liste."),
        {"taste": "recording.profile_hotkey"}, N_("Format wechseln")),
    "ki_prompt": _format(
        N_("Während du sprichst, macht {taste} aus nur diesem Diktat einen KI-Prompt."),
        {"taste": "recording.prompt_toggle_hotkey"}, N_("KI-Prompting")),
    "formate_sichern": _format(
        N_("Formate, ihre Apps und den Schnellwechsel in eine Datei schreiben: {sichern}"), {},
        N_("Formate exportieren …")),
    "formate_einlesen": _format(
        N_("Aus so einer Datei ergänzen, gleichnamige nur nach Rückfrage: {einlesen}"), {},
        N_("Formate importieren …")),
    # -- Allgemein: Start und Sprache
    "oberflaeche": _allgemein(
        N_("Fleech zeigt sich {sprache}."), {"sprache": "general.ui_language"},
        N_("Sprache der Oberfläche"), N_("Systemsprache"), "Deutsch", "English"),
    "autostart": _allgemein(
        N_("Fleech startet, wenn du dich am Rechner anmeldest."),
        {HAKEN: "general.autostart"}, N_("Autostart mit Windows")),
    "name": _allgemein(
        N_("Unter Diktaten im Format „E-Mail“ steht: {name}."),
        {"name": "general.display_name"}, N_("Anzeigename"), N_("Name unter E-Mails"),
        N_("Signatur")),
    "einfuehrung": _allgemein(
        N_("Mikrofon, Tasten und Formate noch einmal Schritt für Schritt: {zeigen}"), {},
        N_("Einführung")),
    # -- Allgemein: Tempo und Speicher
    "bereitschaft": _allgemein(
        N_("Nach einem Diktat bleibt die lokale KI {dauer} geladen."),
        {"dauer": "advanced.llm_keep_warm", "minuten": "advanced.llm_idle_unload_minutes"},
        N_("Bereitschaft der KI"), N_("Im Leerlauf entladen nach"), N_("Immer bereit"),
        N_("Ausgewogen (empfohlen)"), N_("Sparsam"), N_("Leistung")),
    "rechner": _allgemein(
        N_("Ruckelt es oder dauert es lange? {pruefen}"), {}, N_("Rechner prüfen"),
        N_("Langsam"), N_("Leistung"), N_("Prozessor"), N_("Empfehlung")),
    "messen": _allgemein(
        N_("Grafik- und Arbeitsspeicher: {messen}"), {}, N_("Gerade belegt"),
        N_("Zuletzt freigegeben")),
    # -- Allgemein: Einfügen
    "letztes_diktat": _allgemein(
        N_("{letztes} fügt dein letztes Diktat noch einmal ein, dort wo der Cursor gerade steht."),
        {"letztes": "recording.paste_last_hotkey"}, N_("Letztes Diktat einfügen"),
        N_("Letzte Transkription einfügen"), N_("Noch einmal einfügen")),
    "rohtext": _allgemein(
        N_("{rohtext} ersetzt das zuletzt Eingefügte durch das, was du wörtlich gesagt hast."),
        {"rohtext": "recording.undo_hotkey"}, N_("Rohtext einsetzen")),
    "rueckkehr": _allgemein(
        N_("Den Text dort einfügen, wo das Diktat begann, auch wenn du inzwischen woanders "
           "hingeklickt hast."),
        {HAKEN: "output.restore_focus"}, N_("Cursor-Rückkehr")),
    # -- Allgemein: Benachrichtigungen
    "banner": _allgemein(
        N_("Benachrichtigungen zeigt Fleech {stufe}."),
        {"stufe": "focus.toasts_enabled"}, N_("Windows-Banner")),
    "probe": _allgemein(N_("So sieht eine aus: {probe}"), {}, N_("Testen"),
                        N_("Test-Benachrichtigung")),
    # -- Allgemein: Deine Daten
    "verlauf": _allgemein(
        N_("Diktate im Verlauf speichern und {frist} aufheben."),
        {HAKEN: "general.save_history", "frist": "general.verlauf_tage"},
        N_("Diktat-Verlauf speichern"), N_("Verlauf aufbewahren"), N_("Datenschutz")),
    "code": _allgemein(
        N_("Schreib ihn auf und bewahr ihn außerhalb dieses Rechners auf: {code}"), {},
        N_("Verschlüsselung"), N_("Wiederherstellungscode")),
    "verlauf_loeschen": _allgemein(
        N_("Alle Diktate, Tonaufnahmen und Statistikzahlen endgültig entfernen: {loeschen}"), {},
        N_("Verlauf"), N_("Verlauf löschen")),
    "ton": _allgemein(
        N_("Zu jedem Diktat im Verlauf auch den Ton aufheben."),
        {HAKEN: "general.ton_speichern"}, N_("Tonaufnahmen speichern"), N_("Tonaufnahmen"),
        N_("Aufnahmen löschen")),
    # -- Allgemein: Updates
    "updates_suchen": _allgemein(
        N_("Gibt es eine neuere Version? {suchen}"), {}, N_("Version"), N_("Updates"),
        N_("Nach Updates suchen")),
    "updates_pruefen": _allgemein(
        N_("Beim Start und danach täglich nach Updates suchen."),
        {HAKEN: "advanced.auto_update_check"}, N_("Automatisch nach Updates suchen")),
    "updates_laden": _allgemein(
        N_("Neue Versionen gleich herunterladen. Installiert wird erst, wenn du klickst."),
        {HAKEN: "advanced.auto_update_download"}, N_("Updates im Hintergrund laden")),
    "updates_quelle": _allgemein(
        N_("Updates kommen von {quelle}."),
        {"quelle": "advanced.update_feed_url"}, N_("Update-Quelle")),
    # -- Allgemein: Fehlersuche
    "protokoll": _allgemein(
        N_("Ausführliches Protokoll schreiben, ab dem nächsten Start von Fleech."),
        {HAKEN: "advanced.debug_logging"}, N_("Debug-Logging"), N_("Protokoll")),
    "protokolltext": _allgemein(
        N_("Diktattexte unverschlüsselt ins Protokoll schreiben. Nur zur Fehlersuche, danach "
           "wieder ausschalten."),
        {HAKEN: "advanced.protokoll_inhalte"}, N_("Diktattexte ins Protokoll")),
}
