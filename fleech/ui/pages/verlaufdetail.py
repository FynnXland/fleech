"""Der Detailbereich des Verlaufs: ein Diktat vollstaendig, neben der Liste.

Loest den Transkript-Dialog ab (bis 6.6.8): Der verdeckte die Liste und schloss sich
beim Klick daneben, sodass man zwei Diktate nie vergleichen konnte. Hier steht alles zu
einem Diktat an einer Stelle: eingefuegt gegen gesprochen, warum etwas nicht glatt lief,
wohin die Wartezeit ging, die Aufnahme und die Aktionen.

Ist das Fenster zu schmal fuer zwei Spalten, zeigt die Seite denselben Bereich anstelle
der Liste (`zweispalter.py`).

Kennt weder Datenbank noch Pipeline: `zeige()` bekommt, was es anzeigt, alles andere
geht als Signal an die Seite.
"""

from __future__ import annotations

import datetime as _dt
import html

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ... import gruende
from ...i18n import dezimal, tr
from ...profiles import anzeigename
from ...vorbereinigung import entferne_fuellwoerter
from ..theme import (
    ACCENT, ACCENT_DIM, ACCENT_HELL, AMBER, BORDER_HAIRLINE, FONT_MONO, FS_KLEIN, FS_TEXT,
    FS_UNTERTITEL, MUTED, RADIUS_GROSS, TEXT, TEXT_2, TRACK, style_button,
)
from ..umbruch import Umbruch
from ..widgets import ton_icon
from ..zweispalter import DetailSpalte
from .anzeigetext import datum, dauer, formatname, modelle

# Ab dieser Ladezeit war das Diktat merklich langsamer, weil die KI erst geladen
# werden musste. Ein warmes Modell meldet rund 10 ms.
LADEN_AB_MS = 500


def sekunden(ms: float) -> str:
    return dezimal(ms / 1000, 2 if ms < 9995 else 1) + " s"


def zeitanteile(eintrag: dict, aufrufe: list) -> list:
    """[(Beschriftung, ms, Farbe)] — wohin die Wartezeit ging. Ohne Qt pruefbar.

    Vor 6.6.6 gab es nur die Gesamtzeit der KI; dann bleibt es bei zwei Teilen."""
    teile = [(tr("Erkennung"), int(eintrag.get("stt_ms") or 0), ACCENT_HELL)]
    ki = int(eintrag.get("llm_ms") or 0)
    laden, lesen, schreiben = (sum(int(a.get(f) or 0) for a in aufrufe)
                               for f in ("laden_ms", "prompt_ms", "antwort_ms"))
    if ki and lesen + schreiben:
        teile += [(tr("KI lädt"), laden if laden >= LADEN_AB_MS else 0, AMBER),
                  (tr("KI liest"), lesen, ACCENT),
                  (tr("KI schreibt"), schreiben, ACCENT_DIM)]
        # Der Rest: Pruefungen, Netz, ein warmes „Laden" von 10 ms.
        rest = ki - sum(ms for _t, ms, _f in teile[1:])
        teile.append((tr("Übriges"), rest if rest >= 50 else 0, MUTED))
    else:
        teile.append((tr("KI"), ki, ACCENT_DIM))
    return [t for t in teile if t[1] > 0]


def unterschied(roh: str, sauber: str) -> str:
    """„3 Füllwörter entfernt · 2 Wörter geändert" oder leer."""
    from ...history import corrected_word_count

    ohne, fuell = entferne_fuellwoerter(roh or "")
    rest = corrected_word_count(ohne, sauber or "")
    teile = []
    if fuell:
        teile.append(tr("1 Füllwort entfernt") if fuell == 1
                     else tr("{n} Füllwörter entfernt", n=fuell))
    if rest:
        teile.append(tr("1 Wort geändert") if rest == 1 else tr("{n} Wörter geändert", n=rest))
    return " · ".join(teile)


class ZeitBalken(QWidget):
    """Ein Balken aus Abschnitten im Verhaeltnis ihrer Dauer."""

    def __init__(self):
        super().__init__()
        self._teile: list = []
        self.setFixedHeight(6)

    def setze(self, teile: list) -> None:
        self._teile = teile
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        form = QPainterPath()
        form.addRoundedRect(QRectF(self.rect()), 3, 3)
        p.setClipPath(form)
        p.fillRect(self.rect(), QColor(TRACK))
        gesamt, x = sum(ms for _t, ms, _f in self._teile) or 1, 0.0
        for _text, ms, farbe in self._teile:
            w = self.width() * ms / gesamt
            p.fillRect(QRectF(x, 0, w, self.height()), QColor(farbe))
            x += w


def _text(farbe: str = TEXT, groesse: float = FS_TEXT, extra: str = "") -> QLabel:
    lab = QLabel()
    lab.setWordWrap(True)
    # Ein Wort ohne Trennstelle (URL) darf den Bereich nicht breiter machen als er ist.
    lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
    lab.setTextFormat(Qt.PlainText)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lab.setStyleSheet(f"color: {farbe}; font-size: {groesse}pt; {extra}")
    return lab


def _lesbar(text: str) -> str:
    """Mit Zeilenabstand zum Lesen — QLabel kennt den nur im Rich Text. Der Text wird
    dafuer entschaerft: Ein diktiertes „<b>" bleibt ein diktiertes „<b>"."""
    if not text:
        return ""
    sicher = html.escape(text).replace("\n", "<br>")
    return f"<div style='line-height: 135%'>{sicher}</div>"


def _marke(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt; font-weight: 600;"
                      f" letter-spacing: 0.6px;")
    return lab


class VerlaufDetail(DetailSpalte):
    kopieren = Signal(int)
    neu_bereinigen = Signal(int, object)      # Nummer, QPoint fuer das Menue
    loeschen = Signal(int)
    ki_gewuenscht = Signal(int)
    ton_gewuenscht = Signal(int)

    def __init__(self):
        super().__init__()
        self.nummer = 0
        self._dauer = ""
        lay = self.lay
        self._baue_kopf(lay)
        self._baue_texte(lay)
        self._baue_wartezeit(lay)
        self._baue_aktionen(lay)
        lay.addStretch(1)
        self._leer = _text(MUTED)
        self._leer.setText(tr("Wähle links ein Diktat aus."))
        lay.insertWidget(1, self._leer)
        self.setze_einzeln(False)
        self.leere()

    # -- Aufbau -----------------------------------------------------------------------

    def _baue_kopf(self, lay) -> None:
        self._titel = _text(TEXT, FS_UNTERTITEL, "font-weight: 600;")
        self._angaben = _text(MUTED, FS_KLEIN)
        self._grund = _text(AMBER, FS_KLEIN)
        for w in (self._titel, self._angaben, self._grund):
            lay.addWidget(w)

    def _baue_texte(self, lay) -> None:
        self._abschnitte = []
        self._marken = []
        for titel, farbe in ((tr("EINGEFÜGT"), TEXT), (tr("GESPROCHEN"), TEXT_2),
                             (tr("VERWORFEN (ENDE DES ROHTEXTS)"), AMBER)):
            marke, feld = _marke(titel), _text(farbe)
            feld.setTextFormat(Qt.RichText)
            lay.addSpacing(6)
            lay.addWidget(marke)
            lay.addWidget(feld)
            self._marken.append(marke)
            self._abschnitte.append(feld)
        self._eingefuegt, self._gesprochen, self._verworfen = self._abschnitte
        self._unterschied = _text(MUTED, FS_KLEIN)
        lay.insertWidget(lay.indexOf(self._gesprochen) + 1, self._unterschied)

    def _baue_wartezeit(self, lay) -> None:
        self._zeit = QFrame()
        self._zeit.setObjectName("wartezeit")
        self._zeit.setStyleSheet(
            f"QFrame#wartezeit {{ border: 1px solid {BORDER_HAIRLINE};"
            f"  border-radius: {RADIUS_GROSS}px; background: transparent; }}")
        box = QVBoxLayout(self._zeit)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(8)
        kopf = QHBoxLayout()
        name = QLabel(tr("Wartezeit"))
        name.setStyleSheet(f"color: {TEXT_2}; font-size: {FS_TEXT}pt;")
        self._gesamt = QLabel()
        self._gesamt.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_TEXT}pt; font-family: '{FONT_MONO}';")
        kopf.addWidget(name)
        kopf.addStretch(1)
        kopf.addWidget(self._gesamt)
        box.addLayout(kopf)
        self._balken = ZeitBalken()
        box.addWidget(self._balken)
        legende = QWidget()
        self._legende = Umbruch(legende, 12, 2)
        box.addWidget(legende)
        self._modelle = _text(MUTED, FS_KLEIN)
        box.addWidget(self._modelle)
        lay.addSpacing(8)
        lay.addWidget(self._zeit)

    def _baue_aktionen(self, lay) -> None:
        reihe = QWidget()
        knoepfe = Umbruch(reihe)
        self._kopieren = style_button(QPushButton(tr("Kopieren")), "primary")
        self._neu = style_button(QPushButton(tr("Neu bereinigen …")))
        self._ton = style_button(QPushButton())
        self._ki = style_button(QPushButton(tr("KI-Austausch …")))
        self._loeschen = style_button(QPushButton(tr("Löschen")), "danger")
        for knopf, ziel in ((self._kopieren, self._melde_kopieren), (self._neu, self._melde_neu),
                            (self._ton, self._melde_ton), (self._ki, self._melde_ki),
                            (self._loeschen, self._melde_loeschen)):
            knopf.clicked.connect(ziel)
            knoepfe.addWidget(knopf)
        self._reihe = reihe
        self._tasten = _text(MUTED, FS_KLEIN)
        self._tasten.setText(tr("↑ ↓ wählen · Strg+C kopieren · Entf löschen · "
                                "Strg+Z rückgängig"))
        lay.addSpacing(8)
        lay.addWidget(reihe)
        lay.addSpacing(4)
        lay.addWidget(self._tasten)

    # -- Anzeige ----------------------------------------------------------------------

    def setze_einzeln(self, einzeln: bool) -> None:
        super().setze_einzeln(einzeln)
        if hasattr(self, "_tasten"):             # die Basisklasse ruft vor dem Aufbau
            self._tasten.setHidden(einzeln)

    def _alle(self) -> list:
        return [self._titel, self._angaben, self._grund, *self._marken, *self._abschnitte,
                self._unterschied, self._zeit, self._reihe]

    def leere(self) -> None:
        self.nummer = 0
        for w in self._alle():
            w.setHidden(True)
        self._leer.setHidden(False)

    def zeige(self, e: dict, roh: str = "", aufrufe: list | None = None) -> None:
        aufrufe = aufrufe or []
        neu = self.nummer != e["id"]
        self.nummer = int(e["id"])
        self._leer.setHidden(True)

        def setze(feld, text: str, *mit) -> None:
            feld.setText(text)
            for w in (feld, *mit):
                w.setHidden(not text)

        wann = _dt.datetime.fromtimestamp(e["ts"])
        app = str(e.get("app") or "").removesuffix(".exe")
        heute = wann.date() == _dt.date.today()
        setze(self._titel, " · ".join(t for t in (
            "" if heute else datum(wann.date()), wann.strftime("%H:%M"), app) if t))
        sauber = str(e.get("cleaned") or "")
        woerter = int(e.get("words") or len(sauber.split()))
        # Die Vorgabe-Profile heissen wie ihr Format — „E-Mail · E-Mail" sagt nichts.
        formate = dict.fromkeys((formatname(e), anzeigename(e.get("profile", ""))))
        setze(self._angaben, " · ".join(t for t in (
            *formate,
            tr("1 Wort") if woerter == 1 else tr("{n} Wörter", n=woerter),
            str(e.get("title") or "").strip()) if t))
        setze(self._grund, gruende.anzeige(str(e.get("reason") or "").strip()))
        setze(self._eingefuegt, _lesbar(sauber), self._marken[0])
        roh = (roh or "").strip()
        anders = roh and roh != sauber
        setze(self._gesprochen, _lesbar(roh) if anders else "", self._marken[1])
        setze(self._unterschied, unterschied(roh, sauber) if anders else "")
        setze(self._verworfen, _lesbar(str(e.get("dropped") or "").strip()), self._marken[2])
        self._zeige_zeit(e, aufrufe)
        self._ki.setHidden(not aufrufe)
        self._ton.setHidden(not e.get("ton"))
        self._dauer = dauer(e.get("audio_seconds", 0))
        self.zeige_wiedergabe(0)
        self._reihe.setHidden(False)
        if neu:
            self.nach_oben()

    def _zeige_zeit(self, e: dict, aufrufe: list) -> None:
        teile = zeitanteile(e, aufrufe)
        gesamt = int(e.get("stt_ms") or 0) + int(e.get("llm_ms") or 0)
        self._zeit.setHidden(not gesamt)
        self._gesamt.setText(sekunden(gesamt))
        self._balken.setze(teile)
        while self._legende.count():
            w = self._legende.takeAt(0).widget()
            w.setParent(None)
            w.deleteLater()
        for text, ms, farbe in teile:
            lab = QLabel(f"<span style='color:{farbe}'>●</span> {text} {sekunden(ms)}")
            lab.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
            self._legende.addWidget(lab)
        womit = modelle(e)
        self._modelle.setText(womit)
        self._modelle.setHidden(not womit)

    def zeige_wiedergabe(self, nummer: int) -> None:
        laeuft = bool(self.nummer) and nummer == self.nummer
        self._ton.setIcon(ton_icon(ACCENT if laeuft else MUTED, laeuft))
        self._ton.setText(tr("Wiedergabe anhalten") if laeuft
                          else tr("Anhören · {dauer}", dauer=self._dauer))

    # -- Aktionen ---------------------------------------------------------------------

    def _melde_kopieren(self) -> None:
        self.kopieren.emit(self.nummer)

    def _melde_neu(self) -> None:
        self.neu_bereinigen.emit(self.nummer,
                                 self._neu.mapToGlobal(self._neu.rect().bottomLeft()))

    def _melde_ton(self) -> None:
        self.ton_gewuenscht.emit(self.nummer)

    def _melde_ki(self) -> None:
        self.ki_gewuenscht.emit(self.nummer)

    def _melde_loeschen(self) -> None:
        self.loeschen.emit(self.nummer)
