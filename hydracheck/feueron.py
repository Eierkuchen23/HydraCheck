"""Übertragung der Prüfergebnisse nach FeuerON (Browser-Automatisierung mit Playwright/Edge).

Der Nutzer meldet sich im geöffneten Browserfenster selbst an; das Programm speichert keine Zugangsdaten.
Aufbau der FeuerON-Masken: siehe docs/feueron.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

BASIS = "https://feueron.de/feueron"
LOGIN = f"{BASIS}/login.do"
INTERVALLE = ["Jährliche Überprüfung", "Allgemeine Überprüfung"]   # erster = Standard
MAX_PRUEFER, MAX_BEFUND = 25, 80   # Feldlängen in FeuerON
_KENNUNG = re.compile(r"\b(?:UH|ÜH|UeH|OH)-\d{3}-\d{3}\b")


def kennung(bemerkung: str) -> str | None:
    """Hydrantennummer aus der Kartenbemerkung, z. B. 'FFW-Musterdorf 02 UH-123-045' -> 'UH-123-045'."""
    m = _KENNUNG.search(bemerkung or "")
    return m.group(0) if m else None


def _norm(k: str) -> str:
    return k.upper().replace("Ü", "UE")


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


class FeuerOnFehler(Exception):
    pass


class FeuerOn:
    """Steuert ein sichtbares Edge-Fenster. Alle Methoden im selben Thread aufrufen."""

    def __init__(self, log: Callable[[str], None] = print) -> None:
        self.log = log
        self._pw = self._browser = self.page = None
        self._ids: dict[str, str] | None = None

    # ---------- Sitzung ----------
    def start(self) -> None:
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(channel="msedge", headless=False)
        except Exception:  # noqa: BLE001 – Edge fehlt: Chrome versuchen
            self._browser = self._pw.chromium.launch(channel="chrome", headless=False)
        self.page = self._browser.new_page(viewport={"width": 1280, "height": 900})
        self.page.set_default_timeout(20000)

    def anmelden(self, warte_sekunden: int = 600) -> None:
        """Öffnet die Anmeldeseite und wartet, bis der Nutzer sich angemeldet hat."""
        self.page.goto(LOGIN)
        self.log("Bitte im Browserfenster bei FeuerON anmelden …")
        try:
            self.page.wait_for_url(lambda u: "feueron" in u and "login.do" not in u and "logout" not in u,
                                   timeout=warte_sekunden * 1000)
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

    def _oeffne(self, kenn: str) -> None:
        fid = self.hydranten().get(_norm(kenn))
        if not fid:
            raise FeuerOnFehler(f"{kenn} ist in FeuerON nicht vorhanden.")
        self.page.goto(f"{BASIS}/ws-equipmselect.do?id={fid}")
        self._warte()

    def _reiter(self, text: str) -> None:
        self.page.get_by_text(text, exact=True).first.click()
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
        self._oeffne(e.kennung)
        self._reiter("Wartung")   # öffnet direkt „Prüfungen“
        # Sicherstellen, dass wirklich die Prüfungen dieses Hydranten offen sind
        self.page.get_by_text(re.compile(rf"Prüfungen für:\s*{re.escape(e.kennung)}\b", re.I)).first.wait_for()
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
            p.locator('input[name=dokumentBezeichnung]').fill(f"CUN Prüfkarte {e.kennung} {e.datum}")
            p.locator('input[name=theFile]').set_input_files(str(e.dokument))
        if not speichern:
            p.wait_for_timeout(1500)
            p.locator("#cancelButton").click()
            self._warte()
            return "Test: Formular ausgefüllt, nicht gespeichert"
        p.locator("#saveButton").click()
        self._warte()
        for _ in range(20):   # Neuladen nach dem Speichern abwarten
            try:
                if self._anzahl() == anzahl + 1:
                    break
            except Exception:  # noqa: BLE001 – Seite lädt gerade
                pass
            p.wait_for_timeout(500)
        else:
            raise FeuerOnFehler("Prüfung nach dem Speichern nicht in der Liste – bitte in FeuerON prüfen.")
        text = "Prüfung eingetragen"
        if not e.bestanden:
            text += "; " + self._setze_funktionstuechtig(e.kennung, False)
        return text

    def _setze_funktionstuechtig(self, kenn: str, wert: bool) -> str:
        self._reiter("Wasserentnahmestelle")
        self._reiter("Stamm")
        ist = self.page.locator('input[type=hidden]#funktion').first.input_value() == "true"
        if ist == wert:
            return "Funktionstüchtig war bereits " + ("an" if wert else "aus")
        self.page.locator("#changeButton").click()
        self._warte()
        self._setze_checkbox("funktion", wert)
        self.page.locator("#saveButton").click()
        self._warte()
        self.page.wait_for_timeout(1500)
        self._oeffne(kenn)   # neu laden und kontrollieren
        self._reiter("Wasserentnahmestelle")
        if (self.page.locator('input[type=hidden]#funktion').first.input_value() == "true") != wert:
            raise FeuerOnFehler("Prüfung ist eingetragen, aber „Funktionstüchtig“ wurde nicht geändert – bitte prüfen.")
        return "Funktionstüchtig " + ("gesetzt" if wert else "entfernt")
