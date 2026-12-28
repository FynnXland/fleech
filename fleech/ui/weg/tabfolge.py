"""Tab in Lesefolge, auch wenn Teile einer Seite erst später entstehen.

Qt reiht neue Widgets ans Ende. Was mitten auf der Seite aufklappt, käme so erst nach
allem anderen an die Reihe.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLayout, QWidget


def lesefolge(teil: QWidget | QLayout) -> list[QWidget]:
    """Alles, was Tab erreicht: der Anordnung nach, ohne Anordnung in Reihenfolge der Kinder."""
    if isinstance(teil, QLayout):
        teile = [t for i in range(teil.count())
                 if (t := teil.itemAt(i).widget() or teil.itemAt(i).layout()) is not None]
        return [w for t in teile for w in lesefolge(t)]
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
