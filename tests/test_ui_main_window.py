"""Hauptfenster: Navigation, Einstellungen, Home-Liste, Insights, Ratschlaege.

Teil der Qt-Smoke-Tests (offscreen, siehe conftest.py): Widgets bauen, Zustaende
schalten, Persistenz-Callbacks pruefen. Keine Optik-Pruefung.
"""

import pytest

pytest.importorskip("PySide6")

from fleech.usersettings import UserSettings
from uihelpers import make_main_window, warte_statistik


def test_main_window_close_saves_geometry_and_goes_to_tray(qapp, tmp_path, monkeypatch):
    window, _p, _st, settings, changed = make_main_window(tmp_path, monkeypatch)
    window.close()  # closeEvent → Geometrie gespeichert + Tray-Callback
    qapp.processEvents()
    assert "tray" in changed
    assert settings.window.width > 0
    assert (tmp_path / "settings.json").is_file()

def test_main_window_navigation_and_refresh(qapp, tmp_path, monkeypatch):
    window, _p, _st, _s, _c = make_main_window(tmp_path, monkeypatch, with_data=True)
    window.show_page("insights")
    assert window._stack.currentIndex() == 1
    assert warte_statistik(window).stand.stats.total_words > 0      # Daten kamen an
    window.show_page("home")
    assert window._stack.currentIndex() == 0
    assert len(window.home.liste.eintraege()) == 3
    for i, name in enumerate(window.PAGE_KEYS):
        window.show_page(name)
        assert window._stack.currentIndex() == i and window._stack.currentWidget() is getattr(window, name)
    window.show_page("settings")                       # unbekannt: zurück zum Verlauf
    assert window._stack.currentWidget() is window.home

def test_main_window_empty_store_shows_hint(qapp, tmp_path, monkeypatch):
    window, _p, _st, _s, _c = make_main_window(tmp_path, monkeypatch, with_data=False)
    window.show_page("home")     # darf ohne Daten nicht crashen
    window.show_page("insights")
    seite = warte_statistik(window)
    assert "nichts auszuwerten" in seite._meldung.texte[0].text() and seite.antwort.isHidden()

def _accent_fraction(pixmap, y: int, accent_hex: str, tol: int = 30) -> float:
    """Anteil (0..1) der Bildbreite bei Zeile y, der in Akzentfarbe gemalt ist —
    fuer Pixel-genaue Fuellstands-Checks statt Vermutungen ueber Widget-Geometrie."""
    from PySide6.QtGui import QColor

    img = pixmap.toImage()
    accent = QColor(accent_hex)

    def close(c):
        return (abs(c.red() - accent.red()) < tol and abs(c.green() - accent.green()) < tol
                and abs(c.blue() - accent.blue()) < tol)

    w = img.width()
    filled = 0
    for x in range(w):
        if close(img.pixelColor(x, y)):
            filled = x + 1
        elif filled and x - filled > 3:  # Rest ist TRACK-Farbe → Fuellkante gefunden
            break
    return filled / w

def test_usage_bar_fill_proportional_to_share(qapp):
    """Regression: der fruehere QFrame+qlineargradient-Hack loeste die Stop-Position
    manchmal VOR der finalen Layout-Breite auf und fror die Fuellung auf einen
    winzigen, share-unabhaengigen Streifen ein. UsageBar malt selbst bei jedem
    paintEvent anhand der AKTUELLEN Breite — muss fuer jeden Anteil proportional
    bleiben, auch bei sehr kleinen Prozentwerten (2 %, 1 %)."""
    from fleech.ui.theme import ACCENT_DIM
    from fleech.ui.widgets import UsageBar

    bar = UsageBar()
    bar.resize(200, bar.height())  # Hoehe ist fixiert (6px, Design-System)
    for share, lo, hi in ((0.73, 0.65, 0.80), (0.13, 0.08, 0.20), (0.02, 0.02, 0.12)):
        bar.set_share(share)
        frac = _accent_fraction(bar.grab(), bar.height() // 2, ACCENT_DIM)
        assert lo <= frac <= hi, f"share={share}: gefuellt={frac:.2f}"


def test_home_delete_single_entry(qapp, tmp_path, monkeypatch):
    window, _p, store, _s, _c = make_main_window(tmp_path, monkeypatch, with_data=True)
    window.show_page("home")
    before = store.recent(limit=50)
    assert len(before) == 3
    victim_id = before[0]["id"]

    window.home.loesche(victim_id)
    after = store.recent(limit=50)
    assert len(after) == 2
    assert victim_id not in [e["id"] for e in after]
    window.show_page("insights")
    assert warte_statistik(window).stand.stats.total_dictations == 2

def test_history_delete_and_recent_has_id(tmp_path):
    import time

    from fleech.history import DictationRecord, HistoryStore

    store = HistoryStore(tmp_path / "h.db")
    for i in range(3):
        store.add(DictationRecord(ts=time.time() - i, raw="a b c",
                                  cleaned=f"Eintrag {i}.", audio_seconds=2.0))
    rows = store.recent()
    assert all("id" in r for r in rows)
    store.delete(rows[0]["id"])
    assert len(store.recent()) == 2
    store.delete(999999)  # nicht vorhanden → kein Fehler
    assert len(store.recent()) == 2


def test_interface_settings_roundtrip(tmp_path):
    import fleech.usersettings as us

    path = tmp_path / "settings.json"
    settings = UserSettings()
    settings.interface.insights_show_streak = False
    settings.interface.home_show_stats = False
    settings.save(path)
    loaded = us.UserSettings.load(path)
    assert loaded.interface.insights_show_streak is False
    assert loaded.interface.home_show_stats is False
    assert loaded.interface.insights_show_wpm is True  # Default unangetastet

def test_insights_advice_offers_one_click_rule(qapp, tmp_path, monkeypatch):
    """Insights waren rein deskriptiv. Aus „kimano wurde 3x zu Kimono korrigiert"
    wird jetzt per Klick eine Woerterbuch-Regel — ohne Umweg ueber die Einstellungen."""
    import time

    from fleech.history import DictationRecord

    window, panel, store, settings, _changed = make_main_window(tmp_path, monkeypatch)
    now = time.time()
    for i in range(3):
        store.add(DictationRecord(
            ts=now - i, raw="wir nutzen kimano dafuer",
            cleaned="wir nutzen Kimono dafuer", audio_seconds=5.0, app="Test.exe",
            mode="cleanup", tier="simple", status="ok", stt_ms=200, llm_ms=900,
        ))
    window.show_page("insights")
    seite = warte_statistik(window)
    # isHidden() statt isVisible(): ohne gezeigtes Fenster ist Letzteres immer False.
    assert not seite.vorschlag.isHidden()

    buttons = [b for z in seite.vorschlaege.reihen.zeilen for b in z.knoepfe
               if b.text() == "Immer so schreiben"]
    assert buttons, "kein Ein-Klick-Vorschlag erzeugt"
    buttons[0].click()
    qapp.processEvents()
    assert "kimano => Kimono" in settings.output.dictionary
    window.show_page("woerter")             # steht auch in der Liste der Station
    assert any(z.rechts == "Kimono" for z in window.woerter.woerter.quelle.zeilen())
    # Zweiter Klick darf keine Dublette anlegen.
    window._add_dictionary_rule("kimano", "Kimono")
    assert settings.output.dictionary.count("kimano => Kimono") == 1

def test_woerter_karte_zeigt_einen_buchvergleich():
    """Die Zeile unter „Wörter diktiert" trug bis v3.7.3 den Lokal-Anteil. Seit es
    gar keinen Cloud-Pfad mehr gibt (v3.6.0), konnte sie nichts anderes mehr sagen
    als „100 % lokal" — tote Fläche. Jetzt steht dort ein Größenvergleich."""
    from fleech.milestones import word_milestone

    assert "Fache von" in word_milestone(74_245)
    assert word_milestone(0) == ""

def _advice_page(tmp_path, settings, pairs):
    """InsightsPage mit vorbereiteter Historie voller Korrektur-Paare."""
    import time as _t

    from fleech.history import DictationRecord, HistoryStore
    from fleech.ui.weg.seite_statistik import SeiteStatistik

    store = HistoryStore(tmp_path / "advice.db")
    now = _t.time()
    for i, (wrong, right) in enumerate(pairs):
        for n in range(3):          # min_count=2 → mindestens zweimal noetig
            store.add(DictationRecord(
                ts=now - (i * 10 + n), raw=f"wir nutzen {wrong} heute",
                cleaned=f"Wir nutzen {right} heute.", audio_seconds=5.0,
                app="Code.exe", mode="cleanup", tier="simple", status="ok",
                stt_ms=200, llm_ms=800))
    taken: list = []
    page = SeiteStatistik(store, settings, on_add_rule=lambda w, r: taken.append((w, r)))
    page.refresh()
    warte_statistik(page)
    return page, taken

def _advice_labels(page):
    warte_statistik(page)
    return [z._satz.text() for z in page.vorschlaege.reihen.zeilen]

def test_uebernommene_regel_verschwindet_dauerhaft(qapp, tmp_path):
    """Der Fehler, den der Nutzer gemeldet hat: Die Korrektur-Paare bleiben in der
    Historie, also kam der Vorschlag nach dem Übernehmen zurück."""
    from fleech.usersettings import UserSettings

    settings = UserSettings()
    page, _taken = _advice_page(tmp_path, settings, [("playside", "PySide")])
    assert any("playside" in t for t in _advice_labels(page))

    # Regel wie beim Ein-Klick-Übernehmen eintragen …
    settings.output.dictionary.append("playside => PySide")
    page.refresh()
    assert not any("playside" in t for t in _advice_labels(page))

    # … und nach dem Löschen der Regel darf der Vorschlag zu Recht wiederkommen.
    settings.output.dictionary.clear()
    page.refresh()
    assert any("playside" in t for t in _advice_labels(page))

def test_ignorieren_wirkt_ueber_die_sichtbare_liste(qapp, tmp_path, monkeypatch):
    """Ignoriert = Eintrag in dictionary_ignores (sichtbar unter Woerterbuch).
    Zeile loeschen holt den Vorschlag zurueck — genau deshalb darf es dauerhaft sein."""
    from fleech.usersettings import UserSettings

    settings = UserSettings()
    monkeypatch.setattr(UserSettings, "save", lambda self, path=None: None)
    page, _taken = _advice_page(tmp_path, settings, [("kimano", "Kimono")])
    assert any("kimano" in t for t in _advice_labels(page))

    settings.output.dictionary_ignores = ["kimano => kimono"]
    page.refresh()
    assert not any("kimano" in t for t in _advice_labels(page))

    # Zeile im Editor geloescht → Vorschlag kommt zurueck.
    settings.output.dictionary_ignores = []
    page.refresh()
    assert any("kimano" in t for t in _advice_labels(page))

def test_ignorieren_knopf_schreibt_in_die_ignorier_liste(qapp, tmp_path, monkeypatch):
    from fleech.usersettings import UserSettings

    settings = UserSettings()
    monkeypatch.setattr(UserSettings, "save", lambda self, path=None: None)
    page, _taken = _advice_page(tmp_path, settings, [("kimano", "Kimono")])

    ignore = [b for b in page.vorschlaege.reihen.zeilen[0].knoepfe
              if b.text() == "Nicht mehr fragen"]
    assert ignore, "Knopf zum Ablehnen fehlt"
    ignore[0].click()

    assert "kimano => kimono" in settings.output.dictionary_ignores
    assert not any("kimano" in t for t in _advice_labels(page))
    assert settings.output.dictionary_ignores.count("kimano => kimono") == 1

def test_migration_advice_dismissed_nach_dictionary_ignores(tmp_path):
    """Kurzlebiges v1.10.1-Feld advice_dismissed wandert in die sichtbare Liste."""
    import json

    from fleech.usersettings import UserSettings

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"output": {
        "dictionary_ignores": ["alt => bestand"],
        "advice_dismissed": {"kimano => kimono": 123.0, "ALT => BESTAND": 5.0},
    }}), encoding="utf-8")
    settings = UserSettings.load(path)
    assert "kimano => kimono" in settings.output.dictionary_ignores
    # Case-insensitives Duplikat wird nicht doppelt uebernommen.
    assert len([i for i in settings.output.dictionary_ignores
                if i.lower() == "alt => bestand"]) == 1

def test_weitere_vorschlaege_ruecken_nach(qapp, tmp_path):
    """Sind die vordersten Paare erledigt, darf die Karte nicht leer bleiben."""
    from fleech.usersettings import UserSettings

    settings = UserSettings()
    # Echte Wortpaare: top_corrections ueberspringt reine Gross-/Kleinschreibung.
    pairs = [("playside", "PySide"), ("kimano", "Kimono"), ("gitthub", "GitHub"),
             ("pyton", "Python"), ("kosinus", "Cosinus")]
    page, _taken = _advice_page(tmp_path, settings, pairs)
    assert len(_advice_labels(page)) == 3

    for wrong, right in pairs[:3]:
        settings.output.dictionary.append(f"{wrong} => {right}")
    page.refresh()
    # Die drei erledigten sind weg, dahinterliegende ruecken nach.
    labels = _advice_labels(page)
    assert labels and not any("playside" in t for t in labels)

def test_dauer_waehlt_die_passende_einheit():
    """„0,05 h" sagt niemandem etwas, „906 min" auch nicht mehr."""
    from fleech.ui.widgets import _dauer

    assert _dauer(0) == "0 s"
    assert _dauer(46) == "46 s"          # Ø je Diktat — nicht auf „1 min" runden
    assert _dauer(59) == "59 s"
    assert _dauer(60) == "1 min"
    assert _dauer(3600) == "1 h"         # nicht „1 h 0 min"
    assert _dauer(3900) == "1 h 5 min"
    assert _dauer(54360) == "15,1 Stunden"
    assert _dauer(None) == "0 s" and _dauer(-5) == "0 s"
