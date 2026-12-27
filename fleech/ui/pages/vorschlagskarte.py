"""Die Karte „Vorschläge" der Statistik: Beobachtungen, aus denen eine Handlung folgt.

Aus `insights.py` ausgezogen (7.0). Mixin statt Widget: Die Methoden brauchen Verlauf,
Einstellungen und die Rueckrufe der Seite, und `sender()` nur mit einem QObject.
"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ...i18n import tr
from ..theme import FS_TEXT, TEXT, style_button
from ..umbruch import Umbruch

log = logging.getLogger(__name__)

# Wie viele gleichzeitig gezeigt werden und wie viele dafuer geprueft werden (Puffer
# fuer uebernommene/ignorierte, damit Nachruecker sichtbar werden).
_ADVICE_SHOWN = 3
_ADVICE_SCAN = 12


def _zeile() -> tuple:
    """(Widget, Platz fuer den Satz, Platz fuer die Knoepfe) — Knoepfe unter dem Satz,
    sie brechen um, statt ihn zu quetschen."""
    zeile = QWidget()
    lay = QVBoxLayout(zeile)
    lay.setContentsMargins(0, 2, 0, 6)
    lay.setSpacing(6)
    knoepfe = QWidget()
    text = QVBoxLayout()
    lay.addLayout(text)
    lay.addWidget(knoepfe)
    return zeile, text, Umbruch(knoepfe, 6, 6)


class VorschlaegeMixin:
    # -- Vorschlaege ------------------------------------------------------------------

    def _advice_text(self, text: str) -> QWidget:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; border: none;")
        self._advice_box.addWidget(label)
        return label

    def _correction_row(self, wrong: str, right: str, count: int) -> QWidget:
        row, text, h = _zeile()
        # F-1: sagen, was der Klick TUT (nicht nur, was bisher passiert ist) —
        # "Als Regel übernehmen" wirkt global, wortgrenzenbasiert, in jedem
        # künftigen Diktat, nicht nur an dieser einen Stelle.
        label = QLabel(tr(
            "„{falsch}“ wurde {n}× zu „{richtig}“ korrigiert — die Regel ersetzt "
            "„{falsch}“ künftig überall durch „{richtig}“.",
            falsch=wrong, richtig=right, n=count))
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; border: none;")
        button = style_button(QPushButton(tr("Als Regel übernehmen")))
        # Daten am Button statt in einem Lambda: ein Lambda, das `self` faengt und in
        # einem Kind-Widget haengt, erzeugt einen Referenzzyklus (real: sporadische
        # Access Violations). Eine gebundene Methode + sender()-Property ist sicher.
        button.setProperty("rule_wrong", wrong)
        button.setProperty("rule_right", right)
        button.clicked.connect(self._on_take_rule)
        ignore = style_button(QPushButton(tr("Ignorieren")))
        ignore.setToolTip(tr(
            "Schlägt dieses Paar nicht mehr vor. Die Liste der ignorierten Paare "
            "steht unter Einstellungen → Wörterbuch → Mehr Optionen — dort löschen holt den "
            "Vorschlag zurück."
        ))
        ignore.setProperty("rule_wrong", wrong)
        ignore.setProperty("rule_right", right)
        ignore.clicked.connect(self._on_ignore_rule)
        text.addWidget(label)
        h.addWidget(button)
        h.addWidget(ignore)
        self._advice_box.addWidget(row)
        return row

    def _varianten_row(self, frage) -> QWidget:
        """Zwei Schreibweisen desselben Begriffs — als FRAGE, nie als Behauptung.

        V-14/Befund H-B3: Der haeufigere Begriff ist hier ausdruecklich nicht der
        richtige („Cloud-Code" 18× gegen „Claude Code" 10×), und ein Cluster kann
        auch zwei echte Woerter zusammenziehen („Matrize"/„Matrix"). Deshalb zwei
        gleichwertige Knoepfe und ein „Ignorieren" — keine Vorauswahl.
        """
        row, text, h = _zeile()
        label = QLabel(tr(
            "„{a}“ {n_a}× · „{b}“ {n_b}× — welche Schreibweise stimmt?",
            a=frage.haeufig, n_a=frage.haeufig_anzahl,
            b=frage.selten, n_b=frage.selten_anzahl))
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {TEXT}; font-size: {FS_TEXT}pt; border: none;")
        text.addWidget(label)
        # Jede Seite ein Knopf „diese ist richtig": die ANDERE wird zur Regel
        # „falsch => richtig" und wirkt damit in beide Richtungen (Priming vor der
        # Erkennung, Ersetzung danach).
        for richtig, falsch in ((frage.haeufig, frage.selten),
                                (frage.selten, frage.haeufig)):
            btn = style_button(QPushButton(tr("„{richtig}“ ist richtig", richtig=richtig)))
            btn.setToolTip(tr(
                "Ersetzt künftig jedes „{falsch}“ durch „{richtig}“ — überall, "
                "in jedem Diktat — und vergisst „{falsch}“ im Gedächtnis.",
                falsch=falsch, richtig=richtig))
            btn.setProperty("rule_wrong", falsch)
            btn.setProperty("rule_right", richtig)
            btn.clicked.connect(self._on_take_rule)
            h.addWidget(btn)
        ignore = style_button(QPushButton(tr("Ignorieren")))
        ignore.setToolTip(tr(
            "Fragt nie wieder nach diesem Paar — z. B. weil es zwei verschiedene "
            "Wörter sind. Zurücknehmen: Einstellungen → Wörterbuch → Mehr Optionen → Ignoriert."
        ))
        ignore.setProperty("rule_wrong", frage.haeufig)
        ignore.setProperty("rule_right", frage.selten)
        ignore.clicked.connect(self._on_ignore_rule)
        h.addWidget(ignore)
        self._advice_box.addWidget(row)
        return row

    @staticmethod
    def _advice_key(wrong: str, right: str) -> str:
        return f"{wrong} => {right}".lower()

    def _on_take_rule(self) -> None:
        button = self.sender()
        if button is None or self._on_add_rule is None:
            return
        wrong = button.property("rule_wrong")
        right = button.property("rule_right")
        if not wrong or not right:
            return
        self._on_add_rule(str(wrong), str(right))
        # Kein zusaetzlicher Merkposten noetig: `_refresh_advice` blendet Paare aus,
        # fuer die bereits eine Woerterbuch-Regel existiert. Loescht man die Regel
        # spaeter wieder, taucht der Vorschlag zu Recht erneut auf.
        self._refresh_advice()

    def _on_ignore_rule(self) -> None:
        """„Ignorieren": Paar dauerhaft in die sichtbare Ignorier-Liste.

        Dieselbe Liste, die auch abgelehnte Woerterbuch-Rueckfragen traegt — sie
        steht als Editor unter Einstellungen → Textersetzung. Dauerhaft ist hier
        vertretbar, WEIL sie sichtbar ist: Ein Fehlklick laesst sich dort per
        Zeile-loeschen zuruecknehmen."""
        button = self.sender()
        settings = self._settings
        if button is None or settings is None:
            return
        wrong = button.property("rule_wrong")
        right = button.property("rule_right")
        if not wrong or not right:
            return
        key = self._advice_key(str(wrong), str(right))
        ignores = settings.output.dictionary_ignores
        if not any(str(i).strip().lower() == key for i in ignores):
            ignores.append(key)
            settings.save()
        if self._on_ignored is not None:
            self._on_ignored()
        self._refresh_advice()

    def _advice_suppressed(self, wrong: str, right: str) -> bool:
        """Vorschlag ausblenden — weil die Regel schon existiert oder das Paar auf
        der Ignorier-Liste steht."""
        settings = self._settings
        if settings is None:
            return False
        line = f"{wrong} => {right}".strip().lower()
        for existing in settings.output.dictionary or []:
            if str(existing).strip().lower() == line:
                return True
        key = self._advice_key(wrong, right)
        return any(str(i).strip().lower() == key
                   for i in settings.output.dictionary_ignores or [])

    def _variante_unterdrueckt(self, a: str, b: str) -> bool:
        """Frage ausblenden — in BEIDE Richtungen.

        Anders als bei einer Korrektur steht bei einer Variantenfrage nicht fest,
        welche Seite die falsche ist. Wer „Claude Code ist richtig" geklickt hat,
        hat die Regel `Cloud-Code => Claude Code` angelegt; die Frage darf danach
        genauso wenig wiederkommen wie nach einem „Ignorieren" der Gegenrichtung.
        """
        settings = self._settings
        if settings is None:
            return False
        paare = {self._advice_key(a, b), self._advice_key(b, a)}
        zeilen = list(settings.output.dictionary or []) \
            + list(settings.output.dictionary_ignores or [])
        return any(str(zeile).strip().lower() in paare for zeile in zeilen)

    def _varianten_fragen(self) -> list:
        """Die Schreibvarianten-Fragen holen — Fehler kosten hier einen Vorschlag,
        nicht ein Diktat, deshalb still auf „nichts zu fragen"."""
        from ...varianten import vorschlaege

        gedaechtnis = None
        if callable(self._kontext_fn):
            try:
                gedaechtnis = self._kontext_fn()
            except Exception:
                log.debug("Gedaechtnis fuer Varianten nicht lesbar.", exc_info=True)
        try:
            return vorschlaege(self.store, gedaechtnis, limit=_ADVICE_SHOWN)
        except Exception:
            log.debug("Schreibvarianten-Auswertung fehlgeschlagen.", exc_info=True)
            return []

    def _update_advice_visibility(self) -> None:
        self._advice_frame.setVisible(self._advice_allowed and bool(self._advice_rows))

    def _refresh_advice(self) -> None:
        """Beobachtungen, aus denen eine Handlung folgt. Nichts zu sagen → Karte weg."""
        for row in self._advice_rows:
            self._advice_box.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._advice_rows = []

        shown = 0
        # Schreibvarianten ZUERST (V-14): Sie sind die Frage, die das Woerterbuch
        # wirklich fuellt. Der Roh-gegen-Bereinigt-Diff darunter findet Grammatik;
        # Eigennamen zeigen sich erst im Vergleich MEHRERER Diktate — „Cloud-Code"
        # 18× gegen „Claude Code" 10× ist nach 1399 Diktaten der wichtigste
        # Fachbegriff des Nutzers, und er steht in keinem einzigen Diff.
        if self._on_add_rule is not None:
            for frage in self._varianten_fragen():
                if shown >= _ADVICE_SHOWN - 1:
                    break
                if self._variante_unterdrueckt(frage.haeufig, frage.selten):
                    continue
                shown += 1
                self._advice_rows.append(self._varianten_row(frage))

        try:
            # Mehr holen als angezeigt wird: Sonst bliebe die Karte leer, sobald die
            # drei staerksten Paare uebernommen oder weggeklickt sind — obwohl es
            # dahinter weitere echte Funde gibt.
            corrections = self.store.top_corrections(limit=_ADVICE_SCAN)
        except Exception:
            corrections = []
        for wrong, right, count in corrections:
            if shown >= _ADVICE_SHOWN:
                break
            if self._advice_suppressed(wrong, right):
                continue
            shown += 1
            if self._on_add_rule is None:
                self._advice_rows.append(self._advice_text(tr(
                    "„{falsch}“ wurde {n}× zu „{richtig}“ korrigiert.",
                    falsch=wrong, richtig=right, n=count)))
            else:
                self._advice_rows.append(self._correction_row(wrong, right, count))

        try:
            recent, previous, seen = self.store.fallback_trend()
        except Exception:
            recent, previous, seen = 0.0, 0.0, 0
        # Nur melden, wenn es genug Diktate gab UND der Anstieg deutlich ist —
        # sonst ist jede Schwankung ein Fehlalarm.
        if seen >= 5 and recent >= 0.25 and recent > previous * 1.5:
            self._advice_rows.append(self._advice_text(tr(
                "Die Fallback-Quote liegt zuletzt bei {jetzt} % (davor {davor} %) — "
                "läuft Ollama noch, und stimmt das Modell in der Konfiguration?",
                jetzt=round(recent * 100), davor=round(previous * 100))))
        self._update_advice_visibility()
