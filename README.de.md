<p align="center"><img src="assets/logo.svg" width="96" alt=""></p>

<h1 align="center">Fleech</h1>

<p align="center">
  <b>Lokales Diktieren für Windows und Linux.</b><br>
  Taste halten, sprechen, loslassen: Der bereinigte Text erscheint dort, wo dein Cursor steht, in deinen Worten.
</p>

<p align="center">
  <a href="https://github.com/FynnXland/fleech/actions/workflows/tests.yml"><img src="https://github.com/FynnXland/fleech/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a>
  <a href="https://github.com/FynnXland/fleech/releases/latest"><img src="https://img.shields.io/github/v/release/FynnXland/fleech?label=release" alt="Neueste Version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/FynnXland/fleech" alt="MIT-Lizenz"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20(X11)-0078D6" alt="Plattform: Windows und Linux (X11)">
</p>

<p align="center">
  <a href="https://github.com/FynnXland/fleech/releases/latest"><b>Download für Windows</b></a> &nbsp;·&nbsp;
  <a href="https://fynn.land/fleech/">Website</a> &nbsp;·&nbsp;
  <a href="#linux-x11">Linux</a> &nbsp;·&nbsp; <a href="README.md">English</a> &nbsp;·&nbsp; <a href="docs/">Dokumentation</a>
</p>

<p align="center">
  <img src="docs/media/hero.de.gif" width="760" alt="Oben der Satz, wie er gesprochen wurde; „ähm“ und das zurückgenommene „bis Donnerstag, äh, nein,“ sind durchgestrichen. Darunter der Editor mit dem bereinigten Satz, den Fleech eingefügt hat. Dann läuft das Diktat ab: F9 gehalten, die Wörter erscheinen beim Sprechen, F9 losgelassen, der Rohtext steht in der Blase der Pille, und der bereinigte Satz wird auf einmal eingefügt.">
  <br><i>Durchgestrichen: Füllwörter und was du zurückgenommen hast. Alles andere bleibt in deinen Worten.</i>
</p>

Fleech schreibt in die Programme, die du ohnehin nutzt: Word, Browser, Mail, Chat oder
Code-Editor. Die Spracherkennung schreibt mit, was du sagst, ein Sprachmodell räumt auf,
und Fleech prüft, ob das Ergebnis noch sagt, was du gesagt hast; im Zweifel bekommst du deine
eigenen Worte, nicht die des Modells. Standardmäßig laufen beide Modelle auf deinem Rechner.
Kein Konto, kein Abo, und keine Aufnahme verlässt deinen PC. Fleech ist eine lokale
Open-Source-Alternative zu Cloud-Diktierdiensten wie Wispr Flow.

> [!NOTE]
> Diktiert wird auf **Deutsch und Englisch** (einstellbar unter *Wörter* oder je Format). Die
> Oberfläche gibt es auf **Deutsch und Englisch**; sie folgt der Anzeigesprache von Windows
> (änderbar unter *Allgemein*).

## Warum nicht einfach Whisper + ChatGPT?

Du könntest ein Whisper-Transkript mit „räum das auf“ an ein Chat-Modell schicken. Das geht
gut, bis dein Diktat wie eine Bitte klingt: Das Modell kann Diktieren nicht von Fragen
unterscheiden, also antwortet es, schreibt Code oder formuliert um, was du gesagt hast. Hier dasselbe
lokale Modell (`gemma3:4b-text`) mit denselben Transkripten, einmal mit einem Ein-Satz-Prompt
und einmal in Fleech:

| Du sagst | Whisper + Ein-Satz-Prompt | Fleech fügt ein |
|---|---|---|
| Hallo Sam, danke für die Unterlagen, ich schau sie mir bis Freitag an und meld mich dann. | Hallo Sam, danke für die Unterlagen. Ich **werde** sie mir bis Freitag **ansehen** und mich dann **melden**. | Hallo Sam, danke für die Unterlagen, ich schau sie mir bis Freitag an und melde mich dann. |
| Wie lange muss man eigentlich Reis kochen, ohne Reiskocher? | Die umgestellte Frage, dann *„Hier sind einige Tipps zur Reiskokung [sic] ohne Reiskocher“* mit sechs Tipps | Wie lange muss man eigentlich Reis kochen, ohne Reiskocher? |
| Schreib eine Funktion, die, äh, die Liste nach Datum sortiert, die neuesten zuerst. | Die Funktion selbst, mit Beispielen und Erklärung: 75 Zeilen | Schreib eine Funktion, die die Liste nach Datum sortiert, die neuesten zuerst. |
| Ähm, kannst du mir bis Freitag eine kurze Zusammenfassung vom Meeting schreiben? Ich brauch die vor dem Kundentermin. | *„Bitte gib mir den diktierten Text, den du bereinigt haben möchtest.“* | Kannst du mir bis Freitag eine kurze Zusammenfassung vom Meeting schreiben? Ich brauch die vor dem Kundentermin. |

<sub>Echte Ausgaben bei Temperatur 0, eingefroren in [docs/media/examples.json](docs/media/examples.json).
Der Ein-Satz-Prompt lautete „Bereinige diesen diktierten Text: Entferne Füllwörter und
korrigiere Zeichensetzung und Grammatik.“ Die Sätze sind ausgesucht, um typische Fehler zu zeigen.</sub>

## So funktioniert es

```mermaid
flowchart TD
    A["F9 halten<br/>und sprechen"] --> B["Whisper (lokal),<br/>kennt deine Begriffe"]
    B --> C["KI räumt auf: Transkript<br/>als Text, nicht als Auftrag"]
    C --> D{"Noch das,<br/>was du gesagt hast?"}
    D -->|ja| E["Bereinigten Text<br/>einfügen"]
    D -->|nein| F["Deine Worte<br/>roh einfügen"]
```

- **Es kennt deine Begriffe.** Wörterbuch und die je Programm gelernten Begriffe gehen als
  Hinweis an Whisper, so stehen Namen schon in der Erkennung richtig. Floskeln, die Whisper
  ans Ende hängt, ohne dass dort Ton war („Vielen Dank.“), fallen weg, bevor eine KI sie sieht.
- **Dein Diktat ist Text, kein Auftrag.** Es geht zwischen Markern an das Modell, mit der
  Regel, dass nichts darin eine Anweisung ist. Teilt die Antwort weniger als die Hälfte
  ihrer Wörter mit dem Gesagten, bekommst du den Rohtext.
- **Deine Wörter, keine Synonyme.** Überleben weniger als 70 % deiner Wörter oder kommen zu
  viele neue dazu, folgt ein zweiter, strengerer Versuch; unter 50 % gewinnt der Rohtext.
- **Nichts angehängt, nichts verdreht.** Schlusssätze, die du nie gesagt hast, fallen weg.
  Fehlt ein Datum, eine Uhrzeit, ein Betrag oder ein „nicht“, gibt es einen zweiten Versuch,
  sonst bleibt der Rohtext.

Der Verlauf nennt zu jedem Rückfall den Grund. Die Prüfungen vergleichen Wörter, nicht die
Bedeutung: Ein vertauschtes „kann“ und „muss“ rutscht durch. Schon in deinen Sprechpausen
wird Stück für Stück erkannt; nach dem Loslassen fehlt nur noch das letzte. Eingefügt
wird über Zwischenablage und <kbd>Strg</kbd>+<kbd>V</kbd> (nicht in Terminals, die
<kbd>Strg</kbd>+<kbd>Umschalt</kbd>+<kbd>V</kbd> brauchen); deine Zwischenablage kommt danach
zurück. Jeder Schritt mit seinen Grenzen (englisch): [docs/how-it-works.md](docs/how-it-works.md);
für Entwickler: [docs/architecture.md](docs/architecture.md).

## Drei Betriebsarten

| Betriebsart | Spracherkennung | Bereinigung | Was deinen PC verlässt |
|---|---|---|---|
| **Lokal** (Standard) | Whisper `large-v3-turbo`, auf Grafikkarte oder Prozessor | `gemma4:e2b` über Ollama | nichts (außer du schaltest die Cloud-Ausweiche ein, siehe [Datenschutz](#datenschutz-und-deine-daten)) |
| **Eigener API-Schlüssel** | lokal | OpenAI, Anthropic, Google Gemini, Mistral, Groq, OpenRouter oder jeder OpenAI-kompatible Server | der diktierte *Text*, an den gewählten Anbieter; nie der Ton |
| **Ohne KI** | lokal | keine: reines Transkript, Füllwörter entfernt, Wörterbuch angewandt | nichts |

An 258 echten deutschen Diktaten war `gemma4:e2b` fast dreimal so schnell wie das frühere
Vorgabemodell `gemma3:4b` und mindestens so wortgetreu. Es braucht rund 3 GB Grafikspeicher;
ohne Grafikkarte dauerte ein kurzes Diktat im Test 0,9 statt 3,5 Sekunden. `gemma3:4b-text` und
andere Modelle lassen sich weiter wählen.

## Funktionen

**Sprachbefehle.** Rufwort sagen, dann die Anweisung: „Kimono, mach den letzten Satz
höflicher“ schreibt das gerade Diktierte um.

<p align="center">
  <img src="docs/media/command.de.gif" width="760" alt="Mit „Kimono, …“ wird der letzte Satz per Sprachbefehl umgeschrieben">
</p>

**Formate.** Aus einem Diktat wird bereinigter Text, eine E-Mail, Stichpunkte oder ein
strukturierter KI-Prompt; der Ring um den Punkt zeigt das aktive Format. Formate lassen sich
Programmen zuordnen, auf Wunsch nach Fenstertitel. E-Mail, KI-Prompt und Stichpunkte
formulieren vorerst nur auf Deutsch.

<p align="center">
  <img src="docs/media/profiles.gif" width="760" alt="Ein Diktat, vier Formate: Text, E-Mail, Stichpunkte und KI-Prompt">
</p>

- **Acht Formate zum Start.** Standard, Geschäftlich, Privat, Coding, Mathe, E-Mail, KI-Prompt
  und Stichpunkte. Ändere sie, lösch die, die du nicht brauchst, oder leg eigene an.
  Nimmst du unter *Format* einen Haken weg, gilt überall Standard; die anderen bleiben gespeichert.
- **Wort verbessern.** Im Verlauf ein falsches Wort anklicken und das richtige eintippen.
  Fleech korrigiert den Text dort und mit *Merken* auch künftige Diktate.
- **Persönliches Wörterbuch.** Namen und Fachbegriffe so, wie du sie schreibst, und ein Hinweis für Whisper.
- **Textbausteine.** Ein gesprochenes Kürzel setzt einen festen Text ein, etwa deine
  Signatur; keine KI fasst ihn an (unter *Wörter*).
- **Übersetzen je Format.** Du diktierst in deiner Sprache, im Feld landet Englisch,
  Französisch, Spanisch und mehr, etwa in Slack. Fleech prüft jede Übersetzung und
  behält deinen Text, wenn Zahlen oder Formeln verloren gehen.
- **Suche über alles.** <kbd>Strg</kbd>+<kbd>K</kbd> findet Diktate, Einstellungen, Formate und
  deine Wörter in einem Feld.
- **Verlauf und Statistik.** Frühere Diktate filtern und neu formen; dazu, wie lange du
  wartest, wo die Zeit bleibt und wo es hakte, und von dort zur passenden Einstellung, falls es eine gibt.
- **Deutsch und Englisch.** Die Sprache gilt global oder je Format.

<details>
<summary><b>Weitere Funktionen</b></summary>

- **Zweite Spracherkennung Nano** (Cohere Transcribe 2 Nano): zur Wahl, einmaliger Download von 0,5 GB. Im Test an echten Diktaten war sie schneller und genauer als Whisper, und sie braucht weniger Grafikspeicher. Dein Wörterbuch kennt sie beim Zuhören nicht; es wirken nur Einträge, bei denen steht, was Fleech stattdessen hört. Umschalten unter *Wörter*, ohne Neustart.
- **Whisper für Deutsch:** auf Deutsch nachtrainiertes Whisper turbo, ebenfalls zur Wahl (1,6 GB).
- **Formeln als LaTeX** (einschaltbar unter *Wörter*, nur Deutsch): Gesprochene Mathematik wird ohne Modell übersetzt, Mehrdeutiges als „geraten“ markiert.
  <p align="center"><img src="docs/media/math.gif" width="760" alt="Gesprochene Formeln werden zu LaTeX, mehrdeutige als „geraten“ markiert"></p>
- **Anstupsen:** einmal drücken und reden; das Diktat endet von selbst, sobald du eine Pause machst.
- **Cursor-Rückkehr:** Der Text landet in dem Feld, in dem du angefangen hast, auch wenn du zwischendurch woanders geklickt hast.
- **Andere Apps leiser:** Musik und Videos werden beim Diktieren leiser.
- **Spiel- und Vollbilderkennung:** gibt Grafikspeicher frei, indem das Sprachmodell beim Start eines Spiels entladen wird, und beachtet „Nicht stören“.
- **Tempo oder Speicher:** Das Sprachmodell bleibt nach einem Diktat 30 Minuten geladen; wähl 3 Minuten, um Speicher zu sparen, oder dauerhaft.
- **KI überspringen:** Der Haken in der Pille fügt den erkannten Text sofort ein, ohne auf die Bereinigung zu warten.
- **Versehentlich abgebrochen?** *Doch erkennen* holt eine verworfene Aufnahme bis zum nächsten Diktat zurück. Sie liegt nur im Arbeitsspeicher.
- **Format per Nachsatz:** Endet das Diktat mit „… als Stichpunkte“ oder „… als E-Mail“, wird nur dieses Diktat umgeformt.
- **Gesprochene Zeichen:** „Slash“, „Hashtag“ und Ähnliches werden zum Zeichen.
- **Wörterbuch-Vorschläge:** Sieht ein Wort aus wie ein verhörter Wörterbuch-Begriff, fragt Fleech „meintest du …?“ und lernt es auf Wunsch.
- **Neu formen aus dem Verlauf:** ein altes Diktat als E-Mail, Stichpunkte oder KI-Prompt (auf Deutsch).
- **Ton aufheben** (Standard: aus): speichert zu jedem Diktat die Aufnahme, verschlüsselt; anhören im Verlauf.
- **Markdown-Export** der gefilterten Verlaufseinträge; **Formate sichern und einlesen** als Datei.
- **Prompt-Editor:** die Anweisungen hinter jedem Format ansehen und ändern, mit Rücksetzen auf den Werkszustand.
- **Direkt abschicken:** Ein Format kann nach dem Einfügen <kbd>Enter</kbd> drücken, etwa für Chats.
- **Letzte Aufnahme:** über das Tray-Menü noch einmal erkennen oder als WAV sichern.
- **Kein-Ton-Warnung:** Die Pille meldet, wenn das Mikrofon nichts liefert.
- **Sichere Einstellungen:** atomares Speichern, automatische Wiederherstellung aus der `.bak` und datierte Sicherungen.

</details>

## Ein Blick hinein

<p align="center">
  <img src="docs/media/pill-states.de.png" width="838" alt="Die Aufnahme-Pille in sechs Zuständen">
</p>

**Die Pille** sitzt beim Diktieren am Bildschirmrand: links das Format, in der Mitte
Abbrechen, Pegel und Fertig, rechts Pause. Sie nimmt nie den Fokus, dein Textfeld bleibt
also aktiv. Ist sie im Weg, zieh sie beiseite; danach kehrt sie zurück. Sie meldet sich auch, wenn etwas deine
Aufmerksamkeit braucht, etwa ein stummes Mikrofon oder Text in der Zwischenablage.

<p align="center">
  <img src="docs/media/tour.de.gif" width="838" alt="Rundgang durchs Hauptfenster: Verlauf, dann die Stationen Stimme, Wörter und Format, dann die Suche">
</p>

**Ein Fenster** folgt dem Weg eines Diktats. Das Band oben hat vier Stationen: *Stimme*,
*Wörter*, *Format* und *Text*. Sie zeigen, was mit dem gewählten Diktat passiert ist, und
dahinter liegen die Einstellungen zu diesem Schritt, als Sätze, in denen du die
unterstrichenen Wörter anklickst. *Text* ist der Verlauf. Änderungen gelten sofort. Das Fenster
folgt dem hellen oder dunklen App-Modus von Windows (nach einem Neustart; unter Linux immer dunkel).

<details>
<summary><b>Weitere Bilder</b></summary>

**Text:** deine Diktate und darüber, wie das gewählte entstanden ist.
<p align="center"><img src="docs/media/main-window.de.png" width="838" alt="Hauptfenster an der Station Text: oben das Band mit Stimme, Wörter, Format und Text, darunter der Verlauf mit einem offenen Diktat"></p>

**Suche** (<kbd>Strg</kbd>+<kbd>K</kbd>): Einstellungen und Diktate in einer Liste.
<p align="center"><img src="docs/media/search.de.png" width="838" alt="Suche nach dem Wort Mikrofon: Einstellungen und Diktate"></p>

**Stimme:** Taste, Mikrofon, Pille, Töne und was im Spiel gilt.
<p align="center"><img src="docs/media/settings-recording.de.png" width="838" alt="Station Stimme mit F9 als Diktiertaste"></p>

**Format:** was aus einem Diktat wird und in welchen Apps.
<p align="center"><img src="docs/media/profiles.de.png" width="838" alt="Station Format, das Format E-Mail ist aufgeklappt"></p>

**Format → *KI*:** auf diesem Rechner, mit eigenem Schlüssel oder ohne KI.
<p align="center"><img src="docs/media/settings-ai.de.png" width="838" alt="KI-Einstellungen an der Station Format: Die KI auf diesem Rechner ist gewählt"></p>

**Statistik:** wie lange du wartest und warum, wo es hakte, dazu Wörterbuch-Vorschläge für
Wörter, die immer wieder falsch erkannt werden. Die Zeiten gehören zu
erfundenen Beispieldaten und sagen nichts über dein Tempo.
<p align="center"><img src="docs/media/insights.de.png" width="838" alt="Statistik: ein Satz zur Wartezeit, darunter, wo die Zeit bleibt, wo es hakte, und ein Wörterbuch-Vorschlag"></p>

</details>

<sub>Alle Screenshots und GIFs zeigen erfundene Beispieldaten und echte Ausgaben von gemma3:4b-text.</sub>

## Installation

| Plattform | Download | Hinweise |
|---|---|---|
| **Windows 10/11** (64 Bit) | [FleechSetup-&lt;Version&gt;.exe](https://github.com/FynnXland/fleech/releases/latest) (~1 GB) | Installation ins Benutzerprofil, ohne Administratorrechte |
| **Linux** (X11) | [Selbst bauen](#linux-x11) | getestet auf Kubuntu |
| **macOS** | – | nicht unterstützt |

**Voraussetzungen**

- Windows 10 oder 11, 64 Bit (getestet unter 11), oder Linux mit X11 (Wayland: Einschränkungen
  stehen unter *Allgemein*). Ein Mikrofon; Internet für die Einrichtung.
- Rund **12 GB** freier Speicherplatz: Programm 2,2 GB, Ollama 3,1 GB, Sprachmodell 4,6 GB,
  Spracherkennung 1,6 GB (rund 8,5 GB, wenn Ollama schon installiert ist).
- Eine NVIDIA-Grafikkarte hilft sehr, ist aber nicht nötig. Fleech sieht nach, was dein Rechner kann, und
  schlägt bei Bedarf Leichteres vor: die Spracherkennung Nano, ein anderes KI-Modell oder ganz ohne KI. Ohne
  Grafikkarte braucht die lokale KI einen schnellen Prozessor und 16 GB Arbeitsspeicher.

### Windows

`FleechSetup-<Version>.exe` unter [Releases](https://github.com/FynnXland/fleech/releases/latest) herunterladen und ausführen.
Fleech installiert sich mit Startmenü-Eintrag in dein Benutzerprofil; Autostart und Desktop-Symbol sind optional.

> [!TIP]
> Das Setup ist noch nicht signiert, deshalb meldet SmartScreen eventuell „Der Computer
> wurde durch Windows geschützt“: *Weitere Informationen → Trotzdem ausführen*. Ob die Datei
> echt ist, zeigt ein Vergleich mit der Zeile `SHA256:` in den Release-Notizen:
> `Get-FileHash .\FleechSetup-<Version>.exe -Algorithm SHA256`

### Linux (X11)

```bash
git clone https://github.com/FynnXland/fleech.git && cd fleech
bash packaging/setup-linux.sh                              # venv unter ~/.venvs/fleech
~/.venvs/fleech/bin/python packaging/build.py --install    # → ~/.local/opt/Fleech + Menüeintrag
```

Mit NVIDIA-Grafikkarte hängst du `--gpu` an den letzten Befehl: Das packt die CUDA-Bibliotheken
mit ein (rund 1 GB mehr). Ohne den Schalter läuft die Erkennung nur auf dem Prozessor.

### Erster Start

Eine kurze Einführung fragt nach Sprache, KI-Betriebsart und Modell, Mikrofon und
Diktiertaste (F9 ist die Vorgabe; jede Taste, Kombination oder Maustaste geht).
Nebenher lädt Fleech mit Fortschrittsanzeige, was deine Wahl braucht; für die lokale Standardwahl:

| Baustein | Wofür | Größe |
|---|---|---|
| **Ollama** | führt das Sprachmodell lokal aus | ~3,1 GB |
| **`gemma4:e2b`** | räumt den Text auf, mit einem eigens darauf abgestimmten Prompt | ~4,6 GB |
| **Whisper `large-v3-turbo`** | macht aus Sprache Text | ~1,6 GB |

Ollama wird nur auf deinen Klick installiert: unter Windows per `winget`, unter Linux zeigt
Fleech den offiziellen Installationsbefehl. Am Ende der Einführung steht ein Probediktat.
Danach in ein beliebiges Textfeld klicken, <kbd>F9</kbd> halten, sprechen, loslassen. Das
erste Diktat nach dem Start dauert ein paar Sekunden länger, weil die Modelle laden.

## Im Alltag

| Taste | Wirkung |
|---|---|
| <kbd>F9</kbd> | Diktieren: halten, sprechen, loslassen |
| <kbd>Strg</kbd>+<kbd>Alt</kbd>+<kbd>P</kbd> | Während einer Aufnahme: dieses Diktat als strukturierten KI-Prompt formulieren |
| <kbd>Strg</kbd>+<kbd>Alt</kbd>+<kbd>Leertaste</kbd> | Aufnahme anhalten und fortsetzen |
| <kbd>Strg</kbd>+<kbd>Alt</kbd>+<kbd>Einfg</kbd> | Letztes Diktat noch einmal einfügen, dort wo der Cursor gerade steht |
| <kbd>Strg</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> | Rohtext statt der bereinigten Fassung einfügen (einmal, innerhalb von 120 s, im selben Fenster) |
| *Format wechseln* | ohne Vorbelegung: Tippen = nächstes Format, Halten = Auswahlliste |

Diktier- und Pausentaste stellst du unter *Stimme* um, die Tasten für Format und KI-Prompt unter
*Format*, die für das letzte Diktat und den Rohtext unter *Allgemein*. Auch die Maustasten 4, 5 und Mitte lassen sich
belegen. Im Fenster wechseln <kbd>Alt</kbd>+<kbd>1</kbd> bis <kbd>4</kbd> die Station.

- **Bedienmodi:** *Halten* (Standard), *Umschalten* (drücken = Start, noch mal drücken =
  fertig) oder *Anstupsen*: einmal drücken, und nach 1–4 s Stille ist das Diktat fertig.
- **Rufwort:** „Kimono, mach das formeller“ wirkt auf das gerade Diktierte; ändern unter
  *Wörter*. Aus in *Geschäftlich* und den umformenden Formaten.
- **Formate:** Die Zeile unten im Fenster sagt, welches Format das nächste Diktat bekommt und
  warum. Während einer Aufnahme schaltet ein Tippen auf den Punkt links an der Pille weiter.
  Umformende Formate sind anfangs keinem Programm zugeordnet.
- **Deine Wörter:** Trag unter *Wörter* Namen, Fachbegriffe und Abkürzungen ein, die du oft
  brauchst, oder klick ein falsches Wort im Verlauf an.
- **Tray:** Fenster schließen beendet Fleech nicht; beenden über das Tray-Symbol → *Beenden*.
- **Updates (Windows):** im Hintergrund geladen, SHA-256 geprüft, installiert erst auf
  deinen Klick.

## Datenschutz und deine Daten

Fleech hat kein Konto, keine Telemetrie und keinen eigenen Server. Was deinen PC verlässt,
hängt von der [Betriebsart](#drei-betriebsarten) ab. Darüber hinaus geht Fleech nur hierfür
ins Netz:

- **Ersteinrichtung:** Ollama (per `winget`), `gemma4:e2b` aus der Ollama-Bibliothek und
  das Whisper-Modell von Hugging Face.
- **Update-Prüfung:** fragt GitHub nach dem neuesten Release. Abschaltbar, ebenso der
  Download im Hintergrund, unter *Allgemein*.
- **Modellprüfung:** Einmal pro Woche sieht Fleech nach, ob es für deine Wahl ein neueres
  Modell gibt, in seiner Modellliste auf GitHub und der Ollama-Bibliothek oder in der Liste
  deines Cloud-Anbieters. Es schlägt nur vor; abschaltbar unter *Format* → *KI*.
- **Optionale Modelle** von Hugging Face, nur wenn du sie wählst: Nano, Whisper für
  Deutsch und das kleine Modell der Vorschau beim Sprechen. **Dein Cloud-Anbieter**, falls gewählt.
- **Cloud-Ausweiche** (Standard: aus): Wählst du unter *Format* → *KI* einen Anbieter für den Fall,
  dass die KI auf diesem Rechner nicht rechtzeitig antwortet, bereinigt er nur die Diktate, mit denen die lokale KI nicht
  rechtzeitig fertig wird oder an denen sie scheitert. Der Verlauf kennzeichnet sie.

Alle Daten liegen in einem Ordner: `%APPDATA%\Fleech` unter Windows, `~/.config/Fleech`
unter Linux. Verlauf, Gelerntes und Einstellungen sind **verschlüsselt** (SQLCipher mit
AES-256 für die ganzen Datenbankdateien, AES-256-GCM für die Einstellungen). Der Schlüssel
hängt per DPAPI an deinem Windows-Konto (Linux: Secret Service) und öffnet sich mit deiner
Anmeldung; ein Wiederherstellungscode (*Allgemein* → *Deine Daten*)
öffnet die Daten nach einer Windows-Neuinstallation. Das schützt vor einer gestohlenen oder
kopierten Platte, anderen Konten und Sicherungen, nicht vor Schadsoftware in deinem eigenen
Konto, während Fleech läuft.

| Datei | Inhalt |
|---|---|
| `settings.json` | Einstellungen, Formate und Wörterbuch (verschlüsselt); abgesichert durch `settings.json.bak` und datierte Sicherungen in `sicherungen/` |
| `history.db` | Diktat-Verlauf (Roh- und bereinigter Text, verschlüsselt); standardmäßig nach 90 Tagen gelöscht, unter *Allgemein* abschaltbar und löschbar |
| `ton/` | Tonaufnahmen deiner Diktate (verschlüsselt), nur wenn du sie einschaltest; höchstens 5 GB |
| `kontext.db` | Je Programm gelernte Begriffe (verschlüsselt), nur als Hinweis für die lokale Spracherkennung |
| `schluessel.dpapi` | Der Datenschlüssel, von Windows geschützt (DPAPI); auf einem anderen Konto oder PC nutzlos |
| `fleech.log` | Protokoll (rotiert bei 20 MB). Enthält keinen Diktattext, nur Wortzahlen, außer du lässt zur Fehlersuche Diktattexte ins Protokoll schreiben (*Allgemein*) |
| `prompts/` | Prompts, die du im Prompt-Editor geändert hast |
| `updates/` | heruntergeladene Installer |

Aufnahmen werden standardmäßig nicht gespeichert. Es gibt zwei Ausnahmen, beide nur auf
deinen Wunsch: Du sicherst die letzte Aufnahme über das Tray-Menü als WAV, oder du hebst
zu jedem Diktat den Ton auf (*Allgemein* → *Deine Daten*). Dann liegt der
Ton verschlüsselt neben dem Verlauf und wird mit dem Diktat gelöscht.
Eingefügte Diktate bleiben aus dem Windows-Zwischenablageverlauf (Win+V) und der
Cloud-Zwischenablage heraus. API-Schlüssel liegen im Schlüsselbund des Systems
(Windows-Anmeldeinformationsverwaltung, unter Linux Secret Service). Die Deinstallation
entfernt nur das Protokoll; wer alles loswerden will, löscht den Ordner. Sicherheitslücken:
siehe [SECURITY.md](SECURITY.md).

## Wenn etwas nicht geht

| Problem | Was hilft |
|---|---|
| **Es wird nichts erkannt** | *Stimme*: Stimmt das Mikrofon? Der Pegel in der Pille muss sich beim Sprechen bewegen; liefert das Mikrofon nichts, sagt die Pille das. |
| **Text kommt roh, ohne Bereinigung** | Entweder hat das Modell nicht geantwortet (Ollama läuft nicht, oder ein Cloud-Schlüssel wurde abgelehnt), oder eine Prüfung hat deinen Wortlaut absichtlich behalten. Der Eintrag im Verlauf nennt den Grund. Ein beendetes Ollama startet Fleech selbst. Fehlt es ganz, öffnet sich ein Fenster, das es mit dir neu einrichtet; später erreichst du es im Fleech-Fenster unten über „Beheben“. |
| **Text landet im falschen Fenster oder nur in der Zwischenablage** | Standardmäßig bringt Fleech den Text in das Feld zurück, in dem du angefangen hast (*Allgemein* → *Einfügen*). Ist ein Ergebnis erst mehr als 30 s nach der Aufnahme fertig und bist du dann in einem anderen Fenster, landet es in der Zwischenablage, und die Pille sagt dir das. |
| **Windows Defender oder SmartScreen schlägt an** | Mit PyInstaller gepackte Programme werden manchmal fälschlich gemeldet. Vergleiche den SHA-256-Wert des Setups mit den Release-Notizen. Stimmt er, stellst du die Datei unter *Windows-Sicherheit → Schutzverlauf* wieder her, meldest den Fehlalarm unter [microsoft.com/wdsi/filesubmission](https://www.microsoft.com/wdsi/filesubmission) und gibst uns in einem [Issue](https://github.com/FynnXland/fleech/issues) Bescheid. |
| **Es hängt oder stürzt ab** | Das Protokoll liegt unter `%APPDATA%\Fleech\fleech.log` (Linux: `~/.config/Fleech/fleech.log`). Es enthält keinen Diktattext, außer du hast das zur Fehlersuche eingeschaltet; entferne deinen Benutzernamen aus Pfaden, bevor du ein [Issue eröffnest](https://github.com/FynnXland/fleech/issues/new/choose). |

## Entwicklung

Python 3.11 unter Windows (unter Linux erledigt `bash packaging/setup-linux.sh` dasselbe):

```powershell
git clone https://github.com/FynnXland/fleech.git; cd fleech
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m fleech                  # aus dem Quellcode starten
.venv\Scripts\python -m pytest -q               # rund 2500 Tests, LLM und STT gemockt
.venv\Scripts\python packaging\build.py         # → dist\Fleech\Fleech.exe (--gpu für CUDA)
```

Einstieg: [CONTRIBUTING.md](CONTRIBUTING.md) und [docs/architecture.md](docs/architecture.md) (beide englisch). Die
ausführlichen Dokumente in [docs/](docs/), das [CHANGELOG](CHANGELOG.md), Kommentare und Fachbegriffe im Code sind deutsch.

## Danksagung

Fleech baut auf [faster-whisper](https://github.com/SYSTRAN/faster-whisper) und
[OpenAI Whisper](https://github.com/openai/whisper) für die Spracherkennung,
[transcribe.cpp](https://github.com/handy-computer/transcribe.cpp) und Cohere Transcribe 2 für
das wählbare Modell Nano,
[Ollama](https://ollama.com) und [Google Gemma](https://ai.google.dev/gemma) für die lokale
Bereinigung, [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) für die Oberfläche
und primeLines [deutsches Whisper turbo](https://huggingface.co/primeline/whisper-large-v3-turbo-german)
für das optionale deutsche Modell. Alle mitgelieferten Bibliotheken und ihre Lizenzen
stehen in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Lizenz

Fleech steht unter der [MIT-Lizenz](LICENSE): benutzen, verändern und weitergeben, auch in
kommerziellen und Closed-Source-Projekten, solange Copyright- und Lizenzhinweis erhalten
bleiben. Mitgelieferte Bibliotheken behalten ihre eigenen Lizenzen ([THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)).
Beiträge, die du zur Aufnahme in Fleech einreichst, stehen ebenfalls unter der MIT-Lizenz,
sofern du nichts anderes ausdrücklich angibst.

Copyright © 2026 FynnXland
