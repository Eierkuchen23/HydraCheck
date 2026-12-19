"""Hydranten ohne CUN-Prüfkarte: lokal erfassen und als Excel-Liste (mit Fotos) für den Netzbetreiber ausgeben."""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .pruefkarte import MAENGEL

ARTEN = ["Unterflurhydrant", "Überflurhydrant", "unbekannt"]
DURCHMESSER = ["DN 50", "DN 65", "DN 80", "DN 100", "DN 125", "DN 150", "DN 200", "unbekannt"]


@dataclass
class FehlenderHydrant:
    nr: int                      # laufende Nummer, wird nie neu vergeben
    datum: str = ""              # TT.MM.JJJJ
    erfasst_durch: str = ""
    ort: str = ""
    ortsteil: str = ""
    strasse: str = ""
    hausnr: str = ""
    lage: str = ""
    lat: str = ""
    lon: str = ""
    art: str = ARTEN[0]
    dn: str = "unbekannt"
    schild: str = ""             # Angaben/Nummer vom Hinweisschild, falls vorhanden
    maengel: list[int] = field(default_factory=list)   # Indizes in MAENGEL
    bemerkung: str = ""
    bilder: list[str] = field(default_factory=list)    # Pfade der Originalfotos

    @property
    def adresse(self) -> str:
        return " ".join(t for t in (self.strasse, self.hausnr) if t) or self.lage.split("\n")[0]

    def maengel_text(self) -> str:
        return "; ".join(MAENGEL[i] for i in sorted(self.maengel) if 0 <= i < len(MAENGEL)) or "keine"

    def maps_link(self) -> str:
        return f"https://www.google.com/maps?q={self.lat},{self.lon}" if self.lat and self.lon else ""

    def bildname(self, i: int, endung: str) -> str:
        teil = re.sub(r"[^\wÄÖÜäöüß-]+", "_", self.adresse).strip("_")[:40] or "ohne_Adresse"
        return f"Fehlender_Hydrant_{self.nr:02d}_{teil}_{i}{endung.lower()}"


def lade(datei: Path) -> tuple[list[FehlenderHydrant], int]:
    """Liste und zuletzt vergebene Nummer."""
    if not datei.exists():
        return [], 0
    namen = {f.name for f in fields(FehlenderHydrant)}
    daten = json.loads(datei.read_text(encoding="utf-8"))
    liste = [FehlenderHydrant(**{k: v for k, v in d.items() if k in namen}) for d in daten.get("hydranten", [])]
    return liste, max([int(daten.get("letzte_nr", 0))] + [h.nr for h in liste])


def speichere(datei: Path, liste: list[FehlenderHydrant], letzte_nr: int) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_suffix(".tmp")
    daten = {"letzte_nr": letzte_nr, "hydranten": [asdict(h) for h in sorted(liste, key=lambda x: x.nr)]}
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(datei)


SPALTEN = [  # Überschrift, Breite
    ("Lfd. Nr.", 8), ("Erfasst am", 12), ("Erfasst durch", 22), ("Ort", 16), ("Ortsteil", 16), ("Straße", 24),
    ("Hausnr.", 8), ("Lagebeschreibung", 36), ("Breitengrad", 12), ("Längengrad", 12), ("Google Maps", 14),
    ("Art", 18), ("Nennweite", 11), ("Angaben Hinweisschild", 22), ("Mängel", 50), ("Bemerkung", 40),
    ("Fotos", 50),
]


def excel_schreiben(liste: list[FehlenderHydrant], datei: Path) -> list[str]:
    """Schreibt die Excel-Liste und kopiert die Fotos in denselben Ordner. Rückgabe: Fotos, die fehlten."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    ordner = datei.parent
    ordner.mkdir(parents=True, exist_ok=True)
    fehlend: list[str] = []
    wb = Workbook()
    ws = wb.active
    ws.title = "Fehlende Hydranten"
    ws.append([s for s, _ in SPALTEN])
    for zelle in ws[1]:
        zelle.font = Font(bold=True)
        zelle.fill = PatternFill("solid", fgColor="DDDDDD")
        zelle.alignment = Alignment(vertical="top", wrap_text=True)
    for sp, (_, breite) in enumerate(SPALTEN, start=1):
        ws.column_dimensions[ws.cell(1, sp).column_letter].width = breite

    for h in sorted(liste, key=lambda x: x.nr):
        fotos = []
        for i, quelle in enumerate(h.bilder, start=1):
            q = Path(quelle)
            if not q.is_file():
                fehlend.append(quelle)
                continue
            ziel = ordner / h.bildname(i, q.suffix)
            if q.resolve() != ziel.resolve():
                shutil.copy2(q, ziel)
            fotos.append(ziel.name)
        ws.append([h.nr, h.datum, h.erfasst_durch, h.ort, h.ortsteil, h.strasse, h.hausnr, h.lage,
                   _zahl(h.lat), _zahl(h.lon), "Karte" if h.maps_link() else "", h.art, h.dn, h.schild,
                   h.maengel_text(), h.bemerkung, ", ".join(fotos)])
        zeile = ws.max_row
        for zelle in ws[zeile]:   # Freitext wie „=defekt“ nicht als Formel auswerten
            if zelle.data_type == "f":
                zelle.data_type = "s"
        if h.maps_link():
            z = ws.cell(zeile, 11)
            z.hyperlink = h.maps_link()
            z.font = Font(color="0563C1", underline="single")
        for zelle in ws[zeile]:
            zelle.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(datei)
    return fehlend


def _zahl(text: str):
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return text
