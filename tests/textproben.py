"""Erfundene Diktate für die Station Text: Tests und Ansichten nehmen dieselben."""

import datetime as dt

from fleech import gruende
from fleech.history import DictationRecord, HistoryStore
from fleech.llm.mitschnitt import KiAufruf

ROH = ("hallo zusammen äh die auswertung aus metabasis ist fertig ich schick euch die "
       "übersicht bis heute abend nein bis morgen mittag damit wir sie am donnerstag "
       "besprechen können")
TEXT = ("Hallo zusammen,\n\ndie Auswertung aus Metabasis ist fertig. Ich schicke euch die "
        "Übersicht bis morgen Mittag, damit wir sie am Donnerstag besprechen können.")

# (Minuten her, App, Format, Rohtext oder "", Text, Grund)
DIKTATE = (
    (4, "thunderbird.exe", "E-Mail", ROH, TEXT, ""),
    (29, "Notizen.exe", "Standard", "", "Rückruf beim Steuerbüro wegen der fehlenden "
     "Belege, am besten gleich Montag früh.", ""),
    (54, "Code.exe", "Coding", "", "die funktion prüft jetzt zuerst ob die datei existiert "
     "und legt sie nur dann neu an wenn das verzeichnis schreibbar ist sonst gibt es einen "
     "fehler im log und die anwendung läuft weiter", gruende.KI_FRIST),
    (79, "Notizen.exe", "Standard", "", "• Termin auf den 8. verschoben\n• Angebot kommt "
     "bis Freitag\n• Für den Aufbau fehlt noch jemand", ""),
    (104, "firefox.exe", "Standard", "", "Schreibe fünf Ideen für einen kurzen Vortrag über "
     "lokale Spracherkennung. Zielgruppe: Menschen, die so etwas noch nie benutzt haben.", ""),
    (129, "firefox.exe", "Standard", "", "Bitte denk an die Unterlagen für Montag.", ""),
    (1500, "thunderbird.exe", "E-Mail", "", "Guten Tag,\n\ndie Lieferung ist angekommen. Ein "
     "Karton fehlt, die Rechnung nennt vier.", ""),
    (1530, "Code.exe", "Coding", "", "Test für leere Eingaben ergänzen.", ""),
    (2900, "Kalender.exe", "Standard", "", "Zahnarzt am zwölften um halb neun.", ""),
)


def aufruf() -> KiAufruf:
    return KiAufruf(anbieter="ollama", modell="gemma4:e2b", system="S", eingabe="e",
                    antwort="a", fehler="", ms=520, laden_ms=9, prompt_ms=90, antwort_ms=410)


def fuelle(store: HistoryStore, anzahl: int = len(DIKTATE), ton: bool = True,
           jetzt: float | None = None) -> list[int]:
    """`anzahl` Diktate, bei mehr als der Liste oben wiederholt und immer älter."""
    import numpy as np

    jetzt = jetzt or dt.datetime.now().timestamp()
    nummern = []
    for i in range(anzahl):
        minuten, app, fmt, roh, text, grund = DIKTATE[i % len(DIKTATE)]
        her = minuten + 3000 * (i // len(DIKTATE))
        nummer = store.add(DictationRecord(
            ts=jetzt - her * 60, raw=roh or "ähm " + text.lower(), cleaned=text,
            audio_seconds=14.0, app=app, stt_ms=210, llm_ms=520, reason=grund, profile=fmt,
            title="Neue Nachricht" if fmt == "E-Mail" else "", stt_modell="large-v3-turbo",
            dropped="Vielen Dank." if i == 0 else "", ki=[aufruf()]))
        if ton and i < 3:
            store.ton.speichere(nummer, np.zeros(1600, np.float32), 16000)
        nummern.append(nummer)
    return nummern
