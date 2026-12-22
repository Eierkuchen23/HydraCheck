"""Desktop-Oberfläche: Reiter „Hydranten (CUN-Karten)“ und „Löschbrunnen“."""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import queue
import shutil
import threading
import webbrowser
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import faelligkeit, feueron, update, zugang
from . import brunnen as bm
from . import __version__, hilfe
from .hilfe import beschriftung
from .organisationen import ORGANISATIONEN
from .brunnen_gui import BrunnenTab
from .fehlende_gui import FehlendeDialog
from .pruefdaten_gui import PruefdatenDialog
from .pruefkarte import MAENGEL, Hydrant, fuelle_karte, lese_karte

logging.getLogger("pypdf").setLevel(logging.ERROR)

AUSGABE_ORDNER = "Ausgefüllt"
ERGEBNIS_DATEI = "Prüfergebnisse.csv"
BILDTYPEN = hilfe.bildtypen("jpg jpeg png heic bmp gif tif tiff")
if os.environ.get("APPDATA"):                          # Windows
    _APPDATA = Path(os.environ["APPDATA"])
else:                                                  # Linux: ~/.config (XDG)
    _APPDATA = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
EINSTELLUNGEN = _APPDATA / "HydraCheck" / "einstellungen.json"
EINSTELLUNGEN_ALT = _APPDATA / "FeuerOnAbgleich" / "einstellungen.json"   # vor der Umbenennung
BRUNNEN_DATEI = EINSTELLUNGEN.parent / "loeschbrunnen.json"
FEHLENDE_DATEI = EINSTELLUNGEN.parent / "fehlende_hydranten.json"
PRUEFDATEN_DATEI = EINSTELLUNGEN.parent / "pruefdaten_feueron.json"
STANDARD = {"ordner": "", "ziel": "", "bearbeiter": "", "dauer": "0,7",
            "intervall": feueron.INTERVALLE[0], "intervall_brunnen": feueron.INTERVALLE[0],
            "pruefer": "", "zeit": "12:00",
            # Feuerwehr-spezifisch, über „Einstellungen…“ (beim ersten Start abgefragt)
            "eingerichtet": False, "kuerzel": "", "plz": "", "ort": "", "ortsteil": "",
            "schema_brunnen": bm.SCHEMA_STANDARD,
            # nur gesetzt, wenn die FeuerON-Zugangsdaten gespeichert sind (siehe zugang.py)
            "organisation": ""}


def neuer_zustand() -> dict:
    # ok: None = automatisch aus Mängeln, True/False = von Hand gesetzt
    return {"geprueft": False, "maengel": {}, "bemerkung": "", "durchgefuehrt": True, "ok": None,
            "bilder": []}


def in_ordnung(z: dict) -> bool:
    return (not z["maengel"]) if z["ok"] is None else z["ok"]


def ergebnis_text(z: dict) -> str:
    if not z["geprueft"]:
        return ""
    if not z["durchgefuehrt"]:
        text = "nicht durchgeführt"
    else:
        text = "in Ordnung" if in_ordnung(z) else "nicht in Ordnung"
    if z["maengel"]:
        text += f" ({len(z['maengel'])} M.)"
    if z["bilder"]:
        text += f" · {len(z['bilder'])} Bild" + ("er" if len(z["bilder"]) > 1 else "")
    return text


def lade_einstellungen() -> dict:
    try:
        datei = EINSTELLUNGEN if EINSTELLUNGEN.exists() else EINSTELLUNGEN_ALT
        return {**STANDARD, **json.loads(datei.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(STANDARD)


def speichere_einstellungen(werte: dict) -> None:
    try:
        EINSTELLUNGEN.parent.mkdir(parents=True, exist_ok=True)
        EINSTELLUNGEN.write_text(json.dumps(werte, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"HydraCheck {__version__}")
        self.geometry("1280x930")
        self.minsize(1000, 700)

        self.einst = lade_einstellungen()
        self.hydranten: list[Hydrant] = []
        self.zustand: dict[str, dict] = {}   # Dateiname -> {geprueft, maengel{idx:text}, bemerkung}
        self.aktuell: Hydrant | None = None
        self._lade_formular = False
        self.pruefdaten = faelligkeit.Pruefdaten(PRUEFDATEN_DATEI)

        self.var_ordner = tk.StringVar()   # leer starten; der letzte Ordner ist nur Startpunkt für „Wählen…“
        self.var_ziel = tk.StringVar(value=self.einst["ziel"])   # leer = Unterordner "Ausgefüllt"
        self.var_datum = tk.StringVar(value=date.today().strftime("%d.%m.%Y"))
        self.var_bearbeiter = tk.StringVar(value=self.einst["bearbeiter"])
        self.var_dauer = tk.StringVar(value=self.einst["dauer"])
        self.var_filter = tk.StringVar()
        self.var_filter.trace_add("write", lambda *_: self._fuelle_liste())

        menue = tk.Menu(self)
        menue.add_command(label="Einstellungen…", command=self.einstellungen)
        menue.add_command(label="Neue Version suchen…", command=self.version_pruefen)
        menue.add_command(label="Über…", command=self.ueber)
        self._menue = menue
        self.config(menu=menue)
        self._baue_oberflaeche()
        if not self.einst.get("eingerichtet"):
            self.after(300, lambda: self.einstellungen(erststart=True))

    def einstellungen(self, erststart: bool = False) -> None:
        EinstellungenDialog(self, erststart)

    def ueber(self) -> None:
        messagebox.showinfo("Über HydraCheck", hilfe.ueber_text(), parent=self)

    def version_pruefen(self) -> None:
        """Fragt GitHub im Hintergrund nach dem neuesten Release (nur auf Knopfdruck)."""
        eintrag = "Neue Version suchen…"
        self._menue.entryconfig(eintrag, state="disabled")
        self.config(cursor="watch")
        ergebnis: queue.Queue = queue.Queue()

        def arbeit() -> None:
            try:
                ergebnis.put(update.pruefen())
            except update.UpdateFehler as ex:
                ergebnis.put(ex)

        def abholen() -> None:
            try:
                r = ergebnis.get_nowait()
            except queue.Empty:
                self.after(200, abholen)
                return
            self.config(cursor="")
            self._menue.entryconfig(eintrag, state="normal")
            if isinstance(r, update.UpdateFehler):
                messagebox.showwarning("Neue Version suchen", str(r), parent=self)
            elif r.neuer:
                if messagebox.askyesno("Neue Version verfügbar",
                                       f"HydraCheck {r.neueste} ist verfügbar (installiert: {r.aktuell}).\n\n"
                                       "Download-Seite auf GitHub öffnen?", parent=self):
                    webbrowser.open(r.seite)
            else:
                messagebox.showinfo("Neue Version suchen",
                                    f"HydraCheck {r.aktuell} ist aktuell (neuestes Release: {r.neueste}).",
                                    parent=self)

        threading.Thread(target=arbeit, daemon=True).start()
        self.after(200, abholen)

    # ---------- Aufbau ----------
    def _baue_oberflaeche(self) -> None:
        reiter = ttk.Notebook(self)
        reiter.pack(fill="both", expand=True)
        p = ttk.Frame(reiter)
        reiter.add(p, text="Hydranten (CUN-Karten)")
        self.brunnen_tab = BrunnenTab(reiter, self, BRUNNEN_DATEI)
        reiter.add(self.brunnen_tab, text="Löschbrunnen")

        oben = ttk.Frame(p, padding=8)
        oben.pack(fill="x")
        beschriftung(oben, "Ordner mit Prüfkarten:",
                     "Ordner mit den leeren CUN-Prüfkarten (PDF), z. B. auf dem USB-Stick. "
                     "Die Originale werden nie verändert.").grid(row=0, column=0, sticky="w")
        ttk.Entry(oben, textvariable=self.var_ordner, width=70).grid(row=0, column=1, sticky="we", padx=4)
        ttk.Button(oben, text="Wählen…", command=self._waehle_ordner).grid(row=0, column=2)
        ttk.Button(oben, text="Neu laden", command=self._lade_ordner).grid(row=0, column=3, padx=4)
        beschriftung(oben, "Zielordner:",
                     "Hier landen die ausgefüllten Karten, die kopierten Fotos und „Prüfergebnisse.csv“ "
                     "(Grundlage für die Übertragung nach FeuerON). Leer bzw. „Standard“ = Unterordner "
                     "„Ausgefüllt“ im Ordner mit den Prüfkarten. Darf nicht der Ordner mit den leeren Karten sein."
                     ).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(oben, textvariable=self.var_ziel, width=70).grid(row=1, column=1, sticky="we", padx=4, pady=(4, 0))
        ttk.Button(oben, text="Wählen…", command=self._waehle_ziel).grid(row=1, column=2, pady=(4, 0))
        ttk.Button(oben, text="Standard", command=lambda: self.var_ziel.set("")).grid(
            row=1, column=3, padx=4, pady=(4, 0))
        self.lbl_ziel = ttk.Label(oben, text="", foreground="#555")
        self.lbl_ziel.grid(row=2, column=1, sticky="w", padx=4)
        self.var_ziel.trace_add("write", lambda *_: self._ziel_geaendert())
        self.var_ordner.trace_add("write", lambda *_: self._ziel_geaendert())
        self._ziel_geaendert()
        oben.columnconfigure(1, weight=1)

        einst = ttk.Frame(p, padding=(8, 0, 8, 8))
        einst.pack(fill="x")
        for i, (text, var, breite, tipp) in enumerate([
            ("Prüfdatum:", self.var_datum, 12, "Datum der Prüfung (TT.MM.JJJJ). Wird auf der Karte in beide "
                                               "Datumsfelder eingetragen und beim Übertragen nach FeuerON verwendet."),
            ("Bearbeitet durch:", self.var_bearbeiter, 28, "Steht auf jeder Karte im Feld „Bearbeitet durch“. "
                                                           "Vorgabe aus den Einstellungen."),
            ("Gesamtdauer (h):", self.var_dauer, 6, "Zeitaufwand je Hydrant in Stunden, z. B. 0,7. "
                                                    "Vorgabe aus den Einstellungen."),
        ]):
            beschriftung(einst, text, tipp).grid(row=0, column=2 * i, sticky="w", padx=(0 if i == 0 else 16, 4))
            ttk.Entry(einst, textvariable=var, width=breite).grid(row=0, column=2 * i + 1)

        haupt = ttk.PanedWindow(p, orient="horizontal")
        haupt.pack(fill="both", expand=True, padx=8)

        # Linke Seite: Liste
        links = ttk.Frame(haupt)
        haupt.add(links, weight=1)
        f = ttk.Frame(links)
        f.pack(fill="x", pady=(0, 4))
        ttk.Label(f, text="Suche:").pack(side="left")
        ttk.Entry(f, textvariable=self.var_filter).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(f, text="Alle sichtbaren ✓", command=lambda: self._setze_alle(True)).pack(side="left")
        ttk.Button(f, text="Keine", command=lambda: self._setze_alle(False)).pack(side="left", padx=(4, 0))

        spalten = ("geprueft", "gemeinde", "strasse", "nr", "faellig", "ergebnis", "status")
        self.liste = ttk.Treeview(links, columns=spalten, show="headings", selectmode="browse")
        for sp, text, breite in [
            ("geprueft", "Auswahl", 60), ("gemeinde", "Gemeinde", 110), ("strasse", "Straße", 160),
            ("nr", "Nr.", 45), ("faellig", "Fällig am", 85), ("ergebnis", "Ergebnis", 140), ("status", "Karte", 65),
        ]:
            self.liste.heading(sp, text=text)
            self.liste.column(sp, width=breite, anchor="center" if sp in ("geprueft", "nr") else "w")
        self.liste.heading("faellig", command=self._sortiere_faellig)
        hilfe.farben_faellig(self.liste)
        sb = ttk.Scrollbar(links, orient="vertical", command=self.liste.yview)
        self.liste.configure(yscrollcommand=sb.set)
        self.liste.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.liste.bind("<<TreeviewSelect>>", self._auswahl)
        self.liste.bind("<Button-1>", self._klick_liste)
        self.liste.bind("<space>", lambda e: self._umschalten(self.liste.focus()))

        # Rechte Seite: Mängel
        rechts = ttk.Frame(haupt, padding=(8, 0, 0, 0))
        haupt.add(rechts, weight=1)
        self.lbl_titel = ttk.Label(rechts, text="Kein Hydrant ausgewählt", font=(hilfe.SCHRIFT, 11, "bold"))
        self.lbl_titel.pack(anchor="w")
        self.lbl_info = ttk.Label(rechts, text="", foreground="#555")
        self.lbl_info.pack(anchor="w", pady=(0, 4))

        self.var_geprueft = tk.BooleanVar()
        ttk.Checkbutton(rechts, text="Für diesen Hydranten eine Karte erstellen", variable=self.var_geprueft,
                        command=self._formular_geaendert).pack(anchor="w", pady=(0, 4))

        abschluss = ttk.LabelFrame(rechts, text="Abschluss der Prüfung", padding=6)
        abschluss.pack(fill="x", pady=(0, 4))
        self.var_durch = tk.StringVar(value="ja")
        self.var_ok = tk.StringVar(value="auto")
        beschriftung(abschluss, "Durchgeführt:",
                     "„Nein“, wenn der Hydrant nicht geprüft werden konnte (z. B. zugeparkt). Die Karte wird "
                     "trotzdem erstellt, „Hydrant in Ordnung“ bleibt leer, und die Prüfung wird nicht nach "
                     "FeuerON übertragen.").grid(row=0, column=0, sticky="w")
        for sp, (text, wert) in enumerate([("Ja", "ja"), ("Nein", "nein")], start=1):
            ttk.Radiobutton(abschluss, text=text, value=wert, variable=self.var_durch,
                            command=self._formular_geaendert).grid(row=0, column=sp, sticky="w", padx=(8, 0))
        beschriftung(abschluss, "Hydrant in Ordnung:",
                     "„automatisch“: ohne Mängel Ja, mit Mängeln Nein. Von Hand auf Ja setzen, wenn der Hydrant "
                     "trotz kleinem Mangel einsatzbereit ist. In FeuerON gilt „in Ordnung“ als bestandene Prüfung; "
                     "bei „Nein“ wird dort „Funktionstüchtig“ entfernt.").grid(row=1, column=0, sticky="w",
                                                                              pady=(2, 0))
        self.rb_ok = []
        for sp, (text, wert) in enumerate([("automatisch", "auto"), ("Ja", "ja"), ("Nein", "nein")], start=1):
            rb = ttk.Radiobutton(abschluss, text=text, value=wert, variable=self.var_ok,
                                 command=self._formular_geaendert)
            rb.grid(row=1, column=sp, sticky="w", padx=(8, 0), pady=(2, 0))
            self.rb_ok.append(rb)
        self.lbl_ok = ttk.Label(abschluss, text="", foreground="#555")
        self.lbl_ok.grid(row=1, column=4, sticky="w", padx=(12, 0), pady=(2, 0))

        raster = ttk.LabelFrame(rechts, text="Mängel (leer = ohne Mängel)", padding=6)
        raster.pack(fill="both", expand=True)
        self.var_mangel: list[tk.BooleanVar] = []
        self.var_mangel_text: list[tk.StringVar] = []
        self.wid_mangel: list[tuple[ttk.Checkbutton, ttk.Entry]] = []
        for i, text in enumerate(MAENGEL):
            v = tk.BooleanVar()
            t = tk.StringVar()
            cb = ttk.Checkbutton(raster, text=text, variable=v, command=self._formular_geaendert)
            cb.grid(row=i, column=0, sticky="w")
            e = ttk.Entry(raster, textvariable=t, width=30)
            e.grid(row=i, column=1, sticky="we", padx=(6, 0), pady=1)
            t.trace_add("write", lambda *_, idx=i: self._text_geaendert(idx))
            self.var_mangel.append(v)
            self.var_mangel_text.append(t)
            self.wid_mangel.append((cb, e))
        raster.columnconfigure(1, weight=1)

        ttk.Label(rechts, text="Bemerkung (allgemein):").pack(anchor="w", pady=(6, 0))
        self.var_bemerkung = tk.StringVar()
        self.var_bemerkung.trace_add("write", lambda *_: self._formular_geaendert())
        ttk.Entry(rechts, textvariable=self.var_bemerkung).pack(fill="x")

        bilder = ttk.LabelFrame(rechts, text="Bilder (werden nach dem Hydranten benannt)", padding=6)
        bilder.pack(fill="x", pady=(6, 0))
        self.lst_bilder = tk.Listbox(bilder, height=3)
        self.lst_bilder.pack(side="left", fill="x", expand=True)
        knoepfe = ttk.Frame(bilder)
        knoepfe.pack(side="left", padx=(6, 0))
        self.btn_bild_neu = ttk.Button(knoepfe, text="Hinzufügen…", command=self._bilder_hinzufuegen)
        self.btn_bild_neu.pack(fill="x")
        self.btn_bild_weg = ttk.Button(knoepfe, text="Entfernen", command=self._bild_entfernen)
        self.btn_bild_weg.pack(fill="x", pady=(4, 0))

        unten = ttk.Frame(p, padding=8)
        unten.pack(fill="x")
        self.lbl_status = ttk.Label(unten, text="")
        self.lbl_status.pack(side="left")
        self.btn_erstellen = ttk.Button(unten, text="Prüfkarten erstellen", command=self._erstellen)
        self.btn_erstellen.pack(side="right")
        ttk.Button(unten, text="Nach FeuerON übertragen…", command=self._feueron).pack(side="right", padx=8)
        ttk.Button(unten, text="Fehlende Hydranten…", command=self._fehlende).pack(side="right")
        ttk.Button(unten, text="Prüfdaten aus FeuerON…", command=self.pruefdaten_laden).pack(side="right", padx=8)
        hilfe.fragezeichen(unten, faelligkeit.ERKLAERUNG).pack(side="right")

    # ---------- Fälligkeit ----------
    def pruefdaten_laden(self) -> None:
        d = getattr(self, "_pruefdaten_dlg", None)
        if d is not None and d.winfo_exists():
            d.lift()
            return
        self._pruefdaten_dlg = PruefdatenDialog(self, self)

    def letzte_pruefung(self, h: Hydrant) -> str:
        return faelligkeit.juengste(h.letzte_pruefung, self.pruefdaten.letzte(feueron.kennung(h.bemerkung)))

    def _faellig(self, h: Hydrant) -> tuple[str, str]:
        jahre, vorwarnung = faelligkeit.einstellungen(self.einst, "hydranten")
        return faelligkeit.bewerte(self.letzte_pruefung(h), jahre, vorwarnung)

    def faelligkeit_neu(self) -> None:
        """Nach geänderten Prüfdaten oder Einstellungen beide Listen neu bewerten."""
        if self.hydranten:
            self._fuelle_liste()
            self._zeige_formular(self.aktuell)
        self.brunnen_tab.faelligkeit_neu()

    def faellige_stufen(self) -> list[str]:
        return [self._faellig(h)[1] for h in self.hydranten] + self.brunnen_tab.stufen()

    def _sortiere_faellig(self) -> None:
        """Dringendste zuerst (nie geprüft, dann ältestes Fälligkeitsdatum); erneuter Klick = Ursprung."""
        if getattr(self, "_nach_faellig", False):
            self.hydranten.sort(key=lambda h: (h.gemeinde, h.strasse, h.nummer))
        else:
            self.hydranten.sort(key=lambda h: faelligkeit.datum(self._faellig(h)[0]) or date.min)
        self._nach_faellig = not getattr(self, "_nach_faellig", False)
        self._fuelle_liste()

    def _fehlende(self) -> None:
        """Nur ein Fenster, sonst würden sich zwei Listen gegenseitig überschreiben."""
        d = getattr(self, "_fehlende_dlg", None)
        if d is not None and d.winfo_exists():
            d.deiconify()
            d.lift()
            return
        self._fehlende_dlg = FehlendeDialog(self, FEHLENDE_DATEI)

    # ---------- Zielordner ----------
    def _ziel(self) -> Path:
        z = self.var_ziel.get().strip()
        return Path(z) if z else Path(self.var_ordner.get()).joinpath(AUSGABE_ORDNER)

    def _ziel_geaendert(self) -> None:
        if self.var_ziel.get().strip():
            hinweis = ""
        elif self.var_ordner.get():
            hinweis = f"Standard: {self._ziel()}"
        else:
            hinweis = f"Standard: Unterordner „{AUSGABE_ORDNER}“ im Ordner mit den Prüfkarten"
        self.lbl_ziel.config(text=hinweis)
        if self.hydranten:
            self._fuelle_liste()

    def _waehle_ziel(self) -> None:
        pfad = filedialog.askdirectory(initialdir=str(self._ziel()) if self._ziel().exists() else None)
        if pfad:
            self.var_ziel.set(pfad)

    # ---------- Laden ----------
    def _waehle_ordner(self) -> None:
        start = self.var_ordner.get() or self.einst.get("ordner", "")
        pfad = filedialog.askdirectory(initialdir=start if start and Path(start).is_dir() else None)
        if pfad:
            self.var_ordner.set(pfad)
            self._lade_ordner()

    def _lade_ordner(self) -> None:
        ordner = Path(self.var_ordner.get())
        if not ordner.is_dir():
            messagebox.showerror("Ordner", f"Ordner nicht gefunden:\n{ordner}")
            return
        self.config(cursor="watch")
        self.update()
        self.hydranten, fehler = [], []
        for pdf in sorted(ordner.glob("*.pdf")):
            try:
                self.hydranten.append(lese_karte(pdf))
            except Exception as ex:  # noqa: BLE001 – fehlerhafte Datei überspringen
                fehler.append(f"{pdf.name}: {ex}")
        self.config(cursor="")
        self.hydranten.sort(key=lambda h: (h.gemeinde, h.strasse, h.nummer))
        self.zustand = {h.datei.name: neuer_zustand() for h in self.hydranten}
        self.aktuell = None
        self._zeige_formular(None)
        self._fuelle_liste()
        if fehler:
            messagebox.showwarning("Nicht lesbar", "Folgende Dateien wurden übersprungen:\n\n" + "\n".join(fehler))

    # ---------- Liste ----------
    def _sichtbar(self) -> list[Hydrant]:
        f = self.var_filter.get().lower().strip()
        return [h for h in self.hydranten
                if not f or f in f"{h.gemeinde} {h.strasse} {h.nummer} {h.bemerkung} {h.id}".lower()]

    def _fuelle_liste(self) -> None:
        auswahl = self.liste.focus()
        self.liste.delete(*self.liste.get_children())
        ziel = self._ziel()
        for h in self._sichtbar():
            self.liste.insert("", "end", iid=h.datei.name, values=self._zeile(h, ziel), tags=(self._faellig(h)[1],))
        if auswahl and self.liste.exists(auswahl):
            self.liste.focus(auswahl)
            self.liste.selection_set(auswahl)
        self._aktualisiere_status()

    def _zeile(self, h: Hydrant, ziel: Path) -> tuple:
        z = self.zustand[h.datei.name]
        karte = "erstellt" if (ziel / h.datei.name).exists() else ""
        faellig = self._faellig(h)[0] or "nie geprüft"
        return ("☑" if z["geprueft"] else "☐", h.gemeinde, h.strasse, h.nummer, faellig, ergebnis_text(z), karte)

    def _aktualisiere_zeile(self, name: str) -> None:
        if self.liste.exists(name):
            h = next(x for x in self.hydranten if x.datei.name == name)
            self.liste.item(name, values=self._zeile(h, self._ziel()))
        self._aktualisiere_status()

    def _aktualisiere_status(self) -> None:
        gew = [z for z in self.zustand.values() if z["geprueft"]]
        n = len(gew)
        nd = sum(not z["durchgefuehrt"] for z in gew)
        nio = sum(z["durchgefuehrt"] and not in_ordnung(z) for z in gew)
        faellig = faelligkeit.zaehle([self._faellig(h)[1] for h in self.hydranten])
        self.lbl_status.config(text=f"{len(self.hydranten)} Hydranten geladen · {n} ausgewählt · "
                                    f"{n - nd - nio} in Ordnung · {nio} nicht in Ordnung · {nd} nicht durchgeführt"
                                    + (f"\nFällig: {faellig}" if faellig else ""))
        self.btn_erstellen.config(text=f"Prüfkarten erstellen ({n})")

    def _klick_liste(self, event) -> None:
        if self.liste.identify_column(event.x) == "#1" and self.liste.identify_region(event.x, event.y) == "cell":
            self._umschalten(self.liste.identify_row(event.y))

    def _umschalten(self, name: str) -> None:
        if not name:
            return
        z = self.zustand[name]
        z["geprueft"] = not z["geprueft"]
        self._aktualisiere_zeile(name)
        if self.aktuell and self.aktuell.datei.name == name:
            self._lade_formular = True
            self.var_geprueft.set(z["geprueft"])
            self._lade_formular = False

    def _setze_alle(self, wert: bool) -> None:
        for h in self._sichtbar():
            if wert:
                self.zustand[h.datei.name]["geprueft"] = True
            else:
                self.zustand[h.datei.name] = neuer_zustand()
        self._fuelle_liste()
        self._zeige_formular(self.aktuell)

    # ---------- Formular ----------
    def _auswahl(self, _event=None) -> None:
        sel = self.liste.selection()
        h = next((x for x in self.hydranten if sel and x.datei.name == sel[0]), None)
        self._zeige_formular(h)

    def _zeige_formular(self, h: Hydrant | None) -> None:
        self.aktuell = h
        self._lade_formular = True
        if h is None:
            self.lbl_titel.config(text="Kein Hydrant ausgewählt")
            self.lbl_info.config(text="")
            z = neuer_zustand()
        else:
            self.lbl_titel.config(text=h.anzeige)
            self.lbl_info.config(text=f"{h.bemerkung}   ·   ID {h.id}   ·   letzte Prüfung "
                                      f"{self.letzte_pruefung(h) or '–'}   ·   fällig {self._faellig(h)[0] or 'jetzt'}")
            z = self.zustand[h.datei.name]
        self.var_geprueft.set(z["geprueft"])
        for i in range(len(MAENGEL)):
            vorhanden = h is not None and i in h.maengel_felder
            for w in self.wid_mangel[i]:
                w.state(["!disabled"] if vorhanden else ["disabled"])
            self.var_mangel[i].set(i in z["maengel"])
            self.var_mangel_text[i].set(z["maengel"].get(i, ""))
        self.var_bemerkung.set(z["bemerkung"])
        self.var_durch.set("ja" if z["durchgefuehrt"] else "nein")
        self.var_ok.set("auto" if z["ok"] is None else ("ja" if z["ok"] else "nein"))
        self._aktualisiere_ok(z)
        self._zeige_bilder(h, z)
        self._lade_formular = False

    # ---------- Bilder ----------
    def _zeige_bilder(self, h: Hydrant | None, z: dict) -> None:
        self.lst_bilder.delete(0, "end")
        for nr, pfad in enumerate(z["bilder"], start=1):
            ziel = h.bildname(nr, Path(pfad).suffix) if h else ""
            self.lst_bilder.insert("end", f"{Path(pfad).name}  →  {ziel}")
        zustand = ["!disabled"] if h else ["disabled"]
        self.btn_bild_neu.state(zustand)
        self.btn_bild_weg.state(zustand)

    def _bilder_hinzufuegen(self) -> None:
        if self.aktuell is None:
            return
        dateien = filedialog.askopenfilenames(title="Bilder zum Hydranten auswählen", filetypes=BILDTYPEN)
        if not dateien:
            return
        z = self.zustand[self.aktuell.datei.name]
        for d in dateien:
            if d not in z["bilder"]:
                z["bilder"].append(d)
        z["geprueft"] = True
        self._zeige_formular(self.aktuell)
        self._aktualisiere_zeile(self.aktuell.datei.name)

    def _bild_entfernen(self) -> None:
        if self.aktuell is None:
            return
        z = self.zustand[self.aktuell.datei.name]
        for idx in sorted(self.lst_bilder.curselection(), reverse=True):
            del z["bilder"][idx]
        self._zeige_bilder(self.aktuell, z)
        self._aktualisiere_zeile(self.aktuell.datei.name)

    def _aktualisiere_ok(self, z: dict) -> None:
        for rb in self.rb_ok:
            rb.state(["!disabled"] if z["durchgefuehrt"] else ["disabled"])
        if not z["durchgefuehrt"]:
            self.lbl_ok.config(text="bleibt leer (nicht durchgeführt)")
        elif z["ok"] is None:
            self.lbl_ok.config(text=f"→ {'Ja' if in_ordnung(z) else 'Nein'} (aus Mängeln)")
        else:
            self.lbl_ok.config(text="")

    def _text_geaendert(self, idx: int) -> None:
        if self._lade_formular:
            return
        if self.var_mangel_text[idx].get().strip():
            self.var_mangel[idx].set(True)   # Text eingegeben -> Mangel automatisch angekreuzt
        self._formular_geaendert()

    def _formular_geaendert(self) -> None:
        if self._lade_formular or self.aktuell is None:
            return
        maengel = {i: self.var_mangel_text[i].get().strip()
                   for i in range(len(MAENGEL)) if self.var_mangel[i].get()}
        durch = self.var_durch.get() == "ja"
        ok = {"auto": None, "ja": True, "nein": False}[self.var_ok.get()]
        # Jede inhaltliche Eingabe am Hydranten nimmt ihn automatisch in die Auswahl
        alt = self.zustand[self.aktuell.datei.name]
        geaendert = (maengel != alt["maengel"] or durch != alt["durchgefuehrt"] or ok != alt["ok"]
                     or self.var_bemerkung.get().strip() != alt["bemerkung"])
        geprueft = self.var_geprueft.get() or geaendert
        if geprueft and not self.var_geprueft.get():
            self._lade_formular = True
            self.var_geprueft.set(True)
            self._lade_formular = False
        z = {"geprueft": geprueft, "maengel": maengel, "bemerkung": self.var_bemerkung.get().strip(),
             "durchgefuehrt": durch, "ok": ok, "bilder": alt["bilder"]}
        self.zustand[self.aktuell.datei.name] = z
        self._aktualisiere_ok(z)
        self._aktualisiere_zeile(self.aktuell.datei.name)

    # ---------- Erstellen ----------
    def _erstellen(self) -> None:
        datum = self.var_datum.get().strip()
        if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", datum):
            messagebox.showerror("Prüfdatum", "Bitte Datum im Format TT.MM.JJJJ eingeben.")
            return
        auswahl = [h for h in self.hydranten if self.zustand[h.datei.name]["geprueft"]]
        if not auswahl:
            messagebox.showinfo("Nichts ausgewählt", "Bitte zuerst die Hydranten auswählen.")
            return
        if self._ziel().resolve() == Path(self.var_ordner.get()).resolve():
            messagebox.showerror("Zielordner", "Der Zielordner darf nicht der Ordner mit den leeren Karten sein.")
            return
        ziel = self._ziel()
        fehlend = [b for h in auswahl for b in self.zustand[h.datei.name]["bilder"] if not Path(b).is_file()]
        if fehlend:
            messagebox.showerror("Bilder fehlen", "Diese Bilder wurden nicht gefunden:\n\n" + "\n".join(fehlend))
            return
        vorhanden = [h for h in auswahl if (ziel / h.datei.name).exists()]
        if vorhanden and not messagebox.askyesno(
                "Überschreiben?", f"{len(vorhanden)} Karte(n) existieren bereits im Zielordner.\nÜberschreiben?"):
            return
        zs = [self.zustand[h.datei.name] for h in auswahl]
        nd = sum(not z["durchgefuehrt"] for z in zs)
        nio = sum(z["durchgefuehrt"] and not in_ordnung(z) for z in zs)
        if not messagebox.askyesno(
                "Erstellen", f"{len(auswahl)} Prüfkarte(n) erstellen?\n\n"
                             f"in Ordnung: {len(zs) - nd - nio}\nnicht in Ordnung: {nio}\n"
                             f"nicht durchgeführt: {nd}\n"
                             f"Bilder: {sum(len(z['bilder']) for z in zs)}\n\n"
                             f"Zielordner: {ziel}\n"
                             f"Datum: {datum}\nBearbeitet durch: {self.var_bearbeiter.get()}\n"
                             f"Gesamtdauer: {self.var_dauer.get()} h"):
            return

        fehler, zeilen = [], []
        for h in auswahl:
            z = self.zustand[h.datei.name]
            try:
                fuelle_karte(h, ziel / h.datei.name, z["maengel"], datum,
                             self.var_bearbeiter.get().strip(), self.var_dauer.get().strip(), z["bemerkung"],
                             durchgefuehrt=z["durchgefuehrt"], in_ordnung=in_ordnung(z))
                bildnamen = []
                for nr, quelle in enumerate(z["bilder"], start=1):
                    name = h.bildname(nr, Path(quelle).suffix)
                    shutil.copy2(quelle, ziel / name)
                    bildnamen.append(name)
            except Exception as ex:  # noqa: BLE001
                fehler.append(f"{h.datei.name}: {ex}")
                continue
            zeilen.append([
                datum, h.id, h.bemerkung, h.gemeinde, h.strasse, h.nummer,
                ergebnis_text(z),
                " | ".join(f"{MAENGEL[i]}" + (f": {t}" if t else "") for i, t in sorted(z["maengel"].items())),
                z["bemerkung"], h.datei.name, " | ".join(bildnamen),
            ])
        self._schreibe_ergebnisse(ziel / ERGEBNIS_DATEI, zeilen)
        self._speichere()
        self._fuelle_liste()
        text = f"{len(zeilen)} Prüfkarte(n) erstellt in:\n{ziel}"
        if fehler:
            messagebox.showwarning("Teilweise fehlgeschlagen", text + "\n\nFehler:\n" + "\n".join(fehler))
        else:
            messagebox.showinfo("Fertig", text)

    @staticmethod
    def _schreibe_ergebnisse(datei: Path, zeilen: list[list[str]]) -> None:
        if not zeilen:
            return
        neu = not datei.exists()
        with open(datei, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if neu:
                w.writerow(["Prüfdatum", "ID", "Hydrant", "Gemeinde", "Straße", "Nr", "Ergebnis",
                            "Mängel", "Bemerkung", "Datei", "Bilder"])
            w.writerows(zeilen)

    def _speichere(self) -> None:
        self.einst.update(ordner=self.var_ordner.get() or self.einst.get("ordner", ""), ziel=self.var_ziel.get().strip(),
                          bearbeiter=self.var_bearbeiter.get(), dauer=self.var_dauer.get())
        speichere_einstellungen(self.einst)

    # ---------- FeuerON ----------
    def _feueron(self) -> None:
        datum = self.var_datum.get().strip()
        ziel = self._ziel()
        auswahl = [h for h in self.hydranten if self.zustand[h.datei.name]["geprueft"]]
        if not auswahl:
            messagebox.showinfo("Nichts ausgewählt", "Bitte zuerst die Hydranten auswählen.")
            return
        ohne_karte = [h for h in auswahl if not (ziel / h.datei.name).exists()]
        if ohne_karte:
            messagebox.showerror("Karten fehlen", "Bitte zuerst die Prüfkarten erstellen. Es fehlen:\n\n"
                                 + "\n".join(h.anzeige for h in ohne_karte))
            return
        FeuerOnDialog(self, auswahl, datum, ziel)

    def destroy(self) -> None:
        self._speichere()
        super().destroy()


class EinstellungenDialog(tk.Toplevel):
    """Angaben der eigenen Feuerwehr; das Programm ist auf keine Ortswehr voreingestellt."""

    def __init__(self, app: App, erststart: bool) -> None:
        super().__init__(app)
        self.app = app
        self.title("Einstellungen – eigene Feuerwehr")
        self.transient(app)
        self.resizable(False, False)
        e = app.einst
        self.v = {"bearbeiter": tk.StringVar(value=app.var_bearbeiter.get()),
                  "dauer": tk.StringVar(value=app.var_dauer.get()),
                  **{k: tk.StringVar(value=e.get(k, "")) for k in ("kuerzel", "plz", "ort", "ortsteil")},
                  "schema_brunnen": tk.StringVar(value=e.get("schema_brunnen") or bm.SCHEMA_STANDARD)}
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        if erststart:
            ttk.Label(f, text="Willkommen bei HydraCheck!\nBitte die Angaben der eigenen Feuerwehr eintragen. "
                              "Sie lassen sich später über „Einstellungen…“ ändern.",
                      justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        vorgabe_brunnen = ("Wird bei „Neuer Brunnen…“ vorausgefüllt und für das Beispiel der Kennung verwendet. "
                           "Kann leer bleiben.")
        zeilen = [
            ("Feuerwehr („Bearbeitet durch“):", "bearbeiter", 32, "z. B. FFW Musterdorf – steht auf den Prüfkarten",
             "Name der eigenen Feuerwehr. Steht auf jeder Prüfkarte im Feld „Bearbeitet durch“ und lässt sich im "
             "Hauptfenster vor dem Erstellen noch ändern. Pflichtfeld."),
            ("Gesamtdauer je Karte (h):", "dauer", 6, "Vorgabe für die Prüfkarten",
             "Zeitaufwand je Hydrant in Stunden (z. B. 0,7), der auf jede Karte geschrieben wird. "
             "Im Hauptfenster änderbar."),
            ("Kürzel für Löschbrunnen:", "kuerzel", 8, "z. B. MSD – für {Kürzel} im Schema",
             "Kurzzeichen der eigenen Feuerwehr bzw. des Orts, höchstens 8 Buchstaben oder Ziffern. "
             "Wird im Schema für {Kürzel} eingesetzt."),
            ("Schema Löschbrunnen-Kennung:", "schema_brunnen", 32, None,
             "Bauplan für die Kennung neuer Löschbrunnen (Feld „Identifikation“ in FeuerON, höchstens 35 Zeichen). "
             "„Vorschlag“ beim Anlegen eines Brunnens nutzt dieses Schema. Bestehende Kennungen werden nie "
             "umbenannt."),
            ("PLZ (neue Brunnen):", "plz", 8, "Vorgaben für „Neuer Brunnen…“", vorgabe_brunnen),
            ("Ort:", "ort", 32, "", vorgabe_brunnen),
            ("Ortsteil:", "ortsteil", 32, "", vorgabe_brunnen),
        ]
        i = 1
        for text, key, breite, hinweis, tipp in zeilen:
            beschriftung(f, text, tipp).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(f, textvariable=self.v[key], width=breite).grid(row=i, column=1, sticky="w", pady=2)
            if hinweis:
                ttk.Label(f, text=hinweis, foreground="#555").grid(row=i, column=2, sticky="w", padx=(6, 0))
            if key == "schema_brunnen":
                sf = ttk.Frame(f)
                sf.grid(row=i, column=2, sticky="w", padx=(6, 0))
                ttk.Button(sf, text="Standard", command=lambda: self.v["schema_brunnen"].set(bm.SCHEMA_STANDARD)
                           ).pack(side="left")
                self.lbl_bsp = ttk.Label(sf, text="", foreground="#555")
                self.lbl_bsp.pack(side="left", padx=(6, 0))
                i += 1
                ttk.Label(f, foreground="#555", justify="left", text=(
                    "Platzhalter: " + "  ".join(f"{{{p}}}" for p in bm.PLATZHALTER) + "\n"
                    "{Nr} ist Pflicht: laufende Nummer, zweistellig (01, 02 …), je gleicher übriger Kennung. "
                    "Leere Angaben fallen samt doppeltem Trennzeichen weg.")
                          ).grid(row=i, column=1, columnspan=2, sticky="w", pady=(0, 4))
            i += 1
        for k in ("kuerzel", "schema_brunnen", "ort", "ortsteil"):
            self.v[k].trace_add("write", lambda *_: self._beispiel())
        self._beispiel()
        i = self._baue_faelligkeit(f, i)
        self._baue_zugang(f, i)
        u = ttk.Frame(self, padding=(12, 0, 12, 12))
        u.pack(fill="x")
        ttk.Button(u, text="Speichern", command=self._ok).pack(side="right")
        if not erststart:
            ttk.Button(u, text="Abbrechen", command=self.destroy).pack(side="right", padx=6)
        hilfe.mittig(self)
        self.grab_set()

    def _baue_faelligkeit(self, f: ttk.Frame, zeile: int) -> int:
        e = self.app.einst
        namen = {j: n for n, j in faelligkeit.ABSTAENDE.items()}
        z = ttk.LabelFrame(f, text="Fälligkeit der Prüfungen", padding=8)
        z.grid(row=zeile, column=0, columnspan=3, sticky="we", pady=(12, 0))
        self.v_abstand = {}
        for r, (art, text) in enumerate([("hydranten", "Prüfabstand Hydranten:"),
                                         ("brunnen", "Prüfabstand Löschbrunnen:")]):
            jahre, vorwarnung = faelligkeit.einstellungen(e, art)
            beschriftung(z, text, "Nach dieser Zeit ab der letzten Prüfung ist die nächste fällig. "
                                  + faelligkeit.ERKLAERUNG).grid(row=r, column=0, sticky="w", pady=2)
            self.v_abstand[art] = tk.StringVar(value=namen[jahre])
            ttk.Combobox(z, textvariable=self.v_abstand[art], values=list(faelligkeit.ABSTAENDE), state="readonly",
                         width=10).grid(row=r, column=1, sticky="w", pady=2)
        beschriftung(z, "Vorwarnzeit (Monate):", "So lange vor dem Fälligkeitsdatum wird die Zeile orange. "
                                                 "0 bis 12.").grid(row=2, column=0, sticky="w", pady=2)
        self.v_vorwarnung = tk.StringVar(value=str(faelligkeit.einstellungen(e, "hydranten")[1]))
        ttk.Spinbox(z, from_=0, to=12, textvariable=self.v_vorwarnung, width=5).grid(row=2, column=1, sticky="w",
                                                                                      pady=2)
        return zeile + 1

    def _baue_zugang(self, f: ttk.Frame, zeile: int) -> None:
        try:
            gespeichert = zugang.lesen()
        except OSError:
            gespeichert = None
        org = self.app.einst.get("organisation", "")
        self.var_merken = tk.BooleanVar(value=bool(gespeichert and org))
        self.var_org = tk.StringVar(value=org)
        self.var_benutzer = tk.StringVar(value=gespeichert[0] if gespeichert else "")
        self.var_passwort = tk.StringVar(value=gespeichert[1] if gespeichert else "")
        z = ttk.LabelFrame(f, text="FeuerON-Anmeldung (optional)", padding=8)
        z.grid(row=zeile, column=0, columnspan=3, sticky="we", pady=(12, 0))
        ttk.Checkbutton(z, text="Zugangsdaten speichern und automatisch anmelden", variable=self.var_merken,
                        command=self._zugang_status).grid(row=0, column=0, columnspan=2, sticky="w")
        beschriftung(z, "Gemeinde/Stadt:", "Genau wie in der Auswahlliste auf der FeuerON-Anmeldeseite. "
                                           "Tippen filtert die Liste.").grid(row=1, column=0, sticky="w", pady=2)
        self.cb_org = ttk.Combobox(z, textvariable=self.var_org, values=ORGANISATIONEN, width=40)
        self.cb_org.grid(row=1, column=1, sticky="w", pady=2)
        self.cb_org.bind("<KeyRelease>", self._org_filter)
        ttk.Label(z, text="Benutzername:").grid(row=2, column=0, sticky="w", pady=2)
        self.ent_benutzer = ttk.Entry(z, textvariable=self.var_benutzer, width=30)
        self.ent_benutzer.grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(z, text="Passwort:").grid(row=3, column=0, sticky="w", pady=2)
        self.ent_passwort = ttk.Entry(z, textvariable=self.var_passwort, width=30, show="•")
        self.ent_passwort.grid(row=3, column=1, sticky="w", pady=2)
        ttk.Label(z, foreground="#555", justify="left", wraplength=560, text=(
            f"Freiwillig. Gespeichert wird verschlüsselt {zugang.SPEICHERORT} – nicht in einer Datei "
            "des Programms.\n"
            "Ohne gespeicherte Zugangsdaten, oder wenn die automatische Anmeldung nicht klappt, meldest du dich "
            "wie bisher selbst im Browserfenster an.")).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._zugang_status()

    def _zugang_status(self) -> None:
        zustand = "normal" if self.var_merken.get() else "disabled"
        self.cb_org.config(state=zustand)
        self.ent_benutzer.config(state=zustand)
        self.ent_passwort.config(state=zustand)

    def _org_filter(self, e) -> None:
        if e.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
            return
        t = self.var_org.get().strip().lower()
        self.cb_org.config(values=[o for o in ORGANISATIONEN if t in o.lower()] if t else ORGANISATIONEN)

    def _zugang_speichern(self) -> bool:
        if not self.var_merken.get():
            try:
                zugang.loeschen()
            except OSError as ex:
                messagebox.showerror("Zugangsdaten", f"Löschen fehlgeschlagen: {ex}", parent=self)
                return False
            self.app.einst["organisation"] = ""
            return True
        org = self.var_org.get().strip()
        benutzer, passwort = self.var_benutzer.get().strip(), self.var_passwort.get()
        if org not in ORGANISATIONEN:
            messagebox.showerror("Zugangsdaten", "Bitte die Gemeinde/Stadt aus der Liste wählen "
                                                 "(wie auf der FeuerON-Anmeldeseite).", parent=self)
            return False
        if not benutzer or not passwort:
            messagebox.showerror("Zugangsdaten", "Bitte Benutzername und Passwort eintragen – oder "
                                                 "„Zugangsdaten speichern“ abwählen.", parent=self)
            return False
        try:
            zugang.speichern(benutzer, passwort)
        except OSError as ex:
            messagebox.showerror("Zugangsdaten", f"Speichern fehlgeschlagen: {ex}", parent=self)
            return False
        self.app.einst["organisation"] = org
        return True

    def _beispiel(self) -> None:
        schema = self.v["schema_brunnen"].get()
        fehler = bm.schema_fehler(schema)
        if fehler:
            self.lbl_bsp.config(text=fehler, foreground="#b00000")
            return
        bsp = bm.schema_beispiel(schema, self.v["kuerzel"].get().strip().upper(), self.v["ort"].get().strip(),
                                 self.v["ortsteil"].get().strip())
        self.lbl_bsp.config(text=f"z. B. {bsp}", foreground="#555")

    def _ok(self) -> None:
        w = {k: v.get().strip() for k, v in self.v.items()}
        w["kuerzel"] = w["kuerzel"].upper()
        if not w["bearbeiter"]:
            messagebox.showerror("Einstellungen", "Bitte den Namen der Feuerwehr eintragen.", parent=self)
            return
        if not re.fullmatch(r"[A-Z0-9ÄÖÜ]{0,8}", w["kuerzel"]):
            messagebox.showerror("Einstellungen", "Kürzel bitte nur aus Buchstaben/Ziffern, höchstens 8 Zeichen.",
                                 parent=self)
            return
        fehler = bm.schema_fehler(w["schema_brunnen"])
        if fehler:
            messagebox.showerror("Einstellungen", f"Schema Löschbrunnen-Kennung: {fehler}", parent=self)
            return
        v = self.v_vorwarnung.get().strip()
        if not v.isdigit() or int(v) > 12:
            messagebox.showerror("Einstellungen", "Vorwarnzeit bitte als ganze Zahl von 0 bis 12 Monaten.",
                                 parent=self)
            return
        if not self._zugang_speichern():
            return
        w["vorwarnung_monate"] = int(v)
        for art, var in self.v_abstand.items():
            w[f"abstand_{art}"] = faelligkeit.ABSTAENDE[var.get()]
        self.app.var_bearbeiter.set(w.pop("bearbeiter"))
        self.app.var_dauer.set(w.pop("dauer"))
        self.app.einst.update(w, eingerichtet=True)
        self.app._speichere()
        self.app.faelligkeit_neu()
        self.destroy()


class FeuerOnDialog(tk.Toplevel):
    """Überträgt die ausgewählten Hydranten als Prüfung nach FeuerON."""

    def __init__(self, app: App, auswahl: list[Hydrant], datum: str, ziel: Path) -> None:
        super().__init__(app)
        self.app, self.datum, self.ziel = app, datum, ziel
        self.title("Nach FeuerON übertragen")
        self.geometry("720x560")
        self.transient(app)
        self.q: queue.Queue = queue.Queue()
        self.laeuft = False

        zs = {h.datei.name: app.zustand[h.datei.name] for h in auswahl}
        self.liste = [h for h in auswahl if zs[h.datei.name]["durchgefuehrt"]]
        nicht = len(auswahl) - len(self.liste)
        ohne = [h for h in self.liste if not feueron.kennung(h.bemerkung)]
        self.liste = [h for h in self.liste if feueron.kennung(h.bemerkung)]

        f = ttk.Frame(self, padding=8)
        f.pack(fill="x")
        beschriftung(f, "Intervall:", hilfe.INTERVALL).grid(row=0, column=0, sticky="w")
        self.var_intervall = tk.StringVar(value=app.einst.get("intervall") or feueron.INTERVALLE[0])
        ttk.Combobox(f, textvariable=self.var_intervall, values=feueron.INTERVALLE, state="readonly",
                     width=30).grid(row=0, column=1, sticky="w", padx=4)
        beschriftung(f, "Prüfer:", hilfe.PRUEFER).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.var_pruefer = tk.StringVar(value=app.einst.get("pruefer", ""))
        ttk.Entry(f, textvariable=self.var_pruefer, width=32).grid(row=1, column=1, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(f, text="(leer = Name des angemeldeten FeuerON-Kontos)", foreground="#555").grid(
            row=1, column=2, sticky="w")
        beschriftung(f, "Uhrzeit:", hilfe.UHRZEIT).grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.var_zeit = tk.StringVar(value=app.einst.get("zeit", "12:00"))
        ttk.Entry(f, textvariable=self.var_zeit, width=8).grid(row=2, column=1, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(f, text="(Pflichtfeld in FeuerON)", foreground="#555").grid(row=2, column=2, sticky="w")
        self.var_test = tk.BooleanVar(value=False)
        tf = ttk.Frame(f)
        tf.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Checkbutton(tf, text="Nur testen: Formulare ausfüllen, aber nicht speichern",
                        variable=self.var_test).pack(side="left")
        hilfe.fragezeichen(tf, hilfe.NUR_TESTEN + " „Funktionstüchtig“ wird dabei nicht verändert.").pack(
            side="left", padx=(3, 0))
        info = f"Prüfdatum {datum} · {len(self.liste)} Hydrant(en) werden übertragen"
        if nicht:
            info += f" · {nicht} nicht durchgeführt (werden ausgelassen)"
        if ohne:
            info += f" · {len(ohne)} ohne Hydrantennummer in der Bemerkung (ausgelassen)"
        ttk.Label(f, text=info).grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(self, text="Wichtig: Bei sichtbarem Browser während des Übertragens nicht im Browserfenster klicken oder scrollen – "
                             "das Programm bedient FeuerON selbst.", foreground="#b00000",
                  font=(hilfe.SCHRIFT, 9, "bold"), wraplength=680, justify="left").pack(anchor="w", padx=8,
                                                                                     pady=(0, 6))
        self._ergebnis = None

        self.txt = tk.Text(self, height=18, state="disabled", wrap="word")
        self.txt.pack(fill="both", expand=True, padx=8)
        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        self.btn = ttk.Button(u, text="Übertragen", command=self._start)
        self.btn.pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self._schliessen)
        self.zugang = zugang.fuer_anmeldung(app.einst.get("organisation", ""))
        bo, self.var_unsichtbar = hilfe.browser_option(u, app.einst, self.zugang)
        bo.pack(side="left")
        self._log(zugang.hinweis(self.zugang))
        self._log(hilfe.VERSIONSHINWEIS)
        hilfe.mittig(self)

    def _log(self, text: str) -> None:
        self.txt.config(state="normal")
        self.txt.insert("end", text + "\n")
        self.txt.see("end")
        self.txt.config(state="disabled")

    def _schliessen(self) -> None:
        if self.laeuft and not messagebox.askyesno("Abbrechen?", "Übertragung läuft noch. Fenster trotzdem schließen?",
                                                   parent=self):
            return
        self.destroy()

    def _eintraege(self) -> list[tuple[Hydrant, feueron.Eintrag]]:
        res = []
        for h in self.liste:
            z = self.app.zustand[h.datei.name]
            befund = "; ".join(MAENGEL[i] + (f": {t}" if t else "") for i, t in sorted(z["maengel"].items()))
            bemerkung = z["bemerkung"]
            if len(befund) > feueron.MAX_BEFUND:   # Befund ist kurz: volle Liste in die Bemerkung
                bemerkung = befund + (f"\n{bemerkung}" if bemerkung else "")
                befund = "Mängel " + ", ".join(f"{i + 1:02d}" for i in sorted(z["maengel"])) + " (siehe Bemerkung)"
            res.append((h, feueron.Eintrag(
                kennung=feueron.kennung(h.bemerkung), datum=self.datum, zeit=self.var_zeit.get().strip(),
                intervall=self.var_intervall.get(),
                pruefer=self.var_pruefer.get().strip(), befund=befund or "ohne Mängel",
                bemerkung=bemerkung, bestanden=in_ordnung(z), dokument=self.ziel / h.datei.name)))
        return res

    def _start(self) -> None:
        if not self.liste:
            messagebox.showinfo("Nichts zu übertragen", "Keine passenden Hydranten ausgewählt.", parent=self)
            return
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", self.var_zeit.get().strip()):
            messagebox.showerror("Uhrzeit", "Bitte Uhrzeit im Format HH:MM eingeben.", parent=self)
            return
        if len(self.var_pruefer.get().strip()) > feueron.MAX_PRUEFER:
            messagebox.showerror("Prüfer", f"Höchstens {feueron.MAX_PRUEFER} Zeichen.", parent=self)
            return
        test = self.var_test.get()
        if not test and not messagebox.askyesno(
                "Übertragen", f"{len(self.liste)} Prüfung(en) mit Datum {self.datum} in FeuerON speichern?\n\n"
                              "Bei „nicht in Ordnung“ wird zusätzlich „Funktionstüchtig“ am Hydranten entfernt.",
                parent=self):
            return
        self.app.einst["intervall"] = self.var_intervall.get()
        self.app.einst["zeit"] = self.var_zeit.get().strip()
        self.app.einst["pruefer"] = self.var_pruefer.get().strip()
        if self.zugang:
            self.app.einst["browser_unsichtbar"] = self.var_unsichtbar.get()
        self.unsichtbar = bool(self.zugang) and self.var_unsichtbar.get()
        self.btn.state(["disabled"])
        self.laeuft = True
        threading.Thread(target=self._arbeit, args=(self._eintraege(), test), daemon=True).start()
        self.after(200, self._abholen)

    def _arbeit(self, eintraege: list, test: bool) -> None:
        log = lambda t: self.q.put(("log", t))  # noqa: E731
        fo = feueron.FeuerOn(log)
        ok = fehler = 0
        zeilen = []
        try:
            fo.start(self.unsichtbar)
            fo.anmelden(self.zugang)
            # FeuerON-Version prüfen; die Oberfläche entscheidet, ob es weitergeht (Rückfrage vor echtem Speichern)
            fertig, antwort = threading.Event(), {}
            self.q.put(("version", fo.feueron_version(), fertig, antwort, not test))
            if not fertig.wait(timeout=900) or antwort.get("abbruch"):   # Zeitablauf: Fenster wurde geschlossen
                log("Abgebrochen – nichts übertragen.")
                return
            pruefer = next((e.pruefer for _, e in eintraege if e.pruefer), "") or fo.kontoname()
            log(f"Prüfer: {pruefer or '(leer)'}")
            for h, e in eintraege:
                e.pruefer = pruefer
                try:
                    text = fo.trage_ein(e, speichern=not test)
                    ok += 1
                except Exception as ex:  # noqa: BLE001
                    text = f"FEHLER: {ex}"
                    fehler += 1
                log(f"{e.kennung} ({h.strasse}): {text}")
                zeilen.append(f"{self.datum};{e.kennung};{h.datei.name};{'Test' if test else 'gespeichert'};{text}")
            self.q.put(("ergebnis", (ok, fehler, test)))
        except Exception as ex:  # noqa: BLE001
            log(f"Abbruch: {ex}")
        finally:
            fo.beenden()
            if zeilen and not test:
                try:
                    with open(self.ziel / "FeuerON-Übertragung.csv", "a", encoding="utf-8-sig") as f:
                        f.write("\n".join(zeilen) + "\n")
                except OSError:
                    pass
            self.q.put(("ende", f"Fertig: {ok} erfolgreich, {fehler} Fehler."))

    def _meldung(self) -> None:
        erg, self._ergebnis = self._ergebnis, None
        if erg is None:
            messagebox.showerror("Abgebrochen", "Übertragung abgebrochen – Details im Protokoll.", parent=self)
            return
        ok, fehler, test = erg
        if fehler:
            messagebox.showwarning("Fertig mit Fehlern",
                                   f"{ok} erfolgreich, {fehler} Fehler – Details im Protokoll.", parent=self)
        elif test:
            messagebox.showinfo("Test erfolgreich", f"Test erfolgreich ({ok} Hydrant(en)) – nichts gespeichert.",
                                parent=self)
        else:
            messagebox.showinfo("Fertig", f"Fertig – {ok} Prüfung(en) in FeuerON übertragen.", parent=self)

    def _version(self, version: str, fertig: threading.Event, antwort: dict, echt: bool) -> None:
        try:
            if not hilfe.version_rueckfrage(self, self._log, self.app.einst, speichere_einstellungen, version, echt):
                antwort["abbruch"] = True
        finally:
            fertig.set()

    def _abholen(self) -> None:
        try:
            while True:
                art, *daten = self.q.get_nowait()
                if art == "ergebnis":
                    self._ergebnis = daten[0]
                    continue
                if art == "version":
                    self._version(*daten)
                    continue
                text = daten[0]
                self._log(text)
                if art == "ende":
                    self.laeuft = False
                    self.btn.state(["!disabled"])
                    self._meldung()
                    return
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self._abholen)


def main() -> None:
    App().mainloop()
