"""Welches Format gilt: Regeln, Schnellwechsel, Ring und Kapsel der Pille, Auswahlliste.

Teil der Qt-Smoke-Tests (offscreen, siehe conftest.py): Widgets bauen, Zustaende
schalten, Persistenz-Callbacks pruefen. Keine Optik-Pruefung.
"""

import pytest

pytest.importorskip("PySide6")


def test_punkt_schaltet_reihum_durch_die_profile(qapp):
    """Der Punkt war erst ein Modus-Zyklus (Mathe/Prompting), dann funktionslos.
    Jetzt waehlt er das Profil — inklusive Station „automatisch" am Ende.

    Das Standardprofil ist seit Befund G-B1 keine Station mehr: Es sah aus wie
    „App-Standard", legte aber die App-Zuordnung still. Der Zyklus geht damit
    ueber die echten Profile und endet bei „automatisch"."""
    import types

    from fleech.ui.desktop import DesktopApp
    from fleech.profiles import APP_STANDARD

    gezeigt = []
    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=types.SimpleNamespace(
            enabled=True, active="",
            items=[{"name": "Standard", "default": True},
                   {"name": "E-Mail", "mode": "email"}])),
        overlay=types.SimpleNamespace(show_profile=gezeigt.append),
    )
    fake.current_app = lambda: ""        # kein App-Filter in diesem Test
    fake.profile_names = lambda: DesktopApp.profile_names(fake)
    fake.active_profile_name = lambda: DesktopApp.active_profile_name(fake)
    # Seit Befund G-B4 loest `active_profile_name` bei leerer Wahl die Ziel-App
    # auf — im Test fest verdrahtet, damit kein echter Vordergrund hineinspielt.
    fake.ziel_app_und_titel = lambda: ("", "")
    fake._profile_aktiv = lambda: DesktopApp._profile_aktiv(fake)
    fake._set_profile = lambda n: DesktopApp._set_profile(fake, n)
    # Seit 5.5.0 faerbt _set_profile zusaetzlich den Ring an der Pille.
    fake._melde_profilfarbe = lambda: DesktopApp._melde_profilfarbe(fake)
    fake.overlay.set_profile_color = lambda farbe: None
    fake.settings.save = lambda: None
    DesktopApp.cycle_profile(fake)
    assert fake.settings.profiles.active == "E-Mail"
    DesktopApp.cycle_profile(fake)
    assert fake.settings.profiles.active == ""          # zurueck auf automatisch
    assert gezeigt[-1].startswith(APP_STANDARD)
    DesktopApp.cycle_profile(fake)                      # und wieder von vorn
    assert fake.settings.profiles.active == "E-Mail"

def test_profilwechsel_geht_auch_waehrend_der_aufnahme(qapp):
    """Erst beim Verarbeiten wird aufgeloest — deshalb darf man mitten im
    Sprechen noch entscheiden, ob daraus eine Mail wird."""
    import types

    from fleech.ui.desktop import DesktopApp

    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=types.SimpleNamespace(
            enabled=True, active="", items=[{"name": "E-Mail", "mode": "email"}])),
        overlay=types.SimpleNamespace(show_profile=lambda n: None),
        recorder=types.SimpleNamespace(recording=True),
        controller=types.SimpleNamespace(active=True),
    )
    fake.current_app = lambda: ""        # kein App-Filter in diesem Test
    fake.profile_names = lambda: DesktopApp.profile_names(fake)
    fake.active_profile_name = lambda: DesktopApp.active_profile_name(fake)
    fake.ziel_app_und_titel = lambda: ("", "")
    fake._profile_aktiv = lambda: DesktopApp._profile_aktiv(fake)
    fake._set_profile = lambda n: DesktopApp._set_profile(fake, n)
    # Seit 5.5.0 faerbt _set_profile zusaetzlich den Ring an der Pille.
    fake._melde_profilfarbe = lambda: DesktopApp._melde_profilfarbe(fake)
    fake.overlay.set_profile_color = lambda farbe: None
    fake.settings.save = lambda: None
    DesktopApp.cycle_profile(fake)
    assert fake.settings.profiles.active == "E-Mail"

def test_titelausnahme_auf_das_standardprofil_greift_wirklich(qapp):
    """Sonst waere die neue Wahlmoeglichkeit eine tote Regel: Das Standardprofil war
    in der Aufloesung NUR Fallback und nie Kandidat — „in diesem einen Fenster gilt
    wieder das Normale" liess sich damit gar nicht ausdruecken."""
    from fleech.profiles import profil_fuer_app

    items = [
        {"name": "Standard", "default": True, "intervention": "",
         "apps": ["chrome.exe :: Gmail"]},
        {"name": "Coding", "intervention": "minimal", "apps": ["chrome.exe"]},
    ]
    treffer, regel = profil_fuer_app(items, "chrome.exe", "Gmail - Posteingang")
    assert (treffer["name"], regel) == ("Standard", "chrome.exe :: Gmail")
    # Ohne den Titel bleibt es bei der Zuordnung der App.
    assert profil_fuer_app(items, "chrome.exe", "Fleech")[0]["name"] == "Coding"


def test_app_profile_resolution_with_default_fallback(qapp):
    import types

    from fleech.ui.desktop import DesktopApp

    profiles = types.SimpleNamespace(enabled=True, items=[
        {"name": "Standard", "default": True, "intervention": "",
         "tags": ["neutraler Ton"], "apps": []},
        {"name": "Coding", "intervention": "minimal",
         "tags": ["Fachbegriffe lassen"], "apps": ["Code.exe"]},
        # Legacy-Feld "math": True → Migration auf mode="math".
        {"name": "Mathe", "intervention": "standard", "tags": [],
         "apps": ["calc.exe"], "math": True},
        {"name": "Prompting", "intervention": "standard", "tags": [],
         "apps": ["claude.exe"], "mode": "prompt"},
    ])
    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=profiles),
        _record_app="Code.exe",
    )
    from fleech.profiles import ProfileOverrides

    # Coding hat keinen Modus-Slot und keinen eigenen Safe-Word-Schalter.
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
        intervention="minimal", style_hints=["Fachbegriffe lassen"])

    # Mathe-Profil: Der Kommentar hier behauptete bis 5.10.2, es „erzwinge den
    # Formel-Modus fuer seine Apps" — das war falsch (Befund E-14). Einen
    # Formel-Modus gibt es seit v3.0.0 nicht, kein Codepfad hat mode_slot="math"
    # je ausgewertet. Das Profil setzt nur noch seinen Eingriffsgrad.
    fake._record_app = "calc.exe"
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
        intervention="standard")

    # KI-Prompting-Profil erzwingt den Prompt-Modus.
    fake._record_app = "claude.exe"
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
        intervention="standard", mode_slot="prompt")

    # Nicht zugewiesene App → Standardprofil: kein Intervention-Override (""),
    # aber dessen Tags gelten, kein Modus-Slot.
    fake._record_app = "Discord.exe"
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
        style_hints=["neutraler Ton"])

    profiles.enabled = False                  # aus: ueberall das Standardprofil
    fake._record_app = "Code.exe"
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
        style_hints=["neutraler Ton"])

def test_profile_can_disable_spoken_safeword():
    """Im Meeting/Grossraum ist ein laut gesprochenes Safe-Word unpassend — und bei
    Textilthemen faellt „Kimono" sogar zufaellig. Pro Profil abschaltbar; der
    »-Knopf bleibt immer der leise Weg."""
    import types

    from fleech.ui.desktop import DesktopApp

    profiles = types.SimpleNamespace(enabled=True, items=[
        {"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
        {"name": "Geschäftlich", "intervention": "strong", "tags": [],
         "apps": ["OUTLOOK.EXE"], "command": "off"},
        {"name": "Laut", "intervention": "", "tags": [], "apps": ["notepad.exe"],
         "command": "on"},
    ])
    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=profiles), _record_app="OUTLOOK.EXE",
    )
    prof = DesktopApp._app_profile_overrides(fake)
    assert prof.command == "off"
    assert prof.command_allowed(global_enabled=True) is False   # Profil gewinnt

    fake._record_app = "notepad.exe"
    prof = DesktopApp._app_profile_overrides(fake)
    assert prof.command_allowed(global_enabled=False) is True   # explizit an

    fake._record_app = "sonstwas.exe"                           # Standardprofil
    prof = DesktopApp._app_profile_overrides(fake)
    assert prof.command == ""
    assert prof.command_allowed(global_enabled=True) is True    # wie Einstellungen
    assert prof.command_allowed(global_enabled=False) is False

def test_suppressed_safeword_is_treated_as_dictation():
    """Bei unterdruecktem Safe-Word ist das Wort normaler Diktattext — es darf
    weder einen Befehl ausloesen noch aus dem Text verschwinden."""
    import numpy as np

    from tests.test_pipeline import FakeLLM, make_pipeline

    raw = "Sie trug ein Kimono zur Feier und das sah sehr gut aus."
    cleaned = "Sie trug ein Kimono zur Feier, und das sah sehr gut aus."
    p, _, injector = make_pipeline(raw, llm=FakeLLM(reply=cleaned),
                                   command_llm=FakeLLM(reply="{}"))
    audio = np.zeros(16000, dtype=np.float32)
    assert p.process(audio, 16000, suppress_command=True) == "ok"
    assert injector.injected == [cleaned]
    assert p.last_mode == "cleanup"          # kein Befehls-Routing

def test_list_visible_window_processes_runs():
    from fleech.ui.windowsfocus import list_visible_window_processes

    apps = list_visible_window_processes()    # Best-Effort: darf nie raisen
    assert isinstance(apps, list)

def test_profil_zuordnung_beachtet_fenstertitel(qapp):
    """Derselbe Prozess, zwei Kontexte: die Titel-Regel muss gewinnen — und zwar
    unabhaengig davon, in welcher Reihenfolge die Profile stehen."""
    import types

    from fleech.ui.desktop import DesktopApp
    from fleech.profiles import ProfileOverrides

    profiles = types.SimpleNamespace(enabled=True, items=[
        {"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
        # Der unqualifizierte Eintrag steht ABSICHTLICH vor dem spezifischen.
        {"name": "Coding", "intervention": "minimal", "tags": [], "apps": ["Code.exe"]},
        {"name": "Notizen", "intervention": "strong", "tags": [],
         "apps": ["Code.exe :: Tagebuch"]},
    ])
    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=profiles),
        _record_app="Code.exe", _record_title="pipeline.py — Fleech",
    )
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(intervention="minimal")

    fake._record_title = "2026-07-22 — Tagebuch"
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(intervention="strong")

    # Ohne ermittelbaren Titel bleibt nur die unqualifizierte Regel.
    fake._record_title = ""
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(intervention="minimal")

def test_bei_zwei_titelregeln_gewinnt_die_genauere(qapp):
    """Befund G-B7: Passen zwei Titel-Regeln, entschied bisher die Reihenfolge der
    Profile — „chrome.exe :: Gmail" fing „chrome.exe :: Gmail - Entwurf" ab, wenn
    es weiter oben stand. Genau im gedachten Anwendungsfall (ein Browser, viele
    Kontexte) griff die feine Regel damit nie, und nichts protokollierte es.
    Jetzt schlaegt die laengere Bedingung die kuerzere, in beiden Reihenfolgen."""
    import types

    from fleech.ui.desktop import DesktopApp
    from fleech.profiles import ProfileOverrides

    grob = {"name": "Mail", "intervention": "standard", "tags": [],
            "apps": ["chrome.exe :: Gmail"]}
    fein = {"name": "Entwurf", "intervention": "strong", "tags": [],
            "apps": ["chrome.exe :: Gmail - Entwurf"]}

    for reihenfolge in ([grob, fein], [fein, grob]):
        profiles = types.SimpleNamespace(enabled=True, items=list(reihenfolge))
        fake = types.SimpleNamespace(
            settings=types.SimpleNamespace(profiles=profiles),
            _record_app="chrome.exe", _record_title="Gmail - Entwurf",
        )
        assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
            intervention="strong"), [p["name"] for p in reihenfolge]

        # Der grobe Fall bleibt der grobe Fall.
        fake._record_title = "Gmail - Posteingang"
        assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(
            intervention="standard"), [p["name"] for p in reihenfolge]


def test_profil_zuordnung_ohne_titel_attribut_bleibt_kompatibel(qapp):
    """Aeltere Aufrufer ohne _record_title duerfen nicht brechen."""
    import types

    from fleech.ui.desktop import DesktopApp
    from fleech.profiles import ProfileOverrides

    profiles = types.SimpleNamespace(enabled=True, items=[
        {"name": "Coding", "intervention": "minimal", "tags": [], "apps": ["Code.exe"]},
    ])
    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=profiles), _record_app="Code.exe")
    assert DesktopApp._app_profile_overrides(fake) == ProfileOverrides(intervention="minimal")


# -- Der Ring an der Pille folgt der App (Befund G-B4) --------------------------------


def _fake_app(items, app="", titel="", active=""):
    """Schlanke DesktopApp-Attrappe fuer die Profil-Anzeige.

    Nur die Methoden, die die Anzeige braucht — Vordergrund fest verdrahtet,
    damit kein echtes Fenster ins Ergebnis spielt."""
    import types

    from fleech.ui.desktop import DesktopApp

    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(
            profiles=types.SimpleNamespace(enabled=True, active=active, items=items),
            save=lambda: None,
        ),
        gezeigt=[], farben=[],
    )
    fake.overlay = types.SimpleNamespace(
        show_profile=fake.gezeigt.append, set_profile_color=fake.farben.append)
    fake.ziel_app_und_titel = lambda: (app, titel)
    fake.active_profile_name = lambda: DesktopApp.active_profile_name(fake)
    fake._melde_profilfarbe = lambda: DesktopApp._melde_profilfarbe(fake)
    fake._profile_aktiv = lambda: DesktopApp._profile_aktiv(fake)
    return fake


_ANZEIGE_PROFILE = [
    {"name": "Standard", "default": True, "intervention": "", "tags": [], "apps": []},
    {"name": "Coding", "intervention": "minimal", "tags": [], "apps": ["Code.exe"],
     "color": "#6E86C8"},
    {"name": "Mail", "intervention": "strong", "tags": [], "apps": ["olk.exe"],
     "color": "#E8A13C"},
]


def test_der_ring_folgt_der_app_und_nicht_nur_der_wahl_von_hand(qapp):
    """Befund G-B4: `active_profile_name` nannte ohne Wahl von Hand IMMER das
    Standardprofil — der Ring an der Pille zeigte in Outlook dieselbe Farbe wie im
    Editor, obwohl die Zuordnung ein anderes Profil vorsah. Jetzt loest er die
    Ziel-App auf, genau wie die Verarbeitung es spaeter tut."""
    from fleech.ui.desktop import DesktopApp

    fake = _fake_app(_ANZEIGE_PROFILE, app="Code.exe")
    assert DesktopApp.active_profile_name(fake) == "Coding"
    DesktopApp._melde_profilfarbe(fake)
    assert fake.farben[-1] == "#6E86C8"

    fake.ziel_app_und_titel = lambda: ("olk.exe", "Posteingang")
    assert DesktopApp.active_profile_name(fake) == "Mail"
    DesktopApp._melde_profilfarbe(fake)
    assert fake.farben[-1] == "#E8A13C"

    # Nicht zugewiesene App → weiterhin das Standardprofil.
    fake.ziel_app_und_titel = lambda: ("Discord.exe", "")
    assert DesktopApp.active_profile_name(fake) == "Standard"

    # Von Hand gewaehlt sticht die Zuordnung — unveraendert.
    fake.settings.profiles.active = "Mail"
    fake.ziel_app_und_titel = lambda: ("Code.exe", "")
    assert DesktopApp.active_profile_name(fake) == "Mail"


def test_die_namens_kapsel_erscheint_nur_beim_wechsel(qapp):
    """Der Ring wird bei jedem Aufnahmestart nachgezogen, die Kapsel nicht: Sie
    bei jedem Diktat zu zeigen waere nach drei Tagen Tapete. Interessant ist der
    Moment, in dem eine andere App ein anderes Profil mitbringt."""
    from fleech.ui.desktop import DesktopApp

    fake = _fake_app(_ANZEIGE_PROFILE, app="Code.exe")
    DesktopApp._on_profil_pruefen(fake)
    assert fake.gezeigt == ["Coding"]
    DesktopApp._on_profil_pruefen(fake)          # zweites Diktat, gleiche App
    assert fake.gezeigt == ["Coding"]
    assert fake.farben == ["#6E86C8", "#6E86C8"]  # der Ring wird trotzdem gesetzt

    fake.ziel_app_und_titel = lambda: ("olk.exe", "")
    DesktopApp._on_profil_pruefen(fake)
    assert fake.gezeigt == ["Coding", "Mail"]


def test_ziel_app_faellt_waehrend_der_aufnahme_auf_die_gemerkte_app(qapp):
    """Waehrend einer Aufnahme gilt die beim Start festgehaltene App — dort landet
    der Text. Der frische Vordergrund waere waehrend des Sprechens die falsche
    Antwort (man kann zwischendurch klicken)."""
    import types

    from fleech.ui.desktop import DesktopApp

    fake = types.SimpleNamespace(
        recorder=types.SimpleNamespace(recording=True),
        _record_app="Code.exe", _record_title="pipeline.py — Fleech",
    )
    assert DesktopApp.ziel_app_und_titel(fake) == ("Code.exe", "pipeline.py — Fleech")


def test_profile_global_aus_nimmt_keinen_profilwechsel_an(qapp):
    """Befund G-B11: Punkt und Auswahlliste wechselten weiter munter das Profil und
    die Kapsel nannte einen Namen — gewirkt hat nichts, weil ausgeschaltet immer das
    Standardprofil gilt."""
    from fleech.ui.desktop import DesktopApp

    fake = _fake_app(_ANZEIGE_PROFILE, app="Code.exe")
    fake.settings.profiles.enabled = False
    fake.profile_names = lambda: DesktopApp.profile_names(fake)
    fake._set_profile = lambda n: DesktopApp._set_profile(fake, n)

    DesktopApp._set_profile(fake, "Mail")
    assert fake.settings.profiles.active == ""       # nichts geschrieben
    assert fake.gezeigt == ["Formate sind ausgeschaltet"]

    DesktopApp.cycle_profile(fake)
    assert fake.settings.profiles.active == ""
    assert fake.gezeigt == ["Formate sind ausgeschaltet"] * 2

    fake.settings.profiles.enabled = True            # wieder an: es geht wieder
    DesktopApp._set_profile(fake, "Mail")
    assert fake.settings.profiles.active == "Mail"


def test_schnellwechsel_haelt_sich_an_die_app(qapp):
    """In Claude nur die zwei Profile durchtippen, die dort Sinn ergeben.

    Vorher lief der Profil-Hotkey durch ALLE global freigegebenen Profile — bei
    sechs Profilen tippt man sich zum gewuenschten durch statt es zu waehlen.
    """
    import types

    from fleech.ui.desktop import DesktopApp

    profile = types.SimpleNamespace(
        enabled=True, active="",
        items=[{"name": "Standard", "default": True},
               {"name": "E-Mail", "mode": "email"},
               {"name": "KI-Prompt", "mode": "prompt"},
               {"name": "Stichpunkte", "mode": "summary"},
               {"name": "Formeln", "mode": "math"}],
        app_quick={"claude.exe": ["KI-Prompt", "Stichpunkte"]},
    )
    fake = types.SimpleNamespace(settings=types.SimpleNamespace(profiles=profile))

    fake.current_app = lambda: "claude.exe"
    assert DesktopApp.profile_names(fake) == ["KI-Prompt", "Stichpunkte"]

    # Gross-/Kleinschreibung des Prozessnamens darf egal sein.
    fake.current_app = lambda: "Claude.exe"
    assert DesktopApp.profile_names(fake) == ["KI-Prompt", "Stichpunkte"]

    # Nicht konfigurierte App: unveraendert alle — sonst waere jede App, die man
    # nie angefasst hat, stillschweigend auf ein Profil beschraenkt.
    # (Ohne das Standardprofil — es ist seit Befund G-B1 keine Station mehr.)
    fake.current_app = lambda: "Code.exe"
    assert DesktopApp.profile_names(fake) == [
        "E-Mail", "KI-Prompt", "Stichpunkte", "Formeln"]

    # Global ausgeblendete Profile holt eine App NICHT zurueck.
    profile.items[2]["quick"] = False
    fake.current_app = lambda: "claude.exe"
    assert DesktopApp.profile_names(fake) == ["Stichpunkte"]

def test_schnellwechsel_faellt_zurueck_statt_leer_zu_sein(qapp):
    """Ein Eintrag, der auf geloeschte/umbenannte Profile zeigt, darf den
    Schnellwechsel nicht totlegen — sonst tut der Hotkey scheinbar nichts und
    man kaeme nur noch ueber das Hauptfenster wieder heraus."""
    import types

    from fleech.ui.desktop import DesktopApp

    fake = types.SimpleNamespace(
        settings=types.SimpleNamespace(profiles=types.SimpleNamespace(
            enabled=True, active="",
            items=[{"name": "Standard", "default": True}, {"name": "E-Mail"}],
            app_quick={"claude.exe": ["Heisst laengst anders"]})),
        current_app=lambda: "claude.exe",
    )
    # Ohne das Standardprofil (G-B1) — der Rueckfall ist die globale Auswahl.
    assert DesktopApp.profile_names(fake) == ["E-Mail"]

def test_current_app_haelt_die_app_der_laufenden_aufnahme_fest(qapp, monkeypatch):
    """Waehrend der Aufnahme zaehlt die App, in die eingefuegt wird — nicht die,
    auf der der Fokus zufaellig gerade steht. Sonst stuende in der Auswahlliste
    etwas anderes als das, wofuer das Diktat gilt."""
    import types

    from fleech.ui.desktop import DesktopApp

    monkeypatch.setattr("fleech.ui.windowsfocus.foreground_now",
                        lambda: ("explorer.exe", "Irgendein Fenster"))
    fake = types.SimpleNamespace(
        recorder=types.SimpleNamespace(recording=True),
        _record_app="claude.exe",
        notifier=types.SimpleNamespace(
            context=types.SimpleNamespace(foreground_process="chrome.exe")),
    )
    assert DesktopApp.current_app(fake) == "claude.exe"

    # Ohne Aufnahme zaehlt der FRISCHE Vordergrund, nicht der 3-s-Poll: Wer in
    # eine App tabbt und sofort den Hotkey haelt, will deren Profile sehen.
    fake.recorder.recording = False
    assert DesktopApp.current_app(fake) == "explorer.exe"

    # Faellt die Sofortabfrage aus, traegt der Poll weiter.
    monkeypatch.setattr("fleech.ui.windowsfocus.foreground_now", lambda: ("", ""))
    assert DesktopApp.current_app(fake) == "chrome.exe"

    # Auch ohne Fokus-Kontext (Linux/fruehe Startphase): leer, nie ein Absturz.
    fake.notifier = types.SimpleNamespace()
    assert DesktopApp.current_app(fake) == ""

def test_aufnahmestart_haelt_den_frischen_vordergrund_fest(qapp, monkeypatch):
    """Der Kern der Meldung: Tabben und sofort diktieren.

    Der 3-s-Poll haette bis zu drei Sekunden lang die VORIGE App geliefert — der
    Text landet dann im richtigen Fenster, aber im falschen Format.
    """
    import types

    from fleech.ui.desktop import DesktopApp

    monkeypatch.setattr("fleech.ui.windowsfocus.foreground_now",
                        lambda: ("claude.exe", "Claude — neuer Chat"))
    fake = types.SimpleNamespace(
        controller=types.SimpleNamespace(stop_if_active=lambda: None),
        focus=types.SimpleNamespace(
            may_record=lambda math_mode=False: (True, ""),
            on_recording_start=lambda: None),
        notifier=types.SimpleNamespace(context=types.SimpleNamespace(
            foreground_process="chrome.exe", foreground_title="Alt")),
        settings=types.SimpleNamespace(
            output=types.SimpleNamespace(restore_focus=False)),
        pipeline=types.SimpleNamespace(
            injector=types.SimpleNamespace(set_focus_target=lambda t: None)),
        recorder=types.SimpleNamespace(start=lambda: None),
        bus=types.SimpleNamespace(set_state=lambda *a: None),
        sounds=types.SimpleNamespace(play=lambda n: None),
    )
    try:
        DesktopApp._on_record_start(fake, "dictate")
    except Exception:
        pass                       # spaetere Schritte brauchen echte Bausteine
    assert fake._record_app == "claude.exe"      # nicht chrome.exe aus dem Poll
    assert fake._record_title == "Claude — neuer Chat"

# -- Profil-Liste: Klick daneben schliesst (v4.11.0) -----------------------------------

def _picker(qapp, monkeypatch, cursor=(400, 300)):
    from PySide6.QtCore import QPoint

    from fleech.ui.profilepicker import ProfilePicker

    monkeypatch.setattr("PySide6.QtGui.QCursor.pos",
                        staticmethod(lambda: QPoint(*cursor)))
    p = ProfilePicker()
    p.show_at_cursor(["Standard", "E-Mail"], aktiv="")
    return p

def test_liste_schliesst_bei_klick_in_eine_fremde_anwendung(qapp, monkeypatch):
    """Der gemeldete Fall: Die Liste nimmt nie den Fokus, ein Klick daneben geht
    also direkt an die andere Anwendung — Qt sieht davon nichts. Ohne eigene
    Wache blieb sie stehen, „bis was gedrueckt wird"."""
    from PySide6.QtCore import QPoint

    p = _picker(qapp, monkeypatch)
    assert not p.isHidden()

    # Maustaste gedrueckt, Zeiger WEIT weg von der Liste.
    monkeypatch.setattr(type(p), "_gedrueckt", staticmethod(lambda: True))
    weit = p.geometry().bottomRight() + QPoint(400, 400)
    monkeypatch.setattr("PySide6.QtGui.QCursor.pos", staticmethod(lambda: weit))
    p._pruefe_fremdklick()
    assert p.isHidden()

def test_klick_auf_die_liste_selbst_schliesst_nicht_vorschnell(qapp, monkeypatch):
    """Sonst waere die Liste weg, bevor der Knopf sein clicked() ausloest — man
    koennte kein Profil mehr auswaehlen."""
    p = _picker(qapp, monkeypatch)
    monkeypatch.setattr(type(p), "_gedrueckt", staticmethod(lambda: True))
    monkeypatch.setattr("PySide6.QtGui.QCursor.pos",
                        staticmethod(lambda: p.geometry().center()))
    p._pruefe_fremdklick()
    assert not p.isHidden()
    p.hide()

def test_ohne_klick_bleibt_die_liste_stehen(qapp, monkeypatch):
    from PySide6.QtCore import QPoint

    p = _picker(qapp, monkeypatch)
    monkeypatch.setattr(type(p), "_gedrueckt", staticmethod(lambda: False))
    monkeypatch.setattr("PySide6.QtGui.QCursor.pos",
                        staticmethod(lambda: QPoint(1500, 900)))
    for _ in range(5):
        p._pruefe_fremdklick()
    assert not p.isHidden()
    p.hide()

def test_wache_laeuft_nur_solange_die_liste_offen_ist(qapp, monkeypatch):
    """Ein Timer, der nach dem Schliessen weiterpollt, ist stille Dauerlast."""
    import sys

    p = _picker(qapp, monkeypatch)
    if sys.platform == "win32":
        assert p._wache is not None and p._wache.isActive()
    p.hide()
    assert p._wache is None or not p._wache.isActive()

def test_wache_ueberlebt_eine_kaputte_maus_abfrage(qapp, monkeypatch):
    """Faellt die Systemabfrage aus, darf die Liste nicht mitreissen — sie ist
    ueber Escape und Auswahl weiterhin bedienbar."""
    def kaputt():
        raise OSError("kein user32")

    p = _picker(qapp, monkeypatch)
    monkeypatch.setattr(type(p), "_gedrueckt", staticmethod(kaputt))
    p._pruefe_fremdklick()                 # darf nicht werfen
    assert not p.isHidden()
    p.hide()


# -- Profile sichern und zurueckholen (V-10/G-6) ---------------------------------------

def _karten_knoepfe(seite):
    from PySide6.QtWidgets import QPushButton

    return {k.text(): k for k in seite._vorschlag_karte.findChildren(QPushButton)}
