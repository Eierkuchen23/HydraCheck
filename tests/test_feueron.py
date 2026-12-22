from datetime import datetime

import openpyxl

from hydracheck import feueron as F


def test_kennung_aus_kartenbemerkung():
    assert F.kennung("FFW-Musterdorf 02 UH-123-045") == "UH-123-045"
    assert F.kennung("ÜH-001-002 am Markt") == "ÜH-001-002"
    assert F.kennung("UeH-145-011") == "UeH-145-011"
    assert F.kennung("ohne Nummer") is None


def test_datum_key():
    assert F._datum_key("18.12.2026 12:00") == (2026, 12, 18)
    assert F._datum_key("") == (0, 0, 0)


def _bericht(datei, zeilen):
    """Nachbau des FeuerON-Berichts „Intervallüberwachung“ (Aufbau wie am 22.12.2026)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Organisation: Musterdorf", "Drägerware.ZMS Intervallüberwachung"])
    ws.append([])
    ws.append(["Version 1.0"])
    ws.append([])
    ws.append([])
    ws.append(["Modul", "Art", "Typ", "Identifikation", "Barcode", "Organisation", "Standort", "Standort Zusatz",
               "Wasserentnahmestellen: Allgemeine Überprüfung", None,
               "Wasserentnahmestellen: Jährliche Überprüfung", None])
    ws.append([None] * 8 + ["letzte Prüfung", "nächste Prüfung", "letzte Prüfung", "nächste Prüfung"])
    for z in zeilen:
        ws.append(z)
    wb.save(datei)


def test_pruefdaten_aus_bericht(tmp_path):
    datei = tmp_path / "Intervallueberwachung.xlsx"
    w = ["Wasserentnahmestellen", "Unterflurhydrant", "03_UH DN 80"]
    _bericht(datei, [
        w + ["UH-001-010", None, "Musterdorf", None, None, "19.09.2020", None, None, None],
        w + ["UH-001-020", None, "Musterdorf", None, None, "01.01.2024", None, "17.12.2026", "17.12.2027"],
        w + ["UH-001-030", None, "Musterdorf"],
        w + ["UH-001-040", None, "Musterdorf", None, None, datetime(2025, 3, 4), None, None, None],
        w + [None],
    ])
    assert F.pruefdaten_aus_excel(datei) == {"UH-001-010": "19.09.2020", "UH-001-020": "17.12.2026",
                                             "UH-001-030": "", "UH-001-040": "04.03.2025"}


def test_pruefdaten_unbekanntes_format(tmp_path):
    datei = tmp_path / "anders.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["Kennung", "Datum"])
    wb.save(datei)
    try:
        F.pruefdaten_aus_excel(datei)
    except F.FeuerOnFehler as ex:
        assert "unbekanntes Format" in str(ex)
    else:
        raise AssertionError("Fehler erwartet")
