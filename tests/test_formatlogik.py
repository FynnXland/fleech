"""Formate und App-Zuordnung ohne Qt (`formatpflege`, `appzuordnung`).

Beide Oberflächen, die alten Seiten und die Station Format, ändern darüber dieselben Daten.
"""

import copy
import sys

from fleech import appzuordnung as zuordnung
from fleech import formatpflege as pflege
from fleech.formatpflege import Umbenannt
from fleech.profiles import (
    ProfilesSettings, profil_fuer_app, quickswitch_for_app, weise_app_zu,
)


def _items():
    return [{"name": "Standard", "default": True, "apps": []},
            {"name": "E-Mail", "mode": "email", "apps": ["mail.exe", "Code.exe :: Brief"],
             "eigenes_feld": 7},
            {"name": "Mein Code", "intervention": "minimal", "apps": ["Code.exe"]},
            {"name": "Leise", "apps": [], "quick": False}]


def test_beide_module_kommen_ohne_qt_aus():
    import subprocess

    probe = ("import sys, fleech.formatpflege, fleech.appzuordnung;"
             "sys.exit(any(m.startswith('PySide6') for m in sys.modules))")
    assert subprocess.run([sys.executable, "-c", probe]).returncode == 0


def test_loeschen_und_zuruecklegen_ist_verlustfrei():
    items = _items()
    vorher = copy.deepcopy(items)
    weg = pflege.loesche(items, 1)
    assert weg["eigenes_feld"] == 7 and len(items) == 3
    assert pflege.lege_zurueck(items, 1, weg) == 1 and items == vorher
    assert pflege.loesche(items, 0) is None and pflege.loesche(items, 9) is None
    assert items == vorher


def _umbenannt(profile, stelle, text):
    return pflege.benenne_um(profile, profile.items[stelle], text)


def test_umbenennen_schreibt_nie_die_uebersetzte_anzeige():
    import fleech.i18n as i18n

    profile = ProfilesSettings(items=[{"name": "Geschäftlich"}], active="Geschäftlich")
    vorher = i18n.aktuell()
    try:
        i18n.setze("en")
        anzeige = pflege.name_von(profile.items[0])
        assert anzeige != "Geschäftlich"
        assert _umbenannt(profile, 0, anzeige) is Umbenannt.NEIN
    finally:
        i18n.setze(vorher)
    assert _umbenannt(profile, 0, "   ") is Umbenannt.NEIN
    assert profile.items == [{"name": "Geschäftlich"}] and profile.active == "Geschäftlich"
    assert _umbenannt(profile, 0, " Büro ") is Umbenannt.MIT_WAHL
    assert profile.items[0]["name"] == profile.active == "Büro"


def test_umbenennen_zieht_den_schnellwechsel_je_app_mit():
    profile = ProfilesSettings(items=_items(), app_quick={
        "code.exe": ["Mein Code", "Gibt es nicht", "E-MAIL"], "mail.exe": ["Mein Code"],
        "kaputt.exe": "E-Mail"})
    vorher = quickswitch_for_app(profile.items, profile.app_quick, "Code.exe")
    assert _umbenannt(profile, 1, "Post") is Umbenannt.NAME
    # Reihenfolge, Verwaistes und Unlesbares bleiben.
    assert profile.app_quick == {"code.exe": ["Mein Code", "Gibt es nicht", "Post"],
                                 "mail.exe": ["Mein Code"], "kaputt.exe": "E-Mail"}
    assert quickswitch_for_app(profile.items, profile.app_quick, "Code.exe") == [
        "Post" if n == "E-Mail" else n for n in vorher]
    assert profile.active == ""


def test_umbenennen_nur_in_gross_und_klein():
    """Die Wahl von Hand wird buchstabengetreu gesucht: Auch „post“ → „Post“ muss mit."""
    profile = ProfilesSettings(items=_items(), active="E-Mail", app_quick={"x.exe": ["E-Mail"]})
    assert _umbenannt(profile, 1, "E-MAIL") is Umbenannt.MIT_WAHL
    assert profile.active == "E-MAIL" and profile.app_quick == {"x.exe": ["E-MAIL"]}


def test_ein_vergebener_name_wird_abgelehnt():
    profile = ProfilesSettings(items=_items(), active="E-Mail", app_quick={"x.exe": ["E-Mail"]})
    vorher = copy.deepcopy(profile)
    for name in ("Leise", " mein CODE ", "standard"):
        assert _umbenannt(profile, 1, name) is Umbenannt.VERGEBEN
    assert profile == vorher


def test_bei_gespeicherten_doppelten_bleiben_die_verweise_beim_anderen():
    profile = ProfilesSettings(items=[{"name": "Zwei"}, {"name": "Zwei"}, {"name": "zwei"}],
                               active="Zwei", app_quick={"x.exe": ["Zwei"]})
    assert _umbenannt(profile, 0, "Zwei") is Umbenannt.NEIN          # angesehen, nichts getippt
    assert _umbenannt(profile, 0, "Eins") is Umbenannt.NAME
    assert profile.active == "Zwei" and profile.app_quick == {"x.exe": ["Zwei"]}
    # „zwei“ findet nur noch der Schnellwechsel, die Wahl von Hand meint genau „Zwei“.
    assert _umbenannt(profile, 1, "Drei") is Umbenannt.MIT_WAHL
    assert profile.active == "Drei" and profile.app_quick == {"x.exe": ["Zwei"]}


def test_format_ohne_namen_reisst_keine_verweise_an_sich():
    profile = ProfilesSettings(items=[{"apps": []}], active="", app_quick={"x.exe": ["", "Alt"]})
    assert _umbenannt(profile, 0, "Neu") is Umbenannt.NAME
    assert profile.active == "" and profile.app_quick == {"x.exe": ["", "Alt"]}


def test_nutzung_zaehlt_diktate_ohne_angabe_als_standard():
    items, nutzung = _items(), {"": 3, "Standard": 2, "E-Mail": 1}
    assert [pflege.benutzt(p, nutzung) for p in items] == [5, 1, 0, 0]
    assert [p["name"] for p in pflege.unbenutzte(items, nutzung)] == ["Mein Code", "Leise"]


def test_eine_app_gehoert_nie_zu_zwei_formaten():
    items = _items()
    weise_app_zu(items, "MAIL.exe", "Mein Code")
    assert zuordnung.regeln_der_app(items, "mail.exe")[:2] == ("Mein Code", "Mein Code")
    assert zuordnung.setze_ausnahme(items, "code.exe", "brief", "Mein Code")
    ausnahmen = zuordnung.regeln_der_app(items, "Code.exe")[2]
    assert [(a.format, a.titel) for a in ausnahmen] == [("Mein Code", "brief")]
    assert profil_fuer_app(items, "Code.exe", "Ein Brief")[0]["name"] == "Mein Code"


def test_ausnahme_fuer_ein_verschwundenes_format_nimmt_nichts_weg():
    items = _items()
    vorher = copy.deepcopy(items)
    assert not zuordnung.setze_ausnahme(items, "Code.exe", "Brief", "Gibt es nicht")
    assert not zuordnung.setze_ausnahme(items, "Code.exe", "", "E-Mail")
    assert items == vorher


def test_ausnahme_entfernen_und_zuruecklegen():
    items = _items()
    vorher = copy.deepcopy(items)
    stelle = zuordnung.entferne(items, "E-Mail", "Code.exe :: Brief")
    assert stelle == 1 and zuordnung.regeln_der_app(items, "Code.exe")[2] == []
    assert zuordnung.lege_zurueck(items, "E-Mail", "Code.exe :: Brief", stelle)
    assert items == vorher
    assert not zuordnung.lege_zurueck(items, "Weg", "Code.exe :: Brief", 0)


def test_schnellwechsel_speichert_nur_echte_einschraenkungen():
    p = ProfilesSettings(items=_items())
    assert zuordnung.schnellwechsel(p, "code.exe") == [("E-Mail", True), ("Mein Code", True)]
    zuordnung.setze_schnellwechsel(p, "Code.exe", ["E-Mail"])
    assert p.app_quick == {"code.exe": ["E-Mail"]}
    assert zuordnung.schnellwechsel(p, "CODE.exe") == [("E-Mail", True), ("Mein Code", False)]
    for alles_oder_nichts in (["E-Mail", "Mein Code"], []):
        zuordnung.setze_schnellwechsel(p, "Code.exe", ["E-Mail"])
        zuordnung.setze_schnellwechsel(p, "Code.exe", alles_oder_nichts)
        assert p.app_quick == {}


def test_verschollene_apps_melden_tippfehler_und_lange_nicht_gesehenes():
    tag = 86400
    gesehen = {"mail.exe": 100 * tag - 45 * tag}
    assert zuordnung.verschollene(_items(), [], gesehen, 100 * tag) == {
        "mail.exe": 45, "code.exe": 0}
    assert zuordnung.verschollene(_items(), ["CODE.EXE"], {"mail.exe": 99 * tag}, 100 * tag) == {}


def test_waehlbare_apps_meistbenutzte_zuerst_und_jede_einmal():
    assert zuordnung.waehlbare(["b.exe", "A.exe"], ["a.exe", "c.exe", "d.exe"], ["C.exe"]) == [
        "b.exe", "A.exe", "d.exe"]
    assert len(zuordnung.waehlbare([f"{i}.exe" for i in range(50)], [], [])) == 20


def test_ablehnen_merkt_sich_jede_app_einmal():
    p = ProfilesSettings(items=_items())
    zuordnung.lehne_ab(p, "Spiel.exe")
    zuordnung.lehne_ab(p, "spiel.EXE")
    assert p.vorschlag_ignores == ["spiel.exe"]


def test_verschieben_laesst_standard_an_seiner_stelle():
    from fleech.formatpflege import geordnete, verschiebe

    a, std, b, c = {"name": "A"}, {"name": "Standard", "default": True}, {"name": "B"}, {"name": "C"}
    items = [a, std, b, c]
    assert verschiebe(items, c, 0)
    assert [p["name"] for p in geordnete(items)] == ["C", "A", "B"]
    assert items[1] is std
    stand = list(items)
    assert not verschiebe(items, c, 0) and items == stand


def test_name_frei_unterscheidet_nicht_gross_und_klein():
    from fleech.formatpflege import lege_an, name_frei

    items = [{"name": "Standard", "default": True}, {"name": "Brief"}]
    assert not name_frei(items, " brief ") and name_frei(items, "brief", ausser=items[1])
    lege_an(items)
    lege_an(items)
    assert len({p["name"] for p in items}) == 4


def test_einlesen_vergibt_keine_app_ein_zweites_mal():
    from fleech.profilexport import export_daten, importiere
    from fleech.usersettings import UserSettings

    quelle, ziel = UserSettings(), UserSettings()
    quelle.profiles.items[:] = [{"name": "Standard", "default": True, "apps": []},
                                {"name": "Neu", "apps": ["eins.exe", "Eins.exe :: Titel",
                                                         "Zwei.exe"]}]
    ziel.profiles.items[:] = [{"name": "Standard", "default": True, "apps": []},
                              {"name": "Da", "apps": ["Eins.exe"]}]
    bericht = importiere(ziel, export_daten(quelle))
    neu = next(p for p in ziel.profiles.items if p["name"] == "Neu")
    assert neu["apps"] == ["Eins.exe :: Titel", "Zwei.exe"] and bericht.vergeben == 1
    assert ziel.profiles.items[1]["apps"] == ["Eins.exe"] and "ausgelassen" in bericht.satz()


def test_unbenutzt_sagt_dass_es_nach_dem_namen_geht():
    items, nutzung = _items(), {"E-Mail": 1, "Mein Code": 2}
    assert pflege.unbenutzt_satz(items, nutzung) == (
        "Unter diesem Namen in den letzten 30 Tagen nicht benutzt: Leise.")
    assert pflege.unbenutzt_satz(items, {"E-Mail": 1}) == (
        "Unter diesen Namen in den letzten 30 Tagen nicht benutzt: Mein Code und Leise.")
    assert pflege.unbenutzt_satz(items[:3], nutzung) == ""
