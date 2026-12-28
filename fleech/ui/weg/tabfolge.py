"""Tab in Lesefolge, auch wenn Teile einer Seite erst später entstehen.

Qt reiht neue Widgets ans Ende. Was mitten auf der Seite aufklappt, käme so erst nach
allem anderen an die Reihe.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLayout, QWidget


def teile_von(lay: QLayout) -> list[QWidget | QLayout]:
    """Was in einer Anordnung liegt, der Reihe nach.

    Bewusst ohne `itemAt`: PySide legt dabei um jedes Element ein Python-Objekt, obwohl es Qt
    gehoert. Raeumt Python das Fenster ab, wird es manchmal doppelt freigegeben, und Fleech
    stuerzt ab. `indexOf` und `children` fassen die Elemente nicht an."""
    halter = lay.parentWidget()
    widgets = halter.findChildren(QWidget, options=Qt.FindDirectChildrenOnly) if halter else []
    teile = [(stelle, t) for t in [*widgets, *lay.children()] if (stelle := lay.indexOf(t)) >= 0]
    return [t for _stelle, t in sorted(teile, key=lambda paar: paar[0])]


def lesefolge(teil: QWidget | QLayout) -> list[QWidget]:
    """Alles, was Tab erreicht: der Anordnung nach, ohne Anordnung in Reihenfolge der Kinder."""
    if isinstance(teil, QLayout):
        return [w for t in teile_von(teil) for w in lesefolge(t)]
    eigenes = [teil] if teil.focusPolicy() & Qt.TabFocus else []
    if teil.layout() is not None:
        return eigenes + lesefolge(teil.layout())
    return eigenes + [w for kind in teil.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                      if not kind.isWindow() for w in lesefolge(kind)]


def ordne(wurzel: QWidget) -> None:
    folge = lesefolge(wurzel)
    for davor, danach in zip(folge, folge[1:]):
        if davor.nextInFocusChain() is not danach:
            QWidget.setTabOrder(davor, danach)
