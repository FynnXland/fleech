"""„Deine Daten“ auf der Seite Allgemein: Verlauf, Frist, Verschlüsselung, Tonaufnahmen.

Hier steht nur, was der Code auch tut. Was unwiderruflich löscht, fragt vorher, auch das
Verkürzen der Frist: Fleech löscht dann sofort, was schon älter ist.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from ...i18n import N_, tr
from .ausserdem import Ausserdem
from .satz import Satz
from .satzseite import Gruppe, Warnzeile, notiz
from .verlaufbestand import groesse_text
from .wort import Auswahl

# 0 = unbegrenzt. Die Vorgabe (90) steht in GeneralSettings/history.
AUFBEWAHRUNG = (30, 90, 180, 365, 0)

CODE_ZWECK = N_("Der Code öffnet deine Daten, falls das Windows-Konto verloren geht "
                "(Neuinstallation, neuer Rechner). Ohne ihn sind sie dann nicht mehr lesbar.")
CODE_OFFEN = N_("Noch nicht notiert. Ohne Code sind die Daten nach einer Neuinstallation weg.")


def tresor_zeile() -> str:
    """Ein Satz: was verschluesselt ist und wo der Schluessel liegt."""
    try:
        from ...tresor import schluessel

        return tr("Verlauf, gelerntes Vokabular und Einstellungen liegen verschlüsselt "
                  "(AES-256); der Schlüssel ist {ort}.",
                  ort=tr(schluessel.ablage().beschreibung()))
    except Exception:
        return tr("Verschlüsselung: Status nicht abrufbar.")


def ton_bestand(anzahl: int, groesse: int) -> str:
    """„12 Aufnahmen · 9,4 MB" — ohne Qt pruefbar."""
    if not anzahl:
        return tr("Keine Aufnahmen gespeichert.")
    return (tr("{n} Aufnahme", n=anzahl) if anzahl == 1 else tr("{n} Aufnahmen", n=anzahl)
            ) + " · " + groesse_text(groesse)


def aufnahmen_bestand() -> str:
    from ...tonarchiv import TonArchiv

    return ton_bestand(*TonArchiv().bestand())


def loesche_aufnahmen(fenster) -> str:
    """Nachfragen und loeschen. Gibt den Bestand danach zurueck."""
    from ...tonarchiv import TonArchiv

    archiv = TonArchiv()
    anzahl, groesse = archiv.bestand()
    if anzahl and QMessageBox.question(
            fenster, tr("Aufnahmen löschen"),
            tr("{bestand} endgültig löschen? Die Texte im Verlauf bleiben.",
               bestand=ton_bestand(anzahl, groesse))) == QMessageBox.Yes:
        archiv.leere()
    return aufnahmen_bestand()


def zeige_code(settings, fenster) -> None:
    """Den Wiederherstellungscode zeigen und merken, wenn er notiert ist."""
    from ..tresordialoge import CodeDialog

    def notiert() -> None:
        settings.general.wiederherstellung_notiert = True
        settings.save()

    CodeDialog(fenster, on_notiert=notiert).exec()


def frist_text(tage) -> str:
    if not tage:
        return tr("unbegrenzt")
    return tr("1 Jahr") if tage == 365 else tr("{n} Tage", n=tage)


class DeineDaten:
    """Mixin für `SeiteAllgemein`; erwartet dort `_verlauf` (HistoryStore)."""

    def _daten(self) -> Gruppe:
        self.frist = Auswahl(tr("Verlauf aufbewahren"),
                             [(tage, frist_text(tage)) for tage in AUFBEWAHRUNG], None,
                             fremd=frist_text)
        self.frist.gewaehlt.connect(self._frist_gewaehlt)
        self.code_offen = Warnzeile(tr(CODE_OFFEN))
        self.verlauf_weg = self._knopf(tr("Verlauf löschen …"), self._loesche_verlauf, "danger")
        self.ton_bestand = notiz()
        self.ton_weg = self._knopf(tr("Aufnahmen löschen …"), self._loesche_ton, "danger")
        self.daten = Gruppe(tr("Deine Daten"), [
            self._haken("verlauf", frist=self.frist),
            notiz(tr("Was älter ist, löscht Fleech von selbst. Die Zahlen für die Statistik "
                     "bleiben. Der Verlauf liegt nur auf diesem Rechner.")),
            notiz(tresor_zeile() + " " + tr(CODE_ZWECK)),
            self.code_offen,
            self._satz("code", code=self._knopf(tr("Wiederherstellungscode …"), self._zeige_code)),
            self._satz("verlauf_loeschen", loeschen=self.verlauf_weg),
            Ausserdem(tr("Tonaufnahmen"), [
                self._haken("ton"),
                notiz(tr("Etwa um später andere Erkennungsmodelle an deiner Stimme zu testen. "
                         "Nur auf diesem Rechner, verschlüsselt, höchstens 5 GB. Löschst du ein "
                         "Diktat oder läuft es ab, geht der Ton mit. Ausschalten behält "
                         "Vorhandenes.")),
                self.ton_bestand, Satz("{weg}", {"weg": self.ton_weg})])])
        return self.daten

    def _zeige_daten(self) -> None:
        g = self.settings.general
        self.frist.setze(int(g.verlauf_tage or 0))
        self.code_offen.setHidden(g.wiederherstellung_notiert)
        self.ton_bestand.setText(aufnahmen_bestand())

    def _frist_gewaehlt(self, tage: int) -> None:
        alt = int(self.settings.general.verlauf_tage or 0)
        kuerzer = tage and (not alt or tage < alt)
        betroffen = self._verlauf.aelter_als(tage) if kuerzer else 0
        if betroffen and QMessageBox.question(
                self.window(), tr("Verlauf aufbewahren"),
                tr("{n} Diktate sind älter als {frist}. Fleech löscht sie jetzt endgültig, samt "
                   "Tonaufnahmen. Die Zahlen für die Statistik bleiben. Fortfahren?",
                   n=betroffen, frist=frist_text(tage))) != QMessageBox.Yes:
            self.frist.setze(alt)
            return
        self.settings.general.verlauf_tage = tage
        self._speichere("datenschutz")
        self._zeige_daten()

    def _zeige_code(self) -> None:
        zeige_code(self.settings, self.window())
        self._zeige_daten()

    def _loesche_verlauf(self) -> None:
        loeschen = self._dienst.on_clear_history        # fragt mit getipptem „Delete“ nach
        if loeschen is not None:
            loeschen()
        self._zeige_daten()

    def _loesche_ton(self) -> None:
        self.ton_bestand.setText(loesche_aufnahmen(self.window()))
