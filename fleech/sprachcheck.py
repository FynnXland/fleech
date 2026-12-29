"""Ist ein Diktat englisch, obwohl Deutsch eingestellt ist?

Whisper schreibt englische Saetze auch bei deutscher Einstellung englisch auf. Mit dem
deutschen Prompt uebersetzten beide lokalen Modelle Teile davon („and then merge it" →
„und dann merge it", gemessen 2026-12-29), mit dem englischen nicht.
"""

from __future__ import annotations

# Zum Erkennen eines englischen Diktats reichen Woerter, die es im Deutschen nicht gibt
# („also", „so", „die", „was", „war", „an", „in" stehen in beiden Sprachen).
_NUR_ENGLISCH = frozenset("""
the and or of to is it that this these those for are were with you your we they he she
his her them there what when who how why can could would should will has have had been
be do does did don't it's i'm we're let's not if then because from at by our their
i my me but please just think need want
""".split())
_NUR_DEUTSCH = frozenset("""
der das den dem des ein eine einen einem einer und oder aber dass wenn weil ich du er sie
es wir ihr mir dir ist sind habe haben wird werden nicht kein auch noch schon mit von zu
bei nach aus auf für wie dann hier sehr nur mal doch bitte kann muss soll im am zum zur
""".split())


def ueberwiegend_englisch(text: str) -> bool:
    """Ist dieser Text ein englischer Satz und nicht ein deutscher mit englischen
    Woertern? Im Zweifel nein: Ein deutscher Satz braucht den deutschen Prompt."""
    woerter = [w.strip(".,!?;:„“”\"'()…").lower().replace("’", "'") for w in (text or "").split()]
    woerter = [w for w in woerter if w]
    if len(woerter) < 4:
        return False
    englisch = sum(w in _NUR_ENGLISCH for w in woerter)
    deutsch = sum(w in _NUR_DEUTSCH for w in woerter)
    return englisch >= 2 and englisch >= 0.2 * len(woerter) and englisch >= 6 * deutsch
