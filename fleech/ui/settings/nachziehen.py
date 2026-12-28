"""Alte Einstellungsseiten nachziehen, wenn dieselben Werte woanders geändert wurden.

Dieselben Werte stehen auch an den Stationen und auf „Allgemein“ (`ui/weg/`); Tray und
Einführung ändern sie ebenfalls. Die Formularseiten lesen ihre Werte nur beim Bauen. Statt
jedes Feld einzeln nachzuführen, wird eine veraltete Seite beim Öffnen neu gebaut. So kann
keine Zeile vergessen werden. Fällt mit den alten Seiten weg (Bauplan, Schritt 9).
"""

from __future__ import annotations

from dataclasses import asdict

from ...llm import apikeys

# Setzt die Pille selbst, ständig und ohne dass eine Formularzeile es zeigt.
_OHNE = ("x", "y", "position")


def _nur(teil, *namen) -> dict:
    return {n: getattr(teil, n) for n in namen}


def stand(settings) -> dict[int, dict]:
    """Je Seite (Stelle in `SettingsPanel.PAGES`) die Werte, die ihre Zeilen zeigen."""
    s = settings
    pille = {k: v for k, v in asdict(s.overlay).items() if k not in _OHNE}
    return {
        0: {"a": asdict(s.recording), "b": asdict(s.freihand), "c": s.general.language,
            "d": s.advanced.stt_modell},
        1: {"a": asdict(s.math), "b": asdict(s.ki),
            "c": [(apikeys.gespeichert(i), apikeys.umgebung(i))
                  for i in (s.ki.anbieter, s.ki.ausweichen) if i],
            **_nur(s.output, "intervention", "spoken_symbols", "command_enabled", "trigger_word", "restore_focus")},
        2: {"a": s.advanced.kontext_lernen,
            **{k: list(v) for k, v in _nur(s.output, "dictionary", "textbausteine",
                                           "dictionary_ignores").items()}},
        3: {"a": pille, "b": asdict(s.sounds)},
        4: {"a": asdict(s.focus), "b": asdict(s.audio_focus)},
        5: {"a": pille["live_preview"],
            **_nur(s.advanced, "prefer_gpu", "llm_keep_warm", "llm_idle_unload_minutes")},
        6: {**_nur(s.general, "save_history", "verlauf_tage", "ton_speichern",
                   "wiederherstellung_notiert"),
            **_nur(s.advanced, "debug_logging", "protokoll_inhalte")},
        7: {**_nur(s.general, "autostart", "ui_language", "display_name"),
            **_nur(s.advanced, "auto_update_check", "auto_update_download", "update_feed_url")},
    }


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
        jetzt = stand(self.settings)
        veraltet = [i for i in jetzt if jetzt[i] != self._gezeigt[i]]
        if not veraltet:
            return
        from . import SEITEN

        offen = self._pages.currentIndex()
        self._loading = True
        try:
            for i in veraltet:
                alt = self._pages.widget(i)
                self._debounced_commits = [(uhr, fertig) for uhr, fertig in self._debounced_commits
                                           if not alt.isAncestorOf(uhr.parent())]
                self._pages.removeWidget(alt)
                # Sofort heraus aus dem Panel: `commit()` schriebe sonst bis zum Löschen
                # auch die Textfelder der veralteten Seite fest.
                alt.setParent(None)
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
