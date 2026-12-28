"""Station Text: deine Diktate, das gewählte groß, die älteren darunter.

Ein Diktat öffnet sich an Ort und Stelle; es gibt keinen Detailbereich und keine zweite
Spalte. Genau eins ist immer offen, und nach ihm richten sich Kopfzeile und Band
(`diktat_gewaehlt`). Die Auswahl folgt dem neuesten Diktat, solange niemand ein älteres
gewählt hat.

Bietet dieselbe Nahtstelle wie `pages/home.py`. Dazu zwei Rückrufe, die beide fehlen
dürfen: `on_regel(falsch, richtig)` legt eine Wörterbuch-Regel an und gibt zurück, womit
sie wieder verschwindet; `on_aufbewahren()` öffnet die Einstellungen zum Verlauf.
"""

from __future__ import annotations

import logging
import re

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...dictionary import apply_dictionary
from ...history import HistoryStore
from ...i18n import tr
from ...usersettings import UserSettings
from ...wortvergleich import vergleiche
from ..pages.verlaufbestand import bestand_zeile
from ..theme import BG, FS_TEXT, MUTED
from ..tonwiedergabe import TonWiedergabe
from ..widgets import RueckgaengigLeiste
from .diktatliste import Diktatliste
from .eintrag import Eintrag, Masse
from .eintragstaten import Eintragstaten
from .leerstand import Leerstand
from .verlaufsleiste import Verlaufsleiste
from .worttext import ersetze_stelle

log = logging.getLogger(__name__)

SCHUB = 50               # so viele Diktate auf einmal
_ALLE = 1_000_000        # „alle“ für `search`, das eine Grenze verlangt
# Ein Allerweltswort: in mindestens so vielen und mindestens jedem 20. der letzten Diktate.
_HAEUFIG_AB, _HAEUFIG_ANTEIL, _HAEUFIG_BLICK = 5, 0.05, 300


def geaenderte_stellen(alt: str, neu: str) -> set[int]:
    """Nummern der Wörter, die sich zwischen zwei Fassungen unterscheiden."""
    a, b = alt.split(), neu.split()
    if len(a) == len(b):      # auch „github“ → „GitHub“, das zählt sonst nicht als anders
        return {i for i, (x, y) in enumerate(zip(a, b)) if x != y}
    return {i for i, (_w, anders) in enumerate(vergleiche(alt, neu).eingefuegt) if anders}


class _Bestand(QLabel):
    """Die letzte Zeile: wie viel aufbewahrt ist, wie lange, wie groß."""

    def __init__(self, text: str):
        super().__init__(text)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        self.setStyleSheet(f"color: {MUTED}; font-size: {FS_TEXT}pt; background: transparent;")

    def ordne(self, m: Masse) -> int:
        self.ensurePolished()        # sonst misst es noch in der Schrift der App
        self.setContentsMargins(m.rand, 16, m.rand, 24)
        return self.heightForWidth(m.breite)


class StationText(Eintragstaten, QWidget):
    diktat_gewaehlt = Signal(object)      # Eintrag wie aus `store.recent()`, None = keiner

    def __init__(self, settings: UserSettings, store: HistoryStore, on_change=None,
                 on_reprocess=None, on_regel=None, on_aufbewahren=None):
        super().__init__()
        self.settings, self.store = settings, store
        self._on_change = on_change              # nach Löschen und Verbessern: Statistik
        self._on_reprocess = on_reprocess        # (rohtext, format, name)
        self._on_regel, self._on_aufbewahren = on_regel, on_aufbewahren
        self._treffer: list[dict] = []           # geladen, von neu nach alt
        self._alles_da = False
        self.gewaehlt = 0                        # Nummer des offenen Diktats
        self._folgt = True                       # Auswahl springt auf das neueste
        self._bestand = ""
        self._mehr = False                       # Einzelheiten offen, auch beim Blättern
        self._gemeldet: dict | None = None
        self._marken: dict[int, set[int]] = {}   # verbesserte Wörter je Diktat
        self._zurueck: list[dict] = []           # was „Rückgängig“ zurücknimmt
        self.wiedergabe = TonWiedergabe(store.ton.lies, self)
        self.wiedergabe.geaendert.connect(self._wiedergabe_geaendert)
        self.wiedergabe.fehlgeschlagen.connect(self._wiedergabe_fehler)
        self._spielt = 0                         # zuletzt gedrückt, für die Fehlermeldung

        self.setObjectName("stationText")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#stationText {{ background: {BG}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.leiste = Verlaufsleiste(on_aufbewahren is not None)
        self.leiste.geaendert.connect(self._gefiltert)
        self.leiste.sichern.connect(self._sichere)
        self.leiste.aufbewahren.connect(self._oeffne_aufbewahren)
        lay.addWidget(self.leiste)
        self.liste = Diktatliste()
        self.liste.ende_naht.connect(self._lade_mehr)
        lay.addWidget(self.liste, 1)
        # Unten: Oben schöbe die Leiste beim Erscheinen die ganze Liste weg.
        self._rueck_halter = QWidget()
        halter = QHBoxLayout(self._rueck_halter)
        halter.setContentsMargins(16, 6, 16, 8)
        self._rueckgaengig = RueckgaengigLeiste(self.nimm_zurueck)
        halter.addWidget(self._rueckgaengig)
        lay.addWidget(self._rueck_halter)
        self._rueck_halter.setHidden(True)
        for taste, ziel in ((QKeySequence.Undo, self.nimm_zurueck),
                            (QKeySequence.Copy, self._kopiere_gewaehltes)):
            QShortcut(QKeySequence(taste), self, ziel, context=Qt.WidgetWithChildrenShortcut)

    # -- Nahtstelle zum Hauptfenster ----------------------------------------------------------

    def apply_interface(self, ui) -> None:
        """Die Tageszahlen stehen in der Auswertung, hier gibt es nichts auszublenden."""

    def enable_hiding(self, settings, on_changed) -> None:
        """Siehe `apply_interface`."""

    def refresh(self) -> None:
        self.leiste.setze_apps(self._app_namen())
        grenze = max(SCHUB, len(self._treffer))
        geholt = self._hole(grenze + 1)          # eins mehr zeigt, ob noch etwas kommt
        self._treffer, self._alles_da = geholt[:grenze], len(geholt) <= grenze
        self._bestand = bestand_zeile(self.store.bestand(), self.settings.general.verlauf_tage)
        self.leiste.setze_bestand(self._bestand)
        self._zeige()

    # -- Daten --------------------------------------------------------------------------------

    def _hole(self, grenze: int, bis: float | None = None) -> list[dict]:
        if bis is None and not self.leiste.aktiv():
            return self.store.recent(limit=grenze)
        return self.store.search(text=self.leiste.suchtext(), app=self.leiste.app.wert(),
                                 von=self.leiste.von(), bis=bis, limit=grenze,
                                 grund=self.leiste.grund.wert())

    def _alle_gezeigten(self) -> list[dict]:
        """Alles, was der Satz in der Leiste nennt, auch was noch nicht geladen ist."""
        return self._hole(_ALLE)

    def _app_namen(self) -> list[str]:
        """Anwendungen für die Auswahl, zuletzt benutzte zuerst."""
        try:
            gesehen = self.store.last_seen_apps()
        except Exception:
            log.debug("App-Liste nicht ermittelbar.", exc_info=True)
            return []
        return [app for app, _ts in sorted(gesehen.items(), key=lambda p: -p[1])]

    def _daten(self, nummer: int) -> dict | None:
        return next((e for e in self._treffer if e["id"] == nummer), None)

    def _lade_mehr(self) -> bool:
        """Den nächsten Schub älterer Diktate anhängen."""
        if self._alles_da or not self._treffer:
            return False
        letzter = self._treffer[-1]
        # `bis` schließt den Zeitpunkt ein, das letzte bekannte kommt also noch einmal.
        geholt = self._hole(SCHUB + 2, bis=letzter["ts"])
        bekannt = {e["id"] for e in self._treffer}
        neue = [e for e in geholt if e["id"] not in bekannt]
        self._alles_da = len(geholt) < SCHUB + 2 or not neue
        neue = neue if self._alles_da else neue[:SCHUB]
        self._treffer += neue
        self._baue_liste()
        self.liste.ordne(self.liste.anker())
        return bool(neue)

    def _gefiltert(self) -> None:
        """Anderer Filter: wieder von oben und mit dem ersten Schub."""
        self._treffer = []
        self.refresh()
        self.liste.verticalScrollBar().setValue(0)

    # -- Anzeigen --------------------------------------------------------------------------------

    def _neuer_eintrag(self, daten: dict) -> Eintrag:
        e = Eintrag(daten)
        e.getan.connect(self._tat)
        e.oeffnen.connect(self._geoeffnet)
        e.schritt.connect(self.schritt)
        e.menue.connect(self._zeige_menue)
        e.kopiere_text.connect(self._kopiere_teil)
        e.wort_gewaehlt.connect(self._wort_gewaehlt)
        e.verbessert.connect(self._verbessere)
        e.hoehe_geaendert.connect(self._hoehe_geaendert)
        return e

    def _baue_liste(self) -> None:
        self.liste.setze(self._treffer, self._neuer_eintrag)
        if self._alles_da:
            self.liste.setze_fuss(self._fuss())
        else:
            self.liste.setze_fuss(None)

    def _fuss(self) -> QWidget:
        if self._treffer:
            text = self._bestand
            if not self.settings.general.save_history:
                text += " " + tr("Neue Diktate werden nicht aufbewahrt.")
            return _Bestand(text)
        if self.leiste.aktiv():
            suche = self.leiste.suchtext()
            leer = Leerstand(
                tr("Nichts mit „{suche}“ gefunden.", suche=suche) if suche
                else tr("Keine Diktate."),
                tr("Vielleicht in einer anderen App oder einem längeren Zeitraum?"),
                tr("Alle Diktate zeigen"))
            leer.getan.connect(self.leiste.zuruecksetzen)
            return leer
        if not self.settings.general.save_history:
            leer = Leerstand(
                tr("Der Verlauf ist ausgeschaltet."),
                tr("Fleech fügt deine Diktate ein und behält sie nicht. Eingeschaltet "
                   "liegen sie nur auf diesem Rechner, verschlüsselt."),
                tr("Verlauf einschalten …") if self._on_aufbewahren else "")
            leer.getan.connect(self._oeffne_aufbewahren)
            return leer
        return Leerstand(
            tr("Hier landet, was du sagst."),
            tr("Klick in ein Textfeld, halte die Diktiertaste und sprich. Der Text steht "
               "dann dort, und hier findest du ihn wieder."))

    def _zeige(self) -> None:
        """Liste neu setzen und das richtige Diktat öffnen."""
        im_blick = self.liste.anker() if self.liste.verticalScrollBar().value() else None
        fokus = self._fokus_in_der_liste()
        self._baue_liste()
        if not self._treffer:
            self.gewaehlt = 0
            self.liste.ordne()
            self._melde_auswahl()
            return
        offen = self.liste.eintrag(self.gewaehlt)
        # Ein neues Diktat reißt niemanden aus einer angefangenen Verbesserung.
        bleibt = offen is not None and (not self._folgt or offen.besser is not None)
        self._oeffne(self.gewaehlt if bleibt else self._treffer[0]["id"])
        self.liste.ordne(im_blick)
        if fokus and not self._fokus_in_der_liste():
            self.liste.eintrag(self.gewaehlt).setFocus(Qt.OtherFocusReason)

    def _fokus_in_der_liste(self) -> bool:
        w = self.window().focusWidget()
        return w is not None and self.liste.isAncestorOf(w)

    # -- Auswahl ------------------------------------------------------------------------------------

    def _oeffne(self, nummer: int) -> Eintrag:
        for e in self.liste.eintraege():
            if e.offen and e.nummer != nummer:
                e.setze_offen(False)
        e = self.liste.eintrag(nummer)
        self.gewaehlt = nummer
        self._folgt = nummer == self._treffer[0]["id"]
        if not e.offen:
            e.setze_offen(True)
            if self._mehr:
                self._zeige_mehr(e)
        e.setze_marken(self._stellen(e))
        e.zeige_wiedergabe(self.wiedergabe.nummer)
        self._melde_auswahl()
        return e

    def waehle(self, nummer: int) -> bool:
        """Dieses Diktat öffnen, auch wenn es noch nicht geladen ist. False = gibt es nicht."""
        while self._daten(nummer) is None:
            if not self._lade_mehr():
                return False
        fokus = self._fokus_in_der_liste()
        # Das neue Diktat bleibt unter dem Mauszeiger stehen, auch wenn darüber eins zugeht.
        anker = self.liste.anker(self.liste.eintrag(nummer))
        e = self._oeffne(nummer)
        self.liste.ordne(anker)
        self.liste.zeige(e)
        if fokus:
            e.setFocus(Qt.OtherFocusReason)
        return True

    def zeige_fund(self, nummer: int, art: str, wert: str) -> None:
        """Ein Treffer aus der Kopfzeile. Steht er nicht unter den geladenen, wird danach
        gefiltert, statt den Verlauf bis dorthin nachzuladen."""
        if self._daten(nummer) is None:
            self.leiste.setze(art, wert)
        if self.waehle(nummer):
            self.liste.eintrag(nummer).setFocus(Qt.TabFocusReason)

    def zeige_gefilterte(self, art: str, wert: str, zeitraum: str = "all") -> None:
        self.leiste.setze(art, wert, zeitraum)
        if self._treffer:
            self.waehle(self._treffer[0]["id"])
            self.liste.eintrag(self.gewaehlt).setFocus(Qt.TabFocusReason)

    def _geoeffnet(self, nummer: int) -> None:
        self.waehle(nummer)
        self.liste.eintrag(nummer).setFocus(Qt.OtherFocusReason)

    def nachbar(self, schritt: int) -> int:
        """Nummer des älteren (+1) oder neueren (-1) Diktats, 0 = keins mehr."""
        nummern = [e["id"] for e in self._treffer]
        if self.gewaehlt not in nummern:
            return 0
        i = nummern.index(self.gewaehlt) + schritt
        if i >= len(nummern) and self._lade_mehr():
            nummern = [e["id"] for e in self._treffer]
        return nummern[i] if 0 <= i < len(nummern) else 0

    def schritt(self, schritt: int) -> None:
        ziel = self.nachbar(schritt)
        if ziel:
            self.waehle(ziel)

    def _melde_auswahl(self) -> None:
        daten = self._daten(self.gewaehlt)
        if daten != self._gemeldet:
            self._gemeldet = daten
            self.diktat_gewaehlt.emit(daten)

    def _stellen(self, e: Eintrag) -> set[int]:
        """Markierte Wörter: selbst verbesserte immer, von Fleech geänderte nur neben dem
        gesprochenen Text. Sonst wäre jedes Diktat bunt."""
        marken = set(self._marken.get(e.nummer, ()))
        if e.einzelheiten is not None and e.einzelheiten.gesprochen is not None:
            v = vergleiche(e.einzelheiten.gesprochen.text(), e.eintrag["cleaned"])
            marken |= {i for i, (_w, neu) in enumerate(v.eingefuegt) if neu}
        return marken

    # -- Taten ----------------------------------------------------------------------------------------

    def _tat(self, tat: str, nummer: int) -> None:
        daten = self._daten(nummer)
        if daten is None:
            return
        if tat == "kopieren":
            self._kopiere(nummer, tat, daten["cleaned"])
        elif tat == "roh":
            self._kopiere(nummer, tat, self.store.raw_text(nummer) or daten["cleaned"])
        elif tat == "neu":
            self._zeige_formen(nummer)
        elif tat == "ton":
            self._spielt = nummer
            self.wiedergabe.umschalten(nummer)
        elif tat == "ki":
            self._zeige_ki(nummer)
        elif tat == "mehr":
            self._schalte_mehr(nummer)
        elif tat == "loeschen":
            self.loesche(nummer)

    def _kopiere_gewaehltes(self) -> None:
        self._tat("kopieren", self.gewaehlt)

    def _oeffne_aufbewahren(self) -> None:
        if self._on_aufbewahren is not None:
            self._on_aufbewahren()

    def _zeige_mehr(self, e: Eintrag) -> None:
        e.zeige_einzelheiten(self.store.raw_text(e.nummer), self.store.ki_aufrufe(e.nummer))

    def _schalte_mehr(self, nummer: int) -> None:
        war_offen = nummer == self.gewaehlt and self._mehr
        self._mehr = not war_offen
        if nummer != self.gewaehlt:
            self.waehle(nummer)
        e = self.liste.eintrag(nummer)
        if war_offen:
            e.schliesse_einzelheiten()
        elif e.einzelheiten is None:
            self._zeige_mehr(e)
        e.setze_marken(self._stellen(e))

    def _hoehe_geaendert(self) -> None:
        self.liste.ordne(self.liste.anker())
        offen = self.liste.eintrag(self.gewaehlt)
        if offen is not None and offen.besser is not None:
            self.liste.zeige_teil(offen, offen.besser)

    def _wiedergabe_geaendert(self, nummer: int) -> None:
        e = self.liste.eintrag(self.gewaehlt)
        if e is not None:
            e.zeige_wiedergabe(nummer)

    def _wiedergabe_fehler(self) -> None:
        e = self.liste.eintrag(self._spielt)
        if e is not None:
            e.quittiere("ton", tr("Ging nicht"))

    # -- Wort verbessern ---------------------------------------------------------------------------------

    def _haeufigkeit(self, nummer: int, wort: str) -> int:
        """In wie vielen anderen Diktaten das Wort steht, wenn es ein Allerweltswort ist."""
        muster = re.compile(rf"\b{re.escape(wort)}\b", re.IGNORECASE)
        texte = self.store.recent_cleaned(_HAEUFIG_BLICK)
        n = sum(1 for t in texte if muster.search(t))
        n -= bool(muster.search(self._daten(nummer)["cleaned"]))
        return n if n >= max(_HAEUFIG_AB, _HAEUFIG_ANTEIL * len(texte)) else 0

    def _wort_gewaehlt(self, nummer: int, stelle: int, wort: str) -> None:
        merkbar = self._on_regel is not None
        self.liste.eintrag(nummer).zeige_besser(
            stelle, wort, merkbar, self._haeufigkeit(nummer, wort) if merkbar else 0)

    def _verbessere(self, nummer: int, stelle: int, falsch: str, richtig: str,
                    merken: bool) -> None:
        """Text im Verlauf ändern und, wenn gewünscht, eine Regel für die Zukunft anlegen.
        Der Rohtext bleibt, wie er erkannt wurde."""
        alt = self._daten(nummer)["cleaned"]
        # Als Regel wirkt es so, wie das Wörterbuch künftig wirkt: auf jedes Vorkommen.
        neu = apply_dictionary(alt, [(falsch, richtig)]) if merken else alt
        if neu == alt:
            neu = ersetze_stelle(alt, stelle, richtig)
        e = self.liste.eintrag(nummer)
        if self.store.setze_text(nummer, neu) is None:
            e.besser.zeige_fehler(tr("Das ließ sich nicht speichern."))
            return
        regel_weg = None
        if merken and self._on_regel is not None:
            regel_weg = self._on_regel(falsch, richtig)
        self._zurueck.append({"art": "wort", "nummer": nummer, "text": alt, "regel": regel_weg,
                              "marken": self._marken.get(nummer, set()), "gemerkt": merken,
                              "richtig": richtig})
        self._marken[nummer] = geaenderte_stellen(alt, neu)
        e.schliesse_besser()
        self._nach_aenderung()
        e.text.setFocus(Qt.OtherFocusReason)

    # -- Löschen und Rückgängig -----------------------------------------------------------------------------

    def loesche(self, nummer: int) -> None:
        if self.wiedergabe.nummer == nummer:
            self.wiedergabe.halte_an()
        nummern = [e["id"] for e in self._treffer]
        if nummer == self.gewaehlt and nummer in nummern:
            # Der Nachbar rückt nach, statt dass die Liste an den Anfang springt.
            i = nummern.index(nummer)
            rest = nummern[:i] + nummern[i + 1:]
            if rest:
                self.gewaehlt = rest[min(i, len(rest) - 1)]
                self._folgt = self.gewaehlt == rest[0]
        sicherung = self.store.entnehme(nummer)
        if sicherung is None:
            self.refresh()
            return
        if not self._zurueck or self._zurueck[-1]["art"] != "geloescht":
            self._zurueck.append({"art": "geloescht", "sicherungen": []})
        self._zurueck[-1]["sicherungen"].append(sicherung)
        self._nach_aenderung()

    def nimm_zurueck(self) -> None:
        """Das Letzte zurücknehmen: die zuletzt gelöschten Diktate am Stück oder die letzte
        Verbesserung samt ihrer Wörterbuch-Regel."""
        if not self._zurueck:
            return
        letztes = self._zurueck.pop()
        if letztes["art"] == "geloescht":
            for sicherung in reversed(letztes["sicherungen"]):
                self.store.lege_zurueck(sicherung)
        else:
            self.store.setze_text(letztes["nummer"], letztes["text"])
            self._marken[letztes["nummer"]] = letztes["marken"]
            if letztes["regel"] is not None:
                letztes["regel"]()
        self._nach_aenderung()

    def _nach_aenderung(self) -> None:
        self._zeige_rueckgaengig()
        self.refresh()
        if self._on_change:
            self._on_change()

    def _zeige_rueckgaengig(self) -> None:
        self._rueck_halter.setHidden(not self._zurueck)
        if not self._zurueck:
            self._rueckgaengig.verwerfen()
            return
        letztes = self._zurueck[-1]
        if letztes["art"] == "geloescht":
            n = len(letztes["sicherungen"])
            text = tr("Diktat gelöscht.") if n == 1 else tr("{n} Diktate gelöscht.", n=n)
        elif letztes["gemerkt"]:
            text = tr("Gemerkt: „{wort}“.", wort=letztes["richtig"])
        else:
            text = tr("Geändert: „{wort}“.", wort=letztes["richtig"])
        self._rueckgaengig.zeige(text)

    def hideEvent(self, event) -> None:
        # Wer die Seite verlässt, hat sich entschieden. Die Sicherungen enthalten
        # Diktattext und bleiben nicht länger im Speicher als die Leiste sichtbar ist.
        self._zurueck = []
        self._marken = {}
        self._zeige_rueckgaengig()
        self.wiedergabe.halte_an()      # ohne die Seite ließe sie sich nicht anhalten
        super().hideEvent(event)

    # -- Größe --------------------------------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.leiste.passe_an(self.liste.masse())

    def event(self, ereignis) -> bool:
        if ereignis.type() == QEvent.LayoutRequest:
            self.leiste.passe_an(self.liste.masse())
        return super().event(ereignis)
