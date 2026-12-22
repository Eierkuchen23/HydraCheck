from hydracheck import brunnen as bm
from hydracheck.feueron import Mangel, Stammdaten


def test_schema_fehler():
    assert bm.schema_fehler(bm.SCHEMA_STANDARD) == ""
    assert "genau einmal {Nr}" in bm.schema_fehler("LB-{Kürzel}-{Straße}")
    assert "Unbekannter Platzhalter" in bm.schema_fehler("LB-{Gemeinde}-{Nr}")
    assert "Geschweifte Klammern" in bm.schema_fehler("LB-{Nr}}")
    assert bm.schema_fehler("  ") == "Bitte ein Schema eingeben."


def test_kennung_vorschlag_zaehlt_hoch():
    werte = {"Kürzel": "AHD", "Straße": "Schulstraße"}
    assert bm.kennung_vorschlag(werte, []) == "LB-AHD-Schulstraße-01"
    vorhanden = ["LB-AHD-Schulstraße-01", "lb-ahd-schulstraße-03", "LB-AHD-Mühlenweg-07"]
    assert bm.kennung_vorschlag(werte, vorhanden) == "LB-AHD-Schulstraße-04"


def test_kennung_vorschlag_leere_platzhalter_und_ohne_strasse():
    assert bm.kennung_vorschlag({"Kürzel": "", "Straße": "Weg"}, []) == "LB-Weg-01"
    assert bm.kennung_vorschlag({"Kürzel": "AHD", "Straße": ""}, []) == ""
    assert bm.schema_beispiel("{Ort}_{Nr}", ort="Musterdorf") == "Musterdorf_01"


def test_kennung_fehler():
    assert bm.kennung_fehler("LB-1", []) == ""
    assert "gibt es schon" in bm.kennung_fehler("lb-1 ", ["LB-1"])
    assert "höchstens 35" in bm.kennung_fehler("x" * 36, [])


def test_koordinaten_aus_links():
    assert bm.koordinaten("52.56, 10.05") == ("52.560000", "10.050000")
    assert bm.koordinaten("https://www.google.com/maps/place/x/@52.1,10.2,17z/data=!3d52.123456!4d10.654321") == \
        ("52.123456", "10.654321")
    assert bm.koordinaten("https://maps.google.com/?q=52.5%2C10.5") == ("52.500000", "10.500000")
    assert bm.koordinaten("irgendwas") is None
    assert bm.koordinaten("95, 10") is None


def test_zahl():
    assert bm.zahl("-0,4") == -0.4
    assert bm.zahl("") is None
    assert bm.zahl("abc") is None


def test_speichern_laden_und_zusammenfuehren(tmp_path):
    datei = tmp_path / "loeschbrunnen.json"
    lokal = [bm.Brunnen(stamm=Stammdaten(kennung="LB-B"), fid="2", geaendert=True),
             bm.Brunnen(stamm=Stammdaten(kennung="LB-Neu"))]
    lokal[0].pruefung.aktiv = True
    bm.speichere(datei, lokal)
    geladen = bm.lade(datei)
    assert [b.stamm.kennung for b in geladen] == ["LB-B", "LB-Neu"]
    assert geladen[0].pruefung.aktiv

    aus_feueron = [("1", Stammdaten(kennung="LB-A"), "01.01.2026", [Mangel("1", "Offen", "01.01.2026", "x")], True),
                   ("2", Stammdaten(kennung="LB-B alt"), "02.02.2026", [], False)]
    neu = bm.zusammenfuehren(geladen, aus_feueron)
    assert [b.stamm.kennung for b in neu] == ["LB-A", "LB-B", "LB-Neu"]   # lokale Änderung bleibt
    b = next(x for x in neu if x.fid == "2")
    assert b.geaendert and b.pruefung.aktiv and b.letzte_pruefung == "02.02.2026"
    assert len(next(x for x in neu if x.fid == "1").offene) == 1
