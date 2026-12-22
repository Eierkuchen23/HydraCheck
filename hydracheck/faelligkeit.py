"""Fälligkeit der Prüfungen: aus letzter Prüfung und Prüfabstand; Prüfdaten aus FeuerON zwischenspeichern."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ABSTAENDE = {"1 Jahr": 1, "2 Jahre": 2}
STANDARD_ABSTAND = 1            # Jahre
STANDARD_VORWARNUNG = 2         # Monate
LILA_AB_JAHREN = 5              # so lange überfällig -> lila

# Stufe -> (Hintergrund, Text in der Statuszeile)
FARBEN = {"lila": "#e4d2f5", "rot": "#f8d0d0", "orange": "#fde3c2"}
NAMEN = {"lila": "über 5 Jahre überfällig", "rot": "überfällig/nie geprüft", "orange": "bald fällig"}
ERKLAERUNG = (f"Fällig = letzte Prüfung + Prüfabstand (Einstellungen). Farben: lila = mehr als {LILA_AB_JAHREN} "
              "Jahre überfällig, rot = überfällig oder keine Prüfung bekannt, orange = innerhalb der Vorwarnzeit "
              "fällig. Letzte Prüfung = jüngstes Datum aus CUN-Karte bzw. Brunnenliste und den zuletzt aus FeuerON "
              "geladenen Prüfdaten.")


def datum(text: str) -> date | None:
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", (text or "").strip()[:10])
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def text(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def plus_monate(d: date, monate: int) -> date:
    j, m = divmod(d.month - 1 + monate, 12)
    jahr, monat = d.year + j, m + 1
    for tag in (d.day, 30, 29, 28):          # 31. bzw. 29.02. auf Monatsende kürzen
        try:
            return date(jahr, monat, tag)
        except ValueError:
            continue
    raise ValueError(d)


def juengste(*daten: str) -> str:
    """Jüngstes gültiges Datum (TT.MM.JJJJ) oder ""."""
    gueltig = [d for d in (datum(x) for x in daten) if d]
    return text(max(gueltig)) if gueltig else ""


def bewerte(letzte: str, jahre: int, vorwarnung_monate: int, heute: date | None = None) -> tuple[str, str]:
    """(fällig am, Stufe) mit Stufe "lila", "rot", "orange" oder ""."""
    heute = heute or date.today()
    d = datum(letzte)
    if d is None:
        return "", "rot"
    faellig = plus_monate(d, 12 * jahre)
    if heute > plus_monate(faellig, 12 * LILA_AB_JAHREN):
        stufe = "lila"
    elif heute > faellig:
        stufe = "rot"
    elif heute >= plus_monate(faellig, -vorwarnung_monate):
        stufe = "orange"
    else:
        stufe = ""
    return text(faellig), stufe


def zaehle(stufen: list[str]) -> str:
    """z. B. "2 überfällig/nie geprüft · 1 bald fällig" (leer, wenn nichts fällig)."""
    return " · ".join(f"{stufen.count(s)} {NAMEN[s]}" for s in ("lila", "rot", "orange") if stufen.count(s))


def einstellungen(einst: dict, art: str) -> tuple[int, int]:
    """(Prüfabstand in Jahren, Vorwarnzeit in Monaten) für art "hydranten" oder "brunnen"."""
    try:
        jahre = int(einst.get(f"abstand_{art}", STANDARD_ABSTAND))
    except (TypeError, ValueError):
        jahre = STANDARD_ABSTAND
    try:
        vorwarnung = int(einst.get("vorwarnung_monate", STANDARD_VORWARNUNG))
    except (TypeError, ValueError):
        vorwarnung = STANDARD_VORWARNUNG
    return (jahre if jahre in ABSTAENDE.values() else STANDARD_ABSTAND), max(0, min(vorwarnung, 12))


def norm(kennung: str) -> str:
    return (kennung or "").strip().upper().replace("Ü", "UE")


class Pruefdaten:
    """Letzte Prüfung je Wasserentnahmestelle laut FeuerON (Kennung normalisiert), mit Abrufdatum."""

    def __init__(self, datei: Path) -> None:
        self.datei = datei
        self.stand, self.daten = "", {}
        try:
            d = json.loads(datei.read_text(encoding="utf-8"))
            self.stand, self.daten = d.get("stand", ""), dict(d.get("daten", {}))
        except (OSError, ValueError, AttributeError):
            pass

    def letzte(self, kennung: str | None) -> str:
        return self.daten.get(norm(kennung or ""), "")

    def setze(self, daten: dict[str, str], stand: str) -> None:
        self.daten = {norm(k): v for k, v in daten.items()}
        self.stand = stand
        try:
            self.datei.parent.mkdir(parents=True, exist_ok=True)
            self.datei.write_text(json.dumps({"stand": stand, "daten": self.daten}, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
        except OSError:
            pass
