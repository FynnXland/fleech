"""Seite „Wörterbuch" — eigene Begriffe, Ignorier-Liste, Projekt-Gedaechtnis.

Hiess bis 6.4 „Textersetzung". Oben Woerterbuch, Einsprech-Test und Gedaechtnis;
Ignorier-Liste und das Vergessen einzelner Begriffe unter „Mehr Optionen".
Die Widget-Bauer (`panel._combo`, ...) bleiben im Panel.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton

from ...i18n import tr
from ..theme import style_button
from .common import hint
from .mehr import angleichen, bereich


def priming_satz(output) -> str:
    """„X von Y Begriffen werden vorab genannt" — nur, wenn das Limit greift."""
    from ...dictionary import parse_dictionary, primed_terms

    try:
        begriffe, _regeln = parse_dictionary(output.dictionary)
        aktiv = len(primed_terms(begriffe, output.dictionary_usage))
    except Exception:
        return ""
    if len(begriffe) <= aktiv:
        return ""
    return tr("{active} von {total} Begriffen werden der Erkennung vorab genannt — "
              "bevorzugt die, die du tatsächlich benutzt. Ersetzungsregeln "
              "(„falsch => richtig“) greifen immer, unabhängig davon.",
              active=aktiv, total=len(begriffe))


def build(panel) -> None:
    s = panel.settings
    seite, form = panel._page()
    form.addRow(hint(
        tr("Eigene Begriffe für die Spracherkennung — und Textbausteine, die ein "
           "gesprochenes Kürzel durch festen Text ersetzen.")
    ))
    mehr = bereich(seite, form)
    panel._dictionary_editor = panel._lines_editor(
        form, tr("Wörterbuch"), s.output.dictionary, "dictionary",
        lambda lines: setattr(s.output, "dictionary", lines),
        placeholder=tr("Fleech\nKimono\ngithub => GitHub\nCosinus => Kosinus"),
        hint_text=tr("„Begriff“ = besser erkennen. „falsch => richtig“ = zusätzlich "
                     "automatisch ersetzen."),
        height=220,
    )
    # Einsprech-Test: Man traegt ein Wort ein und weiss nicht, ob es etwas
    # gebracht hat — bis es mitten im Diktat wieder falsch dasteht.
    if panel._wortprobe_fn is not None:
        panel._probe_btn = style_button(QPushButton(tr("Eintrag einsprechen …")), "ghost")
        panel._probe_btn.setToolTip(
            tr("Markiere im Wörterbuch eine Zeile (oder setz den Cursor hinein) "
               "und sprich das Wort einmal ins Mikrofon. Fleech zeigt, was ankommt.")
        )
        panel._probe_btn.clicked.connect(panel._wortprobe_starten)
        form.addRow("", panel._probe_btn)
    # Transparenz zum Priming-Limit: ueber 60 Begriffen kann die Erkennung nicht
    # alle vorab kennen — sichtbar machen, statt still abzuschneiden.
    panel._priming_hint = hint("")
    panel._refresh_priming_hint()
    form.addRow("", panel._priming_hint)
    panel._bausteine_editor = panel._lines_editor(
        form, tr("Textbausteine"), s.output.textbausteine, "dictionary",
        lambda lines: setattr(s.output, "textbausteine", lines),
        placeholder=tr("Baustein Signatur => Viele Grüße\\nAlex\n"
                       "Baustein Adresse => Musterstraße 1, 12345 Musterstadt"),
        hint_text=tr("„Kürzel => Text“: Sagst du das Kürzel, steht genau dieser Text im "
                     "Feld — ohne KI, Zeichen für Zeichen. „\\n“ im Text = neue Zeile. "
                     "Nimm am besten zwei Wörter, die du sonst nie sagst (etwa "
                     "„Baustein Signatur“), damit nichts aus Versehen auslöst. Gilt im "
                     "normalen Diktat, nicht in E-Mail-, Stichpunkt- und Prompt-Formaten."),
        height=90,
    )
    # Ignorier-Liste: abgelehnte Rueckfragen + weggeklickte Insights-Vorschlaege.
    # Sichtbar und editierbar, DAMIT „Ignorieren" dauerhaft sein darf — Zeile
    # loeschen holt den Vorschlag bzw. die Rueckfrage zurueck.
    panel._ignores_editor = panel._lines_editor(
        mehr, tr("Ignoriert"), s.output.dictionary_ignores, "dictionary",
        lambda lines: setattr(s.output, "dictionary_ignores", lines),
        placeholder="kimano => kimono",
        hint_text=tr("Paare, die nie mehr vorgeschlagen werden — aus abgelehnten "
                     "Rückfragen und „Ignorieren“ in der Statistik. Zeile löschen "
                     "holt den Vorschlag zurück."),
        height=90,
    )

    # Projekt-Gedaechtnis: gelerntes Fachvokabular je App/Fenster. Bewusst
    # HIER, direkt unter dem Woerterbuch: Es ist dieselbe Sache, nur
    # automatisch — beides primt die Erkennung. Wer sucht, warum ein Wort
    # anders geschrieben wird, schaut an einer Stelle.
    panel._kontext_cb = panel._check(
        form, tr("Gedächtnis"), getattr(s.advanced, "kontext_lernen", True),
        "output", panel._on_kontext_toggled,
        hint_text=tr("Gelerntes Fachvokabular als Erkennungs-Hinweis. "
                     "Aus = weder lernen noch verwenden."),
    )
    form.addRow("", hint(
        tr("Fleech merkt sich je Programm und Fenster die Fachbegriffe, die dort "
           "vorkommen (alles mit Binnenversalien, Ziffern oder Punkten — "
           "„MCP-Server“, „PySide6“, „x_3“), und gibt sie beim nächsten Diktat "
           "als Hinweis an die Erkennung. Nur Schreibweisen: Der Inhalt geht nie "
           "an die KI, das Diktat wird dadurch nicht langsamer.")
    ))
    panel._kontext_zeile = hint("")
    form.addRow("", panel._kontext_zeile)
    # Einzeln vergessen (V-14): Im Gedaechtnis stehen auch Hoerfehler
    # (`Cloud-Code`, `FLEACH` — echt aus kontext.db), und sie primen sich ueber
    # den initial_prompt selbst weiter. Bisher liess sich dagegen nur ALLES
    # loeschen — also loeschte niemand etwas.
    einzeln = QHBoxLayout()
    panel._kontext_begriffe = QComboBox()
    panel._kontext_begriffe.setMinimumWidth(220)
    panel._kontext_begriffe.setToolTip(
        tr("Was Fleech in diesem Programm gelernt hat, häufigste zuerst. "
           "Steht hier eine falsche Schreibweise, vergiss genau sie.")
    )
    einzeln.addWidget(panel._kontext_begriffe, 1)
    einzeln_btn = style_button(QPushButton(tr("Begriff vergessen")), "ghost")
    einzeln_btn.clicked.connect(panel._kontext_begriff_vergessen)
    einzeln.addWidget(einzeln_btn)
    label_w, _ = panel._row_label(
        tr("Gelerntes"), tr("Einzelne falsch gelernte Schreibweisen vergessen — oder alles."))
    mehr.addRow(label_w, einzeln)
    vergessen = style_button(QPushButton(tr("Gelerntes vergessen")), "ghost")
    vergessen.clicked.connect(panel._kontext_vergessen)
    mehr.addRow("", vergessen)
    panel._refresh_kontext_zeile()
    angleichen(form, mehr)
    # Der Abschnitt „Bausteine" (gesprochenes Kuerzel → fester Textblock) stand bis
    # 5.10.x hier. Entfernt in 5.11.0: In 1399 Diktaten war kein einziger Baustein
    # angelegt, und im gesamten Verlauf gab es keinen wiederkehrenden Text, der
    # einer gewesen waere. Die Wortprobe fuer Woerterbuch-Eintraege bleibt.
