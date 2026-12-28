"""Die Aufteilung des Hauptfensters — Struktur als Test, nicht als Absichtserklaerung.

`ui/main_window.py` war 2970 Zeilen lang: vier Seiten, vier Dialoge, funfzehn
Widgets und das Fenstergeruest in einer Datei. Aufgeteilt in `theme` (Farben),
`widgets` (Bausteine), `dialogs` und je Seite eigene Dateien in `weg/`.

Solche Aufteilungen halten nur, wenn etwas dagegen wacht. Ohne Test waechst die
naechste Seite wieder dort, wo gerade Platz ist — und niemand merkt es, weil
nichts kaputtgeht.
"""

import ast
import pathlib

import pytest

UI = pathlib.Path(__file__).resolve().parents[1] / "fleech" / "ui"


def _baum(pfad: pathlib.Path) -> ast.Module:
    return ast.parse(pfad.read_text(encoding="utf-8"))


def _zeilen(pfad: pathlib.Path) -> int:
    return len(pfad.read_text(encoding="utf-8").splitlines())


# -- Die Aufteilung besteht ------------------------------------------------------------


def test_die_teile_existieren():
    for name in ("theme.py", "widgets.py", "dialogs.py"):
        assert (UI / name).exists(), f"{name} fehlt"
    for name in ("station_text.py", "station_stimme.py", "station_woerter.py",
                 "station_format.py", "seite_statistik.py", "seite_allgemein.py"):
        assert (UI / "weg" / name).exists(), f"weg/{name} fehlt"
    for name in ("profil.py", "freihand.py", "modelle.py", "nachbereitung.py",
                 "updatepruefung.py", "lebenszyklus.py", "modellpruefung.py"):
        assert (UI / "desktopapp" / name).exists(), f"desktopapp/{name} fehlt"
    for name in ("konstanten.py", "bausteine.py", "geometrie.py", "einblendungen.py",
                 "zustand.py"):
        assert (UI / "overlaypille" / name).exists(), f"overlaypille/{name} fehlt"


# Obergrenzen der Dateien, aus denen wiederholt Monolithen geworden sind.
# Grosszuegig gewaehlt: Sie sollen nicht bei jeder Zeile anschlagen, sondern
# verhindern, dass wieder ein ganzes Thema hier einzieht. Wer eine Grenze reisst,
# soll NICHT die Zahl erhoehen, sondern das neue Thema dorthin legen, wo es
# hingehoert (weg/, desktopapp/).
OBERGRENZEN = {
    "main_window.py": (450, "Fenstergeruest — Seiten nach weg/, Bausteine nach widgets.py"),
    "einstellungsdienst.py": (150, "Speichern und anwenden, ohne Oberflaeche"),
    "widgets.py": (350, "Bausteine fuer mehrere Fenster — was nur eine Seite braucht, nach weg/"),
    "desktop.py": (1200, "Verdrahtung und Aufnahme-Lebenszyklus — Themen nach desktopapp/"),
    "overlay_qt.py": (450, "Fenster, Hintergrund, Qt-Ereignisse — Themen nach overlaypille/"),
}


@pytest.mark.parametrize("datei", sorted(OBERGRENZEN))
def test_die_grossen_dateien_bleiben_schlank(datei):
    grenze, wohin = OBERGRENZEN[datei]
    n = _zeilen(UI / datei)
    assert n < grenze, (
        f"{datei} hat {n} Zeilen (Grenze {grenze}). Gehoert der neue Code wirklich "
        f"hierher? {wohin}."
    )


# Der Ordner als Ganzes: Hier kommt mit jeder Seite etwas dazu.
GRENZE_WEG = 550


def test_die_seiten_bleiben_schlank():
    zu_lang = {d.name: _zeilen(d) for d in (UI / "weg").glob("*.py") if _zeilen(d) >= GRENZE_WEG}
    assert not zu_lang, f"ueber {GRENZE_WEG} Zeilen: {zu_lang} — gib dem neuen Thema eine eigene Datei"


def test_nur_das_fenstergeruest_liegt_im_hauptfenster():
    """Klassen, die keine Seite und kein Fenster sind, gehoeren woandershin."""
    klassen = [k.name for k in _baum(UI / "main_window.py").body
               if isinstance(k, ast.ClassDef)]
    assert klassen == ["MainWindow"], f"Unerwartete Klassen: {klassen}"


# -- Die Richtung der Abhaengigkeiten stimmt -------------------------------------------


def test_theme_haengt_an_nichts_aus_der_app():
    """Der Grund fuer den ganzen Umbau: Vorher zogen sechs Module ihre Farben aus
    `main_window` — `updatedialog` importierte das Hauptfenster, nur um CARD zu
    kennen. Damit lag halb die Oberflaeche an der Wurzel des Abhaengigkeitsbaums.

    `theme` darf deshalb NICHTS aus fleech importieren. Sonst faengt es wieder an.
    Einzige Ausnahme ist `themenwahl` (hell oder dunkel) — und fuer die gilt dasselbe."""
    for datei, erlaubt in (("theme.py", {"themenwahl"}), ("themenwahl.py", set())):
        for k in ast.walk(_baum(UI / datei)):
            if isinstance(k, ast.ImportFrom):
                assert not k.level or k.module in erlaubt, \
                    f"{datei} importiert relativ: {ast.dump(k)[:60]}"
                assert not (k.module or "").startswith("fleech")


@pytest.mark.parametrize("modul", [
    "onboarding.py", "profilepicker.py", "setuppage.py",
    "updatedialog.py", "einstellungsdienst.py",
])
def test_kein_dialog_haengt_mehr_am_hauptfenster(modul):
    quelle = (UI / modul).read_text(encoding="utf-8")
    assert "from .main_window import" not in quelle, (
        f"{modul} zieht wieder aus main_window — die Farben stehen in theme.py, "
        f"die Bausteine in widgets.py."
    )


def test_seiten_kennen_das_hauptfenster_nicht():
    """Eine Seite, die ihr Fenster kennt, ist keine Seite mehr — und der naechste
    Zyklus im Importgraph ist nur eine Zeile entfernt."""
    for datei in (UI / "weg").glob("*.py"):
        for k in ast.walk(_baum(datei)):
            if isinstance(k, ast.ImportFrom):
                assert "main_window" not in (k.module or "") \
                    and all(a.name != "main_window" for a in k.names), f"weg/{datei.name}"


@pytest.mark.parametrize("ordner,verboten,hinweis", [
    ("desktopapp", "desktop",
     "die Mixins definieren Methoden AUF DesktopApp, kennen die Klasse aber nicht"),
    ("overlaypille", "overlay_qt",
     "Masse und Farben liegen in overlaypille/konstanten.py, nicht im Fenster"),
    ("onboardingseiten", "onboarding",
     "die Seiten bekommen den Dialog uebergeben, sie importieren ihn nicht"),
])
def test_die_teile_kennen_ihr_ganzes_nicht(ordner, verboten, hinweis):
    """Dieselbe Regel wie bei den Seiten, eine Ebene tiefer: Ein Teil, das sein
    Ganzes importiert, schliesst den Zyklus — die uebergeordnete Datei importiert
    es ja gerade, um es zu benutzen. Geprueft werden Importe, nicht Erwaehnungen:
    Die Docstrings duerfen und sollen erklaeren, woher der Code kam."""
    for datei in (UI / ordner).glob("*.py"):
        for k in ast.walk(_baum(datei)):
            if not isinstance(k, ast.ImportFrom):
                continue
            assert (k.module or "").split(".")[0] != verboten, (
                f"{ordner}/{datei.name} importiert {verboten} — {hinweis}."
            )


def test_keine_importzyklen_in_der_oberflaeche():
    import collections

    graph = collections.defaultdict(set)
    dateien = list(UI.rglob("*.py"))
    namen = {f: f.relative_to(UI.parent.parent).with_suffix("").as_posix().replace("/", ".")
             for f in dateien}

    for f in dateien:
        quelle = namen[f]
        paket = ".".join(quelle.split(".")[:-1])
        for k in ast.walk(_baum(f)):
            if not isinstance(k, ast.ImportFrom) or not k.level:
                continue
            teile = paket.split(".")
            stamm = ".".join(teile[:len(teile) - (k.level - 1)]) if k.level > 1 else paket
            ziel = f"{stamm}.{k.module}" if k.module else stamm
            if ziel in namen.values() and ziel != quelle:
                graph[quelle].add(ziel)

    def zyklus(knoten, pfad):
        for n in graph.get(knoten, ()):
            if n in pfad:
                return pfad[pfad.index(n):] + [n]
            if (gefunden := zyklus(n, pfad + [n])):
                return gefunden
        return None

    for start in graph:
        assert not (z := zyklus(start, [start])), f"Importzyklus: {' -> '.join(z)}"


# -- Nichts bleibt liegen ----------------------------------------------------------------


def _importierte_module(pfad: pathlib.Path, module: set[str]) -> set[str]:
    """Was `pfad` importiert, auch innerhalb von Funktionen."""
    wurzel = UI.parent.parent
    paket = [] if wurzel not in pfad.parents else list(pfad.relative_to(wurzel).parent.parts)
    gefunden = set()
    for k in ast.walk(_baum(pfad)):
        if isinstance(k, ast.Import):
            gefunden |= {a.name for a in k.names}
        elif isinstance(k, ast.ImportFrom):
            stamm = paket[:len(paket) - k.level + 1] if k.level else []
            ziel = ".".join([*stamm, *((k.module or "").split(".") if k.module else [])])
            gefunden |= {ziel} | {f"{ziel}.{a.name}" for a in k.names}
    return gefunden & module


def test_kein_ungenutztes_modul_in_der_oberflaeche():
    """Beim Umbau auf die Stationen blieben die alten Seiten Schritt fuer Schritt stehen.
    Damit so etwas nicht wieder unbemerkt liegen bleibt: Jedes Modul unter `fleech/ui`
    muss vom Programmstart aus erreichbar sein. Tests und Hilfsskripte zaehlen nicht."""
    wurzel = UI.parent.parent
    dateien = {}
    for d in (wurzel / "fleech").rglob("*.py"):
        teile = d.relative_to(wurzel).with_suffix("").parts
        dateien[".".join(teile[:-1] if teile[-1] == "__init__" else teile)] = d
    offen = [d for n, d in dateien.items() if not n.startswith("fleech.ui")]
    offen += [*wurzel.glob("*.py"), *(wurzel / "packaging").glob("*.py")]
    erreicht, module = set(), set(dateien)
    while offen:
        for name in _importierte_module(offen.pop(), module) - erreicht:
            erreicht.add(name)
            offen.append(dateien[name])
            for k in range(1, name.count(".") + 1):          # die Pakete darueber laufen mit
                erreicht.add(name.rsplit(".", k)[0])
    ungenutzt = sorted(n for n in module - erreicht if n.startswith("fleech.ui"))
    assert not ungenutzt, f"benutzt niemand mehr: {ungenutzt}"


def test_kein_widget_fragt_nach_seinem_bildschirm():
    """`widget.screen()` haengt das Bildschirm-Objekt in PySide an dieses Widget. Fragen zwei
    und eines stirbt, ist der Heap beschaedigt, und Fleech stuerzt spaeter irgendwo ab
    (moeglich etwa beim Zuklappen eines Formats). Stattdessen `QGuiApplication.screenAt(punkt)`.
    Die Pille darf: Sie ist die Einzige, die fragt, und lebt so lange wie die App."""
    for datei in UI.rglob("*.py"):
        if datei.name == "geometrie.py":
            continue
        for k in ast.walk(_baum(datei)):
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute) and not k.args:
                assert k.func.attr != "screen" or datei.name == "x11tools.py", \
                    f"{datei.relative_to(UI).as_posix()}:{k.lineno}"


def test_niemand_greift_mit_item_at_in_ein_layout():
    """Zweiter Weg zum selben Absturz wie im naechsten Test: `itemAt` legt ein Python-Objekt um
    ein Element, das Qt gehoert. Stattdessen `weg.tabfolge.teile_von`. Gilt auch fuer Tests, sie
    teilen sich einen Prozess."""
    funde = [f"{d.name}:{k.lineno}"
             for d in [*UI.rglob("*.py"), *pathlib.Path(__file__).parent.glob("*.py")]
             for k in ast.walk(_baum(d))
             if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
             and k.func.attr in ("itemAt", "itemAtPosition")]
    assert not funde, funde


def test_layouts_erst_einhaengen_dann_fuellen():
    """`reihe.addWidget(…)` und danach `lay.addLayout(reihe)`: PySide legt dabei je Element ein
    zweites Python-Objekt an, das dem aeusseren Layout gehoert. Raeumt Python das Fenster ab,
    gibt es die Elemente manchmal doppelt frei, und Fleech stuerzt ab. Andersherum nicht."""
    fuellen = {"addWidget", "addLayout", "addItem", "addStretch", "addSpacing", "insertWidget"}
    funde = []
    for datei in UI.rglob("*.py"):
        for fn in ast.walk(_baum(datei)):
            if not isinstance(fn, ast.FunctionDef):
                continue
            rufe = [k for k in ast.walk(fn)
                    if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)]
            for k in rufe:
                if k.func.attr not in ("addLayout", "insertLayout"):
                    continue
                for teil in k.args:
                    name = ast.unparse(teil)
                    if isinstance(teil, ast.Call) or any(
                            r.func.attr in fuellen and ast.unparse(r.func.value) == name
                            and r.lineno < k.lineno for r in rufe):
                        funde.append(f"{datei.relative_to(UI).as_posix()}:{k.lineno} {name}")
    assert not funde, "erst einhaengen: " + ", ".join(funde)


# -- Keine neuen Monsterfunktionen -----------------------------------------------------

# Was heute schon laenger ist als die Grenze. Die Liste ist bewusst kurz und
# bewusst sichtbar: Sie ist die Arbeitsliste, nicht der Freibrief. Wer hier etwas
# ergaenzt, sollte einen Grund haben — wer etwas streicht, hat aufgeraeumt.
#
# Seit 5.5.1 LEER. Der letzte Eintrag war `ProfilesPage.__init__` mit 276 Zeilen;
# er ist in Bau-Methoden je Bildschirm-Abschnitt zerlegt. Eine leere Liste ist der
# Normalzustand — wer hier wieder etwas eintraegt, verschiebt Arbeit, statt sie zu tun.
LANGE_ALTLASTEN = set()
GRENZE = 200


def test_keine_funktion_waechst_ins_unermessliche():
    """`_build_pages` hatte 674 Zeilen — mehr als die halbe Klasse in einer
    Funktion.

    Die Grenze steht bei 200 und nicht hoeher, weil eine Grenze, die nichts
    faengt, auch nichts schuetzt."""
    import ast as _ast

    zu_lang = []
    for datei in (UI.parent).rglob("*.py"):
        rel = datei.relative_to(UI.parent.parent).as_posix()
        for k in _ast.walk(_baum(datei)):
            if not isinstance(k, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                continue
            n = k.end_lineno - k.lineno + 1
            if n > GRENZE and (rel, k.name) not in LANGE_ALTLASTEN:
                zu_lang.append(f"{rel}:{k.lineno} {k.name} ({n} Zeilen)")

    assert not zu_lang, "Zu lange Funktionen:\n  " + "\n  ".join(zu_lang)


def test_umbruch_antwortet_auch_noch_beim_abraeumen(qapp):
    """Python leert das Objekt, bevor Qt fertig ist; Qt fragt dann noch einmal."""
    from fleech.ui.umbruch import Umbruch

    reihe = Umbruch()
    reihe.__dict__.clear()
    assert reihe.count() == 0 and reihe.takeAt(0) is None
