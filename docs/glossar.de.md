# Glossar der Oberfläche

Ein Ding, ein Wort. Bis 6.6.4 hieß dieselbe Sache je nach Seite anders: „Pille & Töne“ als
Seitenname, aber „Overlay bearbeiten“ und „UI-Sounds“ darin, „Hold-to-talk“ in den
Einstellungen und „Halten“ in der Einführung. Das liest sich wie zusammengesetzt.

Gilt für jeden sichtbaren deutschen Text (`tr()`/`N_()`). Logs, Prompts, Einstellungsschlüssel
und Modulnamen bleiben, wie sie sind (`overlay`, `hotkey`, `sounds`). `tests/test_i18n.py`
schlägt an, wenn ein Wort aus der rechten Spalte wieder in einem sichtbaren Text steht.

| Sagen | Nicht sagen | Englisch |
|---|---|---|
| Pille | Overlay | pill |
| Töne, Ton | Sounds, UI-Sounds | sounds, sound |
| Taste, Diktiertaste, Formattaste | Hotkey, Profiltaste | key, dictation key, format key |
| Format (was aus dem Diktat wird) | Profil | format |
| Verlauf · Formate · Statistik (Hauptseiten) | Home, Profile/Apps, Insights | History · Formats · Statistics |
| Halten · Umschalten · Anstupsen (Bedienmodi) | Hold-to-talk, Toggle, Nudge | Hold · Toggle · Nudge |
| „Nicht stören“ (so heißt es in Windows) | Do Not Disturb, DND | Do Not Disturb |
| Vollbild, Spiel | Fullscreen, Gaming | fullscreen, game |
| Benachrichtigung | Toast | notification |
| Wörter pro Minute | WPM | words per minute |

Entschieden mit 7.0: Die Hauptseiten heißen *Verlauf*, *Formate* (mit den Reitern *Formate* und *Apps*),
*Statistik* und *Einstellungen*. Im Code und in `settings.json` heißen Formate weiter „Profile“, damit
bestehende Daten ohne Umstellung gelten.

Mit „Weg“ (ab 7.2): Die Einstellungen stehen an den Stationen *Stimme*, *Wörter*, *Format* und
*Text*, alles Übrige auf der Seite *Allgemein*. Das gesprochene Auslösewort für Befehle heißt dort
*Rufwort* (englisch *trigger word*); die alten Seiten sagen bis zu ihrem Wegfall „Safe-Word“. Die
Suche kennt beide Wörter (`fleech/ui/weg/verzeichnis.py`).
