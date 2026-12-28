"""Ein aufgeklapptes Format: alles, was daran einzustellen ist, als Sätze.

Arbeitet unmittelbar auf dem gespeicherten Eintrag, aber nur, wenn jemand etwas bedient.
Was der Eintrag sonst noch enthält, bleibt stehen. Welche Wörter gerade offen sind, bleibt
bei `refresh` unberührt; nur die Reihe der Apps und die Ausnahmen werden neu gebaut, und
auch die nur, wenn sie sich geändert haben.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from ... import appzuordnung as zuordnung
from ... import formatpflege as pflege
from ...formatpflege import Umbenannt
from ...i18n import tr
from ...profiles import (
    anzeigename, profile_color, profile_command_mode, profile_in_quickswitch, profile_mode,
    profile_sprache, profile_zielsprache, profile_zielsprachen, weise_app_zu,
)
from ...prompts import user_prompt_path
from ..theme import style_button
from ..widgets import RueckgaengigLeiste
from .ausserdem import Ausserdem
from .diktatbild import app_name
from .eingabe import Eingabe
from .farbreihe import Farbreihe
from .formatquelle import klammern, kurz
from .haken import HakenSatz
from .marke import Marke
from .satz import Satz
from .satzseite import Warnzeile, notiz
from .titelausnahme import Titelausnahme
from .wort import Auswahl


EINZUG = 22              # bündig mit dem Namen in der Zeile darüber


class Appwahl(Auswahl):
    """„App hinzufügen“: heißt immer gleich, gewählt wird nur für den Moment."""

    def satzwert(self) -> str:
        return tr("App hinzufügen")

    def vorgelesener_wert(self) -> str:
        return ""


class Formatinnen(QWidget):
    geaendert = Signal()                 # der Eintrag, oder wem eine App gehört
    loeschen = Signal()
    verschoben = Signal(int)
    anweisung = Signal(str)              # Name der Prompt-Datei
    wahl_umbenannt = Signal()            # das von Hand gewählte Format heißt anders

    def __init__(self, quelle, profil: dict, parent=None):
        super().__init__(parent)
        self._quelle, self.profil = quelle, profil
        self._standard = bool(profil.get("default"))
        self._stand: list | None = None              # Zuordnungen vor dem letzten Entfernen
        self._gezeigt = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(EINZUG, 0, 0, 10)
        lay.setSpacing(2)
        for teil in self._saetze():
            lay.addWidget(teil)
        self.refresh()

    # -- Aufbau -----------------------------------------------------------------------------

    def _wahl(self, feld: str, name: str, optionen: list) -> Auswahl:
        wort = Auswahl(name, optionen, None)
        wort.setProperty("feld", feld)
        wort.gewaehlt.connect(self._gewaehlt)
        return wort

    def _haken(self, feld: str, text: str) -> HakenSatz:
        satz = HakenSatz(text, False)
        satz.setProperty("feld", feld)
        satz.umgeschaltet.connect(self._gewaehlt)
        return satz

    def _saetze(self) -> list[QWidget]:
        self.form = self._wahl("mode", tr("Was daraus wird"), [
            ("", tr("normaler Text")), ("summary", tr("eine gegliederte Liste")),
            ("email", tr("eine E-Mail")), ("prompt", tr("ein Auftrag an eine KI"))])
        self.ansehen = style_button(QPushButton())
        self.ansehen.clicked.connect(self._zeige_anweisung)
        # Apps und Ausnahmen: eine wechselnde Zahl von Bedienelementen.
        self.zuordnung = QWidget()
        self._zuordnung = QVBoxLayout(self.zuordnung)
        self._zuordnung.setContentsMargins(0, 0, 0, 0)
        self._zuordnung.setSpacing(2)
        self.fraglich = Warnzeile()
        self.zurueck = RueckgaengigLeiste(self.nimm_zurueck)
        self.sprache = self._wahl("sprache", tr("Diktiersprache"), [
            ("", tr("wie sonst")), ("de", tr("Deutsch")), ("en", tr("Englisch")),
            ("auto", tr("mehrere Sprachen"), tr("Kostet Genauigkeit bei kurzen Diktaten."))])
        self.eingriff = self._wahl("intervention", tr("Eingriffsgrad"), [
            ("", tr("wie sonst"), tr("So, wie es unten bei „KI“ steht.")), *eingriffe()])
        self.ziel = self._wahl("zielsprache", tr("Übersetzen in"), [
            ("", tr("nichts")), *((c, tr("ins {sprache}e", sprache=n))
                                 for c, n in profile_zielsprachen() if c)])
        self.wechsel = self._haken("quick", tr("Steht im Schnellwechsel, an der Taste und an der Pille."))
        if self._standard:
            self.wechsel.setHidden(True)
        self.dabei = Satz("{sprache} {eingriff} {ziel}", {
            "sprache": self.sprache, "eingriff": self.eingriff, "ziel": self.ziel})
        return [Satz(tr("Daraus wird {form}. {anweisung}"),
                     {"form": self.form, "anweisung": self.ansehen}),
                self.zuordnung, self.fraglich, self.zurueck,
                self.dabei, self.wechsel, self._ausserdem()]

    def _ausserdem(self) -> Ausserdem:
        self.name = Eingabe(tr("Name des Formats"), "", tr("Format"))
        self.name.eingegeben.connect(self._umbenannt)
        self.vergeben = Warnzeile()
        self.farbe = Farbreihe()
        self.farbe.gewaehlt.connect(self._farbe_gewaehlt)
        self.ausnahme = Titelausnahme(self._quelle, self.profil)
        self.ausnahme.fertig.connect(self._ausnahme_gemerkt)
        self.absenden = self._haken("auto_send", tr(
            "Nach dem Einfügen gleich Enter drücken, etwa um eine Nachricht abzuschicken."))
        self.mail = notiz(tr("In E-Mails drückt Fleech nie von selbst Enter, auch nicht mit "
                             "Haken."))
        self.befehle = self._wahl("command", tr("Rufwort (gesprochen)"), [
            ("", tr("wie sonst"), tr("So, wie es unter „Wörter“ steht.")),
            ("on", tr("immer")), ("off", tr("nie"), tr("Das Rufwort ist dann ein Wort wie jedes "
                                                       "andere."))])
        self.farbsatz = Satz(tr("Seine Farbe, auch als Ring an der Pille: {farbe}"),
                             {"farbe": self.farbe})
        teile = [Satz(tr("Das Format heißt {name}."), {"name": self.name}), self.vergeben,
                 self.farbsatz, self.ausnahme, self.absenden, self.mail,
                 Satz(tr("Auf das Rufwort für Befehle hört Fleech hier {befehle}."),
                      {"befehle": self.befehle})]
        self._inhalt = tr("Name, Farbe, Ausnahme nach Fenstertitel, Enter, Rufwort")
        if not self._standard:
            self.platz = Auswahl(tr("Platz in der Liste"), [], None)
            self.platz.gewaehlt.connect(self._platz_gewaehlt)
            self.weg = style_button(QPushButton(tr("Format löschen")), "danger")
            self.weg.clicked.connect(self.loeschen)
            teile.insert(3, Satz(tr("In der Liste und im Schnellwechsel steht es {platz}."),
                                 {"platz": self.platz}))
            teile.append(Satz("{weg}", {"weg": self.weg}))
            self._inhalt = tr("Name, Farbe, Platz, Ausnahme nach Fenstertitel, Enter, Rufwort, löschen")
        self.mehr = Ausserdem(self._inhalt, teile)
        return self.mehr

    # -- Zeigen --------------------------------------------------------------------------------

    def refresh(self) -> None:
        p = self.profil
        form = profile_mode(p)
        self.form.setze(form)
        datei = pflege.PROMPT_DATEIEN.get(form)
        self.ansehen.setHidden(datei is None)
        self.ansehen.setText(tr("Eigene Anweisung ansehen")
                             if datei and user_prompt_path(datei).is_file()
                             else tr("Anweisung ansehen"))
        self.sprache.setze(profile_sprache(p))
        grad = str(p.get("intervention") or "")
        self.eingriff.setze(grad)
        self.ziel.setze(profile_zielsprache(p))
        # Eine E-Mail, eine Liste oder einen Auftrag schreibt die KI immer neu; der
        # Eingriffsgrad gilt nur für normalen Text. Sein Wert bleibt gespeichert.
        self.dabei.setze_text(
            tr("Du sprichst dabei {sprache}, übersetzt wird {ziel}.") if form else
            tr("Du sprichst dabei {sprache}, die KI greift {eingriff} ein und übersetzt {ziel}."))
        self.wechsel.setze_an(profile_in_quickswitch(p))
        self.name.setze(pflege.name_von(p))
        self.farbe.setze(profile_color(p))
        self.absenden.setze_an(bool(p.get("auto_send", False)))
        self.mail.setHidden(form != "email")
        self.befehle.setze(profile_command_mode(p))
        # Solange Formate aus sind, zählen Apps und Fenstertitel nicht, und die Pille hat
        # keinen Ring.
        aus = self._quelle.aus
        for teil in (self.zuordnung, self.farbsatz, self.ausnahme):
            teil.setHidden(aus)
        self.mehr.zeile.setze_inhalt(tr("Name, Enter, Rufwort") if aus else self._inhalt)
        self.fraglich.setze("" if aus else self._quelle.fraglich(p))
        self._zeige_zuordnung()
        if not self._standard:
            self._zeige_platz()

    def _zeige_platz(self) -> None:
        reihe = pflege.geordnete(self._quelle.items)
        hier = next((i for i, p in enumerate(reihe) if p is self.profil), 0)
        andere = [p for p in reihe if p is not self.profil]
        self.platz.setze_optionen([(0, tr("ganz oben"))] + [
            (i + 1, tr("nach {name}", name=pflege.name_von(p))) for i, p in enumerate(andere)])
        self.platz.setze(hier)

    def _zeige_zuordnung(self) -> None:
        apps, ausnahmen = pflege.feste_apps(self.profil)[0], self._quelle.ausnahmen(self.profil)
        stand = (list(apps), [(app, *r) for app, r in ausnahmen])
        if stand == self._gezeigt:
            return
        self._gezeigt = stand
        while self._zuordnung.count():
            alt = self._zuordnung.takeAt(0).widget()
            alt.setHidden(True)
            alt.deleteLater()                        # nicht sofort: Eine Marke meldet sich gerade
        self._marken_satz(apps)
        for app, r in ausnahmen:
            marke = Marke(tr("„{titel}“", titel=kurz(r.titel)), "")
            marke.setProperty("regel", (r.format, r.eintrag))
            marke.weg.connect(self._ausnahme_weg)
            self._zuordnung.addWidget(Satz(
                tr("Steht in {app} der Text {titel} im Fenstertitel, gilt {format}.",
                   app=klammern(app_name(app)), titel="{titel}",
                   format=klammern(anzeigename(r.format))), {"titel": marke}))

    def _marken_satz(self, apps: list) -> None:
        self.marken = [Marke(app_name(a), a) for a in apps]
        for marke in self.marken:
            marke.weg.connect(self._app_weg)
        woerter = {f"a{i}": m for i, m in enumerate(self.marken)}
        platz = " ".join(f"{{{n}}}" for n in woerter)
        if self._standard:
            self._zuordnung.addWidget(Satz(tr("Gilt in jeder App, die kein eigenes Format hat.")))
            if not apps:
                return
            text = tr("Ausdrücklich zugeordnet: {apps}", apps=platz)
        else:
            self.dazu = Appwahl(tr("App hinzufügen"), [], None)
            self.dazu.oeffnet.connect(self._lies_apps)
            self.dazu.gewaehlt.connect(self._app_dazu)
            woerter["dazu"] = self.dazu
            text = (tr("Gilt von selbst in {apps} {dazu}", apps=platz, dazu="{dazu}") if apps else
                    tr("Gilt nur, wenn du es wählst. {dazu}"))
        self._zuordnung.addWidget(Satz(text, woerter))

    # -- Bedienen ---------------------------------------------------------------------------------

    def _gewaehlt(self, wert) -> None:
        self.profil[self.sender().property("feld")] = wert
        self._fertig()

    def _platz_gewaehlt(self, platz) -> None:
        self.verschoben.emit(int(platz))

    def _farbe_gewaehlt(self, farbe: str) -> None:
        self.profil["color"] = farbe
        self._fertig()

    def _fertig(self) -> None:
        """Eine andere Änderung: Was davor entfernt wurde, holt niemand mehr zurück."""
        self.verwirf()
        self.refresh()
        self.geaendert.emit()

    def _umbenannt(self, text: str) -> None:
        ergebnis = pflege.benenne_um(self._quelle.settings.profiles, self.profil, text)
        self.vergeben.setze(tr("Ein Format „{name}“ gibt es schon.", name=text.strip())
                            if ergebnis is Umbenannt.VERGEBEN else "")
        if ergebnis in (Umbenannt.NAME, Umbenannt.MIT_WAHL):
            self._fertig()
        if ergebnis is Umbenannt.MIT_WAHL:
            self.wahl_umbenannt.emit()
        self.name.setze(pflege.name_von(self.profil))

    def _lies_apps(self) -> None:
        self.dazu.setze_optionen(
            self._quelle.apps(ohne=pflege.feste_apps(self.profil)[0]) or
            [("", tr("keine App gefunden"), tr("Öffne die App oder diktiere einmal hinein."))])

    def _app_dazu(self, app: str) -> None:
        self.dazu.setze(None)
        if not app:
            return
        bisher = zuordnung.regeln_der_app(self._quelle.items, app)[0]
        self._stand = zuordnung.merke_apps(self._quelle.items)
        weise_app_zu(self._quelle.items, app, str(self.profil.get("name", "")))
        self._nach_zuordnung(tr("{app} gehörte zu {format} und gilt jetzt hier.",
                                app=app_name(app), format=anzeigename(bisher)) if bisher else "")

    def _app_weg(self, app: str) -> None:
        self._stand = zuordnung.merke_apps(self._quelle.items)
        weise_app_zu(self._quelle.items, app, "")
        self._nach_zuordnung(tr("{app} entfernt.", app=app_name(app)))

    def _ausnahme_weg(self, _wert: str) -> None:
        name, eintrag = self.sender().property("regel")
        self._stand = zuordnung.merke_apps(self._quelle.items)
        zuordnung.entferne(self._quelle.items, name, eintrag)
        self._nach_zuordnung(tr("Ausnahme entfernt."))

    def _ausnahme_gemerkt(self, app: str, titel: str, ziel: str) -> None:
        if zuordnung.setze_ausnahme(self._quelle.items, app, titel, ziel):
            self._nach_zuordnung("")
            self.ausnahme.leere()

    def _nach_zuordnung(self, meldung: str) -> None:
        if meldung:
            self.zurueck.zeige(meldung)
        else:
            self.verwirf()
        hatte_fokus = self.zuordnung.isAncestorOf(self.focusWidget() or self)
        self.refresh()
        if hatte_fokus and not self._standard:
            self.dazu.setFocus(Qt.OtherFocusReason)
        self.geaendert.emit()

    def nimm_zurueck(self) -> bool:
        if self._stand is None:
            return False
        stand, self._stand = self._stand, None
        self.zurueck.verwerfen()
        zuordnung.setze_apps(stand)
        self.refresh()
        self.geaendert.emit()
        return True

    def verwirf(self) -> None:
        self._stand = None
        self.zurueck.verwerfen()

    def _zeige_anweisung(self) -> None:
        self.anweisung.emit(pflege.PROMPT_DATEIEN[profile_mode(self.profil)])


def eingriffe() -> list[tuple[str, str, str]]:
    return [("minimal", tr("gar nicht"), tr("Fast Rohtext, keine KI — am schnellsten.")),
            ("standard", tr("behutsam"),
             tr("Füllwörter weg, saubere Zeichensetzung. (Empfohlen)")),
            ("strong", tr("stark"), tr(
                "Stärkere Glättung mit Absätzen und Aufzählungen. Die Prüfungen "
                "auf Umformulieren und Ausschmücken sind dabei ausgesetzt — Zahlen "
                "und Verneinungen werden weiterhin geprüft."))]
