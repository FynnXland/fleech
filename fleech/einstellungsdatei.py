"""Die Einstellungsdatei auf der Platte: atomar schreiben, sicher lesen, ehrlich
melden.

Bis 6.6.2 stand das in `usersettings.py` als Rumpf von `UserSettings.save()`.
Herausgeloest, als `save()` zusaetzlich sagen musste, OB es gespeichert hat (der
Einstellungs-Fuss zeigte „Gespeichert ✓" auch nach einem Fehlschlag) —
`usersettings.py` bleibt die Feldablage und reicht die Namen weiter.

Kennt keine Felder: Was gespeichert wird, liefert `dataclasses.asdict` des
uebergebenen Objekts.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import asdict
from pathlib import Path

from . import einstellungssicherung, tresor
from .settingsheilung import umfang

log = logging.getLogger(__name__)

# Ein Schloss fuer ALLE Speichervorgaenge dieses Prozesses (Befund D-2): `save()`
# laeuft nicht nur aus dem GUI-Thread, sondern auch aus dem Pipeline-Worker (die
# Woerterbuch-Zaehlung am Ende jedes Diktats). Ohne Schloss schreiben zwei Threads
# in dieselbe Nebendatei und `os.replace` schiebt ein Gemisch aus beiden Fassungen
# an die Stelle der Einstellungen — nachgestellt: 6 % der Kollisionen hinterliessen
# eine unlesbare settings.json.
_SAVE_LOCK = threading.Lock()

# Der Grund, an dem der letzte Speichervorgang scheiterte (None = er gelang). Die
# Oberflaeche braucht ihn fuer eine ehrliche Meldung: Bis 6.6.2 zeigte der
# Einstellungs-Fuss „Gespeichert ✓" auch dann, wenn `save()` den Fehler nur ins
# Log geschrieben hatte — beim naechsten Start waere die Aenderung weg gewesen.
_LETZTER_FEHLER: Exception | None = None


def letzter_speicherfehler() -> Exception | None:
    """Woran der letzte Speichervorgang scheiterte — None, wenn er gelang."""
    return _LETZTER_FEHLER


def backup_pfad(path: Path) -> Path:
    """Die letzte gute Fassung — liegt neben der Datei, nicht in einem Unterordner:
    Wer sie von Hand zurueckholen will, soll sie sehen, ohne zu suchen."""
    return path.with_name(path.name + ".bak")


def lies_json(path: Path):
    """JSON lesen. None = nicht da, leer oder unbrauchbar (kein Dict).

    Die Leer-Pruefung ist der Kern: Eine auf 0 Byte gekuerzte Datei ist genau das,
    was ein abgebrochener Schreibvorgang hinterlaesst, und `json.loads("")` wirft —
    beides muss denselben Weg gehen, naemlich zur Sicherung. Seit 6.3.0 liegt die
    Datei verschluesselt (`tresor`); ein Klartext von frueher wird weiter gelesen.
    """
    try:
        if not path.is_file():
            return None
        roh = tresor.oeffne(path.read_bytes(), tresor.EINSTELLUNGEN).decode("utf-8").strip()
        if not roh:
            return None
        data = json.loads(roh)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def schreibe(settings, path: Path) -> bool:
    """Atomar speichern, mit Sicherung der letzten guten Fassung — und unter
    einem prozessweiten Schloss, weil mehrere Threads speichern.

    Frueher: `path.write_text(...)`. Das kuerzt die Datei auf 0 und schreibt neu
    — wird der Prozess in genau diesem Moment beendet (hartes Kill beim Update,
    Absturz, Stromausfall), bleibt eine leere oder halbe Datei zurueck. Beim
    naechsten Start hiess das: alles auf Vorgaben. Genau
    das ist mehrfach passiert, weil `settings.save()` an ueber einem Dutzend
    Stellen laeuft (Fensterposition, Profilwechsel, Hotkeys …) — die Chance,
    ausgerechnet dabei getroffen zu werden, ist ueber den Tag nicht klein.

    Jetzt: erst vollstaendig in eine Nebendatei schreiben, auf die Platte
    zwingen (`fsync` — ohne das steht der Inhalt nur im Cache und ein
    Stromausfall liefert eine Datei voller Nullen), dann `os.replace`. Das ist
    auf NTFS wie auf ext4 atomar: Es gibt nur die alte ODER die neue Fassung,
    nie etwas dazwischen.

    Drei Ergaenzungen aus Befund D-2, alle gegen dasselbe Bild — zwei Threads
    gleichzeitig im Schreibpfad:
    * `_SAVE_LOCK` um Serialisieren, Schreiben und `os.replace`;
    * die Nebendatei traegt Prozess- und Thread-Kennung im Namen, damit sich
      zwei Schreiber nie dieselbe teilen (das war die Quelle des Gemischs);
    * die `.bak` entsteht nur aus einer Fassung, die sich als JSON lesen laesst.
      Sonst machte der naechste Speichervorgang eine kaputte Datei zur
      „letzten guten Fassung" und die Rettung war mit ihr weg.

    Was der Docstring frueher zu viel versprach: Eine bewusst oder versehentlich
    auf VORGABEN gesetzte Datei ist syntaktisch in Ordnung — dagegen hilft nicht
    dieser Weg hier, sondern die Erkennung in `UserSettings.load()`.

    Gibt zurueck, ob die neue Fassung auf der Platte steht; den Grund eines
    Fehlschlags nennt danach `letzter_speicherfehler()`.
    """
    global _LETZTER_FEHLER
    with _SAVE_LOCK:
        try:
            inhalt = json.dumps(asdict(settings), indent=2, ensure_ascii=False)
        except Exception as fehler:
            log.exception("Einstellungen liessen sich nicht serialisieren — "
                          "nichts geschrieben.")
            _LETZTER_FEHLER = fehler
            return False
        gelungen = False
        tmp = path.with_name(
            f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Sicherung der bisherigen Fassung, BEVOR sie ersetzt wird. Sie ist
            # die Rettung fuer den Fall, dass die neue Datei kaputt geht.
            if lies_json(path) is not None:
                try:
                    backup_pfad(path).write_bytes(path.read_bytes())
                except Exception:
                    log.debug("Sicherung der Einstellungen fehlgeschlagen.",
                              exc_info=True)
            with open(tmp, "wb") as f:
                f.write(tresor.schuetze(inhalt.encode("utf-8"), tresor.EINSTELLUNGEN))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            # Ab hier steht die neue Fassung. Was danach scheitert (die
            # Sicherungs-Buchfuehrung), macht das Speichern nicht ungeschehen.
            gelungen = True
            _LETZTER_FEHLER = None
            einstellungssicherung.melde_schreibvorgang(path, umfang(settings))
        except Exception as fehler:
            if gelungen:
                log.exception("Einstellungen gespeichert, Sicherungsvermerk "
                              "fehlgeschlagen: %s", path)
            else:
                log.exception("Einstellungen konnten nicht gespeichert werden: %s",
                              path)
                _LETZTER_FEHLER = fehler
        finally:
            # Nach `os.replace` ist die Nebendatei weg; nach einem Fehler liegt
            # sie noch da und hat nichts verloren zu suchen. Scheitert selbst
            # das Aufraeumen, ist das kein Grund, den Speichervorgang als
            # gescheitert zu melden — die Einstellungen stehen bereits.
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
            except Exception:
                log.debug("Nebendatei %s nicht aufraeumbar.", tmp, exc_info=True)
    return gelungen
