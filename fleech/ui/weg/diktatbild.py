"""Was das Band über ein Diktat zeigt: je Station eine kurze Angabe und die Spur.

Ohne Qt. Alles kommt aus dem, was der Verlauf ohnehin gespeichert hat; was fehlt, wird
weggelassen und nicht geschätzt.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ...i18n import tr
from ...profiles import anzeigename
from ...wortvergleich import vergleiche
from ..pages.anzeigetext import dauer, formatname, ganzzahl

PEGEL = 96               # so fein wird die Aufnahme gemessen; das Band fasst zusammen


@dataclass(frozen=True)
class Diktatbild:
    laenge: str = ""                 # „14 Sekunden“
    laenge_kurz: str = ""            # „14 s“
    pegel: tuple = ()                # 0 bis 1; leer = keine Aufnahme aufgehoben
    gehoert: list = field(default_factory=list)      # (Wort, gestrichen?)
    woerter: str = ""                # „28 gehört, 6 gestrichen“
    woerter_kurz: str = ""           # „28 gehört“
    format: str = ""
    text: str = ""
    app: str = ""


def pegel(audio, n: int = PEGEL) -> tuple:
    """Lautstärke in `n` gleich langen Stücken, 0 bis 1 gegen die lauteste Stelle.

    Gemessen wird gegen das 95. Perzentil: Ein einzelner Knacks machte sonst alles
    andere flach. Eine Aufnahme ohne Ton bleibt bei null statt Rauschen aufzublasen."""
    audio = np.asarray(audio, dtype=np.float32).ravel()
    if audio.size < n:
        return ()
    stuecke = audio[:audio.size // n * n].reshape(n, -1)
    laut = np.sqrt(np.mean(stuecke * stuecke, axis=1))
    bezug = float(np.percentile(laut, 95))
    if bezug < 1e-4:
        return (0.0,) * n
    return tuple(float(x) for x in np.clip(laut / bezug, 0.0, 1.0) ** 0.7)


def _laenge(sekunden: float) -> tuple[str, str]:
    s = round(float(sekunden or 0))
    if s <= 0:
        return "", ""
    if s < 60:
        return (tr("1 Sekunde") if s == 1 else tr("{n} Sekunden", n=s)), tr("{n} s", n=s)
    return tr("{zeit} Minuten", zeit=dauer(s)), dauer(s)


def app_name(prozess: str) -> str:
    """„thunderbird.exe“ → „Thunderbird“. Wer sich selbst groß schreibt, bleibt so."""
    name = (prozess or "").strip()
    name = name[:-4] if name.lower().endswith(".exe") else name
    return name[:1].upper() + name[1:]


def bild(eintrag: dict | None, roh: str = "", ton=None) -> Diktatbild:
    if not eintrag:
        return Diktatbild()
    text = str(eintrag.get("cleaned") or "")
    v = vergleiche(roh, text)
    lang, kurz = _laenge(eintrag.get("audio_seconds") or 0)
    n = len(v.gehoert)
    gehoert = tr("{n} gehört", n=ganzzahl(n)) if n else ""
    return Diktatbild(
        laenge=lang, laenge_kurz=kurz,
        pegel=pegel(ton) if ton is not None else (),
        gehoert=v.gehoert,
        woerter=(tr("{n} gehört, {weg} gestrichen", n=ganzzahl(n), weg=ganzzahl(v.gestrichen))
                 if v.gestrichen else gehoert),
        woerter_kurz=gehoert,
        format=(anzeigename(str(eintrag.get("profile") or "")) or formatname(eintrag)
                or tr("ohne Format")),
        text=text, app=app_name(str(eintrag.get("app") or "")))
