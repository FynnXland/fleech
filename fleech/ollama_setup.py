"""Ollama beim Erststart erkennen und — auf Wunsch — selbst installieren.

Fleech braucht einen laufenden Ollama-Dienst. Wer die App weitergibt, kann nicht
voraussetzen, dass der Empfaenger weiss, was das ist. Dieses Modul beantwortet
deshalb drei Fragen und bietet fuer jede einen Weg an:

    1. Laeuft Ollama?          → `service_running()`, sonst `starte()`
    2. Ist es installiert?     → `programm()` / `binary_present()`
    3. Kann Fleech es holen?   → `install_available()` / `install()` / `aktualisiere()`

Unter Windows uebernimmt `winget` (auf Windows 11 vorinstalliert, Paket
`Ollama.Ollama`) die Installation. Unter Linux gibt es kein vergleichbar
einheitliches Verfahren — dort wird ehrlich der offizielle Befehl genannt, statt
ein Skript aus dem Netz ohne Rueckfrage auszufuehren.

WICHTIG: Installiert wird NIE von allein. `install()` laeuft nur, wenn der Nutzer
in der Einfuehrung oder im Ollama-Fenster ausdruecklich darauf klickt — eine Softwareinstallation ist
keine Nebenwirkung eines Programmstarts. Ein INSTALLIERTES Ollama startet Fleech dagegen
selbst (`starte`): Wer die lokale KI gewaehlt hat, will sie auch laufen haben.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .i18n import tr

log = logging.getLogger(__name__)

WINGET_PAKET = "Ollama.Ollama"
_KEIN_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Der offizielle Weg fuer Linux — wird ANGEZEIGT, nicht ausgefuehrt.
LINUX_BEFEHL = "curl -fsSL https://ollama.com/install.sh | sh"
DOWNLOAD_SEITE = "https://ollama.com/download"


def _frage_dienst(base_url: str, timeout: float) -> bool | None:
    """True = antwortet, False = niemand da, None = da, aber zu beschaeftigt."""
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3].rstrip("/")
    try:
        with urllib.request.urlopen(f"{root}/api/tags", timeout=timeout) as antwort:
            return antwort.status == 200
    except TimeoutError:
        return None
    except urllib.error.HTTPError:
        return None
    except urllib.error.URLError as exc:
        return None if isinstance(exc.reason, TimeoutError) else False
    except Exception:
        return False


def service_running(base_url: str = "http://127.0.0.1:11434", timeout: float = 3.0) -> bool:
    """Antwortet der Dienst? Das ist die einzige Frage, die wirklich zaehlt."""
    return _frage_dienst(base_url, timeout) is True


def dienst_weg(base_url: str = "http://127.0.0.1:11434", timeout: float = 5.0) -> bool:
    """Ist wirklich niemand da? Ein Ollama, das unter Last zu langsam antwortet, zaehlt
    nicht: Es ist weder zu starten noch neu zu installieren."""
    return _frage_dienst(base_url, timeout) is False


def _uebliche_orte() -> list:
    if sys.platform == "win32":
        return [Path(wurzel) / unter / "ollama.exe" for wurzel, unter in (
            (os.environ.get("LOCALAPPDATA", ""), "Programs/Ollama"),
            (os.environ.get("ProgramFiles", ""), "Ollama")) if wurzel]
    return [Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]


def programm() -> Path | None:
    """Wo Ollama liegt; None = nicht installiert.

    Nicht nur ueber PATH: Den liest ein Prozess beim Start. Wurde Ollama danach
    installiert, faende das laufende Fleech es sonst bis zum Neustart nicht."""
    gefunden = shutil.which("ollama")
    if gefunden:
        return Path(gefunden)
    return next((ort for ort in _uebliche_orte() if ort.is_file()), None)


def binary_present() -> bool:
    """Ist Ollama installiert, laeuft aber (noch) nicht?

    Der Unterschied ist fuer die Anzeige wichtig: „starte es" ist eine andere
    Anweisung als „installiere es".
    """
    return programm() is not None


def _startbefehl(exe: Path) -> list:
    """Unter Windows das Programm im Infobereich, wie nach der Anmeldung — ohne dass sein
    Fenster aufgeht. Dort sieht der Nutzer es und kann es wieder beenden."""
    app = exe.with_name("ollama app.exe")
    return [str(app), "--hide"] if app.is_file() else [str(exe), "serve"]


def _saubere_umgebung() -> dict:
    """Ohne Fleechs eigene NVIDIA-Ordner im PATH (`stt/faster_whisper_stt.py`): Ollama
    bringt seine Bibliotheken selbst mit und soll nicht unsere laden."""
    umgebung = dict(os.environ)
    teile = umgebung.get("PATH", "").split(os.pathsep)
    umgebung["PATH"] = os.pathsep.join(
        t for t in teile if Path(t).parent.parent.name.lower() != "nvidia")
    return umgebung


def starte(base_url: str = "http://127.0.0.1:11434", warte: float = 25.0) -> bool:
    """Ein installiertes Ollama starten und warten, bis es antwortet. Blockiert."""
    exe = programm()
    if exe is None:
        return False
    try:
        flags = _KEIN_FENSTER | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(_startbefehl(exe), cwd=str(exe.parent), env=_saubere_umgebung(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags,
                         start_new_session=sys.platform != "win32")
    except Exception:
        log.exception("Ollama liess sich nicht starten.")
        return False
    log.info("Ollama lief nicht — gestartet.")
    return warte_auf_dienst(base_url, warte)


def warte_auf_dienst(base_url: str, sekunden: float, abbruch=None) -> bool:
    ende = time.monotonic() + sekunden
    while True:
        if service_running(base_url, timeout=2.0):
            return True
        if time.monotonic() >= ende or (abbruch is not None and abbruch.is_set()):
            return False
        time.sleep(0.5)


def zu_alt(fehler: str) -> bool:
    """Lehnt die Modell-Bibliothek den Download ab, weil dieses Ollama das Modell noch
    nicht kennt? („… requires a newer version of Ollama …")"""
    return "newer version" in str(fehler or "").lower()


def install_available() -> bool:
    """Kann Fleech die Installation selbst anstossen?"""
    return sys.platform == "win32" and shutil.which("winget") is not None


def manual_hint() -> str:
    """Was der Nutzer tun muss, wenn Fleech es nicht kann."""
    if sys.platform.startswith("linux"):
        return tr("Im Terminal ausführen:\n{befehl}", befehl=LINUX_BEFEHL)
    return tr("Ollama von {seite} herunterladen und installieren.", seite=DOWNLOAD_SEITE)


def install(on_progress=None, timeout: float = 3600.0) -> bool:
    """Ollama per winget installieren. Nur nach ausdruecklichem Klick aufrufen.

    Gibt True zurueck, wenn winget mit Erfolg endet. `on_progress(text)` bekommt
    kurze Statuszeilen fuer den Dialog — eine Installation dauert Minuten und darf
    nicht wie ein Einfrieren aussehen.
    """
    if not install_available():
        return False

    def melde(text: str) -> None:
        if on_progress:
            try:
                on_progress(text)
            except Exception:
                log.debug("Fortschrittsmeldung fehlgeschlagen.", exc_info=True)

    melde(tr("Ollama wird installiert — das dauert einige Minuten …"))
    try:
        ergebnis = _winget("install", timeout)
        if ergebnis.returncode != 0 and not binary_present():
            # Der Eintrag in „Apps" ist noch da, das Programm nicht mehr (von Hand oder vom
            # Virenschutz geloescht): winget haelt es dann fuer installiert und tut nichts.
            log.info("winget endete mit Code %s — neuer Versuch mit --force.",
                     ergebnis.returncode)
            ergebnis = _winget("install", timeout, "--force")
    except subprocess.TimeoutExpired:
        log.warning("winget-Installation von Ollama nach %.0f s abgebrochen.", timeout)
        melde(tr("Installation hat zu lange gedauert — bitte von Hand nachholen."))
        return False
    except Exception:
        log.exception("winget-Aufruf fehlgeschlagen.")
        melde(tr("Installation konnte nicht gestartet werden."))
        return False

    if ergebnis.returncode == 0:
        log.info("Ollama per winget installiert.")
        melde(tr("Ollama ist installiert."))
        return True
    log.warning("winget endete mit Code %s: %s", ergebnis.returncode,
                (ergebnis.stderr or ergebnis.stdout or "")[-300:])
    melde(tr("Installation nicht erfolgreich — bitte von Hand nachholen."))
    return False


def _winget(was: str, timeout: float, *mehr: str):
    # --silent: kein eigenes Installer-Fenster. Die Zustimmungen sind noetig,
    # weil winget sonst interaktiv nachfragt und in einem GUI-Prozess haengt.
    return subprocess.run(
        ["winget", was, "--id", WINGET_PAKET, "--silent",
         "--accept-package-agreements", "--accept-source-agreements", *mehr],
        capture_output=True, text=True, timeout=timeout, encoding="utf-8",
        errors="replace", creationflags=_KEIN_FENSTER)


def aktualisiere(timeout: float = 3600.0) -> bool:
    """Ein zu altes Ollama auf den neuesten Stand bringen. Nur nach einem Klick."""
    if not install_available():
        return False
    try:
        ergebnis = _winget("upgrade", timeout)
    except Exception:
        log.exception("Ollama liess sich nicht aktualisieren.")
        return False
    if ergebnis.returncode != 0:
        log.warning("winget upgrade endete mit Code %s: %s", ergebnis.returncode,
                    (ergebnis.stderr or ergebnis.stdout or "")[-300:])
    return ergebnis.returncode == 0


def status(base_url: str = "http://127.0.0.1:11434") -> str:
    """Gesamtlage in einem Wort: "ready" | "installed" | "missing".

    Genau die drei Faelle, die der Dialog unterscheiden muss.
    """
    if service_running(base_url):
        return "ready"
    return "installed" if binary_present() else "missing"
