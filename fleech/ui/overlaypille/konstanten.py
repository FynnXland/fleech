"""Masse, Farben und Zeiten der Pille — an EINER Stelle.

Eigenes Modul, damit die Teilgebiete (`geometrie`, `einblendungen`, `zustand`)
sie teilen koennen, ohne `overlay_qt` zu importieren — das importiert sie ja
gerade, um daraus das Fenster zu bauen.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

from ...i18n import N_
from ..theme import MODUS_FARBEN, PILLE_AKZENT

# Pillen-Optik: die groessere, randlose „cleane" Pille (bewusste Nutzer-Entscheidung
# NACH dem Design-Import — das Konzept mit Punkt/Buttons bleibt, nur die Kapseln
# tragen KEINEN neutralen Rahmen und die Basishoehe bleibt bei 44).
PILL_WIDTH, PILL_HEIGHT = 272, 44
_BG = QColor(24, 24, 28, 235)
# Auf diesen Grund bezogen graut Qt die Symbole gesperrter Knoepfe aus (`_gesperrt`).
_GRUND_GESPERRT = QColor(18, 20, 24)
_BG_ARMED = QColor(16, 44, 52, 240)   # Befehls-Modus erkannt: dunkles Cyan
_BG_PROMPT = QColor(56, 42, 16, 240)  # KI-Prompting aktiv: dunkles Amber
_BG_PAUSED = QColor(30, 30, 34, 235)  # Pause: sichtbar matter als die Aufnahme
_PROMPT_ACCENT = QColor(MODUS_FARBEN["prompt"])  # Prompting-Akzent (Rahmen + Punkt)
# Auto-Gain der Waveform (rein optisch, beeinflusst die Erkennung NICHT):
# FLOOR = leiseste Lautstaerke, die noch als „da spricht jemand" gilt — darunter
# wird nicht hochskaliert, sonst zappelt Stille auf Vollausschlag.
# DECAY = wie schnell der gemerkte Spitzenwert wieder faellt (pro 50-ms-Tick),
# damit die Anzeige nach einem lauten Wort nicht dauerhaft klein bleibt.
_AGC_FLOOR = 0.035
_AGC_DECAY = 0.985
_AGC_MAX_FACTOR = 45.0

_BAR = QColor(232, 232, 236)
_BAR_DIM = QColor(150, 150, 158)
_KEIN_TON = QColor(226, 96, 88)  # Warnrot — ausschliesslich fuer „kein Ton"

# Kein-Ton-Wache (Befund H-B2): Liefert das Mikrofon nichts, sagt die Pille es,
# solange man noch etwas dagegen tun kann — statt am Ende ein leeres Ergebnis.
#
# SCHWELLE = roher RMS, unter dem „da kommt nichts" gilt. Bewusst konservativ:
# Die real gemessenen Leerfaelle lagen bei RMS 0,0000–0,0001, ein leise
# eingestelltes Scarlett liefert schon im Ruherauschen ~0,02. 0,002 liegt damit
# eine Zehnerpotenz UNTER dem leisesten echten Mikrofon und zwanzigfach ueber
# der beobachteten Stille — Fehlalarm ist teurer als ein verpasster Fall.
# Am Geraet geprueft (18.08.2026, Scarlett Solo, ein 54-s-Diktat mit normal /
# leiser / noch leiser / stumm): Bei "leiser" (Whisper verstand noch) blieb die
# Wache still; bei "noch leiser" (Whisper registrierte nichts mehr) und in der
# Stille loeste sie aus — lautester Rohpegel 0,0004 in 5 s. Die Schwelle trennt
# damit genau dort, wo die Erkennung selbst aufgibt. Belegt, nicht nur hergeleitet.
KEIN_TON_SCHWELLE = 0.002
# Seit 6.6.6 gilt KEIN_TON_SCHWELLE nur noch fuer den Nachlauf-Guard
# (`stt/nachlauf.py`). Die Wache selbst warnte damit in 97 % der Faelle falsch:
# 1118 Warnungen vom 09.10. bis 22.12.2026, nach 1085 davon kam Text. Fynns
# Scarlett rauscht inzwischen bei 0,0003–0,0007; jede Denkpause von 5 s lag unter
# 0,002. Ein totes Mikrofon (19./20.11., PortAudio) lieferte 0,00002; ein
# lebendes Scarlett fiel in keiner Pause unter 0,00019. Mit dieser Schwelle im
# selben 5-s-Fenster waeren von 1118 Warnungen 16 geblieben: die vier leeren
# Aufnahmen und zwoelf, in denen der Ton MITTEN im Diktat auf 0,00002–0,0001
# abfiel (nach 55, 66, 129 s …) — dort ging der Rest des Diktats verloren.
TOTES_MIKRO_SCHWELLE = 0.0001
# Erst ab dieser Aufnahmedauer pruefen: Am Anfang ist Stille normal (Taste
# gedrueckt, Luft geholt, nachgedacht).
KEIN_TON_AB_S = 4.0
# Fenster, ueber das der lauteste Rohpegel zaehlt — laenger als jede Sprechpause,
# kurz genug, dass die Warnung noch waehrend des Diktats erscheint.
KEIN_TON_FENSTER_S = 5.0
# War in diesem Fenster schon Ton da, ist die Stille eine Sprechpause. Belegt an
# Fynns gespeicherten Aufnahmen (23.12.2026): In Pausen bis 6,7 s liefert das
# Scarlett fast exakt 0, danach kam jedes Mal wieder Ton. Die „Ausfaelle mitten im
# Diktat" oben waren also vermutlich solche Pausen. Ein Mikrofon, das wirklich
# ausfaellt, meldet die Wache damit spaeter, aber sie meldet es.
KEIN_TON_NACH_TON_S = 20.0
_ACCENT = QColor(PILLE_AKZENT)  # Brand-Akzent (✓, Edit-Modus-Rahmen)
_MARGIN = 24  # Abstand zum Bildschirmrand fuer die Presets
_FALLBACK_FLASH_MS = 3000  # so lange bleibt der Haken nach einem Fallback amber
# Formel-Vorschau: laenger als das normale Transkript, weil man eine Formel
# tatsaechlich LESEN muss — aber ohne Bestaetigungsklick, der den Fluss braeche.
_FORMULA_PREVIEW_MS = 5000
# So lange steht der Hinweis „liegt in der Zwischenablage". Laenger als die
# Formel-Vorschau: Wer ihn sehen soll, war gerade in einem anderen Fenster.
_IN_ABLAGE_MS = 12000

# Einrasten beim Ziehen: Innerhalb dieses Abstands springt die Pille auf eine
# ausgezeichnete Linie (Bildschirmmitte, Standard-Rand). Von Hand exakt zu treffen
# ist unmoeglich — „ein bisschen daneben" sieht man dafuer sofort. 18 px sind eng
# genug, dass eine bewusst schraege Position moeglich bleibt.
_SNAP_PX = 18

# Groessen-Presets: skalieren Pille, Buttons und Icons gemeinsam.
SIZE_FACTORS = {"compact": 0.85, "normal": 1.0, "large": 1.2}

# Positions-Presets: Schluessel → Anzeigename. "custom" = frei gezogen.
OVERLAY_PRESETS = [
    ("right_center", N_("Rechts")),
    ("left_center", N_("Links")),
    ("top_center", N_("Oben")),
    ("bottom_center", N_("Unten")),
]
