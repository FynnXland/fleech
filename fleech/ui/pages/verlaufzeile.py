"""Eine Zeile der Home-Timeline: Uhrzeit, Text, Modell, Aufnahme, Loeschen — mit
Maus und Tastatur.

Aus `home.py` ausgezogen, als die Zeile Tastaturbedienung bekam (6.6.5): Die Seite
baut und fuellt die Liste, die Zeile weiss, wie man sie bedient.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QWidget

from ...gruende import anzeige as grund_text
from ...i18n import tr
from ..theme import (
    ACCENT, AMBER, FS_KLEIN, FS_LESE, FS_TEXT, MUTED, RADIUS_MITTEL, ROW_HOVER, TEXT, TRACK,
)
from ..widgets import _ElidedLabel, _x_icon, ton_icon
from .anzeigetext import dauer, modelle

MODELL_BREITE = 100
# Darunter gehoert der Platz dem Text; das Modell steht weiter im Tooltip.
MODELL_AB_ZEILE = 420


def _symbolknopf(icon, hinweis: str) -> QPushButton:
    knopf = QPushButton()
    knopf.setIcon(icon)
    knopf.setIconSize(QSize(14, 14))
    knopf.setFixedSize(24, 24)
    knopf.setCursor(Qt.PointingHandCursor)
    knopf.setToolTip(hinweis)
    knopf.setFocusPolicy(Qt.NoFocus)
    knopf.setStyleSheet(
        f"QPushButton {{ background: transparent; border: none; border-radius: {RADIUS_MITTEL}px; }}"
        f"QPushButton:hover {{ background: {TRACK}; }}")
    return knopf


class HistoryEntryRow(QFrame):
    """Flache Verlaufszeile (Design-System): Uhrzeit · einzeiliger Text · Loeschen.
    Transparent, hebt sich beim Hover an (ROW_HOVER); der Loeschen-Button erscheint
    bei Hover ODER Tastaturfokus. Klick auf die Zeile oeffnet den vollen Text; der
    Loeschen-Button verschluckt seinen Klick (Qt liefert das Event dem Button).

    Tastatur (seit 6.6.5, vorher war der Verlauf nur mit der Maus bedienbar): Tab
    fuehrt EINMAL in die Liste — nur die zuletzt fokussierte Zeile ist Tab-Stopp,
    sonst muesste man durch bis zu 200 Zeilen tabben. Pfeil hoch/runter wandert,
    Enter/Leertaste oeffnet, Entf loescht (mit Rueckgaengig der Seite), die
    Menue-Taste oder Umschalt+F10 oeffnet das Kontextmenue."""

    clicked = Signal()
    ton_gewuenscht = Signal(int)            # Diktatnummer
    # Rechtsklick — der Aufrufer haengt daran das Kontextmenue (Nachbearbeitung).
    # Als Signal statt fest verdrahtetem Menue: Die Zeile weiss nichts von Profilen
    # und Pipeline, sie meldet nur, dass jemand rechts geklickt hat.
    context_requested = Signal(object)      # QPoint (global)

    def __init__(self, entry: dict, on_delete):
        super().__init__()
        self.setObjectName("entry")
        self.setStyleSheet(
            f"QFrame#entry {{ background: transparent; border-radius: {RADIUS_MITTEL}px; }}"
            f"QFrame#entry:hover {{ background: {ROW_HOVER}; }}"
        )
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Klicken für den vollen Text"))
        self.entry_id = entry["id"]
        self._on_delete = on_delete
        self.setFocusPolicy(Qt.ClickFocus)      # Tab-Stopp vergibt `tabstopp_setzen`

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(10)
        time_label = QLabel(_dt.datetime.fromtimestamp(entry["ts"]).strftime("%H:%M"))
        time_label.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt; background: transparent;")
        time_label.setFixedWidth(44)
        text_label = _ElidedLabel()
        text_label.setStyleSheet(f"color: {TEXT}; font-size: {FS_LESE}pt; background: transparent;")
        text_label.setFullText(entry["cleaned"])

        self._del_btn = del_btn = _symbolknopf(_x_icon(MUTED), tr("Eintrag löschen"))
        _id = self.entry_id                       # nur die Zahl fangen, nie `self`
        del_btn.clicked.connect(lambda: on_delete(_id))
        # Erst beim Hover sichtbar — Platz bleibt reserviert (keine Layout-Spruenge).
        sp = del_btn.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        del_btn.setSizePolicy(sp)
        del_btn.hide()
        row.addWidget(time_label)
        row.addWidget(text_label, 1)
        # Amberner Punkt, wenn etwas nicht glatt lief (V-1). Bisher sah ein Diktat,
        # bei dem der Rohtext einsprang oder Woerter wegfielen, im Verlauf aus wie
        # jedes andere — der Grund war nur im Moment des Einfuegens sichtbar.
        # Feste Breite und nur ein Zeichen: kein Layoutbruch in der Zeile.
        grund = grund_text(str(entry.get("reason", "") or "").strip())
        if grund:
            mark = QLabel("●")
            mark.setStyleSheet(
                f"color: {AMBER}; font-size: {FS_KLEIN}pt; background: transparent;")
            mark.setFixedWidth(12)
            mark.setToolTip(grund)
            row.addWidget(mark)
            self.setToolTip(tr("{grund} — klicken für den vollen Text", grund=grund))
        # Modell und Aufnahme in festen Spalten, damit die Zeilen untereinander fluchten.
        self._modell = _ElidedLabel()
        self._modell.setFixedWidth(MODELL_BREITE)
        self._modell.setStyleSheet(
            f"color: {MUTED}; font-size: {FS_KLEIN}pt; background: transparent;")
        self._modell.setFullText(str(entry.get("ki_modell") or ""))
        womit = modelle(entry)
        if womit:
            self._modell.setToolTip(womit)
            self.setToolTip(f"{self.toolTip()}\n{womit}")
        row.addWidget(self._modell)
        self._ton_btn = None
        if entry.get("ton") is not None:      # None = es gibt keine einzige Aufnahme
            self._dauer = dauer(entry.get("audio_seconds", 0))
            self._ton_btn = _symbolknopf(ton_icon(MUTED, False), "")
            self._ton_btn.clicked.connect(self._melde_ton)
            platz = self._ton_btn.sizePolicy()
            platz.setRetainSizeWhenHidden(True)
            self._ton_btn.setSizePolicy(platz)
            self._ton_btn.setHidden(not entry["ton"])
            self.zeige_wiedergabe(0)
            row.addWidget(self._ton_btn)
        row.addWidget(del_btn)
        zeit = time_label.text()
        self.setAccessibleName(f"{zeit} {entry['cleaned'][:120]}")
        self.setAccessibleDescription(
            tr("Enter öffnet den vollen Text, Entf löscht den Eintrag."))

    def _melde_ton(self) -> None:
        self.ton_gewuenscht.emit(self.entry_id)

    def zeige_wiedergabe(self, nummer: int) -> None:
        """`nummer` = welches Diktat gerade abgespielt wird (0 = keines)."""
        if self._ton_btn is None:
            return
        laeuft = nummer == self.entry_id
        self._ton_btn.setIcon(ton_icon(ACCENT if laeuft else MUTED, laeuft))
        text = (tr("Wiedergabe anhalten") if laeuft
                else tr("Aufnahme anhören ({dauer})", dauer=self._dauer))
        self._ton_btn.setToolTip(text)
        self._ton_btn.setAccessibleName(text)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._modell.setHidden(self.width() < MODELL_AB_ZEILE)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self.context_requested.emit(event.globalPosition().toPoint())
            return
        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._del_btn.show()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if not self.hasFocus():
            self._del_btn.hide()

    def mouseReleaseEvent(self, event) -> None:
        # Wie ein Button: nur ausloesen, wenn der Klick auch AUF der Karte endet
        # (Press-und-wieder-rausgezogen soll den Dialog nicht oeffnen).
        if event.button() == Qt.LeftButton and \
                self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- Tastatur ------------------------------------------------------------------

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self._del_btn.show()
        tabstopp_setzen(self)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if not self.underMouse():
            self._del_btn.hide()

    def keyPressEvent(self, event) -> None:
        taste = event.key()
        if taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        elif taste == Qt.Key_Delete:
            # Loeschen baut die Liste neu auf — diese Zeile und ihre Nachbarn
            # sind danach zum Loeschen vorgemerkt. Darum die STELLE merken und
            # danach die neue Zeile an derselben Stelle fokussieren.
            eltern, stelle = self.parentWidget(), _zeilen(self).index(self)
            self._on_delete(self.entry_id)
            neu = zeilen_in(eltern)
            if neu:
                fokussiere(neu[min(stelle, len(neu) - 1)])
        elif taste in (Qt.Key_Down, Qt.Key_Up):
            ziel = _nachbar(self, +1 if taste == Qt.Key_Down else -1)
            if ziel is not None:
                fokussiere(ziel)
        elif taste == Qt.Key_Menu or (taste == Qt.Key_F10 and
                                      event.modifiers() & Qt.ShiftModifier):
            self.context_requested.emit(self.mapToGlobal(self.rect().center()))
        else:
            super().keyPressEvent(event)
            return
        event.accept()


def zeilen_in(eltern: QWidget | None) -> list[HistoryEntryRow]:
    """Die Verlaufszeilen in `eltern`, in Layout-Reihenfolge. Ueber das Layout und
    nicht ueber `findChildren`: Nach einem Neuaufbau haengen die alten Zeilen bis
    `deleteLater` noch als Kinder dran, stehen aber nicht mehr im Layout."""
    lay = eltern.layout() if eltern is not None else None
    if lay is None:
        return []
    alle = (lay.itemAt(i).widget() for i in range(lay.count()))
    return [w for w in alle if isinstance(w, HistoryEntryRow)]


def _zeilen(zeile: HistoryEntryRow) -> list[HistoryEntryRow]:
    return zeilen_in(zeile.parentWidget()) or [zeile]


def _nachbar(zeile: HistoryEntryRow, schritt: int) -> HistoryEntryRow | None:
    alle = _zeilen(zeile)
    try:
        i = alle.index(zeile) + schritt
    except ValueError:
        return None
    return alle[i] if 0 <= i < len(alle) else None


def fokussiere(zeile: HistoryEntryRow) -> None:
    """Fokus auf `zeile` UND sie ins Bild scrollen. Ein direktes `setFocus` laeuft an
    QScrollAreas Mitscrollen vorbei (das greift nur bei Tab) — mit Pfeil runter
    stuende der Fokus sonst auf einer Zeile unterhalb des sichtbaren Bereichs."""
    zeile.setFocus(Qt.TabFocusReason)
    w = zeile.parentWidget()
    while w is not None and not isinstance(w, QScrollArea):
        w = w.parentWidget()
    if w is not None:
        w.ensureWidgetVisible(zeile, 0, 8)


def tabstopp_setzen(zeile: HistoryEntryRow) -> None:
    """Nur `zeile` ist per Tab erreichbar, alle Geschwister nur per Klick/Pfeil."""
    for w in _zeilen(zeile):
        w.setFocusPolicy(Qt.StrongFocus if w is zeile else Qt.ClickFocus)
