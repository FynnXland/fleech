"""Veränderbare Wörter in einem Satz: Auswahl, Taste und Regler.

Ein Wort sieht aus wie Text und ist ein echter Knopf: fett, unterstrichen, mit Winkel.
Es heißt für Bildschirmleser „Bedienart: halten“ und bekommt vom Satz den ganzen Satz
als Beschreibung. Zu breit wird es nie: In einer schmalen Zeile kürzt es mit „…“ und
zeigt den vollen Wert als Tooltip (Mikrofonnamen sind lang).

Auswahl und Regler öffnen ein eigenes Fenster unter dem Wort. Leertaste, Enter oder
Pfeil runter öffnen, Pfeile wählen, Enter übernimmt, Esc schließt.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor, QFontMetrics, QFontMetricsF, QGuiApplication, QPainter, QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSlider,
    QStyle, QStyledItemDelegate, QVBoxLayout,
)

from ...i18n import tr
from ..theme import (
    AUF_MARKER, BORDER_CONTROL, DEAKTIVIERT, FS_KLEIN, FS_TEXT, MARKER, MUTED,
    RADIUS_KLEIN, RADIUS_MITTEL, SCHWEBEND, TEXT,
)
from ..widgets import regler_qss
from .satz import SATZ_PT, satzschrift

HOEHE = 26
_LUFT = 3            # links und rechts vom Text
_WINKEL = 15         # Platz für den Winkel hinter dem Text
_TASTENLUFT = 9


class Wort(QAbstractButton):
    """Grundform: zeichnet den Wert als Wort und meldet dem Satz neue Breiten."""

    winkel = True
    # Als Klassenwert: Eine später gesetzte Schrift nimmt Qt beim Umhängen zurück.
    pt = SATZ_PT

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.name = name
        self.setFont(satzschrift(self.font(), fett=True, pt=self.pt))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)

    # -- Was angezeigt und vorgelesen wird --------------------------------------------

    def satzwert(self) -> str:
        raise NotImplementedError

    def vorgelesener_wert(self) -> str:
        return self.satzwert()

    def hinweis(self) -> str:
        return ""

    def _wert_geaendert(self) -> None:
        self.setAccessibleName(tr("{name}: {wert}", name=self.name,
                                  wert=self.vorgelesener_wert()))
        self.updateGeometry()
        satz = self.parentWidget()
        if hasattr(satz, "wort_geaendert"):
            satz.wort_geaendert()
        self._pruefe_kuerzung()
        self.update()

    # -- Maße und Zeichnen -------------------------------------------------------------

    def _raender(self) -> tuple[int, int]:
        return _LUFT, _LUFT + (_WINKEL if self.winkel else 0)

    def sizeHint(self) -> QSize:
        text = QFontMetricsF(self.font()).horizontalAdvance(self.satzwert())
        return QSize(ceil(text) + 1 + sum(self._raender()), HOEHE)

    def grundlinie(self) -> float:
        fm = QFontMetricsF(self.font())
        return (HOEHE - 2 - fm.height()) / 2 + fm.ascent()

    def _textbreite(self) -> int:
        return self.width() - sum(self._raender())

    def _pruefe_kuerzung(self) -> None:
        self.setToolTip(self.satzwert() if self.width() < self.sizeHint().width() else "")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._pruefe_kuerzung()

    def _hervorgehoben(self) -> bool:
        return self.isEnabled() and (self.underMouse() or self.isDown())

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hell = self._hervorgehoben()
        if hell:
            p.fillRect(self.rect(), QColor(MARKER))
        farbe = QColor(AUF_MARKER if hell else TEXT if self.isEnabled() else DEAKTIVIERT)
        p.fillRect(QRect(0, self.height() - 2, self.width(), 2),
                   farbe if hell else QColor(BORDER_CONTROL))
        self._zeichne_text(p, farbe)
        if self.winkel:
            self._zeichne_winkel(p, farbe)
        p.end()

    def _zeichne_winkel(self, p: QPainter, farbe: QColor) -> None:
        x, y = self.width() - _LUFT - 8.5, self.height() / 2 - 2
        p.setPen(QPen(farbe, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x, y), QPointF(x + 4, y + 4), QPointF(x + 8, y)])

    def _zeichne_text(self, p: QPainter, farbe: QColor) -> None:
        p.setPen(farbe)
        text = QFontMetrics(self.font()).elidedText(self.satzwert(), Qt.ElideRight,
                                                    self._textbreite() + 1)
        p.drawText(QPointF(self._raender()[0], self.grundlinie()), text)

    def keyPressEvent(self, event) -> None:
        # Leertaste kann QAbstractButton von selbst, Enter nicht.
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self.click()
            return
        super().keyPressEvent(event)


# -- Fenster unter dem Wort -------------------------------------------------------------


class _Fenster(QFrame):
    """Schwebendes Fenster unter einem Wort; schließt bei Esc und Klick daneben."""

    geht_zu = Signal()

    def __init__(self, wort: Wort):
        super().__init__(wort, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAccessibleName(wort.name)
        # Eigene Fenster erben keine Schrift.
        self.setFont(satzschrift(wort.font(), pt=FS_TEXT))

    def paintEvent(self, _event) -> None:
        # Selbst gezeichnet: Ein durchsichtiges Fenster malt seinen QSS-Hintergrund nicht.
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(BORDER_CONTROL), 1))
        p.setBrush(QColor(SCHWEBEND))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                          RADIUS_MITTEL, RADIUS_MITTEL)
        p.end()

    def zeige_unter(self, wort: Wort) -> None:
        # Nicht `wort.screen()`: PySide hängt den Bildschirm dann an das Wort. Stirbt eines
        # von zweien, die gefragt haben, ist der Speicher kaputt (Absturz irgendwo später).
        mitte = wort.mapToGlobal(wort.rect().center())
        bild = QGuiApplication.screenAt(mitte) or QGuiApplication.primaryScreen()
        platz = bild.availableGeometry()
        groesse = self.sizeHint().boundedTo(platz.size())
        ort = wort.mapToGlobal(QPoint(0, wort.height() + 2))
        if ort.y() + groesse.height() > platz.bottom():
            ort.setY(max(platz.top(), wort.mapToGlobal(QPoint(0, -2)).y() - groesse.height()))
        ort.setX(max(platz.left(), min(ort.x(), platz.right() - groesse.width())))
        self.setGeometry(QRect(ort, groesse))
        self.show()

    def closeEvent(self, event) -> None:
        self.geht_zu.emit()
        super().closeEvent(event)

    def mousePressEvent(self, event) -> None:
        # Klick auf das Wort selbst schließt nur. Ohne das schickte Windows den Klick
        # nach dem Schließen noch einmal, und das Fenster ginge sofort wieder auf.
        wort = self.parentWidget()
        punkt = wort.mapFromGlobal(event.globalPosition().toPoint())
        self.setAttribute(Qt.WA_NoMouseReplay, wort.rect().contains(punkt))
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self.close()
            return
        super().keyPressEvent(event)


_ERKLAERUNG = Qt.UserRole + 1
_GEWAEHLT = Qt.UserRole + 2


class _Zeilenbild(QStyledItemDelegate):
    """Haken, Wert und darunter kleiner die Erklärung."""

    LINKS, LUFT = 28, 6
    BREITE = 340     # breiter wird keine Zeile, die Erklärung bricht um

    def __init__(self, schrift, parent):
        super().__init__(parent)
        self._schrift = schrift      # `option.font` wäre unter Windows Segoe UI

    def _hoehen(self, index, breite: int) -> tuple[int, int]:
        oben = QFontMetrics(satzschrift(self._schrift, pt=FS_TEXT)).height()
        text = index.data(_ERKLAERUNG)
        if not text:
            return oben, 0
        fm = QFontMetrics(satzschrift(self._schrift, pt=FS_KLEIN))
        return oben, fm.boundingRect(QRect(0, 0, breite, 999), Qt.TextWordWrap, text).height()

    def sizeHint(self, option, index) -> QSize:
        wert = QFontMetrics(satzschrift(self._schrift, pt=FS_TEXT))
        klein = QFontMetrics(satzschrift(self._schrift, pt=FS_KLEIN))
        rand = self.LINKS + 12
        breite = max(wert.horizontalAdvance(index.data()),
                     klein.horizontalAdvance(index.data(_ERKLAERUNG) or "")) + 4
        breite = min(breite, self.BREITE - rand)
        return QSize(breite + rand, sum(self._hoehen(index, breite)) + 2 * self.LUFT)

    def paint(self, p, option, index) -> None:
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        aktiv = bool(option.state & (QStyle.State_Selected | QStyle.State_MouseOver))
        schrift = AUF_MARKER if aktiv else TEXT
        if aktiv:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(MARKER))
            p.drawRoundedRect(QRectF(option.rect), RADIUS_KLEIN, RADIUS_KLEIN)
        feld = option.rect.adjusted(self.LINKS, self.LUFT, -12, -self.LUFT)
        oben, _unten = self._hoehen(index, feld.width())
        if index.data(_GEWAEHLT):
            x, y = option.rect.x() + 9, feld.y() + oben / 2
            p.setPen(QPen(QColor(schrift), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(x, y), QPointF(x + 3.5, y + 3.5), QPointF(x + 10, y - 4)])
        p.setPen(QColor(schrift))
        p.setFont(satzschrift(self._schrift, pt=FS_TEXT))
        zeile = p.fontMetrics().elidedText(index.data(), Qt.ElideRight, feld.width())
        p.drawText(QRect(feld.x(), feld.y(), feld.width(), oben), Qt.AlignVCenter, zeile)
        if index.data(_ERKLAERUNG):
            p.setPen(QColor(schrift if aktiv else MUTED))
            p.setFont(satzschrift(self._schrift, pt=FS_KLEIN))
            p.drawText(feld.adjusted(0, oben, 0, 0), Qt.TextWordWrap, index.data(_ERKLAERUNG))
        p.restore()


class _Liste(QListWidget):
    """Pfeile, Pos1/Ende und Lostippen bringt Qt mit; Enter meldet `itemActivated`."""

    HOECHSTENS = 360

    def __init__(self, optionen, wert, name: str, parent):
        super().__init__(parent)
        self.setAccessibleName(name)
        self.setFrameShape(QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setItemDelegate(_Zeilenbild(parent.font(), self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setStyleSheet("QListWidget { background: transparent; border: none; outline: none; }")
        for w, text, erklaerung in optionen:
            zeile = QListWidgetItem(text, self)
            zeile.setData(Qt.UserRole, w)
            zeile.setData(_ERKLAERUNG, erklaerung)
            zeile.setData(_GEWAEHLT, w == wert)
            zeile.setData(Qt.AccessibleTextRole, f"{text}. {erklaerung}" if erklaerung else text)
            if w == wert:
                self.setCurrentItem(zeile)

    def sizeHint(self) -> QSize:
        hoehe = sum(self.sizeHintForRow(i) for i in range(self.count()))
        rollt = hoehe > self.HOECHSTENS
        return QSize(max(180, self.sizeHintForColumn(0)) + (14 if rollt else 0),
                     min(hoehe, self.HOECHSTENS))


class Auswahl(Wort):
    """Ein Wert aus einer Liste. `optionen`: (wert, text) oder (wert, text, erklärung)."""

    gewaehlt = Signal(object)
    oeffnet = Signal()           # gleich geht die Liste auf: Zeit, sie nachzuziehen

    def __init__(self, name: str, optionen, wert, parent=None, fremd=str):
        """`fremd(wert)`: Text für Gespeichertes, das nicht zur Wahl steht."""
        super().__init__(name, parent)
        self._optionen: list = []
        self._fremd = fremd
        self._wert = wert
        self._liste: _Liste | None = None
        self.clicked.connect(self.oeffne)
        self.setze_optionen(optionen)

    def setze_optionen(self, optionen) -> None:
        self._optionen = [(o[0], o[1], o[2] if len(o) > 2 else "") for o in optionen]
        self._wert_geaendert()

    def wert(self):
        return self._wert

    def setze(self, wert) -> None:
        """Wert von außen setzen — ohne Signal, das hat ja niemand bedient."""
        self._wert = wert
        self._wert_geaendert()

    def satzwert(self) -> str:
        for wert, text, _ in self._optionen:
            if wert == self._wert:
                return text
        # Gespeichertes, das es gerade nicht gibt (abgezogenes Mikrofon), bleibt lesbar.
        return self._fremd(self._wert) if self._wert else tr("bitte wählen")

    def oeffne(self) -> None:
        self.oeffnet.emit()
        fenster = _Fenster(self)
        lay = QVBoxLayout(fenster)
        lay.setContentsMargins(5, 5, 5, 5)
        self._liste = _Liste(self._optionen, self._wert, self.name, fenster)
        self._liste.itemClicked.connect(self._uebernimm)
        self._liste.itemActivated.connect(self._uebernimm)
        lay.addWidget(self._liste)
        fenster.zeige_unter(self)
        self._liste.setFocus(Qt.PopupFocusReason)
        if self._liste.currentItem() is not None:
            self._liste.scrollToItem(self._liste.currentItem())

    def _uebernimm(self, zeile) -> None:
        # Je nach Windows-Einstellung melden Klick UND Aktivierung dieselbe Zeile.
        liste, self._liste = self._liste, None
        if liste is None:
            return
        wert = zeile.data(Qt.UserRole)
        liste.window().close()
        if wert != self._wert:
            self.setze(wert)
            self.gewaehlt.emit(wert)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Down:
            self.click()
            return
        super().keyPressEvent(event)


# -- Regler -----------------------------------------------------------------------------


def prozent(wert: int) -> str:
    return tr("{n} %", n=wert)


class Regler(Wort):
    """Eine Zahl. `als_text` macht aus der ganzen Zahl das Wort im Satz."""

    verstellt = Signal(int)

    def __init__(self, name: str, wert: int, von: int, bis: int, als_text=prozent, parent=None,
                 schritt: int = 1):
        super().__init__(name, parent)
        self._schritt = schritt
        self._zahl, self._von, self._bis = wert, von, bis
        self._als_text = als_text
        self._anzeige: QLabel | None = None
        self._mindest = 0
        self.clicked.connect(self.oeffne)
        self._wert_geaendert()

    def wert(self) -> int:
        return self._zahl

    def setze(self, zahl: int) -> None:
        self._zahl = max(self._von, min(self._bis, zahl))
        self._wert_geaendert()

    def satzwert(self) -> str:
        return self._als_text(self._zahl)

    def sizeHint(self) -> QSize:
        return super().sizeHint().expandedTo(QSize(self._mindest, 0))

    def oeffne(self) -> None:
        # Solange der Regler offen ist, wird das Wort nur breiter, nie schmaler. Sonst
        # bräche der Satz unter dem Ziehen hin und her um.
        self._mindest = self.sizeHint().width()
        fenster = _Fenster(self)
        lay = QHBoxLayout(fenster)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)
        schieber = QSlider(Qt.Horizontal, fenster)
        schieber.setRange(self._von, self._bis)
        schieber.setSingleStep(self._schritt)
        schieber.setPageStep(max(self._schritt, (self._bis - self._von) // 10))
        schieber.setValue(self._zahl)
        schieber.setMinimumWidth(180)
        schieber.setStyleSheet(regler_qss())
        schieber.setAccessibleName(self.name)
        self._anzeige = QLabel(self.satzwert(), fenster)
        self._anzeige.setFont(fenster.font())
        self._anzeige.setMinimumWidth(max(
            QFontMetrics(self._anzeige.font()).horizontalAdvance(self._als_text(z))
            for z in (self._von, self._bis)) + 4)
        self._anzeige.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        schieber.valueChanged.connect(self._gezogen)
        lay.addWidget(schieber, 1)
        lay.addWidget(self._anzeige)
        fenster.destroyed.connect(self._geschlossen)
        fenster.zeige_unter(self)
        schieber.setFocus(Qt.PopupFocusReason)

    def _gezogen(self, zahl: int) -> None:
        self._mindest = max(self._mindest, self.width())
        zahl = round(zahl / self._schritt) * self._schritt
        if zahl == self._zahl:
            return
        self.setze(zahl)
        self._anzeige.setText(self.satzwert())
        self.verstellt.emit(self._zahl)

    def _geschlossen(self) -> None:
        self._anzeige, self._mindest = None, 0
        self._wert_geaendert()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Down:
            self.click()
            return
        super().keyPressEvent(event)


# -- Taste ------------------------------------------------------------------------------


class Taste(Wort):
    """Eine Tastenbelegung, gezeichnet als Taste. Ein Klick nimmt eine neue auf."""

    belegt = Signal(object)      # HotkeySpec | None (None = gelöscht)
    winkel = False

    def __init__(self, name: str, spec, andere=dict, wache=None, parent=None):
        """`andere()` → {Name: HotkeySpec} für die Warnung bei doppelter Belegung,
        `wache` = (vorher, nachher): globale Tasten während der Aufnahme pausieren."""
        super().__init__(name, parent)
        self._spec, self._andere, self._wache = spec, andere, wache
        self.clicked.connect(self.nimm_auf)
        self._wert_geaendert()

    def spec(self):
        return self._spec

    def setze(self, spec) -> None:
        self._spec = spec
        self._wert_geaendert()

    def satzwert(self) -> str:
        return self._spec.display() if self._spec else tr("Taste wählen")

    def vorgelesener_wert(self) -> str:
        return self._spec.display() if self._spec else tr("nicht belegt")

    def hinweis(self) -> str:
        from ..hotkey_recorder import collision_warning

        return collision_warning(self._spec, self._andere()) if self._spec else ""

    def nimm_auf(self) -> None:
        from ..hotkey_recorder import HotkeyRecorderDialog

        vorher, nachher = self._wache or (_nichts, _nichts)
        vorher()
        try:
            dialog = HotkeyRecorderDialog(self.window())
            angenommen = dialog.exec() == HotkeyRecorderDialog.Accepted
            spec = None if dialog.cleared else dialog.result_spec
            dialog.deleteLater()
        finally:
            nachher()
        if angenommen:
            self.setze(spec)
            self.belegt.emit(spec)

    def _raender(self) -> tuple[int, int]:
        return (_TASTENLUFT, _TASTENLUFT) if self._spec else super()._raender()

    def paintEvent(self, event) -> None:
        if not self._spec:
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hell = self._hervorgehoben()
        farbe = QColor(AUF_MARKER if hell else TEXT if self.isEnabled() else DEAKTIVIERT)
        rahmen = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        # Unterkante dicker: so liest es sich als Taste.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BORDER_CONTROL))
        p.drawRoundedRect(rahmen, RADIUS_MITTEL, RADIUS_MITTEL)
        p.setBrush(QColor(MARKER if hell else SCHWEBEND))
        p.drawRoundedRect(rahmen.adjusted(1.5, 1.5, -1.5, -3), RADIUS_KLEIN, RADIUS_KLEIN)
        self._zeichne_text(p, farbe)
        p.end()


def _nichts() -> None:
    """Platzhalter, wenn es keine globalen Tasten zu pausieren gibt."""
