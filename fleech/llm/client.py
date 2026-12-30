"""LLM-Zugriff: lokales Ollama (Standard) oder ein Cloud-Anbieter mit eigenem Schluessel.

Lokal laeuft ueber Ollamas eigene HTTP-API (`/api/chat`, `/api/generate`), NICHT
ueber dessen OpenAI-Aufsatz: Der ignoriert `num_ctx` (gemessen), womit lange
Diktate mitten im Satz abbrachen. Cloud-Anbieter sprechen die OpenAI-Form
(`/chat/completions`) oder — Anthropic — ihre eigene Messages-API. Welcher Weg,
entscheidet `endpoint.provider` (Liste in `providers.py`).

Nur die Standardbibliothek; Schluessel kommen aus `apikeys.py`.
"""

from __future__ import annotations

import logging
import re
import time

from ..i18n import tr
from .modellprompt import nachrichten
from .messung import Messung, aus_anthropic, aus_ollama, aus_openai
from .providers import ANTHROPIC_VERSION, anbieter, ist_lokales_ollama

log = logging.getLogger(__name__)

# Denkbloecke, die manche Modelle trotz abgeschaltetem Reasoning in den Content
# schreiben. Bewusst mehrere bekannte Schreibweisen: bei einem Modellwechsel wuerde
# ein unbekanntes Tag sonst sichtbar im eingefuegten Text landen. Solche XML-artigen
# Tags diktiert niemand — die Muster koennen also nicht falsch anschlagen.
_THINK_TAG = re.compile(
    r"<(think|thinking|thought|reasoning|scratchpad|analysis)>.*?</\1>\s*",
    re.DOTALL | re.IGNORECASE,
)
# Provider-spezifische Zusatzmuster koennen in config.yaml je Endpoint ergaenzt
# werden (llm.<endpoint>.reasoning_patterns).

OLLAMA_KEEP_ALIVE = "30m"


def ollama_root(base_url: str) -> str:
    """Wurzel-URL des Ollama-Servers aus der konfigurierten base_url.

    Zwei Korrekturen, beide fuer Bestandskonfigurationen gedacht:

    1. Das `/v1`-Suffix stammt aus der Zeit, als Fleech den OpenAI-Aufsatz ansprach.
       Es wird abgeschnitten statt verboten — ein harter Fehler dafuer waere Schikane.

    2. `localhost` → `127.0.0.1`. GEMESSEN: Unter Windows kostet der Name **2,05 s
       pro Anfrage**, konstant und unabhaengig von der Textlaenge (3,43 s Wanduhr
       gegen 1,19 s ueber die IP; Ollamas eigene Zeitmessung sah in beiden Faellen
       identisch aus). Windows fragt zuerst die IPv6-Adresse `::1` an, auf der
       Ollama standardmaessig nicht lauscht, und laeuft in den Verbindungs-Timeout,
       bevor es IPv4 versucht. Diese zwei Sekunden lagen auf JEDEM Diktat und haben
       jeden Modell- und Prompt-Gewinn ueberdeckt.
    """
    root = (base_url or "http://127.0.0.1:11434").rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3].rstrip("/")
    return root.replace("//localhost:", "//127.0.0.1:")


def ladeoptionen(endpoint) -> dict:
    """Womit Ollama ein Modell LAEDT. Muss bei jedem Aufruf gleich sein (Vorladen,
    Aufwaermen, Diktat): Weicht ein Wert ab, laedt Ollama das Modell komplett neu."""
    werte = {name: int(getattr(endpoint, name, 0) or 0) for name in ("num_ctx", "num_thread")}
    return {name: wert for name, wert in werte.items() if wert > 0}


def _ollama_generate_keepalive(endpoint, keep_alive) -> bool:
    """POST /api/generate ohne Prompt: laedt/entlaedt NUR (keine Tokens) und setzt
    keep_alive. Nur fuer localhost — ein entfernter Server wird nie angefasst.

    `num_ctx` MUSS hier mitgeschickt werden, sonst ist das Vorladen wertlos:
    Ollama bindet die Kontextgroesse an die geladene Instanz. Wurde mit 4096
    geladen (Default) und will der Diktat-Aufruf 8192, laedt Ollama das Modell
    KOMPLETT NEU — jedes Mal. Real gemessen: `ollama ps` zeigte CONTEXT 4096
    trotz konfigurierter 8192, und die Cleanup-Zeit lag bei 5 s statt 1,3 s.
    """
    if not ist_lokales_ollama(endpoint):
        return False
    import json
    import urllib.request

    root = ollama_root(endpoint.base_url)
    payload = {"model": endpoint.model, "keep_alive": keep_alive}
    optionen = ladeoptionen(endpoint)
    if optionen and keep_alive != 0:         # beim Entladen ist die Groesse egal
        payload["options"] = optionen
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        f"{root}/api/generate", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=60):
        pass
    return True


def ollama_auf_cpu(endpoint) -> bool | None:
    """Ist das Modell geladen, liegt aber mit 0 Byte auf der Grafikkarte?

    True = es rechnet komplett auf dem Prozessor. None = unbekannt (nicht geladen,
    entfernter Server, Ollama nicht erreichbar).

    Anlass: Am 2026-10-02 fand Ollama nach einem Selbst-Update die Grafikkarte
    nicht (`inference compute id=cpu`, `size_vram 0`). Jede Bereinigung dauerte
    dadurch 13–27 s statt ~0,5 s, und das Modell belegte 2,8 GB Arbeitsspeicher.
    Fleech merkte nichts — der Nutzer sah nur „dauert ewig".
    """
    if not ist_lokales_ollama(endpoint):
        return None
    import json
    import urllib.request

    try:
        root = ollama_root(endpoint.base_url)
        with urllib.request.urlopen(f"{root}/api/ps", timeout=3) as antwort:
            daten = json.load(antwort)
    except Exception:
        log.debug("Ollama /api/ps nicht abfragbar.", exc_info=True)
        return None
    for modell in daten.get("models") or []:
        if endpoint.model in (modell.get("name"), modell.get("model")):
            if int(modell.get("size") or 0) <= 0:
                return None
            return int(modell.get("size_vram") or 0) == 0
    return None


def ollama_geladen(endpoint) -> bool | None:
    """Liegt das Modell gerade im Speicher? None = nicht feststellbar."""
    if not ist_lokales_ollama(endpoint):
        return None
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(f"{ollama_root(endpoint.base_url)}/api/ps",
                                    timeout=3) as antwort:
            daten = json.load(antwort)
    except Exception:
        return None
    return any(endpoint.model in (m.get("name"), m.get("model"))
               for m in daten.get("models") or [])


def ollama_preload(endpoint, keep_alive: str = OLLAMA_KEEP_ALIVE) -> str:
    """Laedt das Modell eines LOKALEN Ollama in den VRAM und setzt keep_alive.

    Hintergrund (gemessen): Ollamas OpenAI-Endpoint ignoriert keep_alive im Request
    → Modell wird nach 5 min Leerlauf entladen, das naechste Diktat zahlt ~8 s
    Ladezeit. Wird beim App-Start und periodisch aufgerufen.

    Rueckgabe: "geladen" (lag vorher nicht im Speicher), "warm" (lag schon da),
    "" (nicht lokal oder gescheitert). Nur ein echtes Laden steht im Protokoll —
    bis 6.6.5 schrieb jeder Minutentakt „vorgeladen" (16.540 Zeilen), und ob
    dabei wirklich geladen wurde, war nicht zu erkennen. Ollama selbst sagt es
    nicht: `/api/generate` ohne Prompt liefert keine `load_duration` (live
    geprueft mit 0.40.25), deshalb der Blick in `/api/ps` davor.
    """
    vorher = ollama_geladen(endpoint)
    t0 = time.perf_counter()
    try:
        if not _ollama_generate_keepalive(endpoint, keep_alive):
            return ""
    except Exception as exc:
        log.debug("Ollama-Preload fehlgeschlagen: %s", exc)
        return ""
    if vorher:
        log.debug("Ollama-Modell %s warm (keep_alive=%s).", endpoint.model, keep_alive)
        return "warm"
    log.info("Ollama-Modell %s geladen in %.2f s (keep_alive=%s).", endpoint.model,
             time.perf_counter() - t0, keep_alive)
    return "geladen"


def ollama_unload(endpoint) -> bool:
    """Entlaedt das Modell eines LOKALEN Ollama SOFORT (keep_alive=0) — gibt RAM/VRAM
    frei, statt das keep_alive bis zu 30 min nachlaufen zu lassen. Genutzt, wenn ein
    Spiel erkannt wird oder das Smart-Warmhaltefenster ablaeuft."""
    try:
        if not _ollama_generate_keepalive(endpoint, 0):
            return False
        log.info("Ollama-Modell %s entladen (RAM/VRAM freigegeben).", endpoint.model)
        return True
    except Exception as exc:
        log.debug("Ollama-Unload fehlgeschlagen: %s", exc)
        return False


def ollama_installed_models(base_url: str, timeout: float = 10.0) -> set:
    """Namen der lokal vorhandenen Modelle (leer, wenn Ollama nicht erreichbar)."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(
            f"{ollama_root(base_url)}/api/tags", timeout=timeout
        ) as response:
            data = json.loads(response.read())
    except Exception as exc:
        log.debug("Ollama-Modellliste nicht abrufbar: %s", exc)
        return set()
    namen = set()
    for eintrag in data.get("models") or []:
        name = eintrag.get("name") or eintrag.get("model") or ""
        if name:
            namen.add(name)
            if name.endswith(":latest"):   # "gemma3:4b" vs "gemma3:4b:latest"
                namen.add(name[: -len(":latest")])
    return namen


def ollama_pull(base_url: str, model: str, on_progress=None, timeout: float = 3600.0,
                on_bytes=None, on_fehler=None) -> bool:
    """Ein fehlendes Modell herunterladen (`/api/pull`, gestreamt).

    Damit ist eine frische Installation ohne Handgriffe startklar: Fleech holt sich
    beim ersten Start selbst, was es braucht. `on_progress(text)` bekommt kurze
    Statuszeilen ("Lade gemma3:4b … 42 %") fuer Log und Pille — ein mehrere Gigabyte
    grosser Download darf nicht als eingefrorene App erscheinen.
    `on_bytes(fertig, gesamt)` bekommt jeden Stand — daraus rechnet die
    Einrichtung Tempo und Restzeit (`provisioning.Restzeit`).
    `on_fehler(text)`: Ollamas eigener Fehlersatz, falls es scheitert.
    """
    import json
    import urllib.request

    body = json.dumps({"model": model, "stream": True}).encode("utf-8")
    request = urllib.request.Request(
        f"{ollama_root(base_url)}/api/pull",
        data=body, headers={"Content-Type": "application/json"},
    )
    zuletzt = -1
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for zeile in response:
                if not zeile.strip():
                    continue
                try:
                    schritt = json.loads(zeile)
                except ValueError:
                    continue
                if schritt.get("error"):
                    log.error("Ollama-Download %s: %s", model, schritt["error"])
                    if on_fehler:
                        on_fehler(str(schritt["error"]))
                    return False
                gesamt = schritt.get("total") or 0
                fertig = schritt.get("completed") or 0
                if gesamt and on_bytes:
                    on_bytes(int(fertig), int(gesamt))
                if gesamt and on_progress:
                    prozent = int(fertig * 100 / gesamt)
                    if prozent >= zuletzt + 5:     # nicht bei jedem Chunk melden
                        zuletzt = prozent
                        on_progress(tr("Lade Sprachmodell {model} … {prozent} %",
                                       model=model, prozent=prozent))
    except Exception as exc:
        text = _ollama_fehlertext(exc) if hasattr(exc, "read") else ""
        log.warning("Ollama-Download von %s fehlgeschlagen: %s %s", model, exc, text)
        if on_fehler:
            on_fehler(text or str(exc))
        return False
    log.info("Ollama-Modell %s heruntergeladen.", model)
    return True


def ensure_ollama_models(endpoints, on_progress=None, on_hinweis=None,
                         alle=None, on_fehler=None) -> list:
    """Fehlende Modelle der uebergebenen Endpoints nachladen. Gibt die geholten zurueck.

    Best-Effort: Ist Ollama nicht erreichbar, passiert nichts — die App startet
    trotzdem und meldet das Problem erst, wenn wirklich diktiert wird. Ein blockierter
    Start waere die schlechtere Antwort auf einen laufenden Ollama-Neustart.

    Eine schlanke Fassung (`schlank.py`) baut Fleech selbst. Solange das dauert,
    rechnen die Endpunkte mit dem Original, damit Diktate nicht ins Leere laufen;
    scheitert der Umbau, bleibt es dabei. `alle`: saemtliche Endpunkte, die
    mitumgestellt werden (der Aufrufer reicht oft nur einen je Modell herein).
    `on_hinweis(satz)`: was passiert ist, in einem Satz fuer den Nutzer.
    `on_fehler(text)`: Ollamas Fehlersatz, wenn ein Download scheitert.
    """
    from ..ollama_setup import service_running
    from . import schlank

    alle = list(alle or endpoints)

    def stelle_um(von: str, nach: str) -> None:
        for ep in alle:
            if getattr(ep, "model", "") == von:
                ep.model = nach

    lokal, geholt = None, []
    for endpoint in endpoints:
        base = getattr(endpoint, "base_url", "")
        if not ist_lokales_ollama(endpoint):
            continue                      # entfernte Server verwalten wir nicht
        if lokal is None:
            lokal = ollama_installed_models(base)
            # Leer heisst: Ollama laeuft nicht, oder es ist frisch installiert und hat
            # noch kein Modell. Bis 7.9.0 galt beides als „laeuft nicht" — nach einer
            # Neuinstallation wurde deshalb nie etwas geladen.
            if not lokal and not service_running(base):
                return geholt
        ziel = endpoint.model
        if ziel in lokal:
            continue
        quelle = schlank.quelle_von(ziel)
        if quelle and quelle in lokal:
            stelle_um(ziel, quelle)       # Uebergang: das Original rechnet weiter
        if quelle and on_hinweis and not schlank.grund(ziel):
            on_hinweis(schlank.ankuendigung(ziel, quelle in lokal))
        log.info("Sprachmodell %s fehlt — wird %s.", ziel,
                 "gebaut" if quelle else "geladen")

        stand = {"text": "", "zuletzt": -10}

        def phase(text: str, _ziel=ziel) -> None:
            stand["text"], stand["zuletzt"] = text, -10
            if on_progress:
                on_progress(tr("Sprachmodell {ziel}: {text} …", ziel=_ziel, text=text))

        def prozent(wert: int, _ziel=ziel) -> None:
            if on_progress and (wert >= stand["zuletzt"] + 5 or wert == 100):
                stand["zuletzt"] = wert
                on_progress(tr("Sprachmodell {ziel}: {text} … {wert} %",
                               ziel=_ziel, text=stand["text"], wert=wert))

        def menge(fertig: int, gesamt: int) -> None:
            if gesamt > 50 * 1024 * 1024:      # Vorlage, Lizenz, Parameter zaehlen nicht
                prozent(int(fertig * 100 / gesamt))

        ergebnis = schlank.besorge(base, ziel, on_phase=phase, on_bytes=menge,
                                   on_prozent=prozent)
        if ergebnis.modell:
            stelle_um(quelle or ziel, ergebnis.modell)
            stelle_um(ziel, ergebnis.modell)
            lokal.add(ergebnis.modell)
            geholt.append(ergebnis.modell)
            if ergebnis.verschlankt and quelle in lokal:
                # Das Original hat waehrend des Umbaus gerechnet und liegt noch im
                # Speicher — sonst hielte keep_alive beide Fassungen 30 min lang.
                from types import SimpleNamespace

                ollama_unload(SimpleNamespace(base_url=base, model=quelle))
        elif on_fehler:
            on_fehler(ergebnis.fehler)
        if ergebnis.hinweis and on_hinweis:
            on_hinweis(ergebnis.hinweis)
    return geholt


def _ollama_fehlertext(exc) -> str:
    """Der Fehlersatz aus dem Rumpf einer Ollama-Fehlerantwort (`{"error": …}`),
    gekuerzt. "" wenn keiner zu lesen ist — der Aufrufer meldet dann wie bisher."""
    import json

    try:
        rumpf = exc.read(2048).decode("utf-8", "replace").strip()
    except Exception:
        return ""
    try:
        rumpf = str(json.loads(rumpf).get("error") or rumpf)
    except (ValueError, AttributeError):
        pass
    return " ".join(rumpf.split())[:300]


def strip_reasoning(text: str, extra_patterns=None) -> str:
    """Entfernt Inline-Denkbloecke, die manche Thinking-Modelle in den Content schreiben.

    extra_patterns: provider-spezifische Regexe aus der Config. Ein kaputtes Muster
    wird uebersprungen — eine Nutzer-Regex darf das Diktat nie reissen."""
    cleaned = _THINK_TAG.sub("", text)
    for pattern in extra_patterns or ():
        try:
            cleaned = re.sub(str(pattern), "", cleaned, flags=re.DOTALL | re.IGNORECASE)
        except re.error:
            log.warning("Ungueltiges reasoning_pattern uebersprungen: %r", pattern)
    return cleaned.strip()


class ChatClient:
    def __init__(self, endpoint):
        self.cfg = endpoint
        self.last_truncated = False
        # Wohin die Zeit des letzten Aufrufs ging (`messung.py`); leer bei Fehler.
        self.last_messung = Messung()
        self._zeitlimit = getattr(endpoint, "timeout", 60.0)

    def _create(self, system_prompt: str, user_text: str) -> str:
        """Ein Chat-Aufruf — der Weg haengt am gewaehlten Anbieter."""
        api = anbieter(getattr(self.cfg, "provider", "")).api
        self.last_messung = Messung()
        if api == "openai":
            return self._openai(system_prompt, user_text)
        if api == "anthropic":
            return self._anthropic(system_prompt, user_text)
        return self._ollama(system_prompt, user_text)

    def _schluessel(self) -> str:
        from .apikeys import lies

        return lies(getattr(self.cfg, "provider", ""))

    def _post(self, url: str, body: dict, kopf: dict) -> dict:
        import json
        import urllib.request

        request = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", **kopf},
        )
        with urllib.request.urlopen(request, timeout=self._zeitlimit) as response:
            return json.loads(response.read())

    def _openai(self, system_prompt: str, user_text: str) -> str:
        """OpenAI-Form (`/chat/completions`): OpenAI, Gemini, Groq, Mistral,
        OpenRouter, eigene Server.

        `temperature` faellt bei den Denk-Modellen von OpenAI weg (o-Reihe,
        gpt-5): Die nehmen nur ihren Vorgabewert an und lehnen jeden anderen mit
        HTTP 400 ab. `finish_reason == "length"` ist dasselbe wie Ollamas volles
        Kontextfenster — der Aufrufer nimmt dann den Rohtext.
        """
        self.last_truncated = False
        body = {
            "model": self.cfg.model,
            "messages": nachrichten(system_prompt, user_text),
        }
        if not str(self.cfg.model).lower().startswith(("o1", "o3", "o4", "gpt-5")):
            body["temperature"] = self.cfg.temperature
        schluessel = self._schluessel()
        kopf = {"Authorization": f"Bearer {schluessel}"} if schluessel else {}
        data = self._post(f"{self.cfg.base_url.rstrip('/')}/chat/completions", body, kopf)
        wahl = (data.get("choices") or [{}])[0]
        self.last_truncated = wahl.get("finish_reason") == "length"
        self.last_messung = aus_openai(data)
        return strip_reasoning(
            (wahl.get("message") or {}).get("content") or "",
            getattr(self.cfg, "reasoning_patterns", None),
        )

    def _anthropic(self, system_prompt: str, user_text: str) -> str:
        """Anthropics eigene Messages-API: System-Prompt als eigenes Feld,
        `max_tokens` ist Pflicht, die Antwort kommt als Liste von Bloecken."""
        self.last_truncated = False
        system, *runden = nachrichten(system_prompt, user_text)
        body = {
            "model": self.cfg.model,
            "max_tokens": 8192,
            "temperature": self.cfg.temperature,
            "system": system["content"],
            "messages": runden,
        }
        kopf = {"x-api-key": self._schluessel(), "anthropic-version": ANTHROPIC_VERSION}
        data = self._post(f"{self.cfg.base_url.rstrip('/')}/messages", body, kopf)
        self.last_truncated = data.get("stop_reason") == "max_tokens"
        self.last_messung = aus_anthropic(data)
        text = "".join(b.get("text", "") for b in data.get("content") or []
                       if b.get("type") == "text")
        return strip_reasoning(text, getattr(self.cfg, "reasoning_patterns", None))

    def _ollama(self, system_prompt: str, user_text: str) -> str:
        """Ein Chat-Aufruf gegen Ollama.

        `num_ctx` ist der Grund, warum hier Ollamas eigene API steht und nicht mehr
        der OpenAI-Aufsatz: Ollama laedt Modelle mit 4096 Token Kontext, egal was das
        Modell koennte — und der Aufsatz ignoriert jede Option dagegen (gemessen:
        identische Token-Zahlen mit und ohne). Bei einem langen Diktat frisst allein
        der System-Prompt ~3000 der 4096 Token; fuer die Antwort bleiben ~110, und der
        bereinigte Text bricht mitten im Satz ab (real: 610 Woerter rein, 84 raus).

        `last_truncated`: Hat das Modell aufgehoert, weil das Fenster voll war? Der
        Aufrufer entscheidet dann fuer den Rohtext — ein halber Satz ist schlimmer
        als ein unbereinigter ganzer.
        """
        import json
        import urllib.error
        import urllib.request

        self.last_truncated = False
        options = {"temperature": self.cfg.temperature, **ladeoptionen(self.cfg)}
        body = {
            "model": self.cfg.model,
            "stream": False,
            "messages": nachrichten(system_prompt, user_text),
            "options": options,
            # Ohne dieses Feld setzt Ollama nach JEDEM Diktat seine eigene Vorgabe
            # (OLLAMA_KEEP_ALIVE, hier 5 min) — kuerzer als Fleechs Warmhaltefenster.
            # Deshalb musste ein Takt das Modell jede Minute neu „vorladen" (im Log
            # 82-mal am Tag). Mit demselben Wert wie beim Vorladen haelt schon das
            # Diktat selbst das Modell warm.
            "keep_alive": OLLAMA_KEEP_ALIVE,
        }
        # Bereinigen braucht kein Nachdenken: Fleech sagt das jedem lokalen Modell
        # ausdruecklich, ausser reasoning_effort verlangt eine Stufe (low/medium/
        # high). Frueher kam `think: false` nur bei "none" — wer in der Modellwahl
        # ein Thinking-Modell nahm (gemma4:e4b), wartete mit dem echten Prompt
        # 3,5 s statt 0,2 s, bei langen Diktaten 10–40 s. gemma3 nimmt das Feld
        # ohne Unterschied an (live gemessen, Ollama 0.35.1).
        aufwand = str(getattr(self.cfg, "reasoning_effort", "") or "").lower()
        if aufwand in ("", "none"):
            body["think"] = False
        def senden():
            request = urllib.request.Request(
                f"{ollama_root(self.cfg.base_url)}/api/chat",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=self._zeitlimit) as response:
                return json.loads(response.read())

        try:
            try:
                data = senden()
            except urllib.error.HTTPError as exc:
                # Die schlanke Fassung (`schlank.py`) ist noch nicht gebaut — etwa beim
                # ersten Diktat nach dem Update, bevor das Warmhalten lief. Dann
                # bereinigt das Original, statt dass Rohtext kommt.
                from .schlank import quelle_von

                quelle = quelle_von(body["model"])
                if exc.code == 500 and self._ladefehler(exc):
                    # Einmal neu: Am 2026-12-23 scheiterte das LADEN eines Modells an
                    # der gerade vollen Grafikkarte („CUDA error"), eine Sekunde
                    # spaeter ging es. Fehler waehrend des Rechnens zaehlen nicht dazu.
                    log.warning("Ollama konnte %s nicht laden — neuer Versuch.", body["model"])
                    time.sleep(0.5)
                    return self._fertig(senden(), body["model"])
                if exc.code != 404 or not quelle:
                    raise
                log.info("%s fehlt noch — dieses Diktat bereinigt %s.", body["model"], quelle)
                body["model"] = quelle
                data = senden()
        except urllib.error.HTTPError as exc:
            # Ollama sagt im Rumpf, WARUM es scheiterte. Ohne den Satz stand im
            # Protokoll nur „HTTP Error 500" — die Ursache (am 2026-10-08 ein
            # CUDA-„out of memory") fand sich erst in Ollamas eigenem Log.
            grund = _ollama_fehlertext(exc)
            if grund:
                exc.msg = f"{exc.msg} — Ollama: {grund}"
            raise
        return self._fertig(data, body["model"])

    @staticmethod
    def _ladefehler(exc) -> bool:
        """Starb der Modellprozess (beim Laden)? Der Satz steht nur im Fehlerrumpf, und
        der laesst sich nur einmal lesen — deshalb haengt er danach an `exc.msg`."""
        grund = _ollama_fehlertext(exc)
        if grund:
            exc.msg = f"{exc.msg} — Ollama: {grund}"
        return "process has terminated" in grund

    def _fertig(self, data: dict, modell: str) -> str:
        self.last_truncated = data.get("done_reason") == "length"
        self.last_messung = aus_ollama(data)
        log.info("KI %s: %s", modell, self.last_messung.text())
        return strip_reasoning(
            (data.get("message") or {}).get("content") or "",
            getattr(self.cfg, "reasoning_patterns", None),
        )

    def complete(self, system_prompt: str, user_text: str,
                 timeout: float | None = None) -> str:
        """timeout: Restzeit des Diktats (`frist.py`) — kuerzer als der
        konfigurierte Wert, nie laenger. Laeuft sie ab, schliesst der Socket, und
        Ollama hoert auf zu rechnen."""
        self._zeitlimit = self.cfg.timeout
        if timeout is not None:
            self._zeitlimit = max(0.1, min(float(self.cfg.timeout), float(timeout)))
        return self._create(system_prompt, user_text)
