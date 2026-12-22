"""Kleine Karte (OpenStreetMap) zum Wählen einer Koordinate per Klick – nur tkinter, keine Zusatzpakete.

Hält die Nutzungsregeln der OSM-Kachelserver ein (operations.osmfoundation.org/policies/tiles):
eigene Programmkennung im User-Agent, kein Referer, sichtbarer Quellenhinweis, Zwischenspeicher
(mindestens 7 Tage, danach bedingte Abfrage), nur die gerade sichtbaren Kacheln, kein Vorausladen.
"""
from __future__ import annotations

import base64
import json
import math
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from email.utils import formatdate
from pathlib import Path
from tkinter import ttk

from . import __version__, hilfe

KACHEL_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
USER_AGENT = f"HydraCheck/{__version__} (+https://github.com/Eierkuchen23/HydraCheck)"
QUELLE = "© OpenStreetMap-Mitwirkende"
QUELLE_URL = "https://www.openstreetmap.org/copyright"
GROESSE = 256
MIN_ZOOM, MAX_ZOOM = 5, 19
MIN_ALTER_S = 7 * 24 * 3600          # Kacheln mindestens 7 Tage aus dem Speicher nehmen
DEUTSCHLAND = (51.16, 10.45, 6)      # Mitte und Zoom, wenn sonst nichts bekannt ist
WORKER = 2                           # gleichzeitige Downloads (bewusst wenige)

if sys.platform == "win32" and os.environ.get("APPDATA"):
    _BASIS = Path(os.environ["APPDATA"])
else:
    _BASIS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
SPEICHER = _BASIS / "HydraCheck" / "kacheln"

# ---------- Wasserentnahmestellen aus OpenStreetMap (Overpass) ----------
# overpass-api.de ist für Programme nicht gedacht; dresel.systems ist frei, verlangt eine Programmkennung
# und höchstens 4 gleichzeitige Abfragen (wiki.openstreetmap.org/wiki/Overpass_API). Wir stellen nur eine.
OVERPASS_URL = "https://ovp.dresel.systems/api/interpreter"
WASSER_SPEICHER = _BASIS / "HydraCheck" / "wasserstellen"
WASSER_ZELLE_Z = 14          # Abruf in Zellen von der Größe einer Kachel auf Zoom 14 (ca. 1,5 × 2,4 km)
WASSER_AB_ZOOM = 14          # darunter keine Abfrage (zu viele Punkte)
WASSER_MAX_ZELLEN = 12       # höchstens so viele Zellen je Abfrage
EIGEN_FARBE = "#e66100"   # schon erfasste eigene Brunnen bzw. fehlende Hydranten (Quadrat)
ARTEN = {   # Art: (Farbe, Beschriftung in der Legende)
    "brunnen": ("#1c71d8", "Löschbrunnen"),
    "hydrant": ("#c01c28", "Hydrant"),
    "saugstelle": ("#813d9c", "Saugstelle"),
    "behaelter": ("#26a269", "Behälter/Zisterne"),
    "teich": ("#1a8a8a", "Löschteich"),
}
_HYDRANTTYP = {"underground": "Unterflurhydrant", "pillar": "Überflurhydrant", "wall": "Wandhydrant",
               "pipe": "Saugrohr"}


def wasser_art(tags: dict) -> tuple[str, str]:
    """(Art-Schlüssel, Beschreibung) eines OSM-Objekts mit emergency=…"""
    e = tags.get("emergency", "")
    if e == "fire_hydrant":
        typ = tags.get("fire_hydrant:type", "")
        if typ == "pipe" and (tags.get("water_source") == "groundwater"
                              or tags.get("fire_hydrant:pressure") == "suction"):
            return "brunnen", "Löschbrunnen"
        return "hydrant", _HYDRANTTYP.get(typ, "Hydrant")
    if e == "suction_point":
        return "saugstelle", "Saugstelle"
    if e == "water_tank":
        return "behaelter", "Löschwasserbehälter"
    return "teich", "Löschteich"


def _wasser_text(tags: dict, art_text: str) -> str:
    teile = [art_text]
    for k in ("ref", "name"):
        if tags.get(k):
            teile.append(tags[k])
    for k, einheit in (("fire_hydrant:diameter", "DN "), ("water_tank:volume", ""), ("couplings:type", "")):
        if tags.get(k):
            teile.append(f"{einheit}{tags[k]}")
    return " · ".join(teile)


def zelle_grenzen(x: int, y: int) -> tuple[float, float, float, float]:
    """(Süd, West, Nord, Ost) einer Zelle."""
    n, w = nach_grad(x * GROESSE, y * GROESSE, WASSER_ZELLE_Z)
    s, o = nach_grad((x + 1) * GROESSE, (y + 1) * GROESSE, WASSER_ZELLE_Z)
    return s, w, n, o


def _zelle_datei(x: int, y: int) -> Path:
    return WASSER_SPEICHER / f"{x}_{y}.json"


def wasser_aus_speicher(x: int, y: int) -> list[dict] | None:
    p = _zelle_datei(x, y)
    try:
        if time.time() - p.stat().st_mtime < MIN_ALTER_S:
            return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return None


def wasser_abrufen(zellen: list[tuple[int, int]]) -> dict[tuple[int, int], list[dict]]:
    """Fragt die Wasserentnahmestellen für die Zellen (ein Rechteck darum) ab und verteilt sie auf die Zellen.
    Löst OSError bei Netz- oder Serverfehlern aus."""
    gr = [zelle_grenzen(*z) for z in zellen]
    sued, west = min(g[0] for g in gr), min(g[1] for g in gr)
    nord, ost = max(g[2] for g in gr), max(g[3] for g in gr)
    abfrage = ('[out:json][timeout:25];'
               f'nwr["emergency"~"^(fire_hydrant|suction_point|water_tank|fire_water_pond)$"]'
               f'({sued:.6f},{west:.6f},{nord:.6f},{ost:.6f});out center tags;')
    daten = None
    for versuch in range(2):    # Overpass meldet Fehler (z. B. „duplicate_query“, ausgelastet) als HTML-Seite
        req = urllib.request.Request(OVERPASS_URL, data=urllib.parse.urlencode({"data": abfrage}).encode(),
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=40) as r:
            roh = r.read().decode("utf-8", "replace")
        try:
            daten = json.loads(roh)
            break
        except ValueError:
            m = re.search(r"Error</strong>:\s*([^<]+)", roh)
            fehler = m.group(1).strip() if m else "Antwort nicht lesbar"
            if versuch == 0:
                time.sleep(3)
    if daten is None:
        raise OSError(f"Overpass: {fehler}")
    erg: dict[tuple[int, int], list[dict]] = {z: [] for z in zellen}
    for el in daten.get("elements", []):
        la = el.get("lat", el.get("center", {}).get("lat"))
        lo = el.get("lon", el.get("center", {}).get("lon"))
        if la is None or lo is None:
            continue
        tags = el.get("tags", {})
        art, text = wasser_art(tags)
        px, py = nach_pixel(la, lo, WASSER_ZELLE_Z)
        z = (int(px // GROESSE), int(py // GROESSE))
        if z in erg:
            erg[z].append({"id": f"{el.get('type', '')[:1]}{el.get('id')}", "lat": la, "lon": lo, "art": art,
                           "text": _wasser_text(tags, text)})
    for z, punkte in erg.items():
        try:
            WASSER_SPEICHER.mkdir(parents=True, exist_ok=True)
            _zelle_datei(*z).write_text(json.dumps(punkte, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return erg


# ---------- Umrechnung (Web-Mercator, Pixel auf Zoomstufe z) ----------
def nach_pixel(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = GROESSE * 2 ** z
    lat = max(min(lat, 85.0511), -85.0511)
    x = (lon + 180.0) / 360.0 * n
    r = math.radians(lat)
    y = (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n
    return x, y


def nach_grad(x: float, y: float, z: int) -> tuple[float, float]:
    n = GROESSE * 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    return lat, lon


# ---------- Kacheln holen ----------
def _pfad(z: int, x: int, y: int) -> Path:
    return SPEICHER / str(z) / str(x) / f"{y}.png"


def kachel(z: int, x: int, y: int) -> bytes | None:
    """PNG-Daten einer Kachel: aus dem Speicher, sonst (oder wenn älter als 7 Tage) vom Server."""
    p = _pfad(z, x, y)
    alt = p.stat().st_mtime if p.is_file() else None
    if alt is not None and time.time() - alt < MIN_ALTER_S:
        return p.read_bytes()
    req = urllib.request.Request(KACHEL_URL.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT})
    if alt is not None:
        req.add_header("If-Modified-Since", formatdate(alt, usegmt=True))
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            daten = r.read()
            m = re.search(r"max-age=(\d+)", r.headers.get("Cache-Control", ""))
    except urllib.error.HTTPError as ex:
        if ex.code == 304 and alt is not None:
            os.utime(p)               # unverändert: wieder 7 Tage gültig
            return p.read_bytes()
        return p.read_bytes() if alt is not None else None
    except (urllib.error.URLError, OSError):
        return p.read_bytes() if alt is not None else None
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(daten)
        if m and int(m.group(1)) > MIN_ALTER_S:   # längere Gültigkeit des Servers übernehmen
            t = time.time() + int(m.group(1)) - MIN_ALTER_S
            os.utime(p, (t, t))
    except OSError:
        pass
    return daten


# ---------- Fenster ----------
class KartenDialog(tk.Toplevel):
    """Karte: ziehen = verschieben, Mausrad/+/− = zoomen, Klick = Punkt setzen."""

    def __init__(self, parent: tk.Misc, lat: float | None, lon: float | None,
                 mitte: tuple[float, float, int] | None = None, titel: str = "Standort auf der Karte wählen",
                 wasser: bool = False, eigene: list[tuple[float, float, str]] | None = None,
                 eigene_name: str = "Eigene Einträge") -> None:
        super().__init__(parent)
        self.eigene = list(eigene or [])          # (lat, lon, Text) schon erfasster eigener Punkte
        self.title(titel)
        self.geometry("900x640")
        self.transient(parent.winfo_toplevel())
        self.ergebnis: tuple[float, float] | None = None
        self.letzte_ansicht: tuple[float, float, int] | None = None
        self.wasser_gemerkt = wasser
        self.punkt = (lat, lon) if lat is not None and lon is not None else None
        if self.punkt:
            mlat, mlon, self.z = lat, lon, 17
        elif mitte:
            mlat, mlon, self.z = mitte
        else:
            mlat, mlon, self.z = DEUTSCHLAND
        self.z = max(MIN_ZOOM, min(MAX_ZOOM, int(self.z)))
        self.cx, self.cy = nach_pixel(mlat, mlon, self.z)   # Pixel der Kartenmitte
        self.bilder: dict[tuple[int, int, int], tk.PhotoImage | None] = {}
        self.angefragt: set[tuple[int, int, int]] = set()
        self.auftraege: queue.Queue = queue.Queue()
        self.fertig: queue.Queue = queue.Queue()
        self._ziehen: tuple[int, int, float, float] | None = None
        self._bewegt = False
        self.wasser: dict[tuple[int, int], list[dict]] = {}      # Zelle -> Punkte
        self.wasser_fehler = False
        self._wasser_laeuft = False
        self._wasser_job: str | None = None
        self.wasser_auftraege: queue.Queue = queue.Queue()

        ttk.Label(self, text="Ziehen verschiebt, Mausrad zoomt, Klick setzt den Punkt (Klick auf eine angezeigte "
                             "Wasserentnahmestelle übernimmt deren Lage).",
                  foreground="#555").pack(anchor="w", padx=8, pady=(6, 2))
        self.cv = tk.Canvas(self, background="#e8e8e8", highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True, padx=8)
        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        ttk.Button(u, text="+", width=3, command=lambda: self._zoom(1)).pack(side="left")
        ttk.Button(u, text="−", width=3, command=lambda: self._zoom(-1)).pack(side="left", padx=(2, 8))
        self.lbl = ttk.Label(u, text="")
        self.lbl.pack(side="left")
        ttk.Button(u, text="Abbrechen", command=self.destroy).pack(side="right")
        self.btn_ok = ttk.Button(u, text="Übernehmen", command=self._uebernehmen)
        self.btn_ok.pack(side="right", padx=(0, 4))
        w = ttk.Frame(self, padding=(8, 0, 8, 8))
        w.pack(fill="x")
        self.var_wasser = tk.BooleanVar(value=wasser)
        ttk.Checkbutton(w, text="Wasserentnahmestellen aus OpenStreetMap", variable=self.var_wasser,
                        command=self._wasser_umschalten).pack(side="left")
        for farbe, name in ARTEN.values():
            tk.Label(w, text="●", fg=farbe, font=("TkDefaultFont", 11)).pack(side="left", padx=(6, 0))
            ttk.Label(w, text=name).pack(side="left")
        self.lbl_wasser = ttk.Label(w, text="", foreground="#555")
        self.lbl_wasser.pack(side="left", padx=(10, 0))
        if self.eigene:
            e = ttk.Frame(self, padding=(8, 0, 8, 8))
            e.pack(fill="x", before=w)
            tk.Label(e, text="■", fg=EIGEN_FARBE, font=("TkDefaultFont", 12)).pack(side="left")
            ttk.Label(e, text=f"{eigene_name} ({len(self.eigene)}) – zur Orientierung, damit nichts doppelt "
                              "erfasst wird").pack(side="left", padx=(4, 0))

        self.cv.bind("<Configure>", lambda e: self._zeichnen())
        self.cv.bind("<ButtonPress-1>", self._druck)
        self.cv.bind("<B1-Motion>", self._zug)
        self.cv.bind("<ButtonRelease-1>", self._los)
        self.cv.bind("<MouseWheel>", lambda e: self._zoom(1 if e.delta > 0 else -1, e.x, e.y))
        self.cv.bind("<Button-4>", lambda e: self._zoom(1, e.x, e.y))    # Linux
        self.cv.bind("<Button-5>", lambda e: self._zoom(-1, e.x, e.y))
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self._uebernehmen())
        for _ in range(WORKER):
            threading.Thread(target=self._lader, daemon=True).start()
        threading.Thread(target=self._wasser_lader, daemon=True).start()
        self.cv.tag_bind("wasser", "<Enter>", self._wasser_tipp)
        self.cv.tag_bind("wasser", "<Leave>", lambda e: self.cv.delete("tipp"))
        self.cv.tag_bind("eigen", "<Enter>", self._wasser_tipp)
        self.cv.tag_bind("eigen", "<Leave>", lambda e: self.cv.delete("tipp"))
        self._anzeige()
        self.after(100, self._abholen)
        hilfe.mittig(self)
        self.grab_set()

    # Hintergrund-Downloads
    def _lader(self) -> None:
        while True:
            k = self.auftraege.get()
            if k is None:
                return
            if k[0] != self.z:               # inzwischen andere Zoomstufe: nicht mehr laden
                self.angefragt.discard(k)
                continue
            self.fertig.put((k, kachel(*k)))

    def _abholen(self) -> None:
        if not self.winfo_exists():
            return
        neu = False
        try:
            while True:
                k, daten = self.fertig.get_nowait()
                if k == "wasser":
                    self._wasser_laeuft = False
                    if daten is None:
                        self.wasser_fehler = True
                    else:
                        self.wasser.update(daten)
                    neu = True
                    self._wasser_planen()
                    continue
                try:
                    self.bilder[k] = tk.PhotoImage(data=base64.b64encode(daten)) if daten else None
                except tk.TclError:
                    self.bilder[k] = None
                neu = True
        except queue.Empty:
            pass
        if neu:
            self._zeichnen()
        self.after(100, self._abholen)

    def destroy(self) -> None:
        try:
            self.letzte_ansicht = self.ansicht()
            self.wasser_gemerkt = self.var_wasser.get()
        except tk.TclError:
            pass
        for _ in range(WORKER):
            self.auftraege.put(None)
        self.wasser_auftraege.put(None)
        super().destroy()

    # Zeichnen
    def _zeichnen(self) -> None:
        cv = self.cv
        cv.delete("all")
        b, h = cv.winfo_width(), cv.winfo_height()
        x0, y0 = self.cx - b / 2, self.cy - h / 2          # Pixel der linken oberen Ecke
        n = 2 ** self.z
        sichtbar = []
        for ty in range(max(0, int(y0 // GROESSE)), min(n, int((y0 + h) // GROESSE) + 1)):
            for tx in range(int(x0 // GROESSE), int((x0 + b) // GROESSE) + 1):
                k = (self.z, tx % n, ty)
                sx, sy = tx * GROESSE - x0, ty * GROESSE - y0
                bild = self.bilder.get(k)
                if bild:
                    cv.create_image(sx, sy, image=bild, anchor="nw")
                else:
                    cv.create_rectangle(sx, sy, sx + GROESSE, sy + GROESSE, outline="#d0d0d0")
                    sichtbar.append(k)
        # nur sichtbare, noch fehlende Kacheln anfragen (Mitte zuerst); Aufträge anderer Zoomstufen verfallen
        sichtbar.sort(key=lambda k: abs(k[1] * GROESSE - self.cx) + abs(k[2] * GROESSE - self.cy))
        for k in sichtbar:
            if k not in self.angefragt:
                self.angefragt.add(k)
                self.auftraege.put(k)
        self._wasser_sichtbar = 0
        if self.var_wasser.get() and self.z >= WASSER_AB_ZOOM:
            r = 5 if self.z < 16 else 7
            for zelle in self._sichtbare_zellen():
                for w in self.wasser.get(zelle, ()):
                    px, py = nach_pixel(w["lat"], w["lon"], self.z)
                    px, py = px - x0, py - y0
                    if -10 < px < b + 10 and -10 < py < h + 10:
                        cv.create_oval(px - r, py - r, px + r, py + r, fill=ARTEN[w["art"]][0], outline="white",
                                       width=1.5, tags=("wasser", f"w:{w['id']}"))
                        self._wasser_sichtbar += 1
        self._wasser_status()
        r = 5 if self.z < 16 else 7
        for i, (la, lo, _text) in enumerate(self.eigene):
            px, py = nach_pixel(la, lo, self.z)
            px, py = px - x0, py - y0
            if -10 < px < b + 10 and -10 < py < h + 10:
                cv.create_rectangle(px - r, py - r, px + r, py + r, fill=EIGEN_FARBE, outline="white", width=1.5,
                                    tags=("eigen", f"e:{i}"))
        if self.punkt:
            px, py = nach_pixel(*self.punkt, self.z)
            px, py = px - x0, py - y0
            cv.create_oval(px - 7, py - 7, px + 7, py + 7, outline="white", width=3)
            cv.create_oval(px - 6, py - 6, px + 6, py + 6, outline="#c01c28", width=3)
            cv.create_line(px, py - 12, px, py + 12, fill="#c01c28")
            cv.create_line(px - 12, py, px + 12, py, fill="#c01c28")
        # Quellenhinweis (Pflicht), unten rechts, anklickbar
        t = cv.create_text(b - 4, h - 3, text=QUELLE, anchor="se", fill="#1a5fb4", tags="quelle")
        r = cv.bbox(t)
        if r:
            cv.tag_lower(cv.create_rectangle(r[0] - 3, r[1] - 1, r[2] + 2, r[3] + 1, fill="white", outline="",
                                             tags="quelle"), t)
        cv.tag_bind("quelle", "<Button-1>", lambda e: (webbrowser.open(QUELLE_URL), "break")[1])
        cv.tag_bind("quelle", "<Enter>", lambda e: cv.config(cursor="hand2"))
        cv.tag_bind("quelle", "<Leave>", lambda e: cv.config(cursor="crosshair"))

    def _anzeige(self) -> None:
        if self.punkt:
            self.lbl.config(text=f"Punkt: {self.punkt[0]:.6f}, {self.punkt[1]:.6f}")
            self.btn_ok.state(["!disabled"])
        else:
            self.lbl.config(text="Noch kein Punkt gesetzt")
            self.btn_ok.state(["disabled"])

    # Bedienung
    def _druck(self, e) -> None:
        if "quelle" in self.cv.gettags("current"):
            self._ziehen = None
            return
        self._ziehen = (e.x, e.y, self.cx, self.cy)
        self._bewegt = False

    def _zug(self, e) -> None:
        if not self._ziehen:
            return
        x, y, cx, cy = self._ziehen
        if abs(e.x - x) + abs(e.y - y) > 4:
            self._bewegt = True
        if self._bewegt:
            self.cx, self.cy = cx - (e.x - x), cy - (e.y - y)
            self._zeichnen()

    def _los(self, e) -> None:
        if self._ziehen and not self._bewegt:
            b, h = self.cv.winfo_width(), self.cv.winfo_height()
            w = self._wasser_bei(e.x, e.y)
            self.punkt = (w["lat"], w["lon"]) if w else nach_grad(self.cx - b / 2 + e.x, self.cy - h / 2 + e.y,
                                                                    self.z)
            self._anzeige()
            self._zeichnen()
        self._ziehen = None

    def _zoom(self, d: int, mx: int | None = None, my: int | None = None) -> None:
        z = max(MIN_ZOOM, min(MAX_ZOOM, self.z + d))
        if z == self.z:
            return
        b, h = self.cv.winfo_width(), self.cv.winfo_height()
        mx = b / 2 if mx is None else mx
        my = h / 2 if my is None else my
        # Punkt unter der Maus bleibt an seiner Stelle
        gx, gy = self.cx - b / 2 + mx, self.cy - h / 2 + my
        f = 2 ** (z - self.z)
        self.cx, self.cy = gx * f - mx + b / 2, gy * f - my + h / 2
        self.z = z
        self._zeichnen()

    # Wasserentnahmestellen
    def _sichtbare_zellen(self) -> list[tuple[int, int]]:
        b, h = self.cv.winfo_width(), self.cv.winfo_height()
        f = 2 ** (self.z - WASSER_ZELLE_Z) * GROESSE
        x0, y0 = (self.cx - b / 2) / f, (self.cy - h / 2) / f
        x1, y1 = (self.cx + b / 2) / f, (self.cy + h / 2) / f
        n = 2 ** WASSER_ZELLE_Z
        return [(x, y) for y in range(max(0, int(y0)), min(n, int(y1) + 1))
                for x in range(max(0, int(x0)), min(n, int(x1) + 1))]

    def _wasser_umschalten(self) -> None:
        self.wasser_fehler = False
        self._zeichnen()

    def _wasser_status(self) -> None:
        if not self.var_wasser.get():
            text = ""
        elif self.z < WASSER_AB_ZOOM:
            text = "Zum Anzeigen näher heranzoomen."
        elif self._wasser_laeuft:
            text = "Wird geladen …"
        elif self.wasser_fehler:
            text = "Abruf fehlgeschlagen – Häkchen aus und wieder an versucht es erneut."
        else:
            zellen = self._sichtbare_zellen()
            if not all(z in self.wasser for z in zellen):
                text = "Wird geladen …"
            else:
                text = f"{self._wasser_sichtbar} im Ausschnitt (Stand OSM)"
        self.lbl_wasser.config(text=text)
        if text == "Wird geladen …" and not self._wasser_laeuft:
            self._wasser_planen()

    def _wasser_planen(self) -> None:
        """Nach kurzer Ruhe fehlende sichtbare Zellen abfragen (beim Ziehen nicht bei jeder Bewegung)."""
        if self._wasser_job:
            self.after_cancel(self._wasser_job)
        self._wasser_job = self.after(600, self._wasser_starten)

    def _wasser_starten(self) -> None:
        self._wasser_job = None
        if (not self.winfo_exists() or not self.var_wasser.get() or self.z < WASSER_AB_ZOOM
                or self._wasser_laeuft or self.wasser_fehler):
            return
        fehlend = []
        for z in self._sichtbare_zellen():
            if z in self.wasser:
                continue
            gespeichert = wasser_aus_speicher(*z)
            if gespeichert is not None:
                self.wasser[z] = gespeichert
            else:
                fehlend.append(z)
        if fehlend:
            self._wasser_laeuft = True
            self.wasser_auftraege.put(fehlend[:WASSER_MAX_ZELLEN])
        self._zeichnen()   # Gespeichertes zeigen bzw. „Wird geladen …“

    def _wasser_lader(self) -> None:
        while True:
            zellen = self.wasser_auftraege.get()
            if zellen is None:
                return
            try:
                self.fertig.put(("wasser", wasser_abrufen(zellen)))
            except OSError:
                self.fertig.put(("wasser", None))

    def _wasser_bei(self, x: int, y: int) -> dict | None:
        """Angezeigte Wasserentnahmestelle unter der Maus (bis 8 Pixel daneben)."""
        if not self.var_wasser.get() or self.z < WASSER_AB_ZOOM:
            return None
        ids = {t[2:] for i in self.cv.find_overlapping(x - 8, y - 8, x + 8, y + 8)
               for t in self.cv.gettags(i) if t.startswith("w:")}
        if not ids:
            return None
        b, h = self.cv.winfo_width(), self.cv.winfo_height()
        kandidaten = [w for punkte in self.wasser.values() for w in punkte if w["id"] in ids]

        def abstand(w):
            px, py = nach_pixel(w["lat"], w["lon"], self.z)
            return (px - (self.cx - b / 2) - x) ** 2 + (py - (self.cy - h / 2) - y) ** 2
        return min(kandidaten, key=abstand) if kandidaten else None

    def _eigen_bei(self, x: int, y: int) -> str | None:
        """Text des eigenen Punkts unter der Maus (bis 8 Pixel daneben)."""
        for i in self.cv.find_overlapping(x - 8, y - 8, x + 8, y + 8):
            for t in self.cv.gettags(i):
                if t.startswith("e:"):
                    return self.eigene[int(t[2:])][2]
        return None

    def _wasser_tipp(self, e) -> None:
        eigen = self._eigen_bei(e.x, e.y)
        w = {"text": eigen} if eigen else self._wasser_bei(e.x, e.y)
        self.cv.delete("tipp")
        if not w:
            return
        links = e.x > self.cv.winfo_width() - 260          # am rechten Rand nach links aufklappen
        oben = e.y < 30
        t = self.cv.create_text(e.x - 12 if links else e.x + 12, e.y + 12 if oben else e.y - 12, text=w["text"],
                                anchor=("n" if oben else "s") + ("e" if links else "w"), tags="tipp")
        r = self.cv.bbox(t)
        if r:
            self.cv.tag_lower(self.cv.create_rectangle(r[0] - 4, r[1] - 2, r[2] + 4, r[3] + 2, fill="#ffffe0",
                                                       outline="#888", tags="tipp"), t)

    def _uebernehmen(self) -> None:
        if self.punkt:
            self.ergebnis = self.punkt
            self.destroy()

    def ansicht(self) -> tuple[float, float, int]:
        lat, lon = nach_grad(self.cx, self.cy, self.z)
        return lat, lon, self.z


def koordinaten(lat, lon) -> tuple[float, float] | None:
    """Gültige Koordinaten aus Text oder Zahl, sonst None."""
    try:
        la, lo = float(str(lat).replace(",", ".")), float(str(lon).replace(",", "."))
    except ValueError:
        return None
    return (la, lo) if -85 < la < 85 and -180 <= lo <= 180 and (la or lo) else None


def mitte(punkte) -> tuple[float, float] | None:
    """Mittelpunkt vorhandener Koordinaten [(lat, lon) als Text oder Zahl]; None, wenn keine gültigen."""
    gut = []
    for la, lo in punkte:
        try:
            la, lo = float(str(la).replace(",", ".")), float(str(lo).replace(",", "."))
        except ValueError:
            continue
        if -85 < la < 85 and -180 <= lo <= 180 and (la or lo):
            gut.append((la, lo))
    if not gut:
        return None
    return sum(p[0] for p in gut) / len(gut), sum(p[1] for p in gut) / len(gut)


def waehlen(parent: tk.Misc, lat: str, lon: str, einst: dict | None = None,
            mitte: tuple[float, float] | None = None, eigene: list[tuple[float, float, str]] | None = None,
            eigene_name: str = "Eigene Einträge") -> tuple[str, str] | None:
    """Öffnet die Karte (modal). lat/lon: bisherige Werte als Text. Liefert neue Werte als Text oder None.
    Ohne bisherigen Punkt startet die Karte bei `mitte` (z. B. Mittel vorhandener Punkte), sonst bei der zuletzt
    gezeigten Ansicht (in `einst`), sonst über Deutschland."""
    def zahl(t: str) -> float | None:
        try:
            return float(str(t).replace(",", "."))
        except ValueError:
            return None
    la, lo = zahl(lat), zahl(lon)
    start = (mitte[0], mitte[1], 15) if mitte else None
    if start is None and einst and isinstance(einst.get("karte_ansicht"), list) and len(einst["karte_ansicht"]) == 3:
        start = tuple(einst["karte_ansicht"])
    vorher = parent.grab_current()          # modales Elternfenster danach wieder modal machen
    d = KartenDialog(parent, la, lo, start, wasser=bool(einst and einst.get("karte_wasser")), eigene=eigene,
                     eigene_name=eigene_name)
    d.wait_window()
    if vorher is not None and vorher.winfo_exists():
        vorher.grab_set()
    if einst is not None:
        einst["karte_wasser"] = d.wasser_gemerkt
    if einst is not None and d.letzte_ansicht:
        la2, lo2, z = d.letzte_ansicht
        einst["karte_ansicht"] = [round(la2, 6), round(lo2, 6), z]
    if d.ergebnis:
        return f"{d.ergebnis[0]:.6f}", f"{d.ergebnis[1]:.6f}"
    return None
