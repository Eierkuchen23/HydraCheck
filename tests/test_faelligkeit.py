from datetime import date

import pytest

from hydracheck import faelligkeit as F

HEUTE = date(2026, 12, 22)


@pytest.mark.parametrize("letzte, jahre, vorwarnung, erwartet", [
    ("", 1, 2, ("", "rot")),                              # nie geprüft
    ("kein Datum", 1, 2, ("", "rot")),
    ("22.12.2025", 1, 2, ("22.12.2026", "orange")),       # heute fällig
    ("21.12.2025", 1, 2, ("21.12.2026", "rot")),          # gestern fällig
    ("22.02.2026", 1, 2, ("22.02.2027", "orange")),       # genau Beginn der Vorwarnzeit
    ("23.02.2026", 1, 2, ("23.02.2027", "")),
    ("22.12.2026", 1, 0, ("22.12.2027", "")),
    ("19.09.2020", 1, 2, ("19.09.2021", "lila")),         # mehr als 5 Jahre überfällig
    ("19.09.2020", 2, 2, ("19.09.2022", "rot")),
    ("22.12.2020", 1, 2, ("22.12.2021", "rot")),          # genau 5 Jahre überfällig
    ("21.12.2020", 1, 2, ("21.12.2021", "lila")),
    ("29.02.2024", 1, 2, ("28.02.2025", "rot")),          # Schalttag
])
def test_bewerte(letzte, jahre, vorwarnung, erwartet):
    assert F.bewerte(letzte, jahre, vorwarnung, HEUTE) == erwartet


def test_plus_monate_monatsende():
    assert F.plus_monate(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert F.plus_monate(date(2026, 4, 30), -2) == date(2026, 2, 28)
    assert F.plus_monate(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_juengste_und_zaehle():
    assert F.juengste("19.09.2020", "", "18.12.2026", "x") == "18.12.2026"
    assert F.juengste("", "x") == ""
    assert F.zaehle(["rot", "rot", "", "lila", "orange"]) == \
        "1 über 5 Jahre überfällig · 2 überfällig/nie geprüft · 1 bald fällig"
    assert F.zaehle(["", ""]) == ""


def test_einstellungen_mit_ungueltigen_werten():
    assert F.einstellungen({}, "hydranten") == (1, 2)
    assert F.einstellungen({"abstand_brunnen": 2, "vorwarnung_monate": "3"}, "brunnen") == (2, 3)
    assert F.einstellungen({"abstand_brunnen": 7, "vorwarnung_monate": "x"}, "brunnen") == (1, 2)
    assert F.einstellungen({"vorwarnung_monate": 99}, "brunnen") == (1, 12)


def test_pruefdaten_speichern_und_laden(tmp_path):
    datei = tmp_path / "pruefdaten.json"
    p = F.Pruefdaten(datei)
    assert p.stand == "" and p.letzte("UH-001-010") == ""
    p.setze({"UH-001-010": "01.02.2026", "ÜH-002-020": "03.04.2025"}, "22.12.2026")
    q = F.Pruefdaten(datei)
    assert q.stand == "22.12.2026"
    assert q.letzte("uh-001-010") == "01.02.2026"
    assert q.letzte("UeH-002-020") == "03.04.2025"      # Ü und Ue gelten als gleich
    assert q.letzte(None) == ""


def test_pruefdaten_kaputte_datei(tmp_path):
    datei = tmp_path / "pruefdaten.json"
    datei.write_text("{kaputt", encoding="utf-8")
    assert F.Pruefdaten(datei).daten == {}
