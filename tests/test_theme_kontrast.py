"""Kontrast der Design-Token nach WCAG 2.2 — gerechnet, nicht geschaetzt.

Bis 6.6.2 lagen die Rahmen der Eingabefelder (BORDER_HAIRLINE, ~1,3:1) und
gedaempfter Text auf Karten (MUTED, 4,2:1 auf CARD) unter den Mindestwerten. Wer
einen dieser Toene aendert, sieht hier sofort, ob er wieder darunter rutscht.
"""

from fleech.ui import theme


def _kanal(c: int) -> float:
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _leuchtdichte(hexfarbe: str) -> float:
    h = hexfarbe.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _kanal(r) + 0.7152 * _kanal(g) + 0.0722 * _kanal(b)


def kontrast(a: str, b: str) -> float:
    la, lb = sorted((_leuchtdichte(a), _leuchtdichte(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_rechnung_stimmt():
    assert round(kontrast("#FFFFFF", "#000000"), 1) == 21.0
    assert kontrast("#777777", "#777777") == 1.0


def test_rahmen_von_bedienelementen_mindestens_3_zu_1():
    """WCAG 1.4.11: Wer ein Feld nur am Rahmen erkennt, braucht 3:1."""
    for flaeche in (theme.BG, theme.CARD, theme.SIDEBAR):
        assert kontrast(theme.BORDER_CONTROL, flaeche) >= 3.0, flaeche


def test_fokusring_mindestens_3_zu_1():
    for flaeche in (theme.BG, theme.CARD, theme.SIDEBAR, theme.NAV_ACTIVE_BG):
        assert kontrast(theme.FOCUS_RING, flaeche) >= 3.0, flaeche


def test_gedaempfter_text_mindestens_4_5_zu_1():
    """WCAG 1.4.3: MUTED traegt Erklaerungen und Hinweise — Fliesstext, kein Deko."""
    for flaeche in (theme.BG, theme.SIDEBAR, theme.CARD, theme.ROW_HOVER):
        assert kontrast(theme.MUTED, flaeche) >= 4.5, flaeche


def test_haupttext_mindestens_4_5_zu_1():
    for flaeche in (theme.BG, theme.SIDEBAR, theme.CARD, theme.ROW_HOVER):
        assert kontrast(theme.TEXT, flaeche) >= 4.5, flaeche


def test_zustandsfarben_fuer_text_mindestens_4_5_zu_1():
    """Erfolg, Warnung und Fehler stehen als Text in 8,5–9 pt auf Karten. Bis 6.6.4
    hatte das Fehlerrot (#E5484D) dort nur 3,9:1, das Hinweisgrau (#808088) 3,9:1."""
    for farbe in (theme.ERFOLG, theme.WARNUNG, theme.FEHLER, theme.DANGER_TEXT):
        for flaeche in (theme.BG, theme.SIDEBAR, theme.CARD, theme.ROW_HOVER):
            assert kontrast(farbe, flaeche) >= 4.5, (farbe, flaeche)
