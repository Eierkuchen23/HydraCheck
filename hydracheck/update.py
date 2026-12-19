"""Versionsprüfung: vergleicht die Programmversion mit dem neuesten GitHub-Release.

Fragt nur auf Knopfdruck bei GitHub nach (öffentliche Schnittstelle, ohne Anmeldung). Übertragen wird
dabei nichts außer der Anfrage selbst; als Kennung dient „HydraCheck/<Version>“.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import __version__

REPO = "Eierkuchen23/HydraCheck"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
TIMEOUT_S = 10


class UpdateFehler(Exception):
    pass


@dataclass
class Ergebnis:
    aktuell: str          # laufende Version
    neueste: str          # Version des neuesten Releases (ohne „v“)
    seite: str            # Release-Seite im Browser

    @property
    def neuer(self) -> bool:
        return versionstupel(self.neueste) > versionstupel(self.aktuell)


def versionstupel(text: str) -> tuple[int, ...]:
    """„v1.2.10“ → (1, 2, 10). Zusätze wie „-beta“ werden ignoriert."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", text.strip())
    if not m:
        raise UpdateFehler(f"Unbekanntes Versionsformat: {text!r}")
    return tuple(int(t) for t in m.group(1).split("."))


def pruefen(aktuell: str = __version__) -> Ergebnis:
    anfrage = urllib.request.Request(API, headers={
        "Accept": "application/vnd.github+json", "User-Agent": f"HydraCheck/{aktuell}"})
    try:
        with urllib.request.urlopen(anfrage, timeout=TIMEOUT_S) as antwort:
            daten = json.load(antwort)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            raise UpdateFehler("Auf GitHub gibt es noch kein Release.") from ex
        if ex.code in (403, 429):
            raise UpdateFehler("GitHub hat zu viele Anfragen gemeldet. Bitte später noch einmal versuchen.") from ex
        raise UpdateFehler(f"GitHub antwortet mit Fehler {ex.code}.") from ex
    except (urllib.error.URLError, TimeoutError, OSError) as ex:
        raise UpdateFehler("Keine Verbindung zu GitHub. Besteht eine Internetverbindung?") from ex
    except ValueError as ex:
        raise UpdateFehler("Unerwartete Antwort von GitHub.") from ex
    tag = str(daten.get("tag_name") or "")
    if not tag:
        raise UpdateFehler("Unerwartete Antwort von GitHub (keine Versionsangabe).")
    versionstupel(tag)  # Format prüfen
    return Ergebnis(aktuell=aktuell, neueste=tag.lstrip("vV"), seite=str(daten.get("html_url") or RELEASES))
