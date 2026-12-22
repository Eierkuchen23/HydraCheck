import openpyxl
import pytest

from hydracheck import brunnen as bm
from hydracheck import brunnen_import as bi
from hydracheck.feueron import TYPEN_BRUNNEN, Mangel, Stammdaten

EINST = {"kuerzel": "AHD", "plz": "29352", "ort": "Musterdorf"}


def leer(**w):
    return {"typ": "", "leitungsart": "", "durchmesser": "", **w}


def test_vorlage_ausfuellen_und_einlesen(tmp_path):
    datei = tmp_path / "vorlage.xlsx"
    bi.vorlage_schreiben(datei)
    wb = openpyxl.load_workbook(datei)
    assert wb.sheetnames == ["Löschbrunnen", "Hinweise", "Listen"]
    ws = wb["Löschbrunnen"]
    kopf = [c.value for c in ws[1]]
    zeile = {"Straße": "Schulstraße", "Hausnummer": "13", "Breitengrad": "52,6", "Längengrad": "10,08",
             "Wasserlieferung (l/min)": "1200,0", "Leitungsdurchmesser": "DN 80", "Typ": "klein pumpe"}
    ws.append([zeile.get(k) for k in kopf])
    wb.save(datei)
    daten, unbekannt = bi.einlesen(datei)
    assert unbekannt == []
    [z] = bi.pruefen(daten, [], EINST)
    assert z.fehler == []
    s = z.stamm
    assert (s.kennung, s.lat, s.lon, s.wasserlieferung, s.durchmesser, s.plz) == \
        ("LB-AHD-Schulstraße-01", "52.600000", "10.080000", "1200", "80", "29352")
    assert s.typ == "Klein (400 bis 800 Liter) mit Tiefenpumpe"


def test_csv_semikolon_cp1252_mit_eigenen_ueberschriften(tmp_path):
    datei = tmp_path / "liste.csv"
    datei.write_bytes("Titel\nStraße;Nr.;Breite;Länge;Funktionstüchtig\nMühlenweg;2;52.6;10.1;nein\n".encode("cp1252"))
    daten, _ = bi.einlesen(datei)
    [z] = bi.pruefen(daten, [], EINST)
    assert z.fehler == [] and z.stamm.strasse == "Mühlenweg" and z.stamm.funktion is False


def test_fehler_und_doppelte(tmp_path):
    daten = [(2, leer(kennung="LB-1", lat="52.6")),                    # nur Breitengrad
             (3, leer(kennung="LB-1", strasse="A")),                    # doppelte Kennung zu vorhandener
             (4, leer(strasse="B", typ="Schwimmbad")),
             (5, leer(strasse="C", wasserlieferung="viel")),
             (6, leer(strasse="D", durchmesser="90"))]
    fehler = [z.fehler for z in bi.pruefen(daten, ["lb-1"], EINST)]
    assert "Breiten- und Längengrad nur zusammen" in fehler[0]
    assert any("gibt es schon" in f for f in fehler[1])
    assert any("unbekannt" in f for f in fehler[2])
    assert "Wasserlieferung keine ganze Zahl" in fehler[3]
    assert any("nicht in FeuerON wählbar" in f for f in fehler[4])


def test_doppelte_an_der_lage():
    daten = [(2, leer(strasse="A", lat="52.60010", lon="10.08")),     # 11 m neben vorhandenem
             (3, leer(strasse="B", lat="52.70", lon="10.20")),
             (4, leer(strasse="B", lat="52.70010", lon="10.20")),     # 11 m neben Zeile 3
             (5, leer(strasse="C", lat="52.65", lon="10.08"))]        # frei
    z = bi.pruefen(daten, [], EINST, [(52.6, 10.08, "LB-X")])
    nah = [[h for h in x.hinweise if "doppelt?" in h] for x in z]
    assert nah[0] == ["nur 11 m neben LB-X (schon in der Liste) – doppelt?"]
    assert nah[1] == []
    assert nah[2] == ["nur 11 m neben Zeile 3 – doppelt?"]
    assert nah[3] == []
    assert bi.abstand_m((52.6, 10.08), (52.6001, 10.08)) == pytest.approx(11.1, abs=0.1)


def test_unlesbare_dateien(tmp_path):
    for name, inhalt in [("x.pdf", b"%PDF"), ("kaputt.xlsx", b"kein zip"), ("leer.csv", b"a;b\n1;2\n")]:
        datei = tmp_path / name
        datei.write_bytes(inhalt)
        with pytest.raises(bi.ImportFehler):
            bi.einlesen(datei)


def test_export_laesst_sich_wieder_importieren(tmp_path):
    datei = tmp_path / "export.xlsx"
    brunnen = [bm.Brunnen(stamm=Stammdaten(kennung="LB-A", typ=TYPEN_BRUNNEN[0], strasse="Am Markt", hausnr="3",
                                           lat="52.600000", lon="10.080000", lage="=hinter Kirche",
                                           wasserlieferung="1200", leitungsart="Saugwasserleitung",
                                           durchmesser="80"),
                          fid="1", maengel=[Mangel("1", "Offen", "10.01.2026", "Schild fehlt")]),
               bm.Brunnen(stamm=Stammdaten(kennung="LB-B", strasse="Weg", funktion=False))]
    bi.liste_schreiben(brunnen, datei, lambda b: ("10.01.2026", "10.01.2027", "orange") if b.fid
                       else ("", "", "rot"))
    ws = openpyxl.load_workbook(datei).active
    kopf = [c.value for c in ws[1]]
    erste = dict(zip(kopf, [c.value for c in ws[2]]))
    assert erste["Fällig am"] == "10.01.2027" and erste["Fälligkeit"] == "bald fällig"
    assert erste["Offene Mängel"] == "1: Schild fehlt (Offen, 10.01.2026)" and erste["In FeuerON"] == "ja"
    assert erste["Genaue Lage"] == "=hinter Kirche"                     # Text, keine Formel
    assert ws.cell(3, kopf.index("Fällig am") + 1).value == "nie geprüft"
    daten, unbekannt = bi.einlesen(datei)
    assert "Fällig am" in unbekannt
    z = bi.pruefen(daten, [], {})        # ohne Vorgaben für PLZ/Ort, sonst würden leere Felder gefüllt
    assert [x.fehler for x in z] == [[], []]
    assert z[0].stamm == brunnen[0].stamm and z[1].stamm.funktion is False
