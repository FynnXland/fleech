"""`theme.py` ist die einzige Quelle für Schriftgrößen, Radien und Farben (6.6.5).

Bis 6.6.4 standen 14 Schriftgrößen, 9 Radien und gut 30 Hex-Werte verstreut in
der Oberfläche — dieselbe Bedeutung in leicht anderem Ton, je nachdem, wer die
Datei zuletzt angefasst hatte. Dieser Test sorgt dafür, dass das nicht zurückkommt:
Außerhalb von `theme.py` steht keine dieser Größen als Zahl, sondern ein Token.

Was absichtlich NICHT geprüft wird: Abstände (Margins, Spacing) und die
halbtransparenten Weiß-Überlagerungen (`rgba(255,255,255,…)`) — beides ist Geometrie
bzw. Hover-Tönung, keine Design-Entscheidung, die über Seiten hinweg gleich sein muss.
"""

import io
import re
import tokenize
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "fleech" / "ui"

VERBOTEN = {
    "Schriftgröße": re.compile(r"font-size:\s*\d"),
    "Schrift-Kurzform": re.compile(r"font:\s*(\d{3}\s+)?\d+(\.\d+)?pt"),
    "Punktgröße": re.compile(r"setPointSizeF?\(\s*\d|setPixelSize\(\s*\d|QFont\([^)]*,\s*\d"),
    "Größe als Text": re.compile(r"^['\"]\d+(\.\d+)?(pt|px)['\"]$"),
    "Radius": re.compile(r"(border(-[a-z]+)*-radius):\s*\d"),
    "Hex-Farbe": re.compile(r"#[0-9A-Fa-f]{6}(?![0-9A-Fa-f])|#[0-9A-Fa-f]{3}(?![0-9A-Fa-f])"),
}


def _code_ohne_kommentare(pfad: Path) -> list[tuple[int, str]]:
    """(Zeile, Text) jeder Quellzeile, Kommentare ausgeblendet — Kommentare dürfen alte
    Werte nennen, wenn sie erklären, woher etwas kommt. Zeilen statt Token, weil ein
    Aufruf wie `setPointSizeF(7.5)` aus mehreren Token besteht. Dazu jedes String-Token
    einzeln, damit auch eine Größe als bloßer Text („9pt") auffällt."""
    quelle = pfad.read_text(encoding="utf-8")
    zeilen = quelle.splitlines()
    strings = []
    for t in tokenize.generate_tokens(io.StringIO(quelle).readline):
        if t.type == tokenize.COMMENT:
            (z, s), (_, e) = t.start, t.end
            zeilen[z - 1] = zeilen[z - 1][:s] + " " * (e - s) + zeilen[z - 1][e:]
        elif t.type == tokenize.STRING:
            strings.append((t.start[0], t.string))
    return list(enumerate(zeilen, start=1)) + strings


def test_keine_nackten_werte_ausserhalb_von_theme():
    funde = []
    for pfad in sorted(UI.rglob("*.py")):
        if pfad.name == "theme.py":
            continue
        for zeile, text in _code_ohne_kommentare(pfad):
            for art, muster in VERBOTEN.items():
                if muster.search(text):
                    funde.append(f"{pfad.relative_to(UI)}:{zeile} {art}: {text.strip()[:70]}")
    assert not funde, ("Wert aus theme.py nehmen (FS_*, RADIUS_*, rund(), Farb-Token):\n"
                       + "\n".join(sorted(set(funde))))


def test_schriftskala_hat_sechs_stufen_nach_rolle():
    from fleech.ui import theme

    stufen = theme.SCHRIFTSTUFEN
    assert len(stufen) == len(set(stufen)) <= 6
    assert list(stufen) == sorted(stufen)
    assert theme.FS_TEXT in stufen        # die Grundschrift ist eine Stufe der Skala
    assert theme.PAGE_TITLE_PT == theme.FS_TITEL


def test_drei_radien_und_runde_formen():
    from fleech.ui import theme

    assert theme.RADIUS_KLEIN < theme.RADIUS_MITTEL < theme.RADIUS_GROSS
    assert theme.rund(24) == 12 and theme.rund(13) == 6


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_bezeichnungsspalte_ist_auf_allen_seiten_gleich_breit(qapp, tmp_path, monkeypatch,
                                                              sprache):
    """Audit-Befund 5: Beim Durchklicken der Einstellungen sprang die Feldspalte.
    Jede Bezeichnung (oben und unter „Mehr Optionen") steht jetzt auf FORM_LABEL_W —
    und muss auch in der längeren Sprache hineinpassen, sonst verbreitert sie ihre
    Seite wieder."""
    import fleech.i18n as i18n
    import fleech.usersettings as us
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QFormLayout

    from fleech.ui.theme import FORM_LABEL_W

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    vorher = i18n.aktuell()
    i18n.setze(sprache)
    try:
        from fleech.ui.settings_window import SettingsPanel

        panel = SettingsPanel(us.UserSettings(), lambda s: None, lambda: ["Mikrofon A"])
        zu_breit, abweichend = [], []
        for i in range(panel._pages.count()):
            for form in panel._pages.widget(i).findChildren(QFormLayout):
                for zeile in range(form.rowCount()):
                    item = form.itemAt(zeile, QFormLayout.LabelRole)
                    w = item.widget() if item is not None else None
                    if w is None:
                        continue
                    if w.minimumWidth() < FORM_LABEL_W:
                        abweichend.append((i, w.minimumWidth()))
                    w.setMinimumWidth(0)
                    if w.sizeHint().width() > FORM_LABEL_W:
                        zu_breit.append((i, w.sizeHint().width()))
        assert not abweichend, f"Seite ohne angleichen(): {abweichend}"
        # Textbreiten nur auf einer echten Plattform: `offscreen` hat keine
        # Font-Engine und misst fast doppelt so breit (CLAUDE.md, Qt-Fallen).
        # Zu breit hiesse: Diese Seite verbreitert ihre Spalte wieder.
        if QGuiApplication.platformName() != "offscreen":
            assert not zu_breit, f"Bezeichnung breiter als FORM_LABEL_W: {zu_breit}"
    finally:
        i18n.setze(vorher)


def test_knoepfe_in_formularen_werden_nicht_gestreckt(qapp, tmp_path, monkeypatch):
    import fleech.usersettings as us
    from PySide6.QtWidgets import QFormLayout, QPushButton, QSizePolicy

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    from fleech.ui.settings_window import SettingsPanel

    panel = SettingsPanel(us.UserSettings(), lambda s: None, lambda: ["Mikrofon A"])
    gestreckt = []
    for form in panel.findChildren(QFormLayout):
        for zeile in range(form.rowCount()):
            item = form.itemAt(zeile, QFormLayout.FieldRole)
            w = item.widget() if item is not None else None
            if isinstance(w, QPushButton) and \
                    w.sizePolicy().horizontalPolicy() != QSizePolicy.Fixed:
                gestreckt.append(w.text())
    assert not gestreckt, gestreckt


def test_einstellungsseiten_tragen_ihren_titel(qapp, tmp_path, monkeypatch):
    import fleech.usersettings as us
    from PySide6.QtWidgets import QLabel

    from fleech.i18n import tr

    monkeypatch.setattr(us, "SETTINGS_PATH", tmp_path / "settings.json")
    from fleech.ui.settings_window import SettingsPanel

    panel = SettingsPanel(us.UserSettings(), lambda s: None, lambda: ["Mikrofon A"])
    for i, name in enumerate(panel.PAGES):
        texte = [lab.text() for lab in panel._pages.widget(i).findChildren(QLabel)]
        assert tr(name) in texte, name
