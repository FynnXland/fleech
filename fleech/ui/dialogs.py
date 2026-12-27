"""Dialoge des Hauptfensters — jeder eine abgeschlossene Sache.

Sie wissen nichts voneinander: den Prompt eines Formats ansehen und aendern,
einen Woerterbuch-Eintrag vorschlagen, ein Wort zur Probe sprechen.

Sie liegen zusammen, weil sie dieselbe Rolle haben, nicht weil sie zusammen
arbeiten — entsprechend darf hier nie einer den anderen aufrufen.
"""

from __future__ import annotations

import datetime as _dt
import logging

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout,
)

from ..i18n import tr
from .theme import (
    ACCENT, BG, BORDER_CONTROL, CARD, FONT_MONO, FS_KLEIN, FS_LESE, FS_TEXT,
    FS_TITEL, MUTED, RADIUS_MITTEL, TEXT, style_button,
)

log = logging.getLogger(__name__)


def _datum(ts: _dt.datetime) -> str:
    """Datum und Uhrzeit eines Verlaufseintrags — dasselbe Format wie im Verlauf."""
    from .pages.anzeigetext import datum

    return f"{datum(ts.date())} · {ts.strftime('%H:%M')}"


class PromptDialog(QDialog):
    r"""Den System-Prompt hinter einem Ausgabeformat ansehen und aendern.

    Bis 5.1.0 war er eine Blackbox: Man sah, DASS „E-Mail" anders formuliert, aber
    nicht wonach. Wer das Ergebnis verschieben will, musste raten.

    Eigene Fassungen landen in %APPDATA%\Fleech\prompts — NICHT im Programmordner,
    der bei jedem Update gespiegelt wird. Der Werkszustand bleibt daneben liegen und
    ist per Knopf jederzeit wieder herstellbar.
    """

    gespeichert = Signal()

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self._name = name
        self.setWindowTitle(f"Prompt · {name}.md")
        self.resize(680, 620)
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")

        from ..config import load_config
        from ..prompts import prompt_text

        try:
            self._prompts_dir = load_config().prompts_dir
        except Exception:
            log.debug("Config nicht ladbar — Werkspfad geraten.", exc_info=True)
            from pathlib import Path

            self._prompts_dir = Path("prompts")
        text, eigen = prompt_text(self._prompts_dir, name)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 14)
        outer.setSpacing(8)

        kopf = QLabel(tr("SYSTEM-PROMPT · {name}.MD", name=name.upper()) + "  ·  "
                      + (tr("EIGENE FASSUNG") if eigen else tr("WERKSZUSTAND")))
        kopf.setStyleSheet(
            f"color: {ACCENT if eigen else MUTED}; font-size: {FS_TEXT}pt;"
            f" font-weight: 600; letter-spacing: 0.5px;")
        outer.addWidget(kopf)

        hinweis = QLabel(tr(
            "Das ist die Anweisung, die das Sprachmodell bei diesem Ausgabeformat "
            "bekommt. Änderungen wirken ab dem nächsten Diktat. Die Sicherheitsregel "
            "zu den Text-Markern ergänzt Fleech notfalls selbst — sie lässt sich "
            "nicht wegkürzen."))
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        outer.addWidget(hinweis)

        self._edit = QTextEdit()
        self._edit.setPlainText(text)
        self._edit.setStyleSheet(
            f"QTextEdit {{ background: {CARD}; color: {TEXT};"
            f"  border: 1px solid {BORDER_CONTROL}; border-radius: {RADIUS_MITTEL}px;"
            f"  padding: 10px; font-family: '{FONT_MONO}'; font-size: {FS_LESE}pt; }}")
        outer.addWidget(self._edit, 1)

        self._meldung = QLabel("")
        self._meldung.setStyleSheet(f"color: {MUTED}; font-size: {FS_KLEIN}pt;")
        outer.addWidget(self._meldung)

        knoepfe = QHBoxLayout()
        knoepfe.setSpacing(8)
        zurueck = style_button(QPushButton(tr("Auf Werkszustand zurücksetzen")), "ghost")
        zurueck.setEnabled(eigen)
        zurueck.clicked.connect(self._zuruecksetzen)
        knoepfe.addWidget(zurueck)
        knoepfe.addStretch(1)
        schliessen = style_button(QPushButton(tr("Schließen")), "ghost")
        schliessen.clicked.connect(self.close)
        knoepfe.addWidget(schliessen)
        speichern = style_button(QPushButton(tr("Speichern")), "primary")
        speichern.clicked.connect(self._speichern)
        knoepfe.addWidget(speichern)
        outer.addLayout(knoepfe)
        self._zurueck_btn = zurueck

    def _speichern(self) -> None:
        from ..prompts import save_user_prompt

        text = self._edit.toPlainText()
        if not text.strip():
            self._meldung.setText(tr("Leer speichern geht nicht — nutze „Zurücksetzen“."))
            return
        if save_user_prompt(self._name, text):
            self._meldung.setText(tr("Gespeichert. Gilt ab dem nächsten Diktat."))
            self._zurueck_btn.setEnabled(True)
            self.gespeichert.emit()
        else:
            self._meldung.setText(tr("Konnte nicht gespeichert werden — siehe Protokoll."))

    def _zuruecksetzen(self) -> None:
        from ..prompts import prompt_text, save_user_prompt

        save_user_prompt(self._name, "")
        werk, _eigen = prompt_text(self._prompts_dir, self._name)
        self._edit.setPlainText(werk)
        self._meldung.setText(tr("Werkszustand wiederhergestellt."))
        self._zurueck_btn.setEnabled(False)
        self.gespeichert.emit()


class DictionarySuggestionDialog(QDialog):
    """Rueckfrage bei wahrscheinlicher Fehlschreibung: „Meintest du ‚X‘?" — mit
    markiertem Satz. Bestaetigen legt automatisch eine Woerterbuch-Regel an
    (selbstlernend); Ablehnen merkt sich das Paar und fragt nie wieder.
    Nicht-modal, schliesst bei Klick daneben."""

    def __init__(self, recognized: str, meant: str, sentence: str,
                 on_learn, on_ignore, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Wörterbuch"))
        self.resize(440, 240)
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")
        self._on_learn = on_learn
        self._on_ignore = on_ignore
        self._recognized, self._meant = recognized, meant
        self._was_activated = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 16)
        title = QLabel(tr("Meintest du „{wort}“?", wort=meant))
        title.setStyleSheet(f"color: {TEXT}; font-size: {FS_TITEL}pt; font-weight: 600;")
        outer.addWidget(title)
        sub = QLabel(tr("Erkannt wurde „{erkannt}“ — das liegt nah an deinem "
                        "Wörterbuch-Begriff „{gemeint}“.", erkannt=recognized, gemeint=meant))
        sub.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        sub.setWordWrap(True)
        outer.addWidget(sub)
        outer.addSpacing(6)

        sentence_label = QLabel()
        sentence_label.setTextFormat(Qt.RichText)
        highlighted = sentence.replace(
            recognized, f'<span style="color:{ACCENT}; font-weight:600;">{recognized}</span>'
        )
        sentence_label.setText(tr("„{satz}“", satz=highlighted))
        sentence_label.setWordWrap(True)
        sentence_label.setStyleSheet(
            f"color: {TEXT}; font-size: {FS_LESE}pt; background: {CARD};"
            f" border-radius: {RADIUS_MITTEL}px; padding: 10px;"
        )
        outer.addWidget(sentence_label, 1)

        buttons = QHBoxLayout()
        learn_btn = style_button(QPushButton(tr("Ja — künftig „{wort}“ schreiben", wort=meant)), "primary")
        learn_btn.clicked.connect(self._learn)
        ignore_btn = style_button(QPushButton(tr("Nein, war richtig")), "ghost")
        ignore_btn.clicked.connect(self._ignore)
        buttons.addWidget(learn_btn)
        buttons.addStretch(1)
        buttons.addWidget(ignore_btn)
        outer.addLayout(buttons)

    def _learn(self) -> None:
        self._on_learn(self._recognized, self._meant)
        self.close()

    def _ignore(self) -> None:
        self._on_ignore(self._recognized, self._meant)
        self.close()

    def event(self, e) -> bool:
        if e.type() == QEvent.WindowActivate:
            self._was_activated = True
        elif e.type() == QEvent.WindowDeactivate and self._was_activated:
            self.close()  # Klick daneben = spaeter entscheiden (fragt beim
            # naechsten Vorkommen erneut — nichts wird gelernt/ignoriert)
        return super().event(e)


class WortprobeDialog(QDialog):
    """Einen Wörterbuch-Eintrag einsprechen und sehen, ob die Erkennung ihn trifft.

    Man trägt „PySide6" ein und weiß danach nicht, ob es etwas gebracht hat —
    bis es mitten im Diktat wieder als „Pi Seite 6" dasteht. Hier dauert die
    Antwort zehn Sekunden.

    Der Dialog nimmt selbst nichts auf: `aufnehmen` kommt von aussen und liefert
    die fertige Probe zurück. So hängt die Oberfläche nicht am Audiogerät, und
    der Weg bleibt ohne Mikrofon prüfbar.
    """

    AUFNAHME_S = 3.0

    def __init__(self, begriff: str, aufnehmen, parent=None,
                 zweck: str = "woerterbuch"):
        super().__init__(parent)
        self._begriff = begriff
        self._aufnehmen = aufnehmen          # fn(begriff, sekunden, zweck) -> Probe
        self._zweck = zweck
        self._vorschlag = ""
        self.setWindowTitle(tr("„{begriff}“ testen", begriff=begriff))
        self.setMinimumWidth(460)
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        titel = QLabel(tr("Sag „{begriff}“", begriff=begriff))
        titel.setStyleSheet(f"color: {TEXT}; font-size: {FS_TITEL}pt; font-weight: 600;")
        lay.addWidget(titel)

        hinweis = QLabel(
            tr("Nach dem Klick wird {n} Sekunden aufgenommen.", n=f"{self.AUFNAHME_S:.0f}")
            + " "
            + (tr("Sag es beiläufig, so wie mitten im Reden — nicht betont "
                  "deutlich. Genau so muss es später erkannt werden.")
               if zweck == "startwort" else
               tr("Sprich das Wort einmal so, wie du es im Diktat sagen würdest — "
                  "nicht betont langsam."))
        )
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt;")
        lay.addWidget(hinweis)

        self._meldung = QLabel("")
        self._meldung.setWordWrap(True)
        self._meldung.setStyleSheet(f"color: {TEXT}; font-size: {FS_LESE}pt;")
        self._meldung.setMinimumHeight(52)
        lay.addWidget(self._meldung)

        knoepfe = QHBoxLayout()
        self._start_btn = style_button(QPushButton(tr("Aufnehmen")), "primary")
        self._start_btn.clicked.connect(self._starten)
        knoepfe.addWidget(self._start_btn)
        # Erscheint erst, wenn es etwas zu übernehmen gibt — ein toter Knopf
        # daneben sähe aus, als wäre etwas kaputt.
        self._uebernehmen_btn = style_button(QPushButton(tr("Als Variante eintragen")))
        self._uebernehmen_btn.clicked.connect(self.accept)
        self._uebernehmen_btn.hide()
        knoepfe.addWidget(self._uebernehmen_btn)
        knoepfe.addStretch(1)
        schliessen = style_button(QPushButton(tr("Schließen")), "ghost")
        schliessen.clicked.connect(self.reject)
        knoepfe.addWidget(schliessen)
        lay.addLayout(knoepfe)

    @property
    def vorschlag(self) -> str:
        """Wörterbuch-Zeile „gehört => gemeint" ("" = keine)."""
        return self._vorschlag

    def _starten(self) -> None:
        self._start_btn.setEnabled(False)
        self._uebernehmen_btn.hide()
        self._vorschlag = ""
        self._meldung.setText(tr("Aufnahme läuft — jetzt sprechen …"))
        QApplication.processEvents()          # die Meldung MUSS vor der Aufnahme stehen
        try:
            probe = self._aufnehmen(self._begriff, self.AUFNAHME_S, self._zweck)
        except Exception:
            log.exception("Wortprobe fehlgeschlagen.")
            self._meldung.setText(tr("Aufnahme nicht möglich — läuft gerade ein Diktat?"))
            self._start_btn.setEnabled(True)
            self._start_btn.setText(tr("Nochmal"))
            return
        self._meldung.setText(probe.als_text())
        self._vorschlag = probe.vorschlag
        if self._vorschlag:
            self._uebernehmen_btn.setText(tr("„{wort}“ eintragen", wort=self._vorschlag))
            self._uebernehmen_btn.show()
        self._start_btn.setEnabled(True)
        self._start_btn.setText(tr("Nochmal"))
