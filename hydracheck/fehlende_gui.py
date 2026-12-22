"""Fenster „Fehlende Hydranten“: Hydranten ohne CUN-Prüfkarte erfassen und als Excel-Liste ausgeben."""
from __future__ import annotations

import copy
import re
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import brunnen as bm
from . import fehlende as fm
from . import karte
from . import hilfe
from .hilfe import beschriftung, bildtypen
from .pruefkarte import MAENGEL

BILDTYPEN = bildtypen("jpg jpeg png heic bmp gif tif tiff")


class FehlendeDialog(tk.Toplevel):
    """Liste der erfassten Hydranten ohne Prüfkarte."""

    def __init__(self, app, datei: Path) -> None:
        super().__init__(app)
        self.app, self.datei = app, datei
        self.title("Fehlende Hydranten (ohne CUN-Prüfkarte)")
        self.geometry("860x460")
        self.transient(app)
        try:
            self.liste, self.letzte_nr = fm.lade(datei)
        except (OSError, ValueError, AttributeError, TypeError) as ex:
            messagebox.showerror("Fehlende Hydranten", f"Datei nicht lesbar:\n{datei}\n\n{ex}", parent=self)
            self.after(10, self.destroy)   # nicht weiterarbeiten, sonst würde die Datei überschrieben
            self.liste, self.letzte_nr = [], 0

        ttk.Label(self, padding=(8, 8, 8, 4), justify="left", wraplength=830, text=(
            "Hydranten, die vor Ort gefunden wurden, für die es aber keine Prüfkarte gibt. „Excel schreiben…“ "
            "erstellt eine Liste für den Netzbetreiber CUN und kopiert die Fotos in denselben Ordner, "
            "z. B. auf den USB-Stick.")).pack(anchor="w")
        f = ttk.Frame(self, padding=(8, 0))
        f.pack(fill="both", expand=True)
        spalten = (("nr", "Nr.", 40), ("datum", "Erfasst", 80), ("adresse", "Straße / Lage", 210),
                   ("ort", "Ort", 130), ("art", "Art", 120), ("dn", "Nennweite", 75), ("maengel", "Mängel", 60),
                   ("fotos", "Fotos", 50))
        self.tv = ttk.Treeview(f, columns=[s[0] for s in spalten], show="headings", selectmode="browse")
        for sp, text, breite in spalten:
            self.tv.heading(sp, text=text)
            self.tv.column(sp, width=breite, anchor="center" if sp in ("nr", "maengel", "fotos") else "w")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", lambda e: self._bearbeiten())

        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        ttk.Button(u, text="Neu…", command=self._neu).pack(side="left")
        ttk.Button(u, text="Bearbeiten…", command=self._bearbeiten).pack(side="left", padx=(6, 0))
        ttk.Button(u, text="Löschen", command=self._loeschen).pack(side="left", padx=(6, 0))
        ttk.Button(u, text="Schließen", command=self.destroy).pack(side="right")
        ttk.Button(u, text="Excel schreiben…", command=self._excel).pack(side="right", padx=(0, 6))
        self.lbl = ttk.Label(u, text="", foreground="#555")
        self.lbl.pack(side="left", padx=(12, 0))
        self._fuellen()
        hilfe.mittig(self)

    def _fuellen(self, auswahl: int | None = None) -> None:
        self.tv.delete(*self.tv.get_children())
        for h in sorted(self.liste, key=lambda x: x.nr):
            self.tv.insert("", "end", iid=str(h.nr), values=(
                h.nr, h.datum, h.adresse, " ".join(t for t in (h.ort, h.ortsteil) if t), h.art, h.dn,
                len(h.maengel), len(h.bilder)))
        if auswahl is not None and self.tv.exists(str(auswahl)):
            self.tv.selection_set(str(auswahl))
            self.tv.see(str(auswahl))
        self.lbl.config(text=f"{len(self.liste)} erfasst · gespeichert in {self.datei.name}")

    def _gewaehlt(self) -> fm.FehlenderHydrant | None:
        sel = self.tv.selection()
        return next((h for h in self.liste if str(h.nr) == sel[0]), None) if sel else None

    def _speichern(self) -> bool:
        try:
            fm.speichere(self.datei, self.liste, self.letzte_nr)
            return True
        except OSError as ex:
            messagebox.showerror("Speichern", f"Speichern fehlgeschlagen:\n{ex}", parent=self)
            return False

    def uebernehmen(self, h: fm.FehlenderHydrant) -> None:
        self.liste = [x for x in self.liste if x.nr != h.nr] + [h]
        self.letzte_nr = max(self.letzte_nr, h.nr)
        self._speichern()
        self._fuellen(h.nr)

    def _neu(self) -> None:
        e = self.app.einst
        h = fm.FehlenderHydrant(nr=self.letzte_nr + 1, datum=self.app.var_datum.get().strip(),
                                erfasst_durch=self.app.var_bearbeiter.get().strip(), ort=e.get("ort", ""),
                                ortsteil=e.get("ortsteil", ""))
        ErfassenDialog(self, h, neu=True)

    def _bearbeiten(self) -> None:
        h = self._gewaehlt()
        if h:
            ErfassenDialog(self, copy.deepcopy(h), neu=False)

    def _loeschen(self) -> None:
        h = self._gewaehlt()
        if h and messagebox.askyesno("Löschen", f"Nr. {h.nr} ({h.adresse or 'ohne Adresse'}) aus der Liste "
                                                "löschen?\n\nDie Originalfotos bleiben erhalten.", parent=self):
            self.liste.remove(h)
            self._speichern()
            self._fuellen()

    def _startordner(self) -> str:
        kandidaten = []
        if self.app.var_ordner.get().strip():
            kandidaten.append(self.app._ziel())
            kandidaten.append(Path(self.app.var_ordner.get().strip()))
        if self.app.einst.get("ordner"):
            kandidaten.append(Path(self.app.einst["ordner"]))
        return str(next((k for k in kandidaten if k.is_dir()), Path.home()))

    def _excel(self) -> None:
        if not self.liste:
            messagebox.showinfo("Excel schreiben", "Es ist noch kein Hydrant erfasst.", parent=self)
            return
        name = re.sub(r"[^\wÄÖÜäöüß-]+", "_", self.app.var_bearbeiter.get().strip()).strip("_")
        vorschlag = f"Fehlende_Hydranten{'_' + name if name else ''}_{date.today():%Y-%m-%d}.xlsx"
        datei = filedialog.asksaveasfilename(parent=self, title="Excel-Liste speichern (z. B. auf dem USB-Stick)",
                                             initialdir=self._startordner(), initialfile=vorschlag,
                                             defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if not datei:
            return
        try:
            fehlend = fm.excel_schreiben(self.liste, Path(datei))
        except PermissionError:
            messagebox.showerror("Excel schreiben", "Die Datei ist gesperrt – ist sie noch in Excel geöffnet?",
                                 parent=self)
            return
        except OSError as ex:
            messagebox.showerror("Excel schreiben", f"Schreiben fehlgeschlagen:\n{ex}", parent=self)
            return
        fotos = sum(len(h.bilder) for h in self.liste) - len(fehlend)
        text = f"{len(self.liste)} Hydrant(en) und {fotos} Foto(s) gespeichert in:\n{Path(datei).parent}"
        if fehlend:
            messagebox.showwarning("Excel schreiben", text + "\n\nDiese Fotos wurden nicht gefunden:\n\n"
                                   + "\n".join(fehlend), parent=self)
        else:
            messagebox.showinfo("Excel schreiben", text, parent=self)


class ErfassenDialog(tk.Toplevel):
    """Einen Hydranten ohne Prüfkarte erfassen oder ändern."""

    def __init__(self, liste: FehlendeDialog, h: fm.FehlenderHydrant, neu: bool) -> None:
        super().__init__(liste)
        self.liste, self.h = liste, h
        self.title(f"Fehlender Hydrant Nr. {h.nr}" + (" – neu" if neu else ""))
        self.transient(liste)
        self.resizable(False, False)
        self.v = {k: tk.StringVar(value=getattr(h, k)) for k in
                  ("datum", "erfasst_durch", "ort", "ortsteil", "strasse", "hausnr", "lat", "lon", "art", "dn",
                   "schild", "bemerkung")}
        self.var_link = tk.StringVar()

        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        z = 0

        def zeile(text, widget, hinweis="", tipp=""):
            nonlocal z
            beschriftung(f, text, tipp).grid(row=z, column=0, sticky="nw", pady=2)
            widget.grid(row=z, column=1, sticky="we", pady=2)
            if hinweis:
                ttk.Label(f, text=hinweis, foreground="#555").grid(row=z, column=2, sticky="w", padx=(6, 0))
            z += 1

        zeile("Erfasst am:", ttk.Entry(f, textvariable=self.v["datum"], width=12), "TT.MM.JJJJ")
        zeile("Erfasst durch:", ttk.Entry(f, textvariable=self.v["erfasst_durch"]))
        zeile("Straße:", ttk.Entry(f, textvariable=self.v["strasse"]), "ohne Straße: unten die Lage beschreiben")
        zeile("Hausnummer:", ttk.Entry(f, textvariable=self.v["hausnr"], width=8), "nächstgelegene")
        zeile("Ort:", ttk.Entry(f, textvariable=self.v["ort"]))
        zeile("Ortsteil:", ttk.Entry(f, textvariable=self.v["ortsteil"]))
        self.txt_lage = tk.Text(f, height=2, width=44, wrap="word")
        self.txt_lage.insert("1.0", h.lage)
        zeile("Lagebeschreibung:", self.txt_lage, "",
              "Wo genau liegt der Hydrant? z. B. „Gehweg vor Nr. 12, linke Straßenseite“ oder "
              "„Feldweg hinter dem Sportplatz“.")
        lf = ttk.Frame(f)
        ttk.Entry(lf, textvariable=self.var_link, width=36).pack(side="left", fill="x", expand=True)
        ttk.Button(lf, text="Übernehmen", command=self._link).pack(side="left", padx=(4, 0))
        ttk.Button(lf, text="Karte…", command=self._karte).pack(side="left", padx=(4, 0))
        zeile("Google-Maps-Link:", lf, "langen Link oder „Breite, Länge“",
              "Hydrant in Google Maps anklicken, den langen Link aus der Adresszeile des Browsers kopieren und hier "
              "einfügen; „Übernehmen“ trägt Breiten- und Längengrad ein. Kurzlinks (maps.app.goo.gl) enthalten "
              "keine Koordinaten. Alternativ in Google Maps rechtsklicken und die Koordinaten einfügen. Einfacher: "
              "„Karte…“ öffnet eine Karte (OpenStreetMap), ein Klick setzt den Punkt.")
        zeile("Breitengrad:", ttk.Entry(f, textvariable=self.v["lat"], width=14), "z. B. 52.123456")
        zeile("Längengrad:", ttk.Entry(f, textvariable=self.v["lon"], width=14), "z. B. 10.123456")
        zeile("Art:", ttk.Combobox(f, textvariable=self.v["art"], values=fm.ARTEN, state="readonly", width=20))
        zeile("Nennweite:", ttk.Combobox(f, textvariable=self.v["dn"], values=fm.DURCHMESSER, width=12), "",
              "Durchmesser des Anschlusses, wenn bekannt (steht meist auf dem Hinweisschild). Auswahl oder eigener "
              "Wert.")
        zeile("Hinweisschild:", ttk.Entry(f, textvariable=self.v["schild"]), "Angaben/Nummer, falls vorhanden",
              "Was auf dem Hydranten-Hinweisschild steht, z. B. Nennweite und Abstände, oder eine Nummer. "
              "Hilft dem Netzbetreiber beim Zuordnen.")
        f.columnconfigure(1, weight=1)

        mr = ttk.LabelFrame(f, text="Mängel (leer = ohne Mängel)", padding=6)
        mr.grid(row=z, column=0, columnspan=3, sticky="we", pady=(6, 0))
        z += 1
        self.var_m = []
        for i, text in enumerate(MAENGEL):
            v = tk.BooleanVar(value=i in h.maengel)
            self.var_m.append(v)
            ttk.Checkbutton(mr, text=text, variable=v).grid(row=i % 9, column=i // 9, sticky="w", padx=(0, 12))
        zeile("Bemerkung:", ttk.Entry(f, textvariable=self.v["bemerkung"]))

        bf = ttk.LabelFrame(f, text="Fotos (werden beim Schreiben der Excel-Liste mitkopiert)", padding=6)
        bf.grid(row=z, column=0, columnspan=3, sticky="we", pady=(6, 0))
        self.lb = tk.Listbox(bf, height=3, width=70)
        self.lb.pack(side="left", fill="x", expand=True)
        for b in h.bilder:
            self.lb.insert("end", b)
        kb = ttk.Frame(bf)
        kb.pack(side="left", padx=(6, 0))
        ttk.Button(kb, text="Hinzufügen…", command=self._bild_neu).pack(fill="x")
        ttk.Button(kb, text="Entfernen", command=self._bild_weg).pack(fill="x", pady=(4, 0))

        u = ttk.Frame(self, padding=(10, 0, 10, 10))
        u.pack(fill="x")
        ttk.Button(u, text="Übernehmen", command=self._ok).pack(side="right")
        ttk.Button(u, text="Abbrechen", command=self.destroy).pack(side="right", padx=6)
        hilfe.mittig(self)
        self.grab_set()

    def _link(self) -> None:
        text = self.var_link.get().strip()
        k = bm.koordinaten(text)
        if not k:
            hinweis = ("Kurzlinks (maps.app.goo.gl) enthalten keine Koordinaten. Bitte den Link im Browser öffnen "
                       "und die lange Adresse kopieren, oder in Google Maps auf den Punkt rechtsklicken und die "
                       "Koordinaten kopieren.") if "goo.gl" in text else "Im Link wurden keine Koordinaten gefunden."
            messagebox.showwarning("Google Maps", hinweis, parent=self)
            return
        self.v["lat"].set(k[0])
        self.v["lon"].set(k[1])

    def _karte(self) -> None:
        m = karte.mitte((x.lat, x.lon) for x in self.liste.liste)
        eigene = [(*k, f"Fehlender Hydrant Nr. {x.nr}\n{' '.join(t for t in (x.strasse, x.hausnr) if t) or x.lage}")
                  for x in self.liste.liste if x is not self.h and (k := karte.koordinaten(x.lat, x.lon))]
        k = karte.waehlen(self, self.v["lat"].get(), self.v["lon"].get(), self.liste.app.einst, m, eigene,
                          "Schon erfasste fehlende Hydranten")
        from .app import speichere_einstellungen   # hier, weil app.py dieses Modul importiert
        speichere_einstellungen(self.liste.app.einst)            # zuletzt gezeigte Kartenansicht merken
        if k:
            self.v["lat"].set(k[0])
            self.v["lon"].set(k[1])

    def _bild_neu(self) -> None:
        for d in filedialog.askopenfilenames(parent=self, title="Fotos zum Hydranten auswählen", filetypes=BILDTYPEN):
            if d not in self.lb.get(0, "end"):
                self.lb.insert("end", d)

    def _bild_weg(self) -> None:
        for i in reversed(self.lb.curselection()):
            self.lb.delete(i)

    def _ok(self) -> None:
        w = {k: v.get().strip() for k, v in self.v.items()}
        lage = self.txt_lage.get("1.0", "end").strip()
        try:
            datetime.strptime(w["datum"], "%d.%m.%Y")
        except ValueError:
            messagebox.showerror("Erfasst am", "Bitte Datum im Format TT.MM.JJJJ eingeben.", parent=self)
            return
        if not w["strasse"] and not lage:
            messagebox.showerror("Lage", "Bitte Straße oder Lagebeschreibung eintragen.", parent=self)
            return
        for key, name, grenze in (("lat", "Breitengrad", 90), ("lon", "Längengrad", 180)):
            if w[key]:
                zahl = bm.zahl(w[key])
                if zahl is None or not -grenze <= zahl <= grenze:
                    messagebox.showerror("Koordinaten", f"{name} bitte als Dezimalzahl, z. B. 52.123456.",
                                         parent=self)
                    return
                w[key] = w[key].replace(",", ".")
        if bool(w["lat"]) != bool(w["lon"]):
            messagebox.showerror("Koordinaten", "Bitte Breiten- und Längengrad eintragen (oder beide leer lassen).",
                                 parent=self)
            return
        fehlend = [b for b in self.lb.get(0, "end") if not Path(b).is_file()]
        if fehlend and not messagebox.askyesno("Fotos fehlen", "Diese Fotos wurden nicht gefunden:\n\n"
                                               + "\n".join(fehlend) + "\n\nTrotzdem übernehmen?", parent=self):
            return
        for k, wert in w.items():
            setattr(self.h, k, wert)
        self.h.lage = lage
        self.h.maengel = [i for i, v in enumerate(self.var_m) if v.get()]
        self.h.bilder = list(self.lb.get(0, "end"))
        self.liste.uebernehmen(self.h)
        self.destroy()
