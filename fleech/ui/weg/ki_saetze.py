"""„KI“ an der Station Format: Anbieter, Schlüssel, Modell, Ausweichen.

Wohin der Text geht, steht immer offen da und nie nur in einem Tooltip. Ins Netz geht die
Seite nur, wenn jemand einen Knopf drückt oder einen Schlüssel einträgt; vorgeschlagene
Modelle stellt sie nie von selbst ein. Fragen und Umstellen: `fleech/llm/kiwahl.py`.
"""

from __future__ import annotations

import logging
from functools import partial

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from ...i18n import tr
from ...llm import apikeys, kiwahl
from ...llm.providers import ANBIETER, AUS, EIGENER, OLLAMA, anbieter, ki_lokal
from ..hintergrund import Hintergrund
from ..kitext import datenschutz_satz
from .ausserdem import Ausserdem
from .eingabe import Eingabe
from .formatinnen import eingriffe
from .satz import Satz
from .satzseite import Gruppe, Warnzeile, notiz
from .schluesselwort import Schluesselwort
from .wort import Auswahl

log = logging.getLogger(__name__)

_ANDERES = "\0anderes"        # Auswahlzeile „anderer Name …“, nie gespeichert


def _hole_anbieter(settings) -> str:
    return anbieter(settings.ki.anbieter).id


def _setze_anbieter(settings, ident: str) -> None:
    kiwahl.waehle_anbieter(settings.ki, ident)


def _hole_ausweiche(settings) -> str:
    return settings.ki.ausweichen or ""


def _setze_ausweiche(settings, ident: str) -> None:
    kiwahl.waehle_ausweiche(settings.ki, ident)


def _name(ident: str) -> str:
    return tr(anbieter(ident).name)


def _fuer(eintrag) -> str:
    return tr("den Server") if eintrag.id == EIGENER else tr(eintrag.name)


def ausweich_satz(ident: str) -> str:
    """Was passiert, wenn die KI auf diesem Rechner nicht rechtzeitig antwortet?"""
    if not ident:
        return tr("Antwortet die lokale KI nicht rechtzeitig, fügt Fleech den erkannten "
                  "Text ohne Bereinigung ein. Während der Verarbeitung tut der Haken in "
                  "der Pille dasselbe sofort.")
    return tr("Nur wenn die lokale KI nicht rechtzeitig antwortet oder ausfällt, geht "
              "der Text dieses einen Diktats — nicht die Tonaufnahme — an {name}. Im "
              "Verlauf steht dann „in der Cloud bereinigt“.", name=_name(ident))


def _schluesselsatz(wort: Schluesselwort, eintrag) -> str:
    """Anlegen, solange keiner da ist; entfernen nur, was im Schlüsselbund liegt."""
    if wort.variable:
        return tr("Dein Schlüssel für {anbieter} kommt aus der Umgebungsvariable {name}. "
                  "{schluessel}", anbieter=_fuer(eintrag), name=wort.variable,
                  schluessel="{schluessel}")
    if wort.gespeichert:
        return tr("Dein Schlüssel für {anbieter}: {schluessel} {entfernen}",
                  anbieter=_fuer(eintrag), schluessel="{schluessel}", entfernen="{entfernen}")
    return tr("Dein Schlüssel für {anbieter}: {schluessel} {anlegen}", anbieter=_fuer(eintrag),
              schluessel="{schluessel}", anlegen="{anlegen}" if eintrag.schluessel_url else "")


class KiSaetze:
    """Mixin für `StationFormat`."""

    def _wer_formt(self) -> Gruppe:
        f = self.felder
        netz = tr("Dein Text geht an den Anbieter.")
        wer = {OLLAMA: (tr("die KI auf diesem Rechner"), tr("Empfohlen. Nichts verlässt den "
                                                            "Rechner.")),
               EIGENER: (tr("ein eigener Server"), tr("Jeder Server mit OpenAI-Schnittstelle, "
                                                      "etwa LM Studio.")),
               AUS: (tr("niemand"), tr("Nur Spracherkennung."))}
        self.ki = f.stufe("ki.anbieter", tr("KI-Anbieter"),
                          [(a.id, *wer.get(a.id, (tr(a.name), netz))) for a in ANBIETER],
                          _hole_anbieter, _setze_anbieter, "ki")
        eingriff = f.auswahl("output.intervention", tr("Eingriffsgrad"), eingriffe())
        self.wohin = notiz()
        self.schluessel = Schluesselwort(tr("API-Schlüssel"))
        self.schluessel.eingegeben.connect(self._schluessel_gesetzt)
        self.anlegen = self._knopf("", self._oeffne_anbieter)
        self.entfernen = self._knopf(tr("Schlüssel entfernen"), self._entferne_schluessel)
        self.kein_schluessel, self.schluessel_stand = Warnzeile(), Warnzeile()
        adresse = f.eingabe("ki.adresse", tr("Server-Adresse"), tr("hier eintragen"),
                            "http://127.0.0.1:1234/v1")
        self.vorschlag = notiz()
        self.vorschlag_taten = Satz("{ja} {nein}", {
            "ja": self._knopf(tr("Übernehmen"), self._nimm_vorschlag),
            "nein": self._knopf(tr("Nicht mehr zeigen"), self._lehne_vorschlag_ab)})
        for bote, ziel in ((self._modelle, self._modelle_da), (self._test, self._test_da),
                           (self._neuheit, self._neuheit_da), (self._ausweiche, self._ausweiche_da)):
            bote.da.connect(ziel)
        return Gruppe(tr("KI"), [
            self._satz("wer_formt", ki=self.ki, eingriff=eingriff), self.wohin,
            self._satz("schluessel", schluessel=self.schluessel, anlegen=self.anlegen,
                       entfernen=self.entfernen),
            self.schluessel_stand, self.kein_schluessel, self._satz("server", adresse=adresse),
            self.vorschlag, self.vorschlag_taten,
            Ausserdem(tr("Modell, Verbindung testen, Ausweichen, neuere Modelle"),
                      self._ki_genauer())])

    def _ki_boten(self) -> None:
        """Vor `baue()`: Antworten aus dem Netz kommen im Hintergrund."""
        self._modelle, self._test = Hintergrund(), Hintergrund()
        self._neuheit, self._ausweiche = Hintergrund(), Hintergrund()
        self._modellnamen: list[str] = []
        self._gefragt = self._ausweich_gefragt = self._schluessel_gemeldet = ""

    def _ki_genauer(self) -> list:
        self.modell = Auswahl(tr("Modell"), [], None)
        self.modell.gewaehlt.connect(self._modell_gewaehlt)
        self.liste_laden = self._knopf(tr("Liste laden"), self._lade_modelle)
        self.modellname = Eingabe(tr("Name des Modells"), "", tr("hier eintragen"))
        self.modellname.eingegeben.connect(self._modell_gewaehlt)
        self.name_satz = Satz(tr("Das Modell heißt {name}."), {"name": self.modellname})
        self.name_satz.setHidden(True)
        self.modell_stand, self.test_stand = notiz(), notiz()
        self.testen = self._knopf(tr("Verbindung testen"), self._teste)
        ausweichen = self.felder.stufe("ki.ausweichen", tr("Wenn die lokale KI hängt"), [
            ("", tr("kommt der Text unbereinigt"), tr("Er bleibt auf diesem Rechner.")),
            *((a.id, tr("springt {anbieter} ein", anbieter=tr(a.name)),
               tr("Der Text dieses einen Diktats geht dann dorthin."))
              for a in ANBIETER if a.braucht_schluessel)],
            _hole_ausweiche, _setze_ausweiche, "ki")
        self.ausweich_erklaert = notiz()
        self.ausweich_schluessel = Schluesselwort(tr("Schlüssel dafür"))
        self.ausweich_schluessel.eingegeben.connect(self._ausweich_schluessel_gesetzt)
        self.ausweich_anlegen = self._knopf("", self._oeffne_ausweiche)
        self.ausweich_entfernen = self._knopf(tr("Schlüssel entfernen"),
                                              self._entferne_ausweich_schluessel)
        self.ausweich_fehlt, self.ausweich_stand = Warnzeile(), notiz()
        self.nachsehen = self._knopf(tr("Jetzt nachsehen"), self._sieh_nach)
        self.neuheit_stand = notiz()
        for feld in (self.modell_stand, self.test_stand, self.ausweich_stand, self.neuheit_stand):
            feld.setHidden(True)
        return [self._satz("modell", modell=self.modell, laden=self.liste_laden),
                self.name_satz, self.modell_stand,
                self._satz("ki_test", testen=self.testen), self.test_stand,
                self._satz("ausweichen", ausweichen=ausweichen), self.ausweich_erklaert,
                self._satz("ausweich_schluessel", schluessel=self.ausweich_schluessel,
                           anlegen=self.ausweich_anlegen, entfernen=self.ausweich_entfernen),
                self.ausweich_stand, self.ausweich_fehlt,
                self._haken("neuere_modelle", "general", nachsehen=self.nachsehen),
                self.neuheit_stand]

    # -- Zeigen ------------------------------------------------------------------------------

    def _ki_fassungen(self) -> dict[str, str]:
        ki = self.settings.ki
        eintrag, ausweich = anbieter(ki.anbieter), anbieter(ki.ausweichen)
        return {
            "wer_formt": tr("Den Text formt {ki}.") if eintrag.id == AUS else "",
            "schluessel": _schluesselsatz(self.schluessel, eintrag),
            "ausweich_schluessel": _schluesselsatz(self.ausweich_schluessel, ausweich),
            "modell": tr("Modell: {modell}.") if eintrag.id == AUS else "",
        }

    def _zeige_ki(self) -> None:
        ki = self.settings.ki
        eintrag = anbieter(ki.anbieter)
        mit_schluessel = eintrag.id not in (OLLAMA, AUS)
        self.wohin.setText(datenschutz_satz(eintrag.id)[0])
        self.schluessel.zeige(mit_schluessel and apikeys.gespeichert(eintrag.id),
                              apikeys.umgebung(eintrag.id) if mit_schluessel else "")
        if self._schluessel_gemeldet != eintrag.id:
            self.schluessel_stand.setze("")
        self._saetze["schluessel"].setHidden(not mit_schluessel)
        self.kein_schluessel.setze(
            tr("Ohne Schlüssel kann {anbieter} nichts formen. Bis dahin kommt jedes Diktat "
               "unbereinigt an.", anbieter=tr(eintrag.name))
            if eintrag.braucht_schluessel and not self.schluessel.da() else "")
        self.anlegen.setText(tr("Schlüssel bei {name} anlegen", name=tr(eintrag.name)))
        self._saetze["server"].setHidden(eintrag.id != EIGENER)
        self.vorschlag.setText(ki.hinweis_text or
                               tr("Neueres Modell: {modell}", modell=ki.hinweis_modell))
        for teil in (self.vorschlag, self.vorschlag_taten):
            teil.setHidden(not ki.hinweis_modell)
        self._zeige_modell(eintrag)
        for schluessel in ("modell", "ki_test"):
            self._saetze[schluessel].setHidden(eintrag.id == AUS)
        self._saetze["neuere_modelle"].setHidden(eintrag.id in (AUS, EIGENER))
        self._zeige_ausweiche()

    def _zeige_modell(self, eintrag) -> None:
        ki = self.settings.ki
        if self._gefragt != eintrag.id:              # die Liste galt dem vorigen Anbieter
            self._modellnamen = []
            self.modell_stand.setHidden(True)
            self.test_stand.setHidden(True)
            self.neuheit_stand.setHidden(True)
        eigenes = [ki.modell] if ki.modell else []
        vorgabe = [("", tr("Vorschlag, {modell}", modell=eintrag.modell))] if eintrag.modell else []
        self.modell.setze_optionen(
            vorgabe + [(n, n) for n in dict.fromkeys(eigenes + self._modellnamen)] +
            [(_ANDERES, tr("anderer Name …"))])
        self.modell.setze(ki.modell)
        self.modellname.setze(ki.modell)
        self.name_satz.setHidden(self.name_satz.isHidden() or eintrag.id == AUS)

    def _zeige_ausweiche(self) -> None:
        ki, lokal = self.settings.ki, ki_lokal(self.settings)
        wahl = ki.ausweichen if lokal else ""
        ident = anbieter(wahl).id
        self.ausweich_schluessel.zeige(bool(wahl) and apikeys.gespeichert(ident),
                                       apikeys.umgebung(ident) if wahl else "")
        self.ausweich_fehlt.setze(
            tr("Ohne Schlüssel springt {anbieter} nicht ein.", anbieter=_name(wahl))
            if wahl and not self.ausweich_schluessel.da() else "")
        self.ausweich_anlegen.setText(tr("Schlüssel bei {name} anlegen", name=_name(ki.ausweichen)))
        self.ausweich_erklaert.setText(ausweich_satz(ki.ausweichen))
        self._saetze["ausweichen"].setHidden(not lokal)
        self.ausweich_erklaert.setHidden(not lokal)
        self._saetze["ausweich_schluessel"].setHidden(not wahl)
        if self._ausweich_gefragt != wahl:
            self.ausweich_stand.setHidden(True)

    @staticmethod
    def _sag(feld, text: str) -> None:
        feld.setText(text)
        feld.setHidden(not text)

    # -- Bedienen --------------------------------------------------------------------------------

    def _ki_bedient(self, feld: str) -> None:
        """Nach dem Speichern; `feld` ist, was gerade geändert wurde."""
        self._zeige_ki()
        self._passe_saetze_an()
        if feld == "ki.ausweichen":
            self._pruefe_ausweiche()

    def _melde_schluessel(self, ident: str, text: str) -> None:
        self._schluessel_gemeldet = ident            # bleibt stehen, auch wenn die Seite auffrischt
        self.schluessel_stand.setze(text)

    def _melde_ausweiche(self, ident: str, text: str) -> None:
        self._ausweich_gefragt = ident
        self._sag(self.ausweich_stand, text)

    def _speichere_schluessel(self, ident: str, wert: str, melde) -> bool:
        if apikeys.speichere(ident, wert):
            melde(ident, "")
            return True
        melde(ident, tr("Kein Schlüsselbund verfügbar — bitte die Umgebungsvariable {name} "
                            "setzen.", name=anbieter(ident).umgebung or
                            f"FLEECH_{ident.upper()}_API_KEY"))
        return False

    def _schluessel_gesetzt(self, wert: str) -> None:
        ident = anbieter(self.settings.ki.anbieter).id
        if self._speichere_schluessel(ident, wert, self._melde_schluessel):
            self._speichere("ki")
            self._ki_bedient("")

    def _ausweich_schluessel_gesetzt(self, wert: str) -> None:
        ident = anbieter(self.settings.ki.ausweichen).id
        if self._speichere_schluessel(ident, wert, self._melde_ausweiche):
            self._speichere("ki")
            self._ki_bedient("ki.ausweichen")

    def _entferne_schluessel(self) -> None:
        eintrag = anbieter(self.settings.ki.anbieter)
        folge = (tr("Danach kommen Diktate unbereinigt an, bis du einen neuen einträgst.")
                 if eintrag.braucht_schluessel else
                 tr("Danach fragt Fleech den Server ohne Schlüssel."))
        if self._entferne(eintrag, folge, self._melde_schluessel):
            self._speichere("ki")
            self._ki_bedient("")
            self.schluessel.setFocus(Qt.OtherFocusReason)

    def _entferne_ausweich_schluessel(self) -> None:
        eintrag = anbieter(self.settings.ki.ausweichen)
        if self._entferne(eintrag, tr(
                "Danach springt {anbieter} nicht mehr ein, wenn die KI auf diesem Rechner hängt.",
                anbieter=tr(eintrag.name)), self._melde_ausweiche):
            self._speichere("ki")
            self._ki_bedient("")
            self.ausweich_schluessel.setFocus(Qt.OtherFocusReason)

    def _entferne(self, eintrag, folge: str, melde) -> bool:
        variable = apikeys.umgebung(eintrag.id)
        if variable:
            folge = tr("Danach gilt der aus der Umgebungsvariable {name}.", name=variable)
        if QMessageBox.question(
                self.window(), tr("Schlüssel entfernen"),
                tr("Fleech löscht den Schlüssel für {anbieter} aus dem Schlüsselbund. "
                   "Zurückholen lässt er sich nicht. {folge} Entfernen?",
                   anbieter=_fuer(eintrag), folge=folge),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return False
        weg = apikeys.entferne(eintrag.id)
        melde(eintrag.id, "" if weg else tr("Der Schlüssel ließ sich nicht entfernen, er ist "
                                            "noch gespeichert."))
        return weg

    def _oeffne_anbieter(self) -> None:
        QDesktopServices.openUrl(QUrl(anbieter(self.settings.ki.anbieter).schluessel_url))

    def _oeffne_ausweiche(self) -> None:
        QDesktopServices.openUrl(QUrl(anbieter(self.settings.ki.ausweichen).schluessel_url))

    def _modell_gewaehlt(self, wert) -> None:
        if wert == _ANDERES:
            self.modell.setze(self.settings.ki.modell)
            self.name_satz.setHidden(False)
            if self.isVisible():
                self.modellname.oeffne()
            return
        self.name_satz.setHidden(True)
        if wert != self.settings.ki.modell:
            self.settings.ki.modell = wert
            self._speichere("ki")
        self._ki_bedient("")

    def _lade_modelle(self) -> None:
        ki = self.settings.ki
        ident, adresse = anbieter(ki.anbieter).id, ki.adresse
        if self._modelle.starte(partial(_mit, ident, kiwahl.modellliste, ident, adresse),
                                "fleech-ki-modelle"):
            self.liste_laden.setEnabled(False)
            self._gefragt = ident
            self._sag(self.modell_stand, tr("Frage den Anbieter …"))

    def _modelle_da(self, antwort) -> None:
        ident, (namen, fehler) = antwort
        self.liste_laden.setEnabled(True)
        if ident != anbieter(self.settings.ki.anbieter).id:
            return                                   # inzwischen umgestellt
        self._modellnamen = namen
        self._zeige_modell(anbieter(ident))
        self._sag(self.modell_stand, fehler or (
            tr("{n} Modelle verfügbar.", n=len(namen)) if namen else
            tr("Der Anbieter nannte keine Modelle.")))

    def _teste(self) -> None:
        try:
            teste = kiwahl.verbindungstest(self.settings)
        except Exception:
            log.exception("KI-Test: Konfiguration nicht lesbar.")
            self._sag(self.test_stand, tr("Die Konfiguration ließ sich nicht lesen (Details im "
                                          "Protokoll)."))
            return
        self._gefragt = ident = anbieter(self.settings.ki.anbieter).id
        if self._test.starte(partial(_mit, ident, teste), "fleech-ki-test"):
            self.testen.setEnabled(False)
            self._sag(self.test_stand, tr("Teste …"))

    def _test_da(self, antwort) -> None:
        ident, (_ok, meldung) = antwort
        self.testen.setEnabled(True)
        if ident == anbieter(self.settings.ki.anbieter).id:
            self._sag(self.test_stand, meldung)

    def _pruefe_ausweiche(self) -> None:
        """Schlüssel prüfen und das schnellste Modell merken, sobald beides da ist."""
        ident = self.settings.ki.ausweichen
        if not ident or not apikeys.lies(ident):
            return
        if self._ausweiche.starte(partial(_mit, ident, kiwahl.ausweichmodell, ident),
                                  "fleech-ki-ausweiche"):
            self._ausweich_gefragt = ident
            self._sag(self.ausweich_stand, tr("Prüfe …"))

    def _ausweiche_da(self, antwort) -> None:
        ident, (modell, fehler) = antwort
        ki = self.settings.ki
        if not apikeys.lies(ident):
            return                                   # während der Frage entfernt
        if ident != ki.ausweichen:
            self._pruefe_ausweiche()                 # während der Frage umgestellt
            return
        self._sag(self.ausweich_stand,
                  fehler or tr("Bereit — springt mit {modell} ein.", modell=modell))
        if modell and modell != ki.ausweichen_modell:
            ki.ausweichen_modell = modell
            self._speichere("ki")

    # -- Neuere Modelle ------------------------------------------------------------------------------

    def _nimm_vorschlag(self) -> None:
        kiwahl.nimm_vorschlag(self.settings.ki)
        self._speichere("ki")
        self._ki_bedient("")

    def _lehne_vorschlag_ab(self) -> None:
        kiwahl.lehne_vorschlag_ab(self.settings.ki)
        self._speichere("general")
        self._ki_bedient("")

    def _sieh_nach(self) -> None:
        try:
            suche = kiwahl.neuheitsuche(self.settings)
        except Exception:
            log.exception("Modellpruefung: Konfiguration nicht lesbar.")
            self._sag(self.neuheit_stand, tr("Die Konfiguration ließ sich nicht lesen (Details "
                                             "im Protokoll)."))
            return
        self._gefragt = ident = anbieter(self.settings.ki.anbieter).id
        if self._neuheit.starte(partial(_mit, ident, suche), "fleech-ki-neuheit"):
            self.nachsehen.setEnabled(False)
            self._sag(self.neuheit_stand, tr("Frage nach …"))

    def _neuheit_da(self, antwort) -> None:
        ident, befund = antwort
        self.nachsehen.setEnabled(True)
        if ident != anbieter(self.settings.ki.anbieter).id:
            return
        kiwahl.merke_befund(self.settings.ki, befund)
        self._speichere("general")
        self._ki_bedient("")
        self._sag(self.neuheit_stand, "" if befund else
                  tr("Nichts Neueres gefunden — deine Wahl ist aktuell."))


def _mit(ident: str, fn, *werte):
    """Die Antwort samt Anbieter, dem die Frage galt."""
    return ident, fn(*werte)
