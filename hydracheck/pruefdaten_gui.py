"""Fenster „Prüfdaten aus FeuerON laden“: letzte Prüfung aller Wasserentnahmestellen für die Fälligkeit."""
from __future__ import annotations

import queue
import tempfile
import threading
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk

from . import faelligkeit, feueron, hilfe, zugang


class PruefdatenDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent)
        self.app = app
        self.title("Prüfdaten aus FeuerON laden")
        self.geometry("700x420")
        self.transient(parent.winfo_toplevel())
        self.q: queue.Queue = queue.Queue()
        self.laeuft = False
        ttk.Label(self, padding=8, wraplength=670, justify="left", text=(
            "Lädt das Datum der letzten Prüfung aller Hydranten und Löschbrunnen aus FeuerON (Bericht "
            "„Intervallüberwachung“). Daraus zeigen beide Listen, was fällig ist. In FeuerON wird nichts "
            "geändert. Dauert etwa eine Minute.")).pack(anchor="w")
        self.txt = tk.Text(self, height=12, state="disabled", wrap="word")
        self.txt.pack(fill="both", expand=True, padx=8)
        u = ttk.Frame(self, padding=8)
        u.pack(fill="x")
        self.btn = ttk.Button(u, text="Laden", command=self._start)
        self.btn.pack(side="right")
        self.zugang = zugang.fuer_anmeldung(app.einst.get("organisation", ""))
        bo, self.var_unsichtbar = hilfe.browser_option(u, app.einst, self.zugang)
        bo.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self._schliessen)
        stand = app.pruefdaten.stand
        self._log(f"Zuletzt geladen: {stand}" if stand else "Noch keine Prüfdaten aus FeuerON geladen.")
        self._log(zugang.hinweis(self.zugang))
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
        if self.zugang:
            self.app.einst["browser_unsichtbar"] = self.var_unsichtbar.get()
        self.unsichtbar = bool(self.zugang) and self.var_unsichtbar.get()
        self.btn.state(["disabled"])
        self.laeuft = True
        threading.Thread(target=self._lauf, daemon=True).start()
        self.after(200, self._abholen)

    def _lauf(self) -> None:
        log = lambda t: self.q.put(("log", t))  # noqa: E731
        fo = feueron.FeuerOn(log)
        try:
            fo.start(self.unsichtbar)
            fo.anmelden(self.zugang)
            fertig, antwort = threading.Event(), {}
            self.q.put(("version", fo.feueron_version(), fertig, antwort))
            if not fertig.wait(timeout=900):
                return
            log("Bericht „Intervallüberwachung“ wird abgerufen …")
            with tempfile.TemporaryDirectory(prefix="hydracheck_") as tmp:
                daten = fo.pruefdaten_laden(Path(tmp))
            self.q.put(("daten", daten))
        except Exception as ex:  # noqa: BLE001
            log(f"Abbruch: {ex}")
        finally:
            fo.beenden()
            self.q.put(("ende", "Fertig."))

    def _abholen(self) -> None:
        try:
            while True:
                art, *daten = self.q.get_nowait()
                if art == "version":
                    v, fertig, _antwort = daten
                    try:
                        from .app import speichere_einstellungen
                        hilfe.version_rueckfrage(self, self._log, self.app.einst, speichere_einstellungen, v, False)
                    finally:
                        fertig.set()
                elif art == "daten":
                    self.app.pruefdaten.setze(daten[0], date.today().strftime("%d.%m.%Y"))
                    self.app.faelligkeit_neu()
                    stufen = self.app.faellige_stufen()
                    self._log("Listen aktualisiert. " + (faelligkeit.zaehle(stufen) or "Nichts fällig."))
                elif art == "log":
                    self._log(daten[0])
                elif art == "ende":
                    self._log(daten[0])
                    self.laeuft = False
                    self.btn.state(["!disabled"])
                    return
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self._abholen)
