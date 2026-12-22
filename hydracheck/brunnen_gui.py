"""Reiter „Löschbrunnen“: aus FeuerON laden, prüfen, Stammdaten pflegen, zurück nach FeuerON."""
from __future__ import annotations

import copy
import queue
import re
import threading
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import brunnen as bm
from . import brunnen_import as bi
from . import faelligkeit, feueron, hilfe, karte, zugang
from .feueron import Stammdaten
from .hilfe import beschriftung

BILDTYPEN = hilfe.bildtypen("jpg jpeg png gif bmp")
PE5 = ("Eingangsdruck bei 5 bar Ausgangsdruck", "PE5")
PE8 = ("Eingangsdruck bei 8 bar Ausgangsdruck", "PE8")


class BrunnenTab(ttk.Frame):
    def __init__(self, master, app, datei: Path) -> None:
        super().__init__(master)
        self.app, self.datei = app, datei
        self.brunnen: list[bm.Brunnen] = bm.lade(datei)
        self.aktuell: bm.Brunnen | None = None
        self._laden = False
        self.var_datum = tk.StringVar(value=date.today().strftime("%d.%m.%Y"))
        self._baue()
        self._fuelle_liste()
        self._zeige(None)

    # ---------- Aufbau ----------
    def _baue(self) -> None:
        oben = ttk.Frame(self, padding=8)
        oben.pack(fill="x")
        ttk.Label(oben, text="Prüfdatum:").pack(side="left")
        ttk.Entry(oben, textvariable=self.var_datum, width=12).pack(side="left", padx=(4, 16))
        ttk.Button(oben, text="Aus FeuerON laden…", command=lambda: self._feueron("laden")).pack(side="left")
        ttk.Button(oben, text="Neuer Brunnen…", command=self._neu).pack(side="left", padx=(16, 0))
        ttk.Button(oben, text="Importieren…", command=lambda: ImportDialog(self)).pack(side="left", padx=4)
        ttk.Button(oben, text="Excel-Export…", command=self._excel).pack(side="left")
        self.btn_stamm = ttk.Button(oben, text="Stammdaten bearbeiten…", command=self._bearbeiten)
        self.btn_stamm.pack(side="left", padx=4)
        self.btn_weg = ttk.Button(oben, text="Neuen Brunnen verwerfen", command=self._verwerfen)
        self.btn_weg.pack(side="left")
        ttk.Button(oben, text="Liste leeren…", command=self._leeren).pack(side="right")
        hilfe.fragezeichen(oben, faelligkeit.ERKLAERUNG).pack(side="right", padx=(0, 16))
        ttk.Button(oben, text="Prüfdaten aus FeuerON…", command=self.app.pruefdaten_laden).pack(side="right")

        haupt = ttk.PanedWindow(self, orient="horizontal")
        haupt.pack(fill="both", expand=True, padx=8)

        links = ttk.Frame(haupt)
        haupt.add(links, weight=1)
        spalten = ("auswahl", "kennung", "lage", "letzte", "faellig", "maengel", "status")
        self.liste = ttk.Treeview(links, columns=spalten, show="headings", selectmode="browse")
        for sp, text, breite in [("auswahl", "Geprüft", 60), ("kennung", "Kennung", 180), ("lage", "Lage", 140),
                                 ("letzte", "Letzte Prüfung", 95), ("faellig", "Fällig am", 85),
                                 ("maengel", "Offene M.", 70), ("status", "Status", 140)]:
            self.liste.heading(sp, text=text)
            self.liste.column(sp, width=breite, anchor="center" if sp in ("auswahl", "maengel") else "w")
        self.liste.heading("faellig", command=self._sortiere_faellig)
        hilfe.farben_faellig(self.liste)
        sb = ttk.Scrollbar(links, orient="vertical", command=self.liste.yview)
        self.liste.configure(yscrollcommand=sb.set)
        self.liste.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.liste.bind("<<TreeviewSelect>>", self._auswahl)
        self.liste.bind("<Button-1>", self._klick)
        self.liste.bind("<Double-1>", lambda e: self._bearbeiten()
                        if self.liste.identify_column(e.x) != "#1" else None)

        r = ttk.Frame(haupt, padding=(8, 0, 0, 0))
        haupt.add(r, weight=1)
        self.lbl_titel = ttk.Label(r, text="", font=(hilfe.SCHRIFT, 11, "bold"))
        self.lbl_titel.pack(anchor="w")
        self.lbl_info = ttk.Label(r, text="", foreground="#555", justify="left")
        self.lbl_info.pack(anchor="w", pady=(0, 4))
        self.var_aktiv = tk.BooleanVar()
        self.cb_aktiv = ttk.Checkbutton(r, text="Geprüft – Prüfung nach FeuerON übertragen",
                                        variable=self.var_aktiv, command=self._geaendert)
        self.cb_aktiv.pack(anchor="w", pady=(0, 4))

        pp = ttk.LabelFrame(r, text="Prüfpunkte", padding=6)
        pp.pack(fill="x")
        self.var_punkt = {}
        self.wid: list = []
        for zeile, punkt in enumerate(bm.PRUEFPUNKTE):
            ttk.Label(pp, text=f"{punkt}:").grid(row=zeile, column=0, sticky="w")
            v = tk.StringVar(value=bm.ZUSTAENDE[0])
            self.var_punkt[punkt] = v
            for sp, zustand in enumerate(bm.ZUSTAENDE, start=1):
                rb = ttk.Radiobutton(pp, text=zustand, value=zustand, variable=v, command=self._geaendert)
                rb.grid(row=zeile, column=sp, sticky="w", padx=(8, 0))
                self.wid.append(rb)
        n = len(bm.PRUEFPUNKTE)
        beschriftung(pp, "Liefert Wasser:", "„sehr schlecht“ oder „Nein“ ergänzt einen neuen Mangel und macht "
                                            "„Prüfung bestanden“ (bei „automatisch“) zu Nein.").grid(row=n, column=0,
                                                                                            sticky="w", pady=(4, 0))
        self.var_wasser = tk.StringVar(value="ja")
        for sp, (text, wert) in enumerate([("Ja", "ja"), ("sehr schlecht", "schlecht"), ("Nein", "nein")], start=1):
            rb = ttk.Radiobutton(pp, text=text, value=wert, variable=self.var_wasser, command=self._geaendert)
            rb.grid(row=n, column=sp, sticky="w", padx=(8, 0), pady=(4, 0))
            self.wid.append(rb)
        self.var_d5, self.var_d8 = tk.StringVar(), tk.StringVar()
        for i, (text, var) in enumerate([("Eingangsdruck bei 5 bar:", self.var_d5),
                                         ("Eingangsdruck bei 8 bar:", self.var_d8)], start=n + 1):
            beschriftung(pp, text, "Am Pumpeneingang abgelesener Druck, während die Pumpe 5 bzw. 8 bar "
                                   "Ausgangsdruck liefert – beim Saugen meist negativ, z. B. -0,4. Wird in FeuerON "
                                   "als Prüfwert PE5 bzw. PE8 gespeichert. Leer = nicht gemessen."
                         ).grid(row=i, column=0, sticky="w", pady=(4, 0))
            e = ttk.Entry(pp, textvariable=var, width=8)
            e.grid(row=i, column=1, sticky="w", padx=(8, 0), pady=(4, 0))
            ttk.Label(pp, text="bar Ausgangsdruck  (Wert in bar, z. B. -0,4)", foreground="#555").grid(
                row=i, column=2, columnspan=3, sticky="w", padx=(4, 0), pady=(4, 0))
            var.trace_add("write", lambda *_: self._geaendert())
            self.wid.append(e)

        bm_rahmen = ttk.LabelFrame(r, text="Bestehende Mängel (alle außer „Erledigt“)", padding=6)
        bm_rahmen.pack(fill="both", expand=True, pady=(6, 0))
        self.lst_m = ttk.Treeview(bm_rahmen, columns=("nr", "status", "datum", "mangel", "aktion"),
                                  show="headings", height=4, selectmode="extended")
        for sp, text, breite in [("nr", "Nr.", 40), ("status", "Status", 95), ("datum", "Datum", 80),
                                 ("mangel", "Mangel", 200), ("aktion", "Bei Prüfung", 80)]:
            self.lst_m.heading(sp, text=text)
            self.lst_m.column(sp, width=breite, anchor="w")
        kn = ttk.Frame(bm_rahmen)
        kn.pack(side="bottom", fill="x", pady=(4, 0))
        beschriftung(kn, "Markierte Mängel:",
                     "„Bestätigen“: Mangel besteht weiter; beim Übertragen kommt der Vermerk „bestätigt bei "
                     "Prüfung am …“ in die Bemerkung. „Erledigt“: Status in FeuerON wird „Erledigt“. "
                     "Mehrere Mängel lassen sich mit Strg oder Umschalt markieren.").pack(side="left")
        for text, aktion in [("Bestätigen", bm.BESTAETIGT), ("Erledigt", bm.ERLEDIGEN), ("Keine Änderung", None)]:
            b = ttk.Button(kn, text=text, command=lambda a=aktion: self._mangel_aktion(a))
            b.pack(side="left", padx=(6, 0))
            self.wid.append(b)
        self.lst_m.pack(side="top", fill="both", expand=True)

        ttk.Label(r, text="Neue Mängel (eine Zeile je Mangel; Prüfpunkte oben werden automatisch ergänzt):").pack(
            anchor="w", pady=(6, 0))
        self.txt_weitere = tk.Text(r, height=3, wrap="word")
        self.txt_weitere.pack(fill="x")
        self.txt_weitere.bind("<KeyRelease>", lambda e: self._geaendert())
        self.txt_weitere.bind("<FocusOut>", lambda e: self._geaendert())

        ttk.Label(r, text="Bemerkung zur Prüfung:").pack(anchor="w", pady=(6, 0))
        self.var_bem = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.var_bem)
        e.pack(fill="x")
        self.var_bem.trace_add("write", lambda *_: self._geaendert())
        self.wid.append(e)

        ok = ttk.Frame(r)
        ok.pack(fill="x", pady=(6, 0))
        beschriftung(ok, "Prüfung bestanden:",
                     "„automatisch“: Ja, außer der Brunnen liefert kein oder nur sehr schlecht Wasser – andere "
                     "Mängel allein machen ihn nicht unbrauchbar. Von Hand änderbar. Bei bestandener Prüfung setzt "
                     "FeuerON „Funktionstüchtig“ selbst auf Ja.").pack(side="left")
        self.var_ok = tk.StringVar(value="auto")
        for text, wert in [("automatisch", "auto"), ("Ja", "ja"), ("Nein", "nein")]:
            rb = ttk.Radiobutton(ok, text=text, value=wert, variable=self.var_ok, command=self._geaendert)
            rb.pack(side="left", padx=(8, 0))
            self.wid.append(rb)
        self.lbl_ok = ttk.Label(ok, text="", foreground="#555")
        self.lbl_ok.pack(side="left", padx=(12, 0))

        unten = ttk.Frame(self, padding=8)
        unten.pack(fill="x")
        self.lbl_status = ttk.Label(unten, text="")
        self.lbl_status.pack(side="left")
        ttk.Button(unten, text="Nach FeuerON übertragen…", command=lambda: self._feueron("uebertragen")).pack(
            side="right")

    # ---------- Liste ----------
    def _iid(self, b: bm.Brunnen) -> str:
        return str(id(b))

    def _fuelle_liste(self) -> None:
        sel = self._iid(self.aktuell) if self.aktuell else None
        self.liste.delete(*self.liste.get_children())
        for b in self.brunnen:
            self.liste.insert("", "end", iid=self._iid(b), values=self._zeile(b), tags=(self._faellig(b)[1],))
        if sel and self.liste.exists(sel):
            self.liste.selection_set(sel)
            self.liste.focus(sel)
        self._status()

    def _zeile(self, b: bm.Brunnen) -> tuple:
        return ("☑" if b.pruefung.aktiv else "☐", b.stamm.kennung, b.lage(), self.letzte(b) or "–",
                self._faellig(b)[0] or "nie geprüft", len(b.offene) or "", b.status())

    def _aktualisiere(self, b: bm.Brunnen) -> None:
        if self.liste.exists(self._iid(b)):
            self.liste.item(self._iid(b), values=self._zeile(b), tags=(self._faellig(b)[1],))
        self._status()

    def _excel(self) -> None:
        if not self.brunnen:
            messagebox.showinfo("Excel-Export", "Die Liste ist leer – zuerst „Aus FeuerON laden…“.", parent=self)
            return
        name = re.sub(r"[^\wÄÖÜäöüß-]+", "_", self.app.var_bearbeiter.get().strip()).strip("_")
        datei = filedialog.asksaveasfilename(
            parent=self, title="Löschbrunnen als Excel speichern", defaultextension=".xlsx",
            initialfile=f"Loeschbrunnen{'_' + name if name else ''}_{date.today():%Y-%m-%d}.xlsx",
            filetypes=[("Excel", "*.xlsx")])
        if not datei:
            return
        try:
            bi.liste_schreiben(self.brunnen, Path(datei), lambda b: (self.letzte(b), *self._faellig(b)))
        except PermissionError:
            messagebox.showerror("Excel-Export", "Die Datei ist gesperrt – ist sie noch in Excel geöffnet?",
                                 parent=self)
            return
        except OSError as ex:
            messagebox.showerror("Excel-Export", f"Schreiben fehlgeschlagen:\n{ex}", parent=self)
            return
        messagebox.showinfo("Excel-Export", f"{len(self.brunnen)} Löschbrunnen gespeichert:\n{datei}", parent=self)

    # ---------- Fälligkeit ----------
    def letzte(self, b: bm.Brunnen) -> str:
        aus_feueron = self.app.pruefdaten.letzte(b.kennung_feueron or b.stamm.kennung) if b.fid else ""
        return faelligkeit.juengste(b.letzte_pruefung, aus_feueron)

    def _faellig(self, b: bm.Brunnen) -> tuple[str, str]:
        jahre, vorwarnung = faelligkeit.einstellungen(self.app.einst, "brunnen")
        return faelligkeit.bewerte(self.letzte(b), jahre, vorwarnung)

    def stufen(self) -> list[str]:
        return [self._faellig(b)[1] for b in self.brunnen]

    def faelligkeit_neu(self) -> None:
        self._fuelle_liste()
        self._zeige(self.aktuell)

    def _sortiere_faellig(self) -> None:
        """Dringendste zuerst; erneuter Klick stellt die gewohnte Reihenfolge wieder her (wird nicht gespeichert)."""
        self._nach_faellig = not getattr(self, "_nach_faellig", False)
        if self._nach_faellig:
            self.brunnen.sort(key=lambda b: faelligkeit.datum(self._faellig(b)[0]) or date.min)
        else:
            self.brunnen.sort(key=lambda b: b.stamm.kennung.lower())
        self._fuelle_liste()

    def _status(self) -> None:
        n = sum(b.pruefung.aktiv for b in self.brunnen)
        neu = sum(b.fid is None for b in self.brunnen)
        g = sum(b.geaendert for b in self.brunnen)
        faellig = faelligkeit.zaehle(self.stufen())
        self.lbl_status.config(text=f"{len(self.brunnen)} Löschbrunnen · {n} geprüft · {neu} neu · {g} geändert"
                                    + ("" if self.brunnen else " – zuerst „Aus FeuerON laden…“")
                                    + (f" · Fällig: {faellig}" if faellig else ""))

    def _klick(self, e) -> None:
        if self.liste.identify_column(e.x) == "#1" and self.liste.identify_region(e.x, e.y) == "cell":
            b = self._finde(self.liste.identify_row(e.y))
            if b:
                b.pruefung.aktiv = not b.pruefung.aktiv
                self._speichere()
                self._aktualisiere(b)
                if b is self.aktuell:
                    self._zeige(b)

    def _finde(self, iid: str) -> bm.Brunnen | None:
        return next((b for b in self.brunnen if self._iid(b) == iid), None)

    def _auswahl(self, _e=None) -> None:
        sel = self.liste.selection()
        self._zeige(self._finde(sel[0]) if sel else None)

    # ---------- Formular ----------
    def _zeige(self, b: bm.Brunnen | None) -> None:
        self.aktuell = b
        self._laden = True
        p = b.pruefung if b else bm.Pruefung()
        if b is None:
            self.lbl_titel.config(text="Kein Brunnen ausgewählt")
            self.lbl_info.config(text="")
        else:
            s = b.stamm
            self.lbl_titel.config(text=f"{s.kennung}  ·  {b.lage()}")
            koord = f"{s.lat}, {s.lon}" if s.lat and s.lon else "keine Koordinaten"
            self.lbl_info.config(text=f"{s.typ}  ·  Wasserlieferung {s.wasserlieferung or '–'} l/min  ·  {koord}\n"
                                      f"Funktionstüchtig: {'ja' if s.funktion else 'nein'}  ·  "
                                      f"letzte Prüfung {self.letzte(b) or '–'}  ·  "
                                      f"fällig {self._faellig(b)[0] or 'jetzt'}"
                                      + ("  ·  noch nicht in FeuerON" if b.fid is None else "")
                                      + f"\n{b.bild_text()}"
                                      + (f"  ·  neues Bild wird übertragen: {Path(b.bild).name}" if b.bild else ""))
        zustand = ["!disabled"] if b else ["disabled"]
        for w in self.wid + [self.cb_aktiv]:
            w.state(zustand)
        self.txt_weitere.config(state="normal" if b else "disabled")
        self.btn_stamm.state(zustand)
        self.btn_weg.state(["!disabled"] if b and b.fid is None else ["disabled"])
        self.var_aktiv.set(p.aktiv)
        for punkt, v in self.var_punkt.items():
            v.set(p.punkte.get(punkt, bm.ZUSTAENDE[0]))
        self.var_wasser.set(p.wasser)
        self.var_d5.set(p.druck5)
        self.var_d8.set(p.druck8)
        self.var_bem.set(p.bemerkung)
        self.var_ok.set("auto" if p.ok is None else ("ja" if p.ok else "nein"))
        self.txt_weitere.config(state="normal")
        self.txt_weitere.delete("1.0", "end")
        self.txt_weitere.insert("1.0", p.weitere)
        if not b:
            self.txt_weitere.config(state="disabled")
        self._zeige_maengel(b)
        self._zeige_ok(b)
        self._laden = False

    def _zeige_maengel(self, b: bm.Brunnen | None) -> None:
        self.lst_m.delete(*self.lst_m.get_children())
        for m in (b.offene if b else []):
            self.lst_m.insert("", "end", iid=m.nr, values=(m.nr, m.status, m.datum, m.text,
                                                            b.pruefung.aktionen.get(m.nr, "")))

    def _zeige_ok(self, b: bm.Brunnen | None) -> None:
        if not b:
            self.lbl_ok.config(text="")
            return
        neu = b.pruefung.neue_maengel()
        text = (f"→ {'Ja' if b.bestanden() else 'Nein'}"
                if b.pruefung.ok is None else "")
        if neu:
            text += f"   neue Mängel: {', '.join(neu)}"
        self.lbl_ok.config(text=text)

    def _mangel_aktion(self, aktion: str | None) -> None:
        b = self.aktuell
        if not b:
            return
        for nr in self.lst_m.selection():
            if aktion:
                b.pruefung.aktionen[nr] = aktion
            else:
                b.pruefung.aktionen.pop(nr, None)
        if aktion:
            b.pruefung.aktiv = True
        self._speichere()
        self._zeige(b)
        self._aktualisiere(b)

    def _geaendert(self) -> None:
        b = self.aktuell
        if self._laden or b is None:
            return
        p = b.pruefung
        neu = dict(punkte={k: v.get() for k, v in self.var_punkt.items()}, wasser=self.var_wasser.get(),
                   druck5=self.var_d5.get().strip(), druck8=self.var_d8.get().strip(),
                   weitere=self.txt_weitere.get("1.0", "end").strip(), bemerkung=self.var_bem.get().strip(),
                   ok={"auto": None, "ja": True, "nein": False}[self.var_ok.get()])
        inhalt = any(getattr(p, k) != v for k, v in neu.items())
        for k, v in neu.items():
            setattr(p, k, v)
        p.aktiv = self.var_aktiv.get() or inhalt   # jede Eingabe nimmt den Brunnen in die Prüfung
        if p.aktiv and not self.var_aktiv.get():
            self._laden = True
            self.var_aktiv.set(True)
            self._laden = False
        self._zeige_ok(b)
        self._aktualisiere(b)
        self._speichere()

    def _speichere(self) -> None:
        try:
            bm.speichere(self.datei, self.brunnen)
        except OSError as ex:
            messagebox.showerror("Speichern", f"Lokale Brunnendaten konnten nicht gespeichert werden:\n{ex}")

    # ---------- Stammdaten ----------
    def _neu(self) -> None:
        StammDialog(self, None)

    def _bearbeiten(self) -> None:
        if self.aktuell:
            StammDialog(self, self.aktuell)

    def _leeren(self) -> None:
        if not self.brunnen:
            return
        offen = [b for b in self.brunnen if b.offen_fuer_feueron()]
        text = f"Alle {len(self.brunnen)} Löschbrunnen aus der Liste entfernen?\n\nIn FeuerON wird nichts gelöscht."
        if offen:
            text += ("\n\nACHTUNG – noch nicht übertragen und danach verloren:\n"
                     + "\n".join(f"• {b.stamm.kennung}: {b.status()}" for b in offen))
        if not messagebox.askyesno("Liste leeren", text, icon="warning" if offen else "question",
                                   default="no" if offen else "yes"):
            return
        self.brunnen = []
        self.aktuell = None
        self._speichere()
        self._fuelle_liste()
        self._zeige(None)

    def _verwerfen(self) -> None:
        b = self.aktuell
        if b and b.fid is None and messagebox.askyesno(
                "Verwerfen", f"Neuen Brunnen „{b.stamm.kennung}“ verwerfen? Er ist noch nicht in FeuerON."):
            self.brunnen.remove(b)
            self.aktuell = None
            self._speichere()
            self._fuelle_liste()
            self._zeige(None)

    def importieren(self, staemme: list[Stammdaten]) -> None:
        """Neue Brunnen aus dem Import übernehmen (lokal; in FeuerON erst beim Übertragen)."""
        for s in staemme:
            self.brunnen.append(bm.Brunnen(stamm=s))
        self.brunnen.sort(key=lambda x: x.stamm.kennung.lower())
        self._speichere()
        self._fuelle_liste()

    def stamm_uebernehmen(self, b: bm.Brunnen | None, s: Stammdaten, bild: str = "") -> None:
        if b is None:
            b = bm.Brunnen(stamm=s, bild=bild)
            self.brunnen.append(b)
            self.brunnen.sort(key=lambda x: x.stamm.kennung.lower())
        else:
            if s != b.stamm:
                b.stamm = s
                b.geaendert = b.fid is not None
            b.bild = bild
        self.aktuell = b
        self._speichere()
        self._fuelle_liste()
        self._zeige(b)

    # ---------- FeuerON ----------
    def _feueron(self, modus: str) -> None:
        if modus == "uebertragen":
            datum = self.var_datum.get().strip()
            if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", datum):
                messagebox.showerror("Prüfdatum", "Bitte Datum im Format TT.MM.JJJJ eingeben.")
                return
            liste = [b for b in self.brunnen if b.offen_fuer_feueron()]
            if not liste:
                messagebox.showinfo("Nichts zu übertragen", "Kein Brunnen ist geprüft, neu oder geändert.")
                return
            for b in liste:
                if b.pruefung.aktiv:
                    for wert, name in ((b.pruefung.druck5, "5 bar"), (b.pruefung.druck8, "8 bar")):
                        if wert and bm.zahl(wert) is None:
                            messagebox.showerror("Eingangsdruck", f"{b.stamm.kennung}: Eingangsdruck bei {name} "
                                                                  f"ist keine Zahl („{wert}“).")
                            return
            BrunnenFeuerOnDialog(self, "uebertragen", liste, datum)
        else:
            BrunnenFeuerOnDialog(self, "laden", [], "")

    def geladen(self, daten: list) -> None:
        self.brunnen = bm.zusammenfuehren(self.brunnen, daten)
        self.aktuell = None
        self._speichere()
        self._fuelle_liste()
        self._zeige(None)

    def uebertragen_ok(self, b: bm.Brunnen, ergebnis: dict) -> None:
        """Ergebnis einer echten Übertragung ins lokale Modell übernehmen."""
        if b not in self.brunnen:
            return
        if ergebnis.get("fid"):
            b.fid = ergebnis["fid"]
        if ergebnis.get("stamm"):
            b.geaendert = False
            b.kennung_feueron = b.stamm.kennung
        if ergebnis.get("bild"):
            b.bild, b.bild_feueron = "", True
        if ergebnis.get("pruefung"):
            datum = ergebnis["pruefung"]
            if feueron._datum_key(datum) >= feueron._datum_key(b.letzte_pruefung or ""):
                b.letzte_pruefung = datum
            for nr, text in ergebnis.get("neue_maengel", []):
                b.maengel.append(feueron.Mangel(nr=nr, status="Neu gemeldet", datum=datum, text=text))
            for nr in ergebnis.get("erledigt", []):
                for m in b.maengel:
                    if m.nr == nr:
                        m.status = feueron.ERLEDIGT
            if ergebnis.get("vollstaendig"):
                b.pruefung = bm.Pruefung()
        self._speichere()
        self._fuelle_liste()
        if b is self.aktuell:
            self._zeige(b)


class StammDialog(tk.Toplevel):
    """Stammdaten eines Löschbrunnens anlegen oder ändern (zunächst nur lokal)."""

    def __init__(self, tab: BrunnenTab, b: bm.Brunnen | None) -> None:
        super().__init__(tab)
        self.tab, self.b = tab, b
        self.title("Neuer Löschbrunnen" if b is None else f"Stammdaten {b.stamm.kennung}")
        self.transient(tab.winfo_toplevel())
        self.resizable(False, False)
        e = tab.app.einst
        s = b.stamm if b else Stammdaten(kennung="", plz=e.get("plz", ""), ort=e.get("ort", ""),
                                         ortsteil=e.get("ortsteil", ""))
        self.v = {k: tk.StringVar(value=getattr(s, k)) for k in
                  ("kennung", "typ", "strasse", "hausnr", "plz", "ort", "ortsteil", "lat", "lon",
                   "wasserlieferung", "leitungsart", "durchmesser")}
        self.var_funktion = tk.BooleanVar(value=s.funktion)
        self.var_link = tk.StringVar()

        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        z = 0

        def zeile(text, widget, hinweis="", tipp=""):
            nonlocal z
            beschriftung(f, text, tipp).grid(row=z, column=0, sticky="w", pady=2)
            widget.grid(row=z, column=1, sticky="we", pady=2)
            if hinweis:
                ttk.Label(f, text=hinweis, foreground="#555").grid(row=z, column=2, sticky="w", padx=(6, 0))
            z += 1

        zeile("Typ:", ttk.Combobox(f, textvariable=self.v["typ"], values=feueron.TYPEN_BRUNNEN,
                                   state="readonly", width=44))
        zeile("Straße:", ttk.Entry(f, textvariable=self.v["strasse"]),
              "ohne Straße: Lagebezeichnung, z. B. „Sportplatz“")
        zeile("Hausnummer:", ttk.Entry(f, textvariable=self.v["hausnr"], width=8), "nächstgelegene")
        kf = ttk.Frame(f)
        ttk.Entry(kf, textvariable=self.v["kennung"], width=36).pack(side="left")
        ttk.Button(kf, text="Vorschlag", command=self._vorschlag).pack(side="left", padx=(4, 0))
        zeile("Identifikation:", kf, f"Schema {e.get('schema_brunnen') or bm.SCHEMA_STANDARD}, "
                                    f"max. {feueron.MAX_KENNUNG} Zeichen",
              f"Kennung des Brunnens in FeuerON (höchstens {feueron.MAX_KENNUNG} Zeichen). „Vorschlag“ bildet sie "
              "nach dem Schema aus den Einstellungen mit der nächsten freien Nummer; Straße und Hausnummer vorher "
              "eintragen. Das Schema lässt sich unter „Einstellungen…“ ändern.")
        self.lbl_laenge = ttk.Label(f, text="", foreground="#555")
        self.lbl_laenge.grid(row=z, column=1, sticky="w")
        z += 1
        self.v["kennung"].trace_add("write", lambda *_: self._laenge())
        zeile("PLZ:", ttk.Entry(f, textvariable=self.v["plz"], width=8))
        zeile("Ort:", ttk.Entry(f, textvariable=self.v["ort"]))
        zeile("Ortsteil:", ttk.Entry(f, textvariable=self.v["ortsteil"]))
        lf = ttk.Frame(f)
        ttk.Entry(lf, textvariable=self.var_link, width=36).pack(side="left", fill="x", expand=True)
        ttk.Button(lf, text="Übernehmen", command=self._link).pack(side="left", padx=(4, 0))
        ttk.Button(lf, text="Karte…", command=self._karte).pack(side="left", padx=(4, 0))
        zeile("Google-Maps-Link:", lf, "langen Link aus der Adresszeile einfügen",
              "Brunnen in Google Maps anklicken, den langen Link aus der Adresszeile des Browsers kopieren und hier "
              "einfügen; „Übernehmen“ trägt Breiten- und Längengrad ein. Kurzlinks (maps.app.goo.gl) enthalten "
              "keine Koordinaten. Alternativ in Google Maps rechtsklicken und die Koordinaten „Breite, Länge“ "
              "einfügen. Einfacher: „Karte…“ öffnet eine Karte (OpenStreetMap), ein Klick setzt den Punkt.")
        zeile("Breitengrad:", ttk.Entry(f, textvariable=self.v["lat"], width=14), "z. B. 52.123456")
        zeile("Längengrad:", ttk.Entry(f, textvariable=self.v["lon"], width=14), "z. B. 10.123456")
        self.txt_lage = tk.Text(f, height=3, width=44, wrap="word")
        self.txt_lage.insert("1.0", s.lage)
        zeile("Genaue Lage:", self.txt_lage)
        zeile("Wasserlieferung:", ttk.Entry(f, textvariable=self.v["wasserlieferung"], width=8), "l/min (Zahl)")
        zeile("Leitungsart:", ttk.Combobox(f, textvariable=self.v["leitungsart"], values=feueron.LEITUNGSARTEN,
                                           state="readonly", width=22))
        zeile("Leitungsdurchmesser:", ttk.Combobox(f, textvariable=self.v["durchmesser"],
                                                   values=feueron.DURCHMESSER, state="readonly", width=8))
        zeile("Funktionstüchtig:", ttk.Checkbutton(f, variable=self.var_funktion), "",
              "Stammdaten-Feld in FeuerON. Wird eine bestandene Prüfung eingetragen, setzt FeuerON es selbst auf Ja.")
        self.var_bild = tk.StringVar(value=b.bild if b else "")
        bf = ttk.Frame(f)
        ttk.Entry(bf, textvariable=self.var_bild, width=36, state="readonly").pack(side="left", fill="x",
                                                                                expand=True)
        ttk.Button(bf, text="Wählen…", command=self._bild_waehlen).pack(side="left", padx=(4, 0))
        ttk.Button(bf, text="Entfernen", command=lambda: self.var_bild.set("")).pack(side="left", padx=(4, 0))
        zeile("Bild:", bf, b.bild_text() if b else "kein Bild in FeuerON (Brunnen neu)",
              "Foto des Brunnens. Wird erst mit „Nach FeuerON übertragen“ als Stammdaten-„Bild“ hochgeladen. "
              "FeuerON speichert nur ein Bild je Brunnen – ein vorhandenes wird ersetzt.")
        f.columnconfigure(1, weight=1)

        u = ttk.Frame(self, padding=(10, 0, 10, 10))
        u.pack(fill="x")
        ttk.Button(u, text="Übernehmen", command=self._ok).pack(side="right")
        ttk.Button(u, text="Abbrechen", command=self.destroy).pack(side="right", padx=6)
        ttk.Label(u, text="Wird erst mit „Nach FeuerON übertragen“ in FeuerON gespeichert.",
                  foreground="#555").pack(side="left")
        self._laenge()
        hilfe.mittig(self)
        self.grab_set()

    def _andere(self) -> list[str]:
        return [x.stamm.kennung for x in self.tab.brunnen if x is not self.b]

    def _laenge(self) -> None:
        n = len(self.v["kennung"].get().strip())
        self.lbl_laenge.config(text=f"{n}/{feueron.MAX_KENNUNG} Zeichen",
                               foreground="#b00" if n > feueron.MAX_KENNUNG else "#555")

    def _vorschlag(self) -> None:
        e = self.tab.app.einst
        schema = e.get("schema_brunnen") or bm.SCHEMA_STANDARD
        fehler = bm.schema_fehler(schema)
        if fehler:
            messagebox.showerror("Vorschlag", f"Schema in den Einstellungen ungültig: {fehler}", parent=self)
            return
        werte = {"Kürzel": e.get("kuerzel", ""), "Straße": self.v["strasse"].get(), "Hausnr": self.v["hausnr"].get(),
                 "Ort": self.v["ort"].get(), "Ortsteil": self.v["ortsteil"].get()}
        k = bm.kennung_vorschlag(werte, self._andere(), schema)
        if not k:
            messagebox.showinfo("Vorschlag", "Bitte zuerst Straße oder Lagebezeichnung eintragen.", parent=self)
            return
        self.v["kennung"].set(k)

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
        m = karte.mitte((b.stamm.lat, b.stamm.lon) for b in self.tab.brunnen)
        eigene = [(*k, f"Löschbrunnen {b.stamm.kennung}\n{b.lage()}") for b in self.tab.brunnen
                  if b is not self.b and (k := karte.koordinaten(b.stamm.lat, b.stamm.lon))]
        k = karte.waehlen(self, self.v["lat"].get(), self.v["lon"].get(), self.tab.app.einst, m, eigene,
                          "Eigene Löschbrunnen")
        from .app import speichere_einstellungen   # hier, weil app.py dieses Modul importiert
        speichere_einstellungen(self.tab.app.einst)            # zuletzt gezeigte Kartenansicht merken
        if k:
            self.v["lat"].set(k[0])
            self.v["lon"].set(k[1])

    def _bild_waehlen(self) -> None:
        alt = self.var_bild.get()
        pfad = filedialog.askopenfilename(parent=self, title="Bild des Löschbrunnens", filetypes=BILDTYPEN,
                                          initialdir=str(Path(alt).parent) if alt else None)
        if not pfad:
            return
        b = self.b
        if b and b.fid and b.bild_feueron is not False and not messagebox.askokcancel(
                "Bild", ("In FeuerON ist für diesen Brunnen schon ein Bild hinterlegt."
                         if b.bild_feueron else "Ob in FeuerON schon ein Bild hinterlegt ist, ist unbekannt.")
                + "\nEin vorhandenes Bild wird beim Übertragen überschrieben.", parent=self):
            return
        self.var_bild.set(str(Path(pfad)))

    def _ok(self) -> None:
        w = {k: v.get().strip() for k, v in self.v.items()}
        fehler = bm.kennung_fehler(w["kennung"], self._andere())
        bild = self.var_bild.get()
        if not fehler and bild and not Path(bild).is_file():
            fehler = f"Bild nicht gefunden:\n{bild}"
        if not fehler and w["typ"] not in feueron.TYPEN_BRUNNEN:
            fehler = "Bitte einen Typ wählen."
        if not fehler and w["wasserlieferung"] and not w["wasserlieferung"].isdigit():
            fehler = "Wasserlieferung bitte als ganze Zahl in l/min eingeben."
        if not fehler and bool(w["lat"]) != bool(w["lon"]):
            fehler = "Bitte Breiten- und Längengrad angeben (oder beide leer lassen)."
        if not fehler and w["lat"]:
            lat, lon = bm.zahl(w["lat"]), bm.zahl(w["lon"])
            if lat is None or lon is None:
                fehler = "Koordinaten bitte als Dezimalzahl, z. B. 52.123456."
            else:
                w["lat"], w["lon"] = f"{lat:.6f}", f"{lon:.6f}"
                if not (47 <= lat <= 55.5 and 5.5 <= lon <= 15.5) and not messagebox.askyesno(
                        "Koordinaten", "Die Koordinaten liegen nicht in Deutschland. Breiten- und Längengrad "
                                       "vertauscht? Trotzdem übernehmen?", parent=self):
                    return
        if fehler:
            messagebox.showerror("Stammdaten", fehler, parent=self)
            return
        s = Stammdaten(**w, lage=self.txt_lage.get("1.0", "end").strip(), funktion=self.var_funktion.get())
        self.tab.stamm_uebernehmen(self.b, s, bild)
        self.destroy()


class ImportDialog(tk.Toplevel):
    """Löschbrunnen aus einer selbst ausgefüllten Excel- oder CSV-Datei übernehmen."""

    def __init__(self, tab: BrunnenTab) -> None:
        super().__init__(tab)
        self.tab = tab
        self.title("Löschbrunnen importieren")
        self.geometry("900x560")
        self.transient(tab.winfo_toplevel())
        self.zeilen: list[bi.Zeile] = []
        f = ttk.Frame(self, padding=8)
        f.pack(fill="x")
        ttk.Label(f, text="Für die Ersterfassung: Brunnen in eine Excel- oder CSV-Datei eintragen und hier "
                          "einlesen. Die Brunnen kommen als neue Brunnen in die Liste und werden erst mit "
                          "„Nach FeuerON übertragen…“ in FeuerON angelegt.", wraplength=860,
                  justify="left").pack(anchor="w")
        if not any(b.fid for b in tab.brunnen):
            ttk.Label(f, text="Tipp: Vorher „Aus FeuerON laden…“ – dann werden Brunnen, die es in FeuerON schon "
                              "gibt, an der Kennung erkannt und nicht doppelt angelegt.", foreground="#b00000",
                      wraplength=860, justify="left").pack(anchor="w", pady=(4, 0))
        k = ttk.Frame(f)
        k.pack(fill="x", pady=(8, 0))
        ttk.Button(k, text="Vorlage speichern…", command=self._vorlage).pack(side="left")
        ttk.Button(k, text="Datei einlesen…", command=self._einlesen).pack(side="left", padx=6)
        hilfe.fragezeichen(k, "Vorlage: Excel-Datei mit den Spalten Kennung, Typ, Straße, Hausnummer, PLZ, Ort, "
                              "Ortsteil, Breitengrad, Längengrad (oder Koordinaten bzw. Google-Maps-Link), Genaue "
                              "Lage, Wasserlieferung, Leitungsart, Leitungsdurchmesser, Funktionstüchtig; das Blatt "
                              "„Hinweise“ erklärt jede Spalte. Eigene Dateien gehen auch, wenn die Überschriften "
                              "passen. Leere Kennung = Vorschlag nach dem Schema aus den Einstellungen; leere PLZ, "
                              "Ort und Ortsteil = Werte aus den Einstellungen.").pack(side="left")
        self.lbl_datei = ttk.Label(k, text="", foreground="#555")
        self.lbl_datei.pack(side="left", padx=(10, 0))

        r = ttk.Frame(self, padding=(8, 0))
        r.pack(fill="both", expand=True)
        spalten = [("nr", "Zeile", 50), ("status", "Status", 70), ("kennung", "Kennung", 210),
                   ("adresse", "Adresse", 220), ("text", "Fehler / Hinweise", 330)]
        self.tv = ttk.Treeview(r, columns=[s[0] for s in spalten], show="headings")
        for sp, text, breite in spalten:
            self.tv.heading(sp, text=text)
            self.tv.column(sp, width=breite, anchor="w", stretch=sp in ("text", "adresse"))
        self.tv.tag_configure("fehler", foreground="#b00000")
        self.tv.tag_configure("hinweis", foreground="#8a5a00")
        sb = ttk.Scrollbar(r, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.lbl_detail = ttk.Label(self, text="", wraplength=860, justify="left", foreground="#555")
        self.lbl_detail.pack(anchor="w", padx=8, pady=(4, 0))
        self.tv.bind("<<TreeviewSelect>>", self._detail)
        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        self.lbl = ttk.Label(u, text="Noch keine Datei eingelesen.")
        self.lbl.pack(side="left")
        ttk.Button(u, text="Abbrechen", command=self.destroy).pack(side="right")
        self.btn = ttk.Button(u, text="Übernehmen", command=self._uebernehmen)
        self.btn.pack(side="right", padx=(0, 4))
        self.btn.state(["disabled"])
        hilfe.mittig(self)

    def _vorlage(self) -> None:
        pfad = filedialog.asksaveasfilename(parent=self, title="Vorlage speichern", defaultextension=".xlsx",
                                            initialfile="Löschbrunnen-Import.xlsx",
                                            filetypes=[("Excel-Datei", "*.xlsx")])
        if not pfad:
            return
        try:
            bi.vorlage_schreiben(Path(pfad))
        except OSError as ex:
            messagebox.showerror("Vorlage", f"Konnte nicht speichern (Datei geöffnet?):\n{ex}", parent=self)
            return
        messagebox.showinfo("Vorlage", f"Vorlage gespeichert:\n{pfad}\n\nAusfüllen, speichern und dann "
                                       "„Datei einlesen…“.", parent=self)

    def _einlesen(self) -> None:
        pfad = filedialog.askopenfilename(parent=self, title="Datei mit Löschbrunnen",
                                          filetypes=[("Excel oder CSV", "*.xlsx *.xlsm *.csv *.txt *.XLSX *.CSV"),
                                                     ("Alle Dateien", "*")])
        if not pfad:
            return
        try:
            daten, unbekannt = bi.einlesen(Path(pfad))
        except (bi.ImportFehler, OSError) as ex:
            messagebox.showerror("Import", str(ex), parent=self)
            return
        vorhandene = [b.stamm.kennung for b in self.tab.brunnen]
        lagen = [(*k, b.stamm.kennung) for b in self.tab.brunnen if (k := karte.koordinaten(b.stamm.lat, b.stamm.lon))]
        self.zeilen = bi.pruefen(daten, vorhandene, self.tab.app.einst, lagen)
        self.lbl_datei.config(text=Path(pfad).name + (f" · nicht verwendete Spalten: {', '.join(unbekannt)}"
                                                      if unbekannt else ""))
        self.tv.delete(*self.tv.get_children())
        for i, z in enumerate(self.zeilen):
            status, tag = ("Fehler", "fehler") if z.fehler else ("Hinweis", "hinweis") if z.hinweise else ("OK", "")
            self.tv.insert("", "end", iid=str(i), values=(z.nr, status, z.kennung, z.adresse,
                                                          "; ".join(z.fehler + z.hinweise)), tags=(tag,))
        self.lbl_detail.config(text="Zeile anklicken, um Fehler und Hinweise vollständig zu sehen."
                               if any(z.fehler or z.hinweise for z in self.zeilen) else "")
        gut = sum(z.stamm is not None for z in self.zeilen)
        fehler = len(self.zeilen) - gut
        self.lbl.config(text=f"{len(self.zeilen)} Zeile(n): {gut} übernehmbar" +
                             (f", {fehler} mit Fehlern (werden ausgelassen)" if fehler else ""))
        self.btn.config(text=f"{gut} Brunnen übernehmen")
        self.btn.state(["!disabled"] if gut else ["disabled"])

    def _detail(self, _e=None) -> None:
        sel = self.tv.selection()
        if not sel:
            return
        z = self.zeilen[int(sel[0])]
        teile = [f"Zeile {z.nr}:"] + [f"Fehler: {t}" for t in z.fehler] + [f"Hinweis: {t}" for t in z.hinweise]
        self.lbl_detail.config(text="  ".join(teile) if len(teile) > 1 else f"Zeile {z.nr}: in Ordnung.")

    def _uebernehmen(self) -> None:
        staemme = [z.stamm for z in self.zeilen if z.stamm]
        fehler = len(self.zeilen) - len(staemme)
        if fehler and not messagebox.askyesno(
                "Import", f"{fehler} Zeile(n) mit Fehlern werden ausgelassen. Die übrigen {len(staemme)} "
                          "übernehmen?", parent=self):
            return
        # vor der Übernahme gegen die aktuelle Liste prüfen (falls sie sich inzwischen geändert hat)
        vorhandene = {bm.norm_kennung(b.stamm.kennung) for b in self.tab.brunnen}
        doppelt = [s.kennung for s in staemme if bm.norm_kennung(s.kennung) in vorhandene]
        if doppelt:
            messagebox.showerror("Import", "Inzwischen schon in der Liste: " + ", ".join(doppelt[:5]) +
                                 ". Bitte die Datei neu einlesen.", parent=self)
            return
        self.tab.importieren(staemme)
        messagebox.showinfo("Import", f"{len(staemme)} Löschbrunnen übernommen. Sie werden mit „Nach FeuerON "
                                      "übertragen…“ in FeuerON angelegt.", parent=self.tab.winfo_toplevel())
        self.destroy()


class BrunnenFeuerOnDialog(tk.Toplevel):
    """Löschbrunnen aus FeuerON laden oder Prüfungen/Stammdaten/Mängel übertragen."""

    def __init__(self, tab: BrunnenTab, modus: str, liste: list[bm.Brunnen], datum: str) -> None:
        super().__init__(tab)
        self.tab, self.modus, self.liste, self.datum = tab, modus, liste, datum
        app = tab.app
        self.title("Löschbrunnen aus FeuerON laden" if modus == "laden" else "Löschbrunnen nach FeuerON übertragen")
        self.geometry("760x540")
        self.transient(tab.winfo_toplevel())
        self.q: queue.Queue = queue.Queue()
        self.laeuft = False
        self._ergebnis = None

        f = ttk.Frame(self, padding=8)
        f.pack(fill="x")
        if modus == "uebertragen":
            beschriftung(f, "Intervall:", hilfe.INTERVALL).grid(row=0, column=0, sticky="w")
            self.var_intervall = tk.StringVar(value=app.einst.get("intervall_brunnen") or feueron.INTERVALLE[0])
            ttk.Combobox(f, textvariable=self.var_intervall, values=feueron.INTERVALLE, state="readonly",
                         width=30).grid(row=0, column=1, sticky="w", padx=4)
            beschriftung(f, "Prüfer:", hilfe.PRUEFER).grid(row=1, column=0, sticky="w", pady=(4, 0))
            self.var_pruefer = tk.StringVar(value=app.einst.get("pruefer", ""))
            ttk.Entry(f, textvariable=self.var_pruefer, width=32).grid(row=1, column=1, sticky="w", padx=4,
                                                                       pady=(4, 0))
            ttk.Label(f, text="(leer = Name des angemeldeten FeuerON-Kontos)", foreground="#555").grid(
                row=1, column=2, sticky="w")
            beschriftung(f, "Uhrzeit:", hilfe.UHRZEIT).grid(row=2, column=0, sticky="w", pady=(4, 0))
            self.var_zeit = tk.StringVar(value=app.einst.get("zeit", "12:00"))
            ttk.Entry(f, textvariable=self.var_zeit, width=8).grid(row=2, column=1, sticky="w", padx=4, pady=(4, 0))
            self.var_test = tk.BooleanVar(value=False)
            tf = ttk.Frame(f)
            tf.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
            ttk.Checkbutton(tf, text="Nur testen: Formulare ausfüllen, aber nicht speichern",
                            variable=self.var_test).pack(side="left")
            hilfe.fragezeichen(tf, hilfe.NUR_TESTEN + " Prüfwerte lassen sich im Test nicht ausprobieren, weil "
                                                      "sie eine gespeicherte Prüfung brauchen.").pack(side="left",
                                                                                                 padx=(3, 0))
            neu = sum(b.fid is None for b in liste)
            ge = sum(b.geaendert for b in liste)
            pr = sum(b.pruefung.aktiv for b in liste)
            bi = sum(bool(b.bild) for b in liste)
            ttk.Label(f, text=f"Prüfdatum {datum} · {pr} Prüfung(en) · {neu} neue(r) Brunnen · "
                              f"{ge} geänderte Stammdaten · {bi} Bild(er)").grid(row=4, column=0, columnspan=3, sticky="w",
                                                                 pady=(6, 0))
        else:
            ttk.Label(f, text="Lädt alle Löschbrunnen mit Stammdaten, letzter Prüfung und Mängeln. "
                              "Lokale Prüfungen und neue Brunnen bleiben erhalten.").pack(anchor="w")
        vorgang = "Ladens" if modus == "laden" else "Übertragens"
        ttk.Label(self, text=f"Wichtig: Bei sichtbarem Browser während des {vorgang} nicht im Browserfenster klicken oder scrollen – "
                             "das Programm bedient FeuerON selbst.", foreground="#b00000",
                  font=(hilfe.SCHRIFT, 9, "bold"), wraplength=560, justify="left").pack(anchor="w", padx=8,
                                                                                     pady=(0, 6))

        self.txt = tk.Text(self, height=18, state="disabled", wrap="word")
        self.txt.pack(fill="both", expand=True, padx=8)
        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        self.btn = ttk.Button(u, text="Laden" if modus == "laden" else "Übertragen", command=self._start)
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
        if self.laeuft and not messagebox.askyesno("Abbrechen?", "Vorgang läuft noch. Fenster trotzdem schließen?",
                                                   parent=self):
            return
        self.destroy()

    def _start(self) -> None:
        if self.modus == "uebertragen":
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", self.var_zeit.get().strip()):
                messagebox.showerror("Uhrzeit", "Bitte Uhrzeit im Format HH:MM eingeben.", parent=self)
                return
            if len(self.var_pruefer.get().strip()) > feueron.MAX_PRUEFER:
                messagebox.showerror("Prüfer", f"Höchstens {feueron.MAX_PRUEFER} Zeichen.", parent=self)
                return
            test = self.var_test.get()
            if not test and not messagebox.askyesno(
                    "Übertragen", f"{len(self.liste)} Löschbrunnen in FeuerON speichern "
                                  f"(Stammdaten, Prüfungen, Prüfwerte, Mängel)?", parent=self):
                return
            einst = self.tab.app.einst
            einst["intervall_brunnen"] = self.var_intervall.get()
            einst["zeit"] = self.var_zeit.get().strip()
            einst["pruefer"] = self.var_pruefer.get().strip()
            arbeit = (self._uebertragen, (copy.deepcopy(self.liste), test, self.var_intervall.get(),
                                          self.var_zeit.get().strip(), self.var_pruefer.get().strip()))
        else:
            arbeit = (self._laden, ())
        if self.zugang:
            self.tab.app.einst["browser_unsichtbar"] = self.var_unsichtbar.get()
        self.unsichtbar = bool(self.zugang) and self.var_unsichtbar.get()
        self.btn.state(["disabled"])
        self.laeuft = True
        threading.Thread(target=self._lauf, args=arbeit, daemon=True).start()
        self.after(200, self._abholen)

    def _lauf(self, funktion, args) -> None:
        log = lambda t: self.q.put(("log", t))  # noqa: E731
        fo = feueron.FeuerOn(log)
        try:
            fo.start(self.unsichtbar)
            fo.anmelden(self.zugang)
            # FeuerON-Version prüfen; die Oberfläche entscheidet, ob es weitergeht (Rückfrage vor echtem Speichern)
            echt = self.modus == "uebertragen" and not args[1]   # args = (liste, test, …) beim Übertragen
            fertig, antwort = threading.Event(), {}
            self.q.put(("version", fo.feueron_version(), fertig, antwort, echt))
            if not fertig.wait(timeout=900) or antwort.get("abbruch"):   # Zeitablauf: Fenster wurde geschlossen
                log("Abgebrochen – nichts übertragen.")
                return
            funktion(fo, log, *args)
        except Exception as ex:  # noqa: BLE001
            log(f"Abbruch: {ex}")
        finally:
            fo.beenden()
            self.q.put(("ende", "Fertig."))

    def _laden(self, fo: feueron.FeuerOn, log) -> None:
        daten = fo.brunnen_laden()
        self.q.put(("geladen", daten))
        log(f"{len(daten)} Löschbrunnen übernommen.")

    def _uebertragen(self, fo: feueron.FeuerOn, log, liste: list[bm.Brunnen], test: bool, intervall: str,
                     zeit: str, pruefer: str) -> None:
        speichern = not test
        pruefer = pruefer or fo.kontoname()
        log(f"Prüfer: {pruefer or '(leer)'}")
        ok = fehler = 0
        for idx, b in enumerate(liste):
            s, p = b.stamm, b.pruefung
            erg: dict = {}
            name = s.kennung
            try:
                fid = b.fid
                kenn = b.kennung_feueron or s.kennung   # so steht er (noch) in FeuerON
                if fid is None or b.geaendert:
                    neu = fid is None
                    r = fo.speichere_stamm(s, fid, kenn, speichern)
                    if speichern:
                        erg["stamm"] = True
                        erg["fid"] = fid = r
                        kenn = s.kennung
                    log(f"{name}: Stammdaten " + ("angelegt" if neu else "geändert") +
                        ("" if speichern else " (Test, nicht gespeichert)"))
                if b.bild:
                    if fid is None:
                        log(f"{name}: Bild erst möglich, wenn der Brunnen in FeuerON angelegt ist (Test).")
                    else:
                        log(f"{name}: " + fo.lade_bild(kenn, fid, Path(b.bild), speichern))
                        if speichern:
                            erg["bild"] = True
                if p.aktiv:
                    if fid is None:
                        log(f"{name}: Prüfung erst möglich, wenn der Brunnen in FeuerON angelegt ist (Test).")
                        self.q.put(("ok", idx, erg))
                        ok += 1
                        continue
                    bestanden = b.bestanden()
                    neue = p.neue_maengel()
                    best = [m.text for m in b.bestaetigte()]
                    befund = "; ".join(neue + best)
                    bemerkung = p.bemerkung
                    if len(befund) > feueron.MAX_BEFUND:
                        bemerkung = befund + (f"\n{bemerkung}" if bemerkung else "")
                        befund = f"{len(neue) + len(best)} Mängel (siehe Bemerkung)"
                    text = fo.trage_ein(feueron.Eintrag(
                        kennung=kenn, datum=self.datum, zeit=zeit, intervall=intervall, pruefer=pruefer,
                        befund=befund or "ohne Mängel", bemerkung=bemerkung, bestanden=bestanden, dokument=None,
                        fid=fid), speichern)
                    log(f"{name}: {text}")
                    if text.startswith("übersprungen"):
                        self.q.put(("ok", idx, erg))
                        ok += 1
                        continue
                    werte = [(bez, kurz, bm.wert_text(w), "bar")
                             for (bez, kurz), w in ((PE5, p.druck5), (PE8, p.druck8)) if w]
                    if werte:
                        if speichern:
                            log(f"{name}: " + fo.trage_pruefwerte(kenn, fid, self.datum, werte, True))
                        else:
                            log(f"{name}: Prüfwerte erst nach gespeicherter Prüfung möglich (Test).")
                    nummern = b.naechste_mangelnummern(len(neue))
                    erg["neue_maengel"] = []
                    for nr, mtext in zip(nummern, neue):
                        log(f"{name}: " + fo.lege_mangel_an(kenn, fid, nr, mtext, self.datum, zeit, speichern))
                        erg["neue_maengel"].append((nr, mtext))
                    erg["erledigt"] = []
                    for m in b.offene:
                        aktion = p.aktionen.get(m.nr)
                        if not aktion:
                            continue
                        vermerk = f"{'erledigt' if aktion == bm.ERLEDIGEN else 'bestätigt'} bei Prüfung am {self.datum}"
                        log(f"{name}: " + fo.bearbeite_mangel(kenn, fid, m.nr, aktion == bm.ERLEDIGEN, vermerk,
                                                              speichern))
                        if aktion == bm.ERLEDIGEN:
                            erg["erledigt"].append(m.nr)
                    if speichern:
                        erg["pruefung"] = self.datum
                        erg["vollstaendig"] = True
                ok += 1
            except Exception as ex:  # noqa: BLE001
                fehler += 1
                log(f"{name}: FEHLER: {ex}")
                if speichern and erg.get("neue_maengel") is not None:
                    erg["pruefung"] = self.datum   # Teile sind schon gespeichert
            if speichern:
                self.q.put(("ok", idx, erg))
        log(f"{ok} erfolgreich, {fehler} Fehler." + ("" if speichern else " (Test – nichts gespeichert)"))
        self.q.put(("ergebnis", ok, fehler, test))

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
            messagebox.showinfo("Test erfolgreich", f"Test erfolgreich ({ok} Löschbrunnen) – nichts gespeichert.",
                                parent=self)
        else:
            messagebox.showinfo("Fertig", f"Fertig – {ok} Löschbrunnen in FeuerON gespeichert.", parent=self)

    def _version(self, version: str, fertig: threading.Event, antwort: dict, echt: bool) -> None:
        from .app import speichere_einstellungen   # hier, weil app.py dieses Modul importiert
        try:
            if not hilfe.version_rueckfrage(self, self._log, self.tab.app.einst, speichere_einstellungen, version,
                                            echt):
                antwort["abbruch"] = True
        finally:
            fertig.set()

    def _abholen(self) -> None:
        try:
            while True:
                art, *daten = self.q.get_nowait()
                if art == "log":
                    self._log(daten[0])
                elif art == "version":
                    self._version(*daten)
                elif art == "geladen":
                    self.tab.geladen(daten[0])
                elif art == "ok":
                    idx, erg = daten
                    if erg:
                        self.tab.uebertragen_ok(self.liste[idx], erg)
                elif art == "ergebnis":
                    self._ergebnis = daten
                elif art == "ende":
                    self._log(daten[0])
                    self.laeuft = False
                    self.btn.state(["!disabled"])
                    if self.modus == "uebertragen":
                        self._meldung()
                    return
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self._abholen)
