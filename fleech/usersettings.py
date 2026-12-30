"""Persistente Nutzer-Einstellungen der Desktop-App (%APPDATA%/Fleech/settings.json).

Zweischichtiges Modell:
- config.yaml  = technische Basis-Konfiguration (Modelle, Endpoints, Prompts).
- settings.json = alles, was der Nutzer im Settings-UI aendert (Bedienmodus, Overlay-
  Position, Sounds, Eingriffsgrad, ...). Wird beim Start auf die AppConfig gelegt.

Jede Aenderung im UI wird sofort gespeichert; die App kehrt beim Neustart in exakt
denselben Zustand zurueck.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from . import einstellungssicherung, i18n
# Das Schreiben selbst (atomar, mit Schloss und Sicherung) und das Lesen einer
# Fassung liegen seit 6.6.3 in `einstellungsdatei.py`. Die alten Namen bleiben
# hier erreichbar: `__main__` und Tests nutzen sie, die UI fragt den Fehlergrund.
from .einstellungsdatei import backup_pfad as _backup_path
from .einstellungsdatei import letzter_speicherfehler  # noqa: F401  (Weitergabe)
from .einstellungsdatei import lies_json as _lies_json
from .platformpaths import user_data_dir
from .profiles import ProfilesSettings, lege_vorlagen_nach
from .settingsheilung import ist_zurueckgesetzt, protokolliere_umfang, wende_an

log = logging.getLogger(__name__)

SETTINGS_DIR = user_data_dir()
SETTINGS_PATH = SETTINGS_DIR / "settings.json"


@dataclass
class GeneralSettings:
    autostart: bool = False
    language: str = "de"                # Sprache der Erkennung (Whisper)
    ui_language: str = "auto"           # Oberfläche: auto (Systemsprache) | de | en
    # Diktat-Historie fuer Verlauf/Statistik (lokal, %APPDATA%/Fleech/history.db).
    save_history: bool = True
    verlauf_tage: int = 90              # Aufbewahrungsfrist, 0 = unbegrenzt (history)
    # Tonaufnahme je Verlaufseintrag aufheben (tonarchiv.py) — bewusst aus: Ohne
    # diesen Schalter legt Fleech keinen Ton auf die Platte.
    ton_speichern: bool = False
    wiederherstellung_notiert: bool = False   # Tresor-Code als notiert bestaetigt
    # Anzeigename fuer die Begruessung; leer = Windows-Benutzername.
    display_name: str = ""
    # Einfuehrung (Onboarding) abgeschlossen? Gesetzt von „Los geht's" und
    # „Überspringen" — nicht vom X: Wer mitten in der Einrichtung schliesst, sieht
    # sie beim naechsten Start wieder (seit 6.2.0).
    onboarding_done: bool = False
    # Zuletzt schreibende Fleech-Version: Ein Versionswechsel legt VOR dem ersten
    # Schreiben eine datierte Sicherung an (fleech/einstellungssicherung.py).
    # Leer = Bestandsdatei von vor 5.11.4; das zaehlt als Wechsel und sichert.
    last_version: str = ""


@dataclass
class RecordingSettings:
    mode: str = "hold"          # hold | toggle
    hotkey: str = "f9"
    # Die Mathe-Hotkeys (math_hotkey, math_toggle_hotkey) sind nach 5.10.2 auch als
    # Felder entfallen: Seit v3.0.0 band sie niemand mehr, gelesen wurden sie nie.
    # Alte settings.json laden trotzdem weiter — `load()` setzt nur Schluessel,
    # zu denen es ein Feld gibt (`hasattr`), der Rest wird still uebergangen.
    # KI-Prompting-Umschalt: markiert das LAUFENDE Diktat als KI-Prompt (Diktat →
    # strukturierter Prompt). Default: Ctrl+Alt+P.
    prompt_toggle_hotkey: str = "ctrl+alt+p"
    # Letzte Ausgabe durch das ROH-Transkript ersetzen. Fuer den Fall, dass die
    # Bereinigung danebengriff — Wort fuer Wort das, was gesprochen wurde, statt
    # eine Formulierung, die man so nicht gesagt hat.
    undo_hotkey: str = "ctrl+alt+z"
    # Das letzte Diktat noch einmal einfuegen, dort wo der Cursor jetzt steht. Weder Windows
    # noch die Browser belegen Strg+Alt+Einfg, und AltGr+Einfg schreibt kein Zeichen.
    paste_last_hotkey: str = "ctrl+alt+insert"
    # Aufnahme anhalten/fortsetzen (z. B. um kurz mit jemandem zu sprechen).
    # Waehrend der Pause laeuft der Stream weiter, es wird aber nichts gesammelt.
    pause_hotkey: str = "ctrl+alt+space"
    # Profil wechseln. TIPPEN = naechstes Profil, HALTEN = Auswahlliste am Zeiger.
    # Leer als Default: die sinnvollste Belegung ist eine Maus-Zusatztaste
    # (mouse4/mouse5), und die ist je nach Maus anders — raten waere hier falsch.
    profile_hotkey: str = ""
    microphone: str | int | None = None  # None = Systemstandard
    # Nutzer-Sperrliste fuer Aufnahmegeraete: Teilstrings von Geraetenamen, die nie
    # als Mikrofon gelten sollen. Ergaenzt die eingebaute Wortliste — unter Windows
    # ist "Stereomix" fuer das Betriebssystem ein regulaeres Capture-Geraet, dort
    # ist eine gepflegte Liste die einzige verlaessliche Handhabe.
    blocked_devices: list = field(default_factory=list)


@dataclass
class FreihandSettings:
    """Diktieren ohne Taste: Startwort sagen, sprechen, aufhoeren.

    Kommt ZUSAETZLICH zum Hotkey, ersetzt ihn nie. Standardmaessig aus — eine App,
    die ungefragt dauerhaft mithoert, waere ein Vertrauensbruch, auch wenn technisch
    nichts gespeichert wird.
    """

    aktiv: bool = False
    # Mehrsilbig und im Deutschen selten: Die Lehre aus „Redax" → „Kimono". Ein
    # kurzes Alltagswort loest im Gespraech staendig versehentlich aus.
    startwort: str = "Kimono"
    abbruchwort: str = "Abbrechen"
    # Welches Modell das Startwort prueft. „diktat" heisst: dasselbe Modell, das
    # ohnehin fuer die Diktate geladen ist.
    #
    # Bis 5.6.0 stand hier „base" — ein eigenes kleines Modell auf der CPU. Das
    # war aus einem Grund falsch, der lange nicht sichtbar war: Die Pruefung lief
    # IM Audio-Callback, und `base` brauchte dafuer 437 ms (Median) bei 200-ms-
    # Bloecken. Gemessen kam dadurch nur noch die HAELFTE des Gesprochenen an;
    # das Modell bekam Fetzen und halluzinierte. Der Callback ist inzwischen frei
    # (siehe freihand.FreihandStream), aber das grosse Modell ist trotzdem die
    # bessere Wahl: 141 ms statt 437, genauer, und kein zusaetzliches VRAM.
    #
    # „tiny"/„base"/„small" bleiben waehlbar fuer Rechner ohne brauchbare GPU.
    modell: str = "diktat"
    # Wie lange Stille ein Diktat beendet (1–4 s, siehe freihand.Einstellungen).
    # Gilt AUCH fuer den Bedienmodus „Anstupsen" (siehe stillewache.py).
    stille_s: float = 2.0
    # Fehlersuche: die geprueften Startwort-Fenster als WAV aufheben. Aus gutem
    # Grund standardmaessig AUS — hier wird Audio gespeichert, und genau das
    # verspricht der Freihand-Modus sonst nicht zu tun.
    diagnose: bool = False
    # Prozessnamen, in denen NICHT gelauscht wird. Spiele und Meeting-Werkzeuge
    # gehoeren hierher: Dort ist Sprache im Raum die Regel.
    ausgeschlossene_apps: list = field(default_factory=list)


@dataclass
class AudioFocusSettings:
    mode: str = "soft_duck"     # pure_mic | soft_duck | hard_focus
    # Restlautstaerke fremder Apps waehrend der Aufnahme (0 = stumm, 1 = unveraendert).
    # Regelbar im UI; ersetzt den fixen config-Default von 0.25 fuer Soft/Hard Duck.
    duck_level: float = 0.25


@dataclass
class MathSettings:
    enabled: bool = True        # Mathe-Funktion global (F10 + gesprochene Delimiter)
    # Automatische Formel-Erkennung: beim Cleanup werden gesprochene mathematische
    # Ausdruecke inline als LaTeX ($…$) geschrieben — ohne Umschalten. Opt-in.
    auto_latex: bool = False


# Die Felder oben sind die technische Wahrheit, aber als BEDIENELEMENTE waren
# sie eine Zumutung: Wer Formeln automatisch erkannt haben wollte, musste frueher
# dreimal richtig raten (Prioritaet + Haertung + Automatik). Nach aussen gibt es
# deshalb nur eine Stufe („off" | „auto"); die Felder werden daraus gesetzt. Kein
# neues Settings-Feld und damit keine Migration — bestehende settings.json bleiben
# gueltig.


def math_level(m: MathSettings) -> str:
    """Aktuelle Stufe aus den technischen Feldern ableiten.

    Befund A-1: Hier zaehlte lange nur `enabled`. Wirksam ist aber `auto_latex`
    (`pipeline_factory`: `enabled and auto_latex`) — und dessen Vorgabe ist False.
    Eine frische Installation zeigte deshalb „Automatisch" und erkannte trotzdem
    keine einzige Formel. Anzeige und Wirkung fragen jetzt dieselben Felder."""
    if not m.enabled or not m.auto_latex:
        return "off"
    return "auto"


def apply_math_level(m: MathSettings, level: str) -> None:
    """Stufe → die technischen Felder.

    Seit v3.0.0 gibt es nur noch „an" oder „aus": Der Umschalt-Weg ueber ein
    Cloud-Modell ist entfallen, Formeln entstehen immer im lokalen Parser.
    „off" loescht auch `auto_latex` — sonst bliebe ein Feld auf „an" stehen, das
    die Stufe hinterher wieder als „Automatisch" lesen wuerde (A-1)."""
    if level == "off":
        m.enabled = False
        m.auto_latex = False
        return
    m.enabled = True
    m.auto_latex = True


@dataclass
class InterfaceSettings:
    """Was die Oberflaeche sich merkt.

    Die Felder `home_show_*`, `insights_show_*` und `profiles_advanced` schalteten Teile der
    Seiten bis 7.8. Es gibt sie weiter, damit aeltere Fleech-Versionen die Datei lesen und
    niemand etwas verliert; bedient werden sie nicht mehr."""

    home_show_welcome: bool = True      # bis 6.6.8 die Begruessung; seit 7.0 ohne Wirkung
    home_show_stats: bool = True        # Tageszeile ueber dem Verlauf
    band_zu: bool = False               # Band auch beim Verlauf nur als eine Zeile
    tipptempo: int = 40                 # Woerter/min auf der Tastatur, fuer „gespart"
    # Gemerkter Zeitraum der Statistik.
    insights_range: str = "all"
    insights_show_wpm: bool = True      # Woerter/Minute + Tacho
    insights_show_corrections: bool = True
    insights_show_words: bool = True    # Woerter diktiert
    insights_show_app_usage: bool = True
    insights_show_top_words: bool = True  # Haeufigste Woerter (Rangliste, ohne Fuellwoerter)
    insights_show_streak: bool = True   # Serie + Aktivitaets-Kalender
    insights_show_patterns: bool = True  # "Deine Muster" (produktivste Tageszeit/Wochentag)
    insights_show_processing: bool = True  # Verarbeitung: Latenzen, Routing, Fallback-Quote
    insights_show_advice: bool = True   # Vorschlaege (Korrektur-Regeln, Fallback-Trend)
    # insights_show_commands ist entfallen (U7/F-B5): Die eigene "Befehle"-Karte
    # gibt es nicht mehr, ihr Inhalt steht als Zeile in "Deine Muster" und folgt
    # dessen Sichtbarkeits-Schalter (insights_show_patterns).
    # Profilseite: erweiterte Felder (Eingriff, Safe-Word, Absenden, App-Zuweisung)
    # zeigen. Aus = nur Name, Ausgabeformat, Schnellwechsel — das reicht fuer den
    # Normalfall, und ein Profil ohne zugewiesene Apps ist voellig in Ordnung:
    # gewaehlt wird es dann von Hand.
    profiles_advanced: bool = False


@dataclass
class OverlaySettings:
    """Wispr-Stil-Pille (X · Waveform · Haken) — Groesse ist fix, Position frei."""

    visibility: str = "during_activity"  # always | during_activity | auto_hide | off
    auto_hide_seconds: float = 4.0
    opacity: float = 0.9
    click_through: bool = False
    x: int | None = None        # None = Default (rechts, vertikal ~mittig)
    y: int | None = None
    # Positions-Preset (right_center | left_center | bottom_center | top_center |
    # bottom_right | custom). "" = noch nicht gesetzt: aus x/y ableiten (Migration
    # alter settings.json) bzw. Default right_center fuer Neuinstallationen.
    position: str = ""
    # Erkannten Text kurz ueber der Pille einblenden (Bestaetigung nach dem Diktat).
    show_transcript: bool = True
    # Groesse der Pille: compact | normal | large (skaliert Pille, Buttons, Icons).
    size: str = "normal"
    # Empfindlichkeit der Pegel-Anzeige (0.2–3.0): >1 laesst die Waveform staerker
    # ausschlagen — fuer leise/weiter entfernte Mikrofone.
    level_gain: float = 1.0
    # Pille folgt live dem Monitor, auf dem der Mauszeiger steht.
    follow_mouse_screen: bool = True
    # Grobe Echtzeit-Vorschau ueber der Pille waehrend der Aufnahme (laedt ein
    # zusaetzliches kleines Whisper-Modell, ~0,5 GB VRAM) — bewusst Opt-in.
    live_preview: bool = False
    # Optik der Rand-Buttons: True = eigene, getrennte Hintergruende (drei Inseln);
    # False = alles in einer durchgehenden Pille. Reine Geschmacksfrage.
    separate_islands: bool = True
    # Vier separat einstellbare Raender (px, vor Skalierung) = Padding des Hintergrunds
    # der mittleren Haupt-Pille. Oben/unten machen sie hoeher, links/rechts breiter;
    # der Mathe-Punkt und der Trigger-Button folgen in der Hoehe.
    edge_left: int = 6
    edge_right: int = 6
    edge_top: int = 2
    edge_bottom: int = 2


@dataclass
class SoundSettings:
    enabled: bool = True
    volume: float = 0.4
    preset: str = "warm"        # warm | chimes | click (bis 6.5: soft = chimes)
    start: bool = True
    stop: bool = True
    commit: bool = True
    error: bool = True


@dataclass
class FocusSettings:
    """Windows Focus & Notifications — ruhiges Verhalten unter Fokusbedingungen."""

    respect_dnd: bool = True            # Windows Do Not Disturb respektieren
    dnd_mute_sounds: bool = False       # UI-Sounds bei DND zusaetzlich stumm
    toasts_enabled: bool = True         # Toasts global (nicht-kritische)
    toast_critical_always: bool = True  # kritische Toasts trotzdem anzeigen
    toast_background_info: bool = True  # "App laeuft im Hintergrund"
    toast_provider_quota: bool = True   # Provider-/Quota-Problem
    toast_long_processing: bool = False # Abschluss langer Verarbeitung
    notification_sounds: bool = False   # eigener Akzent-Sound bei kritischen Toasts
    gaming_detection: bool = True       # Fullscreen/Games automatisch erkennen
    gaming_overlay: str = "activity_only"  # unchanged | activity_only | compact | hidden
    gaming_sound_factor: float = 0.5    # Soundreduktion im Gaming-Modus (0 = stumm)
    gaming_exceptions: list = field(default_factory=list)  # Prozessnamen, z. B. mpv.exe


# --- Abgeleitete Stufen (wie math_level): EIN Regler statt vieler Einzelfelder. ---
# Bewusst KEINE neuen Felder: Die technischen Werte bleiben die Quelle der Wahrheit
# (alte settings.json laufen ohne Migration, von Hand feiner einstellbar).

OVERLAY_COMPACTNESS = (("tight", i18n.N_("Eng")), ("normal", i18n.N_("Standard")),
                       ("roomy", i18n.N_("Luftig")))

# Stufe → (links, rechts, oben, unten) in px vor Skalierung.
_COMPACTNESS_EDGES = {
    "tight": (3, 3, 0, 0),
    "normal": (6, 6, 2, 2),
    "roomy": (12, 12, 6, 6),
}


def overlay_compactness(o: OverlaySettings) -> str:
    """Aktuelle Stufe aus den vier Randwerten ableiten.

    Passt nichts exakt (aeltere settings.json oder von Hand gesetzte Werte), gewinnt
    die naechstliegende Stufe — die Oberflaeche zeigt so nie einen leeren Regler.
    """
    edges = (o.edge_left, o.edge_right, o.edge_top, o.edge_bottom)
    best, best_dist = "normal", None
    for level, preset in _COMPACTNESS_EDGES.items():
        dist = sum(abs(a - b) for a, b in zip(edges, preset))
        if best_dist is None or dist < best_dist:
            best, best_dist = level, dist
    return best


def apply_overlay_compactness(o: OverlaySettings, level: str) -> None:
    """Stufe → die vier Randwerte."""
    preset = _COMPACTNESS_EDGES.get(level)
    if preset is None:
        return
    o.edge_left, o.edge_right, o.edge_top, o.edge_bottom = preset


TOAST_LEVELS = (("none", i18n.N_("Nichts")), ("important", i18n.N_("Wichtiges")),
                ("all", i18n.N_("Alles")))

_TOAST_FIELDS = ("toasts_enabled", "toast_critical_always", "toast_background_info",
                 "toast_provider_quota", "toast_long_processing")

# "Wichtiges" = nur was auf ein PROBLEM hinweist (kritische Fehler, Anbieter-Quota);
# reine Statusmeldungen ("laeuft im Hintergrund", "fertig") gehoeren zu "Alles".
_TOAST_PRESETS = {
    "none": (False, False, False, False, False),
    "important": (True, True, False, True, False),
    "all": (True, True, True, True, True),
}


def toast_level(f: FocusSettings) -> str:
    """Aktuelle Stufe aus den fuenf Toast-Feldern ableiten.

    Ein EINZELNER aktiver Status-Toast genuegt fuer "Alles": Der Regler muss sagen,
    was wirklich passiert. Zeigte er "Wichtiges", waehrend noch Statusbanner kommen,
    waere die Anzeige eine Luege — und genau darauf verlaesst man sich bei so einer
    Zusammenfassung. (Der Auslieferungszustand hat `toast_background_info` an.)
    """
    if not f.toasts_enabled and not f.toast_critical_always:
        return "none"
    if f.toast_background_info or f.toast_long_processing:
        return "all"
    return "important"


def apply_toast_level(f: FocusSettings, level: str) -> None:
    """Stufe → die fuenf Toast-Felder."""
    preset = _TOAST_PRESETS.get(level)
    if preset is None:
        return
    for name, value in zip(_TOAST_FIELDS, preset):
        setattr(f, name, value)


@dataclass
class OutputSettings:
    intervention: str = "standard"  # minimal | standard | strong
    # Gesprochene Zeichen als Zeichen schreiben („Slash Hunter" → „/Hunter").
    # Bewusst nur eindeutige Woerter (Slash, Backslash, Hashtag, Klammeraffe) —
    # „Minus", „Plus", „Raute", „Unterstrich" bleiben Text: gewoehnliche Woerter.
    spoken_symbols: bool = True
    # Safe-Word-Befehle komplett an/aus ("aktiv beenden", nicht nur Wort wechseln).
    command_enabled: bool = True
    # Safe-Word fuer Befehle im Redefluss. Leer = Wert aus config.yaml verwenden.
    # Als Settings-Feld, damit Trigger-Kandidaten ohne App-Neustart durchprobiert
    # werden koennen (ASR-Robustheit ist stimmabhaengig).
    trigger_word: str = ""
    # Persoenliches Woerterbuch: rohe Zeilen ("Begriff" = Vokabular-Priming fuer
    # Whisper; "falsch => richtig" = zusaetzlich deterministische Ersetzung).
    dictionary: list = field(default_factory=list)
    # `app_modes` (rohe Zeilen "prozess.exe => minimal|standard|strong") ist nach
    # 5.10.2 entfallen: Das koennen die App-Profile (fleech/profiles.py) seit
    # v3.7.2, gelesen hat das Feld projektweit niemand mehr. Alte settings.json
    # laden weiter, der Schluessel wird beim Laden still uebergangen.
    # DIE eine Ignorier-Liste ("falsch => richtig"): abgelehnte Woerterbuch-
    # Rueckfragen UND weggeklickte Insights-Vorschlaege. Dauerhaft, weil sichtbar:
    # Die Liste steht als Editor auf der Woerterbuch-Seite — Zeile loeschen holt
    # den Vorschlag zurueck. (Bis v1.10.1 waren Insights-Ignores ein eigenes,
    # unsichtbares Feld advice_dismissed mit 30-Tage-Frist; die Frist war nur der
    # Ersatz fuer die fehlende Oberflaeche.)
    dictionary_ignores: list = field(default_factory=list)
    # Textbausteine (6.5.0, `fleech/textbausteine.py`): rohe Zeilen "Kuerzel => Text".
    # Bewusst ein neuer Name: die alten `snippets` (bis 5.10) liefen ueber Platzhalter.
    textbausteine: list = field(default_factory=list)
    # Wie oft kam ein Woerterbuch-Begriff zuletzt in eingefuegtem Text vor?
    # {begriff_klein: treffer}. Entscheidet, welche Begriffe ueber dem 60er-
    # Priming-Limit Vorrang haben — sonst verlieren Power-User das Priming
    # stillschweigend fuer alles am Listenende.
    dictionary_usage: dict = field(default_factory=dict)
    # Cursor-Rueckkehr: beim Aufnahme-Start Fenster + Text-Cursor-Position merken und
    # den Text dort einfuegen — auch wenn waehrend des Sprechens weggeklickt wurde
    # (anderes Fenster ODER anderes Feld derselben App). Fallback: existiert das Ziel
    # nicht mehr, geht der Text an den aktuellen Fokus.
    restore_focus: bool = True


@dataclass
class AdvancedSettings:
    debug_logging: bool = False
    protokoll_inhalte: bool = False     # Diktattext ins Log (nur Fehlersuche, protokolltext)
    # Projekt-Gedaechtnis (fleech/kontext.py): Fachbegriffe je App/Fenster lernen
    # und beim naechsten Diktat als Erkennungs-Hinweis mitgeben. Kostet keine
    # spuerbare Zeit (0,6 ms Abruf) und beeinflusst nur die Schreibweise erkannter
    # Woerter, nie den Inhalt — deshalb standardmaessig an.
    kontext_lernen: bool = True
    # Leer = GitHub-Releases des Projekts (Standardweg). Eine eigene URL zeigt auf
    # einen JSON-Feed {"version", "url", "sha256"} — siehe fleech/ui/updates.py.
    update_feed_url: str = ""
    # Beim Start und danach taeglich pruefen. Aus = nur der Knopf in den Einstellungen.
    auto_update_check: bool = True
    # Gefundene Updates gleich im Hintergrund laden (Installation bleibt ein Klick —
    # die App muss dafuer neu starten, das entscheidet niemand ausser dem Nutzer).
    auto_update_download: bool = True
    # True (Default) = stt.device "auto" (nutzt GPU, faellt automatisch auf CPU
    # zurueck). False = "cpu" erzwingen (z. B. um GPU/VRAM fuer Spiele freizuhalten).
    # Persistiert in settings.json — uebersteht Neustart und Autostart, kein
    # Env-Var-/setx-Umweg noetig.
    prefer_gpu: bool = True
    # Erkennungsmodell: "standard" (Whisper turbo) | "deutsch" (auf Deutsch
    # nachtrainiert, siehe fleech/stt/modellwahl.py).
    stt_modell: str = "standard"
    # `adaptive_cleanup` ist nach 5.10.2 entfallen (Befund E-4): Der Schalter stand
    # bei jedem Nutzer auf „an" und konnte nichts bewirken — `cleanup` und
    # `cleanup_fast` fahren in config.yaml bewusst dasselbe Modell. Das Routing
    # trivial/simple/complex laeuft fest weiter (`Pipeline.adaptive`); die Trennung
    # der Endpunkte bleibt als Nahtstelle. Alte settings.json laden weiter, der
    # Schluessel wird beim Laden still uebergangen.
    # LLM-Warmhaltung (RAM/VRAM vs. Latenz):
    # "always" = Modelle dauerhaft geladen (schnellste Antwort, ~3,5 GB belegt —
    #            seit v3.5.0 EIN Modell statt zwei, damals ~8 GB),
    # "smart"  = nur bis `llm_idle_unload_minutes` nach dem letzten Diktat warmhalten
    #            (Default) — danach oder bei erkanntem SPIEL werden die Modelle SOFORT
    #            entladen (keep_alive=0, RAM frei); beim naechsten Aufnahmestart wird
    #            parallel zum Sprechen vorgeladen,
    # "off"    = nie aktiv warmhalten (Speicher maximal frei, erste Antwort langsamer).
    llm_keep_warm: str = "smart"
    # Nur im Smart-Modus: Minuten ohne Diktat, nach denen die Modelle aus dem RAM
    # entladen werden (kleiner = schneller RAM frei, dafuer oefter ~8 s Kaltstart).
    # 30 seit 6.6.6 (vorher 10): 38 % aller Diktate kamen nach einer Entladung,
    # und fast alle langen Ausreisser stammten daher (Analyse 2026-12-22).
    # Gespeicherte Werte bleiben, wie sie sind — nur neue Installationen.
    llm_idle_unload_minutes: int = 30




@dataclass
class KiSettings:
    """Wer bereinigt den Text? Kennungen in `fleech/llm/providers.py`.

    Der API-Schluessel steht bewusst NICHT hier, sondern im Schluesselbund des
    Systems (`fleech/llm/apikeys.py`) — diese Datei wird gesichert und kopiert."""
    anbieter: str = "ollama"     # ollama | openai | anthropic | gemini | … | aus
    modell: str = ""             # leer = Startmodell des Anbieters bzw. config.yaml
    adresse: str = ""            # nur „custom": eigener OpenAI-kompatibler Server
    # Modellberater (`fleech/llm/modellberater.py`): einmal pro Woche nachsehen,
    # ob es fuer die aktuelle Wahl ein neueres Modell gibt. Vorgeschlagen, nie
    # selbst umgestellt.
    modelle_pruefen: bool = True
    geprueft_am: str = ""        # ISO-Datum der letzten Pruefung
    hinweis_modell: str = ""     # offener Vorschlag (leer = keiner)
    hinweis_text: str = ""       # ein Satz, warum
    ignoriert: list = field(default_factory=list)   # „nicht mehr zeigen"
    # Cloud-Ausweiche bei lokaler Ueberlastung (`llm/frist.py`): Anbieter-Kennung,
    # leer = aus (Standard — ohne diese Wahl verlaesst kein Text den Rechner).
    ausweichen: str = ""
    ausweichen_modell: str = ""  # vom Anbieter erfragt, leer = dessen Startmodell


@dataclass
class RechnerSettings:
    """Was `ui/desktopapp/rechnerwache.py` ueber diesen Rechner weiss."""
    kennung: str = ""            # `Rechner.kennung()`, fuer die die Tempoprobe gilt
    gflops: float = 0.0          # Tempoprobe; 0 = noch nicht gemessen
    gb_s: float = 0.0
    ki_threads: int = 0          # Kerne fuer die lokale KI ohne Grafikkarte; 0 = Ollama waehlt
    abgelehnt: list = field(default_factory=list)   # Vorschlaege, die jemand nicht wollte


@dataclass
class WindowSettings:
    x: int | None = None
    y: int | None = None
    # Startgroesse: Bei 780x560 wurden Insights-Karten und die dreispaltige
    # Profilseite rechts abgeschnitten — man musste das Fenster jedes Mal von Hand
    # aufziehen. Der Wert passt auf jeden Full-HD-Bildschirm; wer kleiner will,
    # zieht es zusammen (die Groesse wird ohnehin gespeichert).
    width: int = 1120
    height: int = 780
    tray_hint_shown: bool = False  # Hinweis "laeuft im Hintergrund" nur einmal


@dataclass
class UserSettings:
    general: GeneralSettings = field(default_factory=GeneralSettings)
    interface: InterfaceSettings = field(default_factory=InterfaceSettings)
    recording: RecordingSettings = field(default_factory=RecordingSettings)
    audio_focus: AudioFocusSettings = field(default_factory=AudioFocusSettings)
    freihand: FreihandSettings = field(default_factory=FreihandSettings)
    math: MathSettings = field(default_factory=MathSettings)
    overlay: OverlaySettings = field(default_factory=OverlaySettings)
    sounds: SoundSettings = field(default_factory=SoundSettings)
    focus: FocusSettings = field(default_factory=FocusSettings)
    output: OutputSettings = field(default_factory=OutputSettings)
    profiles: ProfilesSettings = field(default_factory=ProfilesSettings)
    advanced: AdvancedSettings = field(default_factory=AdvancedSettings)
    ki: KiSettings = field(default_factory=KiSettings)
    window: WindowSettings = field(default_factory=WindowSettings)
    rechner: RechnerSettings = field(default_factory=RechnerSettings)

    # -- Persistenz ---------------------------------------------------------------

    def save(self, path: Path | None = None) -> bool:
        """Atomar speichern, mit Sicherung der letzten guten Fassung und unter
        einem prozessweiten Schloss (Einzelheiten und Geschichte:
        `einstellungsdatei.schreibe`).

        Gibt zurueck, ob die neue Fassung auf der Platte steht. Den Grund eines
        Fehlschlags nennt `letzter_speicherfehler()`."""
        from .einstellungsdatei import schreibe

        return schreibe(self, path or SETTINGS_PATH)

    @classmethod
    def load(cls, path: Path | None = None) -> "UserSettings":
        path = path or SETTINGS_PATH
        settings = cls()
        data = _lies_json(path)
        if data is None:
            sicherung = _lies_json(_backup_path(path))
            if sicherung is not None:
                # Unbrauchbare Datei NICHT stillschweigend durch Vorgaben ersetzen:
                # Der naechste `save()` wuerde die Vorgaben zementieren und alles
                # waere endgueltig weg. Dasselbe gilt, wenn die Datei ganz FEHLT,
                # eine Sicherung aber danebenliegt — genau der Zustand, den die
                # Heilung unten hinterlaesst, wenn die App danach nicht mehr zum
                # Speichern kommt. Ohne diesen Zweig waere die Rettung beim
                # uebernaechsten Start still verfallen.
                log.warning("settings.json %s — Sicherung von %s wiederhergestellt.",
                            "war unbrauchbar" if path.is_file() else "fehlte",
                            _backup_path(path).name)
                data = sicherung
            elif path.is_file():
                try:
                    path.replace(path.with_name(path.name + ".kaputt"))
                    log.error("settings.json unbrauchbar und keine Sicherung da — "
                              "als settings.json.kaputt beiseitegelegt, starte mit "
                              "Vorgaben.")
                except Exception:
                    log.debug("Kaputte settings.json nicht verschiebbar.", exc_info=True)
        else:
            # Die Datei ist lesbar — und trotzdem kann alles weg sein: ein
            # Ruecksetzer auf Vorgaben ist gueltiges JSON (Befund A-5).
            sicherung = _lies_json(_backup_path(path))
            if sicherung is not None and ist_zurueckgesetzt(data, sicherung, cls):
                beiseite = path.with_name(path.name + ".zurueckgesetzt")
                try:
                    path.replace(beiseite)
                except Exception:
                    log.debug("Zurueckgesetzte settings.json nicht verschiebbar.",
                              exc_info=True)
                log.warning("settings.json stand auf Vorgaben, die Sicherung nicht — "
                            "geladen wird %s; die zurueckgesetzte Fassung liegt als %s.",
                            _backup_path(path), beiseite)
                data = sicherung
        wende_an(settings, data)
        # Migration v1.10.1 → v1.10.2: Insights-Ignores lagen kurz in einem eigenen
        # Feld advice_dismissed ({"falsch => richtig": ts}); jetzt gibt es nur noch
        # die eine sichtbare Liste dictionary_ignores.
        legacy = (data or {}).get("output", {})
        if isinstance(legacy, dict):
            dismissed = legacy.get("advice_dismissed")
            if isinstance(dismissed, dict):
                known = {str(i).strip().lower() for i in settings.output.dictionary_ignores}
                for pair in dismissed:
                    if str(pair).strip().lower() not in known:
                        settings.output.dictionary_ignores.append(str(pair))
        # Migration 5.6.0 → 5.7.0: „base" war die alte VORGABE fuer die
        # Startwort-Pruefung und nachweislich kaputt — sie brauchte 437 ms im
        # Audio-Callback und liess dabei die halbe Aufnahme fallen. Wer den Wert
        # nie angefasst hat, bekommt den reparierten Weg; „tiny" und „small"
        # bleiben unangetastet, denn die hat man bewusst gewaehlt.
        if (data or {}).get("freihand", {}).get("modell") == "base":
            settings.freihand.modell = "diktat"
            log.info("Freihand-Pruefmodell von 'base' auf 'diktat' umgestellt "
                     "(alte Vorgabe, siehe FreihandSettings).")
        if settings.sounds.preset == "soft":  # 6.6: geerbte Chimes-Vorgabe → neue Toene
            settings.sounds.preset = "warm"
        # Einmalig fuer Dateien von vor 5.12.0; danach bleibt Geloeschtes geloescht. Muss
        # stehen, bevor unten die Version eingetragen wird. `data` ist None, wenn es keine
        # brauchbare Datei gab: Dann gelten die Vorgaben, und die sind vollstaendig.
        if data is not None and not settings.general.last_version:
            lege_vorlagen_nach(settings.profiles.items)
        if data is not None:
            _behalte_modell(settings)
        # Netz gegen Datenverlust (`einstellungssicherung`): eine datierte Kopie
        # beim Versionswechsel, angelegt VOR dem ersten Schreiben.
        from .version import APP_VERSION

        if einstellungssicherung.sichere_bei_versionswechsel(
                path, settings.general.last_version, APP_VERSION):
            settings.general.last_version = APP_VERSION
        protokolliere_umfang(settings)
        return settings

    # -- Anwendung auf die technische Config ---------------------------------------

    def apply_to(self, config) -> None:
        """Legt die UI-Einstellungen auf die geladene AppConfig."""
        from .llm.providers import wende_an

        wende_an(self.ki, config)
        for endpunkt in (config.llm_cleanup, config.llm_cleanup_fast, config.llm_command):
            endpunkt.num_thread = self.rechner.ki_threads
        config.hotkey.dictate = self.recording.hotkey
        if self.recording.microphone is not None:
            config.audio.device = self.recording.microphone
        config.audio_focus.blocked_devices = list(self.recording.blocked_devices or [])
        config.stt.language = self.general.language
        config.stt.device = "auto" if self.advanced.prefer_gpu else "cpu"
        from .stt.modellwahl import modell_fuer
        config.stt.model_size = modell_fuer(self.advanced.stt_modell,
                                            config.stt.model_size)
        config.audio_focus.mode = self.audio_focus.mode
        # Ein Regler fuer beide Modi; „Stark absenken" geht auf ein Drittel davon.
        # Frueher galt derselbe Wert fuer beide — die Auswahl versprach einen
        # Unterschied, den es nicht gab.
        level = max(0.0, min(1.0, float(self.audio_focus.duck_level)))
        config.audio_focus.duck_level = level
        config.audio_focus.hard_duck_level = stark_abgesenkt(level)
        if self.output.trigger_word.strip():
            config.command.trigger_word = self.output.trigger_word.strip()


def _behalte_modell(settings) -> None:
    """Bis 7.9.0 war gemma3:4b-text die Vorgabe, danach gemma4:e2b. Wer schon eingerichtet
    ist, behaelt sein Modell: Ein leeres Feld („Vorschlag") hiesse sonst 4,6 GB Download
    ohne Rueckfrage. Das neue schlaegt die Modellpruefung vor. Eine eigene config.yaml
    nennt ihr Modell selbst."""
    from .config import USER_DIR

    ki, allgemein = settings.ki, settings.general
    teile = [int(t) for t in allgemein.last_version.split(".")[:2] if t.isdigit()]
    if (teile < [7, 10] and allgemein.onboarding_done and ki.anbieter == "ollama"
            and not ki.modell and not (USER_DIR / "config.yaml").is_file()):
        ki.modell = "gemma3:4b-text"


def stark_abgesenkt(restlautstaerke: float) -> float:
    """Restlautstaerke fuer „Stark absenken": ein Drittel des Reglerwerts."""
    return round(max(0.0, min(1.0, float(restlautstaerke))) / 3, 3)
