"""Eine Zeile der Verlaufsliste — mit Maus und Tastatur.

Aus `home.py` ausgezogen, als die Zeile Tastaturbedienung bekam (6.6.5): Die Seite
baut und fuellt die Liste, die Zeile weiss, wie man sie bedient.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QWidget

from ...gruende import anzeige as grund_text
from ...i18n import tr
from ..theme import (
    ACCENT, AMBER, AUSWAHL_BG, CARD, FONT_MONO, FS_KLEIN, FS_TEXT, MUTED, RADIUS_MITTEL,
    TEXT, TEXT_2, TRACK,
)
from ..widgets import _ElidedLabel, _x_icon, ton_icon
from .anzeigetext import dauer, formatname, modelle
from .verlaufdetail import LADEN_AB_MS, sekunden

HOEHE = 36
# Nebenspalten in der Reihenfolge, in der sie bei wenig Platz weichen: (Attribut,
# Breite oder 0 = wie der Text, erst ab dieser Zeilenbreite). Zeit, Text, Aufnahme und Wartezeit bleiben immer.
SPALTEN = (("_app", 92, 720), ("_modell", 104, 560), ("_format", 0, 420))


def wartezeit(entry: dict) -> tuple[str, bool]:
    """(„0,92 s", musste die KI erst laden?) — leer bei Diktaten ohne Messwert."""
    ms = int(entry.get("stt_ms") or 0) + int(entry.get("llm_ms") or 0)
    return (sekunden(ms) if ms else ""), int(entry.get("laden_ms") or 0) >= LADEN_AB_MS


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


def _feld(text: str, breite: int, farbe: str, mono: bool = False) -> _ElidedLabel:
    feld = _ElidedLabel()
    feld.setFixedWidth(breite)
    feld.setStyleSheet(f"color: {farbe}; font-size: {FS_KLEIN}pt; background: transparent;"
                       + (f" font-family: '{FONT_MONO}';" if mono else ""))
    feld.setFullText(text)
    return feld


class HistoryEntryRow(QFrame):
    """Eine Zeile: Uhrzeit · Text · Format · Modell · App · Aufnahme · Wartezeit.

    Die gewaehlte Zeile traegt den Akzentstrich und steht im Detailbereich. Bei Hover
    ersetzt das × die Wartezeit.

    Tastatur: Tab fuehrt EINMAL in die Liste — nur die zuletzt fokussierte Zeile ist
    Tab-Stopp, sonst muesste man durch bis zu 200 Zeilen tabben. Pfeil hoch/runter
    waehlt, Enter/Leertaste oeffnet, Strg+C kopiert, Entf loescht (mit Rueckgaengig der
    Seite), die Menue-Taste oder Umschalt+F10 oeffnet das Kontextmenue."""

    clicked = Signal()                      # Maus, Enter, Leertaste
    fokussiert = Signal(int)                # Pfeiltasten: Auswahl wandert mit
    kopieren = Signal(int)
    ton_gewuenscht = Signal(int)            # Diktatnummer
    # Rechtsklick — der Aufrufer haengt daran das Kontextmenue (Nachbearbeitung).
    # Als Signal statt fest verdrahtetem Menue: Die Zeile weiss nichts von Profilen
    # und Pipeline, sie meldet nur, dass jemand rechts geklickt hat.
    context_requested = Signal(object)      # QPoint (global)

    def __init__(self, entry: dict, on_delete):
        super().__init__()
        self.setObjectName("entry")
        self.setCursor(Qt.PointingHandCursor)
        self.entry_id = entry["id"]
        self._on_delete = on_delete
        self.setFocusPolicy(Qt.ClickFocus)      # Tab-Stopp vergibt `tabstopp_setzen`
        self.setFixedHeight(HOEHE)
        self.setze_gewaehlt(False)

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 4, 0)
        row.setSpacing(12)
        zeit = _dt.datetime.fromtimestamp(entry["ts"]).strftime("%H:%M")
        row.addWidget(_feld(zeit, 40, MUTED, mono=True))
        self._textfeld = _ElidedLabel()
        self._textfeld.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_TEXT}pt; background: transparent;")
        self._textfeld.setFullText(" ".join(entry["cleaned"].split()))
        row.addWidget(self._textfeld, 1)
        # Amberner Punkt, wenn etwas nicht glatt lief (V-1). Bis 5.10.4 sah ein Diktat,
        # bei dem der Rohtext einsprang oder Woerter wegfielen, aus wie jedes andere.
        grund = grund_text(str(entry.get("reason", "") or "").strip())
        if grund:
            mark = _feld("●", 12, AMBER)
            mark.setToolTip(grund)
            row.addWidget(mark)
        app = str(entry.get("app") or "").removesuffix(".exe")
        # Das Format nur, wo es eins gibt, und so breit wie sein Wort: Eine feste
        # Spalte bliebe bei den meisten Diktaten leer und naehme dem Text den Platz.
        self._format = QLabel(formatname(entry))
        self._format.setStyleSheet(
            f"color: {TEXT_2}; font-size: {FS_KLEIN}pt; background: transparent;")
        self._modell = _feld(str(entry.get("ki_modell") or ""), 104, MUTED)
        self._modell.setToolTip(modelle(entry))
        self._app = _feld(app, 92, MUTED)
        for feld in (self._format, self._modell, self._app):
            row.addWidget(feld)
        self._ton_btn = None
        if entry.get("ton") is not None:      # None = es gibt keine einzige Aufnahme
            self._dauer = dauer(entry.get("audio_seconds", 0))
            self._ton_btn = _symbolknopf(ton_icon(MUTED, False), "")
            self._ton_btn.clicked.connect(self._melde_ton)
            platz = self._ton_btn.sizePolicy()
            platz.setRetainSizeWhenHidden(True)
            self._ton_btn.setSizePolicy(platz)
            # Erst einsetzen, dann sichtbar schalten: Ohne Elternfenster blitzt der Knopf
            # sonst als eigenes kleines Fenster auf, je Zeile einmal (bis 7.1.2).
            row.addWidget(self._ton_btn)
            self._ton_btn.setHidden(not entry["ton"])
            self.zeige_wiedergabe(0)
        # Rechts teilen sich Wartezeit und × denselben Platz: Das × erscheint bei
        # Hover oder Fokus, ohne dass etwas springt.
        warten, geladen = wartezeit(entry)
        self._warten = _feld(warten, 60, AMBER if geladen else MUTED, mono=True)
        self._warten.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if geladen:
            self._warten.setToolTip(tr("Die KI musste erst geladen werden."))
        self._del_btn = _symbolknopf(_x_icon(MUTED), tr("Eintrag löschen"))
        _id = self.entry_id                       # nur die Zahl fangen, nie `self`
        self._del_btn.clicked.connect(lambda: on_delete(_id))
        rechts = QWidget()
        rechts.setFixedWidth(60)
        platz = QHBoxLayout(rechts)
        platz.setContentsMargins(0, 0, 0, 0)
        platz.setSpacing(0)
        platz.addWidget(self._warten)
        platz.addWidget(self._del_btn, 0, Qt.AlignRight)
        self._zeige_loeschen(False)
        row.addWidget(rechts)
        self.setAccessibleName(", ".join(t for t in (
            zeit, entry["cleaned"][:120], formatname(entry), app, warten, grund) if t))
        self.setAccessibleDescription(
            tr("Pfeiltasten wählen, Strg+C kopiert, Entf löscht den Eintrag."))

    def setze_gewaehlt(self, an: bool) -> None:
        self.gewaehlt = an
        grund = AUSWAHL_BG if an else "transparent"
        self.setStyleSheet(
            f"QFrame#entry {{ background: {grund}; border: none;"
            f"  border-left: 2px solid {ACCENT if an else 'transparent'};"
            f"  border-radius: {RADIUS_MITTEL}px; }}"
            + ("" if an else f"QFrame#entry:hover {{ background: {CARD}; }}"))

    def _zeige_loeschen(self, an: bool) -> None:
        self._del_btn.setHidden(not an)
        self._warten.setHidden(an)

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
        for name, _breite, ab in SPALTEN:
            getattr(self, name).setHidden(self.width() < ab)
        if not self._format.text():
            self._format.hide()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self.context_requested.emit(event.globalPosition().toPoint())
            return
        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._zeige_loeschen(True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._zeige_loeschen(False)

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
        tabstopp_setzen(self)
        # Beim Zurueckwechseln ins Fenster bleibt die Auswahl, wie sie war.
        if event.reason() not in (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason):
            self.fokussiert.emit(self.entry_id)

    def keyPressEvent(self, event) -> None:
        taste = event.key()
        if taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        elif event.matches(QKeySequence.Copy):
            self.kopieren.emit(self.entry_id)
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
