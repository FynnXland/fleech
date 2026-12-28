"""Baustein „Satz“: Einstellungen als Sätze mit bedienbaren Wörtern.

Geprüft wird, was ihn tragen oder scheitern lässt: Umbruch in jeder Breite und beiden
Sprachen, Tab in Lesefolge, Bedienung allein mit der Tastatur, Namen für Bildschirmleser.
"""

import gc

import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAccessible, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QListWidget, QScrollArea, QSlider, QStackedWidget, QWidget,
)

from fleech.hotkey import HotkeySpec
from fleech.ui.weg.haken import HakenSatz
from fleech.ui.weg.satz import HOECHSTBREITE, Satz, fliesse, zerlege, zerteile
from fleech.ui.weg.wort import Auswahl, Regler, Taste
from satzproben import LANGES_MIKROFON, Station, setze_sprache

BREITEN = [200, 240, 280, 340, 420, 560, 640, 760, 900]


@pytest.fixture(params=["de", "en"])
def sprache(request):
    setze_sprache(request.param)
    return request.param          # `_deutsche_oberflaeche` stellt zurück


def _zeige(w, breite=560, hoehe=900):
    w.resize(breite, hoehe)
    w.show()
    w.activateWindow()
    QApplication.processEvents()
    return w


def _kaestchen(satz) -> list[tuple[str, QRectF]]:
    """Alles Sichtbare im Satz als (Beschreibung, Rechteck): gezeichneter Text und Widgets."""
    fm = QFontMetricsF(satz.font())
    teile = [(t, QRectF(p.x(), p.y() - fm.ascent(), fm.horizontalAdvance(t), fm.height()))
             for p, t in satz._malen]
    return teile + [(w.accessibleName() or w.text(), QRectF(w.geometry()))
                    for w in satz.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                    if not w.isHidden() and not w.isWindow()]


def _maengel(satz) -> list[str]:
    funde, teile = [], _kaestchen(satz)
    for name, r in teile:
        if r.left() < -0.5 or r.right() > satz.width() + 0.5:
            funde.append(f"{name!r} ragt waagerecht hinaus: {r} in {satz.width()}")
        if r.top() < -0.5 or r.bottom() > satz.height() + 0.5:
            funde.append(f"{name!r} ragt senkrecht hinaus: {r} in {satz.height()}")
    for i, (a, ra) in enumerate(teile):
        for b, rb in teile[i + 1:]:
            s = ra.intersected(rb)
            if s.width() > 1 and s.height() > 1:
                funde.append(f"{a!r} liegt auf {b!r}")
    return funde


# -- Reine Rechnung ------------------------------------------------------------------------


def test_zerlegen_haelt_satzzeichen_am_wort():
    assert zerlege("Zum Diktieren {taste} {modus}.") == [
        [("text", "Zum")], [("text", "Diktieren")], [("wort", "taste")],
        [("wort", "modus"), ("text", ".")]]
    assert zerlege("10\u00a0Minuten  lang") == [[("text", "10\u00a0Minuten")], [("text", "lang")]]


def test_fliessen_bricht_nur_zwischen_klumpen():
    zeilen = fliesse([[30], [30, 5], [30]], 70, 5)
    assert [[(i, j) for i, j, _x, _b in z] for z in zeilen] == [[(0, 0), (1, 0), (1, 1)], [(2, 0)]]
    assert zerteile("Donaudampfschiff", 5, len) == ["Donau", "dampf", "schif", "f"]


# -- Umbruch -------------------------------------------------------------------------------


@pytest.mark.parametrize("mikrofon", ["Tischmikrofon USB", LANGES_MIKROFON])
@pytest.mark.parametrize("auf", [False, True])
def test_nichts_laeuft_ueber(qapp, sprache, auf, mikrofon):
    rolle = QScrollArea()
    rolle.setWidgetResizable(True)
    rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    station = Station(mikrofon)
    rolle.setWidget(station)
    for m in station.mehr:
        m.oeffne(auf)
    rolle.show()
    probleme = []
    for breite in BREITEN + list(range(200, 901, 23)):
        rolle.resize(breite, 700)
        QApplication.processEvents()
        assert station.width() <= rolle.viewport().width()
        for satz in station.findChildren(Satz):
            if satz.isVisible():
                probleme += [f"{breite}: {m}" for m in _maengel(satz)]
                assert satz.height() >= satz.heightForWidth(satz.width())
    assert not probleme, "\n".join(probleme[:20])


def test_satz_wird_hoeher_statt_breiter(qapp):
    station = Station()
    satz = station.satz_pille
    assert satz.heightForWidth(200) > satz.heightForWidth(340) > satz.heightForWidth(900)
    assert satz.heightForWidth(HOECHSTBREITE) == satz.heightForWidth(2000)
    assert satz.minimumSizeHint().width() <= 120


def test_langer_wert_kuerzt_und_bleibt_erreichbar(qapp):
    s = _zeige(Station(LANGES_MIKROFON), 240)
    assert s.mikro.width() < s.mikro.sizeHint().width()
    assert s.mikro.toolTip() == LANGES_MIKROFON
    assert LANGES_MIKROFON in s.mikro.accessibleName()
    s.resize(900, 900)
    QApplication.processEvents()
    assert s.mikro.toolTip() == ""


def test_neuer_wert_ordnet_den_satz_neu(qapp):
    s = _zeige(Station(), 340)
    vorher = s.satz_pille.height()
    s.pille.setze("auto_hide")
    s.groesse.setze("klein")
    QApplication.processEvents()
    assert not _maengel(s.satz_pille)
    s.pille.setze("off")
    QApplication.processEvents()
    assert not _maengel(s.satz_pille)
    assert s.satz_pille.height() <= vorher


def test_wert_aendert_sich_auf_verdeckter_seite(qapp):
    """Qt meldet neue Größen nur sichtbaren Eltern. Der Satz muss trotzdem stimmen, wenn
    seine Seite wieder nach vorn kommt."""
    stapel, station = QStackedWidget(), Station()
    stapel.addWidget(station)
    stapel.addWidget(QWidget())
    _zeige(stapel, 340)
    stapel.setCurrentIndex(1)
    station.pille.setze("auto_hide")
    stapel.setCurrentIndex(0)
    QApplication.processEvents()
    assert not _maengel(station.satz_pille)
    assert station.satz_pille.height() >= station.satz_pille.heightForWidth(station.satz_pille.width())


def test_anderer_satzbau_blendet_woerter_aus(qapp):
    """„Andere Apps bleiben unverändert, auf 25 %“ wäre Unsinn."""
    s = _zeige(Station())
    s.satz_fokus.setze_text("Andere Apps bleiben {fokus}.")
    assert s.rest.isHidden() and not s.fokus.isHidden()
    assert s.satz_fokus.accessibleName() == "Andere Apps bleiben leiser."
    s.satz_fokus.setze_text("Andere Apps werden {fokus}, auf {rest}.")
    assert not s.rest.isHidden()
    s.satz_fokus.setze_text("Auf {rest} werden andere Apps {fokus}.")       # auch umgestellt
    assert s.rest.nextInFocusChain() is s.fokus
    with pytest.raises(KeyError):
        s.satz_fokus.setze_text("Falsch {geschrieben}.")


# -- Tastatur ------------------------------------------------------------------------------


def _tabfolge(fenster) -> list[QWidget]:
    """Einmal rundum mit echten Tab-Drücken, ab dem ersten Bedienelement."""
    folge = []
    if QApplication.focusWidget() is None:        # sonst liegt er beim Zeigen schon dort
        QTest.keyClick(fenster, Qt.Key_Tab)
    while QApplication.focusWidget() not in folge and len(folge) < 60:
        folge.append(QApplication.focusWidget())
        QTest.keyClick(folge[-1], Qt.Key_Tab)
    return folge


def test_tab_folgt_der_lesefolge(qapp, sprache):
    s = Station()
    for m in s.mehr:
        m.oeffne()
    _zeige(s, 340, 1400)
    folge = _tabfolge(s)
    orte = []
    for w in folge:
        p = w.mapTo(s, w.rect().center())
        orte.append((p.y(), w.mapTo(s, w.rect().topLeft()).x()))
    assert len(folge) >= 20
    for (y1, x1), (y2, x2) in zip(orte, orte[1:]):
        gleiche_zeile = abs(y1 - y2) <= 6
        assert (x2 > x1) if gleiche_zeile else (y2 > y1), (orte, [w.accessibleName() for w in folge])
    erste = [folge.index(s.taste), folge.index(s.modus)]
    assert erste == ([0, 1] if sprache == "de" else [1, 0])      # umgestellte Platzhalter


@pytest.mark.parametrize("oeffner", [Qt.Key_Space, Qt.Key_Return, Qt.Key_Down])
def test_auswahl_nur_mit_der_tastatur(qapp, oeffner):
    s = _zeige(Station())
    gemeldet = []
    s.modus.gewaehlt.connect(gemeldet.append)
    s.modus.setFocus(Qt.TabFocusReason)
    QTest.keyClick(s.modus, oeffner)
    liste = QApplication.activePopupWidget().findChild(QListWidget)
    assert liste.hasFocus() and liste.currentRow() == 0
    QTest.keyClick(liste, Qt.Key_Down)
    QTest.keyClick(liste, Qt.Key_Return)
    QApplication.processEvents()
    assert QApplication.activePopupWidget() is None
    assert s.modus.wert() == "toggle" and gemeldet == ["toggle"]
    assert s.satz_taste.accessibleName() == "Zum Diktieren F9 umschalten."
    assert s.focusWidget() is s.modus       # `offscreen` macht das Fenster nicht wieder aktiv


def test_auswahl_lostippen_und_esc(qapp):
    s = _zeige(Station())
    gemeldet = []
    s.ort.gewaehlt.connect(gemeldet.append)
    s.ort.setFocus()
    QTest.keyClick(s.ort, Qt.Key_Space)
    liste = QApplication.activePopupWidget().findChild(QListWidget)
    QTest.keyClicks(liste, "un")
    assert liste.currentItem().text() == "unten"
    QTest.keyClick(liste, Qt.Key_Escape)
    QApplication.processEvents()
    assert QApplication.activePopupWidget() is None
    assert s.ort.wert() == "rechts" and gemeldet == []


def test_auswahl_mit_der_maus_meldet_einmal(qapp):
    s = _zeige(Station())
    gemeldet = []
    s.ort.gewaehlt.connect(gemeldet.append)
    QTest.mouseClick(s.ort, Qt.LeftButton)
    liste = QApplication.activePopupWidget().findChild(QListWidget)
    ziel = liste.visualItemRect(liste.item(1)).center()
    QTest.mouseClick(liste.viewport(), Qt.LeftButton, Qt.NoModifier, ziel)
    QApplication.processEvents()
    assert gemeldet == ["links"]


def test_regler_mit_pfeilen(qapp):
    s = _zeige(Station(), 340)
    gemeldet = []
    s.rest.verstellt.connect(gemeldet.append)
    s.rest.setFocus()
    QTest.keyClick(s.rest, Qt.Key_Space)
    schieber = QApplication.activePopupWidget().findChild(QSlider)
    breit = s.rest.width()
    for _ in range(3):
        QTest.keyClick(schieber, Qt.Key_Left)
    QTest.keyClick(schieber, Qt.Key_Home)
    assert gemeldet == [24, 23, 22, 0]
    assert s.rest.width() >= breit          # kein Hin und Her beim Ziehen
    QTest.keyClick(schieber, Qt.Key_Escape)
    QApplication.sendPostedEvents()
    QApplication.processEvents()
    assert s.rest.satzwert() == "0 %" and s.rest.width() < breit
    assert not _maengel(s.satz_fokus)


def test_ausserdem_fuehrt_zum_ersten_neuen_wort(qapp):
    s = _zeige(Station())
    zeile = s.mehr[0].zeile
    zeile.setFocus()
    QTest.keyClick(zeile, Qt.Key_Return)
    assert s.mehr[0].offen() and QApplication.focusWidget() is s.pause
    assert zeile.accessibleName() == "Weniger zeigen"
    zeile.setFocus()
    QTest.keyClick(zeile, Qt.Key_Space)
    assert not s.mehr[0].offen() and s.pause.isVisible() is False
    assert zeile.accessibleName() == "Außerdem: Pause, Sprechpause"


# -- Taste und Haken -----------------------------------------------------------------------


def test_taste_warnt_unter_dem_satz(qapp):
    f9 = HotkeySpec.parse("f9")
    taste = Taste("Pausentaste", None, andere=lambda: {"Diktat": f9})
    satz = _zeige(Satz("Pause mit {t}.", {"t": taste}), 300, 40)
    ohne = satz.heightForWidth(300)
    assert taste.accessibleName() == "Pausentaste: nicht belegt" and taste.satzwert() == "Taste wählen"
    taste.setze(f9)
    assert satz.heightForWidth(300) > ohne
    assert "Bereits belegt" in taste.accessibleDescription()
    assert "Bereits" in " ".join(t for _, t in satz._warnungen)


def test_taste_nimmt_auf_und_pausiert_die_globalen(qapp, monkeypatch):
    from fleech.ui import hotkey_recorder as hr

    ablauf = []

    def exec_(dialog):
        ablauf.append("dialog")
        dialog.result_spec = HotkeySpec.parse("ctrl+f8")
        return hr.QDialog.Accepted

    monkeypatch.setattr(hr.HotkeyRecorderDialog, "exec", exec_)
    taste = Taste("Diktiertaste", HotkeySpec.parse("f9"),
                  wache=(lambda: ablauf.append("vorher"), lambda: ablauf.append("nachher")))
    taste.belegt.connect(lambda spec: ablauf.append(spec.serialize()))
    taste.click()
    assert ablauf == ["vorher", "dialog", "nachher", "ctrl+f8"]


def test_haken_schaltet_ueber_kasten_und_text(qapp):
    s = _zeige(Station())
    gemeldet = []
    s.toene.umgeschaltet.connect(gemeldet.append)
    QTest.keyClick(s.toene.kasten(), Qt.Key_Space)
    QTest.mouseClick(s.toene, Qt.LeftButton, Qt.NoModifier, s.toene._malen[0][0].toPoint())
    assert gemeldet == [False, True]
    s.toene.setze_an(False)
    assert gemeldet == [False, True] and not s.toene.an()


# -- Bildschirmleser -----------------------------------------------------------------------


def test_namen_fuer_bildschirmleser(qapp, sprache):
    s = Station()
    for m in s.mehr:
        m.oeffne()
    _zeige(s, 560, 1200)
    for w in _tabfolge(s):
        schnitt = QAccessible.queryAccessibleInterface(w)
        name = schnitt.text(QAccessible.Name)
        assert name and "{" not in name, type(w).__name__
        assert schnitt.role() in (QAccessible.Button, QAccessible.CheckBox, QAccessible.PushButton)
    modus = QAccessible.queryAccessibleInterface(s.modus)
    if sprache == "de":
        assert modus.text(QAccessible.Name) == "Bedienart: halten"
        assert modus.text(QAccessible.Description) == "Zum Diktieren F9 halten."
        assert s.toene.kasten().accessibleName() == "Töne spielen, 40 % laut, Klang warm."
    else:
        assert modus.text(QAccessible.Name) == "Mode: hold"
        assert modus.text(QAccessible.Description) == "To dictate, hold F9."


# -- Lebensdauer ---------------------------------------------------------------------------


def test_abbau_ohne_zyklen(qapp):
    """Ein Wort, das seinen Satz festhält, überlebte ihn — die Absturzklasse aus CLAUDE.md."""
    import weakref

    for _ in range(5):
        s = _zeige(Station(), 340)
        s.modus.click()
        QApplication.activePopupWidget().close()
        QApplication.processEvents()
        verweise = [weakref.ref(s.modus), weakref.ref(s.satz_taste)]
        s.close()
        gc.disable()
        try:
            del s
            assert all(v() is None for v in verweise)
        finally:
            gc.enable()
        gc.collect()
        QApplication.processEvents()


def test_ohne_woerter_und_leer(qapp):
    assert Satz("Dein Verlauf ist verschlüsselt.").accessibleName() == "Dein Verlauf ist verschlüsselt."
    assert Satz("").heightForWidth(300) > 0
    assert HakenSatz("Fleech mit Windows starten.", False).kasten().accessibleName()
    assert Auswahl("Mikrofon", [], None).satzwert() == "bitte wählen"
    assert Auswahl("Mikrofon", [("a", "A")], "Abgezogen").satzwert() == "Abgezogen"
    regler = Regler("Laut", 40, 0, 100)
    regler.setze(400)
    assert regler.wert() == 100
