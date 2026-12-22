"""KI-Zeilen der Seite „KI & Text": wer bereinigt den Text — lokal, ein
Cloud-Anbieter oder niemand.

Seit 6.5.0 ein Baustein: Anbieter, Schluessel, Modell und Test stehen oben,
„Neuere Modelle" und die Cloud-Ausweiche unter „Mehr Optionen".

Lokal (Ollama) ist der Standard und bleibt oben in der Liste. Wer einen
Cloud-Anbieter waehlt, traegt einen eigenen API-Schluessel ein; der landet im
Schluesselbund des Systems, nie in `settings.json`. Die Seite sagt bei jeder Wahl
in einem Satz, wohin der Text geht — eine Datenschutz-Entscheidung darf nicht in
einem Tooltip versteckt sein.

Netzwerk (Modellliste, Testaufruf) laeuft im Hintergrund-Thread; Ergebnisse
kommen ueber Signale zurueck in den UI-Thread.
"""

from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ...llm import apikeys
from ...llm.providers import ANBIETER, AUS, EIGENER, OLLAMA, anbieter, modell_vorschlag, modelle_abrufen
from ...i18n import dezimal, tr
from . import ki_ausweichen
from ..theme import ERFOLG, FEHLER, FS_KLEIN, FS_TEXT, MUTED, WARNUNG

log = logging.getLogger(__name__)

_GRAU = f"color: {MUTED}; font-size: {FS_KLEIN}pt;"
_GRUEN = f"color: {ERFOLG}; font-size: {FS_KLEIN}pt;"
_ROT = f"color: {FEHLER}; font-size: {FS_KLEIN}pt;"
_GELB = f"color: {WARNUNG}; font-size: {FS_TEXT}pt;"


class _Bruecke(QObject):
    """Thread → UI. Nur dieses Objekt wird in Worker-Closures gefangen, nie die
    Seite oder das Panel (Referenzzyklus-Falle, siehe CLAUDE.md)."""

    modelle = Signal(list, str)        # (Namen, Fehlertext)
    test = Signal(bool, str)           # (ok, Meldung)
    neuheit = Signal(object)           # Befund des Modellberaters oder None


def datenschutz_satz(ident: str) -> tuple[str, str]:
    """(Satz, Stil) — wohin geht der Text bei dieser Wahl?"""
    eintrag = anbieter(ident)
    if eintrag.id == OLLAMA:
        return (tr("Alles bleibt auf diesem Rechner — kein Konto, keine Kosten."), _GRUEN)
    if eintrag.id == AUS:
        return (tr("Nur Spracherkennung: Füllwörter wie „äh“ entfernt Fleech weiterhin, "
                   "aber keine KI glättet den Text. Befehle (Safe-Word) und Formate wie "
                   "E-Mail oder KI-Prompt ruhen."), _GRAU)
    ziel = tr("deinen eigenen Server") if eintrag.id == EIGENER else tr(eintrag.name)
    return (tr("Dein diktierter Text — nicht die Tonaufnahme — wird zum Bereinigen an "
               "{ziel} gesendet und dort nach dessen Bedingungen verarbeitet. Die "
               "Kosten rechnet der Anbieter über deinen Schlüssel ab (pro Diktat "
               "meist Bruchteile eines Cents).", ziel=ziel), _GELB)


def fehlertext(exc: Exception, lokal: bool = False) -> str:
    """Netz- und HTTP-Fehler in einen Satz, der sagt, was zu tun ist.

    `lokal`: der Anbieter ist Ollama auf diesem Rechner. Dort fuehrte „Internet
    oder Adresse prüfen" in die Irre (bis 6.6.2) — das Netz ist nie schuld, fast
    immer laeuft Ollama nicht oder das Modell fehlt."""
    code = getattr(exc, "code", None)
    if lokal and code == 404:
        return tr("Dieses Modell ist in Ollama nicht installiert.")
    if lokal and (isinstance(exc, TimeoutError)
                  or isinstance(getattr(exc, "reason", None), TimeoutError)):
        # Ollama laeuft, braucht aber laenger — meist laedt es gerade das Modell.
        return tr("Ollama antwortet zu langsam, vermutlich lädt es gerade das Modell. "
                  "Gleich noch einmal versuchen.")
    if lokal and not code:
        return tr("Ollama antwortet nicht. Ollama starten und erneut versuchen.")
    if code in (401, 403):
        return tr("Schlüssel abgelehnt — bitte prüfen.")
    if code == 404:
        return tr("Adresse oder Modell nicht gefunden.")
    if code == 429:
        return tr("Kontingent erschöpft oder zu viele Anfragen.")
    if code:
        return tr("Der Dienst antwortete mit Fehler {code}.", code=code)
    return tr("Keine Verbindung — Internet oder Adresse prüfen.")


def zeilen(panel, form, mehr) -> None:
    """Anbieter samt Schluessel/Modell nach `form`; Modell-Neuheiten und die
    Cloud-Ausweiche nach `mehr`."""
    s = panel.settings
    bruecke = _Bruecke(panel)
    panel._ki_bruecke = bruecke

    box = QComboBox()
    for eintrag in ANBIETER:
        box.addItem(tr(eintrag.name), eintrag.id)
    box.setCurrentIndex(max(0, box.findData(anbieter(s.ki.anbieter).id)))
    label_w, _ = panel._row_label(
        tr("Anbieter"),
        tr("Lokal: Ollama auf diesem Rechner (empfohlen). Cloud: OpenAI, "
           "Anthropic, Google, Mistral, Groq, OpenRouter oder ein eigener "
           "OpenAI-kompatibler Server. „Ohne KI“: nur Spracherkennung."))
    form.addRow(label_w, box)

    satz = QLabel("")
    satz.setWordWrap(True)
    form.addRow("", satz)

    schluessel_w, schluessel_feld, schluessel_status = _schluessel_zeile(panel)
    form.addRow(panel._row_label(
        tr("API-Schlüssel"),
        tr("Wird im Schlüsselbund des Systems abgelegt (Windows: "
           "Anmeldeinformationsverwaltung), nie in einer Datei."))[0],
        schluessel_w)

    adresse = QLineEdit(s.ki.adresse)
    adresse.setPlaceholderText("http://127.0.0.1:1234/v1")
    form.addRow(panel._row_label(
        tr("Server-Adresse"),
        tr("Basis-Adresse eines OpenAI-kompatiblen Servers "
           "(LM Studio, vLLM, llama.cpp …), meist mit /v1 am Ende."))[0],
        adresse)

    modell_w, modell_box, modell_status = _modell_zeile(panel, bruecke)
    form.addRow(panel._row_label(
        tr("Modell"),
        tr("Leer = Vorschlag des Anbieters. „Liste laden“ fragt den Anbieter, "
           "welche Modelle dein Schlüssel nutzen darf."))[0], modell_w)

    test_w, test_status = _test_zeile(panel, bruecke)
    form.addRow("", test_w)

    neu_w, neu_zeigen = _neuheiten_zeile(panel, bruecke)
    mehr.addRow(panel._row_label(
        tr("Neuere Modelle"),
        tr("Einmal pro Woche fragt Fleech nach: beim Cloud-Anbieter "
           "die Modellliste, für lokal die Ollama-Registry und den "
           "Modellkatalog auf GitHub. Vorgeschlagen wird nur — "
           "umgestellt wird nie von selbst."))[0], neu_w)

    ausweiche_sichtbar = ki_ausweichen.build(panel, mehr, panel)

    def aktuell():
        return anbieter(box.currentData())

    def anzeigen():
        eintrag = aktuell()
        text, stil = datenschutz_satz(eintrag.id)
        satz.setText(text)
        satz.setStyleSheet(stil)
        form.setRowVisible(schluessel_w, eintrag.id not in (OLLAMA, AUS))
        form.setRowVisible(adresse, eintrag.id == EIGENER)
        form.setRowVisible(modell_w, eintrag.id != AUS)
        form.setRowVisible(test_w, eintrag.id != AUS)
        schluessel_feld.clear()
        _zeige_schluessel_stand(eintrag, schluessel_status)
        modell_box.blockSignals(True)
        modell_box.clear()
        if s.ki.modell:
            modell_box.addItem(s.ki.modell)
        modell_box.setEditText(s.ki.modell)
        modell_box.lineEdit().setPlaceholderText(eintrag.modell or tr("Modellname"))
        modell_box.blockSignals(False)
        modell_status.setText("")
        test_status.setText("")
        mehr.setRowVisible(neu_w, eintrag.id not in (AUS, EIGENER))
        neu_zeigen()
        ausweiche_sichtbar(eintrag.id == OLLAMA)

    def anbieter_gewechselt(_index):
        s.ki.anbieter = aktuell().id
        s.ki.modell = ""                      # Modellnamen gelten je Anbieter
        s.ki.hinweis_modell = s.ki.hinweis_text = ""   # galt dem alten Anbieter
        anzeigen()
        panel._changed("ki")

    def schluessel_gesetzt():
        eintrag = aktuell()
        neu = schluessel_feld.text().strip()
        if not neu:
            return
        if not apikeys.speichere(eintrag.id, neu):
            schluessel_status.setText(tr(
                "Kein Schlüsselbund verfügbar — bitte die Umgebungsvariable "
                "{name} setzen.",
                name=eintrag.umgebung or 'FLEECH_' + eintrag.id.upper() + '_API_KEY'))
            schluessel_status.setStyleSheet(_ROT)
            return
        schluessel_feld.clear()
        _zeige_schluessel_stand(eintrag, schluessel_status)
        panel._changed("ki")

    def adresse_gesetzt():
        s.ki.adresse = adresse.text().strip()
        panel._changed("ki")

    def modell_gesetzt():
        wert = modell_box.currentText().strip()
        if wert != s.ki.modell:
            s.ki.modell = wert
            panel._changed("ki")

    def modelle_da(namen, fehler):
        if fehler:
            modell_status.setText(fehler)
            modell_status.setStyleSheet(_ROT)
            return
        if not namen:
            modell_status.setText(tr("Der Anbieter nannte keine Modelle."))
            modell_status.setStyleSheet(_GRAU)
            return
        vorher = modell_box.currentText().strip()
        modell_box.blockSignals(True)
        modell_box.clear()
        modell_box.addItems(namen)
        wahl = vorher if vorher in namen else modell_vorschlag(aktuell(), namen)
        modell_box.setEditText(wahl)
        modell_box.blockSignals(False)
        modell_status.setText(tr("{n} Modelle verfügbar.", n=len(namen)))
        modell_status.setStyleSheet(_GRUEN)
        modell_gesetzt()

    def modell_uebernommen():
        modell_box.blockSignals(True)
        if modell_box.findText(s.ki.modell) < 0:
            modell_box.addItem(s.ki.modell)
        modell_box.setEditText(s.ki.modell)
        modell_box.blockSignals(False)

    panel._ki_modell_uebernommen = modell_uebernommen

    def test_da(ok, meldung):
        test_status.setText(meldung)
        test_status.setStyleSheet(_GRUEN if ok else _ROT)

    box.currentIndexChanged.connect(anbieter_gewechselt)
    schluessel_feld.editingFinished.connect(schluessel_gesetzt)
    adresse.editingFinished.connect(adresse_gesetzt)
    modell_box.lineEdit().editingFinished.connect(modell_gesetzt)
    modell_box.activated.connect(lambda _i: modell_gesetzt())
    bruecke.modelle.connect(modelle_da)
    bruecke.test.connect(test_da)
    anzeigen()


def _zeige_schluessel_stand(eintrag, status: QLabel) -> None:
    vorhanden = apikeys.lies(eintrag.id) if eintrag.braucht_schluessel else ""
    if vorhanden:
        status.setText(tr("Gespeichert ({maske}).", maske=apikeys.maskiert(vorhanden)))
        status.setStyleSheet(_GRUEN)
    elif eintrag.schluessel_url:
        status.setText(tr('Noch kein Schlüssel. <a href="{url}">'
                          'Schlüssel bei {name} anlegen</a>',
                          url=eintrag.schluessel_url, name=tr(eintrag.name)))
        status.setStyleSheet(_GRAU)
    else:
        status.setText(tr("Optional — nur, wenn dein Server einen verlangt."))
        status.setStyleSheet(_GRAU)


def _schluessel_zeile(panel):
    w = QWidget()
    spalte = QHBoxLayout(w)
    spalte.setContentsMargins(0, 0, 0, 0)
    feld = QLineEdit()
    feld.setEchoMode(QLineEdit.Password)
    feld.setPlaceholderText(tr("Schlüssel einfügen und Enter drücken"))
    status = QLabel("")
    status.setTextFormat(Qt.RichText)
    status.setOpenExternalLinks(True)
    status.setWordWrap(True)
    spalte.addWidget(feld, 1)
    spalte.addWidget(status, 1)
    return w, feld, status


def _modell_zeile(panel, bruecke):
    w = QWidget()
    spalte = QHBoxLayout(w)
    spalte.setContentsMargins(0, 0, 0, 0)
    box = QComboBox()
    box.setEditable(True)
    knopf = QPushButton(tr("Liste laden"))
    status = QLabel("")
    status.setStyleSheet(_GRAU)
    spalte.addWidget(box, 2)
    spalte.addWidget(knopf)
    spalte.addWidget(status, 1)
    ki = panel.settings.ki

    def laden():
        eintrag = anbieter(ki.anbieter)
        adresse = ki.adresse
        knopf.setEnabled(False)   # bis die Antwort da ist — kein Doppelauftrag
        status.setText(tr("Frage den Anbieter …"))
        status.setStyleSheet(_GRAU)

        def arbeite():
            try:
                namen = modelle_abrufen(eintrag, apikeys.lies(eintrag.id), adresse)
                bruecke.modelle.emit(namen, "")
            except Exception as exc:
                log.info("Modellliste von %s nicht abrufbar: %s", eintrag.id, exc)
                bruecke.modelle.emit([], fehlertext(exc, lokal=eintrag.id == OLLAMA))

        threading.Thread(target=arbeite, daemon=True, name="fleech-ki-modelle").start()

    knopf.clicked.connect(laden)
    bruecke.modelle.connect(lambda _namen, _fehler: knopf.setEnabled(True))
    return w, box, status


def _test_zeile(panel, bruecke):
    w = QWidget()
    spalte = QHBoxLayout(w)
    spalte.setContentsMargins(0, 0, 0, 0)
    knopf = QPushButton(tr("Verbindung testen"))
    status = QLabel("")
    status.setWordWrap(True)
    spalte.addWidget(knopf)
    spalte.addWidget(status, 1)
    settings = panel.settings

    def testen():
        lokal = anbieter(settings.ki.anbieter).id == OLLAMA
        from ...config import load_config
        from ...llm import ChatClient

        try:
            konfig = load_config()
            settings.apply_to(konfig)
            endpunkt = konfig.llm_cleanup
        except Exception:
            # Etwa eine kaputte config.yaml. Kommt hier kein Satz, stuende der
            # Knopf ohne Rueckmeldung da (und gesperrt, wenn er es vorher schon waere).
            log.exception("KI-Test: Konfiguration nicht lesbar.")
            status.setText(tr("Die Konfiguration ließ sich nicht lesen (Details im Protokoll)."))
            status.setStyleSheet(_ROT)
            return
        # Erst jetzt sperren: Ab hier kommt die Antwort sicher ueber die Bruecke.
        knopf.setEnabled(False)
        status.setText(tr("Teste …"))
        status.setStyleSheet(_GRAU)

        def arbeite():
            t0 = time.perf_counter()
            try:
                antwort = ChatClient(endpunkt).complete(
                    "Antworte nur mit dem Wort OK.", "Test")
                dauer = time.perf_counter() - t0
                bruecke.test.emit(bool(antwort.strip()),
                                  tr("Verbunden — {modell} antwortete in {sekunden} s.",
                                     modell=endpunkt.model, sekunden=dezimal(dauer, 1))
                                  if antwort.strip()
                                  else tr("Leere Antwort erhalten."))
            except Exception as exc:
                log.info("KI-Test fehlgeschlagen (%s): %s", endpunkt.provider, exc)
                bruecke.test.emit(False, fehlertext(exc, lokal=lokal))

        threading.Thread(target=arbeite, daemon=True, name="fleech-ki-test").start()

    knopf.clicked.connect(testen)
    bruecke.test.connect(lambda _ok, _meldung: knopf.setEnabled(True))
    return w, status


def _neuheiten_zeile(panel, bruecke):
    """Offener Vorschlag des Modellberaters — plus Schalter und „Jetzt prüfen".

    Gefangen wird nur das Settings-Dataclass und die Bruecke, nie das Panel
    (Referenzzyklus-Falle); das Panel wird ueber `panel._changed` erreicht, das
    ohnehin eine gebundene Methode ist."""
    ki = panel.settings.ki
    w = QWidget()
    spalte = QVBoxLayout(w)
    spalte.setContentsMargins(0, 0, 0, 0)
    spalte.setSpacing(4)
    vorschlag = QLabel("")
    vorschlag.setWordWrap(True)
    vorschlag.setStyleSheet(_GELB)
    knoepfe = QHBoxLayout()
    uebernehmen = QPushButton(tr("Übernehmen"))
    ausblenden = QPushButton(tr("Nicht mehr zeigen"))
    knoepfe.addWidget(uebernehmen)
    knoepfe.addWidget(ausblenden)
    knoepfe.addStretch(1)
    spalte.addWidget(vorschlag)
    spalte.addLayout(knoepfe)
    reihe = QHBoxLayout()
    schalter = QCheckBox(tr("Wöchentlich nachsehen"))
    schalter.setChecked(bool(ki.modelle_pruefen))
    jetzt = QPushButton(tr("Jetzt prüfen"))
    status = QLabel("")
    status.setStyleSheet(_GRAU)
    status.setWordWrap(True)
    reihe.addWidget(schalter)
    reihe.addWidget(jetzt)
    reihe.addWidget(status, 1)
    spalte.addLayout(reihe)
    changed = panel._changed

    def zeigen():
        offen = bool(ki.hinweis_modell)
        vorschlag.setText(ki.hinweis_text or tr("Neueres Modell: {modell}", modell=ki.hinweis_modell))
        for teil in (vorschlag, uebernehmen, ausblenden):
            teil.setVisible(offen)

    def uebernimm():
        ki.modell = ki.hinweis_modell
        ki.hinweis_modell = ki.hinweis_text = ""
        zeigen()
        status.setText(tr("Umgestellt auf {modell}.", modell=ki.modell))
        status.setStyleSheet(_GRUEN)
        rueckruf = getattr(panel, "_ki_modell_uebernommen", None)
        if rueckruf is not None:
            rueckruf()
        changed("ki")

    def blende_aus():
        if ki.hinweis_modell and ki.hinweis_modell not in ki.ignoriert:
            ki.ignoriert.append(ki.hinweis_modell)
        ki.hinweis_modell = ki.hinweis_text = ""
        zeigen()
        changed("general")

    def schalten(an):
        ki.modelle_pruefen = bool(an)
        changed("general")

    def pruefen():
        status.setText(tr("Frage nach …"))
        status.setStyleSheet(_GRAU)
        from ...config import load_config

        konfig = load_config()
        panel.settings.apply_to(konfig)
        anbieter_id, modell, adresse = ki.anbieter, konfig.llm_cleanup.model, ki.adresse

        def arbeite():
            befund = None
            try:
                from ...llm import modellberater as berater
                from ...platformpaths import user_data_dir

                daten = berater.katalog(user_data_dir(), netz=True)
                befund = berater.pruefe(anbieter_id, modell, apikeys.lies(anbieter_id),
                                        adresse, daten)
            except Exception:
                log.info("Modellpruefung von Hand fehlgeschlagen.", exc_info=True)
            bruecke.neuheit.emit(befund)

        threading.Thread(target=arbeite, daemon=True, name="fleech-ki-neuheit").start()

    def befund_da(befund):
        import datetime

        ki.geprueft_am = datetime.date.today().isoformat()
        if befund is None:
            ki.hinweis_modell = ki.hinweis_text = ""
            status.setText(tr("Nichts Neueres gefunden — deine Wahl ist aktuell."))
            status.setStyleSheet(_GRUEN)
        else:
            ki.hinweis_modell, ki.hinweis_text = befund.neuer, befund.grund
            status.setText("")
        zeigen()
        changed("general")

    uebernehmen.clicked.connect(uebernimm)
    ausblenden.clicked.connect(blende_aus)
    schalter.toggled.connect(schalten)
    jetzt.clicked.connect(pruefen)
    bruecke.neuheit.connect(befund_da)
    zeigen()
    return w, zeigen
