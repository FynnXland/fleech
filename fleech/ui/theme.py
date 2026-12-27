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

# Flaechen, vier Stufen (Oberflaeche 7.0): Grund, Leisten und Detailbereich, Karten
# und Felder, Schwebendes (Menues, Tooltips). Getrennt wird mit 1-px-Linien, nicht mit
# immer helleren Kaesten.
BG = "#121418"
SIDEBAR = "#16181C"
CARD = "#1C1F25"
SCHWEBEND = "#22262E"
ACCENT = "#35C0D8"
ACCENT_DIM = "#219FB8"
ACCENT_HELL = "#6FD6E8"                     # Hover der Hauptaktion, Schrift auf AKZENT_FLAECHE
TEXT = "#E8E8EC"
# Gedaempfter Text. Bis 6.6.2 #8A8A92 — das hatte auf Kartenflaeche (CARD) nur
# 4,43:1, knapp unter WCAG-AA 4,5:1, und Hinweise in 8–9 pt stehen genau dort.
# Jetzt ≥ 4,5:1 auf BG, SIDEBAR, CARD und ROW_HOVER (tests/test_theme_kontrast.py).
MUTED = "#9A9DA6"
TEXT_2 = "#B4B7BF"                          # Zweittext: Rohfassung, Nebenangaben, Navigation
TRACK = "#2E3742"
NAV_ACTIVE_BG = "#243A40"
AUSWAHL_BG = "#1F2A30"                      # gewaehlte Zeile in Listen
ROW_HOVER = "#242830"                       # Zeilen-/Control-Hover (eine Stufe heller)
BORDER_HAIRLINE = "rgba(255,255,255,0.08)"  # Hairline fuer Knoepfe/Trenner (Felder: BORDER_CONTROL)
BORDER_CARD = "rgba(255,255,255,0.04)"      # noch dezenter: Karten-Rahmen
# Rahmen von Bedienelementen, die man sonst nicht als solche erkennt: Eingabefelder,
# Auswahllisten, Checkbox-Kaestchen. Die Hairline oben (≈ 1,2:1) reicht fuer Karten
# und Trenner, aber ein leeres Feld (CARD auf BG: 1,17:1) war damit kaum als Feld
# zu sehen. WCAG 1.4.11 verlangt 3:1 gegen die Flaeche drumherum — BG und CARD.
BORDER_CONTROL = "#6B727E"
# Fokusring fuer Tastaturbedienung (fleech/ui/fokusring.py).
FOCUS_RING = "#35C0D8"
ON_ACCENT = "#0E2126"                       # dunkle Glyphe/Schrift AUF Akzentflaeche
# „Schau hier bitte nach" — kein Fehler, aber auch nicht glattgelaufen. Dieselbe
# Bedeutung wie der amberne Haken der Pille nach einem Rueckfall; jetzt auch im
# Verlauf, wo der Grund steht.
AMBER = "#E0A030"

# -- Zustandsfarben fuer Text --------------------------------------------------------
#
# Bis 6.6.4 standen Gruen, Gelb und Rot als Hex-Werte in jeder Datei, die sie
# brauchte — vier Rottoene, drei Gelbtoene, und das Fehlerrot #E5484D hatte auf
# Kartenflaeche nur 3,9:1. Jetzt je Bedeutung EIN Wert, alle ≥ 4,5:1 auf BG,
# SIDEBAR, CARD und ROW_HOVER (tests/test_theme_kontrast.py).
ERFOLG = "#4CC38A"
WARNUNG = AMBER
FEHLER = "#EE7777"
DANGER_TEXT = FEHLER                        # Danger-Knoepfe (Verlauf löschen)
DEAKTIVIERT = "#5A5C64"                     # gesperrter Text (von WCAG ausgenommen)
TOOLTIP_BG = SCHWEBEND
AKZENT_FLAECHE = "#16333A"                  # aktiver Filter-Chip (Zeitraum)
AUFNAHME = "#E04848"                        # Tray-Symbol waehrend der Aufnahme
FEHLER_SYMBOL = "#B03060"                   # Tray-Symbol bei Fehler — karmesin, damit es
                                            # sich vom Aufnahme-Rot unterscheidet (kein Text)
SCHLIESSEN_HOVER = "#B4373C"                # Schliessen-Knopf der Titelleiste

# Modusfarben (Punkt in der Profilliste, Rahmen der Pille) — bewusst OHNE den
# Akzent, der im ganzen Programm „aktiv/ausgewaehlt" heisst. Wie die Profilfarben
# eine dokumentierte Ausnahme: nur als Punkt oder Rahmen, nie als Knopf-Flaeche.
MODUS_FARBEN = {"math": "#AA78F0", "prompt": "#E8A13C",
                "email": "#6E86C8", "summary": "#7FD1A6"}

# -- Schrift ------------------------------------------------------------------------
#
# Vier Stufen nach Rolle (Oberflaeche 7.0; bis 6.6.8 sechs, bis 6.6.4 vierzehn):
#
#   FS_KLEIN       12 px  Hinweise, Abschnittsmarken, Chips, Nebenspalten
#   FS_TEXT        13 px  Grundschrift: Formulare, Listen, Knoepfe, Lesetext (= FS_LESE)
#   FS_UNTERTITEL  15 px  Ueberschrift innerhalb einer Seite
#   FS_TITEL       20 px  Seitentitel und Kennzahlen (= FS_ZAHL)
#
# Dazu FS_MARKE fuer den Schriftzug „Fleech" neben dem Logo — Teil der Marke,
# keine Textstufe. `tests/test_design_token.py` haelt fest, dass ausserhalb dieser
# Datei keine Schriftgroesse, kein Radius und kein Hex-Wert als Zahl steht.
FS_KLEIN = 9
FS_TEXT = 9.75
FS_LESE = FS_TEXT
FS_UNTERTITEL = 11.25
FS_TITEL = 15
FS_ZAHL = FS_TITEL
FS_MARKE = 11.25
SCHRIFTSTUFEN = (FS_KLEIN, FS_TEXT, FS_UNTERTITEL, FS_TITEL)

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

_STREAK_SHADES = ["#2A313B", "#12525F", "#219FB8", "#35C0D8"]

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
            f"QPushButton {{ background: {ACCENT}; color: {ON_ACCENT};"
            f"  border: none; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {ACCENT_HELL}; }}"
            f"QPushButton:pressed {{ background: {ACCENT_DIM}; }}"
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
