"""Textbausteine der Einfuehrung — Titel, Fliesstext, Randnotiz, Auswahlbox."""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLabel

from ..chevron import apply_chevrons
from ..theme import ERFOLG, FEHLER, FS_LESE, FS_TEXT, FS_TITEL, MUTED, TEXT, WARNUNG

TITEL_STIL = f"color: {TEXT}; font-size: {FS_TITEL}pt; font-weight: 600;"
TEXT_STIL = f"color: {TEXT}; font-size: {FS_LESE}pt;"
NOTIZ_STIL = f"color: {MUTED}; font-size: {FS_TEXT}pt;"
ROT = f"color: {FEHLER}; font-size: {FS_TEXT}pt;"
GRUEN = f"color: {ERFOLG}; font-size: {FS_TEXT}pt;"
GELB = f"color: {WARNUNG}; font-size: {FS_TEXT}pt;"


def titel(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(TITEL_STIL)
    label.setWordWrap(True)
    return label


def text(inhalt: str) -> QLabel:
    label = QLabel(inhalt)
    label.setStyleSheet(TEXT_STIL)
    label.setWordWrap(True)
    return label


def notiz(inhalt: str) -> QLabel:
    label = QLabel(inhalt)
    label.setStyleSheet(NOTIZ_STIL)
    label.setWordWrap(True)
    return label


def auswahl() -> QComboBox:
    box = QComboBox()
    box.setStyleSheet(apply_chevrons(box.styleSheet() or ""))
    return box
