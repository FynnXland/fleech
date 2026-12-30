# CLAUDE.md — Arbeitsanweisung für den Entwicklungsagenten

Diese Datei ist verbindlich. Wenn eine Anweisung hier mit einer Standard-Gewohnheit
kollidiert, gilt diese Datei.

## Was Fleech ist

Lokale deutsche Diktier-App für Windows 11 (Wispr-Flow-artig), Python + PySide6/Qt,
läuft als **Tray-App** (Fenster schließen = in den Tray, nicht beenden). Alles läuft
lokal: Mikrofon → Erkennung → KI-Bereinigung → Text landet im gerade fokussierten Feld
(Zwischenablage + simuliertes Strg+V). Kommunikation mit dem Nutzer **auf Deutsch**.

**Open Source seit 6.0.0**, lizenziert unter MIT (`LICENSE`; Fremdbibliotheken in `THIRD-PARTY-NOTICES.md` —
neue Abhängigkeit = dort eintragen; keine, deren Lizenz Fleechs eigene einschränkt): ein öffentliches Repository
`FynnXland/fleech` für Quellcode UND Releases, keine Freischaltung, kein
Lizenzschlüssel. Alles, was committet wird, ist öffentlich und bleibt für immer in
der Historie — keine Zugangsdaten, keine echten Diktate, keine lokalen Pfade mit
Nutzernamen, keine Screenshots mit echten Daten (`tests/test_keine_geheimnisse.py`
wacht über die gröbsten Fälle).

## Pipeline (der Kern)

`Audio → STT → Modus-Routing → LLM → Injection` (`fleech/pipeline.py`, `process()`):

1. **STT** — faster-whisper `large-v3-turbo` auf GPU (RTX 4070, ~0,2 s warm).
   `initial_prompt` primet Vokabular + Signalwort. Kein Cloud-Fallback mehr.
   Modelle laden **nur von der Platte** (`fleech/stt/lokal.py`, `local_files_only`) —
   herunterladen darf allein `provisioning.ensure_whisper` (Einrichtung, Deutsch-Modell).
2. **Routing** (`fleech/routing.py`, `detect_mode`): `cleanup` (Default) | `command`
   (Safe-Word erkannt) | `math` (Hotkey/Latch/gesprochene Delimiter).
3. **LLM** — Cleanup: standardmäßig lokal Ollama `gemma4:e2b` (seit 7.10.0, ein Modell für alles,
   eigener Prompt über `fleech/llm/modellprompt.py`). Bestandsnutzer behalten `gemma3:4b-text`
   (`usersettings._behalte_modell`): `gemma3:4b` ohne Bildteil, von Fleech selbst gebaut (`fleech/llm/schlank.py`:
   Ollamas GGUF lesen, `v.*`/`mm.*` weglassen, Textgewichte byte-gleich über `/api/blobs` +
   `/api/create` anmelden; scheitert es, läuft das Original und der Nutzer erfährt den Grund).
   Seit 6.1.0 wählbar (Format → KI, `fleech/llm/providers.py`): Cloud-Anbieter
   mit eigenem API-Schlüssel (OpenAI-Form oder Anthropic nativ, Schlüssel im
   Schlüsselbund via `fleech/llm/apikeys.py`) oder „Ohne KI" (`Pipeline.ki_aus`). Formeln entstehen
   im deterministischen Parser, ohne Modell.
4. **Injection** (`fleech/injection.py`) — Clipboard + Strg+V, global serialisiert.

**Wichtig zu den Modellen:** Seit v3.5.0 läuft alles über EIN Modell, bis 7.9.0 `gemma3:4b` — an 15 echten
Diktaten gemessen 34 % schneller als das frühere `qwen3.5:9b`, halb so groß (3,3 GB)
und dabei sogar wortgetreuer (ergänzt 0,014 statt 0,021 eigene Wörter). Das zweite,
kleine Modell ist entfallen: Es brachte 0,1 s und kostete Treue, während zwei Modelle
dauerhaft 8,5 GB VRAM belegten — der Hauptgrund für die ständigen Entladungen.
**Thinking-Modelle** (`qwen3.5`, `gemma4` & Co.): Seit 6.2.0 schickt `ChatClient`
dem lokalen Ollama bei leerem oder `none`-`reasoning_effort` immer `think: false`
— sonst denkt so ein Modell 10–50 s pro Diktat (auch `low` ist unbrauchbar). Nur
eine ausdrückliche Stufe (low/medium/high) lässt es denken; gemma3 ist das Feld egal.

**`num_ctx` ist Pflicht, nicht Feinschliff:** Ollama lädt Modelle immer mit 4096 Token
Kontext, egal was das Modell könnte — und der OpenAI-Aufsatz ignoriert jede Option
dagegen (gemessen). `prompts/cleanup.md` belegt seit 6.4.0 ~1000 Token (vorher ~3000), die
Format-Prompts bekommen aber ganze Diktate am Stück; mit 4096 brachen lange Diktate mitten im Satz ab. Deshalb spricht `ChatClient` bei localhost-Endpoints
Ollamas eigene `/api/chat` mit `options.num_ctx` (8192) an; Cloud-Anbieter laufen über
`/chat/completions` bzw. Anthropics `/messages`. Zusätzlich meldet der Client `last_truncated` — bricht eine
Antwort doch am Fenster ab, fügt die Pipeline den **Rohtext** ein statt eines halben Satzes.

Provider/Modelle/Prompts sind in `config.yaml` + `prompts/` konfigurierbar
(Benutzerpfad `%APPDATA%\Fleech`, sonst App-Ordner).

## Modul-Landkarte (Kurz)

- `fleech/pipeline.py` — Orchestrierung; `pipeline_factory.py` baut sie aus Config+Settings.
- `fleech/commands.py` — Safe-Word-Befehle (JSON-Parsing, Plausibilitäts-/Lösch-Guards).
  `fleech/befehlsabgleich.py` (7.10.0) — gleicht die Antwort mit Gesagtem und Vorhandenem ab: nichts
  doppelt, nichts verloren. Das Modell sieht und ersetzt höchstens `document.KONTEXT_ZEICHEN`.
- `fleech/entgleist.py` (7.11.0) — die KI lieferte nicht das Diktat (Beispielsatz, Erfundenes): zweiter
  Versuch ohne die Beispiele im Prompt, erst dann der Rohtext.
- `fleech/sprachcheck.py` — ist ein Diktat überwiegend englisch? Dann gilt der englische Prompt.
- **Ollama weg** (7.10.0): `ollama_setup.py` (finden, starten, installieren, aktualisieren),
  `ui/desktopapp/ollamawache.py` (merkt es im Takt von `_keep_llm_warm`, startet es, höchstens dreimal
  je Sitzung), `ui/ollamadialog.py` (Reparatur mit der Einrichtungsseite), `llm/frist.py` (Diktate warten nicht
  auf einen abgelehnten Anschluss). Installiert und aktualisiert wird nur auf Klick.
- `fleech/routing.py` — Modus-Erkennung, `text_before_trigger`, `split_command_continuation`.
- `fleech/textfilter.py` — **Qualitäts-Guards der Pipeline**: erfundene Ergänzungen,
  Wortsalat, fremde Schrift, Sinnumkehr. Kern-Fachlogik, keine Helfer-Sammlung.
- `fleech/dictionary.py` — persönliches Wörterbuch (Priming, Ersetzung, Vorschläge).
- `fleech/textbausteine.py` — Kürzel → fester Text (6.5.0): zerlegt das Diktat an den Kürzeln,
  nur die Textstücke gehen durch Cleanup/Guards, Bausteine bleiben unverändert. Keine Platzhalter.
- `fleech/textutils.py` — nur noch der Rahmen um den LLM-Call (Transkript einpacken/auspacken).
- `fleech/stt/nachlauf.py` — Roh-Guard auf der Audio-Seite: streicht Whisper-Segmente
  am Ende, hinter denen kein Ton liegt („Vielen Dank."-Halluzination).
- `fleech/stt/cohere_stt.py` — zweite Erkennung „Nano“ (7.1.0, Cohere Transcribe 2 über
  transcribe.cpp, Vulkan oder CPU), wählbar über `modellwahl.py`. Kein `initial_prompt`. Vor
  jedem Lauf Pflicht: leises Rauschen (sonst erfundener Text auf Stille) und lange Pausen
  kürzen (sonst fehlt der Satz danach). Umschalten: `ui/desktopapp/erkennungswahl.py`.
- `fleech/stt/lokal.py` — einzige Stelle, die ein `WhisperModel` baut: offline aus dem
  HF-Cache, fehlt es → `ModellFehlt` (kein stiller Download, keine Nachfrage beim Start).
- `fleech/audiodevices.py` — PortAudios Geräteliste nachziehen, wenn Windows ein Mikrofon
  an-/abmeldet (MME-Nummern rutschen sonst, 6.6.2). Neuer Eingabestrom = `merke()`; solange
  einer offen ist, wird nicht neu eingelesen (Pa_Terminate ließe ihn dangling).
- `fleech/formula.py`, `document.py` — Formeln (gesprochene Mathematik → LaTeX), Diktat-Puffer.
- `fleech/profiles.py` — App-Profile: Regeln (Prozess + Titel), Farben, Schnellwechsel. Welches Profil
  gilt, entscheidet nur `geltendes()` (Verarbeitung, Pille, Fußzeile, Station); `enabled=False` =
  überall das Standardprofil, alles andere ruht.
- `fleech/usersettings.py` — `%APPDATA%\Fleech\settings.json` (Dataclasses, additive Migration).
  Importiert `profiles`, **nie umgekehrt**. `save()` (Schreiben seit 6.6.3 in
  `fleech/einstellungsdatei.py`, gibt `bool` zurück) läuft unter einem Modul-Lock mit
  eindeutiger Nebendatei; `load()` heilt eine gültige, aber zurückgesetzte Datei aus
  der `.bak` (Erkennung in `fleech/settingsheilung.py`, kennt weder Pfade noch Schreiben).
- `fleech/tresor/` — **alle persönlichen Daten liegen seit 6.3.0 nur verschlüsselt auf der
  Platte**: `history.db`/`kontext.db` per SQLCipher (`datenbank`), `settings.json` + `.bak` +
  Sicherungen per AES-256-GCM (`datei`), Hauptschlüssel per DPAPI-Datei `schluessel.dpapi`
  bzw. Secret Service (`ablage` — einzige Plattformweiche), Teilschlüssel per HKDF,
  Wiederherstellungscode (`schluessel`), einmalige Umstellung von Klartext beim Start
  (`umstellung`, aufgerufen aus `ui/tresordialoge.tresor_bereitstellen`). **Nie
  `sqlite3.connect`** — immer `tresor.verbinde(pfad, zweck)` (Test wacht). Ad-hoc-Skripte
  gegen Fleech-Module mit `APPDATA` auf ein Wegwerf-Verzeichnis starten, sonst legen sie
  einen echten Schlüssel an.
- `fleech/protokolltext.py` — Diktattext und Fenstertitel gehen nur durch `inhalt()` ins Log
  (sonst „‹12 Wörter›"); Freigabe zur Fehlersuche: Allgemein → Fehlersuche.
- `fleech/i18n/` — Sprache der Oberfläche (6.6.0): Deutsch steht im Code und ist der Schlüssel,
  `tr("…", platzhalter=…)` beim Anzeigen (nie auf Modulebene, Konstanten mit `N_()`), Englisch in
  `fleech/i18n/en/<bereich>.json`. **Neuer sichtbarer Text = `tr()` + englischer Eintrag**
  (`tests/test_i18n.py` wacht; Suchhilfe `python -m fleech.i18n.pruefung --offen <pfad>`).
  Logs und Prompts nie durch `tr()`. Umschalten wirkt nach Neustart. Wörter nach
  `docs/glossar.de.md` (Pille, Töne, Taste, „Nicht stören“ … — der Test kennt die verbotenen).
- `fleech/history.py` — SQLite-Verlauf (`history.db`), Stats für die Statistik; je Eintrag seit 5.10.4
  auch `reason`/`profile`/`title`/`dropped`. `fleech/gruende.py` — die Grund-Texte dazu.
- `fleech/ui/` — `desktop.py` (Aufbau, Aufnahme-Lebenszyklus, Hotkeys, Verdrahtung),
  `main_window.py` (Fenstergerüst), `einstellungsdienst.py` (speichert und wendet an, ohne Oberfläche),
  `overlay_qt.py` (das Pillen-Fenster: Aufbau, Hintergrund, Qt-Ereignisse),
  `state.py` (StateBus-Signale), `theme.py`, `widgets.py`, `dialogs.py`,
  `titlebar.py`, `chevron.py`, `focusrestore.py`, `windowsfocus.py`, `notifications.py`,
  `hintergrund.py` (Langsames im Thread: **nie** `threading.Thread` direkt aus einem Fenster),
  `kitext.py`, `anzeigetext.py`, `umbruch.py` (Reihen, die umbrechen statt abzuschneiden).
  `grundstil.py` (Fusion, Palette und globales QSS der ganzen App — jede Farbe aus `theme.py`),
  `fokusring.py` (sichtbarer Tastaturfokus: eigener Ring nur bei Tab, nie bei Klick; Qts
  QSS-`outline` verdeckt den Text). **Rahmen von Eingabefeldern = `BORDER_CONTROL`** (3:1),
  `BORDER_HAIRLINE` nur für Knöpfe, Karten und Nur-Lese-Anzeigen (`tests/test_theme_kontrast.py`).
  Löschen = sofort + `widgets.RueckgaengigLeiste`, keine Rückfrage, wenn es umkehrbar ist
  (Profile, Verlauf via `HistoryStore.entnehme`/`lege_zurueck`, Titel-Ausnahmen); nur „alles
  löschen“ fragt. Neue Felder bekommen `setAccessibleName`.
  **Hell und dunkel** (7.1.2): `themenwahl.py` liest das App-Thema von Windows einmal beim Start,
  jeder Farb-Token in `theme.py` nennt beide Werte (`_farbe(dunkel, hell)`), durchscheinende
  Flächen über `toenung()`. Ansehen mit `FLEECH_THEMA=hell|dunkel`. Pille, Schnellwechsel und Tray
  nehmen nur themenfeste Werte (`PILLE_*`, `TRAY_*`; `tests/test_themen.py`).
  **Schriftgröße, Radius, Farbe nur als Token aus `theme.py`** (`FS_*`-Skala mit fünf Stufen
  nach Rolle, `RADIUS_*`, `rund(hoehe)` für runde Formen, `ERFOLG`/`WARNUNG`/`FEHLER` …) —
  `tests/test_design_token.py` findet jede Zahl und jeden Hex-Wert außerhalb.
- **`fleech/ui/weg/`** — die Oberfläche „Weg“ (7.2.0 bis 7.9.0; die Seiten davor sind entfernt). Rahmen: `kopfzeile`, `band` (Navigation und gezeigtes Diktat),
  `fusszeile` (Zustand, nächstes Format und Grund, „Doch erkennen“; gespeist aus
  `desktopapp/status.py`), `masse` (drei Höhenstufen), `diktatbild` (ohne Qt: was das Band zeigt),
  `wortspur` (zeichnet Balken und Striche). Einstellungen als Sätze: `satz`, `wort`, `haken`,
  `ausserdem` — Sätze ohne parent bauen und in Lesefolge ins Layout legen, sonst stimmt Tab nicht.
  Station Text (7.3.0): `station_text` (Seite, Auswahl, Rückgängig) mit
  `diktatliste` (Rollen, Nachladen), `eintrag` (ein Diktat, zu und offen), `worttext` (anklickbare
  Wörter), `besser` („Wort verbessern“), `einzelheiten` („Mehr“), `eintragstaten`, `verlaufsleiste`,
  `leerstand`, `knopf`. Das Band folgt `StationText.diktat_gewaehlt`.
  Station Stimme (7.4.0): `station_stimme`; `bindung` verbindet Bedienelement und Feld, `verzeichnis`
  nennt je Einstellung Satz, Feld, Station und Suchwörter. Gespeichert wird sofort
  über `Einstellungsdienst.uebernimm(abschnitt)`, kein Speichern-Knopf; `speicherfuss` meldet nur echte
  Fehlschläge (`UserSettings.save()` gibt `bool` zurück, Grund in `letzter_speicherfehler()`).
  `tests/test_einstellungen_bedienbar.py` wacht: Kein Feld verliert seine Bedienung.
  Station Wörter und Seite Allgemein (7.5.0): `station_woerter`, `seite_allgemein` (Mixins
  `deine_daten`, `tempo`), Gerüst aller drei Satzseiten in `satzseite`. Listen: `wortliste` mit
  `listenzeilen` (gezeichnet, Hunderte Einträge), `eintragsform` und `listenquelle` (ohne Qt, rohe
  Zeilen bleiben erhalten). `eingabe` = getipptes Wort im Satz,
  `freigaben` = zuletzt freigegebener Speicher.
  Station Format (7.6.0): `station_format` mit `formatliste` → `formatzeile` → `formatinnen`,
  `titelausnahme`, `appwechsel`, `ki_saetze` (Mixin), `schluesselwort`; `formatquelle` liest, ohne Qt.
  `jetztleiste`/`jetztzeile` („Wenn du jetzt diktierst“), `appsvorschlaege` (App einem Format zuordnen),
  `titelvorschlag` (Fenstertitel übernehmen). Logik ohne Qt: `fleech/formatpflege.py` (anlegen, umbenennen samt
  Schnellwechsel und Handwahl, löschen), `fleech/appzuordnung.py` (Apps, Titel-Ausnahmen,
  Schnellwechsel), `fleech/llm/kiwahl.py` (Anbieter, Modelle, Test).
  Suche (7.7.0): `suchquelle` (ohne Qt, was gefunden wird), `suche` (Feld, Tipp-Pause, Thread),
  `suchliste` (Treffer), `sprung`/`anspringen` (Ziel öffnen, hinrollen, Fokus). Neue Einstellung =
  Eintrag in `verzeichnis` mit Suchwörtern, sonst ist sie nicht zu finden. Der Suchtext geht nie ins Log.
  Statistik (7.8.0): `seite_statistik` mit `statistiksaetze`, `statistikteile`, `vorschlaege`,
  `zeitraumwahl`, `wartezeitdiagramm`; gerechnet wird ohne Qt in `fleech/auswertung.py`. `hakstellen.ABHILFE` ordnet einem
  Grund die passende Einstellung zu — neuer Grund = dort eintragen, falls es eine gibt.
  `fleech/wortvergleich.py` sagt, welche Wörter gestrichen oder geändert sind.
  `desktopapp/verworfen.py`: verworfene Aufnahme bis zum nächsten Diktat im Arbeitsspeicher.
- `tonwiedergabe.py`; Schriften in `assets/fonts` (Inter, Geist Mono), geladen von
  `grundstil.lade_schriften`. **Jede Seite hält ab `MINDESTGROESSE` (720 × 520) ohne Überlauf** —
  `tests/test_fenstergroessen.py` prüft alle Seiten in Deutsch und Englisch; neue Seite = dort eintragen.
  Mit der mitgelieferten Schrift misst auch `offscreen` echte Breiten.
- Sichtbar heißen Profile seit 7.0 **Formate**, `home` **Verlauf**, `insights` **Statistik**
  (`docs/glossar.de.md`); Module, Klassen und `settings.json` behalten die alten Namen.
- `fleech/ui/startfenster.py` + `startfortschritt.py` (ohne Qt) — Startfenster (7.1.2), hängt über
  `status.verbinde_startfenster` an `bus.erkennung_geladen`/`ki_status`; mit `--autostart` bleibt es weg.
  `fleech/markenzeichen.py` — das Logo als Geometrie, daraus zeichnen `ui/marke.py` und `make_icons.py`.
- **Widgets erst ins Layout, dann sichtbar schalten:** `setHidden(False)` ohne Elternfenster blitzt als
  eigenes Fenster auf (`tests/test_kein_aufblitzen.py`).
- `fleech/kennzahlen.py` — Kennzahlen je Zeitraum, Wartezeit je Tag, Tempo je KI-Modell.
  `fleech/speicherbedarf.py` — Grafik-/Arbeitsspeicher von Fleech und KI, gemessen bei Windows (PDH).
- **Passt Fleech zum Rechner?** (7.12.0): `fleech/rechner.py` liest Kerne, RAM, Karte und misst kurz das
  Tempo, `fleech/empfehlung.py` entscheidet (Schwellen gemessen, Tabelle im Modulkopf; echte Diktate schlagen
  die Vorhersage), `ui/desktopapp/rechnerwache.py` fragt per `ui/rechnerdialog.py`, nie ungefragt umstellen.
  Ohne Karte ist ein kleineres KI-Modell NICHT schneller. Ladeoptionen für Ollama nur über
  `client.ladeoptionen` (`num_ctx`, `num_thread`): Weicht ein Aufruf ab, lädt Ollama jedes Mal neu.
  `fleech/hookvorrang.py` — Vorrang für den Tastatur-Thread.
- `fleech/varianten.py` — Schreibvarianten desselben Begriffs (Cloud-Code/Claude Code)
  für die Vorschlagskarte; `fleech/profilexport.py` — Profile als JSON sichern/einlesen;
  `fleech/settingsheilung.py`, `fleech/gruende.py` s. o.
- `fleech/llm/schlank.py` — schlanke Fassung (Modell ohne Bildteil) bauen und besorgen; der
  Katalog nennt weiter das Original (ältere Versionen lesen ihn mit), `bevorzugt()` mappt.
- `fleech/llm/modellberater.py` — gibt es ein neueres Modell? (Cloud: `/models` des
  Anbieters; Ollama: Registry + Katalog `fleech/llm/modelle.json`, wird wöchentlich
  von GitHub `main` gelesen — **Empfehlungen dort pflegen**, erreicht alle ohne Update; `empfohlen_ab`
  = erst ab dieser Version).
- `fleech/ui/onboarding.py` (Rahmen, Navigation, Mikrofon) + `fleech/ui/onboardingseiten/`
  (je Seite ein Modul: willkommen/Sprache, ki, taste, modi, verlauf, probediktat).
- `fleech/ui/desktopapp/` — die Teilgebiete von `DesktopApp` als **Mixins**: `profil`,
  `freihand`, `anstupsen` (Stille-Wache des Nudge-Modus), `keinton` (Wache: Mikrofon
  liefert nichts), `modelle`, `modellpruefung` (Wochen-Check auf neuere Modelle), `nachbereitung`, `letztesdiktat`,
  `updatepruefung`, `lebenszyklus`.
- `fleech/ui/overlaypille/` — die Teile der Pille: `konstanten` (Maße/Farben/Zeiten),
  `bausteine` (Waveform, Status-Punkt, Textblase — echte Widgets), und als **Mixins**
  `geometrie` (Position, Ziehen, Presets), `einblendungen` (Transkript, Formeln,
  Fortschritt), `zustand` (Aufnahme, Modus, Profil, Pause).

**Wenn du etwas Neues hinzufügst, leg es an den passenden Ort, nicht dorthin, wo
gerade Platz ist.** Genau daraus sind die Monolithen entstanden — `main_window.py`
hatte 2970 Zeilen, `desktop.py` 1979, `overlay_qt.py` 1409, `settings_window.py` 1379,
`textutils.py` 898. Die Testsuite wacht
inzwischen darüber (`tests/test_ui_struktur.py`, `tests/test_kernstruktur.py`):
Obergrenzen je Datei, Richtung der Abhängigkeiten, und dass ein Teil nie sein Ganzes
importiert. **Reißt eine Grenze, erhöhe nicht die Zahl** — gib dem neuen Thema einen
eigenen Ort.

**Namenskonvention (bewusst gemischt):** Fachbegriffe der Domäne stehen auf Deutsch
(`freihand`, `kontext`, `profil`, `nachbereitung`, `_melde_profilfarbe`), technische
Infrastruktur auf Englisch (`pipeline`, `injection`, `history`, `StateBus`). Grund: Die
App ist deutschsprachig, ihre Fachbegriffe haben keine natürliche englische Entsprechung
(„Freihand" ist nicht „freehand"). Halte dich daran, statt bei jeder neuen Datei neu zu
entscheiden.

## Lieferpflichten — wie DU (Claude) abzuliefern hast

**Diese Kette ist bei JEDER Code-Änderung Pflicht. „Fertig" gibt es erst danach.**
Die App ist plattformfähig (Windows 11 + Linux/Kubuntu, X11); welche Kette gilt,
entscheidet die Plattform, auf der du gerade arbeitest:

**Windows** (venv im Projekt: `.venv`):

1. **Volle Testsuite grün**: `.venv/Scripts/python -m pytest -q` (aktuell rund 2400 Tests).
   Neue Logik = neue/angepasste Tests. Fehlschläge nennst du mit Output, nicht verschweigen.
2. **EXE bauen**: `.venv/Scripts/python packaging/build.py`.
3. **Syncen + Neustart** (PowerShell): Fleech **beenden** (robocopy hängt sonst am
   laufenden Prozess!), `robocopy dist\Fleech %LOCALAPPDATA%\Programs\Fleech /MIR /R:2 /W:2`,
   dann **Verify-Lauf** `robocopy … /MIR /L /R:0 /W:0` — **muss Exit 0** liefern (0 Unterschiede),
   dann Fleech neu starten. (`copy exit: 1` = Dateien kopiert = ok; `verify exit: 0` = synchron.)

   **Beenden immer über `packaging/stop_fleech.py`, nicht per `Stop-Process -Force`.**
   Das Skript bittet die laufende Instanz über den IPC-Kanal, sich selbst zu beenden
   (Exit 0 = weg; Exit 1 = hängt, dann ist ein hartes Kill die Notbremse). Grund: Ein
   hartes Kill kann einen laufenden `settings.save()` treffen. Das hat real mehrfach
   die `settings.json` geleert — beim nächsten Start standen Hotkeys, Profile und
   Wörterbuch auf Vorgabe. Seit v4.9.1 schreibt `UserSettings.save()` atomar
   (Temp + `fsync` + `os.replace`) und legt eine `settings.json.bak` an, aus der
   `load()` bei einer kaputten Datei heilt — der ordentliche Weg bleibt trotzdem Pflicht.

### Wann wird VERÖFFENTLICHT? (nicht bei jeder Änderung)

Die drei Schritte oben gelten immer. Der **Release** (Installer bauen + hochladen)
dauert zusätzlich rund zehn Minuten — oft länger als die Änderung selbst. Deshalb:

- **Patch-Version** (`4.3.1`, `4.3.2`, …) = Kleinigkeit → **kein Release**. Nur Schritte
  1–3, damit die laufende Installation aktuell ist. `packaging/release.py` weigert
  sich bei Patch-Versionen von sich aus (`--force` überstimmt).
- **Minor/Major** (`4.4.0`, `5.0.0`) = genug zusammengekommen → `packaging/release.py`.
  Dann bekommen auch alle anderen Installationen die neuen Sachen auf einmal.

Faustregel für die Nummer: Fehlerbehebung oder Feinschliff → dritte Stelle. Neue
Funktion, geänderte Bedienung oder etwas, das der Empfänger merken soll → zweite.

**`CHANGELOG.md` gehört zu jeder Versionsänderung** — dieselbe Zeile Arbeit wie
`version.py`, nicht ein Extra-Schritt am Ende. Geschrieben für den, der Fleech
*benutzt*: was sich für ihn ändert, nicht welche Funktion umgebaut wurde (das
steht in der Commit-Nachricht). Patch-Versionen bekommen den Zusatz „nicht
einzeln veröffentlicht". `packaging/release.py` zieht den Abschnitt der aktuellen
Version automatisch in die GitHub-Release-Notizen — fehlt er, geht das Release
ohne Erklärung raus. `tests/test_changelog.py` schlägt Alarm, wenn die Version in
`version.py` keinen Eintrag hat.

**Linux** (Projekt liegt auf NTFS → venv liegt AUSSERHALB: `~/.venvs/fleech`;
Neuaufsetzen: `bash packaging/setup-linux.sh` — installiert u. a. pynput bewusst
mit `--no-deps`, weil evdev ohne python3-dev nicht baut und X11 es nicht braucht):

1. **Volle Testsuite grün**: `~/.venvs/fleech/bin/python -m pytest -q`.
2. **Binary bauen**: `~/.venvs/fleech/bin/python packaging/build.py` → `dist/linux/Fleech/Fleech`.
3. **Installieren/Syncen**: Fleech beenden, dann
   `~/.venvs/fleech/bin/python packaging/build.py --install`
   (kopiert nach `~/.local/opt/Fleech`, legt `fleech.desktop` + Icon an), neu starten.

**Beide Plattformen danach**: kurze Zusammenfassung auf Deutsch, dann **auf das OK des
Nutzers warten** — er testet mit echtem Mikrofon/Screen. Nicht den nächsten Block ohne
Freigabe starten. Plattformspezifischen Code immer hinter den bestehenden Nahtstellen
halten (`platformpaths`, `clipboard`, `audiofocus.default_playback_sessions`,
`ui/x11tools`, `ui/autostart`, `singleinstance`) — kein verstreutes `sys.platform`-Geflecht.

**Weitere feste Regeln:**

- **Tests fassen nie echte Nutzerdaten an:** `tests/conftest.py` leitet den Datenordner um, bevor das
  erste `fleech`-Modul geladen wird. Nie `monkeypatch.undo()` (hebt auch diesen Schutz auf), sondern
  `with monkeypatch.context()`; `tests/test_testschutz.py` wacht.
- **LLM-/Prompt-Änderungen live gegen Ollama prüfen** (kurzes Skript, echter `ChatClient`),
  nicht nur Unit-Tests — Unit-Tests mocken das LLM.
- **Bugs aus dem Log diagnostizieren, nicht raten**: `%APPDATA%\Fleech\fleech.log`
  (Windows) bzw. `~/.config/Fleech/fleech.log` (Linux). Immer erst den echten Verlauf
  lesen, bevor du eine Ursache behauptest. Seit 6.3.0 steht dort kein Diktattext mehr —
  braucht die Diagnose den Text, den Nutzer „Diktattexte ins Protokoll" einschalten lassen.
- **UI-Änderungen offscreen rendern und ansehen** (siehe Fallen), nicht blind bauen.
- **Ehrlich berichten**: was getestet/übersprungen wurde, was verifiziert ist. Kein Hedging
  bei Verifiziertem, keine „erledigt"-Behauptung bei fehlgeschlagenen Schritten.
- **Version**: `fleech/version.py` (`APP_VERSION`). Bei bewusst neuen Releases hochziehen.

## Qt-/Windows-Fallen (real aufgetreten — beachten!)

- **Referenzzyklus-Crash**: Ein Lambda, das `self` (Qt-Parent) fängt und als Attribut in
  einem Kind-Widget liegt → Python-Zyklus → Widgets sterben per GC in undefinierter
  Reihenfolge → sporadische, wandernde „access violation" (Crash-Ort ≠ Ursache). Fix:
  nur das reine Dataclass fangen (`_ref = settings; lambda: getattr(_ref, …)`).
- **Letzte Referenz im Signal loslassen** (7.7.0): Hält Python als Einziger ein Fenster und gibt es in
  `focusChanged` (oder einem Ereignisfilter) frei, stirbt es, während Qt noch darauf zugreift → Heap
  beschädigt, Absturz ganz woanders. Fix: Referenz per `QTimer.singleShot(0, …)` abgeben. Findet sich nur,
  wenn **alle Tests in einem Prozess** laufen (wie auf GitHub) — vor jedem Release einmal so laufen lassen.
- **Layouts in PySide** (7.9.0): Ein schon gefülltes Layout einzuhängen, `layout.itemAt()` und
  `widget.screen()` lassen Python Objekte halten, die Qt gehören → Heap beschädigt beim Abbau. Layout
  **erst einhängen, dann füllen**; Kinder über `tabfolge.teile_von` lesen (`tests/test_ui_struktur.py`).
- **Edit-Falle**: Eine Methode mitten in `__init__` einfügen schiebt Konstruktor-Code in
  den Methodenrumpf (gleiche Einrückung) → `AttributeError` → Access Violation. Methoden
  ans Klassenende hängen oder den ganzen Konstruktor als `old_string` nehmen.
- **Offscreen-Rendering**: `offscreen`-Plattform hat keine Systemschriften → Bilder über die echte
  Plattform rendern und `widget.grab()` **ohne** `show()` nutzen. Für Sichtbarkeits-Checks
  `isHidden()` statt `isVisible()` (Letzteres ist ohne gezeigtes Fenster immer False).
- **QSS-Kaskade**: Container per `objectName` scopen (`QFrame#card{…}`) — ein unscoped
  `QFrame{…}` kaskadiert auf alle Kind-QLabels und malt Pillen dahinter.
- **HiDPI**: Pixmaps in Gerätepixeln rendern (`size*dpr`) + `setDevicePixelRatio(dpr)`,
  sonst blockig auf skalierten Displays.
- **Tooltips im inaktiven Fenster** (Overlay): `WA_AlwaysShowToolTips` setzen, sonst
  unterdrückt Qt sie. Eigene Tooltip-Positionierung UNTER dem Cursor (nicht darüber, sonst
  schließt er sofort).
- **Robocopy hängt**, wenn `Fleech.exe` läuft → immer erst beenden.
- **Titelleiste/Chevrons**: dunkle Titelleiste via DWM (`fleech/ui/titlebar.py`);
  Combo/Spinbox-Pfeile via generierte Chevron-Icons (`fleech/ui/chevron.py`,
  `apply_chevrons()` ersetzt `__CHEV_*__`-Platzhalter im QSS) statt CSS-Border-Dreiecken.

## Kontext / Grenzen

- StateBus-Signale (`fleech/ui/state.py`) übertragen Worker-Thread → UI thread-sicher.
- Der Nutzer erledigt echte Mikrofon-/Hotkey-Tests selbst; Fixture-Tests nutzen TTS-WAVs.
- Entscheidungen und gelöste Bugs stehen in `CHANGELOG.md` und in den Commit-Nachrichten: dort nachsehen, statt Vergangenes neu herzuleiten.
