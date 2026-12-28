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
| Text · Stimme · Wörter · Format (Stationen im Band) | Home, Einstellungen (als Seite) | Text · Voice · Words · Format |
| Statistik · Allgemein (Seiten daneben) | Insights, Advanced | Statistics · General |
| Verlauf (die gespeicherten Diktate) | Home, Historie | history |
| Rufwort | Safe-Word, Signalwort | trigger word |
| Halten · Umschalten · Anstupsen (Bedienmodi) | Hold-to-talk, Toggle, Nudge | Hold · Toggle · Nudge |
| „Nicht stören“ (so heißt es in Windows) | Do Not Disturb, DND | Do Not Disturb |
| Vollbild, Spiel | Fullscreen, Gaming | fullscreen, game |
| Benachrichtigung | Toast | notification |
| Wörter pro Minute | WPM | words per minute |

Im Code und in `settings.json` heißen Formate weiter „Profile“, das Rufwort `trigger_word`, damit
bestehende Daten ohne Umstellung gelten.

**Station** ist ein Wort für uns, nicht für die Oberfläche: Das Band zeigt den Weg eines Diktats durch
*Stimme*, *Wörter*, *Format* und *Text*, und jede Einstellung steht dort, wo sie wirkt. Alles Übrige
steht auf *Allgemein*. Wege im Text heißen so, wie man sie geht: „Format → KI“, „Allgemein → Außerdem“.
Eine Seite „Einstellungen“ gibt es nicht mehr; das Wort meint nur noch die Einstellungen selbst.

Wer die alten Namen im Kopf hat, findet mit ihnen weiter ans Ziel: Die Suche kennt sie
(`fleech/ui/weg/verzeichnis.py`), sonst stehen sie nirgends mehr.
