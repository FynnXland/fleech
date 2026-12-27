"""Grundstil der ganzen App: Fusion, Palette, globales Stylesheet, Fokusring.

Bis 6.6.2 stand das als `_apply_dark_theme` in `desktop.py` — mit den Farben als
festen Hex-Werten, die `theme.py` zum zweiten Mal aufschrieben. Wer dort einen
Ton aenderte (etwa MUTED fuer den Kontrast), aenderte ihn nur halb: Platzhalter in
Eingabefeldern, Spinboxen und Tooltips blieben beim alten Wert. Jetzt kommt jede
Farbe hier aus `theme.py`.

Gilt fuer ALLE Fenster (Hauptfenster, Einstellungen, Einfuehrung, Dialoge), weil
es an der QApplication haengt. Seiten- und Widget-Stylesheets kommen obendrauf.
"""

from __future__ import annotations

import logging

from .theme import (
    ACCENT, ACCENT_DIM, BG, BORDER_CONTROL, CARD, DEAKTIVIERT, FONT_UI, FS_TEXT, MUTED,
    NAV_ACTIVE_BG, RADIUS_KLEIN, RADIUS_MITTEL, SIDEBAR, TEXT, TOOLTIP_BG, TRACK,
)

log = logging.getLogger(__name__)

# Deaktivierter Text (DEAKTIVIERT) bleibt unter 4,5:1 — WCAG nimmt deaktivierte
# Elemente ausdruecklich aus, und sie sollen sich ja von bedienbaren abheben.
_DISABLED = DEAKTIVIERT
_TOOLTIP_BG = TOOLTIP_BG

# Schlanke Scrollbars (ohne Pfeil-Buttons), dunkle Spinboxen mit gemalten Pfeilen,
# dunkle Tooltips — das durchgaengige Dark-Design fuer Standard-Widgets.
_GLOBAL_QSS = f"""
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px 2px 2px 0; }}
QScrollBar::handle:vertical {{
    background: rgba(255,255,255,0.13); border-radius: {RADIUS_KLEIN}px; min-height: 34px;
}}
QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,0.28); }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; width: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0 2px 2px 2px; }}
QScrollBar::handle:horizontal {{
    background: rgba(255,255,255,0.13); border-radius: {RADIUS_KLEIN}px; min-width: 34px;
}}
QScrollBar::handle:horizontal:hover {{ background: rgba(255,255,255,0.28); }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; height: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QAbstractSpinBox {{
    background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};
    border-radius: {RADIUS_MITTEL}px; padding: 3px 6px;
}}
QAbstractSpinBox:focus {{ border-color: {ACCENT_DIM}; }}
QAbstractSpinBox::up-button {{
    subcontrol-origin: border; subcontrol-position: top right; width: 20px;
    border: none; border-left: 1px solid {TRACK}; border-top-right-radius: {RADIUS_MITTEL}px;
}}
QAbstractSpinBox::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right; width: 20px;
    border: none; border-left: 1px solid {TRACK}; border-bottom-right-radius: {RADIUS_MITTEL}px;
}}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{
    background: {NAV_ACTIVE_BG};
}}
QAbstractSpinBox::up-button:pressed, QAbstractSpinBox::down-button:pressed {{
    background: {SIDEBAR};
}}
QAbstractSpinBox::up-arrow {{ width: 9px; height: 9px; image: url(__CHEV_UP__); }}
QAbstractSpinBox::up-arrow:hover {{ image: url(__CHEV_UP_HL__); }}
QAbstractSpinBox::down-arrow {{ width: 9px; height: 9px; image: url(__CHEV_DOWN__); }}
QAbstractSpinBox::down-arrow:hover {{ image: url(__CHEV_DOWN_HL__); }}
/* Qts eigenes Fokus-Rechteck aus: den sichtbaren Fokus malt `fokusring.py`. */
QPushButton, QToolButton, QCheckBox, QRadioButton {{ outline: none; }}
QToolTip {{
    background: {_TOOLTIP_BG}; color: {TEXT}; border: 1px solid {TRACK};
    border-radius: {RADIUS_MITTEL}px; padding: 6px 8px; font-size: {FS_TEXT}pt;
}}
"""


def lade_schriften() -> None:
    """Die mitgelieferten Schriften anmelden. Fehlt der Ordner, nimmt Qt die
    Systemschrift — ein Schoenheitsfehler, kein Grund, nicht zu starten."""
    from PySide6.QtGui import QFontDatabase

    from ..resources import asset

    for datei in sorted(asset("fonts").glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(datei)) < 0:
            log.warning("Schrift %s nicht ladbar.", datei.name)


def wende_an(app) -> None:
    """Durchgehender Dark Mode (Fusion + Brand-Palette) und Tastatur-Fokusring."""
    from PySide6.QtGui import QColor, QFont, QPalette

    from .chevron import apply_chevrons
    from .fokusring import installiere
    from .widgets import checkbox_qss, combo_qss, radio_qss

    app.setStyle("Fusion")
    lade_schriften()
    schrift = QFont(FONT_UI)
    schrift.setPointSizeF(FS_TEXT)
    app.setFont(schrift)
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.WindowText, QColor(TEXT))
    pal.setColor(QPalette.Base, QColor(CARD))
    pal.setColor(QPalette.AlternateBase, QColor(SIDEBAR))
    pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.PlaceholderText, QColor(MUTED))
    pal.setColor(QPalette.Button, QColor(CARD))
    pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.ToolTipBase, QColor(CARD))
    pal.setColor(QPalette.ToolTipText, QColor(TEXT))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor(BG))
    pal.setColor(QPalette.Link, QColor(ACCENT))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(_DISABLED))
    app.setPalette(pal)
    # Auswahl, Haken und Radioknopf gelten in JEDEM Fenster gleich — bis 6.6.8 trug sie
    # nur, wer sie selbst setzte, und die Einfuehrung zeigte Fusions Standard.
    app.setStyleSheet(apply_chevrons(_GLOBAL_QSS) + combo_qss() + checkbox_qss() + radio_qss())
    installiere(app)
