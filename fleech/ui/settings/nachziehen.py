"""Alte Einstellungsseiten nachziehen, wenn dieselben Werte woanders geändert wurden.

Seit 7.4 stehen Taste, Mikrofon, Pille, Töne und Ruhe auch an der Station Stimme; Tray und
Einführung ändern sie ebenfalls. Die Formularseiten lesen ihre Werte nur beim Bauen. Statt
jedes Feld einzeln nachzuführen, wird eine veraltete Seite beim Öffnen neu gebaut. So kann
keine Zeile vergessen werden. Fällt mit den alten Seiten weg (Bauplan, Schritt 9).
"""

from __future__ import annotations

from dataclasses import asdict

# Seiten (Stelle in `SettingsPanel.PAGES`), deren Werte es auch woanders gibt:
# Diktieren, Pille & Töne, Ruhe & Spiele.
GETEILT = (0, 3, 4)
# Setzt die Pille selbst, ständig und ohne dass eine Formularzeile es zeigt.
_OHNE = ("x", "y", "position")


def stand(settings) -> dict:
    pille = {k: v for k, v in asdict(settings.overlay).items() if k not in _OHNE}
    return {"pille": pille, "sprache": settings.general.language,
            "modell": settings.advanced.stt_modell,
            **{b: asdict(getattr(settings, b))
               for b in ("recording", "freihand", "audio_focus", "sounds", "focus")}}


class NachziehMixin:
    _neubau: int | None = None        # Stelle der Seite, die `_page()` gerade ersetzt

    def _merke_stand(self) -> None:
        self._gezeigt = stand(self.settings)

    def uebernimm(self, abschnitt: str) -> None:
        """Speichern und anwenden für eine Station. Anders als `_changed` gilt der eigene
        Stand danach als veraltet."""
        self._speichern_und_melden()
        self._on_changed(abschnitt)

    def zieh_nach(self) -> None:
        if stand(self.settings) == self._gezeigt:
            return
        from . import SEITEN

        offen = self._pages.currentIndex()
        self._loading = True
        try:
            for i in GETEILT:
                alt = self._pages.widget(i)
                self._debounced_commits = [(uhr, fertig) for uhr, fertig in self._debounced_commits
                                           if not alt.isAncestorOf(uhr.parent())]
                self._pages.removeWidget(alt)
                alt.deleteLater()
                self._neubau = i
                SEITEN[i].build(self)
            self._richte_felder()
        finally:
            self._neubau = None
            self._loading = False
        self._pages.setCurrentIndex(offen)
        self.set_overlay_editing(self._pille_offen)
        self._merke_stand()
        self._ordne()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.zieh_nach()
