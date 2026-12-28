"""Die Statistik (Bauplan „Weg“, Schritt 8). Alle Diktate sind erfunden.

Die Zahlen im ersten Teil sind von Hand nachgerechnet, der Rechenweg steht daneben.
"""

import datetime as dt
import threading
import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import fleech.i18n as i18n
import statistikproben
from fleech import auswertung, gruende as g, injection
from fleech.auswertung import lies, seit
from fleech.history import DictationRecord, HistoryStore
from fleech.kennzahlen import haken_bedingung
from fleech.llm.mitschnitt import KiAufruf
from fleech.ui.weg import seite_statistik, statistiksaetze as saetze
from fleech.ui.weg.hakstellen import ABHILFE
from fleech.ui.weg.seite_statistik import SeiteStatistik
from fleech.ui.weg.statistikteile import Zeitband
from fleech.ui.weg.verzeichnis import EINSTELLUNGEN
from fleech.usersettings import UserSettings
from uihelpers import make_main_window, warte_statistik


def _ki(ms, laden=9, modell="gemma3"):
    return [KiAufruf(anbieter="ollama", modell=modell, system="S", eingabe="e", antwort="a",
                     fehler="", ms=ms, laden_ms=laden)]


def _diktat(store, her=60.0, text="eins zwei", stt=100, ki=0, ein=0, laden=9, **kw):
    kw.setdefault("audio_seconds", 2.0)
    kw.setdefault("app", "notizen.exe")
    return store.add(DictationRecord(
        ts=time.time() - her, raw=kw.pop("raw", text), cleaned=text, stt_ms=stt, llm_ms=ki,
        einfuegen_ms=ein, ki=_ki(ki, laden) if ki else [], **kw))


@pytest.fixture
def store(tmp_path):
    return HistoryStore(tmp_path / "h.db")


@pytest.fixture
def bestand(store):
    """Fünf Diktate, dazu eins von vor zehn Tagen.

      Erkennen  KI    Einfügen  zusammen
      200       -     -          200      glatt
      200       600   -          800      glatt
      300       700   50        1050      KI-Frist, unbereinigt
      300       4000  100       4400      KI geladen (3000 ms) und Ende gekürzt
      -         -     -            -      unbereinigt, ohne Grund (ganz alt)
    """
    _diktat(store, 50, "a b c d", stt=200, audio_seconds=2.0)
    _diktat(store, 40, "a b c d e f", stt=200, ki=600, audio_seconds=3.0, profile="E-Mail")
    _diktat(store, 30, "a b", stt=300, ki=700, ein=50, audio_seconds=1.0, reason=g.KI_FRIST,
            status="fallback")
    _diktat(store, 20, "a b c d e f g h", stt=300, ki=4000, ein=100, laden=3000, audio_seconds=4.0,
            reason=g.ENDE_GEKUERZT)
    _diktat(store, 10, "", stt=0, audio_seconds=0.0, status="fallback")
    _diktat(store, 10 * 86400, "a b c", stt=900, audio_seconds=1.0, reason=g.OLLAMA)
    return store


# -- Die Zahlen, von Hand nachgerechnet -------------------------------------------------------


def test_wartezeit_glatte_und_gruende(bestand):
    a = lies(bestand, "week")
    z = a.werte.zahlen
    assert (a.diktate, a.abgelaufen, z.gemessen) == (5, 0, 4)
    # 200, 800, 1050, 4400: der zweite von vier; neun von zehn = der vierte
    assert (z.wartezeit_ms, z.wartezeit_p90_ms) == (800, 4400)
    assert z.wartesekunden == pytest.approx(6.45)
    assert a.werte.glatt == 2
    assert dict(a.werte.haken) == {g.KI_FRIST: 1, g.KI_GELADEN: 1, g.ENDE_GEKUERZT: 1,
                                   g.OHNE_ANGABE: 1}


def test_wo_die_zeit_bleibt_nur_aus_gemessenem(bestand):
    teile = lies(bestand, "week").werte.anteile
    assert (teile["erkennen"].median_ms, teile["erkennen"].gemessen) == (200, 4)
    assert (teile["ki"].median_ms, teile["ki"].gemessen) == (700, 3)       # 600, 700, 4000
    assert (teile["einfuegen"].median_ms, teile["einfuegen"].gemessen) == (50, 2)


def test_ersparnis_und_sprechtempo(bestand):
    a = lies(bestand, "week")
    # 20 Wörter, 10 s gesprochen, 6,45 s gewartet; bei 40 je Minute dauerte Tippen 30 s
    assert (a.stats.total_words, a.stats.total_audio_seconds) == (20, 10.0)
    assert a.stats.wpm == pytest.approx(120)
    assert a.werte.zahlen.gespart(40) == pytest.approx(13.55)
    assert a.werte.zahlen.gespart(150) == 0          # 8 s Tippen: nichts gespart, nie negativ


def test_zeitraeume(bestand):
    assert lies(bestand, "month").diktate == lies(bestand, "all").diktate == 6
    mittag = dt.datetime(2026, 12, 28, 12).timestamp()
    assert seit("day", mittag) == dt.datetime(2026, 12, 28).timestamp()       # Mitternacht
    assert seit("week", mittag) == mittag - 7 * 86400 and seit("all") is None


def test_mehrere_gruende_zaehlen_einzeln_das_diktat_einmal(store):
    _diktat(store, reason=g.TRENNER.join([g.KI_FRIST, g.ENDE_GEKUERZT]))
    _diktat(store, reason=g.mit_detail(g.SINN_GEDREHT, "Zahl 12 fehlt"))
    _diktat(store, reason=g.mit_detail(g.SINN_GEDREHT, "Zahl 7 fehlt"))
    _diktat(store, reason="Ein Grund von früher")
    a = lies(store, "all")
    assert a.werte.glatt == 0 and dict(a.werte.haken) == {
        g.SINN_GEDREHT: 2, g.KI_FRIST: 1, g.ENDE_GEKUERZT: 1, "Ein Grund von früher": 1}


def test_diktate_zeigen_findet_genau_die_gezaehlten(store):
    statistikproben.fuelle(store)
    _diktat(store, reason=g.TRENNER.join([g.KI_FRIST, g.ENDE_GEKUERZT]))
    _diktat(store, status="fallback")
    _diktat(store, reason="100 % _anders")
    a = lies(store, "month")
    assert len(a.werte.haken) >= 9
    for grund, anzahl in a.werte.haken:
        assert len(store.search(grund=grund, von=seit("month"), limit=9999)) == anzahl, grund
    assert haken_bedingung(g.KI_FRIST)[1]            # als Wert gebunden, nicht im SQL


def test_kein_grund_ist_der_anfang_eines_anderen():
    """Sonst zählte `schluessel` den längeren unter dem kürzeren mit."""
    alle = list(g.KURZFORM)
    assert not [(a, b) for a in alle for b in alle if a != b and b.startswith(a)]


def test_abgelaufene_diktate_zaehlen_nur_als_zahl(tmp_path):
    store = HistoryStore(tmp_path / "h.db", aufbewahrung_tage=5)
    _diktat(store, 60, "a b")
    _diktat(store, 9 * 86400, "a b c", stt=5000)
    store.aufbewahren()
    a = lies(store, "all")
    assert (a.stats.total_dictations, a.diktate, a.abgelaufen) == (2, 1, 1)
    assert a.werte.zahlen.wartezeit_ms == 100
    assert "Von 1 älteren" in saetze.grundlage(a)


# -- Das Einfügen wird gemessen ------------------------------------------------------------------


class _Injektor(injection.TextInjector):
    def __init__(self):
        super().__init__(restore_clipboard=False, paste_delay_ms=80)
        self.ablage = ""

    def _get_clipboard(self):
        return self.ablage

    def _set_clipboard(self, text):
        self.ablage = text

    def _paste_keystroke(self):
        time.sleep(0.03)


def test_einfuegezeit_endet_beim_tastendruck():
    inj = _Injektor()
    assert injection.einfuegezeit(inj) == 0
    inj.inject("Hallo")
    ms = injection.einfuegezeit(inj)
    assert 25 <= ms < 80                              # ohne die Pause danach
    assert injection.einfuegezeit(inj) == 0           # abgeholt
    inj.nur_ablage = True
    inj.inject("Hallo")
    assert injection.einfuegezeit(inj) == 0           # nur Zwischenablage: nichts gemessen
    assert injection.einfuegezeit(None) == 0 == injection.einfuegezeit(object.__new__(_Injektor))


def test_alte_datenbank_bekommt_die_spalte_und_behaelt_alles(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    nr = _diktat(store, text="Bleibt da.", stt=210, ki=500)
    with store._connect() as con:
        con.execute("ALTER TABLE dictations DROP COLUMN einfuegen_ms")
    neu = HistoryStore(tmp_path / "h.db")
    eintrag = neu.recent()[0]
    assert (eintrag["id"], eintrag["cleaned"], eintrag["stt_ms"]) == (nr, "Bleibt da.", 210)
    assert lies(neu, "all").werte.anteile["einfuegen"].gemessen == 0
    sicherung = neu.entnehme(_diktat(neu, ein=44))
    assert neu.lege_zurueck(sicherung)
    assert lies(neu, "all").werte.anteile["einfuegen"].median_ms == 44


# -- Die Sätze -----------------------------------------------------------------------------------------


def _antwort(store, zeitraum="all"):
    satz, werte = saetze.antwort(lies(store, zeitraum))
    return satz.format(**werte)


def test_bei_wenigen_diktaten_kein_neun_von_zehn(store):
    _diktat(store, stt=1100)
    assert _antwort(store) == "Dein Text stand 1,1 Sekunden nach dem Loslassen da. Es kam glatt an."
    _diktat(store, stt=2400, reason=g.KI_FRIST)
    assert _antwort(store) == ("Meist steht dein Text 1,1 Sekunden nach dem Loslassen da, "
                               "spätestens nach 2,4 Sekunden. 1 von 2 kamen glatt an.")
    for _ in range(8):
        _diktat(store, stt=1100)
    assert _antwort(store) == ("Meist steht dein Text 1,1 Sekunden nach dem Loslassen da, bei neun "
                               "von zehn Diktaten nach höchstens 1,1 Sekunden. "
                               "9 von 10 kamen glatt an.")


def test_hundert_von_hundert_nur_wenn_es_stimmt():
    assert saetze._glatt_satz(999, 1000) == "99 von 100 kamen glatt an."
    assert saetze._glatt_satz(1000, 1000) == "Alle 1.000 kamen glatt an."
    assert saetze._glatt_satz(0, 7) == "Keins von 7 kam glatt an."
    assert saetze._glatt_satz(0, 1) == "Glatt lief es nicht."


def test_fehlende_messwerte_werden_genannt(bestand):
    a = lies(bestand, "week")
    assert "Zeiten gibt es für 4 von 5 Diktaten." in saetze.grundlage(a)
    text = saetze.zeitgrundlage(a)
    assert "Einfügen ist bei 2 von 5 Diktaten gemessen" in text and "KI lief bei 3 von 5" in text


def test_ohne_eine_einzige_einfuegezeit_steht_kein_wert_da(store):
    _diktat(store, stt=200, ki=600)
    a = lies(store, "all")
    assert [n for n, _ in saetze.zeitschritte(a)] == ["Erkennen", "KI"]
    assert "erst bei neuen Diktaten" in saetze.zeitgrundlage(a)


def test_glatt_wird_nur_erklaert_wenn_etwas_hakte(store):
    _diktat(store)
    assert "Wo es hakte" not in saetze.grundlage(lies(store, "all"))
    _diktat(store, reason=g.KI_FRIST)
    assert "Wo es hakte" in saetze.grundlage(lies(store, "all"))


def test_muster_nur_wo_der_zeitraum_es_hergibt(store):
    for i in range(6):
        _diktat(store, i)
    assert "Wochentag" not in saetze.muster(lies(store, "day"))
    assert "Dein aktivster Wochentag" in saetze.muster(lies(store, "week"))


def test_trendwarnung_nur_bei_deutlichem_anstieg():
    assert saetze.trendwarnung((0.4, 0.05, 9)).startswith("In den letzten drei Tagen kamen 40 %")
    for trend in ((0.4, 0.05, 4), (0.2, 0.0, 50), (0.4, 0.35, 50)):
        assert saetze.trendwarnung(trend) == ""


# -- Zeitband ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("werte", [(210, 770, 120), (210, 9000, 1), (5, 5, 9000), (300, 900)])
@pytest.mark.parametrize("breite", [300, 680, 960])
def test_zeitband_passt_und_beschriftung_liegt_nie_uebereinander(qapp, werte, breite):
    band = Zeitband()
    band.setze(list(zip(("Erkennen", "KI", "Einfügen"), werte)))
    stuecke, schrift = band.stuecke(breite), band.schriftstellen(breite)
    assert stuecke[-1][0] + stuecke[-1][1] == pytest.approx(breite)
    assert all(b >= band.SCHMALSTES - 0.01 for _x, b in stuecke)
    assert all(a[0] + a[1] < b[0] for a, b in zip(schrift, schrift[1:]))
    assert schrift[0][0] >= 0 and schrift[-1][0] + schrift[-1][1] <= breite + 0.01
    assert "KI" in band.accessibleName()


# -- Die Seite ------------------------------------------------------------------------------------------------


@pytest.fixture
def seite(qapp, store):
    s = SeiteStatistik(store, UserSettings())
    s.resize(1100, 700)
    return s


def _frisch(seite):
    seite.refresh()
    return warte_statistik(seite)


def _sichtbar(seite) -> set[str]:
    return {n for n in ("aus", "antwort", "zeit", "hakte", "vorschlag", "tage", "sprechen", "mehr")
            if not getattr(seite, n).isHidden()}


def test_ohne_diktate(seite):
    _frisch(seite)
    assert _sichtbar(seite) == set()
    assert seite._meldung.texte[0].text() == "Noch gibt es nichts auszuwerten."
    assert seite._meldung.knopf.isHidden()


def test_mit_einem_diktat(seite, store):
    _diktat(store, stt=900, ein=40)
    _frisch(seite)
    assert _sichtbar(seite) == {"antwort", "zeit", "tage", "sprechen", "mehr"}
    assert "1 Diktat, zusammen 2 Wörter." in seite.gesprochen.text()
    assert "Gerade 1 Tag in Folge." in seite.serientext.text()


def test_verlauf_aus_mit_und_ohne_alte_diktate(seite, store):
    seite._settings.general.save_history = False
    _frisch(seite)
    gerufen = []
    seite.einstellung_gewuenscht.connect(lambda *a: gerufen.append(a))
    assert seite._meldung.texte[0].text() == "Der Verlauf ist ausgeschaltet."
    seite._meldung.knopf.click()
    assert gerufen == [("verlauf", "")]
    _diktat(store)
    _frisch(seite)
    assert {"aus", "antwort"} <= _sichtbar(seite)        # sagt, dass nichts dazukommt


def test_leerer_zeitraum_zeigt_den_rest(seite, store):
    _diktat(store, 3 * 86400)
    seite.setze_zeitraum("day")
    warte_statistik(seite)
    assert seite.antwort.accessibleName() == "Heute hast du noch nicht diktiert."
    assert _sichtbar(seite) == {"antwort", "tage", "mehr"}


def test_unlesbarer_verlauf_ist_keine_null(seite, store, tmp_path):
    _diktat(store)
    _frisch(seite)
    heil, store.path = store.path, tmp_path / "gibt" / "es" / "nicht.db"
    _frisch(seite)
    assert _sichtbar(seite) == set() and seite.bandangaben() == {}
    assert "ließ sich nicht lesen" in seite._meldung.texte[0].text()
    store.path = heil
    seite._meldung.knopf.click()
    warte_statistik(seite)
    assert "antwort" in _sichtbar(seite)


def test_zeitraum_und_tipptempo_ueberleben(qapp, tmp_path, monkeypatch):
    fenster, _p, store, settings, _ = make_main_window(tmp_path, monkeypatch)
    _diktat(store, text="wort " * 200, audio_seconds=60.0)
    settings.interface.insights_range, settings.interface.tipptempo = "week", 55
    fenster.show_page("insights")
    seite = warte_statistik(fenster)
    assert seite.wahl.knoepfe["week"].isChecked() and seite.tempo.wert() == 55
    vorher = seite.gespart.vorgelesen()
    seite.tempo.setze(80)
    seite.tempo.verstellt.emit(80)
    assert seite.gespart.vorgelesen() != vorher
    seite.wahl.knoepfe["month"].click()
    neu = UserSettings.load().interface
    assert (neu.insights_range, neu.tipptempo) == ("month", 80)


def test_oeffnen_aendert_keine_einstellung(qapp, tmp_path, monkeypatch):
    from bedienprobe import flach

    fenster, _p, store, settings, _ = make_main_window(tmp_path, monkeypatch)
    statistikproben.fuelle(store, tage=6)
    vorher = flach(settings)
    fenster.show_page("insights")
    warte_statistik(fenster).mehr.oeffne()
    fenster.show_page("home")
    assert flach(settings) == vorher


def test_veraltete_antwort_verfaellt(seite, store, monkeypatch):
    _diktat(store)
    _diktat(store, 3 * 86400)
    frei, echt, gefragt = threading.Event(), auswertung.lies, []

    def langsam(st, zeitraum, kontext):
        gefragt.append(zeitraum)
        if len(gefragt) == 1:
            frei.wait(5)
        return echt(st, zeitraum, kontext)

    monkeypatch.setattr(seite_statistik.auswertung, "lies", langsam)
    seite.refresh()
    seite.setze_zeitraum("week")
    seite.setze_zeitraum("day")
    assert seite.bandangaben() == {}
    frei.set()
    warte_statistik(seite)
    assert gefragt == ["all", "day"]                    # die Zwischenfrage entfällt
    assert seite.stand.zeitraum == "day" and seite.stand.diktate == 1


def test_langsames_rechnen_sagt_es_und_haelt_niemanden_auf(seite, store, monkeypatch):
    _diktat(store)
    frei, echt = threading.Event(), auswertung.lies
    monkeypatch.setattr(seite_statistik.auswertung, "lies",
                        lambda *a: frei.wait(5) and echt(*a))
    a = time.perf_counter()
    seite.refresh()
    assert time.perf_counter() - a < 2               # der Verlauf bräuchte 5 s
    QTest.qWait(seite_statistik._LANGSAM + 60)
    assert seite._meldung.text() == "Wird gerechnet …"
    frei.set()
    warte_statistik(seite)
    assert "antwort" in _sichtbar(seite) and seite._meldung is None


def test_nachrechnen_laesst_stehen_was_dasteht(seite, store):
    for i in range(3):
        _diktat(store, i, reason=g.KI_FRIST)
    _frisch(seite).mehr.oeffne()
    seite.refresh()
    assert "antwort" in _sichtbar(seite)
    warte_statistik(seite)
    assert seite.mehr.offen()


def test_tageswerte_ohne_maus(seite, store):
    _diktat(store, 60)
    _frisch(seite)
    assert "1 Diktat · 0,1 s" in seite.tageswerte.text()
    assert "1 Diktat" in seite.diagramm.accessibleDescription()


# -- Im Fenster: Band, Kopfzeile, Sprünge ---------------------------------------------------------------------


@pytest.fixture
def fenster(qapp, tmp_path, monkeypatch):
    f, _p, store, _s, _ = make_main_window(tmp_path, monkeypatch)
    f.store = store
    f.settings.interface.insights_range = "month"
    statistikproben.fuelle(store)
    f.resize(1120, 780)
    f.show()
    f.activateWindow()
    assert QTest.qWaitForWindowActive(f)
    f.show_page("insights")
    warte_statistik(f)
    yield f
    f.hide()


def _hakzeilen(f) -> dict:
    from fleech.ui.weg.statistikteile import Zeile

    return {z.knoepfe[0].property("grund"): z for z in f.insights.hakte.findChildren(Zeile)}


def test_band_und_kopfzeile_nennen_den_zeitraum(fenster):
    a, stationen = fenster.insights.stand, fenster.band.stationen
    assert stationen["stimme"].angabe(kurz=True) == f"{a.stats.total_dictations} Diktate"
    assert stationen["text"].angabe(kurz=True).endswith("% glatt")
    assert "Erkennen 0," in stationen["woerter"].accessibleName()
    kopf = fenster.kopf
    assert not kopf.zeitraum.isHidden() and kopf._wann.isHidden() and kopf.aelter.isHidden()
    fenster.show_page("home")
    assert kopf.zeitraum.isHidden() and not kopf._wann.isHidden() and not kopf.aelter.isHidden()
    assert "Sekunden" in stationen["stimme"].accessibleName()


def test_suche_findet_was_auf_der_statistik_steht(fenster):
    from fleech.ui.weg.suchquelle import Verzeichnis

    v = Verzeichnis(fenster.settings, {}, [])
    for frage in ("Statistik", "Serie", "Tipptempo", "Wartezeit", "Vorschläge"):
        assert "insights" in [t.ziel for _r, t in v._finde(v._einstellungen, frage)], frage


def test_zeitraum_mit_der_tastatur(fenster):
    knoepfe = fenster.insights.wahl.knoepfe
    knoepfe["month"].setFocus()
    QTest.keyClick(knoepfe["month"], Qt.Key_Left)
    warte_statistik(fenster)
    assert knoepfe["week"].hasFocus() and fenster.insights.stand.zeitraum == "week"


def test_jeder_knopf_diktate_zeigen_fuehrt_zu_genau_diesen(fenster):
    anzahl = dict(fenster.insights.stand.werte.haken)
    for grund in anzahl:
        fenster.show_page("insights")
        warte_statistik(fenster)
        _hakzeilen(fenster)[grund].knoepfe[0].click()
        assert fenster._stack.currentWidget() is fenster.home
        leiste = fenster.home.leiste
        assert leiste.zeitraum.wert() == "month" and leiste.grund.wert() == grund
        assert g.kurzform(grund) in leiste.satz.vorgelesen()
        assert len(fenster.home._alle_gezeigten()) == anzahl[grund]
    leiste.zuruecksetzen()
    assert "Grund" not in leiste.satz.vorgelesen() and not leiste.aktiv()


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_jede_abhilfe_fuehrt_zum_richtigen_satz(qapp, tmp_path, monkeypatch, sprache):
    i18n.setze(sprache)
    f, _p, store, settings, _ = make_main_window(tmp_path, monkeypatch)
    f.show()
    f.activateWindow()
    settings.ki.anbieter = "openai"
    for grund, abhilfe in ABHILFE.items():
        assert abhilfe.einstellung in EINSTELLUNGEN
        settings.ki.anbieter = "ollama" if abhilfe.einstellung == "ausweichen" else "openai"
        f.insights._gibt_es(abhilfe.einstellung)
        f._zur_einstellung(abhilfe.einstellung, i18n.tr(abhilfe.wort))
        QApplication.processEvents()
        seite = f._stack.currentWidget()
        satz = seite.ziel(abhilfe.einstellung)
        assert f.insights._gibt_es(abhilfe.einstellung), abhilfe
        assert seite._ziel_teil is satz and satz.isAncestorOf(f.focusWidget()), abhilfe
        if abhilfe.wort:
            assert i18n.tr(abhilfe.wort).lower() in f.focusWidget().accessibleName().lower()
    f.hide()


def test_knopf_nur_wo_es_die_einstellung_gibt(fenster):
    zeilen = _hakzeilen(fenster)
    assert [k.text() for k in zeilen[g.KI_FRIST].knoepfe] == ["Diktate zeigen",
                                                              "Ausweichen einstellen"]
    assert len(zeilen[g.SINN_GEDREHT].knoepfe) == 1           # dafür gibt es keine
    fenster.settings.ki.anbieter = "openai"
    fenster.insights.refresh()
    warte_statistik(fenster)
    assert len(_hakzeilen(fenster)[g.KI_FRIST].knoepfe) == 1  # Ausweichen gibt es nur lokal


# -- Vorschläge ------------------------------------------------------------------------------------------------


def test_regel_nehmen_und_zuruecknehmen(fenster):
    v, woerter = fenster.insights.vorschlaege, fenster.settings.output
    knopf = next(k for z in v.reihen.zeilen for k in z.knoepfe
                 if k.text() == "„Claude Code“ ist richtig")
    anzahl = len(v.reihen.zeilen)
    knopf.click()
    assert "Cloud-Code => Claude Code" in woerter.dictionary
    assert len(v.reihen.zeilen) < anzahl and v.leiste.offen()
    assert v.leiste.isAncestorOf(fenster.focusWidget())
    QTest.keyClick(fenster.focusWidget(), Qt.Key_Z, Qt.ControlModifier)
    assert "Cloud-Code => Claude Code" not in woerter.dictionary
    assert len(v.reihen.zeilen) == anzahl and not v.leiste.offen()


def test_ablehnen_und_zuruecknehmen_der_reihe_nach(fenster):
    v, woerter = fenster.insights.vorschlaege, fenster.settings.output
    while v.reihen.zeilen:
        v.reihen.zeilen[0].knoepfe[-1].click()
    abgelehnt = list(woerter.dictionary_ignores)
    assert len(abgelehnt) >= 2 and UserSettings.load().output.dictionary_ignores == abgelehnt
    assert not fenster.insights.vorschlag.isHidden()          # sonst wäre Rückgängig weg
    for _ in abgelehnt:
        v.nimm_zurueck()
    assert woerter.dictionary_ignores == [] == UserSettings.load().output.dictionary_ignores
    fenster.show_page("home")
    assert not v._zurueck


def test_lange_begriffe_sprengen_nichts(fenster):
    from fleech.varianten import Variantenfrage

    v = fenster.insights.vorschlaege
    v.zeige([Variantenfrage("Donaudampf-" * 8, 9, "Donaudumpf-" * 8, 4)], [("x" * 90, "y" * 90, 3)])
    fenster.resize(720, 520)
    for _ in range(3):
        fenster.grab()
        QApplication.processEvents()
    for z in v.reihen.zeilen:
        assert z.width() <= fenster.insights.rollbereich.viewport().width()
        assert all(k.mapTo(z, k.rect().topRight()).x() <= z.width() for k in z.knoepfe)


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_aufgeklappt_haelt_jede_groesse(qapp, tmp_path, monkeypatch, sprache):
    from fleech.ui.weg.ausserdem import Ausserdem
    from test_fenstergroessen import GROESSEN, _ueberlaeufe, _ueberlappungen

    i18n.setze(sprache)
    f, _p, store, _s, _ = make_main_window(tmp_path, monkeypatch)
    statistikproben.fuelle(store)
    f.show_page("insights")
    seite = warte_statistik(f)
    for teil in seite.findChildren(Ausserdem):
        teil.oeffne()
    for b, h in GROESSEN:
        f.resize(b, h)
        for _ in range(4):
            f.grab()
            qapp.processEvents()
        assert (f.width(), f.height()) == (b, h)
        assert not _ueberlaeufe(f) + _ueberlappungen(f), f"{b}x{h}"
        for feld in (seite.antwort, seite.grundlage, seite.zeitgrundlage, seite.tageserklaerung,
                     seite.gesprochen, seite.tageswerte):
            assert feld.height() >= feld.heightForWidth(feld.width()), f"{b}x{h}: {feld.text()}"


@pytest.mark.parametrize("voll, kurz, erwartet", [
    ("ein-modell", "ein-modell", ("ohne KI", "kurzer Weg", "voller Weg")),
    ("grosses", "kleines", ("ohne KI", "schnelles Modell", "großes Modell")),
    (None, None, ("ohne KI", "kurzer Weg", "voller Weg")),       # Konfiguration unlesbar
])
def test_wege_versprechen_kein_zweites_modell(monkeypatch, voll, kurz, erwartet):
    """„schnelles Modell“ heißt es nur, wenn wirklich zwei verschiedene laufen."""
    import types

    def lade(*_a, **_k):
        if voll is None:
            raise RuntimeError("kein Zugriff")
        return types.SimpleNamespace(llm_cleanup=types.SimpleNamespace(model=voll),
                                     llm_cleanup_fast=types.SimpleNamespace(model=kurz))

    monkeypatch.setattr("fleech.config.load_config", lade)
    werte = types.SimpleNamespace(tier_shares={"trivial": .1, "simple": .2, "complex": .7},
                                  fallback_rate=0.04)
    a, b, c = erwartet
    assert saetze.verarbeitung(werte) == f"10 % {a}, 20 % {b}, 70 % {c} · 4 % als Rohtext"
