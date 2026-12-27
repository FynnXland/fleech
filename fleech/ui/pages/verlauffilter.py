"""Die Filterleiste ueber dem Verlauf: suchen, Anwendung waehlen, Zeitraum, ausgeben.

Eigenes Modul und nicht in `home.py`: Die Startseite ist der Verlauf plus die
Kurz-Stats — die Leiste ist ein eigenes Thema mit eigenem Zustand (Suchtext,
Anwendung, Zeitraum) und einem einzigen Signal nach aussen. `home.py` fragt nur
ab, was eingestellt ist, und holt sich die passenden Eintraege.

Warum es sie gibt (V-12/H-4): Der Verlauf zeigte 40 Eintraege. Bei knapp 30
Diktaten am Tag ist damit alles aelter als anderthalb Tage unerreichbar — obwohl
in der Datenbank ein persoenliches Archiv liegt.
"""

from __future__ import annotations

import time as _time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ...i18n import N_, tr
from ..theme import (
    ACCENT_HELL, AKZENT_FLAECHE, BORDER_HAIRLINE, FS_TEXT, RADIUS_MITTEL, TEXT, TEXT_2,
    page_title_qss, style_button,
)
from ..widgets import _suchfeld, combo_qss

# Zeitraum-Knoepfe nach dem Muster der Insights (`INSIGHT_RANGES`): vier Stueck,
# in derselben Reihenfolge und mit denselben Beschriftungen — wer sie dort gelernt
# hat, muss sie hier nicht neu lernen. Bewusst eine eigene Liste statt eines
# Imports quer ueber die Seiten: Die Insights duerfen ihre Zeitraeume aendern,
# ohne dass sich der Verlauf mitaendert.
VERLAUF_RANGES = (("day", N_("Heute")), ("week", N_("7 Tage")),
                  ("month", N_("30 Tage")), ("all", N_("Alle")))

_RANGE_DAYS = {"day": 1, "week": 7, "month": 30, "all": None}

# Beschriftung des ersten Combo-Eintrags = kein App-Filter.
ALLE_APPS = N_("Alle Anwendungen")


class VerlaufFilter(QWidget):
    """Suchfeld · Anwendung · Zeitraum · „Treffer speichern"."""

    geaendert = Signal()
    export_gewuenscht = Signal()

    def __init__(self, titel: str = ""):
        super().__init__()
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(10)

        # Zwei Zeilen statt einer: In einer brauchten Suche, Auswahl, vier Zeitraeume
        # und Ausgabe 700 px, darunter lagen sie uebereinander.
        kopf = QHBoxLayout()
        kopf.setSpacing(12)
        self.titel = QLabel(titel)
        self.titel.setStyleSheet(page_title_qss())
        kopf.addWidget(self.titel)
        kopf.addStretch(1)
        self._range = "all"
        self._range_buttons: dict[str, QPushButton] = {}
        gruppe = QFrame()
        gruppe.setObjectName("zeitraum")
        gruppe.setStyleSheet(f"QFrame#zeitraum {{ border: 1px solid {BORDER_HAIRLINE};"
                             f"  border-radius: {RADIUS_MITTEL}px; }}")
        gruppe.setAccessibleName(tr("Zeitraum"))
        knoepfe = QHBoxLayout(gruppe)
        knoepfe.setContentsMargins(1, 1, 1, 1)
        knoepfe.setSpacing(0)
        for key, label in VERLAUF_RANGES:
            btn = QPushButton(tr(label))
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            # Schluessel am Button, KEIN Lambda mit self: Ein Lambda, das `self`
            # faengt und in einem Kind-Widget haengt, baut einen Referenzzyklus
            # (in diesem Projekt schon Ursache sporadischer Abstuerze).
            btn.setProperty("range_key", key)
            btn.clicked.connect(self._on_range_clicked)
            self._range_buttons[key] = btn
            knoepfe.addWidget(btn)
        self._apply_range_styles()
        kopf.addWidget(gruppe)
        aussen.addLayout(kopf)

        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        self.suche = _suchfeld(tr("Verlauf durchsuchen …"))
        self.suche.setAccessibleName(tr("Verlauf durchsuchen …"))
        self.suche.setToolTip(tr(
            "Sucht im gesprochenen UND im eingefügten Text — auch nach Wörtern, "
            "die die Bereinigung entfernt hat."
        ))
        self.suche.setMinimumWidth(120)
        # Erst nach einer kurzen Tipp-Pause: Die Abfrage dauert Millisekunden, das
        # Aufbauen von 200 Zeilen aber eine halbe Sekunde (5000 Diktate, gemessen).
        self._pause = QTimer(self)
        self._pause.setSingleShot(True)
        self._pause.setInterval(180)
        self._pause.timeout.connect(self._melde)
        self.suche.textChanged.connect(self._getippt)
        zeile.addWidget(self.suche, 1)
        self.apps = QComboBox()
        self.apps.setAccessibleName(tr("Anwendung"))
        self.apps.setStyleSheet(combo_qss())
        self.apps.addItem(tr(ALLE_APPS), "")
        self.apps.setFixedWidth(160)
        self.apps.currentIndexChanged.connect(self._melde)
        zeile.addWidget(self.apps)
        self.export_btn = style_button(QPushButton(tr("Treffer speichern …")), "ghost")
        self.export_btn.setToolTip(tr(
            "Schreibt die angezeigten Einträge als Markdown-Datei — Datum, "
            "Anwendung und Text. Achtung: Der volle Wortlaut steht darin "
            "unverschlüsselt und liegt danach dort, wohin du ihn speicherst."
        ))
        self.export_btn.clicked.connect(self.export_gewuenscht)
        zeile.addWidget(self.export_btn)
        aussen.addLayout(zeile)

    # -- Zustand ---------------------------------------------------------------------

    def aktiv(self) -> bool:
        """Wird gerade gefiltert? Nur dann ersetzt die Trefferliste die letzten 40."""
        return bool(self.suchtext() or self.app() or self._range != "all")

    def suchtext(self) -> str:
        return self.suche.text().strip()

    def app(self) -> str:
        return str(self.apps.currentData() or "")

    def von(self) -> float | None:
        tage = _RANGE_DAYS.get(self._range)
        return None if not tage else _time.time() - tage * 86400

    def setze_apps(self, namen: list[str]) -> None:
        """Auswahlliste aus den zuletzt gesehenen Anwendungen fuellen — die Auswahl
        bleibt erhalten, auch wenn die Liste neu aufgebaut wird."""
        gewaehlt = self.app()
        vorhanden = [self.apps.itemData(i) for i in range(self.apps.count())]
        if vorhanden == [""] + namen:
            return
        self.apps.blockSignals(True)
        self.apps.clear()
        self.apps.addItem(tr(ALLE_APPS), "")
        for name in namen:
            self.apps.addItem(name, name)
        index = self.apps.findData(gewaehlt)
        self.apps.setCurrentIndex(index if index >= 0 else 0)
        self.apps.blockSignals(False)

    # -- Ereignisse ------------------------------------------------------------------

    def _getippt(self, _text: str) -> None:
        # Nur solange jemand hinsieht: Ein Zeitgeber, der nach dem Abbau der Seite noch
        # feuert, liefe in halb geloeschte Widgets (Absturz in der Testsuite, 7.0).
        if self.isVisible():
            self._pause.start()
        else:
            self._melde()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._pause.isActive():
            self._pause.stop()
            self._melde()

    def _melde(self, *_args) -> None:
        self.geaendert.emit()

    def _on_range_clicked(self) -> None:
        sender = self.sender()
        key = sender.property("range_key") if sender is not None else None
        if key not in _RANGE_DAYS:
            return
        self._range = key
        self._apply_range_styles()
        self.geaendert.emit()

    def _apply_range_styles(self) -> None:
        for key, btn in self._range_buttons.items():
            aktiv = key == self._range
            btn.setChecked(aktiv)
            btn.setStyleSheet(
                f"QPushButton {{ background: {AKZENT_FLAECHE if aktiv else 'transparent'};"
                f"  color: {ACCENT_HELL if aktiv else TEXT_2}; border: none;"
                f"  border-radius: {RADIUS_MITTEL - 1}px; padding: 0 11px; font-size: {FS_TEXT}pt; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}"
            )
