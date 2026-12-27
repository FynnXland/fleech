"""Der Fuss des Einstellungs-Panels: EIN Speichermodell und eine ehrliche Meldung.

Bis 6.6.2 stand dort „Änderungen werden sofort übernommen" neben einem gefuellten
Knopf „Speichern", der danach immer „Gespeichert ✓" zeigte — auch wenn das
Schreiben gescheitert war (`UserSettings.save()` loggte den Fehler nur). Zwei
Aussagen, die sich widersprachen, und eine dritte, die nicht stimmen musste.

Jetzt gilt: Jede Aenderung wird sofort gespeichert, Textfelder spaetestens beim
Verlassen der Einstellungen. Der Fuss sagt das in einer ruhigen Zeile und meldet
sich nur, wenn ein Speichervorgang wirklich scheitert — mit Grund, mit dem, was
das fuer die Aenderung heisst, und mit „Erneut versuchen". Kein Aufblitzen von
„Gespeichert" nach jeder Aenderung: Eine Meldung, die immer kommt, liest niemand,
und genau dann fiele die eine, die zaehlt, nicht mehr auf.
"""

from __future__ import annotations

import errno

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ...i18n import tr
from ..theme import DANGER_TEXT, FS_KLEIN, FS_TEXT, MUTED, style_button


def speichere_und_melde(settings, fuss: "Fusszeile") -> bool:
    """`settings.save()` und das Ergebnis an `fuss` — fuer Seiten, die selbst
    speichern. Tests ersetzen `save` gern durch etwas, das None liefert; das gilt
    als gelungen, nur ein ausdrueckliches False ist ein Fehlschlag."""
    from ...usersettings import letzter_speicherfehler

    gescheitert = settings.save() is False
    fuss.melde(not gescheitert, letzter_speicherfehler() if gescheitert else None)
    return not gescheitert


def fehlergrund(fehler: Exception | None) -> str:
    """Ein Satz, warum die Einstellungen nicht geschrieben wurden."""
    if isinstance(fehler, PermissionError):
        return tr("Die Einstellungsdatei ist gesperrt oder schreibgeschützt.")
    if isinstance(fehler, OSError) and fehler.errno == errno.ENOSPC:
        return tr("Auf dem Laufwerk ist kein Platz mehr.")
    return tr("Die Einstellungsdatei ließ sich nicht schreiben.")


class Fusszeile(QWidget):
    """Hinweiszeile + (nur im Fehlerfall) Grund und „Erneut versuchen".

    `erneut`: Callable ohne Argumente, das noch einmal speichert und das Ergebnis
    selbst ueber `melde()` zurueckgibt.

    `mit_hinweis=False` (Profil- und Apps-Seite, seit 6.6.4): keine ruhige
    Hinweiszeile, das ganze Widget erscheint nur im Fehlerfall."""

    def __init__(self, erneut, parent=None, mit_hinweis: bool = True):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(*((24, 2, 24, 0) if mit_hinweis else (0, 2, 0, 0)))
        lay.setSpacing(10)
        self._hinweis = QLabel(tr("Änderungen werden automatisch gespeichert."))
        self._hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        self._fehler = QLabel("")
        self._fehler.setWordWrap(True)
        self._fehler.setStyleSheet(f"color: {DANGER_TEXT}; font-size: {FS_TEXT}pt;")
        self._erneut = style_button(QPushButton(tr("Erneut versuchen")))
        self._erneut.clicked.connect(erneut)
        lay.addWidget(self._hinweis)
        lay.addWidget(self._fehler, 1)
        lay.addStretch(0)
        lay.addWidget(self._erneut)
        self._fehler.hide()
        self._erneut.hide()
        self._mit_hinweis = mit_hinweis
        if not mit_hinweis:
            self._hinweis.hide()
            self.hide()

    def melde(self, gespeichert: bool, fehler: Exception | None = None) -> None:
        """Ergebnis eines Speichervorgangs zeigen. Erfolg = still (Fehler weg)."""
        if gespeichert:
            self._fehler.hide()
            self._erneut.hide()
            if self._mit_hinweis:
                self._hinweis.show()
            else:
                self.hide()
            return
        self._fehler.setText(tr(
            "Nicht gespeichert: {grund} Die Änderung gilt, bis Fleech beendet wird.",
            grund=fehlergrund(fehler)))
        self._hinweis.hide()
        self._fehler.show()
        self._erneut.show()
        self.show()

    def zeigt_fehler(self) -> bool:
        return not self._fehler.isHidden()
