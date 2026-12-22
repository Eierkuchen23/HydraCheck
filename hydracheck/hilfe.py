"""Hilfe-Fragezeichen: kleines „?“ neben einer Beschriftung, zeigt beim Überfahren eine Erklärung (Tooltip)."""
from __future__ import annotations

import re
import sys
import tkinter as tk
from tkinter import ttk

from . import FEUERON_GETESTET, FEUERON_GETESTET_AM, __version__

VERZOEGERUNG_MS = 300
BREITE_PX = 380
# Schriftfamilie: Windows-Standard, unter Linux die serifenlose Systemschrift (fontconfig-Alias)
SCHRIFT = "Segoe UI" if sys.platform == "win32" else "sans-serif"


def bildtypen(endungen: str) -> list[tuple[str, str]]:
    """Dateifilter für Bilder. Unter Linux unterscheidet der Dialog Groß-/Kleinschreibung (Handyfotos: .JPG)."""
    liste = endungen.split()
    if sys.platform != "win32":
        liste += [e.upper() for e in liste]
    return [("Bilder", " ".join(f"*.{e}" for e in liste)), ("Alle Dateien", "*")]

# Texte, die in mehreren Fenstern vorkommen
INTERVALL = ("Prüfintervall, unter dem die Prüfung in FeuerON eingetragen wird. "
             "Die Auswahl wird für das nächste Mal gespeichert.")
PRUEFER = ("Name im Feld „Prüfer“ der Prüfung in FeuerON (höchstens 25 Zeichen). "
           "Leer lassen = Name des angemeldeten FeuerON-Kontos.")
UHRZEIT = ("FeuerON verlangt zu jeder Prüfung eine Uhrzeit (HH:MM). "
           "Sie gilt für alle Prüfungen dieser Übertragung.")
VERSIONSHINWEIS = (f"Getestet mit FeuerON {FEUERON_GETESTET} (Stand {FEUERON_GETESTET_AM}). Zeigt FeuerON eine "
                   "neuere Version, vorher mit „Nur testen“ prüfen.")


def versionsabgleich(aktuell: str, zuletzt: str, getestet: str = FEUERON_GETESTET) -> tuple[bool, bool, list[str]]:
    """Vergleicht die FeuerON-Version mit der zuletzt gesehenen und der getesteten.
    Liefert (seit dem letzten Mal aktualisiert, weicht von der getesteten ab, Protokollzeilen)."""
    if not aktuell:
        return False, False, ["FeuerON-Version nicht erkannt."]
    zeilen = [f"FeuerON-Version: {aktuell}"]
    update = bool(zuletzt) and zuletzt != aktuell
    if update:
        zeilen.append(f"FeuerON wurde seit dem letzten Mal aktualisiert ({zuletzt} → {aktuell}).")
    abweichend = aktuell != getestet
    if abweichend:
        zeilen.append(f"HydraCheck ist mit FeuerON {getestet} getestet, nicht mit {aktuell}. "
                      "Vor dem Speichern mit „Nur testen“ prüfen.")
    return update, abweichend, zeilen


def version_rueckfrage(fenster: tk.Misc, log, einst: dict, speichern_fn, version: str, echt: bool) -> bool:
    """Schreibt den Versionsabgleich ins Protokoll, merkt sich die Version und fragt vor echtem Speichern nach,
    wenn FeuerON eine andere als die getestete Version zeigt. False = abbrechen."""
    from tkinter import messagebox
    update, abweichend, zeilen = versionsabgleich(version, einst.get("feueron_version", ""))
    for z in zeilen:
        log(z)
    if version:
        einst["feueron_version"] = version
        speichern_fn(einst)
    if echt and abweichend:
        text = "\n\n".join(zeilen[1:]) + "\n\nTrotzdem jetzt in FeuerON speichern?"
        return messagebox.askyesno("FeuerON-Version", text, icon="warning", parent=fenster)
    if update:
        messagebox.showinfo("FeuerON aktualisiert", "\n\n".join(zeilen[1:]), parent=fenster)
    return True


BROWSER_UNSICHTBAR = ("Der Browser läuft ohne Fenster im Hintergrund; der Fortschritt steht im Protokoll. Geht nur mit "
                      "gespeicherten Zugangsdaten (Einstellungen…), weil man sich ohne Fenster nicht selbst anmelden "
                      "kann. Abschalten, um FeuerON beim Arbeiten zuzusehen.")


def browser_option(parent: tk.Widget, einst: dict, zugang) -> tuple[ttk.Frame, tk.BooleanVar]:
    """Häkchen „Browser unsichtbar“; nur wählbar mit gespeicherten Zugangsdaten. Liefert (Rahmen, Variable)."""
    var = tk.BooleanVar(value=bool(zugang) and einst.get("browser_unsichtbar", True))
    f = ttk.Frame(parent)
    cb = ttk.Checkbutton(f, text="Browser unsichtbar im Hintergrund", variable=var)
    cb.pack(side="left")
    if not zugang:
        cb.state(["disabled"])
    fragezeichen(f, BROWSER_UNSICHTBAR).pack(side="left", padx=(3, 0))
    return f, var


def ueber_text() -> str:
    return (f"HydraCheck\nVersion {__version__}\n\n"
            f"Getestet mit FeuerON {FEUERON_GETESTET} (Stand {FEUERON_GETESTET_AM}).\n"
            "Ändert Dräger die Oberfläche von FeuerON, kann die Übertragung scheitern – "
            "dann zuerst „Nur testen“ verwenden.\n\n"
            "Lizenz: EUPL-1.2 – ohne Gewährleistung.\n"
            "Unabhängige Open-Source-Entwicklung, ohne offizielle Verbindung zur Dräger Safety AG & Co. KGaA "
            "(Hersteller von FeuerON), zum Land Niedersachsen oder zum Netzbetreiber CUN.")


NUR_TESTEN = ("Das Programm füllt alle Formulare in FeuerON aus, bricht dann aber ab, ohne etwas zu speichern. "
              "Gut, um vor einem echten Lauf zu sehen, ob alles passt.")


class Tooltip:
    """Zeigt `text` in einem kleinen Fenster, solange die Maus über `widget` ist (Klick zeigt ihn sofort)."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget, self.text = widget, text
        self.fenster: tk.Toplevel | None = None
        self._job: str | None = None
        widget.bind("<Enter>", self._planen, add="+")
        widget.bind("<Leave>", self._verbergen, add="+")
        widget.bind("<Button-1>", self._zeigen, add="+")
        widget.bind("<Destroy>", self._verbergen, add="+")

    def _planen(self, _e=None) -> None:
        self._abbrechen()
        self._job = self.widget.after(VERZOEGERUNG_MS, self._zeigen)

    def _abbrechen(self) -> None:
        if self._job:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _zeigen(self, _e=None) -> None:
        self._abbrechen()
        if self.fenster or not self.widget.winfo_exists():
            return
        self.fenster = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.attributes("-topmost", True)
        tk.Label(tw, text=self.text, justify="left", wraplength=BREITE_PX, background="#ffffe0",
                 relief="solid", borderwidth=1, padx=6, pady=4, font=(SCHRIFT, 9)).pack()
        tw.update_idletasks()
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 4
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 2
        # am rechten/unteren Bildschirmrand nach innen schieben
        x = min(x, self.widget.winfo_screenwidth() - tw.winfo_reqwidth() - 4)
        y = min(y, self.widget.winfo_screenheight() - tw.winfo_reqheight() - 4)
        tw.wm_geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _verbergen(self, _e=None) -> None:
        self._abbrechen()
        if self.fenster:
            try:
                self.fenster.destroy()
            except tk.TclError:
                pass
            self.fenster = None


def _arbeitsbereich(fenster: tk.Misc) -> tuple[int, int, int, int]:
    """(links, oben, rechts, unten) des Bildschirms, auf dem `fenster` liegt – ohne Taskleiste (Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            hwnd = int(fenster.winfo_toplevel().wm_frame(), 16)
            mon = ctypes.windll.user32.MonitorFromWindow(hwnd, 2)   # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
            if ctypes.windll.user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:  # noqa: BLE001 – dann eben der ganze Bildschirm
            pass
    return 0, 0, fenster.winfo_screenwidth(), fenster.winfo_screenheight()


def mittig(fenster: tk.Toplevel) -> None:
    """Fenster mittig über seinem Elternfenster zeigen, ganz im sichtbaren Bereich (Titelleiste nicht unter einer
    oben liegenden Taskleiste). Am Ende von __init__ aufrufen, vor grab_set()."""
    fenster.withdraw()
    fenster.update_idletasks()
    m = re.match(r"(\d+)x(\d+)", fenster.geometry())
    b, h = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if b <= 1 or h <= 1:
        b, h = fenster.winfo_reqwidth(), fenster.winfo_reqheight()
    eltern = fenster.master.winfo_toplevel() if fenster.master is not None else None
    if eltern is not None and eltern.winfo_viewable():
        mx = eltern.winfo_rootx() + eltern.winfo_width() // 2
        my = eltern.winfo_rooty() + eltern.winfo_height() // 2
        bereich = _arbeitsbereich(eltern)
    else:
        bereich = _arbeitsbereich(fenster)
        mx, my = (bereich[0] + bereich[2]) // 2, (bereich[1] + bereich[3]) // 2
    links, oben, rechts, unten = bereich
    rahmen = 40                                    # Titelleiste und Rand des Fensters
    x = max(links, min(mx - b // 2, rechts - b - 16))
    y = max(oben, min(my - h // 2 - rahmen // 2, unten - h - rahmen))
    fenster.geometry(f"+{x}+{y}")
    fenster.deiconify()
    if eltern is None or eltern.winfo_viewable():   # bei verstecktem Elternfenster würde das ewig warten
        try:
            fenster.wait_visibility()              # damit ein folgendes grab_set() klappt
        except tk.TclError:
            pass


def fragezeichen(parent: tk.Widget, text: str) -> ttk.Label:
    """Ein „?“-Label mit Tooltip."""
    lbl = ttk.Label(parent, text="?", foreground="#1a5fb4", font=(SCHRIFT, 9, "bold"), cursor="question_arrow")
    lbl.tooltip = Tooltip(lbl, text)  # Referenz halten
    return lbl


def beschriftung(parent: tk.Widget, text: str, hilfe: str = "") -> tk.Widget:
    """Beschriftung eines Felds, mit „?“ dahinter, wenn `hilfe` gesetzt ist. Wird wie ein Label platziert."""
    if not hilfe:
        return ttk.Label(parent, text=text)
    f = ttk.Frame(parent)
    ttk.Label(f, text=text).pack(side="left")
    fragezeichen(f, hilfe).pack(side="left", padx=(3, 0))
    return f


def farben_faellig(liste: ttk.Treeview) -> None:
    """Zeilenfarben der Fälligkeit (Tags "lila", "rot", "orange")."""
    from .faelligkeit import FARBEN
    for tag, farbe in FARBEN.items():
        liste.tag_configure(tag, background=farbe)
