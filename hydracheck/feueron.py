"""Übertragung der Prüfergebnisse nach FeuerON (Browser-Automatisierung mit Playwright/Edge).

Anmeldung: selbst im geöffneten Browserfenster oder – falls in den Einstellungen gespeichert (zugang.py) –
automatisch; klappt das nicht, bleibt die Anmeldung von Hand möglich.
Aufbau der FeuerON-Masken: siehe docs/feueron.md.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

BASIS = "https://feueron.de/feueron"
LOGIN = f"{BASIS}/login.do"
INTERVALLE = ["Jährliche Überprüfung", "Allgemeine Überprüfung"]   # erster = Standard
MAX_PRUEFER, MAX_BEFUND = 25, 80   # Feldlängen in FeuerON
MAX_KENNUNG, MAX_MANGEL, MAX_MANGELNR = 35, 80, 10
ART_BRUNNEN = "Löschwasserbrunnen"
TYPEN_BRUNNEN = [
    "Groß (über 1600 Liter) für Saugbetrieb", "Mittel (800 bis 1600 Liter) für Saugbetrieb",
    "Klein (400 bis 800 Liter) für Saugbetrieb", "Groß (über 1600 Liter) mit Tiefenpumpe",
    "Mittel (800 bis 1600 Liter) mit Tiefenpumpe", "Klein (400 bis 800 Liter) mit Tiefenpumpe",
]
LEITUNGSARTEN = ["", "Druckwasserleitung", "Einspeiseleitung", "Saugwasserleitung"]
DURCHMESSER = ["", "25", "50", "80", "100", "150", "200", "250", "300", "400", "500", "800", "1000"]
ERLEDIGT = "Erledigt"
# SHA-1 des Ersatzbildes, das FeuerON ohne Stammdaten-Bild liefert (PNG 320×240, 1585 Bytes; Stand 19.12.2026)
BILD_PLATZHALTER = {"1494f36b51a9"}
_KENNUNG = re.compile(r"\b(?:UH|ÜH|UeH|OH)-\d{3}-\d{3}\b")


def kennung(bemerkung: str) -> str | None:
    """Hydrantennummer aus der Kartenbemerkung, z. B. 'FFW-Musterdorf 02 UH-123-045' -> 'UH-123-045'."""
    m = _KENNUNG.search(bemerkung or "")
    return m.group(0) if m else None


def _norm(k: str) -> str:
    return k.upper().replace("Ü", "UE")


def _ohne_i(text: str) -> str:
    """FeuerON hängt an Auswahlwerte ' (I)' an."""
    return re.sub(r"\s*\(I\)\s*$", "", text or "").strip()


def _datum_key(d: str) -> tuple:
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", d.strip()[:10])
    return (int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else (0, 0, 0)


@dataclass
class Eintrag:
    kennung: str
    datum: str                 # TT.MM.JJJJ
    zeit: str                  # HH:MM, Pflichtfeld in FeuerON
    intervall: str             # Text aus INTERVALLE
    pruefer: str
    befund: str
    bemerkung: str
    bestanden: bool
    dokument: Path | None
    fid: str | None = None     # FeuerON-ID; sonst über die Kennung gesucht
    dok_titel: str = "CUN Prüfkarte"


@dataclass
class Stammdaten:
    """Stammdaten einer Wasserentnahmestelle (Löschbrunnen)."""
    kennung: str
    typ: str = TYPEN_BRUNNEN[0]
    strasse: str = ""
    hausnr: str = ""
    plz: str = ""
    ort: str = ""
    ortsteil: str = ""
    lat: str = ""              # Dezimalgrad mit Punkt
    lon: str = ""
    lage: str = ""             # „Genaue Lage“
    funktion: bool = True
    wasserlieferung: str = ""  # Zahl in l/min
    leitungsart: str = ""
    durchmesser: str = ""


@dataclass
class Mangel:
    nr: str
    status: str
    datum: str
    text: str


class FeuerOnFehler(Exception):
    pass


def _chromium_pfade() -> list[str]:
    """Installierte Chromium-Programme (Linux: über PATH, Windows: übliche Installationsorte)."""
    pfade = [shutil.which(n) for n in ("chromium", "chromium-browser")]
    for basis in (os.environ.get("LOCALAPPDATA"), os.environ.get("PROGRAMFILES"),
                  os.environ.get("PROGRAMFILES(X86)")):
        if basis:
            pfade.append(str(Path(basis) / "Chromium" / "Application" / "chrome.exe"))
    pfade += ["/snap/bin/chromium", "/usr/lib/chromium/chromium"]
    gesehen: list[str] = []
    for p in pfade:
        if p and Path(p).is_file() and p not in gesehen:
            gesehen.append(p)
    return gesehen


class FeuerOn:
    """Steuert ein sichtbares Browserfenster (Edge, Chrome oder Chromium). Alle Methoden im selben Thread aufrufen."""

    def __init__(self, log: Callable[[str], None] = print) -> None:
        self.log = log
        self._pw = self._browser = self.page = None
        self.unsichtbar = False
        self._ids: dict[str, str] | None = None

    # ---------- Sitzung ----------
    def start(self, unsichtbar: bool = False) -> None:
        """Startet den Browser; `unsichtbar` = ohne Fenster (nur sinnvoll mit gespeicherten Zugangsdaten)."""
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        versuche = [("Edge", {"channel": "msedge"}), ("Chrome", {"channel": "chrome"})]
        versuche += [("Chromium", {"executable_path": p}) for p in _chromium_pfade()]
        for name, art in versuche:
            try:
                self._browser = self._pw.chromium.launch(headless=unsichtbar, **art)
                self.log(f"Browser: {name}" + (" (unsichtbar im Hintergrund)" if unsichtbar else ""))
                break
            except Exception:  # noqa: BLE001 – nicht installiert: nächsten versuchen
                continue
        else:
            raise FeuerOnFehler("Kein passender Browser gefunden. Bitte Microsoft Edge, Google Chrome "
                                "oder Chromium installieren.")
        self.unsichtbar = unsichtbar
        self.page = self._browser.new_page(viewport={"width": 1280, "height": 900})
        self.page.set_default_timeout(20000)

    def _automatisch_anmelden(self, organisation: str, benutzer: str, passwort: str) -> bool:
        """Füllt die Anmeldeseite aus und klickt „Anmelden“. False, wenn die Seite nicht passt."""
        p = self.page
        try:
            idx = p.evaluate("""n => [...document.querySelectorAll('select[name=selectedOrganisationIndex] option')]
                                     .findIndex(o => o.text.trim() === n)""", organisation)
            if idx < 0:
                self.log(f"Gemeinde/Stadt „{organisation}“ steht nicht auf der Anmeldeseite.")
                return False
            p.evaluate("i => jQuery('#selectedOrganisationIndex').jqxDropDownList('selectIndex', i)", idx)
            p.fill("input[name=zmsLoginName]", benutzer)
            p.fill("input[name=zmsLoginPassword]", passwort)
            p.click("#loginButton")
            return True
        except Exception as ex:  # noqa: BLE001 – dann eben von Hand
            self.log(f"Automatisches Ausfüllen nicht möglich ({type(ex).__name__}).")
            return False

    def anmelden(self, zugang: tuple[str, str, str] | None = None, warte_sekunden: int = 600) -> None:
        """Öffnet die Anmeldeseite und wartet, bis die Anmeldung erfolgt ist.

        zugang = (Gemeinde/Stadt, Benutzername, Passwort): erst automatisch versuchen; klappt das nicht,
        meldet sich der Nutzer wie ohne gespeicherte Zugangsdaten selbst im Browserfenster an.
        """
        angemeldet = lambda u: "feueron" in u and "login.do" not in u and "logout" not in u  # noqa: E731
        self.page.goto(LOGIN)
        if zugang:
            self.page.wait_for_load_state("networkidle")
            self.log("Anmeldung mit den gespeicherten Zugangsdaten …")
            if self._automatisch_anmelden(*zugang):
                try:
                    self.page.wait_for_url(angemeldet, timeout=20000)
                except Exception:  # noqa: BLE001
                    if self.page.is_closed():
                        raise FeuerOnFehler("Keine Anmeldung: Browserfenster wurde geschlossen.") from None
                    self.log("Automatische Anmeldung hat nicht geklappt (Zugangsdaten unter „Einstellungen…“ prüfen).")
        if not angemeldet(self.page.url):
            if self.unsichtbar:
                raise FeuerOnFehler("Automatische Anmeldung fehlgeschlagen. Ohne sichtbares Browserfenster ist keine "
                                    "Anmeldung von Hand möglich – Zugangsdaten prüfen oder „Browser unsichtbar“ "
                                    "abschalten.")
            self.log("Bitte im Browserfenster bei FeuerON anmelden …")
        try:
            self.page.wait_for_url(angemeldet, timeout=warte_sekunden * 1000)
        except Exception as ex:  # noqa: BLE001
            grund = "Browserfenster wurde geschlossen" if self.page.is_closed() else "Zeit abgelaufen"
            raise FeuerOnFehler(f"Keine Anmeldung: {grund}.") from ex
        self.page.wait_for_load_state("networkidle")
        if "timeout" in self.page.title().lower():
            raise FeuerOnFehler("Anmeldung fehlgeschlagen (Sitzung abgelaufen).")
        self.log("Angemeldet.")

    def kontoname(self) -> str:
        """Voller Name des angemeldeten Benutzers aus der Kopfzeile."""
        return self.page.evaluate("""() =>
            document.querySelector('.uib-menubar__global-functions button small b')?.innerText.trim() || ''""")

    def feueron_version(self) -> str:
        """Versionsnummer, die FeuerON unten im Menü anzeigt (`#appversion`, z. B. „2026.22.1 (18.12.2026)“);
        leer, wenn nicht gefunden."""
        try:
            el = self.page.locator("#appversion").first
            el.wait_for(state="attached", timeout=10000)
            text = f"{el.text_content() or ''} {el.get_attribute('title') or ''}"
        except Exception:  # noqa: BLE001 – Element fehlt oder Seite noch nicht da
            return ""
        m = re.search(r"\d{4}\.\d+\.\d+", text)
        return m.group(0) if m else ""

    def beenden(self) -> None:
        for obj, m in ((self._browser, "close"), (self._pw, "stop")):
            try:
                if obj:
                    getattr(obj, m)()
            except Exception:  # noqa: BLE001
                pass

    # ---------- Hydranten finden ----------
    def _warte(self) -> None:
        try:
            self.page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:  # noqa: BLE001
            pass

    def _links(self) -> dict[str, str]:
        return self.page.evaluate("""() => Object.fromEntries([...document.querySelectorAll(
            'a[href*="ws-equipmselect.do?id="]')].map(a => [a.textContent.trim().split(',')[0].trim(),
            a.href.split('id=')[1].split('&')[0]]))""")

    def hydranten(self) -> dict[str, str]:
        """Kennung (normalisiert) -> FeuerON-ID aller Wasserentnahmestellen der Organisation."""
        if self._ids is not None:
            return self._ids
        self.page.goto(f"{BASIS}/modul-switch.do?modul=ws")
        self._warte()
        self.page.locator("#subitem-ws-hydranten").click()
        self.page.locator(".iss-tree [role=row][data-key]").first.wait_for()
        self._warte()
        ids: dict[str, str] = {}
        # Nur die untersten Ebenen anklicken (ohne Aufklapp-Pfeil)
        knoten = self.page.evaluate("""() => [...document.querySelectorAll('.iss-tree [role=row][data-key]')]
            .filter(r => !r.querySelector('[class*="expand-button"], [class*="collapse-button"]'))
            .filter(r => r.innerText.trim() !== 'Übergeordnete Organisationen')
            .map(r => r.dataset.key)""")
        for key in knoten:
            self.page.locator(f'.iss-tree [role=row][data-key="{key}"] [role=gridcell]').first.click()
            self._warte()
            self.page.wait_for_timeout(500)
            ids.update({_norm(k): v for k, v in self._links().items()})
        self._ids = ids
        self.log(f"{len(ids)} Wasserentnahmestellen in FeuerON gefunden.")
        return ids

    def _oeffne(self, kenn: str, fid: str | None = None) -> None:
        fid = fid or self.hydranten().get(_norm(kenn))
        if not fid:
            raise FeuerOnFehler(f"{kenn} ist in FeuerON nicht vorhanden.")
        self.page.goto(f"{BASIS}/ws-equipmselect.do?id={fid}")
        self._warte()

    def _seite(self, reiter: str, unter: str, kopf: str, kenn: str) -> None:
        """Wechselt zu Reiter/Unterreiter und prüft die Überschrift „<kopf> für: <kenn>“.
        FeuerON öffnet einen Eintrag im zuletzt benutzten Unterreiter, daher immer gezielt wechseln."""
        for text in (reiter, unter):
            link = self.page.locator("form a", has_text=re.compile(rf"^\s*{re.escape(text)}\s*$"))
            if link.count():
                link.first.click()
                self._warte()
        self.page.get_by_text(re.compile(rf"{kopf} für:\s*{re.escape(kenn)}(\s|$)")).first.wait_for()

    def _zeilen(self) -> list[list[str]]:
        """Zeilen der Liste im aktuellen Unterreiter (ohne Baum links)."""
        return self.page.evaluate("""() => [...document.querySelectorAll('[role=grid]')]
            .filter(g => !g.closest('.iss-tree'))
            .flatMap(g => [...g.querySelectorAll('[role=row]')]
                .map(r => [...r.querySelectorAll('[role=gridcell]')].map(c => c.innerText.trim())))
            .filter(r => r.length && r.some(Boolean))""")

    def _setze_text(self, name: str, wert: str) -> None:
        """Setzt ein Textfeld per Skript (auch Felder mit maxlength=0 wie „Einheit“)."""
        self.page.evaluate("""([n, v]) => { const e = document.querySelector(`[name="${n}"]:not([type=hidden])`);
            e.value = v; e.dispatchEvent(new Event('input', {bubbles: true}));
            e.dispatchEvent(new Event('change', {bubbles: true})); }""", [name, wert])

    def _combo_wert(self, name: str) -> str:
        return self.page.evaluate(
            "n => document.querySelector(`[name=\"jqx-combobox-input-${n}\"]`)?.value || ''", name)

    def _waehle(self, name: str, text: str) -> None:
        """Wählt in einer jqx-Auswahlliste per Klick (FeuerON lädt dabei teils das Formular neu)."""
        if _ohne_i(self._combo_wert(name)) == _ohne_i(text):
            return
        eingabe = self.page.locator(f'[name="jqx-combobox-input-{name}"]')
        # nächstes umgebendes Element, das den Pfeil der Liste enthält
        box = eingabe.locator("xpath=ancestor::*[.//*[contains(@class,'jqx-combobox-arrow-normal')]][1]")
        box.locator(".jqx-combobox-arrow-normal").first.click()
        muster = re.compile(rf"^\s*{re.escape(_ohne_i(text))}(\s*\(I\))?\s*$")
        self.page.locator(".jqx-listitem-element:visible").filter(has_text=muster).first.click()
        self._warte()
        self.page.wait_for_timeout(500)
        self.page.locator(f'[name="jqx-combobox-input-{name}"]').wait_for()
        if _ohne_i(self._combo_wert(name)) != _ohne_i(text):
            raise FeuerOnFehler(f"Auswahl '{text}' ließ sich nicht setzen.")

    def _speichern_und_zaehlen(self, anzahl: int, was: str) -> None:
        self.page.locator("#saveButton").click()
        self._warte()
        for _ in range(20):   # Neuladen nach dem Speichern abwarten
            try:
                if self._anzahl() == anzahl + 1:
                    return
            except Exception:  # noqa: BLE001 – Seite lädt gerade
                pass
            self.page.wait_for_timeout(500)
        raise FeuerOnFehler(f"{was} nach dem Speichern nicht in der Liste – bitte in FeuerON prüfen.")

    def _abbrechen(self) -> None:
        self.page.wait_for_timeout(1500)
        self.page.locator("#cancelButton").click()
        self._warte()

    # ---------- Prüfung eintragen ----------
    def pruefung_vorhanden(self, datum: str) -> bool:
        return self.page.evaluate("""d => [...document.querySelectorAll('[role=grid] [role=gridcell], .jqx-grid-cell')]
            .some(e => e.innerText.trim().startsWith(d))""", datum)

    def _anzahl(self) -> int:
        m = re.search(r"Anzahl gefunden:\s*(\d+)", self.page.locator("body").inner_text())
        if not m:
            raise FeuerOnFehler("Prüfungsliste nicht gefunden.")
        return int(m.group(1))

    def _intervall_ist(self) -> str:
        return self.page.evaluate(
            """() => document.querySelector('[name="jqx-combobox-input-prufgrundId"]')?.value || ''""")

    def _setze_intervall(self, intervall: str) -> None:
        """Muss zuerst gesetzt werden: FeuerON lädt das Formular bei Änderung neu."""
        if intervall in self._intervall_ist():
            return
        self.page.locator("#prufgrundId .jqx-combobox-arrow-normal").click()
        eintrag = self.page.locator(".jqx-listitem-element", has_text=intervall).first
        with self.page.expect_navigation():
            eintrag.click()
        self._warte()
        self.page.locator('[name="jqx-combobox-input-prufgrundId"]').wait_for()
        if intervall not in self._intervall_ist():
            raise FeuerOnFehler(f"Intervall '{intervall}' ließ sich nicht setzen.")

    def _setze_checkbox(self, eigenschaft: str, wert: bool) -> None:
        box = self.page.locator(f'div[data-property="{eigenschaft}"]').first
        ist = self.page.locator(f'input[type=hidden]#{eigenschaft}').first
        if (ist.input_value() == "true") != wert:
            box.click()
        if (ist.input_value() == "true") != wert:
            raise FeuerOnFehler(f"Kontrollkästchen '{eigenschaft}' ließ sich nicht setzen.")

    def trage_ein(self, e: Eintrag, speichern: bool) -> str:
        """Legt die Prüfung an. Mit speichern=False wird nur ausgefüllt und abgebrochen."""
        self._oeffne(e.kennung, e.fid)
        self._seite("Wartung", "Prüfungen", "Prüfungen", e.kennung)
        anzahl = self._anzahl()
        if self.pruefung_vorhanden(e.datum):
            return "übersprungen – Prüfung mit diesem Datum ist schon eingetragen"
        # Die ID newButton gibt es doppelt (auch „Neue Wasserentnahmestelle“), daher über die Beschriftung
        self.page.locator('input[name="new"][value="Neuer Eintrag"]').click()
        self.page.locator('input[name=pruefer]').wait_for(state="visible")
        self._setze_intervall(e.intervall)
        p = self.page
        p.locator('input[name=pruefer]').fill(e.pruefer[:MAX_PRUEFER])
        p.locator('input[name="datum.date"]').fill(e.datum)
        p.locator('input[name="datum.date"]').press("Tab")
        p.locator('input[name="datum.time"]').fill(e.zeit)
        p.locator('input[name="datum.time"]').press("Tab")
        p.locator('input[name=beurteilungstext]').fill(e.befund[:MAX_BEFUND])
        p.locator('textarea[name=bemerkung]').fill(e.bemerkung)
        self._setze_checkbox("funktion", e.bestanden)
        if e.dokument:
            p.locator('input[name=dokumentBezeichnung]').fill(f"{e.dok_titel} {e.kennung} {e.datum}")
            p.locator('input[name=theFile]').set_input_files(str(e.dokument))
        if not speichern:
            self._abbrechen()
            return "Test: Formular ausgefüllt, nicht gespeichert"
        self._speichern_und_zaehlen(anzahl, "Prüfung")
        text = "Prüfung eingetragen"
        if not e.bestanden:
            text += "; " + self._setze_funktionstuechtig(e.kennung, False, e.fid)
        return text

    def _setze_funktionstuechtig(self, kenn: str, wert: bool, fid: str | None = None) -> str:
        self._seite("Wasserentnahmestelle", "Stamm", "Stammdaten", kenn)
        ist = self.page.locator('input[type=hidden]#funktion').first.input_value() == "true"
        if ist == wert:
            return "Funktionstüchtig war bereits " + ("an" if wert else "aus")
        self.page.locator("#changeButton").click()
        self._warte()
        self._setze_checkbox("funktion", wert)
        self.page.locator("#saveButton").click()
        self._warte()
        self.page.wait_for_timeout(1500)
        self._oeffne(kenn, fid)   # neu laden und kontrollieren
        self._seite("Wasserentnahmestelle", "Stamm", "Stammdaten", kenn)
        if (self.page.locator('input[type=hidden]#funktion').first.input_value() == "true") != wert:
            raise FeuerOnFehler("Prüfung ist eingetragen, aber „Funktionstüchtig“ wurde nicht geändert – bitte prüfen.")
        return "Funktionstüchtig " + ("gesetzt" if wert else "entfernt")

    # ---------- Löschbrunnen ----------
    def _ws_baum(self) -> None:
        self.page.goto(f"{BASIS}/modul-switch.do?modul=ws")
        self._warte()
        self.page.locator("#subitem-ws-hydranten").click()
        self.page.locator(".iss-tree [role=row][data-key]").first.wait_for()
        self._warte()

    def _brunnen_ids(self) -> dict[str, str]:
        """Kennung -> FeuerON-ID der Einträge unter „Löschwasserbrunnen“ im Baum."""
        self._ws_baum()
        knoten = self.page.evaluate("""() => { let gruppe = ''; const res = [];
            for (const r of document.querySelectorAll('.iss-tree [role=row][data-key]')) {
                const text = r.innerText.trim();
                if (r.querySelector('[class*="expand-button"], [class*="collapse-button"]')) {
                    if (r.dataset.key !== 'rootNode') gruppe = text;
                } else if (/brunnen/i.test(gruppe) && text !== 'Übergeordnete Organisationen') res.push(r.dataset.key);
            } return res; }""")
        ids: dict[str, str] = {}
        for key in knoten:
            self.page.locator(f'.iss-tree [role=row][data-key="{key}"] [role=gridcell]').first.click()
            self._warte()
            self.page.wait_for_timeout(500)
            ids.update(self._links())
        return ids

    # ---------- Prüfdaten aller Wasserentnahmestellen (Bericht „Intervallüberwachung“) ----------
    def _auswahl_setzen(self, name: str, wert: str) -> None:
        """Setzt eine Auswahlliste der Suchseite über das zugrunde liegende <select> (Wert, nicht Text)."""
        self.page.evaluate("""([n, v]) => { const s = document.querySelector(`select[name=${n}]`); s.value = v;
            s.dispatchEvent(new Event('change', {bubbles: true}));
            try { const w = jQuery('#' + n); w.jqxComboBox('selectIndex',
                w.jqxComboBox('getItems').findIndex(x => x.value == v)); } catch (e) {} }""", [name, wert])

    def pruefdaten_laden(self, ordner: Path) -> dict[str, str]:
        """Letzte Prüfung je Wasserentnahmestelle (Kennung -> TT.MM.JJJJ, leer = keine) aus dem FeuerON-Bericht
        „Intervallüberwachung“. Nur lesend: Suche, Bericht als Excel herunterladen; nichts wird gespeichert."""
        p = self.page
        p.goto(f"{BASIS}/modul-switch.do?modul=ws")
        self._warte()
        p.locator("#subitem-ws").click()
        self._warte()
        p.locator("select[name=modul]").wait_for(state="attached")
        wert = p.evaluate("""() => ([...document.querySelectorAll('select[name=modul] option')]
            .find(o => o.text.trim() === 'Wasserentnahmestellen') || {}).value || ''""")
        if not wert:
            raise FeuerOnFehler("Modul „Wasserentnahmestellen“ in der Suche nicht gefunden.")
        self._auswahl_setzen("modul", wert)
        self._warte()
        p.locator("input[type=submit][name=do_search]").first.click()
        self._warte()
        p.get_by_text(re.compile(r"Anzahl gefunden:\s*\d+")).first.wait_for()
        bericht = p.evaluate("""() => ([...document.querySelectorAll('select[name=selectedReport] option')]
            .find(o => o.text.trim() === 'Intervallüberwachung') || {}).value || ''""")
        if not bericht:
            raise FeuerOnFehler("Bericht „Intervallüberwachung“ nicht gefunden.")
        self._auswahl_setzen("selectedReport", bericht)
        p.locator("[name=search_report]").click()
        self._warte()
        with p.context.expect_page(timeout=30000) as neu:
            p.locator("[name=listAuswahl]").click()
        fenster = neu.value
        fenster.wait_for_load_state("networkidle")
        zeilen = fenster.locator("[role=row]:has([role=gridcell])")
        zeilen.first.wait_for()
        intervalle = [t for t in zeilen.all_inner_texts() if t.strip()]
        for i in range(len(intervalle)):     # alle Intervalle markieren (Strg+Klick)
            zeilen.nth(i).locator("[role=gridcell]").first.click(modifiers=["Control"] if i else None)
        fenster.locator("[name=takeover]").click()
        p.wait_for_timeout(1500)
        self._warte()
        with p.expect_download(timeout=180000) as dl:
            p.locator("[name=export]").click()
        ordner.mkdir(parents=True, exist_ok=True)
        datei = ordner / "Intervallueberwachung.xlsx"
        dl.value.save_as(datei)
        daten = pruefdaten_aus_excel(datei)
        self.log(f"Prüfdaten von {len(daten)} Wasserentnahmestellen geladen "
                 f"({sum(bool(v) for v in daten.values())} mit Prüfdatum).")
        return daten

    def _lese_stamm(self) -> tuple[str, Stammdaten]:
        """Liest die Stammdaten im Bearbeitungsmodus und bricht danach ab. Liefert (Art, Stammdaten)."""
        self.page.locator("#changeButton").click()
        self._warte()
        self.page.locator('input[name=geraetenr]').wait_for(state="visible")
        w = self.page.evaluate("""() => {
            const v = n => document.querySelector(`[name="${n}"]:not([type=hidden])`)?.value ?? '';
            const c = n => document.querySelector(`[name="jqx-combobox-input-${n}"]`)?.value ?? '';
            return {art: c('art'), typ: c('typ'), kennung: v('geraetenr'), leitungsart: c('leitungsArt'),
                durchmesser: c('leitungsDurchmesser'), wasserlieferung: v('wasserlieferung'),
                strasse: v('strasse'), hausnr: v('hausnr'), plz: v('plz'), ort: v('ort'), ortsteil: v('ortsteil'),
                lat: v('latitude'), lon: v('longitude'), lage: v('bemerkung'),
                funktion: document.querySelector('input[type=hidden]#funktion')?.value === 'true'}; }""")
        self.page.locator("#cancelButton").click()
        self._warte()
        koord = lambda x: "" if (x or "").strip() in ("", "0", "0.0") else x.strip()  # noqa: E731
        m = re.search(r"\d+", w["wasserlieferung"] or "")
        return _ohne_i(w["art"]), Stammdaten(
            kennung=w["kennung"].strip(), typ=_ohne_i(w["typ"]), strasse=w["strasse"].strip(),
            hausnr=w["hausnr"].strip(), plz=w["plz"].strip(), ort=w["ort"].strip(), ortsteil=w["ortsteil"].strip(),
            lat=koord(w["lat"]), lon=koord(w["lon"]), lage=w["lage"].strip(), funktion=w["funktion"],
            wasserlieferung=m.group(0) if m else "", leitungsart=_ohne_i(w["leitungsart"]),
            durchmesser=_ohne_i(w["durchmesser"]))

    def bild_vorhanden(self) -> bool | None:
        """Hat das gerade geöffnete Objekt ein Stammdaten-Bild? None = nicht feststellbar.
        Ohne Bild liefert FeuerON ein immer gleiches Ersatzbild (siehe BILD_PLATZHALTER)."""
        try:
            r = self.page.request.get(f"{BASIS}/ws-prStamm-image-hydranten.do")
            if not r.ok or not (r.headers.get("content-type") or "").startswith("image/"):
                return None
            return hashlib.sha1(r.body()).hexdigest()[:12] not in BILD_PLATZHALTER
        except Exception:  # noqa: BLE001
            return None

    def brunnen_laden(self) -> list[tuple[str, Stammdaten, str, list[Mangel], bool | None]]:
        """Alle Löschbrunnen: (FeuerON-ID, Stammdaten, letzte Prüfung, alle Mängel, Bild vorhanden)."""
        res = []
        ids = self._brunnen_ids()
        self.log(f"{len(ids)} Löschbrunnen gefunden.")
        for kenn, fid in ids.items():
            self._oeffne(kenn, fid)
            self._seite("Wasserentnahmestelle", "Stamm", "Stammdaten", kenn)
            art, stamm = self._lese_stamm()
            if ART_BRUNNEN.lower() not in art.lower():
                self.log(f"{kenn}: Art „{art}“ – übersprungen")
                continue
            bild = self.bild_vorhanden()
            self._seite("Wartung", "Prüfungen", "Prüfungen", kenn)
            daten = [z[0] for z in self._zeilen() if z and _datum_key(z[0]) != (0, 0, 0)]
            letzte = max(daten, key=_datum_key)[:10] if daten else ""
            self._seite("Wartung", "Mängel", "Mängel", kenn)
            maengel = [Mangel(nr=z[0], status=z[1], datum=z[2][:10], text=z[3])
                       for z in self._zeilen() if len(z) >= 4]
            offen = sum(m.status != ERLEDIGT for m in maengel)
            bild_text = {True: "Bild vorhanden", False: "kein Bild", None: "Bild unbekannt"}[bild]
            self.log(f"{kenn}: letzte Prüfung {letzte or '–'}, {offen} offene Mängel, {bild_text}")
            res.append((fid, stamm, letzte, maengel, bild))
        return res

    def speichere_stamm(self, s: Stammdaten, fid: str | None, kennung_alt: str, speichern: bool) -> str:
        """Legt einen Löschbrunnen an (fid=None) oder ändert ihn. Liefert die FeuerON-ID (bei Test: '')."""
        p = self.page
        if fid:
            self._oeffne(kennung_alt, fid)
            self._seite("Wasserentnahmestelle", "Stamm", "Stammdaten", kennung_alt)
            p.locator("#changeButton").click()
        else:
            self._ws_baum()
            # Die ID newButton gibt es doppelt, daher über die Beschriftung
            p.locator('input[value="Neue Wasserentnahmestelle"]').first.click()
        self._warte()
        p.locator('input[name=geraetenr]').wait_for(state="visible")
        # Auswahllisten zuerst: sie können das Formular neu laden
        self._waehle("art", ART_BRUNNEN)
        self._waehle("typ", s.typ)
        if s.leitungsart:
            self._waehle("leitungsArt", s.leitungsart)
        if s.durchmesser:
            self._waehle("leitungsDurchmesser", s.durchmesser)
        for name, wert in [("geraetenr", s.kennung[:MAX_KENNUNG]),
                           ("wasserlieferung", f"{s.wasserlieferung} l/min" if s.wasserlieferung else ""),
                           ("strasse", s.strasse), ("hausnr", s.hausnr), ("plz", s.plz), ("ort", s.ort),
                           ("ortsteil", s.ortsteil), ("latitude", s.lat), ("longitude", s.lon), ("bemerkung", s.lage)]:
            self._setze_text(name, wert)
        self._setze_checkbox("funktion", s.funktion)
        if p.locator('input[name=geraetenr]').input_value() != s.kennung[:MAX_KENNUNG]:
            raise FeuerOnFehler("Identifikation ließ sich nicht setzen.")
        if not speichern:
            self._abbrechen()
            return ""
        p.locator("#saveButton").click()
        self._warte()
        p.get_by_text(re.compile(rf"Stammdaten für:\s*{re.escape(s.kennung)}(\s|$)")).first.wait_for()
        self._ids = None
        if fid:
            return fid
        neu = self._brunnen_ids().get(s.kennung)
        if not neu:
            raise FeuerOnFehler("Brunnen gespeichert, aber in der Liste nicht gefunden – bitte in FeuerON prüfen.")
        return neu

    def lade_bild(self, kenn: str, fid: str | None, datei: Path, speichern: bool) -> str:
        """Lädt das Stammdaten-„Bild“ hoch (ersetzt ein vorhandenes)."""
        if not datei.is_file():
            raise FeuerOnFehler(f"Bild nicht gefunden: {datei}")
        p = self.page
        self._oeffne(kenn, fid)
        self._seite("Wasserentnahmestelle", "Bild", "Bild", kenn)
        p.locator("#changeButton").click()
        self._warte()
        p.locator("input[type=file][name=formFile]").set_input_files(str(datei))
        if not speichern:
            self._abbrechen()
            return f"Bild „{datei.name}“ ausgewählt (Test)"
        p.locator('input[type=submit][name=upload]').click()   # „Hochladen“
        self._warte()
        speichern_knopf = p.locator("#saveButton")
        if speichern_knopf.count() and speichern_knopf.first.is_visible() and speichern_knopf.first.is_enabled():
            speichern_knopf.first.click()
            self._warte()
        return f"Bild „{datei.name}“ hochgeladen"

    def trage_pruefwerte(self, kenn: str, fid: str | None, datum: str,
                         werte: list[tuple[str, str, str, str]], speichern: bool) -> str:
        """Prüfwerte (Bezeichnung, Kürzel, Wert, Einheit) zur Prüfung vom angegebenen Datum."""
        self._oeffne(kenn, fid)
        self._seite("Wartung", "Prüfwerte", "Prüfwerte", kenn)
        for bez, kurz, wert, einheit in werte:
            anzahl = self._anzahl()
            self.page.locator('input[name="new"][value="Neuer Eintrag"]').click()
            self.page.locator('input[name=bezeich]').wait_for(state="visible")
            if datum not in self._combo_wert("pruefung"):
                # Vorgewählt ist die Prüfung mit dem spätesten Datum, nicht die zuletzt angelegte
                optionen = self.page.evaluate(
                    "() => [...document.querySelectorAll('select[name=pruefung] option')].map(o => o.text.trim())")
                passend = [o for o in optionen if datum in o]
                if len(passend) != 1:
                    self._abbrechen()
                    raise FeuerOnFehler(f"Prüfung vom {datum} ist für Prüfwerte nicht eindeutig auswählbar "
                                        f"({len(passend)} Treffer).")
                self._waehle("pruefung", passend[0])
                self.page.locator('input[name=bezeich]').wait_for(state="visible")
            for name, v in [("bezeich", bez), ("kurzel", kurz), ("einheit", einheit), ("wert", wert)]:
                self._setze_text(name, v)
            if not speichern:
                self._abbrechen()
                continue
            self._speichern_und_zaehlen(anzahl, "Prüfwert")
        return f"{len(werte)} Prüfwert(e) " + ("eingetragen" if speichern else "ausgefüllt (Test)")

    def lege_mangel_an(self, kenn: str, fid: str | None, nr: str, text: str, datum: str, zeit: str,
                       speichern: bool) -> str:
        self._oeffne(kenn, fid)
        self._seite("Wartung", "Mängel", "Mängel", kenn)
        if any(z and z[0] == nr for z in self._zeilen()):
            raise FeuerOnFehler(f"Mangel-Nummer {nr} gibt es schon.")
        anzahl = self._anzahl()
        p = self.page
        p.locator('input[name="new"][value="Neuer Eintrag"]').click()
        p.locator('input[name=mangelNr]').wait_for(state="visible")
        p.locator('input[name=mangelNr]').fill(nr[:MAX_MANGELNR])
        p.locator('input[name="datum.date"]').fill(datum)
        p.locator('input[name="datum.date"]').press("Tab")
        p.locator('input[name="datum.time"]').fill(zeit)
        p.locator('input[name="datum.time"]').press("Tab")
        p.locator('input[name=mangel]').fill(text[:MAX_MANGEL])
        if _ohne_i(self._combo_wert("mangelStatus")) != "Neu gemeldet":
            self._waehle("mangelStatus", "Neu gemeldet")
        if not speichern:
            self._abbrechen()
            return f"Mangel {nr} ausgefüllt (Test)"
        self._speichern_und_zaehlen(anzahl, "Mangel")
        return f"Mangel {nr} angelegt"

    def bearbeite_mangel(self, kenn: str, fid: str | None, nr: str, erledigt: bool, vermerk: str,
                         speichern: bool) -> str:
        """Setzt einen bestehenden Mangel auf „Erledigt“ und/oder hängt einen Vermerk an die Bemerkung."""
        self._oeffne(kenn, fid)
        self._seite("Wartung", "Mängel", "Mängel", kenn)
        p = self.page
        zelle = p.locator("[role=grid] [role=gridcell]", has_text=re.compile(rf"^\s*{re.escape(nr)}\s*$"))
        if not zelle.count():
            raise FeuerOnFehler(f"Mangel {nr} nicht gefunden.")
        zelle.first.click()
        self._warte()
        p.locator("#changeButton").click()
        self._warte()
        p.locator('input[name=mangelNr]').wait_for(state="visible")
        if p.locator('input[name=mangelNr]').input_value().strip() != nr:
            self._abbrechen()
            raise FeuerOnFehler(f"Falscher Mangel geöffnet (erwartet {nr}).")
        if erledigt:
            self._waehle("mangelStatus", ERLEDIGT)
        alt = p.locator('textarea[name=bemerkung]').input_value().rstrip()
        p.locator('textarea[name=bemerkung]').fill(f"{alt}\n{vermerk}" if alt else vermerk)
        if not speichern:
            self._abbrechen()
            return f"Mangel {nr} ausgefüllt (Test)"
        p.locator("#saveButton").click()
        self._warte()
        p.wait_for_timeout(1000)
        return f"Mangel {nr} " + ("erledigt" if erledigt else "bestätigt")


def pruefdaten_aus_excel(datei: Path) -> dict[str, str]:
    """Liest den Bericht „Intervallüberwachung“: Kennung -> jüngste „letzte Prüfung“ über alle Intervalle."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(datei, read_only=True, data_only=True)
    except Exception as ex:  # noqa: BLE001
        raise FeuerOnFehler(f"Bericht nicht lesbar: {ex}") from ex
    try:
        zeilen = [list(z) for z in wb.active.iter_rows(values_only=True)]
    finally:
        wb.close()
    kopf = next((i for i, z in enumerate(zeilen) if "Identifikation" in z), None)
    if kopf is None or kopf + 1 >= len(zeilen):
        raise FeuerOnFehler("Bericht hat ein unbekanntes Format (Spalte „Identifikation“ fehlt).")
    sp_id = zeilen[kopf].index("Identifikation")
    sp_letzte = [i for i, t in enumerate(zeilen[kopf + 1]) if str(t or "").strip().lower() == "letzte prüfung"]
    if not sp_letzte:
        raise FeuerOnFehler("Bericht hat ein unbekanntes Format (Spalte „letzte Prüfung“ fehlt).")

    def als_text(w) -> str:
        if hasattr(w, "strftime"):
            return w.strftime("%d.%m.%Y")
        return str(w or "").strip()[:10]

    daten: dict[str, str] = {}
    for z in zeilen[kopf + 2:]:
        kenn = str(z[sp_id] or "").strip() if sp_id < len(z) else ""
        if not kenn:
            continue
        werte = [als_text(z[i]) for i in sp_letzte if i < len(z)]
        werte = [w for w in werte if _datum_key(w) != (0, 0, 0)]
        daten[kenn] = max(werte, key=_datum_key) if werte else ""
    return daten
