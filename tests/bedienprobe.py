"""Bedient jedes Bedienelement einer Oberfläche und sagt, welche Einstellungen es ändert.

Grundlage für „nichts geht beim Umbau verloren“: Gefragt wird nicht, ob ein Widget da ist,
sondern ob sich das Feld in `usersettings` damit wirklich ändern lässt.
"""

from dataclasses import fields, is_dataclass

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit,
    QRadioButton, QSlider, QWidget,
)

from fleech.hotkey import HotkeySpec
from fleech.ui.hotkey_recorder import HotkeyField
from fleech.ui.weg.eingabe import Eingabe
from fleech.ui.weg.wort import Auswahl, Regler, Taste
from fleech.ui.weg.wortliste import Wortliste

PROBETASTE = HotkeySpec.parse("ctrl+alt+f7")


def flach(settings) -> dict[str, object]:
    """{"recording.mode": "hold", …} — Listen als Tupel, damit ein Vergleich trägt."""
    werte = {}
    for bereich in fields(settings):
        teil = getattr(settings, bereich.name)
        if is_dataclass(teil):
            for f in fields(teil):
                wert = getattr(teil, f.name)
                werte[f"{bereich.name}.{f.name}"] = repr(wert)
    return werte


def _combo(w):
    for i in range(w.count()):
        w.setCurrentIndex(i)
        yield
    if w.isEditable():                       # Modellnamen lassen sich eintippen
        w.setEditText("probe")
        w.lineEdit().editingFinished.emit()
        yield


def _auswahl(w):
    w.oeffnet.emit()
    for wert, *_ in list(w._optionen):
        w.setze(wert)
        w.gewaehlt.emit(wert)
        yield


def _zahl(w):
    for wert in (w.minimum(), w.maximum()):
        w.setValue(wert)
        yield


def _regler(w):
    for wert in (w._von, w._bis):
        w.setze(wert)
        w.verstellt.emit(wert)
        yield


def _haken(w):
    for _ in range(2):
        w.toggle()
        yield


def _wahlknopf(w):
    w.click()
    yield


def _zeile(w):
    for text in ("probe", ""):
        w.setText(text)
        w.editingFinished.emit()
        yield


def _taste(w):
    for spec in (PROBETASTE, None):
        if isinstance(w, Taste):
            w.setze(spec)
            w.belegt.emit(spec)
        else:
            w._spec = spec
            w.changed.emit(spec)
        yield


def _eingabe(w):
    for text in ("probe", ""):
        w.oeffne()
        w._feld.setText(text)
        QTest.keyClick(w._feld, Qt.Key_Return)
        yield


def _liste(w):
    """Wie ein Mensch: eintragen, ändern, entfernen, zurücknehmen."""
    if w.neu is not None:
        for links, rechts in (("probe links", "Probe eins"), ("probe zwei", "Probe zwei")):
            w.neu.fuelle(links, rechts)
            w.neu.merken.click()
            yield
        w._oeffne(0)
        w._formular.rechts.setText("Probe anders")
        w._formular.merken.click()
        yield
    if w._stand:
        w.entferne(0)
        yield
        w.nimm_zurueck()
        yield


ARTEN = ((Wortliste, _liste), (Eingabe, _eingabe), (QComboBox, _combo), (Auswahl, _auswahl), (Regler, _regler), (QSlider, _zahl),
         (QDoubleSpinBox, _zahl), (QCheckBox, _haken), (QRadioButton, _wahlknopf), (Taste, _taste), (HotkeyField, _taste),
         (QLineEdit, _zeile))


def _gehoert_zu_anderem(w) -> bool:
    """Das Textfeld in einem Zahlenfeld oder einer Auswahl zählt nicht für sich."""
    if isinstance(w.parentWidget(), (QDoubleSpinBox, QComboBox)):
        return True
    while w.parentWidget() is not None:                   # die Felder einer Wörterliste
        w = w.parentWidget()
        if isinstance(w, (Wortliste, Eingabe)):
            return True
    return False


def aenderbare_felder(wurzel: QWidget, settings, uebernimm) -> set[str]:
    """`uebernimm()` schreibt offene Textfelder fest (`commit`)."""
    gefunden: set[str] = set()
    stand = flach(settings)

    def vergleiche():
        nonlocal stand
        neu = flach(settings)
        gefunden.update(k for k in neu if neu[k] != stand[k])
        stand = neu

    for w in wurzel.findChildren(QWidget):
        if not shiboken6.isValid(w) or _gehoert_zu_anderem(w):
            continue
        for art, bediene in ARTEN:
            if isinstance(w, art):
                for _ in bediene(w):
                    vergleiche()
                break
        if isinstance(w, QPlainTextEdit) and not w.isReadOnly():
            for text in ("probe", ""):
                w.setPlainText(text)
                uebernimm()
                vergleiche()
    return gefunden
