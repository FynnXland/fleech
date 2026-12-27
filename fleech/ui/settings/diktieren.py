"""Seite „Diktieren": Taste, Bedienmodus, Mikrofon und Sprache — mehr braucht es nicht.

Seit 7.0 eigene Seite; bis dahin standen die Zeilen auf „Allgemein" zwischen Autostart und
Updates. Die Zeilen selbst liefert `aufnahme`, die Wahl der Spracherkennung `advanced`.
"""

from __future__ import annotations

from ...i18n import tr
from . import advanced, aufnahme
from .common import hint
from .mehr import angleichen, bereich


def build(panel) -> None:
    s = panel.settings
    seite, form = panel._page()
    form.addRow(hint(tr("Taste, Mikrofon und Sprache — mehr braucht es zum Diktieren nicht.")))
    mehr = bereich(seite, form)
    aufnahme.zeilen(panel, form, mehr)
    panel._combo(
        form, tr("Diktiersprache"),
        [("de", tr("Deutsch")), ("en", tr("Englisch")),
         ("auto", tr("Automatisch (mehrsprachig)"))],
        s.general.language, "general", lambda v: setattr(s.general, "language", v),
        hint_text=tr("Die Sprache, in der du sprichst; wirkt sofort auf die Erkennung. "
                     "„Automatisch“ erkennt sie selbst. Die Sprache der Fenster und "
                     "Menüs steht unter „Allgemein“."),
    )
    advanced.erkennung(panel, mehr)
    angleichen(form, mehr)
