from fleech.wortvergleich import vergleiche


def test_fuellwort_ist_gestrichen_schreibung_zaehlt_nicht():
    v = vergleiche("ja äh wir treffen uns", "Ja, wir treffen uns.")
    assert [w for w, weg in v.gehoert if weg] == ["äh"]
    assert v.geaendert == 0


def test_ersetztes_wort_ist_geaendert_nicht_gestrichen():
    v = vergleiche("ich nutze cloud code", "Ich nutze Claude Code.")
    assert (v.gestrichen, [w for w, neu in v.eingefuegt if neu]) == (0, ["Claude"])


def test_selbstkorrektur_streicht_die_erste_fassung():
    v = vergleiche("bis heute abend nein bis morgen", "Bis morgen.")
    assert [w for w, weg in v.gehoert if not weg] == ["bis", "morgen"]


def test_langes_diktat_voller_wiederholungen_bleibt_schnell():
    import time

    los = time.perf_counter()
    v = vergleiche("hallo äh du da " * 300, "Hallo du da " * 300)
    assert time.perf_counter() - los < 0.5
    assert len(v.gehoert) == 1200 and len(v.eingefuegt) == 900


def test_leer_und_ohne_rohtext():
    assert vergleiche("", "") == ([], [])
    assert vergleiche(None, "Hallo du").gestrichen == 0
