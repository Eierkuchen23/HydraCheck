"""Löschbrunnen: Datenmodell, lokale Speicherung und Hilfsfunktionen (ohne Oberfläche)."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .feueron import ERLEDIGT, MAX_KENNUNG, Mangel, Stammdaten

PRUEFPUNKTE = ["Schild", "Bügel", "Verschluss"]
ZUSTAENDE = ["in Ordnung", "beschädigt", "fehlt"]
BESTAETIGT, ERLEDIGEN = "bestätigt", "erledigt"
WASSER = {"ja": "", "schlecht": "liefert nur sehr schlecht Wasser", "nein": "liefert kein Wasser"}


@dataclass
class Pruefung:
    aktiv: bool = False
    punkte: dict = field(default_factory=lambda: {p: ZUSTAENDE[0] for p in PRUEFPUNKTE})
    wasser: str = "ja"         # ja / schlecht / nein
    druck5: str = ""           # Eingangsdruck bei 5 bar Ausgangsdruck
    druck8: str = ""           # Eingangsdruck bei 8 bar Ausgangsdruck
    weitere: str = ""          # weitere Mängel, eine Zeile je Mangel
    bemerkung: str = ""
    ok: bool | None = None     # None = automatisch
    aktionen: dict = field(default_factory=dict)   # Mangel-Nr. -> BESTAETIGT / ERLEDIGEN

    def neue_maengel(self) -> list[str]:
        res = [f"{p} {z}" for p, z in self.punkte.items() if z != ZUSTAENDE[0]]
        if WASSER.get(self.wasser):
            res.append(WASSER[self.wasser])
        res += [z.strip() for z in self.weitere.splitlines() if z.strip()]
        return res


@dataclass
class Brunnen:
    stamm: Stammdaten
    fid: str | None = None              # FeuerON-ID; None = noch nicht in FeuerON
    kennung_feueron: str = ""           # Kennung, wie sie zuletzt in FeuerON stand
    letzte_pruefung: str = ""
    maengel: list[Mangel] = field(default_factory=list)   # alle, auch erledigte
    geaendert: bool = False             # Stammdaten lokal geändert
    pruefung: Pruefung = field(default_factory=Pruefung)
    bild: str = ""                      # Bilddatei, die als Stammdaten-„Bild“ hochgeladen werden soll
    bild_feueron: bool | None = None    # hat der Brunnen in FeuerON schon ein Bild? None = unbekannt

    @property
    def offene(self) -> list[Mangel]:
        return [m for m in self.maengel if m.status != ERLEDIGT]

    def bestaetigte(self) -> list[Mangel]:
        return [m for m in self.offene if self.pruefung.aktionen.get(m.nr) == BESTAETIGT]

    def bestanden(self) -> bool:
        p = self.pruefung
        if p.ok is not None:
            return p.ok
        return p.wasser == "ja"   # nur nicht nutzbar, wenn er kein oder nur sehr schlecht Wasser liefert

    def naechste_mangelnummern(self, anzahl: int) -> list[str]:
        """Fortlaufend je Brunnen: höchste vorhandene Nummer + 1 (auch erledigte zählen)."""
        hoechste = max((int(m.nr) for m in self.maengel if m.nr.strip().isdigit()), default=0)
        return [str(hoechste + i) for i in range(1, anzahl + 1)]

    def bild_text(self) -> str:
        if self.fid is None:
            return "kein Bild in FeuerON (Brunnen neu)"
        return {True: "Bild in FeuerON vorhanden", False: "kein Bild in FeuerON",
                None: "Bild in FeuerON unbekannt (neu laden)"}[self.bild_feueron]

    def lage(self) -> str:
        s = self.stamm
        return " ".join(x for x in (s.strasse, s.hausnr) if x) or s.lage.split("\n")[0]

    def status(self) -> str:
        teile = []
        if self.fid is None:
            teile.append("neu")
        elif self.geaendert:
            teile.append("geändert")
        if self.bild:
            teile.append("neues Bild")
        if self.pruefung.aktiv:
            teile.append("in Ordnung" if self.bestanden() else "nicht in Ordnung")
        return ", ".join(teile)

    def offen_fuer_feueron(self) -> bool:
        return self.fid is None or self.geaendert or self.pruefung.aktiv or bool(self.bild)


# ---------- Speicherung ----------
def _brunnen_aus(d: dict) -> Brunnen:
    p = dict(d.get("pruefung") or {})
    if isinstance(p.get("wasser"), bool):   # ältere Dateien
        p["wasser"] = "ja" if p["wasser"] else "nein"
    return Brunnen(
        stamm=Stammdaten(**d["stamm"]), fid=d.get("fid"), kennung_feueron=d.get("kennung_feueron", ""),
        letzte_pruefung=d.get("letzte_pruefung", ""), maengel=[Mangel(**m) for m in d.get("maengel", [])],
        geaendert=d.get("geaendert", False), pruefung=Pruefung(**p), bild=d.get("bild", ""),
        bild_feueron=d.get("bild_feueron"))


def lade(datei: Path) -> list[Brunnen]:
    try:
        return [_brunnen_aus(d) for d in json.loads(datei.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def speichere(datei: Path, brunnen: list[Brunnen]) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(b) for b in brunnen], ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(datei)


def zusammenfuehren(lokal: list[Brunnen], geladen: list[tuple]) -> list[Brunnen]:
    """Neu aus FeuerON geladene Daten (ID, Stammdaten, letzte Prüfung, Mängel, Bild vorhanden);
    lokale Änderungen, offene Prüfungen und neue Brunnen bleiben erhalten."""
    alt = {b.fid: b for b in lokal if b.fid}
    res = []
    for fid, stamm, letzte, maengel, *rest in geladen:
        b = Brunnen(stamm=stamm, fid=fid, kennung_feueron=stamm.kennung, letzte_pruefung=letzte, maengel=maengel,
                    bild_feueron=rest[0] if rest else None)
        a = alt.get(fid)
        if a:
            if a.geaendert:
                b.stamm, b.geaendert = a.stamm, True
            b.pruefung, b.bild = a.pruefung, a.bild
            offen = {m.nr for m in b.offene}
            b.pruefung.aktionen = {nr: v for nr, v in b.pruefung.aktionen.items() if nr in offen}
        res.append(b)
    res += [b for b in lokal if b.fid is None]
    return sorted(res, key=lambda b: b.stamm.kennung.lower())


# ---------- Hilfsfunktionen ----------
def norm_kennung(k: str) -> str:
    return re.sub(r"\s+", " ", k.strip()).lower()


SCHEMA_STANDARD = "LB-{Kürzel}-{Straße}-{Nr}"
PLATZHALTER = ("Kürzel", "Straße", "Hausnr", "Ort", "Ortsteil", "Nr")
_FELD = re.compile(r"\{([^{}]*)\}")
_NR = "\x00"   # Markierung für die laufende Nummer beim Bilden des Suchmusters


def schema_fehler(schema: str) -> str:
    """Leer = Schema gültig. Genau ein {Nr} ist Pflicht, damit Vorschläge eindeutig sind."""
    s = (schema or "").strip()
    if not s:
        return "Bitte ein Schema eingeben."
    if re.sub(_FELD, "", s).count("{") or re.sub(_FELD, "", s).count("}"):
        return "Geschweifte Klammern bitte nur um Platzhalter, z. B. {Straße}."
    unbekannt = [f for f in _FELD.findall(s) if f not in PLATZHALTER]
    if unbekannt:
        return f"Unbekannter Platzhalter {{{unbekannt[0]}}}. Möglich: " + ", ".join(f"{{{p}}}" for p in PLATZHALTER)
    if _FELD.findall(s).count("Nr") != 1:
        return "Das Schema braucht genau einmal {Nr} (laufende Nummer)."
    return ""


def _fuelle(schema: str, werte: dict[str, str], nr: str) -> str:
    werte = {k: re.sub(r"\s+", " ", (v or "").strip()) for k, v in werte.items()}
    text = _FELD.sub(lambda m: nr if m.group(1) == "Nr" else werte.get(m.group(1), ""), schema.strip())
    # leere Platzhalter hinterlassen doppelte oder randständige Trennzeichen: „LB--Weg-01“ → „LB-Weg-01“
    text = re.sub(r"([-_./ ])\1+", r"\1", text)
    return text.strip("-_./ ")


def kennung_vorschlag(werte: dict[str, str], vorhandene: list[str], schema: str = SCHEMA_STANDARD) -> str:
    """Kennung nach Schema; {Nr} = höchste vorhandene Nummer mit sonst gleicher Kennung + 1, zweistellig.
    werte: Kürzel, Straße, Hausnr, Ort, Ortsteil. Leer, wenn das Schema eine fehlende Angabe braucht."""
    schema = schema or SCHEMA_STANDARD
    if schema_fehler(schema):
        return ""
    if "{Straße}" in schema and not (werte.get("Straße") or "").strip():
        return ""
    muster = re.compile("^" + re.escape(_fuelle(schema, werte, _NR)).replace(re.escape(_NR), r"(\d+)") + "$", re.I)
    nummern = [int(m.group(1)) for k in vorhandene if (m := muster.match(re.sub(r"\s+", " ", k.strip())))]
    return _fuelle(schema, werte, f"{max(nummern, default=0) + 1:02d}")


def schema_beispiel(schema: str, kuerzel: str = "", ort: str = "", ortsteil: str = "") -> str:
    return _fuelle(schema or SCHEMA_STANDARD, {"Kürzel": kuerzel, "Straße": "Schulstraße", "Hausnr": "13",
                                                "Ort": ort or "Musterdorf", "Ortsteil": ortsteil}, "01")


def kennung_fehler(kennung: str, andere: list[str]) -> str:
    k = kennung.strip()
    if not k:
        return "Bitte eine Identifikation eingeben."
    if len(k) > MAX_KENNUNG:
        return f"Die Identifikation hat {len(k)} Zeichen, FeuerON erlaubt höchstens {MAX_KENNUNG}. Bitte kürzen (z. B. „Str.“)."
    if norm_kennung(k) in {norm_kennung(a) for a in andere}:
        return f"„{k}“ gibt es schon."
    return ""


_KOORD = [
    re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)"),          # genauer Pin
    re.compile(r"[?&](?:q|query|ll|destination|center)=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)"),
    re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),             # Kartenmitte
    re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)\s*$"),   # „52.56, 10.05“
]


def koordinaten(text: str) -> tuple[str, str] | None:
    """Breiten- und Längengrad aus einem Google-Maps-Link oder „Breite, Länge“."""
    text = (text or "").replace("%2C", ",").strip()
    for m in (r.search(text) for r in _KOORD):
        if m:
            lat, lon = float(m.group(1)), float(m.group(2))
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return f"{lat:.6f}", f"{lon:.6f}"
    return None


def zahl(text: str) -> float | None:
    """Dezimalzahl mit Komma oder Punkt, auch negativ (z. B. „-0,4“)."""
    t = (text or "").strip().replace(",", ".")
    try:
        return float(t) if t else None
    except ValueError:
        return None


def wert_text(text: str) -> str:
    """Zahl für FeuerON mit Dezimalkomma."""
    z = zahl(text)
    return "" if z is None else f"{z:g}".replace(".", ",")
