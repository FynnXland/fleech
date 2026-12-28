"""Echte Sätze der Station Stimme als Probe für den Baustein Satz.

Eigene Fassung statt der echten Station (`test_weg_stimme.py`): Der Baustein soll sich
prüfen lassen, ohne dass eine umformulierte Einstellung diese Tests bricht.
"""

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

import fleech.i18n as i18n
from fleech.hotkey import HotkeySpec
from fleech.i18n import tr
from fleech.ui.theme import BG, FS_WORT, TEXT
from fleech.ui.weg.ausserdem import Ausserdem
from fleech.ui.weg.haken import HakenSatz, HakenWort
from fleech.ui.weg.satz import Satz
from fleech.ui.weg.wort import Auswahl, Regler, Taste

EN = {
    "Taste": "Key", "Mikrofon": "Microphone", "Während du sprichst": "While you speak",
    "Zum Diktieren {taste} {modus}.": "To dictate, {modus} {taste}.",
    "Pause und weiter mit {pause}.": "Pause and resume with {pause}.",
    "Beim Anstupsen endet das Diktat nach {stille} Stille.":
        "When you tap once, the dictation ends after {stille} of silence.",
    "Pause, Sprechpause": "pausing, silence before it ends",
    "Fleech hört auf {mikro}.": "Fleech listens to {mikro}.",
    "Nie benutzen: {sperre}.": "Never use: {sperre}.",
    "Die Pegelanzeige reagiert zu {pegel}.": "The level meter responds at {pegel}.",
    "gesperrte Geräte, Pegel": "blocked devices, level",
    "Andere Apps werden {fokus}, auf {rest}.": "Other apps are {fokus}, down to {rest}.",
    "Andere Apps bleiben {fokus}.": "Other apps stay {fokus}.",
    "Die Pille erscheint {pille}, am Bildschirmrand {ort}, Größe {groesse}. Stört sie beim "
    "Diktieren, zieh sie beiseite: Danach ist sie wieder hier.":
        "The pill appears {pille}, at the {ort} edge of the screen, size {groesse}. If it is in "
        "the way while dictating, drag it aside: it returns here afterwards.",
    "Töne spielen, {laut} laut, Klang {klang}.":
        "Play sounds at {laut} volume, with a {klang} tone.",
    "Die Pille folgt dem Bildschirm mit der Maus.":
        "The pill follows the screen your mouse is on.",
    "Zu hören bei: {start} {stopp} {ein} {fehler}": "Play a sound for: {start} {stopp} {ein} {fehler}",
    "Verschieben, Deckkraft, Abstand, Durchklicken, einzelne Töne":
        "moving it, opacity, distance, click-through, individual sounds",
    "Diktiertaste": "Dictation key", "Bedienart": "Mode", "Pausentaste": "Pause key",
    "Sprechpause bis Ende": "Silence before it ends", "Gesperrte Geräte": "Blocked devices",
    "Empfindlichkeit der Pegelanzeige": "Level meter sensitivity",
    "Andere Apps beim Sprechen": "Other apps while speaking",
    "Restlautstärke anderer Apps": "Remaining volume of other apps",
    "Sichtbarkeit der Pille": "Pill visibility", "Position der Pille": "Pill position",
    "Größe der Pille": "Pill size", "Lautstärke der Töne": "Sound volume", "Klangstil": "Sound style",
    "halten": "hold", "umschalten": "tap to toggle", "anstupsen": "tap once",
    "So lange, wie du sprichst": "As long as you speak",
    "Antippen startet, noch einmal beendet": "Tap to start, tap again to end",
    "Antippen startet, Stille beendet": "Tap to start, silence ends it",
    "{s} Sekunden": "{s} seconds", "keins": "none",
    "leiser": "turned down", "stark abgesenkt": "turned far down", "unverändert": "unchanged",
    "nur beim Diktieren": "only while dictating", "immer": "always",
    "kurz nach jeder Bewegung": "briefly after each change", "nie": "never",
    "rechts": "right", "links": "left", "oben": "top", "unten": "bottom",
    "klein": "small", "normal": "normal", "groß": "large",
    "warm": "warm", "hell": "bright", "knapp": "short",
    "Start": "Start", "Stopp": "Stop", "Eingefügt": "Inserted", "Fehler": "Error",
    "Pille bearbeiten": "Edit pill", "Position zurücksetzen": "Reset position",
    "Diktat": "Dictation",
}

LANGES_MIKROFON = "Mikrofonarray (Beispielhersteller High Definition Audio Device)"


def setze_sprache(sprache: str) -> None:
    i18n.setze(sprache)
    if sprache == "en":
        i18n._katalog.update({k: v for k, v in EN.items() if k not in i18n._katalog})


def sekunden(halbe: int) -> str:
    return tr("{s} Sekunden", s=i18n.dezimal(halbe / 2) if halbe % 2 else halbe // 2)


def titel(text: str) -> QLabel:
    t = QLabel(text)
    t.setIndent(0)
    t.setStyleSheet(f"color: {TEXT}; font-size: {FS_WORT}pt; font-weight: 600;"
                    " margin-top: 18px;")
    return t


class Station(QWidget):
    """Drei Gruppen wie rechts an der Station Stimme im Entwurf."""

    def __init__(self, mikrofon: str = "Tischmikrofon USB"):
        super().__init__()
        self.setObjectName("station")
        self.setStyleSheet(f"QWidget#station {{ background: {BG}; }}")
        t = tr
        self.taste = Taste(t("Diktiertaste"), HotkeySpec.parse("f9"))
        self.modus = Auswahl(t("Bedienart"), [
            ("hold", t("halten"), t("So lange, wie du sprichst")),
            ("toggle", t("umschalten"), t("Antippen startet, noch einmal beendet")),
            ("nudge", t("anstupsen"), t("Antippen startet, Stille beendet"))], "hold")
        self.pause = Taste(t("Pausentaste"), HotkeySpec.parse("ctrl+alt+space"))
        self.stille = Regler(t("Sprechpause bis Ende"), 4, 2, 8, als_text=sekunden)
        self.mikro = Auswahl(t("Mikrofon"), [(mikrofon, mikrofon), ("Headset", "Headset")], mikrofon)
        self.sperre = Auswahl(t("Gesperrte Geräte"), [("", t("keins")), ("Webcam", "Webcam")], "")
        self.pegel = Regler(t("Empfindlichkeit der Pegelanzeige"), 100, 20, 300)
        self.fokus = Auswahl(t("Andere Apps beim Sprechen"), [
            ("soft_duck", t("leiser")), ("hard_focus", t("stark abgesenkt")),
            ("pure_mic", t("unverändert"))], "soft_duck")
        self.rest = Regler(t("Restlautstärke anderer Apps"), 25, 0, 100)
        self.pille = Auswahl(t("Sichtbarkeit der Pille"), [
            ("during_activity", t("nur beim Diktieren")), ("always", t("immer")),
            ("auto_hide", t("kurz nach jeder Bewegung")), ("off", t("nie"))], "during_activity")
        self.ort = Auswahl(t("Position der Pille"), [
            (x, t(x)) for x in ("rechts", "links", "oben", "unten")], "rechts")
        self.groesse = Auswahl(t("Größe der Pille"), [
            (x, t(x)) for x in ("klein", "normal", "groß")], "normal")
        self.laut = Regler(t("Lautstärke der Töne"), 40, 0, 100)
        self.klang = Auswahl(t("Klangstil"), [(x, t(x)) for x in ("warm", "hell", "knapp")], "warm")
        self.toene = HakenSatz(t("Töne spielen, {laut} laut, Klang {klang}."), True,
                               {"laut": self.laut, "klang": self.klang})
        self.satz_taste = Satz(t("Zum Diktieren {taste} {modus}."),
                               {"modus": self.modus, "taste": self.taste})
        self.satz_fokus = Satz(t("Andere Apps werden {fokus}, auf {rest}."),
                               {"fokus": self.fokus, "rest": self.rest})
        self.satz_pille = Satz(
            t("Die Pille erscheint {pille}, am Bildschirmrand {ort}, Größe {groesse}. Stört sie beim "
              "Diktieren, zieh sie beiseite: Danach ist sie wieder hier."),
            {"pille": self.pille, "ort": self.ort, "groesse": self.groesse})
        self.mehr = [
            Ausserdem(t("Pause, Sprechpause"), [
                Satz(t("Pause und weiter mit {pause}."), {"pause": self.pause}),
                Satz(t("Beim Anstupsen endet das Diktat nach {stille} Stille."),
                     {"stille": self.stille})]),
            Ausserdem(t("gesperrte Geräte, Pegel"), [
                Satz(t("Nie benutzen: {sperre}."), {"sperre": self.sperre}),
                Satz(t("Die Pegelanzeige reagiert zu {pegel}."), {"pegel": self.pegel})]),
            Ausserdem(t("Verschieben, Deckkraft, Abstand, Durchklicken, einzelne Töne"), [
                HakenSatz(t("Die Pille folgt dem Bildschirm mit der Maus."), True),
                Satz(t("Zu hören bei: {start} {stopp} {ein} {fehler}"), {
                    "start": HakenWort(t("Start"), True), "stopp": HakenWort(t("Stopp"), True),
                    "ein": HakenWort(t("Eingefügt"), False), "fehler": HakenWort(t("Fehler"), True)}),
                Satz("{bearbeiten} {zurueck}", {
                    "bearbeiten": QPushButton(t("Pille bearbeiten")),
                    "zurueck": QPushButton(t("Position zurücksetzen"))})]),
        ]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 16)
        lay.setSpacing(0)
        for w in (titel(t("Taste")), self.satz_taste, self.mehr[0],
                  titel(t("Mikrofon")), Satz(t("Fleech hört auf {mikro}."), {"mikro": self.mikro}),
                  self.mehr[1], titel(t("Während du sprichst")), self.satz_fokus, self.satz_pille,
                  self.toene, self.mehr[2]):
            lay.addWidget(w)
        lay.addStretch(1)
