"""Seite „KI & Text" — wer deinen Text bereinigt und wie stark.

Zwei Bausteine: `ki` (Anbieter, Schluessel, Modell) und `ausgabe` (Eingriffsgrad oben;
Formeln, Safe-Word, Zeichen, Cursor-Rueckkehr unter „Mehr Optionen").
"""

from __future__ import annotations

from ...i18n import tr
from . import ausgabe, ki
from .common import hint
from .mehr import angleichen, bereich


def build(panel) -> None:
    seite, form = panel._page()
    form.addRow(hint(
        tr("Wer deinen Text bereinigt und wie stark. Ein Cloud-Anbieter braucht einen "
           "eigenen API-Schlüssel — ein Abo wie ChatGPT Plus oder Claude Pro gilt "
           "dafür nicht.")))
    mehr = bereich(seite, form)
    ki.zeilen(panel, form, mehr)
    ausgabe.zeilen(panel, form, mehr)
    angleichen(form, mehr)
