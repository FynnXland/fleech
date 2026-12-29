# Fleech architecture

Status: 7.9.0. This page is for contributors. It explains how a dictation travels through
the code, which thread does what, and where things live. The source code is the final
authority. For every feature and setting in detail, read [concept.de.md](concept.de.md)
(German); the deep dives linked below go further on single topics. What happens to a
dictation, explained for users: [how-it-works.md](how-it-works.md).

Fleech is a tray app built on PySide6. Global hotkeys come from pynput, speech recognition
runs locally with faster-whisper (or transcribe.cpp for the optional Nano model), the AI cleanup runs on a local Ollama model by default,
and the result is pasted into the focused field through the clipboard and a simulated
Ctrl+V.

## The processing pipeline

```mermaid
flowchart TD
    REC["Recording<br/>audio.py, microphone only"]
    SEC["Sections at speech pauses<br/>stt/abschnitte.py"]
    STT["Speech recognition<br/>Whisper or Nano, stt/"]
    ART["Artefact filters<br/>stt/nachlauf.py, textfilter.py"]
    ROUTE{"Routing<br/>routing.py"}
    CMD["Trigger-word command<br/>commands.py"]
    FMT["Rewrite: e-mail, bullet list, AI prompt<br/>prompts/*.md"]
    FORM["Formula placeholders, opt-in<br/>formula.py"]
    BLK["Blocks of about 150 words<br/>bloecke.py"]
    LLM["LLM call<br/>llm/client.py"]
    GRD["Quality guards<br/>textfilter.py, bloecke.py"]
    FIN["Filler words, dictionary, spoken symbols<br/>vorbereinigung.py, dictionary.py"]
    INJ["Injection<br/>injection.py: clipboard + Ctrl+V"]

    REC -->|while speaking| SEC
    REC -->|key released| STT
    SEC --> STT
    STT --> ART --> ROUTE
    ROUTE -->|trigger word| CMD
    ROUTE -->|output format| FMT
    ROUTE -->|default| FORM
    FORM --> BLK --> LLM --> GRD --> FIN --> INJ
    BLK -.->|AI switched off| FIN
    CMD --> INJ
    FMT --> FIN
    CMD -.->|fails| FORM
    FMT -.->|fails| FORM
```

`Pipeline.process()` in `fleech/pipeline.py` runs everything after the recording. It never
imports the settings; `pipeline_factory.py` builds it from `AppConfig` and `UserSettings`.

1. **Recording.** `audio.Recorder` opens a `sounddevice` input stream on the selected
   microphone and nothing else, so system audio can never reach the transcript.
   `audiofocus.py` lowers other apps' playback while you speak and warns about loopback
   devices. Hotkey modes are hold, toggle and nudge (`recording_control.py`; nudge ends
   on a pause detected by `stillewache.py`). Details:
   [audio-architecture.de.md](audio-architecture.de.md).
2. **Speech recognition.** `stt/faster_whisper_stt.py` runs `large-v3-turbo`, or a
   German fine-tune chosen in the settings (`stt/modellwahl.py`). `stt/cohere_stt.py` is the
   second engine, "Nano" (Cohere Transcribe 2 Nano through transcribe.cpp, Vulkan or CPU). It takes no
   `initial_prompt`, and it needs quiet noise added and long pauses shortened before every run.
   `ui/desktopapp/erkennungswahl.py` switches engines without a restart. The `initial_prompt`
   primes dictionary terms, vocabulary learned per app and window (`kontext.py`) and the
   trigger word ("safe word" in the code). While the key is held, `stt/abschnitte.py` cuts the audio at pauses of at
   least 400 ms and recognises each 6–28 s section in the background with the same model;
   after release only the rest is left. Any doubt (language changed, GPU overloaded)
   means the whole recording is recognised in one piece. Sections apply only to hotkey
   dictations. Model measurements: [stt-comparison.de.md](stt-comparison.de.md).
3. **Artefact filters.** `stt/nachlauf.py` drops trailing Whisper segments that have no
   sound behind them (the "Vielen Dank." hallucination). On the raw text,
   `Pipeline._collapse_repetitions` applies the raw-text guards from `textfilter.py`:
   repeated tails, repetitions inside the text, foreign-script tails, hallucinated and
   gibberish tails. Dropped text is reported in the pill and the history, never
   discarded silently.
4. **Routing.** `routing.detect_mode()` returns `command` when the trigger word (default
   "Kimono") appears, otherwise `cleanup`. A rewriting format (`email`, `summary`,
   `prompt`) comes from the active format (a "profile" in the code), the Ctrl+Alt+P latch, or a spoken suffix at
   the end ("… als E-Mail"). Formulas are not a mode: since 3.0.0, `formula.py`
   translates spoken maths to LaTeX before the cleanup (opt-in) and hides it behind
   `[[M1]]` placeholders the model must keep. A failed command or format falls back to
   the cleanup; the trigger word and the instruction never end up in the text. Text
   snippets (`textbausteine.py`, since 6.5.0) split the dictation at their spoken codes
   first: only the text pieces go through cleanup and guards, the snippets are pasted
   exactly as stored. A dictation that is only a code needs no model at all.
5. **LLM.** `llm/client.py` (`ChatClient`, standard library only, no SDK) talks to the
   provider chosen at the *Format* station (`llm/providers.py`, `llm/kiwahl.py`):

   | Choice | Endpoint | Key |
   |---|---|---|
   | Local Ollama (default, `gemma4:e2b`) | `/api/chat` with `options.num_ctx` (8192) | none |
   | OpenAI, Gemini, Mistral, Groq, OpenRouter, custom server | `/chat/completions` | system keychain |
   | Anthropic | `/messages` | system keychain |
   | No AI | no call; the transcript goes straight to step 7 | none |

   Ollama loads models with a 4,096-token context, and its OpenAI-compatible layer ignores
   `num_ctx`; the format prompts get whole dictations at once. Hence the native API. If
   a reply stops at the limit (`last_truncated`), the raw transcript is pasted instead of
   half a sentence. The transcript travels between delimiter markers
   (`textutils.wrap_transcript`), and `prompts.py` re-adds the marker rule if a custom
   prompt lost it. A model can have its own
   prompt (`llm/modellprompt.py`; so far `gemma4:e2b` with `prompts/cleanup-gemma4.md`). Keys (`llm/apikeys.py`) come from the keychain, then the provider's own
   environment variable, then `FLEECH_<PROVIDER>_API_KEY`. Only text is sent; audio never
   leaves the machine.
6. **Quality guards.** After the model, `Pipeline._clean_text` strips announcement lines,
   detects a prompt that was executed instead of transcribed (grounding), trims invented
   tails, and checks added words, verbatim ratio and flipped meaning (`textfilter.py`),
   with one stricter retry where that helps. Dictations over 200 words are split at
   sentence ends into blocks of about 150 words (`bloecke.py`; a shorter dictation is one
   block). Each block is also checked for leaked prompt examples and for missing content.
   A failed check pastes the raw text of that block or dictation, and `gruende.py`
   records the reason for the history.
7. **Finishing.** `vorbereinigung.py` removes "äh/ähm/öh" (after the model, not at
   intervention level "minimal"), `dictionary.py` applies replacement rules, and spoken
   symbols become characters ("Slash" → "/"). If the format has a target language,
   `uebersetzung.py` (since 6.5.0) translates the cleaned text with a second LLM call
   (`prompts/translate.md`) and checks numbers, formulas, length and script; a failed
   check keeps the untranslated text and records the reason.
8. **Injection.** `injection.TextInjector` writes the clipboard, reads it back until
   confirmed (at most 400 ms), returns to the field captured at recording start (cursor
   return, on by default; `ui/focusrestore.py`: window plus caret), sends Ctrl+V and then
   restores the previous clipboard text. A global `_INJECT_LOCK` serialises all pastes.
   If the result is ready more than 30 s after the recording and another window is in
   front, the text stays in the clipboard and the pill says so. `document.py` tracks what Fleech pasted so a
   command can replace it; `kontext.py` learns vocabulary only from text that was pasted.

## Threading model

| Thread | Runs |
|---|---|
| Qt main thread | windows, pill, tray, settings, timers (focus poll every 3 s, see [notifications-and-focus.de.md](notifications-and-focus.de.md)). The only thread that may touch widgets. |
| pynput listeners (`hotkey.py`) | keyboard and mouse hooks. Handlers must return fast; Windows silently removes slow low-level hooks. |
| PortAudio callback (`Recorder._callback`) | collects audio frames. No Qt, no blocking. |
| `fleech-abschnitte` | section recognition during a recording (`stt/abschnitte.py`). |
| Processing worker | one `threading.Thread` per dictation running `Pipeline.process`. `DesktopApp._process_lock` serialises dictations, `Pipeline._stt_lock` the model, `_INJECT_LOCK` the paste. |
| Short-lived helpers | ducking fades, model preload and unload, update check, first fill of the project memory. |

Workers talk to the UI only through `StateBus` (`ui/state.py`), a `QObject` with signals
such as `state_changed`, `progress`, `raw_ready`, `transcript_ready`, `tail_dropped` and
`update_ready`. A signal emitted from another thread is delivered as a queued connection
to the UI thread. The app states are `idle → listening → processing → idle`, with
`error` as a short detour. Rule: never call a widget from a worker or hook thread — add
a signal.

## Module map

| Path | Responsibility |
|---|---|
| `fleech/pipeline.py`, `pipeline_factory.py` | orchestration; wiring from config and settings |
| `fleech/audio.py`, `audiofocus.py` | recorder; ducking and loopback guard |
| `fleech/stt/` | `STTEngine` interface (`base.py`), faster-whisper backend, `cohere_stt.py` (Nano), `lokal.py` (offline loading), `abschnitte.py`, `nachlauf.py`, `modellwahl.py` |
| `fleech/routing.py`, `commands.py`, `formula.py` | mode detection and format suffix; trigger-word commands; spoken maths to LaTeX |
| `fleech/llm/client.py`, `llm/providers.py`, `llm/apikeys.py` | chat client and Ollama helpers; provider list; API keys in the keychain |
| `fleech/textfilter.py`, `bloecke.py`, `vorbereinigung.py`, `gruende.py` | quality guards; block-wise cleanup; filler words; fallback reasons |
| `fleech/dictionary.py`, `kontext.py`, `textbausteine.py` | personal dictionary; learned terms (`kontext.db`); text snippets |
| `fleech/textutils.py`, `prompts.py`, `prompts/*.md` | transcript framing; system prompts and user overrides |
| `fleech/injection.py`, `clipboard.py`, `document.py` | paste; clipboard backends; what was pasted where |
| `fleech/profiles.py`, `formatpflege.py`, `appzuordnung.py` | formats (called profiles in the code): rules by process and window title, colours; creating, renaming and deleting; assigning apps and the quick switch |
| `fleech/usersettings.py`, `einstellungsdatei.py`, `settingsheilung.py`, `einstellungssicherung.py` | `settings.json` dataclasses, atomic save, healing from `.bak`, dated backups |
| `fleech/tresor/`, `tonarchiv.py` | encryption of all personal data, keys, recovery code; optional audio recordings |
| `fleech/i18n/` | interface language: German in the code, English in `en/*.json` |
| `fleech/auswertung.py`, `kennzahlen.py`, `wortvergleich.py` | everything the statistics show for a period, read in one go; the figures themselves; which words were removed or changed |
| `fleech/history.py`, `config.py`, `hotkey.py`, `recording_control.py` | SQLite history; `config.yaml`; hotkeys; hold/toggle/nudge |
| `fleech/provisioning.py`, `ollama_setup.py` | first-run downloads; find, start, install and update Ollama |
| `fleech/ui/desktopapp/ollamawache.py`, `ui/ollamadialog.py` | notices when Ollama is gone, starts it or walks the user through the repair |
| `fleech/befehlsabgleich.py` | checks a spoken command's model reply against what was said and what is in the document |
| `fleech/overlay.py`, `app.py`, `selftest.py`, `pipelinetest.py` | live preview model; terminal mode `--cli`; `--audio-selftest`, `--pipeline-selftest` |
| `fleech/ui/desktop.py` | `DesktopApp`: construction, recording lifecycle, hotkeys, wiring |
| `fleech/ui/desktopapp/` | `DesktopApp` mixins: `anstupsen`, `datenschutz`, `erkennungswahl`, `freihand`, `keinton`, `lebenszyklus`, `modelle`, `modellpruefung`, `nachbereitung`, `profil`, `status`, `updatepruefung`, `verworfen`, `vorerkennung`, `wachhund` |
| `fleech/ui/overlay_qt.py`, `ui/overlaypille/` | the pill window; `konstanten`, `bausteine` (widgets), `geometrie`, `einblendungen`, `zustand` (mixins) |
| `fleech/ui/main_window.py`, `ui/weg/` | window frame and the interface since 7.2, "Weg" (the path of a dictation): `kopfzeile`, `band`, `fusszeile`; the stations `station_stimme`, `station_woerter`, `station_format`, `station_text` and the page `seite_allgemein`; `satz`, `wort`, `haken`, `ausserdem` build settings as sentences, `bindung` connects a control to its field, `verzeichnis` lists every setting with its search terms; `suchquelle`, `suche`, `suchliste`, `sprung` are the search; `seite_statistik` with `statistiksaetze`, `statistikteile`, `vorschlaege`, `zeitraumwahl` is the statistics page, `hakstellen` maps a reason to the setting that helps. Without Qt: `jetztzeile` (which format applies now, and why), `titelvorschlag`, `appsvorschlaege` |
| `fleech/ui/einstellungsdienst.py` | how the stations save: `uebernimm(section)` writes `settings.json` at once and tells the app which part changed; also holds the callbacks a station needs from the app (list microphones, move the pill, test a sound). No interface of its own |
| `fleech/ui/theme.py`, `themenwahl.py`, `grundstil.py` | design tokens with a dark and a light value each; the theme, read once at startup; global style |
| `fleech/ui/state.py`, `notifications.py`, `windowsfocus.py`, `focusrestore.py` | StateBus; notification policy; focus and fullscreen signals; cursor return |

## Platform seams

Windows 11 and Linux (X11) share one code base. Platform-specific code stays behind these
seams instead of new `sys.platform` branches elsewhere:

| Seam | Windows | Linux |
|---|---|---|
| `platformpaths.py` | `%APPDATA%\Fleech` | `$XDG_CONFIG_HOME/Fleech` (`~/.config/Fleech`); also names Wayland limits |
| `clipboard.py` | pyperclip | copykitten, pyperclip as fallback |
| `audiofocus.default_playback_sessions()` | pycaw (WASAPI sessions) | pulsectl (PulseAudio/PipeWire sink inputs) |
| `ui/x11tools.py` | — | EWMH: active window, fullscreen, window list |
| `ui/autostart.py` | `HKCU\…\Run` entry | XDG autostart `.desktop` file |
| `singleinstance.py` | named mutex | `fcntl.flock` in `$XDG_RUNTIME_DIR` |

## Data and configuration

`config.py` builds the technical configuration in four layers:

1. Built-in defaults (dataclasses in `config.py`).
2. The first `config.yaml` found: `--config PATH` (terminal and self-test modes only),
   then `config.yaml` in the user folder, then the bundled file (project root in
   development, `sys._MEIPASS` in the EXE; see `resources.py`).
3. Eight `FLEECH_*` environment variables override single fields. `.env` files (user
   folder, then project root) are loaded first and never overwrite existing variables.
4. In the desktop app, `UserSettings.apply_to()` lays the settings on top: AI provider
   and model, hotkey, microphone, language, STT device and model, ducking, trigger word. For
   those, the app's settings win.

The `audio_focus:` section of `config.yaml` is currently not read.

The user folder (`%APPDATA%\Fleech` or `~/.config/Fleech`) holds:

| File | Content |
|---|---|
| `settings.json`, `settings.json.bak` | all settings, encrypted with AES-256-GCM; the last good version, written before each save and used to heal a broken or reset file |
| `sicherungen/` | dated copies on each version change and before a build, the last 12 kept |
| `history.db`, `kontext.db` | dictation history; learned vocabulary per app and window. Both encrypted with SQLCipher; open them only through `tresor.verbinde()` |
| `ton/` | audio of the dictations, encrypted, only if the user turned it on; 5 GB at most |
| `schluessel.dpapi` | the data key, protected by DPAPI (Linux: Secret Service instead); `tresor/` |
| `fleech.log` (+ `.1`–`.3`) | log, rotated at 20 MB. No dictated text or window titles (word counts instead, `protokolltext.py`) unless the user turns that on for troubleshooting (*General*) |
| `prompts/` | the user's own prompt versions, which take precedence over the bundled ones |
| `updates/` | downloaded installers |
| `config.yaml`, `.env` | optional overrides |

Fleech never writes API keys into this folder; it stores them in the system keychain. A
`.env` here is only read as a fallback (`FLEECH_<PROVIDER>_API_KEY`).

## Structure guards in the tests

`tests/test_ui_struktur.py` and `tests/test_kernstruktur.py` turn the structure into tests:

- **File size limits:** `main_window.py` < 450 lines, `einstellungsdienst.py` < 150,
  `widgets.py` < 350, `desktop.py` < 1200, `overlay_qt.py` < 450, every file in `ui/weg/`
  < 550, `textutils.py` < 150, `usersettings.py` < 700, `textfilter.py` < 800,
  `pipeline.py` < 1300. No function anywhere in `fleech/` may exceed 200 lines.
- **Dependency direction:** the core never imports `ui` (except `__main__.py`);
  `pipeline.py` never imports `usersettings`; `profiles.py` knows neither `usersettings`
  nor `platformpaths`; `textfilter` and `dictionary` don't import each other; `theme.py`
  imports nothing from Fleech; pages don't import `main_window`; there are no import
  cycles in `ui/`.
- **A part never imports its whole:** `ui/desktopapp/*` never imports `desktop`,
  `ui/overlaypille/*` never imports `overlay_qt`, `ui/onboardingseiten/*` never imports
  `onboarding`.
- **No unused module:** everything under `fleech/ui/` must be reachable by imports from the
  program start. Tests and helper scripts don't count.
- **Every setting stays reachable:** `tests/test_einstellungen_bedienbar.py` fails if a field in
  `settings.json` has no control, `tests/test_fenstergroessen.py` if a page overflows at the minimum
  window size (720 × 520) in German or English.
- **No name left behind:** after code moves between files, every name used must still be
  bound somewhere in its file.

If a limit breaks, don't raise the number — give the new topic its own module.

## Naming convention

Domain terms are German (`freihand`, `kontext`, `profil`, `nachbereitung`, `abschnitte`,
`bloecke`); technical infrastructure is English (`pipeline`, `injection`, `history`,
`StateBus`). Code comments are German. The reason: the app is German-speaking, and its
domain terms have no natural English equivalent ("Freihand" is not "freehand"). Some names in
the code are older than the words on screen: *profile* is a format, *insights* the statistics, *overlay*
the pill, *safe word* the trigger word. The wording rules are in [glossar.de.md](glossar.de.md). Follow
the convention instead of deciding anew for each file.

How to set up, test and submit changes: [../CONTRIBUTING.md](../CONTRIBUTING.md).
