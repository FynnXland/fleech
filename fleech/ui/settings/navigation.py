"""Navigation der Einstellungen: Seitenliste links — im schmalen Fenster eine Auswahl oben.

Mixin des Panels (wie `wortprobe`): Es legt `_nav`, `_leiste`, `_auswahl` und
`_auswahl_box` an und ordnet sie bei jeder Groessenaenderung.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QListWidget, QVBoxLayout, QWidget,
)

from ...i18n import tr
from ..theme import BORDER_HAIRLINE, page_title_qss


class NavigationMixin:
    # Unter dieser Breite wird die Seitenliste zur Auswahl oben, und Bezeichnungen
    # stehen ueber ihrem Feld statt daneben.
    SCHMAL_UNTER = 820
    ZEILEN_UNTER = 560          # Breite der Seite selbst

    def _baue_leiste(self) -> QFrame:
        leiste = QFrame()
        leiste.setObjectName("einstellungsliste")
        leiste.setStyleSheet(f"QFrame#einstellungsliste {{ border: none;"
                             f"  border-right: 1px solid {BORDER_HAIRLINE}; }}")
        lay = QVBoxLayout(leiste)
        lay.setContentsMargins(10, 18, 10, 8)
        lay.setSpacing(10)
        titel = QLabel(tr("Einstellungen"))
        titel.setStyleSheet(page_title_qss() + " padding-left: 10px;")
        lay.addWidget(titel)
        self._nav = QListWidget()
        self._nav.addItems([tr(name) for name in self.PAGES])
        self._nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._nav.setAccessibleName(tr("Einstellungen"))
        lay.addWidget(self._nav, 1)
        leiste.setFixedWidth(200)
        return leiste

    def _baue_auswahl(self) -> QWidget:
        halter = QWidget()
        lay = QHBoxLayout(halter)
        lay.setContentsMargins(24, 18, 24, 0)
        lay.setSpacing(14)
        titel = QLabel(tr("Einstellungen"))
        titel.setStyleSheet(page_title_qss())
        lay.addWidget(titel)
        self._auswahl_box = QComboBox()
        self._auswahl_box.addItems([tr(name) for name in self.PAGES])
        self._auswahl_box.setAccessibleName(tr("Seite der Einstellungen"))
        lay.addWidget(self._auswahl_box, 1)
        return halter

    def _ordne(self) -> None:
        schmal = self.width() < self.SCHMAL_UNTER
        self._leiste.setHidden(schmal)
        self._auswahl.setHidden(not schmal)
        breite = self.width() - (0 if schmal else self._leiste.width())
        umbrechen = breite < self.ZEILEN_UNTER
        for form in self._pages.findChildren(QFormLayout):
            form.setRowWrapPolicy(QFormLayout.WrapAllRows if umbrechen
                                  else QFormLayout.DontWrapRows)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ordne()

    def _bereitschaft_gewaehlt(self, _stufe: str) -> None:
        from .settings.leistung import folgt

        folgt(self)
        self._changed("warmhold")
