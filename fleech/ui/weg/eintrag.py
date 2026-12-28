"""Ein Diktat in der Liste: zugeklappt zwei Zeilen, offen der ganze Text mit Knöpfen.

Zugeklappt zeichnet sich der Eintrag selbst und besteht aus einem einzigen Widget. Von
ihnen gibt es Hunderte, und so bleibt das Nachladen beim Rollen schnell. Erst beim
Öffnen entstehen Text, Knöpfe und Einzelheiten, beim Schließen verschwinden sie wieder.

Der Eintrag kennt weder Verlauf noch Einstellungen. Er meldet, was gedrückt wurde
(`getan`), und die Station handelt.
"""

from __future__ import annotations

import datetime as _dt
from functools import lru_cache
from math import ceil
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor, QContextMenuEvent, QFont, QFontMetrics, QFontMetricsF, QKeySequence, QPainter,
    QPen, QTextLayout,
)
from PySide6.QtWidgets import QLabel, QWidget

from ...gruende import anzeige as grund_text
from ...i18n import tr
from ...profiles import anzeigename
from ..pages.anzeigetext import formatname
from ..theme import (
    AUF_WARNUNG, BG, CARD, FS_TEXT, FS_TITEL, FS_WORT, FS_WORT_GROSS, MUTED, RADIUS_KLEIN,
    ROW_HOVER, TEXT, WARNUNG_FLAECHE,
)
from ..umbruch import Umbruch
from .besser import Besser
from .diktatbild import app_name
from .einzelheiten import Einzelheiten
from .knopf import Knopf
from .satz import satzschrift
from .worttext import Worttext

TEXTBREITE = 720         # breiter wird kein Text: Lange Zeilen liest niemand gern
SCHMAL_UNTER = 960
HINWEIS_AB = 1080        # ab dieser Breite steht „Wort falsch? Anklicken.“ da
FLACH_UNTER = 640        # Fensterhöhe
ZEILE = 24
# Ab so vielen Zeichen steht auch das offene Diktat in der Schrift der Liste: Ein langes
# füllte sonst das Fenster und schöbe alle anderen hinaus.
LANG_AB = 220


class Masse(NamedTuple):
    rand: int            # links und rechts
    zeit: int            # Spalte der Uhrzeit
    luecke: int
    wohin: int           # Spalte „Format, App“
    schmal: bool
    flach: bool
    breite: int


def masse(breite: int, flach: bool = False) -> Masse:
    if breite < SCHMAL_UNTER:
        return Masse(16, 44, 12, 108, True, flach, breite)
    return Masse(24, 64, 16, 176, False, flach, breite)


@lru_cache(maxsize=32)
def _schrift(familie: str, pt: float, fett: bool = False) -> tuple[QFont, QFontMetricsF]:
    """Je Größe einmal statt je Eintrag."""
    f = satzschrift(QFont(familie), fett=fett, pt=pt)
    return f, QFontMetricsF(f)


def wohin(eintrag: dict) -> tuple[str, str]:
    """(Format, App). Alte Diktate kennen ihr Format nicht."""
    return (anzeigename(eintrag.get("profile") or "") or formatname(eintrag),
            app_name(str(eintrag.get("app") or "")))


# -- Warnfläche -------------------------------------------------------------------------


def _male_warnung(p: QPainter, feld: QRectF, text: str, schrift: QFont, umbruch: bool) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(WARNUNG_FLAECHE))
    p.drawRoundedRect(feld, RADIUS_KLEIN, RADIUS_KLEIN)
    x, y = feld.x() + 6, feld.y() + 3.5
    p.setPen(QPen(QColor(AUF_WARNUNG), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon([QPointF(x + 6.5, y), QPointF(x + 13, y + 12), QPointF(x, y + 12)])
    p.drawLine(QPointF(x + 6.5, y + 4.5), QPointF(x + 6.5, y + 7.5))
    p.drawPoint(QPointF(x + 6.5, y + 9.8))
    p.setFont(schrift)
    innen = feld.adjusted(26, 1, -6, -1)
    if umbruch:
        p.drawText(innen, Qt.TextWordWrap, text)
    else:
        text = QFontMetricsF(schrift).elidedText(text, Qt.ElideRight, innen.width())
        p.drawText(innen, Qt.AlignVCenter, text)


class Warnung(QWidget):
    """Dunkle Schrift auf Bernstein, so breit wie ihr Satz."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setFont(_schrift(self.font().family(), FS_TEXT)[0])
        self.setze(text)

    def setze(self, text: str) -> None:
        self.text = text
        self.setAccessibleName(tr("Hinweis: {grund}", grund=text))
        self.update()

    def _feld(self, breite: int) -> QRect:
        return QFontMetrics(self.font()).boundingRect(
            QRect(0, 0, max(40, breite - 32), 9999), Qt.TextWordWrap, self.text)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        return self._feld(breite).height() + 4

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        b = min(self.width(), self._feld(self.width()).width() + 34)
        _male_warnung(p, QRectF(0, 0, b, self.height()), self.text, self.font(), umbruch=True)
        p.end()


# -- Eintrag ----------------------------------------------------------------------------


class Eintrag(QWidget):
    getan = Signal(str, int)                  # Tat, Nummer des Diktats
    oeffnen = Signal(int)
    schritt = Signal(int)                     # Pfeiltasten: +1 = älter, -1 = neuer
    menue = Signal(int, object)               # Nummer, QPoint (global)
    kopiere_text = Signal(str)                # markierter Teil
    wort_gewaehlt = Signal(int, int, str)     # Nummer des Diktats, Nummer des Worts, Wort
    verbessert = Signal(int, int, str, str, bool)   # … falsch, richtig, als Regel merken?
    hoehe_geaendert = Signal()

    def __init__(self, eintrag: dict, parent=None):
        super().__init__(parent)
        self.eintrag: dict = {}
        self.offen = False
        self._masse = masse(1120)
        self._zeilen: tuple[int, list[str]] = (-1, [])      # (Breite, zugeklappte Zeilen)
        self._schnell: Knopf | None = None
        self._marken: frozenset[int] = frozenset()
        self._teile: list[QWidget] = []                     # nur offen, von oben nach unten
        self.text: Worttext | None = None
        self.besser: Besser | None = None
        self.einzelheiten: Einzelheiten | None = None
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setze_eintrag(eintrag)

    @property
    def nummer(self) -> int:
        return self.eintrag["id"]

    # -- Inhalt ------------------------------------------------------------------------

    def setze_eintrag(self, eintrag: dict) -> None:
        if eintrag == self.eintrag:
            return
        self.eintrag = eintrag
        self._zeit = _dt.datetime.fromtimestamp(eintrag["ts"]).strftime("%H:%M")
        self._grund = grund_text(str(eintrag.get("reason") or "").strip())
        self._format, self._app = wohin(eintrag)
        self._zeilen = (-1, [])
        self.setAccessibleName(", ".join(t for t in (
            self._zeit, eintrag["cleaned"][:120], self._format, self._app, self._grund) if t))
        if self.offen:
            self.schliesse_besser()
            self.text.setze(eintrag["cleaned"], self._marken)
            self.text.setze_schrift(*self._textgroesse())
            self._zeige_ton(0)
        self.update()

    def setze_marken(self, marken) -> None:
        """Wörter, die Fleech oder der Nutzer geändert hat."""
        self._marken = frozenset(marken)
        if self.text is not None:
            self.text.setze(self.eintrag["cleaned"], self._marken)

    def setze_offen(self, offen: bool) -> None:
        if offen == self.offen:
            return
        self.offen = offen
        self.setFocusPolicy(Qt.StrongFocus if offen else Qt.ClickFocus)
        self.setCursor(Qt.ArrowCursor if offen else Qt.PointingHandCursor)
        self.setAccessibleDescription(
            tr("Offen. Enter führt in den Text, Pfeiltasten zum nächsten Diktat, "
               "Strg+C kopiert, Entf löscht.") if offen else "")
        if self._schnell is not None:
            self._schnell.hide()
        if offen:
            self._baue()
        else:
            self._baue_ab()
        self.update()

    def _baue(self) -> None:
        m = self._masse
        self.text = Worttext(tr("Eingefügter Text"), self._textgroesse()[0],
                             self._textgroesse()[1], parent=self)
        self.text.setze(self.eintrag["cleaned"], self._marken)
        self.text.wort_gewaehlt.connect(self._wort_gewaehlt)
        self.text.kopieren.connect(self._kopiere_auswahl)
        self.text.verlassen.connect(self._fokus_hierher)
        self._teile = [self.text]
        if self._grund:
            self._teile.append(Warnung(self._grund, self))
        self.taten = QWidget(self)
        reihe = Umbruch(self.taten, abstand_x=8, abstand_y=4)
        self.knoepfe: dict[str, Knopf] = {}
        for text, tat, art, taste in (
                (tr("Kopieren"), "kopieren", "haupt", tr("Strg+C")),
                (tr("Neu formen als …"), "neu", "leise", ""),
                (tr("Rohtext kopieren"), "roh", "leise", ""),
                (tr("Anhören"), "ton", "leise", ""),
                (tr("Löschen"), "loeschen", "gefahr", ""),
                (tr("Mehr"), "mehr", "leise", "")):
            k = self.knoepfe[tat] = Knopf(text, tat, art, taste)
            k.getan.connect(self._melde)
            reihe.addWidget(k)
        self.knoepfe["ton"].setze_zeichen("spiel")
        self._hinweis = QLabel(tr("Wort falsch? Anklicken."))
        self._hinweis.setFixedHeight(self.knoepfe["ton"].sizeHint().height())
        self._hinweis.setStyleSheet(
            f"color: {MUTED}; font-size: {FS_TEXT}pt; background: transparent;"
            f" padding-left: 8px;")
        reihe.addWidget(self._hinweis)
        self._teile.append(self.taten)
        self._zeige_ton(0)
        self._passe_an(m)
        for w in self._teile:
            w.show()

    def _baue_ab(self) -> None:
        for w in self._teile:
            w.hide()             # sofort weg, `deleteLater` greift erst später
            w.deleteLater()
        self._teile, self.knoepfe = [], {}
        self.text = self.besser = self.einzelheiten = None

    def _textgroesse(self) -> tuple[float, int]:
        if len(self.eintrag["cleaned"]) > LANG_AB:
            return FS_WORT, ZEILE
        return (FS_TITEL, 28) if self._masse.schmal else (FS_WORT_GROSS, 32)

    # -- Zustände des offenen Eintrags --------------------------------------------------

    def _zeige_ton(self, nummer: int) -> None:
        k = self.knoepfe["ton"]
        k.setHidden(not self.eintrag.get("ton"))
        laeuft = nummer == self.nummer
        k.setText(tr("Anhalten") if laeuft else tr("Anhören"))
        k.setze_zeichen("halt" if laeuft else "spiel")

    def zeige_wiedergabe(self, nummer: int) -> None:
        """`nummer` = welches Diktat gerade abgespielt wird (0 = keines)."""
        if self.offen:
            self._zeige_ton(nummer)

    def quittiere(self, tat: str, text: str) -> None:
        """Rückmeldung an dem Knopf, der gedrückt wurde."""
        if self.offen and tat in self.knoepfe:
            self.knoepfe[tat].quittiere(text)
        elif self._schnell is not None:
            self._schnell.quittiere(text)

    def zeige_besser(self, wort: int, falsch: str, merkbar: bool, haeufig: int) -> None:
        self.schliesse_besser(melden=False)
        self.text.setze_gewaehlt(wort)
        self._wort = wort
        self.besser = Besser(falsch, merkbar, haeufig, self)
        self.besser.fertig.connect(self._besser_fertig)
        self.besser.abgebrochen.connect(self._besser_abgebrochen)
        self._teile.insert(1, self.besser)
        self.besser.show()
        self.hoehe_geaendert.emit()
        self.besser.feld.setFocus(Qt.OtherFocusReason)
        self.besser.feld.selectAll()

    def schliesse_besser(self, melden: bool = True) -> None:
        if self.besser is None:
            return
        alt, self.besser = self.besser, None
        self._teile.remove(alt)
        alt.hide()
        alt.deleteLater()
        self.text.setze_gewaehlt(-1)
        if melden:
            self.hoehe_geaendert.emit()

    def _besser_fertig(self, richtig: str, merken: bool) -> None:
        self.verbessert.emit(self.nummer, self._wort, self.besser.falsch, richtig, merken)

    def _besser_abgebrochen(self) -> None:
        self.schliesse_besser()
        self.text.setFocus(Qt.OtherFocusReason)

    def zeige_einzelheiten(self, roh: str, aufrufe: list) -> None:
        self.schliesse_einzelheiten()
        e = self.einzelheiten = Einzelheiten(self.eintrag, roh, aufrufe, self)
        e.getan.connect(self._melde)
        e.kopieren.connect(self._kopiere_auswahl)
        e.verlassen.connect(self._fokus_hierher)
        self._teile.append(e)
        e.show()
        self.knoepfe["mehr"].setText(tr("Weniger"))
        self.hoehe_geaendert.emit()

    def schliesse_einzelheiten(self) -> None:
        if self.einzelheiten is None:
            return
        alt, self.einzelheiten = self.einzelheiten, None
        self._teile.remove(alt)
        alt.hide()
        alt.deleteLater()
        self.knoepfe["mehr"].setText(tr("Mehr"))
        self.hoehe_geaendert.emit()

    # -- Melden ------------------------------------------------------------------------

    def _melde(self, tat: str) -> None:
        self.getan.emit(tat, self.nummer)

    def _wort_gewaehlt(self, wort: int, text: str) -> None:
        self.wort_gewaehlt.emit(self.nummer, wort, text)

    def _kopiere_auswahl(self, text: str) -> None:
        if text:
            self.kopiere_text.emit(text)
        else:
            self._melde("kopieren")

    def _fokus_hierher(self) -> None:
        self.setFocus(Qt.TabFocusReason)

    # -- Maße --------------------------------------------------------------------------

    def _passe_an(self, m: Masse) -> None:
        """Offene Teile an Breite und Höhe des Fensters anpassen."""
        self.text.setze_schrift(*self._textgroesse())
        for k in self.knoepfe.values():
            k.setze_flach(m.flach)
        self.knoepfe["kopieren"].taste = "" if m.schmal else tr("Strg+C")
        self.knoepfe["kopieren"].setToolTip(tr("Strg+C") if m.schmal else "")
        self._hinweis.setFixedHeight(self.knoepfe["mehr"].sizeHint().height())
        self._hinweis.setHidden(m.breite < HINWEIS_AB or bool(self._grund))

    def _spalte(self) -> tuple[int, int]:
        """(x, Breite) der Textspalte."""
        m = self._masse
        x = m.rand + m.zeit + m.luecke
        rechts = m.rand + (0 if self.offen and m.schmal else m.wohin + m.luecke)
        return x, max(80, m.breite - x - rechts)

    def _polster(self) -> int:
        m = self._masse
        return (8 if m.flach else 16) if self.offen else (7 if m.flach else 10)

    def ordne(self, m: Masse) -> int:
        """Auf diese Maße einrichten; gibt die nötige Höhe zurück."""
        if m != self._masse:
            self._masse = m
            if self.offen:
                self._passe_an(m)
            self.update()
        x, b = self._spalte()
        y = self._polster()
        if not self.offen:
            y += len(self._umbrochen(min(b, TEXTBREITE))) * ZEILE
            return y + (24 if self._grund else 0) + self._polster()
        if m.schmal:
            y += 20
        for w in self._teile:
            # Die Knöpfe stehen tiefer als „Format, App“ und dürfen bis zum Rand.
            breite = m.breite - x - m.rand if w is self.taten else \
                min(b, TEXTBREITE, w.maximumWidth())
            if w is not self.text:
                y += 10 if m.flach else 16 if w is self.taten else 12
            h = w.heightForWidth(breite)
            w.setGeometry(x, y, breite, h if h > 0 else w.sizeHint().height())
            y += w.height()
        return y + self._polster() + (2 if m.flach else 0)

    def sizeHint(self) -> QSize:
        return QSize(self._masse.breite, self.ordne(self._masse))

    def _umbrochen(self, breite: int) -> list[str]:
        """Höchstens zwei Zeilen, die zweite mit „…“, wenn mehr folgt."""
        if self._zeilen[0] == breite:
            return self._zeilen[1]
        # Mehr als 400 Zeichen passen nie in zwei Zeilen.
        text = " ".join(self.eintrag["cleaned"][:400].split()) or "–"
        schrift, fm = _schrift(self.font().family(), FS_WORT)
        if fm.horizontalAdvance(text) <= breite:
            zeilen = [text]
        else:
            satz = QTextLayout(text, schrift)
            satz.beginLayout()
            erste = satz.createLine()
            erste.setLineWidth(breite)
            satz.endLayout()
            n = erste.textLength()
            zeilen = [text[:n].rstrip(),
                      fm.elidedText(text[n:].strip(), Qt.ElideRight, breite)]
        self._zeilen = (breite, zeilen)
        return zeilen

    # -- Zeichnen ----------------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self._masse
        ueber = not self.offen and self.underMouse()
        p.fillRect(self.rect(), QColor(CARD if self.offen else ROW_HOVER if ueber else BG))
        klein, fm = _schrift(self.font().family(), FS_TEXT)
        x, b = self._spalte()
        zeile = (20 if m.schmal else 32) if self.offen else ZEILE
        oben = self._polster()
        linie = oben + (zeile - fm.height()) / 2 + fm.ascent()
        p.setFont(klein)
        p.setPen(QColor(MUTED))
        p.drawText(QPointF(m.rand, linie), self._zeit)
        beides = ", ".join(t for t in (self._format, self._app) if t)
        if self.offen and m.schmal:
            p.drawText(QPointF(x, linie), fm.elidedText(beides, Qt.ElideRight, b))
        elif not (self._schnell is not None and not self._schnell.isHidden()):
            text = (self._format or self._app) if m.schmal else beides
            text = fm.elidedText(text, Qt.ElideRight, m.wohin)
            p.drawText(QPointF(m.breite - m.rand - fm.horizontalAdvance(text), linie), text)
        if not self.offen:
            self._male_zugeklappt(p, x, min(b, TEXTBREITE), oben, klein, fm)
        p.end()

    def _male_zugeklappt(self, p: QPainter, x: int, b: int, y: int, klein: QFont,
                         fmklein: QFontMetricsF) -> None:
        schrift, fm = _schrift(self.font().family(), FS_WORT)
        p.setFont(schrift)
        p.setPen(QColor(TEXT))
        for zeile in self._umbrochen(b):
            p.drawText(QPointF(x, y + (ZEILE - fm.height()) / 2 + fm.ascent()), zeile)
            y += ZEILE
        if self._grund:
            breite = min(b, ceil(fmklein.horizontalAdvance(self._grund)) + 34)
            _male_warnung(p, QRectF(x, y + 3, breite, 20), self._grund, klein, umbruch=False)

    # -- Maus --------------------------------------------------------------------------

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if self.offen:
            return
        if self._schnell is None:
            self._schnell = Knopf(tr("Kopieren"), "kopieren", "rahmen", parent=self)
            self._schnell.setze_flach(True)
            self._schnell.setFocusPolicy(Qt.NoFocus)
            self._schnell.getan.connect(self._melde)
        g = self._schnell.sizeHint()
        self._schnell.setGeometry(self._masse.breite - self._masse.rand - g.width(),
                                  self._polster() - 3, g.width(), g.height())
        self._schnell.show()
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if self._schnell is not None:
            self._schnell.hide()
        self.update()

    def mousePressEvent(self, event) -> None:
        event.accept()           # sonst käme das Loslassen nie an

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.offen \
                and self.rect().contains(event.position().toPoint()):
            self.oeffnen.emit(self.nummer)

    def contextMenuEvent(self, event) -> None:
        # Die Menü-Taste kommt schon als Tastendruck an, unter Windows zusätzlich hier.
        if event.reason() != QContextMenuEvent.Reason.Keyboard:
            self.menue.emit(self.nummer, event.globalPos())
        event.accept()

    # -- Tastatur ----------------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        taste = event.key()
        if event.matches(QKeySequence.Copy):
            self._melde("kopieren")
        elif taste == Qt.Key_Delete:
            self._melde("loeschen")
        elif taste == Qt.Key_Menu or (taste == Qt.Key_F10
                                      and event.modifiers() & Qt.ShiftModifier):
            self.menue.emit(self.nummer, self.mapToGlobal(self.rect().center()))
        elif taste in (Qt.Key_Down, Qt.Key_Up):
            self.schritt.emit(1 if taste == Qt.Key_Down else -1)
        elif taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if self.offen:
                self.text.setFocus(Qt.TabFocusReason)
            else:
                self.oeffnen.emit(self.nummer)
        else:
            super().keyPressEvent(event)
            return
        event.accept()
