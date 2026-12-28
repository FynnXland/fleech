"""Ein erfundener Bestand für die Statistik: Tests und Ansichten nehmen denselben."""

import datetime as dt
import random

from fleech import gruende as g
from fleech.history import DictationRecord, HistoryStore
from fleech.llm.mitschnitt import KiAufruf

GRUENDE = (g.KI_FRIST, g.OLLAMA, g.KI_FRIST, g.UMFORMULIERT, g.SCHWANZ_OHNE_TON,
           g.mit_detail(g.SINN_GEDREHT, "Zahl 12 fehlt"), g.FREMDE_SCHRIFT, g.UEBERSPRUNGEN)
APPS = ("thunderbird.exe", "Code.exe", "firefox.exe", "Notizen.exe", "Kalender.exe")
TEXTE = (("wir nutzen kimano dafür", "Wir nutzen Kimono dafür."),
         ("der cloud-code agent baut", "Der Cloud-Code Agent baut."),
         ("der claude code agent baut", "Der Claude Code Agent baut."),
         ("ähm die unterlagen kommen am montag", "Die Unterlagen kommen am Montag."),
         ("bitte denk an den termin am donnerstag um halb neun",
          "Bitte denk an den Termin am Donnerstag um halb neun."))


def fuelle(store: HistoryStore, tage: int = 40, je_tag: int = 9, einfuegen_seit: int = 5,
           jetzt: float | None = None) -> None:
    """`tage` Tage, jeder siebte leer; das Einfügen ist erst seit `einfuegen_seit` gemessen."""
    r = random.Random(7)
    heute = dt.date.fromtimestamp(jetzt) if jetzt else dt.date.today()
    i = 0
    for her in range(tage):
        if her % 7 == 5:
            continue
        for n in range(r.randint(max(1, je_tag - 5), je_tag + 5)):
            i += 1
            ts = dt.datetime.combine(heute - dt.timedelta(days=her),
                                     dt.time(0 if not her else 8 + n % 11, n % 60)).timestamp()
            roh, text = TEXTE[i % len(TEXTE)]
            laden = 2600 if i % 53 == 0 else 9
            ki = r.randint(380, 1100) + laden + (2500 if i % 31 == 0 else 0)
            modell = "gemma3:4b-text" if her < 12 else "qwen3.5:2b"
            store.add(DictationRecord(
                ts=ts, raw=roh, cleaned=text, audio_seconds=len(text.split()) / 2.1,
                app=APPS[(i * i) % 5], profile=("Standard", "E-Mail", "", "Coding")[i % 4],
                tier=("simple", "complex", "trivial")[i % 3],
                reason=GRUENDE[(i // 23) % len(GRUENDE)] if i % 23 == 0 else "",
                status="fallback" if i % 23 == 0 else "ok", stt_ms=r.randint(150, 330),
                llm_ms=0 if i % 3 == 2 else ki, einfuegen_ms=r.randint(30, 90)
                if her < einfuegen_seit else 0,
                ki=[] if i % 3 == 2 else [KiAufruf(
                    anbieter="ollama", modell=modell, system="S", eingabe="e", antwort="a",
                    fehler="", ms=ki, laden_ms=laden)]))
