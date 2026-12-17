# FeuerON – Hydranten-Prüfung (Analyse, Version 2026.21.4)

Untersucht am 07. und 17.12.2026 im Browser, ohne etwas zu speichern.

## Navigation

1. Login: `https://www.feueron.de/feueron/login.do`
2. Technik: `/feueron/modul-switch.do?modul=ws`, Reiter **Wasserentnahmestellen**
3. Baum links: Löschwasserbrunnen / Überflurhydrant (`01_ÜH DN 25`) / Unterflurhydrant (`03_UH DN 80`, `04_UH DN 100`). Ein Klick auf einen Typ listet die Hydranten als Links:
   `UH-123-045, Hauptstraße, Musterdorf` → `/feueron/ws-equipmselect.do?id=100003`
4. Hydrant öffnen → Stammdaten (`ws-page-hydranten-Stamm.do?id=…`); Feld „Funktionstüchtig“ (Checkbox).
5. Reiter **Wartung** → Unterreiter Prüfungen | Intervalle | Mängel | Ersatzteile | Prüfwerte.

Die Identifikation in FeuerON (`UH-123-045`) entspricht dem Ende der Bemerkung auf der CUN-Karte (`FFW-Musterdorf 02 UH-123-045`).

Name des Kontos: Kopfzeile, `.uib-menubar__global-functions button small b`.

## Prüfung anlegen (Wartung → Prüfungen → „Neuer Eintrag“)

Formular `ws-page-hydranten-Pruf.do`, Buttons `input[name=new][value="Neuer Eintrag"]`, `#saveButton`, `#cancelButton`.
Achtung: Die ID `newButton` gibt es doppelt, der erste Treffer ist „Neue Wasserentnahmestelle“.

| Feld | name | Hinweis |
|---|---|---|
| Intervall * | `prufgrundId` (jqxComboBox) | `2307` = Allgemeine Überprüfung, `1993` = Jährliche Überprüfung. Änderung lädt das Formular neu; nur per Klick setzen, nicht per Skript |
| Prüfer | `pruefer` | max. 25 Zeichen |
| Prüfdatum * | `datum.date`, `datum.time` | Uhrzeit ist Pflichtfeld und wird nicht vorbelegt |
| Nächste Prüfung | `naechste` | leer = automatisch berechnet |
| Befund | `beurteilungstext` | max. 80 Zeichen |
| Bemerkung | `bemerkung` | Textarea |
| Prüfung bestanden | jqx-Checkbox `jqx-checkbox-funktion` → hidden `funktion` (true/false) | |
| Bezeichnung Prüfdokument | `dokumentBezeichnung` | |
| Prüfdokument | `theFile` (file) | Upload, z. B. ausgefüllte Karte |

Weitere, nicht benötigte Felder: `anzahl`, `einheit`, `aktBetrH`, `pauschalBetrag`, `aktKm`, `naechstKm`, `naechstH`.

## Mangel anlegen (Wartung → Mängel → „Neuer Eintrag“)

Formular `ws-page-hydranten-Mangel.do`.

| Feld | name | Hinweis |
|---|---|---|
| Mangel-Nummer * | `mangelNr` | Pflichtfeld |
| Status | `mangelStatus` | 0 Neu gemeldet, 5 Rückfragen, 10 In Planung, 20 Beauftragt, 30 In Arbeit, 99 Erledigt |
| Meldende Person | `meldendePerson` | |
| Mängeldatum | `datum.date`, `datum.time` | |
| Mangel | `mangel` | Text |
| Bemerkung | `bemerkung` | Textarea |

## Abgleich Karten ↔ FeuerON (Protokolle 2026)

Von 39 Karten sind 8 Hydranten in FeuerON (OF Musterdorf) nicht vorhanden:
(Liste entfernt.)
