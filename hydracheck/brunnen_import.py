"""Löschbrunnen aus einer selbst ausgefüllten Excel- oder CSV-Datei einlesen (Ersterfassung)."""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import brunnen as bm
from .feueron import DURCHMESSER, LEITUNGSARTEN, MAX_KENNUNG, TYPEN_BRUNNEN, Stammdaten

# (Feld, Spaltenüberschrift in der Vorlage, weitere erkannte Überschriften, Erklärung)
SPALTEN = [
    ("kennung", "Kennung", ("identifikation", "id", "name", "bezeichnung"),
     f"Identifikation in FeuerON, höchstens {MAX_KENNUNG} Zeichen. Leer = Vorschlag nach dem Schema aus den "
     "Einstellungen (braucht die Straße)."),
    ("typ", "Typ", ("art", "brunnentyp"),
     "Einer der FeuerON-Typen (Auswahlliste). Kurzformen wie „Groß Saug“ oder „Klein Pumpe“ werden erkannt. "
     "Leer = " + TYPEN_BRUNNEN[0] + "."),
    ("strasse", "Straße", ("strasse", "str", "str.", "lagebezeichnung"), "Straße oder Lagebezeichnung."),
    ("hausnr", "Hausnummer", ("hausnr", "hausnr.", "nr", "nr."), "Nächstgelegene Hausnummer."),
    ("plz", "PLZ", ("postleitzahl",), ""),
    ("ort", "Ort", ("gemeinde", "stadt"), ""),
    ("ortsteil", "Ortsteil", (), ""),
    ("lat", "Breitengrad", ("breite", "lat", "latitude", "y"), "Dezimalgrad, z. B. 52.123456 (Komma oder Punkt)."),
    ("lon", "Längengrad", ("länge", "laenge", "laengengrad", "lon", "lng", "longitude", "x"),
     "Dezimalgrad, z. B. 10.123456."),
    ("koordinaten", "Koordinaten", ("google-maps-link", "google maps", "link", "maps"),
     "Statt Breiten- und Längengrad: „52.123456, 10.123456“ oder ein langer Google-Maps-Link."),
    ("lage", "Genaue Lage", ("lage", "lagebeschreibung", "beschreibung"), ""),
    ("wasserlieferung", "Wasserlieferung (l/min)", ("wasserlieferung", "l/min", "liter pro minute", "leistung"),
     "Ganze Zahl in l/min."),
    ("leitungsart", "Leitungsart", (), "Druckwasserleitung, Einspeiseleitung oder Saugwasserleitung."),
    ("durchmesser", "Leitungsdurchmesser", ("durchmesser", "dn", "nennweite"),
     "Einer der FeuerON-Werte: " + ", ".join(d for d in DURCHMESSER if d) + " (mm)."),
    ("funktion", "Funktionstüchtig", ("funktion", "funktionsfähig", "in ordnung"), "ja oder nein; leer = ja."),
]
_NAMEN: dict[str, str] = {}
for _feld, _kopf, _weitere, _ in SPALTEN:
    for _n in (_kopf, _feld, *_weitere):
        _NAMEN[re.sub(r"\s+", " ", _n.strip().lower())] = _feld

NAH_M = 25          # näher als so viele Meter -> Hinweis „vielleicht doppelt“


def abstand_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Entfernung zweier Punkte (Dezimalgrad) in Metern (Haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


JA = {"ja", "j", "x", "1", "wahr", "true", "yes", "y"}
NEIN = {"nein", "n", "0", "falsch", "false", "no"}


class ImportFehler(Exception):
    pass


@dataclass
class Zeile:
    nr: int                                  # Zeilennummer in der Datei
    stamm: Stammdaten | None = None          # None = Fehler, wird nicht übernommen
    fehler: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)
    kennung: str = ""                        # wie übernommen bzw. wie in der Datei
    adresse: str = ""


# ---------- Vorlage ----------
def vorlage_schreiben(datei: Path) -> None:
    """Excel-Vorlage mit Überschriften, Auswahllisten und einem Blatt „Hinweise“."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "Löschbrunnen"
    for i, (_, kopf, _, _) in enumerate(SPALTEN, start=1):
        c = ws.cell(row=1, column=i, value=kopf)
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE7F3")
        ws.column_dimensions[c.column_letter].width = max(14, len(kopf) + 4)
    ws.column_dimensions["B"].width = 44
    ws.freeze_panes = "A2"

    # Auswahllisten (stehen auf einem eigenen Blatt, weil die Typen lang sind)
    lst = wb.create_sheet("Listen")
    for zeile, t in enumerate(TYPEN_BRUNNEN, start=1):
        lst.cell(row=zeile, column=1, value=t)
    for zeile, t in enumerate([x for x in LEITUNGSARTEN if x], start=1):
        lst.cell(row=zeile, column=2, value=t)
    for zeile, t in enumerate([x for x in DURCHMESSER if x], start=1):
        lst.cell(row=zeile, column=3, value=t)
    lst.sheet_state = "hidden"
    spalte = {f: i for i, (f, *_r) in enumerate(SPALTEN, start=1)}

    def liste(feld: str, formel: str) -> None:
        dv = DataValidation(type="list", formula1=formel, allow_blank=True, showErrorMessage=False)
        buchst = ws.cell(row=1, column=spalte[feld]).column_letter
        dv.add(f"{buchst}2:{buchst}1000")
        ws.add_data_validation(dv)
    liste("typ", f"=Listen!$A$1:$A${len(TYPEN_BRUNNEN)}")
    liste("leitungsart", f"=Listen!$B$1:$B${len([x for x in LEITUNGSARTEN if x])}")
    liste("durchmesser", f"=Listen!$C$1:$C${len([x for x in DURCHMESSER if x])}")
    liste("funktion", '"ja,nein"')

    h = wb.create_sheet("Hinweise", 1)
    h.column_dimensions["A"].width = 26
    h.column_dimensions["B"].width = 100
    h["A1"] = "Löschbrunnen-Import für HydraCheck"
    h["A1"].font = Font(bold=True, size=12)
    h["A2"] = ("Je Brunnen eine Zeile auf dem Blatt „Löschbrunnen“. Überschriften nicht ändern; nicht benötigte "
               "Spalten dürfen leer bleiben. Auch als CSV (Semikolon oder Komma) möglich.")
    h.merge_cells("A2:B2")
    h["A2"].alignment = Alignment(wrap_text=True)
    for i, (_, kopf, _, erkl) in enumerate(SPALTEN, start=4):
        h.cell(row=i, column=1, value=kopf).font = Font(bold=True)
        h.cell(row=i, column=2, value=erkl or "—").alignment = Alignment(wrap_text=True)
    wb.save(datei)


# ---------- Einlesen ----------
def _zellen_xlsx(datei: Path) -> list[list[str]]:
    from openpyxl import load_workbook
    try:
        wb = load_workbook(datei, read_only=True, data_only=True)
    except Exception as ex:  # noqa: BLE001 – kaputte oder keine Excel-Datei
        raise ImportFehler(f"Excel-Datei lässt sich nicht öffnen ({type(ex).__name__}).") from None
    ws = wb["Löschbrunnen"] if "Löschbrunnen" in wb.sheetnames else wb.worksheets[0]
    zeilen = []
    for r in ws.iter_rows(values_only=True):
        zeilen.append(["" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)) for v in r])
    wb.close()
    return zeilen


def _zellen_csv(datei: Path) -> list[list[str]]:
    roh = datei.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = roh.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    erste = text.splitlines()[0] if text else ""
    trenner = max(";,\t", key=erste.count) if erste else ";"
    return [list(r) for r in csv.reader(text.splitlines(), delimiter=trenner)]


def einlesen(datei: Path) -> tuple[list[tuple[int, dict[str, str]]], list[str]]:
    """Liefert ([(Zeilennummer, {Feld: Wert})], unbekannte Spalten). Löst ImportFehler aus."""
    endung = datei.suffix.lower()
    if endung in (".xlsx", ".xlsm"):
        zellen = _zellen_xlsx(datei)
    elif endung in (".csv", ".txt"):
        try:
            zellen = _zellen_csv(datei)
        except OSError as ex:
            raise ImportFehler(f"Datei lässt sich nicht lesen: {ex}") from None
    else:
        raise ImportFehler("Bitte eine Excel-Datei (.xlsx) oder CSV-Datei (.csv) wählen.")
    # Kopfzeile = erste Zeile mit mindestens zwei erkannten Überschriften
    for kopf_nr, kopf in enumerate(zellen[:10]):
        felder = [_NAMEN.get(re.sub(r"\s+", " ", (k or "").strip().lower())) for k in kopf]
        if sum(f is not None for f in felder) >= 2:
            break
    else:
        raise ImportFehler("Keine passende Kopfzeile gefunden. Bitte die Vorlage verwenden "
                           "(Überschriften wie „Kennung“, „Straße“, „Breitengrad“).")
    unbekannt = [k for k, f in zip(kopf, felder) if k.strip() and f is None]
    daten = []
    for i, z in enumerate(zellen[kopf_nr + 1:], start=kopf_nr + 2):
        werte = {f: (z[j] if j < len(z) else "").strip() for j, f in enumerate(felder) if f}
        if any(werte.values()):
            daten.append((i, werte))
    return daten, unbekannt


def _typ(text: str) -> str | None:
    t = text.strip().lower()
    if not t:
        return TYPEN_BRUNNEN[0]
    for typ in TYPEN_BRUNNEN:
        if t == typ.lower():
            return typ
    groesse = next((g for g in ("groß", "mittel", "klein") if g in t.replace("gross", "groß")), None)
    art = "Saugbetrieb" if "saug" in t else "Tiefenpumpe" if "pumpe" in t else None
    if groesse and art:
        return next(x for x in TYPEN_BRUNNEN if x.lower().startswith(groesse) and x.endswith(art))
    return None


def pruefen(daten: list[tuple[int, dict[str, str]]], vorhandene: list[str], einst: dict,
            lagen: list[tuple[float, float, str]] | None = None) -> list[Zeile]:
    """Prüft jede Zeile wie das Fenster „Neuer Brunnen“ und bildet fehlende Kennungen nach dem Schema.
    lagen: (lat, lon, Kennung) vorhandener Brunnen; näher als NAH_M Meter daran (oder an einer früheren Zeile der
    Datei) gibt einen Hinweis „vielleicht doppelt“."""
    schema = einst.get("schema_brunnen") or bm.SCHEMA_STANDARD
    belegt = list(vorhandene)
    punkte = [(la, lo, f"{k} (schon in der Liste)") for la, lo, k in (lagen or [])]
    erg = []
    for nr, w in daten:
        z = Zeile(nr)
        g = lambda k: w.get(k, "").strip()  # noqa: E731
        typ = _typ(g("typ"))
        if typ is None:
            z.fehler.append(f"Typ „{g('typ')}“ unbekannt")
        elif not g("typ"):
            z.hinweise.append("Typ leer → " + typ.split(" (")[0] + " für Saugbetrieb")
        lat, lon = g("lat"), g("lon")
        if not (lat or lon) and g("koordinaten"):
            k = bm.koordinaten(g("koordinaten"))
            if k:
                lat, lon = k
            else:
                z.fehler.append("keine Koordinaten in „Koordinaten“ erkannt")
        if bool(lat) != bool(lon):
            z.fehler.append("Breiten- und Längengrad nur zusammen")
        elif lat:
            la, lo = bm.zahl(lat), bm.zahl(lon)
            if la is None or lo is None or not (-90 <= la <= 90 and -180 <= lo <= 180):
                z.fehler.append("Koordinaten keine gültigen Dezimalgrad")
            else:
                lat, lon = f"{la:.6f}", f"{lo:.6f}"
                if not (47 <= la <= 55.5 and 5.5 <= lo <= 15.5):
                    z.hinweise.append("Koordinaten außerhalb Deutschlands – vertauscht?")
                nah = [(abstand_m((la, lo), (pla, plo)), name) for pla, plo, name in punkte]
                nah = sorted((m, name) for m, name in nah if m < NAH_M)
                if nah:
                    z.hinweise.append(f"nur {nah[0][0]:.0f} m neben {nah[0][1]} – doppelt?"
                                      + (f" (und {len(nah) - 1} weitere)" if len(nah) > 1 else ""))
                punkte.append((la, lo, f"Zeile {nr}"))
        wl = g("wasserlieferung").replace(" ", "")
        if re.fullmatch(r"\d+[.,]0+", wl):     # „1200,0“
            wl = re.split(r"[.,]", wl)[0]
        if wl and not wl.isdigit():
            z.fehler.append("Wasserlieferung keine ganze Zahl")
        la_art = next((x for x in LEITUNGSARTEN if x.lower() == g("leitungsart").lower()), None)
        if la_art is None:
            z.fehler.append(f"Leitungsart „{g('leitungsart')}“ unbekannt")
        dn = re.sub(r"^dn\s*|\s*mm$", "", g("durchmesser").lower())
        if dn not in DURCHMESSER:
            z.fehler.append(f"Leitungsdurchmesser „{g('durchmesser')}“ nicht in FeuerON wählbar")
        fu = g("funktion").lower()
        if fu and fu not in JA | NEIN:
            z.fehler.append(f"Funktionstüchtig „{g('funktion')}“: bitte ja oder nein")
        kennung = re.sub(r"\s+", " ", g("kennung"))
        if not kennung:
            werte = {"Kürzel": einst.get("kuerzel", ""), "Straße": g("strasse"), "Hausnr": g("hausnr"),
                     "Ort": g("ort"), "Ortsteil": g("ortsteil")}
            kennung = bm.kennung_vorschlag(werte, belegt, schema)
            if kennung:
                z.hinweise.append(f"Kennung vorgeschlagen: {kennung}")
            else:
                z.fehler.append("Kennung leer und kein Vorschlag möglich (Straße fehlt)")
        z.kennung = kennung
        z.adresse = " ".join(x for x in (g("strasse"), g("hausnr"), g("ort") or einst.get("ort", "")) if x)
        if kennung:
            f = bm.kennung_fehler(kennung, belegt)
            if f:
                z.fehler.append(f.replace("gibt es schon.", "gibt es schon (in der Liste oder weiter oben)."))
        if not z.fehler:
            z.stamm = Stammdaten(kennung=kennung, typ=typ, strasse=g("strasse"), hausnr=g("hausnr"),
                                 plz=g("plz") or einst.get("plz", ""), ort=g("ort") or einst.get("ort", ""),
                                 ortsteil=g("ortsteil") or einst.get("ortsteil", ""), lat=lat, lon=lon,
                                 lage=g("lage"), funktion=fu not in NEIN, wasserlieferung=wl,
                                 leitungsart=la_art, durchmesser=dn)
            belegt.append(kennung)
        erg.append(z)
    return erg


def liste_schreiben(brunnen: list[bm.Brunnen], datei: Path, faelligkeit) -> None:
    """Bestands- und Prüfliste als Excel. Die Stammdatenspalten tragen die Überschriften der Importvorlage, die
    Datei lässt sich also wieder einlesen. faelligkeit(b) -> (letzte Prüfung, fällig am, Stufe)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from .faelligkeit import FARBEN, NAMEN

    stamm = [(f, kopf) for f, kopf, *_ in SPALTEN if f != "koordinaten"]
    kopf = [k for _, k in stamm] + ["Karte", "Letzte Prüfung", "Fällig am", "Fälligkeit", "Offene Mängel",
                                    "In FeuerON"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Löschbrunnen"
    ws.append(kopf)
    for z in ws[1]:
        z.font = Font(bold=True)
        z.fill = PatternFill("solid", fgColor="DDE7F3")
        z.alignment = Alignment(vertical="top", wrap_text=True)
    breiten = {"Kennung": 26, "Typ": 40, "Straße": 22, "Genaue Lage": 30, "Offene Mängel": 50, "Fälligkeit": 22}
    for i, k in enumerate(kopf, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = breiten.get(k, max(12, len(k) + 2))

    def zahl(t: str):
        x = bm.zahl(t) if t else None
        if x is None:
            return t or None
        return int(x) if x.is_integer() else x

    for b in brunnen:
        s = b.stamm
        werte = {"kennung": s.kennung, "typ": s.typ, "strasse": s.strasse, "hausnr": s.hausnr, "plz": s.plz,
                 "ort": s.ort, "ortsteil": s.ortsteil, "lat": zahl(s.lat), "lon": zahl(s.lon), "lage": s.lage,
                 "wasserlieferung": zahl(s.wasserlieferung), "leitungsart": s.leitungsart,
                 "durchmesser": zahl(s.durchmesser), "funktion": "ja" if s.funktion else "nein"}
        letzte, faellig, stufe = faelligkeit(b)
        maengel = "\n".join(f"{m.nr}: {m.text} ({m.status}, {m.datum})" for m in b.offene)
        link = f"https://www.google.com/maps?q={s.lat},{s.lon}" if s.lat and s.lon else ""
        ws.append([werte[f] for f, _ in stamm] + ["Karte" if link else None, letzte or None,
                                                  faellig or "nie geprüft", NAMEN.get(stufe, "") or None,
                                                  maengel or None, "ja" if b.fid else "neu"])
        zeile = ws.max_row
        for z in ws[zeile]:
            if z.data_type == "f":          # Freitext wie „=defekt“ nicht als Formel auswerten
                z.data_type = "s"
            z.alignment = Alignment(vertical="top", wrap_text=True)
            if stufe in FARBEN:
                z.fill = PatternFill("solid", fgColor=FARBEN[stufe].lstrip("#").upper())
        if link:
            z = ws.cell(zeile, len(stamm) + 1)
            z.hyperlink = link
            z.font = Font(color="0563C1", underline="single")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(datei)
