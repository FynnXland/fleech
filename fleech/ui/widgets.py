"""Wiederverwendbare Bausteine der Oberflaeche — Widgets, Karten, Helfer.

Alles hier ist seitenunabhaengig: Was mehr als eine Seite braucht, steht in
dieser Datei; was nur eine Seite braucht, bleibt bei ihr. Bis 5.4.0 lag das
zusammen mit allen Seiten in einer 2970-Zeilen-Datei.

Was nur das Fenstergeruest benutzt (Kopfzeile, Band, Fusszeile), steht in `ui/weg/`.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from ..i18n import dezimal, tr
from .theme import (
    ACCENT, ACCENT_DIM, BORDER_CONTROL, CARD, DEAKTIVIERT,
    FS_TEXT, MUTED, NAV_ACTIVE_BG, ON_ACCENT, RADIUS_KLEIN, RADIUS_MITTEL, ROW_HOVER, SCHWEBEND, TEXT, TRACK, _STREAK_SHADES, rund, style_button,
)


class _ElidedLabel(QLabel):
    """Einzeiliges Label, das seinen Text an der aktuellen Breite mit „…" elidiert
    (QLabel schneidet sonst hart ab). Fuer die flachen Verlaufszeilen im Design."""

    def __init__(self, text: str = ""):
        super().__init__()
        self._full = text
        self.setMinimumWidth(40)

    def setFullText(self, text: str) -> None:
        self._full = text
        self._elide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        from PySide6.QtGui import QFontMetrics

        fm = QFontMetrics(self.font())
        super().setText(fm.elidedText(self._full, Qt.ElideRight, max(20, self.width())))


class UsageBar(QWidget):
    """Balken fuer App-Nutzung: selbst gemalt statt QFrame+qlineargradient-Stops.

    Der fruehere CSS-Gradient-Trick (Hard-Stop bei "share") loeste die Stop-Position
    beim allerersten Polish VOR der finalen Layout-Breite auf und cachte sie —
    danach blieb JEDE Fuellung (unabhaengig vom tatsaechlichen Anteil) auf die
    Breite zu diesem fruehen Zeitpunkt eingefroren (sichtbar als winziger Streifen
    bei allen Balken). paintEvent nutzt dagegen IMMER die aktuelle Breite."""

    def __init__(self):
        super().__init__()
        self.share = 0.0
        self.setFixedHeight(6)  # Design-System: schlanker 6px-Balken, Radius 3

    def set_share(self, share: float) -> None:
        self.share = max(0.0, min(1.0, share))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, h = self.width(), self.height()
        radius = h / 2.0
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, w, h), QColor(TRACK))
        if self.share > 0:
            fill_w = min(w, max(h, w * self.share))  # Mindestbreite: sichtbarer Punkt
            p.fillRect(QRectF(0, 0, fill_w, h), QColor(ACCENT_DIM))


class StreakCalendar(QWidget):
    """GitHub-artiger Aktivitaets-Kalender der letzten ~14 Wochen."""

    CELL, GAP = 10, 3  # Design-System: 10px-Kacheln, 3px Gap, Radius 3

    def __init__(self):
        super().__init__()
        self.daily: dict[str, int] = {}
        self.setMinimumHeight(7 * (self.CELL + self.GAP))

    def set_data(self, daily: dict[str, int]) -> None:
        self.daily = daily
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        today = _dt.date.today()
        start = today - _dt.timedelta(days=97)
        start -= _dt.timedelta(days=start.weekday())  # auf Montag ausrichten
        day = start
        while day <= today:
            col = (day - start).days // 7
            row = day.weekday()
            count = self.daily.get(day.isoformat(), 0)
            shade = _STREAK_SHADES[min(3, count if count < 2 else (2 if count < 4 else 3))]
            p.setBrush(QColor(shade))
            p.drawRoundedRect(
                QRectF(col * (self.CELL + self.GAP),
                       row * (self.CELL + self.GAP), self.CELL, self.CELL), 3, 3,
            )
            day += _dt.timedelta(days=1)


def _suchfeld(platzhalter: str):
    """Schmales Suchfeld ueber einer Liste — Verlauf und Wortlisten teilen es sich,
    damit Suchen an beiden Stellen gleich aussieht und sich gleich anfuehlt.

    Escape leert das Feld: Wer nach der Suche wieder alles sehen will, soll nicht
    ruecklaufend loeschen muessen.
    """
    from PySide6.QtWidgets import QLineEdit

    feld = QLineEdit()
    feld.setPlaceholderText(platzhalter)
    feld.setClearButtonEnabled(True)
    feld.setStyleSheet(
        f"QLineEdit {{ background: {CARD}; color: {TEXT};"
        f"  border: 1px solid {BORDER_CONTROL}; border-radius: {RADIUS_MITTEL}px;"
        f"  padding: 5px 9px; font-size: {FS_TEXT}pt; }}"
        f"QLineEdit:focus {{ border-color: {ACCENT}; }}")
    return feld


def combo_qss() -> str:
    """Auswahlliste im dunklen Stil: geschlossenes Feld UND aufgeklappte Liste, damit
    das Dropdown nicht im hellen Systemstil aufpoppt."""
    from .chevron import apply_chevrons

    return apply_chevrons(
        f"QComboBox {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER_CONTROL};"
        f"  border-radius: {RADIUS_MITTEL}px; padding: 5px 10px; font-size: {FS_TEXT}pt; }}"
        f"QComboBox:hover {{ background: {ROW_HOVER}; }}"
        f"QComboBox:disabled {{ color: {DEAKTIVIERT}; }}"
        f"QComboBox::drop-down {{ border: none; width: 22px; }}"
        f"QComboBox::down-arrow {{ width: 11px; height: 11px; margin-right: 6px;"
        f"  image: url(__CHEV_DOWN__); }}"
        f"QComboBox QAbstractItemView {{ background: {SCHWEBEND}; color: {TEXT};"
        f"  border: 1px solid {TRACK}; outline: none; padding: 4px;"
        f"  selection-background-color: {NAV_ACTIVE_BG}; selection-color: {TEXT}; }}"
        f"QComboBox QAbstractItemView::item {{ min-height: 24px; padding: 4px 8px;"
        f"  border-radius: {RADIUS_KLEIN}px; }}")


def checkbox_qss() -> str:
    """Kaestchen im eigenen Stil: Rahmen 3:1, gefuellt im Akzent mit dunklem Haken
    (generiertes Icon, QSS kann keinen Haken zeichnen)."""
    from .chevron import apply_chevrons

    return apply_chevrons(
        f"QCheckBox {{ color: {TEXT}; font-size: {FS_TEXT}pt; spacing: 8px; }}"
        f"QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: {RADIUS_KLEIN}px;"
        f"  border: 1.5px solid {BORDER_CONTROL}; background: transparent; }}"
        f"QCheckBox::indicator:hover {{ border-color: {TEXT}; }}"
        f"QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};"
        f"  image: url(__CHEV_CHECK__); }}"
        f"QCheckBox:disabled {{ color: {MUTED}; }}")


def regler_qss() -> str:
    """Schieberegler auf schwebendem Grund: Spur und Griff mindestens 3:1. Fusions Griff
    ist im dunklen Thema kaum von seiner Spur zu unterscheiden."""
    return (f"QSlider::groove:horizontal {{ height: 4px; background: {BORDER_CONTROL};"
            f"  border-radius: {rund(4)}px; }}"
            f"QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: {rund(4)}px; }}"
            f"QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0;"
            f"  border-radius: {rund(14)}px; background: {TEXT}; }}")


def radio_qss() -> str:
    """Radioknopf: Rahmen 3:1, gewaehlt ein Akzentring — in Fusions Standard war der
    ungewaehlte Kreis auf dunklem Grund kaum zu sehen."""
    return (f"QRadioButton {{ color: {TEXT}; font-size: {FS_TEXT}pt; spacing: 8px; }}"
            f"QRadioButton::indicator {{ border-radius: {rund(16)}px; }}"
            f"QRadioButton::indicator:unchecked {{ width: 14px; height: 14px;"
            f"  border: 1px solid {BORDER_CONTROL}; background: transparent; }}"
            f"QRadioButton::indicator:unchecked:hover {{ border-color: {TEXT}; }}"
            f"QRadioButton::indicator:checked {{ width: 8px; height: 8px;"
            f"  border: 4px solid {ACCENT}; background: {ON_ACCENT}; }}"
            f"QRadioButton:disabled {{ color: {MUTED}; }}")


def menue_qss() -> str:
    """Kontext- und Auswahlmenues, auf der obersten Flaechenstufe."""
    return (f"QMenu {{ background: {SCHWEBEND}; color: {TEXT};"
            f"  border: 1px solid {TRACK}; border-radius: {RADIUS_MITTEL}px; padding: 4px; }}"
            f"QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: {RADIUS_KLEIN}px; }}"
            f"QMenu::item:selected {{ background: {NAV_ACTIVE_BG}; }}"
            f"QMenu::separator {{ height: 1px; background: {TRACK}; margin: 4px 8px; }}")


def _dauer(sekunden: float) -> str:
    """Sekunden → „46 s" | „3 min" | „1 h 12 min" | „15,1 Stunden".

    Vier Stufen statt einer Formel: „0,05 h" sagt niemandem etwas, „906 min" auch
    nicht mehr. Unter einer Minute braucht es Sekunden — sonst wird ein Diktat von
    46 s zu „1 min", und der Schnitt je Diktat waere fuer alle gleich. Ab zehn
    Stunden ist umgekehrt die Minute belanglos; dort ist die Dezimalstunde die
    Zahl, die man weitererzaehlt.
    """
    sekunden = max(0.0, float(sekunden or 0.0))
    if sekunden < 60:
        return f"{sekunden:.0f} s"
    minuten = sekunden / 60.0
    if minuten < 60:
        return f"{minuten:.0f} min"
    stunden, rest = int(minuten // 60), int(minuten) % 60
    if stunden < 10:
        return f"{stunden} h {rest} min" if rest else f"{stunden} h"
    return tr("{n} Stunden", n=dezimal(minuten / 60.0, 1))


# -- Rueckgaengig statt Rueckfrage ---------------------------------------------------

class RueckgaengigLeiste(QFrame):
    """„‚X' gelöscht · Rückgängig" — die Leiste nach einer umkehrbaren Loeschung.

    Muster (Premium-UX RF-4/RF-5): Umkehrbares wird sofort ausgefuehrt und bietet
    Rueckgaengig an, statt vorher zu fragen. Die Leiste verschwindet NICHT nach ein
    paar Sekunden — ein Rueckgaengig, das sich selbst wegraeumt, ist eine Falle. Sie
    bleibt, bis die Seite verlassen oder etwas anderes geaendert wird; das
    entscheidet die Seite und ruft dann `verwerfen()`.

    `zurueckholen`: Callable ohne Argumente — sollte eine gebundene Methode sein,
    nie ein Lambda, das die Seite faengt (Referenzzyklus-Falle, CLAUDE.md)."""

    def __init__(self, zurueckholen, parent=None):
        super().__init__(parent)
        self.setObjectName("rueckgaengig")
        self.setStyleSheet(
            f"QFrame#rueckgaengig {{ background: {NAV_ACTIVE_BG}; border: none;"
            f"  border-radius: {RADIUS_MITTEL}px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 6, 6)
        lay.setSpacing(10)
        self._text = QLabel("")
        self._text.setWordWrap(True)
        self._text.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; background: transparent;")
        self._knopf = style_button(QPushButton(tr("Rückgängig")))
        self._knopf.setToolTip(tr("Strg+Z"))
        self._knopf.clicked.connect(zurueckholen)
        lay.addWidget(self._text, 1)
        lay.addWidget(self._knopf)
        self.hide()

    def zeige(self, text: str) -> None:
        self._text.setText(text)
        self.show()

    def verwerfen(self) -> None:
        self.hide()
        self._text.setText("")

    def offen(self) -> bool:
        return not self.isHidden()
