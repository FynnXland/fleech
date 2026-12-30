"""Die Oberflaeche haelt in jeder Fenstergroesse (Bedingung des Nutzers, 2026-12-22).

Geprueft wird je Seite von der Mindestgroesse bis zu einem grossen Fenster: Nichts ist
breiter als sein Platz, und Geschwister in einer Reihe ueberlappen sich nicht.
"""

import pytest
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QLabel

from fleech.ui.main_window import MINDESTGROESSE
from uihelpers import make_main_window, warte_statistik

GROESSEN = [MINDESTGROESSE, (860, 600), (1010, 640), (1100, 700), (1280, 800), (1920, 1080)]


def _ueberlaeufe(wurzel) -> list[str]:
    """Sichtbare Widgets, die rechts oder links aus der Seite ragen (Scrollbereiche
    duerfen senkrecht mehr Inhalt haben, waagerecht nicht)."""
    from PySide6.QtWidgets import QWidget

    funde = []
    for w in wurzel.findChildren(QWidget):
        if not w.isVisibleTo(wurzel) or w.width() <= 0:
            continue
        links = w.mapTo(wurzel, QPoint(0, 0)).x()
        if links < 0 or links + w.width() > wurzel.width():
            funde.append(f"{type(w).__name__} {w.objectName()} {links}+{w.width()} > {wurzel.width()}")
    return funde


def _ueberlappungen(wurzel) -> list[str]:
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

    from fleech.ui.weg.tabfolge import teile_von

    funde = []
    for lay in wurzel.findChildren(QHBoxLayout) + wurzel.findChildren(QVBoxLayout):
        teile = [(w, w.geometry()) for w in teile_von(lay) if isinstance(w, QWidget)]
        teile = [(w, g) for w, g in teile if w.isVisibleTo(wurzel) and not g.isEmpty()]
        for i, (a, ga) in enumerate(teile):
            for b, gb in teile[i + 1:]:
                schnitt = QRect(ga).intersected(gb)
                if schnitt.width() > 1 and schnitt.height() > 1:
                    funde.append(f"{type(a).__name__} über {type(b).__name__} in "
                                 f"{type(lay.parentWidget()).__name__}")
    return funde


SEITEN = ["home", "insights", "stimme", "woerter", "allgemein", "format"]


@pytest.fixture(params=["de", "en"])
def sprache(request):
    """Englisch ist mal kuerzer, mal laenger — beides muss passen."""
    import fleech.i18n as i18n

    vorher = i18n.aktuell()
    i18n.setze(request.param)
    yield request.param
    i18n.setze(vorher)


@pytest.mark.parametrize("art, winget", [("fehlt", True), ("fehlt", False),
                                         ("startet_nicht", True), ("zu_alt", True)])
def test_ollama_fenster_haelt_in_der_mindestgroesse(qapp, monkeypatch, sprache, art, winget):
    from types import SimpleNamespace

    from fleech import ollama_setup
    from fleech.ui.ollamadialog import OllamaDialog

    monkeypatch.setattr(ollama_setup, "status", lambda *a, **k: "missing")
    monkeypatch.setattr(ollama_setup, "install_available", lambda: winget)
    ep = SimpleNamespace(model="gemma4:e2b", base_url="http://127.0.0.1:11434", provider="ollama")
    d = OllamaDialog(art, [ep], "large-v3-turbo", ep.base_url, nachsehen=False)
    d.resize(d.minimumSize())
    d.grab()                                       # ordnet an, ohne zu zeigen
    assert not _ueberlaeufe(d) and not _ueberlappungen(d)
    assert not [w.text() for w in d.findChildren(QLabel)
                if w.isVisibleTo(d) and w.wordWrap() and w.height() < w.heightForWidth(w.width())]


@pytest.mark.parametrize("fall", ["arbeitet", "beides", "klein", "unklar", "passt", "umgestellt"])
def test_rechner_fenster_haelt_in_der_mindestgroesse(qapp, sprache, fall):
    from fleech.empfehlung import AUS, KLEIN, Aenderung
    from fleech.rechner import Rechner
    from fleech.ui.rechnerdialog import RechnerDialog

    d = RechnerDialog(lambda a: None, lambda a: None)
    r = Rechner("x", 8, 15.8, "NVIDIA GeForce GTX 1650 with Max-Q Design", 4.0, fall == "klein")
    if fall != "arbeitet":
        d.zeige(r, {"klein": Aenderung(True, KLEIN), "beides": Aenderung(True, AUS),
                    "umgestellt": Aenderung(True, AUS)}.get(fall, Aenderung()), fall == "unklar")
    if fall == "umgestellt":
        d.ja.click()
    d.resize(d.minimumSize())
    for _ in range(3):
        d.grab()
        qapp.processEvents()
    assert not _ueberlaeufe(d) and not _ueberlappungen(d)
    assert not [w.text() for w in d.findChildren(QLabel)
                if w.isVisibleTo(d) and w.wordWrap() and w.height() < w.heightForWidth(w.width())]


@pytest.mark.parametrize("breite", [MINDESTGROESSE[0], 860, 1280])
def test_fusszeile_haelt_auch_ohne_ollama(qapp, sprache, breite):
    from fleech.ui.weg.fusszeile import Fusszeile
    from fleech.usersettings import UserSettings

    f = Fusszeile(UserSettings(), vordergrund=lambda: ("chrome.exe", ""))
    f.setze_geraete("Strg+Umschalt+F9", "Mikrofon")
    f.setze_ki("fehlt")
    f.resize(breite, f.height())
    f.grab()
    assert not f.beheben.isHidden() and not _ueberlaeufe(f) and not _ueberlappungen(f)


@pytest.mark.parametrize("seite", SEITEN)
def test_nichts_laeuft_ueber(qapp, tmp_path, monkeypatch, sprache, seite):
    fenster, *_ = make_main_window(tmp_path, monkeypatch, with_data=True)
    fenster.show_page(seite)
    if seite == "insights":
        warte_statistik(fenster)
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(3):
            fenster.grab()
            qapp.processEvents()
        assert (fenster.width(), fenster.height()) == (b, h), "Mindestbreite einer Seite zu groß"
        for fund in _ueberlaeufe(fenster) + _ueberlappungen(fenster):
            probleme.append(f"{b}x{h}: {fund}")
    assert not probleme, "\n".join(probleme[:20])


@pytest.mark.parametrize("text", ["", "a", "eintrag", "gibtesnicht", "xx" * 60])
def test_offene_suche_bleibt_im_fenster(qapp, tmp_path, monkeypatch, sprache, text):
    fenster, *_ = make_main_window(tmp_path, monkeypatch, with_data=True)
    fenster.settings.output.dictionary[:] = ["a" * 90, *(f"Eintrag {i}" for i in range(9))]
    fenster.show()
    suche, liste = fenster.suche, fenster.suche.liste
    suche._geh_auf()
    if text:
        from fleech.ui.weg.suche import _antworte

        suche.feld.setText(text)
        suche._zeige(text, _antworte(fenster._store, 0, text)[2])
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(3):
            qapp.processEvents()
        ort = f"{b}x{h}"
        assert not liste.isHidden() and fenster.rect().contains(liste.geometry()), ort
        assert liste.y() > suche.feld.mapTo(fenster, QPoint(0, suche.feld.height())).y(), ort
        assert not _ueberlaeufe(fenster), ort
        if not liste.hinweis.isHidden():
            noetig = liste.hinweis.heightForWidth(liste.hinweis.width())
            assert liste.hinweis.height() >= noetig, f"{ort}: Hinweis abgeschnitten"
        assert suche.feld.width() >= 130, ort
    fenster.hide()


def test_geraetename_ohne_das_windows_wort():
    from fleech.ui.desktopapp.status import kurzname, taste_text

    assert kurzname("Mikrofon (Scarlett Solo USB)") == "Scarlett Solo USB"
    assert kurzname("") == "" and kurzname("Yeti") == "Yeti"
    assert taste_text("f9") == "F9" and taste_text("") == ""


def test_station_stimme_haelt_auch_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Mit langem Mikrofonnamen und doppelter Taste: das Breiteste, was dort stehen kann."""
    from fleech.ui.weg.ausserdem import Ausserdem

    fenster, _panel, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    settings.recording.microphone = "Mikrofonarray (Beispielhersteller High Definition Audio)"
    settings.recording.hotkey = settings.recording.pause_hotkey = "ctrl+alt+shift+page_down"
    settings.overlay.visibility, settings.overlay.position = "auto_hide", "custom"
    fenster.show_page("stimme")
    for teil in fenster.stimme.findChildren(Ausserdem):
        teil.oeffne()
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(3):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        probleme += [f"{b}x{h}: {fund}" for fund in
                     _ueberlaeufe(fenster.stimme) + _ueberlappungen(fenster.stimme)]
    assert not probleme, "\n".join(probleme[:20])


def test_station_woerter_haelt_auch_voll_und_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Lange Wörter ohne Leerzeichen, offene Formulare, ausgeklappte Listen."""
    from fleech.ui.weg.ausserdem import Ausserdem

    fenster, _panel, _store, settings, _ = make_main_window(tmp_path, monkeypatch)
    o = settings.output
    o.dictionary[:] = [f"Begriff {i}" for i in range(12)] + [
        "Donaudampfschifffahrtsgesellschaftskapitänsmütze" * 2,
        "wasfleechdahörtundniemandtrennenkann" * 3 + " => " + "Rindfleischetikettierung" * 4]
    o.textbausteine[:] = ["Baustein Adresse => " + "Musterweg 1\\n" * 6]
    o.dictionary_ignores[:] = ["a" * 90 + " => " + "b" * 90]
    o.trigger_word = "Konstantinopolitanischer Dudelsack"
    settings.advanced.stt_modell, settings.ki.anbieter = "deutsch", "aus"
    fenster.show_page("woerter")
    seite = fenster.woerter
    for teil in seite.findChildren(Ausserdem):
        teil.oeffne()
    seite.woerter._getan("mehr")
    seite.woerter._oeffne(13)
    seite.bausteine._oeffne(0)
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(4):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        probleme += [f"{b}x{h}: {fund}" for fund in _ueberlaeufe(seite) + _ueberlappungen(seite)]
        liste = seite.woerter.liste                      # nichts abgeschnitten, keine Lücke
        letzte = liste.visualRect(liste.modell.index(liste.modell.rowCount() - 1))
        assert letzte.bottom() + 1 == liste.height(), f"{b}x{h}"
    assert not probleme, "\n".join(probleme[:20])


def test_seite_allgemein_haelt_auch_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Jeder Hinweis zugleich, dazu das Längste, was in die Sätze passt."""
    import time

    from fleech.ui import autostart
    from fleech.ui.weg.ausserdem import Ausserdem
    from fleech.ui.weg.freigaben import Freigaben

    fenster, dienst, _store, s, _ = make_main_window(tmp_path, monkeypatch)
    monkeypatch.setattr(autostart, "is_autostart_enabled", lambda: False)
    s.general.autostart, s.general.verlauf_tage = True, 45
    s.general.ui_language = "de" if sprache == "en" else "en"
    s.general.display_name = "Konstantin-Maximilian Beispielhausen-Musterdorf der Dritte"
    s.advanced.update_feed_url = "https://updates.beispielhausen.example.org/pfad/fleech.json"
    s.advanced.llm_keep_warm, s.ki.anbieter = "off", "aus"
    s.recording.undo_hotkey = "ctrl+alt+shift+page_down"
    s.recording.paste_last_hotkey = "ctrl+alt+shift+page_up"
    dienst.leistung_hooks = {"freigaben": lambda: [
        (time.time(), "Ein Spiel mit einem sehr langen Namen läuft gerade", "spiel.exe")]}
    seite = fenster.allgemein
    fenster.show_page("allgemein")
    for teil in seite.findChildren(Ausserdem):
        teil.oeffne()
    seite.findChild(Freigaben).zeige()
    seite.wayland.setze("• eins\n• zwei")
    seite._zeige_gefunden("Fehlgeschlagen: " + "x " * 30)
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(4):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        probleme += [f"{b}x{h}: {fund}" for fund in _ueberlaeufe(seite) + _ueberlappungen(seite)]
    assert not probleme, "\n".join(probleme[:20])


def test_station_format_haelt_auch_voll_und_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Dreißig Formate, lange Namen, vierzehn Apps in einem, dazu jeder Hinweis der KI."""
    from fleech.ui.weg.ausserdem import Ausserdem
    from fleech.ui.weg.satz import Satz

    monkeypatch.setattr("fleech.ui.windowsfocus.list_visible_window_processes",
                        lambda: ["Code.exe"])
    fenster, _panel, _store, s, _ = make_main_window(tmp_path, monkeypatch)
    lang = "Donaudampfschifffahrtsgesellschaftskapitänsmützenbeschaffungsprotokoll" * 2
    s.profiles.items[:] = [{"name": "Standard", "default": True}] + [
        {"name": f"Beispiel {i}", "apps": [f"programm{i}.exe"]} for i in range(27)] + [
        {"name": lang, "apps": [f"anwendung-nummer-{i}.exe" for i in range(14)] + [
            "Code.exe :: " + "ein sehr langer Fenstertitel " * 4]},
        {"name": "Kurz", "mode": "email", "apps": ["O" * 60 + ".exe"]}]
    s.profiles.vorschlag_ignores = ["L" * 50 + ".exe", "spiel.exe"]
    s.ki.anbieter, s.ki.hinweis_modell, s.ki.modell = "openai", "neu", "modell-" * 12
    fenster.show_page("format")
    seite = fenster.format
    probleme = []
    for nr in (27, 28):
        seite.formate.zeilen[nr].kopf.click()
        for teil in seite.findChildren(Ausserdem):
            teil.oeffne()
        seite.appwechsel.app.setze("Code.exe")
        seite.appwechsel.refresh()
        for b, h in GROESSEN:
            fenster.resize(b, h)
            for _ in range(4):
                fenster.grab()
                qapp.processEvents()
            assert fenster.width() == b
            probleme += [f"{b}x{h}: {f}" for f in _ueberlaeufe(seite) + _ueberlappungen(seite)]
            probleme += [f"{b}x{h}: gestaucht: {w.vorgelesen()[:50]}"
                         for w in seite.findChildren(Satz) if w.isVisibleTo(seite)
                         and w.height() < w.heightForWidth(w.width())]
    assert not probleme, "\n".join(probleme[:20])


def test_station_format_haelt_auch_mit_ausgeschalteten_formaten(qapp, tmp_path, monkeypatch,
                                                                  sprache):
    from fleech.ui.weg.ausserdem import Ausserdem

    monkeypatch.setattr("fleech.ui.windowsfocus.list_visible_window_processes", lambda: [])
    fenster, _dienst, _store, s, _ = make_main_window(tmp_path, monkeypatch)
    s.profiles.items[0]["name"] = "Ein recht langer Name fürs Standardformat"
    s.profiles.items[0]["apps"] = ["programm.exe", "programm.exe :: Titel"]
    s.profiles.enabled = False
    fenster.show_page("format")
    seite = fenster.format
    seite.formate.zeilen[0].kopf.click()
    for teil in seite.findChildren(Ausserdem):
        teil.oeffne()
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        fenster.fuss.aktualisiere()
        for _ in range(4):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        for teil in (seite, fenster.fuss):
            probleme += [f"{b}x{h}: {f}" for f in _ueberlaeufe(teil) + _ueberlappungen(teil)]
    assert not probleme, "\n".join(probleme[:20])


def test_statistik_haelt_auch_mit_vielen_apps_aufgeklappt(qapp, tmp_path, monkeypatch, sprache):
    """Vierzehn Apps und Formate, der Rest hinter „weitere“ aufgeklappt, dazu ein langer Name."""
    import time

    from fleech.history import DictationRecord
    from fleech.ui.weg.ausserdem import Ausserdem

    fenster, _dienst, store, _s, _ = make_main_window(tmp_path, monkeypatch)
    for i in range(14):
        store.add(DictationRecord(
            ts=time.time() - i * 60, raw="Drei Wörter hier", cleaned="Drei Wörter hier.",
            audio_seconds=2.0, app=("anwendung-mit-langem-namen-" * 3 if not i else f"app{i}") + ".exe",
            profile="Sehr langes Format " * 5 if not i else f"Format {i}"))
    fenster.show_page("insights")
    warte_statistik(fenster)
    weitere = [a for a in fenster.insights.findChildren(Ausserdem)]
    for teil in weitere:
        teil.oeffne()
    texte = [w.text() for w in fenster.insights.findChildren(QLabel) if w.isVisibleTo(fenster.insights)]
    assert {"app13", "Format 13"} <= set(texte)
    probleme = []
    for b, h in GROESSEN:
        fenster.resize(b, h)
        for _ in range(4):
            fenster.grab()
            qapp.processEvents()
        assert fenster.width() == b
        probleme += [f"{b}x{h}: {f}" for f in
                     _ueberlaeufe(fenster.insights) + _ueberlappungen(fenster.insights)]
    assert not probleme, "\n".join(probleme[:20])
