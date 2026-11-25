"""Desktop-Oberfläche: Hydranten auswählen, Mängel erfassen, Prüfkarten ausfüllen."""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .pruefkarte import MAENGEL, Hydrant, fuelle_karte, lese_karte

logging.getLogger("pypdf").setLevel(logging.ERROR)

AUSGABE_ORDNER = "Ausgefüllt"
ERGEBNIS_DATEI = "Prüfergebnisse.csv"
EINSTELLUNGEN = Path(os.environ.get("APPDATA", Path.home())) / "FeuerOnAbgleich" / "einstellungen.json"
STANDARD = {"ordner": "", "ziel": "", "bearbeiter": "FFW Musterdorf", "dauer": "0,7"}


def lade_einstellungen() -> dict:
    try:
        return {**STANDARD, **json.loads(EINSTELLUNGEN.read_text(encoding="utf-8"))}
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
        self.title("FeuerON-Abgleich – Hydrantenprüfung")
        self.geometry("1250x760")
        self.minsize(1000, 650)

        self.einst = lade_einstellungen()
        self.hydranten: list[Hydrant] = []
        self.zustand: dict[str, dict] = {}   # Dateiname -> {geprueft, maengel{idx:text}, bemerkung}
        self.aktuell: Hydrant | None = None
        self._lade_formular = False

        self.var_ordner = tk.StringVar(value=self.einst["ordner"])
        self.var_ziel = tk.StringVar(value=self.einst["ziel"])   # leer = Unterordner "Ausgefüllt"
        self.var_datum = tk.StringVar(value=date.today().strftime("%d.%m.%Y"))
        self.var_bearbeiter = tk.StringVar(value=self.einst["bearbeiter"])
        self.var_dauer = tk.StringVar(value=self.einst["dauer"])
        self.var_filter = tk.StringVar()
        self.var_filter.trace_add("write", lambda *_: self._fuelle_liste())

        self._baue_oberflaeche()
        if self.var_ordner.get():
            self.after(100, self._lade_ordner)

    # ---------- Aufbau ----------
    def _baue_oberflaeche(self) -> None:
        oben = ttk.Frame(self, padding=8)
        oben.pack(fill="x")
        ttk.Label(oben, text="Ordner mit Prüfkarten:").grid(row=0, column=0, sticky="w")
        ttk.Entry(oben, textvariable=self.var_ordner, width=70).grid(row=0, column=1, sticky="we", padx=4)
        ttk.Button(oben, text="Wählen…", command=self._waehle_ordner).grid(row=0, column=2)
        ttk.Button(oben, text="Neu laden", command=self._lade_ordner).grid(row=0, column=3, padx=4)
        ttk.Label(oben, text="Zielordner:").grid(row=1, column=0, sticky="w", pady=(4, 0))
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

        einst = ttk.Frame(self, padding=(8, 0, 8, 8))
        einst.pack(fill="x")
        for i, (text, var, breite) in enumerate([
            ("Prüfdatum:", self.var_datum, 12),
            ("Bearbeitet durch:", self.var_bearbeiter, 28),
            ("Gesamtdauer (h):", self.var_dauer, 6),
        ]):
            ttk.Label(einst, text=text).grid(row=0, column=2 * i, sticky="w", padx=(0 if i == 0 else 16, 4))
            ttk.Entry(einst, textvariable=var, width=breite).grid(row=0, column=2 * i + 1)

        haupt = ttk.PanedWindow(self, orient="horizontal")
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

        spalten = ("geprueft", "gemeinde", "strasse", "nr", "ergebnis", "status")
        self.liste = ttk.Treeview(links, columns=spalten, show="headings", selectmode="browse")
        for sp, text, breite in [
            ("geprueft", "Geprüft", 60), ("gemeinde", "Gemeinde", 120), ("strasse", "Straße", 180),
            ("nr", "Nr.", 50), ("ergebnis", "Ergebnis", 110), ("status", "Karte", 90),
        ]:
            self.liste.heading(sp, text=text)
            self.liste.column(sp, width=breite, anchor="center" if sp in ("geprueft", "nr") else "w")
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
        self.lbl_titel = ttk.Label(rechts, text="Kein Hydrant ausgewählt", font=("Segoe UI", 11, "bold"))
        self.lbl_titel.pack(anchor="w")
        self.lbl_info = ttk.Label(rechts, text="", foreground="#555")
        self.lbl_info.pack(anchor="w", pady=(0, 4))

        self.var_geprueft = tk.BooleanVar()
        ttk.Checkbutton(rechts, text="Dieser Hydrant wurde geprüft", variable=self.var_geprueft,
                        command=self._formular_geaendert).pack(anchor="w", pady=(0, 4))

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

        unten = ttk.Frame(self, padding=8)
        unten.pack(fill="x")
        self.lbl_status = ttk.Label(unten, text="")
        self.lbl_status.pack(side="left")
        self.btn_erstellen = ttk.Button(unten, text="Prüfkarten erstellen", command=self._erstellen)
        self.btn_erstellen.pack(side="right")

    # ---------- Zielordner ----------
    def _ziel(self) -> Path:
        z = self.var_ziel.get().strip()
        return Path(z) if z else Path(self.var_ordner.get()).joinpath(AUSGABE_ORDNER)

    def _ziel_geaendert(self) -> None:
        hinweis = "" if self.var_ziel.get().strip() else f"Standard: {self._ziel()}"
        self.lbl_ziel.config(text=hinweis)
        if self.hydranten:
            self._fuelle_liste()

    def _waehle_ziel(self) -> None:
        pfad = filedialog.askdirectory(initialdir=str(self._ziel()) if self._ziel().exists() else None)
        if pfad:
            self.var_ziel.set(pfad)

    # ---------- Laden ----------
    def _waehle_ordner(self) -> None:
        pfad = filedialog.askdirectory(initialdir=self.var_ordner.get() or None)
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
        self.zustand = {h.datei.name: {"geprueft": False, "maengel": {}, "bemerkung": ""} for h in self.hydranten}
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
            self.liste.insert("", "end", iid=h.datei.name, values=self._zeile(h, ziel))
        if auswahl and self.liste.exists(auswahl):
            self.liste.focus(auswahl)
            self.liste.selection_set(auswahl)
        self._aktualisiere_status()

    def _zeile(self, h: Hydrant, ziel: Path) -> tuple:
        z = self.zustand[h.datei.name]
        if not z["geprueft"]:
            ergebnis = ""
        elif z["maengel"]:
            ergebnis = f"{len(z['maengel'])} Mangel/Mängel"
        else:
            ergebnis = "ohne Mängel"
        karte = "erstellt" if (ziel / h.datei.name).exists() else ""
        return ("☑" if z["geprueft"] else "☐", h.gemeinde, h.strasse, h.nummer, ergebnis, karte)

    def _aktualisiere_zeile(self, name: str) -> None:
        if self.liste.exists(name):
            h = next(x for x in self.hydranten if x.datei.name == name)
            self.liste.item(name, values=self._zeile(h, self._ziel()))
        self._aktualisiere_status()

    def _aktualisiere_status(self) -> None:
        n = sum(z["geprueft"] for z in self.zustand.values())
        m = sum(bool(z["geprueft"] and z["maengel"]) for z in self.zustand.values())
        self.lbl_status.config(text=f"{len(self.hydranten)} Hydranten geladen · {n} als geprüft markiert · davon {m} mit Mängeln")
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
            self.zustand[h.datei.name]["geprueft"] = wert
            if not wert:
                self.zustand[h.datei.name]["maengel"] = {}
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
            z = {"geprueft": False, "maengel": {}, "bemerkung": ""}
        else:
            self.lbl_titel.config(text=h.anzeige)
            self.lbl_info.config(text=f"{h.bemerkung}   ·   ID {h.id}   ·   letzte Prüfung {h.letzte_pruefung or '–'}")
            z = self.zustand[h.datei.name]
        self.var_geprueft.set(z["geprueft"])
        for i in range(len(MAENGEL)):
            vorhanden = h is not None and i in h.maengel_felder
            for w in self.wid_mangel[i]:
                w.state(["!disabled"] if vorhanden else ["disabled"])
            self.var_mangel[i].set(i in z["maengel"])
            self.var_mangel_text[i].set(z["maengel"].get(i, ""))
        self.var_bemerkung.set(z["bemerkung"])
        self._lade_formular = False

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
        geprueft = self.var_geprueft.get() or bool(maengel)
        if geprueft and not self.var_geprueft.get():
            self._lade_formular = True
            self.var_geprueft.set(True)
            self._lade_formular = False
        self.zustand[self.aktuell.datei.name] = {
            "geprueft": geprueft, "maengel": maengel, "bemerkung": self.var_bemerkung.get().strip()}
        self._aktualisiere_zeile(self.aktuell.datei.name)

    # ---------- Erstellen ----------
    def _erstellen(self) -> None:
        datum = self.var_datum.get().strip()
        if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", datum):
            messagebox.showerror("Prüfdatum", "Bitte Datum im Format TT.MM.JJJJ eingeben.")
            return
        auswahl = [h for h in self.hydranten if self.zustand[h.datei.name]["geprueft"]]
        if not auswahl:
            messagebox.showinfo("Nichts ausgewählt", "Bitte zuerst die geprüften Hydranten markieren.")
            return
        if self._ziel().resolve() == Path(self.var_ordner.get()).resolve():
            messagebox.showerror("Zielordner", "Der Zielordner darf nicht der Ordner mit den leeren Karten sein.")
            return
        ziel = self._ziel()
        vorhanden = [h for h in auswahl if (ziel / h.datei.name).exists()]
        if vorhanden and not messagebox.askyesno(
                "Überschreiben?", f"{len(vorhanden)} Karte(n) existieren bereits im Zielordner.\nÜberschreiben?"):
            return
        ohne = sum(not self.zustand[h.datei.name]["maengel"] for h in auswahl)
        if not messagebox.askyesno(
                "Erstellen", f"{len(auswahl)} Prüfkarte(n) erstellen?\n\n"
                             f"ohne Mängel: {ohne}\nmit Mängeln: {len(auswahl) - ohne}\n\n"
                             f"Zielordner: {ziel}\n"
                             f"Datum: {datum}\nBearbeitet durch: {self.var_bearbeiter.get()}\n"
                             f"Gesamtdauer: {self.var_dauer.get()} h"):
            return

        fehler, zeilen = [], []
        for h in auswahl:
            z = self.zustand[h.datei.name]
            try:
                fuelle_karte(h, ziel / h.datei.name, z["maengel"], datum,
                             self.var_bearbeiter.get().strip(), self.var_dauer.get().strip(), z["bemerkung"])
            except Exception as ex:  # noqa: BLE001
                fehler.append(f"{h.datei.name}: {ex}")
                continue
            zeilen.append([
                datum, h.id, h.bemerkung, h.gemeinde, h.strasse, h.nummer,
                "mit Mängeln" if z["maengel"] else "ohne Mängel",
                " | ".join(f"{MAENGEL[i]}" + (f": {t}" if t else "") for i, t in sorted(z["maengel"].items())),
                z["bemerkung"], h.datei.name,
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
                            "Mängel", "Bemerkung", "Datei"])
            w.writerows(zeilen)

    def _speichere(self) -> None:
        speichere_einstellungen({"ordner": self.var_ordner.get(),
                                 "ziel": self.var_ziel.get().strip(),
                                 "bearbeiter": self.var_bearbeiter.get(),
                                 "dauer": self.var_dauer.get()})

    def destroy(self) -> None:
        self._speichere()
        super().destroy()


def main() -> None:
    App().mainloop()
