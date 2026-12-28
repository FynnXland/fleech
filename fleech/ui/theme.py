"""Design-System-Token und Button-Stile — die unterste Schicht der Oberflaeche.

Bewusst ein eigenes Modul und bewusst OHNE Abhaengigkeiten in die App hinein: Bis
5.4.0 standen diese Werte in `main_window.py`, und sechs andere Module zogen sie
von dort (`onboarding`, `profilepicker`, `settings_window`, `setuppage`,
`updatedialog` und ein inzwischen entfallener Dialog). Damit hing halb die Oberflaeche am Hauptfenster,
obwohl sie nur eine Farbe brauchte — eine verdrehte Richtung, die jeden Umbau am
Hauptfenster unnoetig gefaehrlich machte.

Hier darf nichts hinein, was Zustand haelt oder Widgets baut. Nur Werte und die
zwei Funktionen, die daraus Stylesheets machen.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from .themenwahl import HELL, thema

# Hell oder dunkel, einmal beim Start gewaehlt (`themenwahl`). Jeder Farb-Token nennt
# beide Werte in EINER Zeile — so kann keiner nur in einem Thema gepflegt werden.
THEMA = thema()


def _farbe(dunkel: str, hell: str) -> str:
    return hell if THEMA == HELL else dunkel


# Flaechen, vier Stufen: Grund, Leisten und Detailbereich, Karten und Felder,
# Schwebendes (Menues, Tooltips). Getrennt wird mit 1-px-Linien.
BG = _farbe("#22272A", "#EEF2F4")
SIDEBAR = _farbe("#293034", "#E0E8EB")
CARD = _farbe("#2E3539", "#FFFFFF")
SCHWEBEND = _farbe("#363E43", "#FFFFFF")

# Der Akzent heisst im Fenster „aktiv/ausgewaehlt" und steht auch als Schrift da. Das
# Fleech-Blau hat auf Weiss nur 2,1:1, im hellen Thema ist er deshalb ein tiefes
# Petrol. Das Blau selbst traegt dort das Band (BAND).
ACCENT = _farbe("#35C0D8", "#0A6172")
ACCENT_DIM = _farbe("#219FB8", "#1B7F92")   # nur Flaechen und Rahmen, keine Schrift
ACCENT_HELL = _farbe("#6FD6E8", "#084C59")  # hebt sich vom Akzent ab: Hover, AKZENT_FLAECHE
ON_ACCENT = _farbe("#0E2126", "#FFFFFF")    # Glyphe/Schrift AUF Akzentflaeche

# Das Band (Kopfbereich der neuen Oberflaeche), Marker und Hauptaktion.
BAND = _farbe("#219FB8", "#35C0D8")
BAND_TIEF = _farbe("#2CABC4", "#2BB0C8")    # Zeiger auf einer Station
AUF_BAND = "#0E2126"
AUF_BAND_2 = _farbe("#052830", "#0D3B47")
MARKER = _farbe("#6FD6E8", "#A9E5EF")       # von Fleech geaendert, darauf AUF_MARKER
AUF_MARKER = "#0E2126"
TAT = _farbe("#35C0D8", "#15191C")          # die eine Hauptaktion je Flaeche
TAT_HOVER = _farbe("#6FD6E8", "#333C41")
TAT_GEDRUECKT = _farbe("#219FB8", "#000000")
AUF_TAT = _farbe("#0E2126", "#FFFFFF")

TEXT = _farbe("#EEF1F2", "#15191C")
MUTED = _farbe("#B4BDC2", "#4F595F")        # Hinweise, Nebenangaben: ueberall >= 4,5:1
TEXT_2 = _farbe("#CBD3D7", "#3A4449")       # Zweittext: Rohfassung, Navigation
TRACK = _farbe("#3F494E", "#CFD8DC")        # Linien, Spuren von Balken und Reglern
NAV_ACTIVE_BG = _farbe("#27474F", "#C3E6ED")
AUSWAHL_BG = _farbe("#2A3F46", "#D6EEF3")   # gewaehlte Zeile in Listen
ROW_HOVER = _farbe("#363E43", "#E4EBEE")    # Zeilen-/Control-Hover
AKZENT_FLAECHE = _farbe("#1B3E47", "#C9EAF0")  # aktiver Filter-Chip (Zeitraum)


def toenung(anteil: float) -> str:
    """Durchscheinende Toenung in Schriftfarbe: im Dunklen heller, im Hellen dunkler.
    Weisse Ueberlagerungen waeren auf hellem Grund unsichtbar."""
    return _farbe(f"rgba(255,255,255,{anteil})", f"rgba(21,25,28,{anteil})")


BORDER_HAIRLINE = toenung(0.12)  # Hairline fuer Knoepfe/Trenner (Felder: BORDER_CONTROL)
BORDER_CARD = toenung(0.07)      # noch dezenter: Karten-Rahmen
# Rahmen von Bedienelementen, die man sonst nicht als solche erkennt: Eingabefelder,
# Auswahllisten, Checkbox-Kaestchen. WCAG 1.4.11 verlangt 3:1 gegen die Flaeche drumherum.
BORDER_CONTROL = _farbe("#8D999F", "#6F7C83")
# Fokusring fuer Tastaturbedienung (fleech/ui/fokusring.py).
FOCUS_RING = _farbe("#6FD6E8", "#15191C")

# -- Zustandsfarben ------------------------------------------------------------------
#
# Je Bedeutung EIN Wert fuer Schrift, alle >= 4,5:1 auf BG, SIDEBAR, CARD und ROW_HOVER
# in beiden Themen (tests/test_theme_kontrast.py). Leuchtendes Bernstein ist auf Weiss
# nicht lesbar: Als Flaeche mit dunkler Schrift gibt es dafuer WARNUNG_FLAECHE.
#
# AMBER heisst „Schau hier bitte nach" — kein Fehler, aber auch nicht glattgelaufen.
AMBER = _farbe("#E8AD45", "#7A4B00")
WARNUNG = AMBER
WARNUNG_FLAECHE = _farbe("#E0A030", "#F0B03C")
AUF_WARNUNG = "#1C1202"
ERFOLG = _farbe("#5FD39B", "#17633F")
FEHLER = _farbe("#FF9C90", "#A8231B")
DANGER_TEXT = FEHLER                        # Danger-Knoepfe (Verlauf löschen)
DEAKTIVIERT = _farbe("#737D82", "#98A3A8")  # gesperrter Text (von WCAG ausgenommen)
TOOLTIP_BG = SCHWEBEND
SCHLIESSEN_HOVER = _farbe("#B4373C", "#E08A8E")  # Schliessen-Knopf der Titelleiste

# -- Pille und Tray: in beiden Themen gleich ------------------------------------------
#
# Beide liegen auf fremdem Grund (Bildschirm, Taskleiste) und nicht im Fenster. Die
# Pille sieht deshalb immer gleich aus (Nutzerentscheidung 2026-12-27), und nichts in
# `overlaypille/` darf eine Farbe nehmen, die mit dem Thema wechselt
# (tests/test_themen.py).
PILLE_AKZENT = "#35C0D8"
PILLE_TEXT = "#E8E8EC"
PILLE_TOENUNG = "rgba(255,255,255,0.08)"
TRAY_RUHE = "#9A9DA6"
TRAY_ARBEIT = "#E0A030"
AUFNAHME = "#E04848"                        # Tray-Symbol waehrend der Aufnahme
FEHLER_SYMBOL = "#B03060"                   # Tray-Symbol bei Fehler — karmesin, damit es
                                            # sich vom Aufnahme-Rot unterscheidet (kein Text)

# Modusfarben (Punkt in der Profilliste, Rahmen der Pille) — bewusst OHNE den
# Akzent, der im ganzen Programm „aktiv/ausgewaehlt" heisst. Wie die Profilfarben
# eine dokumentierte Ausnahme: nur als Punkt oder Rahmen, nie als Knopf-Flaeche.
MODUS_FARBEN = {"math": "#AA78F0", "prompt": "#E8A13C",
                "email": "#6E86C8", "summary": "#7FD1A6"}

# -- Schrift ------------------------------------------------------------------------
#
# Sechs Stufen nach Rolle (Oberflaeche 7.0; bis 6.6.8 sechs, bis 6.6.4 vierzehn):
#
#   FS_KLEIN       12 px  Hinweise, Abschnittsmarken, Chips, Nebenspalten
#   FS_TEXT        13 px  Grundschrift: Formulare, Listen, Knoepfe, Lesetext (= FS_LESE)
#   FS_UNTERTITEL  15 px  Ueberschrift innerhalb einer Seite
#   FS_WORT        16 px  deine Worte und die Einstellungssaetze (fleech/ui/weg)
#   FS_WORT_GROSS  22 px  das geoeffnete Diktat (fleech/ui/weg)
#   FS_TITEL       20 px  Seitentitel und Kennzahlen (= FS_ZAHL)
#
# Dazu FS_MARKE fuer den Schriftzug „Fleech" neben dem Logo — Teil der Marke,
# keine Textstufe. `tests/test_design_token.py` haelt fest, dass ausserhalb dieser
# Datei keine Schriftgroesse, kein Radius und kein Hex-Wert als Zahl steht.
FS_KLEIN = 9
FS_TEXT = 9.75
FS_LESE = FS_TEXT
FS_UNTERTITEL = 11.25
FS_WORT = 12
FS_WORT_GROSS = 16.5
FS_TITEL = 15
FS_ZAHL = FS_TITEL
FS_MARKE = 11.25
FS_START = 40          # Schriftzug im Startfenster, ebenfalls Teil der Marke
SCHRIFTSTUFEN = (FS_KLEIN, FS_TEXT, FS_UNTERTITEL, FS_WORT, FS_TITEL,
                 FS_WORT_GROSS)

# Beide Schriften liegen in `assets/fonts` und werden in `grundstil.py` geladen — damit
# sieht Fleech unter Windows und Linux gleich aus. Zahlen und Tasten stehen in der
# Schreibmaschinenschrift: Spalten fluchten, und „F9“ liest sich als Taste.
FONT_UI = "Inter"
FONT_MONO = "Geist Mono"

# -- Radien -------------------------------------------------------------------------
#
# Drei Stufen (bis 6.6.4: zehn Werte von 2 bis 16 px). Runde Formen — Balken,
# Schieberegler-Griff, Farbkreis — nehmen die halbe Hoehe: `rund(hoehe)`.
RADIUS_KLEIN = 4      # Checkbox-Kaestchen, Scroll-Griffe, Menue-Eintraege, Badges
RADIUS_MITTEL = 6     # Bedienelemente: Knoepfe, Felder, Chips, Tooltips, Menues
RADIUS_GROSS = 8     # Karten und Flaechen, die Inhalt tragen


def rund(hoehe: int) -> int:
    """Radius fuer eine durchgehend runde Form der Hoehe `hoehe`."""
    return hoehe // 2


# -- Formulare ----------------------------------------------------------------------
#
# Feste Breite der Bezeichnungsspalte aller Einstellungsseiten. Bis 6.6.4 nahm
# jede Seite ihre laengste Bezeichnung — die Feldspalte sprang beim Durchklicken
# zwischen x≈488 und x≈623. Die laengste Bezeichnung samt „?" passt hinein
# (tests/test_design_token.py misst nach).
FORM_LABEL_W = 240

# Aktivitaetsraster, von „nichts" bis „viel" — viel hebt sich am staerksten vom Grund ab.
_STREAK_SHADES = [_farbe("#3F494E", "#DCE4E7"), _farbe("#1F6673", "#8CCBD7"),
                  _farbe("#219FB8", "#1B7F92"), _farbe("#35C0D8", "#0A6172")]

# -- Seitenmasse ---------------------------------------------------------------------
#
# Jede Hauptseite (Home, Insights, Profile, Apps) haelt denselben Rand, denselben
# Abstand zwischen den Bloecken und dieselbe Titelgroesse. Vorher standen die
# Werte viermal einzeln im Code, und Apps war dabei herausgewachsen: Rand
# 28/24/28/20 statt 20/18/20/18 und ein 17-pt-Titel gegen sonst 12 pt. Beim
# Umschalten sprang dadurch das ganze Layout — sichtbar an den Pillen, die
# ploetzlich weiter vom Rand standen.
#
# Als Konstante und nicht als Zahl in jeder Datei, damit genau das nicht wieder
# passiert; `tests/test_ui_struktur.py` haelt es zusaetzlich fest.
PAGE_MARGINS = (24, 18, 24, 16)     # links, oben, rechts, unten
PAGE_SPACING = 12                   # Karten-Grid-Gap des Design-Systems
PAGE_TITLE_PT = FS_TITEL            # Seitentitel („Insights", „Profile", „Apps")


def page_title_qss() -> str:
    """Stil fuer den Seitentitel — eine Zeile, damit alle vier gleich aussehen."""
    return f"color: {TEXT}; font-size: {PAGE_TITLE_PT}pt; font-weight: 600;"


def button_qss(variant: str = "default") -> str:
    """Button-Stile des Design-Systems: default (Karte + Hairline), primary
    (Akzent, dunkle Schrift), danger (rote Schrift, roter Hover), ghost (nackt)."""
    base = (f"QPushButton {{ font-size: {FS_LESE}pt; font-weight: 500;"
            f"  border-radius: {RADIUS_MITTEL}px; padding: 6px 14px; outline: none; }}"
            f"QPushButton:disabled {{ color: {DEAKTIVIERT}; }}")
    variants = {
        "default": (
            f"QPushButton {{ background: {CARD}; color: {TEXT};"
            f"  border: 1px solid {BORDER_HAIRLINE}; }}"
            f"QPushButton:hover {{ background: {ROW_HOVER}; }}"
            f"QPushButton:pressed {{ background: {SIDEBAR}; }}"
        ),
        "primary": (
            f"QPushButton {{ background: {TAT}; color: {AUF_TAT};"
            f"  border: none; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {TAT_HOVER}; }}"
            f"QPushButton:pressed {{ background: {TAT_GEDRUECKT}; }}"
        ),
        "danger": (
            f"QPushButton {{ background: {CARD}; color: {DANGER_TEXT};"
            f"  border: 1px solid {BORDER_HAIRLINE}; }}"
            f"QPushButton:hover {{ background: rgba(220,90,90,0.16);"
            f"  border-color: rgba(220,90,90,0.4); }}"
        ),
        "ghost": (
            f"QPushButton {{ background: transparent; color: {MUTED}; border: none; }}"
            f"QPushButton:hover {{ background: {CARD}; color: {TEXT}; }}"
        ),
    }
    return base + variants.get(variant, variants["default"])


def style_button(btn: QPushButton, variant: str = "default") -> QPushButton:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(button_qss(variant))
    return btn
