"""Aufnahme-Zeilen der Seite „Allgemein": Bedienmodus, Hotkeys, Mikrofon.

Seit 6.5.0 keine eigene Seite mehr, sondern ein Baustein: Bedienmodus,
Diktat-Taste und Mikrofon stehen oben, die uebrigen Tasten und die Sperrliste
unter „Mehr Optionen". Die Widget-Bauer (`panel._combo`, ...) bleiben im Panel.

Der Freihand-Block (Schalter, Startwoerter, Genauigkeit, Abbruchwort,
Fehlersuche, Sperrliste) ist in 5.11.0 entfallen: Der Modus ist seit 5.10.1
stillgelegt, vier seiner fuenf Bedienelemente waren trotzdem bedienbar und
versprachen Wirkung, die es nicht gab (Befunde E-8/E-9/E-12). Der Code bleibt
eingefroren in `fleech/freihand.py`; der Nachfolger ist der Bedienmodus
„Anstupsen". Sein Regler „Sprechpause bis Ende" steht deshalb hier weiter —
er gehoert zu Anstupsen, nicht zu Freihand.
"""

from __future__ import annotations

from ...i18n import tr


def zeilen(panel, form, mehr) -> None:
    """Hauptzeilen nach `form`, der Rest nach `mehr` (zugeklappt)."""
    s = panel.settings
    # Der Sprechpause-Regler gehoert zum Anstupsen-Modus und wird mit ihm
    # ein- und ausgeblendet. Er entsteht aber erst NACH dem Combo (er steht
    # ja darunter) — deshalb der Umweg ueber diese Liste statt eines direkten
    # Zugriffs im Setter.
    #
    # Der Setter faengt BEWUSST nur `s` und diese Liste, NIEMALS `panel`: Ein
    # Lambda, das den Qt-Parent faengt und in einem Kind-Widget haengt, baut
    # einen Referenzzyklus. Die Widgets sterben dann per GC in undefinierter
    # Reihenfolge — real aufgetreten als wandernde „access violation", deren
    # Absturzort nichts mit der Ursache zu tun hatte (siehe CLAUDE.md).
    pausen_zeilen: list = []

    def modus_gesetzt(v, _ziel=s.recording, _zeilen=pausen_zeilen):
        _ziel.mode = v
        for layout, box in _zeilen:
            layout.setRowVisible(box, v == "nudge")

    panel._combo(
        form, tr("Bedienmodus"),
        [("hold", tr("Halten (gedrückt halten)")), ("toggle", tr("Umschalten (drücken, nochmal drücken)")),
         ("nudge", tr("Anstupsen (endet von selbst)"))],
        s.recording.mode, "recording", modus_gesetzt,
        help_map={
            "hold": tr("Taste halten = aufnehmen, loslassen = fertig."),
            "toggle": tr("Einmal drücken = Start, nochmal = fertig."),
            "nudge": tr("Einmal drücken = Start. Hörst du auf zu reden, ist das "
                        "Diktat fertig — ohne dass du die Taste nochmal anfasst. "
                        "Ein zweiter Druck beendet trotzdem sofort."),
        },
    )
    panel._sprechpause_box = panel._spin(
        form, tr("Sprechpause bis Ende"), s.freihand.stille_s, 1.0, 4.0, "freihand",
        lambda v: setattr(s.freihand, "stille_s", v),
        hint_text=tr("Nur beim Anstupsen: So lange still = Diktat fertig. Kürzer "
                     "schneidet Denkpausen ab, länger lässt dich warten."),
    )
    pausen_zeilen.append((form, panel._sprechpause_box))
    form.setRowVisible(panel._sprechpause_box, s.recording.mode == "nudge")
    panel._add_hotkey_field(
        form, tr("Diktiertaste"), "hotkey", "dictate", "f9",
        hint_text=tr("„Aufnehmen“ klicken, dann Taste, Kombination oder Maustaste "
                     "4/5/Mitte drücken. Esc, Entf oder Backspace = Bindung löschen."),
    )
    # Das Feld „Mathe-Umschalt" ist mit v3.7.2 entfallen: Den Modus gibt es seit
    # v3.0.0 nicht mehr (Formeln entstehen im lokalen Parser), die Taste war also
    # seit sieben Versionen wirkungslos einstellbar.
    mics = [(None, tr("Systemstandard"))] + [(name, name) for name in panel._list_microphones()]
    panel._combo(
        form, tr("Mikrofon"), mics, s.recording.microphone, "microphone",
        lambda v: setattr(s.recording, "microphone", v),
        hint_text=tr("Wirkt ab der nächsten Aufnahme."),
    )
    panel._add_hotkey_field(
        mehr, tr("KI-Prompting"), "prompt_toggle_hotkey", "prompt_toggle", "ctrl+alt+p",
        hint_text=tr("Nur WÄHREND einer Aufnahme: dieses Diktat wird als strukturierter "
                     "KI-Prompt formuliert. Dauerhaft: Format „KI-Prompt“ wählen."),
    )
    panel._add_hotkey_field(
        mehr, tr("Rohtext einsetzen"), "undo_hotkey", "undo", "ctrl+alt+z",
        # Befund A-12: Hier stand „solange der Cursor noch dort steht". Geprüft
        # wird aber allein der Fensterwechsel — eigenes Tippen sieht Fleech nicht.
        hint_text=tr("Ersetzt die zuletzt eingefügte Fassung durch das wörtliche "
                     "Transkript — für den Fall, dass die Bereinigung danebengriff. "
                     "Nur direkt danach und nur, solange du das Fenster nicht "
                     "gewechselt hast. Ob du selbst getippt hast, kann Fleech nicht "
                     "erkennen — dann lösche lieber von Hand."),
    )
    panel._add_hotkey_field(
        mehr, tr("Format wechseln"), "profile_hotkey", "profile", "",
        hint_text=tr("Kurz drücken = nächstes Format. GEDRÜCKT HALTEN = Liste aller "
                     "Formate am Mauszeiger, dort direkt anklicken. Sinnvoll auf "
                     "einer Maus-Zusatztaste (mouse4/mouse5) — deshalb ohne "
                     "Vorbelegung. Esc im Aufnahmefeld löscht eine Bindung."),
    )
    panel._add_hotkey_field(
        mehr, tr("Pause"), "pause_hotkey", "pause", "ctrl+alt+space",
        hint_text=tr("Hält die laufende Aufnahme an — währenddessen wird nichts "
                     "aufgezeichnet, du kannst also frei sprechen. Nochmal drücken "
                     "setzt dasselbe Diktat fort. Auch als Knopf in der Pille."),
    )
    panel._lines_editor(
        mehr, tr("Gesperrte Geräte"), s.recording.blocked_devices, "microphone",
        lambda lines: setattr(s.recording, "blocked_devices", lines),
        placeholder="Stereomix\nCABLE Output\nAufnahmesumme",
        hint_text=tr("Geräte, die nie als Mikrofon gelten sollen — ein Namensteil "
                     "je Zeile. Fleech erkennt die gängigen Loopback-Geräte schon "
                     "selbst; diese Liste ist für die Fälle, die dabei durchrutschen."),
        height=90,
    )
