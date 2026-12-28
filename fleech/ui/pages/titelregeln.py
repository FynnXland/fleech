"""Titel-Ausnahmen der Apps-Seite: die Zeile mit sichtbarem ×.

Bis 6.6.3 entfernte ein Doppelklick eine Ausnahme — unauffindbar, leicht auf der
falschen Zeile ausgeloest und ohne Rueckweg (Audit-Befund 4). Jetzt traegt jede
Zeile ein ×, und das Entfernen laesst sich rueckgaengig machen wie das Loeschen
eines Profils oder eines Verlaufseintrags: ein Muster fuer alle Einzel-Loeschungen.

Entfernen und Zuruecklegen selbst stehen in `fleech/appzuordnung.py`.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ...i18n import tr
from ..theme import FS_LESE, MUTED, RADIUS_MITTEL, TEXT, TRACK
from ..widgets import _x_icon


class RegelZeile(QWidget):
    """„Titel enthält … → Profil" mit einem × rechts, das immer sichtbar ist.

    `entfernen`: Callable ohne Argumente (vom Aufrufer an diese Regel gebunden)."""

    def __init__(self, text: str, titel: str, entfernen, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 4, 4)
        self.setMinimumHeight(32)
        lay.setSpacing(6)
        beschriftung = QLabel(text)
        beschriftung.setStyleSheet(f"color: {TEXT}; font-size: {FS_LESE}pt; background: transparent;")
        lay.addWidget(beschriftung, 1)
        self.knopf = QPushButton()
        self.knopf.setIcon(_x_icon(MUTED))
        self.knopf.setIconSize(QSize(14, 14))
        self.knopf.setFixedSize(24, 24)          # WCAG 2.5.8: 24 px Zielflaeche
        self.knopf.setCursor(Qt.PointingHandCursor)
        self.knopf.setToolTip(tr("Ausnahme entfernen"))
        self.knopf.setAccessibleName(tr("Ausnahme „{titel}“ entfernen", titel=titel))
        self.knopf.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: {RADIUS_MITTEL}px; }}"
            f"QPushButton:hover {{ background: {TRACK}; }}")
        self.knopf.clicked.connect(entfernen)
        lay.addWidget(self.knopf)
