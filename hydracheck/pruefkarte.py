"""Lesen und Ausfüllen der Hydranten-Prüfkarten (PDF-Formulare des Netzbetreibers)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, TextStringObject

MAENGEL = [
    "01 - Beschilderung mangelhaft / fehlt",
    "02 - Schilderpfahl mangelhaft / fehlt",
    "03 - Zugang versperrt",
    "04 - Hydrant ist zugewachsen",
    "05 - Hydrantenkappe nicht auffindbar",
    "06 - Hydrantenkappe lässt sich nicht öffnen",
    "07 - Hydrantenkappe- / Steg- / Bolzen defekt",
    "08 - Staubdeckel fehlt / defekt",
    "09 - Klaue fehlt / defekt",
    "10 - Vierkant fehlt / defekt",
    "11 - Hydrant liegt zu tief in der Hydrantenkappe",
    "12 - Hydrantenkappe zu hoch / tief",
    "13 - Standrohr lässt sich nicht aufsetzen",
    "14 - Hydrant lässt sich nicht öffnen / gibt kein Wasser",
    "15 - Hydrant entleert nicht",
    "16 - UH schließt nicht",
    "17 - UH sonstige Mängel lt. Bemerkung",
    "18 - Planwerk nicht korrekt / GIS Sachdaten falsch",
]


# Kennung des Mangels im Feldnamen (DEF_REGISTERED_<Kennung>_<Auftrag>) -> Index in MAENGEL
MANGEL_KENNUNG = {
    "217044517": 0, "900839478": 1, "217044576": 2, "911008997": 3, "911327048": 4,
    "217044642": 5, "217044660": 6, "217590218": 7, "217044694": 8, "217044677": 9,
    "217044711": 10, "217044728": 11, "217044745": 12, "217044762": 13, "217590235": 14,
    "225233913": 15, "225233915": 16, "314056916": 17,
}


@dataclass
class Hydrant:
    datei: Path
    id: str = ""
    gemeinde: str = ""
    strasse: str = ""
    nummer: str = ""
    bemerkung: str = ""          # z. B. "FFW-Musterdorf 02 UH-123-045"
    letzte_pruefung: str = ""
    maengel_felder: dict[int, tuple[str, str]] = field(default_factory=dict)  # Index -> (Checkbox, Memo)
    feld_durchgefuehrt: str = ""
    feld_nicht_durchgefuehrt: str = ""
    feld_ok_ja: str = ""
    feld_ok_nein: str = ""
    feld_ergebnis_datum: str = ""

    @property
    def anzeige(self) -> str:
        return f"{self.gemeinde} – {self.strasse} {self.nummer}"

    @property
    def name_ohne_ort(self) -> str:
        """Dateiname der Karte ohne Endung und ohne vorangestellten Ort (Gemeinde)."""
        stamm = self.datei.stem
        praefix = self.gemeinde.replace(" ", "_") + "_"
        if self.gemeinde and stamm.startswith(praefix):
            return stamm[len(praefix):]
        return stamm

    def bildname(self, nr: int, endung: str) -> str:
        return f"{self.name_ohne_ort}_{nr}{endung.lower()}"


def _wert_nach(zeilen: list[str], label: str) -> str:
    for i, z in enumerate(zeilen):
        if z == label and i + 1 < len(zeilen):
            return zeilen[i + 1]
    return ""


def lese_karte(pfad: Path) -> Hydrant:
    reader = PdfReader(str(pfad))
    h = Hydrant(datei=pfad)

    zeilen = [z.strip() for z in (reader.pages[0].extract_text() or "").splitlines() if z.strip()]
    h.id = _wert_nach(zeilen, "ID")
    h.gemeinde = _wert_nach(zeilen, "Gemeinde")
    h.strasse = _wert_nach(zeilen, "Straße")
    h.nummer = _wert_nach(zeilen, "Nummer")
    h.bemerkung = _wert_nach(zeilen, "Bemerkung")
    h.letzte_pruefung = _wert_nach(zeilen, "letzte Prüfung am")

    # Fallback über Dateinamen: <Gemeinde>_<Straße>_Hydrant_Nr_<Nr>_...
    m = re.match(r"(.+?)_(.+)_Hydrant_Nr_(\w+)_", pfad.name)
    if m:
        h.gemeinde = h.gemeinde or m.group(1).replace("_", " ")
        h.strasse = h.strasse or m.group(2).replace("_", " ")
        h.nummer = h.nummer or m.group(3)

    # Formularfelder ermitteln. Nicht jede Karte enthält alle 18 Mängel.
    checkboxen, memos, unbekannt = [], {}, []
    for seite in reader.pages:
        for annot in seite.get("/Annots") or []:
            a = annot.get_object()
            name = a.get("/T")
            if not name:
                continue
            name = str(name)
            if name.startswith("DEF_REGISTERED_"):
                checkboxen.append(name)
            elif name.startswith("DEF_MEMO_"):
                memos[name[len("DEF_MEMO_"):]] = name
            elif name.startswith("ACT_DONE_"):
                h.feld_durchgefuehrt = name
            elif name.startswith("ACT_NOTDONE_"):
                h.feld_nicht_durchgefuehrt = name
            elif name.startswith("RESULT_YES_"):
                h.feld_ok_ja = name
            elif name.startswith("RESULT_NO_"):
                h.feld_ok_nein = name
            elif name.startswith("RESULT_"):
                h.feld_ergebnis_datum = name
    for name in checkboxen:
        rest = name[len("DEF_REGISTERED_"):]
        idx = MANGEL_KENNUNG.get(rest.split("_")[0])
        if idx is None:
            unbekannt.append(name)
        else:
            h.maengel_felder[idx] = (name, memos.get(rest, ""))

    if unbekannt:
        raise ValueError(f"unbekannte Mängelfelder: {', '.join(unbekannt)}")
    if not h.maengel_felder:
        raise ValueError("keine Mängelfelder gefunden")
    if not all([h.feld_durchgefuehrt, h.feld_nicht_durchgefuehrt, h.feld_ok_ja, h.feld_ok_nein,
                h.feld_ergebnis_datum]):
        raise ValueError(f"{pfad.name}: Abschlussfelder nicht gefunden")
    return h


def fuelle_karte(
    h: Hydrant,
    ziel: Path,
    maengel: dict[int, str],
    datum: str,
    bearbeiter: str,
    dauer: str,
    bemerkung: str = "",
    durchgefuehrt: bool = True,
    in_ordnung: bool | None = None,
) -> None:
    """maengel: Index 0..17 -> Bemerkung (leer erlaubt).
    in_ordnung: None = aus Mängeln ableiten (keine Mängel -> Ja). Bei nicht durchgeführter
    Prüfung bleibt „Hydrant in Ordnung“ leer."""
    if in_ordnung is None:
        in_ordnung = not maengel
    werte_text: dict[str, str] = {
        h.feld_ergebnis_datum: datum,
        "TASK_DONEDATE": datum,
        "TASK_DONEBY": bearbeiter,
        "TASK_DURATION": dauer,
        "TASK_MEMO": bemerkung,
    }
    an: set[str] = {h.feld_durchgefuehrt if durchgefuehrt else h.feld_nicht_durchgefuehrt}
    if durchgefuehrt:
        an.add(h.feld_ok_ja if in_ordnung else h.feld_ok_nein)
    for idx, text in maengel.items():
        if idx not in h.maengel_felder:
            raise ValueError(f"Mangel {MAENGEL[idx][:2]} ist auf dieser Karte nicht vorhanden")
        box, memo = h.maengel_felder[idx]
        an.add(box)
        if memo and text:
            werte_text[memo] = text

    werte_text = {k: v for k, v in werte_text.items() if k}

    writer = PdfWriter(clone_from=str(h.datei))
    for seite in writer.pages:
        for annot in seite.get("/Annots") or []:
            a = annot.get_object()
            name = str(a.get("/T", ""))
            if name in werte_text:
                # Formularschrift (Arial Identity-H) kann pypdf nicht kodieren -> Helvetica (mit Umlauten)
                a[NameObject("/DA")] = TextStringObject("/Helv 8 Tf 0 g")
            if a.get("/FT") == "/Btn" and (name.startswith(("DEF_REGISTERED_", "ACT_", "RESULT_YES_", "RESULT_NO_"))):
                status = NameObject("/Yes" if name in an else "/Off")
                a[NameObject("/V")] = status
                a[NameObject("/AS")] = status
        writer.update_page_form_field_values(seite, werte_text, auto_regenerate=False)
    writer.set_need_appearances_writer(True)

    ziel.parent.mkdir(parents=True, exist_ok=True)
    with open(ziel, "wb") as f:
        writer.write(f)
