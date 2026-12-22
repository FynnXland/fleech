"""„Mehr Optionen" — der zugeklappte zweite Teil jeder Einstellungsseite.

Seit 6.5.0 hat das Panel sechs Seiten statt zehn. Jede zeigt oben nur, was man
zum Diktieren wirklich entscheidet (rund 28 Zeilen statt 80 insgesamt); alles
Weitere steht darunter in einem eigenen Formular, das erst ein Klick aufklappt.

Bewusst ein eigenes Formular statt ausgeblendeter Zeilen im selben: Mehrere Zeilen
blenden sich schon heute je nach Wahl ein und aus (Sprechpause, Auto-Hide,
API-Schluessel). Zwei Gruende fuer „unsichtbar" in derselben Zeile liessen sich
beim Aufklappen nicht mehr auseinanderhalten.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ...i18n import N_, tr
from ..theme import FORM_LABEL_W, FS_TEXT, MUTED, TEXT

ZU = N_("Mehr Optionen ▸")
AUF = N_("Weniger Optionen ▾")


def bereich(seite, form: QFormLayout) -> QFormLayout:
    """Unter dem Formular `form` der Seite einen zugeklappten Bereich anlegen und
    dessen eigenes Formular zurueckgeben. `seite` ist die QScrollArea aus
    `panel._page()`."""
    aussen: QVBoxLayout = seite.widget().layout()
    knopf = QPushButton(tr(ZU))
    knopf.setObjectName("mehrOptionen")
    knopf.setCursor(Qt.PointingHandCursor)
    knopf.setFlat(True)
    rand = form.contentsMargins()
    knopf.setStyleSheet(
        f"QPushButton#mehrOptionen {{ color: {MUTED}; background: transparent; "
        f"border: none; padding: 4px 0; margin-left: {rand.left()}px; "
        f"text-align: left; font-size: {FS_TEXT}pt; }}"
        f"QPushButton#mehrOptionen:hover {{ color: {TEXT}; }}")
    behaelter = QWidget()
    behaelter.setObjectName("mehrBereich")
    mehr = QFormLayout(behaelter)
    # Dieselben Seitenraender wie oben, sonst steht die Spalte versetzt.
    mehr.setContentsMargins(rand.left(), 6, rand.right(), rand.bottom())
    mehr.setLabelAlignment(form.labelAlignment())
    mehr.setHorizontalSpacing(form.horizontalSpacing())
    mehr.setVerticalSpacing(form.verticalSpacing())
    behaelter.setHidden(True)

    # Faengt nur die beiden Kind-Widgets, nie das Panel (Referenzzyklus-Falle).
    def umschalten(_=False, _b=behaelter, _k=knopf):
        auf = _b.isHidden()
        _b.setHidden(not auf)
        _k.setText(tr(AUF if auf else ZU))

    knopf.clicked.connect(umschalten)
    # Vor dem Stretch am Ende einfuegen, damit alles oben buendig bleibt.
    stelle = max(0, aussen.count() - 1)
    aussen.insertWidget(stelle, knopf, 0, Qt.AlignLeft)
    aussen.insertWidget(stelle + 1, behaelter)
    return mehr


def angleichen(*formulare: QFormLayout) -> None:
    """Bezeichnungsspalte auf FORM_LABEL_W bringen und Knoepfe nicht strecken.

    Bis 6.6.4 nahm jede Seite ihre eigene laengste Bezeichnung: Innerhalb einer
    Seite standen oberer Teil und „Mehr Optionen" buendig, aber beim Durchklicken
    sprang die Feldspalte (Audit-Befund 5). Jetzt ist die Spalte auf allen Seiten
    gleich breit; `tests/test_design_token.py` misst, dass jede Bezeichnung
    hineinpasst. Knoepfe in der Feldspalte behalten ihre natuerliche Breite — ein
    ueber die ganze Zeile gezogener Knopf liest sich wie ein Balken."""
    labels = []
    for form in formulare:
        for zeile in range(form.rowCount()):
            item = form.itemAt(zeile, QFormLayout.LabelRole)
            w = item.widget() if item is not None else None
            if w is not None:
                labels.append(w)
            feld = form.itemAt(zeile, QFormLayout.FieldRole)
            knopf = feld.widget() if feld is not None else None
            if isinstance(knopf, QPushButton):
                knopf.setSizePolicy(QSizePolicy.Fixed, knopf.sizePolicy().verticalPolicy())
    # Passt eine Bezeichnung nicht hinein, wird die GANZE Seite breiter — oben und
    # „Mehr Optionen" fluchten weiter, nur diese Seite weicht von den anderen ab.
    breite = max([FORM_LABEL_W] + [w.sizeHint().width() for w in labels])
    for w in labels:
        w.setMinimumWidth(breite)


def ist_zugeklappt(form: QFormLayout) -> bool:
    """Fuer Tests: Liegt dieses Formular im (noch) zugeklappten Bereich?"""
    eltern = form.parentWidget()
    return eltern is not None and eltern.objectName() == "mehrBereich" and eltern.isHidden()

