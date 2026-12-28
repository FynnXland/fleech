# README media

The GIFs and screenshots used in the project README. All of them come from
`make_media.py` in this folder. The script renders Fleech's own Qt widgets (the
pill and the main window) frame by frame at 2x resolution and turns them
into GIFs with ffmpeg. Nothing here is a screen recording.

| File | What it shows |
|---|---|
| `hero.en.gif`, `hero.de.gif` | Hold F9, speak, release: raw transcript in the bubble, cleaned text pasted at once. The first frame (GitHub's poster) and the last show the result, with the spoken sentence above it and the words Fleech left out struck through |
| `profiles.gif` | One dictation run through four formats: Standard, E-Mail, Stichpunkte, KI-Prompt (German only, because the format prompts write German) |
| `command.en.gif`, `command.de.gif` | Trigger word "Kimono": a second recording rewrites the last sentence |
| `math.gif` | Spoken maths turned into LaTeX by the built-in parser. In the app this is opt-in (station *Words*). German only |
| `tour.gif`, `tour.de.gif` | Main window: the stations Text, Voice, Words and Format, then the search |
| `main-window.png` | Station Text, the history with one dictation open |
| `search.png` | The search with results |
| `settings-recording.png` | Station Voice |
| `profiles.png` | Station Format with one format open |
| `settings-ai.png` | Station Format, the AI settings |
| `insights.png` | Statistics: the answer in a sentence, where the time goes, where it got stuck, a suggestion |
| `pill-states.en.png`, `pill-states.de.png` | A sheet of the pill's states |

The window images without a language in their name show the English interface; each has a German
counterpart ending in `.de.png`.

| File | What it shows |
|---|---|
| `social-preview.png` | GitHub social preview image (1280×640), uploaded by hand in the repository settings (*General → Social preview*). It lives here and not in `assets/`, because `assets/` is bundled into the app |

## The data is invented

- Every dictation, name, address and history entry is made up. The user is "Alex".
  The process names are generic (`notepad.exe`, `thunderbird.exe`, `code.exe`,
  `firefox.exe`, `obsidian.exe`, `winword.exe`).
- The window behind the pill is a neutral mock-up, not a real application. The F9
  keycap, the mouse pointer and the "You say" line above the window in the hero GIFs
  (what is being spoken, with the left-out words struck through) are demo elements, not
  part of Fleech.
- The texts Fleech produces are real output. `examples.json` stores what was
  "spoken" and what Fleech's pipeline made of it with the local model gemma3:4b-text
  (Ollama, temperature 0). Only speech recognition is replaced by a stand-in that
  returns the scripted sentence.
- `examples.json` also holds the comparison table of the README ("Why not just Whisper
  + ChatGPT?"): the same model and transcripts, once with the one-line prompt stored
  under `vergleich._prompt` and once through Fleech's pipeline. The sentences were chosen
  to show typical failures of the one-line prompt.
- The German windows show German dictations only. The English ones show English dictations first;
  the older entries behind their statistics are German. The level bars in the Voice station come from
  generated noise, not from a recording. Statistics are computed from the
  invented history: the recognition times in it are random numbers between 0.18 and 0.32 seconds, the
  AI times were recorded with `examples.json` (0.43 seconds where one is missing), and inserting has
  no value. The section with the memory use stays closed, because opening it would measure
  the computer that renders the image.
- The windows show the dark theme. `profiles.gif` and `math.gif` use the German interface.
- GIF time is compressed. In the app, the cleanup takes about half a second to a
  second; the GIFs hold each step long enough to read it.

## Regenerating

Run these from the repository root with Fleech's Python environment. ffmpeg has to
be on the `PATH`, or set the `FFMPEG` environment variable.

```
python docs/media/make_media.py                # all scenes, from examples.json
python docs/media/make_media.py hero tour      # selected scenes only
python docs/media/make_media.py --beispiele    # re-run the pipeline, rewrite examples.json (then render separately)
python docs/media/make_media.py --liste        # list the scenes
```

`--beispiele` needs a running Ollama with `gemma3:4b-text`. Run it only when you want new
texts, then check the diff of `examples.json`. A different model or Ollama version
can change the wording.

The script never touches your own Fleech data. Before it imports Fleech it points
`APPDATA`/`LOCALAPPDATA` (or `XDG_*` on Linux) at a temporary folder and stops if
Fleech's data folder is not inside it. The list of running programs, the foreground
window and the credential store are replaced by fixed stand-ins, and no window is
shown on screen.
