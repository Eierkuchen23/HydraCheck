import openpyxl
import pytest

from hydracheck import fehlende as fm
from hydracheck import hilfe, karte


def test_versionsabgleich():
    assert hilfe.versionsabgleich("", "2026.1.1", "2026.1.1") == (False, False, ["FeuerON-Version nicht erkannt."])
    update, abweichend, zeilen = hilfe.versionsabgleich("2026.2.0", "2026.1.1", "2026.1.1")
    assert update and abweichend and len(zeilen) == 3
    assert hilfe.versionsabgleich("2026.1.1", "2026.1.1", "2026.1.1")[:2] == (False, False)
    assert hilfe.versionsabgleich("2026.1.1", "", "2026.1.1")[:2] == (False, False)


@pytest.mark.parametrize("lat, lon", [(52.6, 10.08), (47.3, 5.9), (-33.9, 151.2)])
def test_karte_umrechnung_hin_und_zurueck(lat, lon):
    for z in (5, 14, 19):
        la, lo = karte.nach_grad(*karte.nach_pixel(lat, lon, z), z)
        assert la == pytest.approx(lat, abs=1e-9) and lo == pytest.approx(lon, abs=1e-9)


def test_karte_hilfen():
    assert karte.koordinaten("52,6", "10.08") == (52.6, 10.08)
    assert karte.koordinaten("abc", "10") is None and karte.koordinaten("0", "0") is None
    assert karte.mitte([("52", "10"), ("54", "12"), ("x", "1")]) == (53, 11)
    assert karte.mitte([]) is None
    assert karte.wasser_art({"emergency": "fire_hydrant", "fire_hydrant:type": "underground"}) == \
        ("hydrant", "Unterflurhydrant")
    assert karte.wasser_art({"emergency": "fire_hydrant", "fire_hydrant:type": "pipe",
                             "water_source": "groundwater"})[0] == "brunnen"
    assert karte.wasser_art({"emergency": "suction_point"})[0] == "saugstelle"


def test_fehlende_speichern_laden_excel(tmp_path):
    foto = tmp_path / "IMG_1.JPG"
    foto.write_bytes(b"jpg")
    liste = [fm.FehlenderHydrant(nr=2, strasse="Dorfstr", hausnr="3", lat="52.6", lon="10.08", maengel=[0],
                                 bilder=[str(foto), str(tmp_path / "fehlt.jpg")]),
             fm.FehlenderHydrant(nr=1, lage="am Teich\nhinter der Scheune")]
    datei = tmp_path / "fehlende.json"
    fm.speichere(datei, liste, 5)
    geladen, letzte = fm.lade(datei)
    assert [h.nr for h in geladen] == [1, 2] and letzte == 5
    assert geladen[0].adresse == "am Teich"
    ziel = tmp_path / "aus" / "Fehlende.xlsx"
    fehlend = fm.excel_schreiben(geladen, ziel)
    assert fehlend == [str(tmp_path / "fehlt.jpg")]
    assert (ziel.parent / "Fehlender_Hydrant_02_Dorfstr_3_1.jpg").is_file()
    ws = openpyxl.load_workbook(ziel).active
    assert ws.max_row == 3 and ws.cell(3, 11).hyperlink.target.endswith("q=52.6,10.08")
