# FeuerON – Hydranten-Prüfung (Analyse, Version 2026.21.4)

Untersucht am 07. und 17.12.2026 im Browser, ohne etwas zu speichern.

## Navigation

1. Login: `https://www.feueron.de/feueron/login.do`
   Formular (18.12.2026): Organisation als jqxDropDownList `#selectedOrganisationIndex` über verstecktem `select[name=selectedOrganisationIndex]` (632 Einträge, z. B. „Celle, Stadt“, Wert = Index); Auswahl per `jQuery('#selectedOrganisationIndex').jqxDropDownList('selectIndex', i)`. Danach `input[name=zmsLoginName]`, `input[name=zmsLoginPassword]`, Knopf `#loginButton`. Die Liste für die Einstellungen steht in `hydracheck/organisationen.py`.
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

## Bilder und Dokumente (untersucht am 19.12.2026, Version 2026.22.1)

- **Wasserentnahmestelle → Bild** (`ws-page-hydranten-StammBild.do`): genau ein Bild je Objekt. „Ändern“ → `input[type=file][name=formFile]` → Knopf „Hochladen“ (`input[type=submit][name=upload]`); damit ist das Bild gespeichert, „Speichern“ ist danach ausgegraut. Anzeige über `ws-prStamm-image-hydranten.do` (liefert das Bild des gerade geöffneten Objekts). Ohne Bild kommt ein immer gleiches Ersatzbild (PNG 320×240, 1585 Bytes, SHA-1 beginnt mit `1494f36b51a9`); daran erkennt das Programm „kein Bild“. Getestet am 19.12.2026 mit LB-MSD-Test-01 (Testbild 320×240).
- **Sonstige → Dokumente** (`ws-page-hydranten-Dokumente.do`): beliebig viele Einträge; „Neuer Eintrag“ mit `filename` (Bezeichnung, max. 100 Zeichen), `theFile`, Checkbox „Freigegeben für Sondereinsatzmittelsuche“. Vom Programm nicht genutzt.
- **Prüfung → Prüfdokument**: genau eine Datei je Prüfung (siehe oben).

## Abgleich Karten ↔ FeuerON (Protokolle 2026)

Von 39 Karten sind 8 Hydranten in FeuerON (OF Musterdorf) nicht vorhanden:
(Liste entfernt.)

## Löschwasserbrunnen (untersucht am 18.12.2026, nur gelesen)

Brunnen nutzen **dieselben Masken** wie Hydranten (`ws-page-hydranten-*.do`), auch dieselben Prüf-Intervalle (`2307` Allgemeine, `1993` Jährliche Überprüfung) und dieselben Mängel-Status.

Baum: Löschwasserbrunnen → „Groß (über 1600 Liter) für Saugbetrieb“ (`ID_6`). OF Musterdorf hat dort 2 Brunnen:
`1` (id 100001) und `Einsatzbrunnen` (id 100002), beide ohne Prüfungen, Mängel und Prüfwerte.
Der Linktext ist `Identifikation, Straße Hausnr, Ort`.

### Stammdaten (`ws-page-hydranten-Stamm.do`, „Ändern“ bzw. „Neue Wasserentnahmestelle“ → `?id=-1`)

| Feld | name | Hinweis |
|---|---|---|
| Art | `art` (jqxComboBox) | `13041` = Löschwasserbrunnen; Neu-Vorgabe ist `13044` Beregnungsbrunnen |
| Typ | `typ` (jqxComboBox) | hängt von Art ab. Brunnen: `13466` Groß/Saug, `13465` Mittel/Saug, `13464` Klein/Saug, `14540`/`14541`/`14542` Groß/Mittel/Klein mit Tiefenpumpe |
| Identifikation | `geraetenr` | max. 35; Button „Generieren“ (`generateIdentifikationButton`) |
| Inventarnummer | `inventarnr` | max. 30 |
| Leitungsart | `leitungsArt` | Druckwasser-, Einspeise-, Saugwasserleitung |
| Leitungsdurchmesser | `leitungsDurchmesser` | 25 … 1000 |
| Wasserlieferung | `wasserlieferung` | Text |
| Adresse | `strasse`, `hausnr`, `plz`, `ort`, `ortsteil` | |
| Koordinaten | `longitude`, `latitude` | Dezimalgrad mit Punkt |
| Genaue Lage | `bemerkung` | Textarea |
| Funktionstüchtig | hidden `funktion` | |

Pflichtfelder (rotes *): Art, Typ, Identifikation. „Funktionstüchtig“ ist bei „Neu“ vorbelegt (angehakt).
Die Maske „Neu“ übernimmt manchmal Adresse und Koordinaten des zuletzt geöffneten Eintrags. Beim Anlegen alle Felder überschreiben.
Eine Änderung der **Art** lädt das Formular neu (wie das Intervall); danach passt die Typ-Liste zur Art. Art per Klick in die Liste setzen.
Nach dem Neuladen stehen leere Koordinaten als `0.0` im Formular.
„Generieren“ lädt das Formular neu und setzt eine Identifikation aus Art-Kürzel und Zähler (Beispiel: `LB-110`), ohne zu speichern.

### Mängel (`ws-page-hydranten-Mangel.do`)

`mangelNr` max. 10, `mangel` max. 80, `meldendePerson` max. 100 (vorbelegt mit Kontoname). Liste zeigt Nummer, Status, Datum, Mangel.
Nummernschema unbekannt: In OF Musterdorf wurde noch kein Mangel an einem Brunnen gefunden.

### Prüfwerte (`ws-page-hydranten-Werte.do`)

Felder: `pruefung` (Auswahl einer **bestehenden** Prüfung), `bezeich`, `kurzel`, `einheit`, `wert`, `urteil`, `minwert`, `maxwert`, `param` (je max. 80).
Prüfwerte hängen also an einer gespeicherten Prüfung. Reihenfolge: zuerst die Prüfung speichern, dann z. B. „Eingangsdruck bei 5 bar“ und „bei 8 bar“ als Prüfwerte anlegen.
Bei „Neuer Eintrag“ ist die jüngste Prüfung vorgewählt (Text „Intervall Datum Uhrzeit“). `einheit` hat `maxlength=0`, lässt sich per Skript aber setzen und wird gespeichert.

### Test am 18.12.2026 (mit Freigabe)

Testbrunnen `LB-MSD-Test-01` angelegt (Löschwasserbrunnen, Groß/Saug, ohne Adresse, nicht funktionstüchtig, Bemerkung „Testeintrag … kann gelöscht werden“).
Daran eine Prüfung (18.12.2026 12:00, Allgemeine Überprüfung) und ein Prüfwert (PE5, −0,4 bar) gespeichert – alles erfolgreich.
Beobachtung: Bei der Prüfung blieb „Prüfer“ leer, wenn nichts eingetragen wird (keine Vorbelegung).

### Live-Test des Löschbrunnen-Reiters (18.12.2026, am Testbrunnen)

Erfolgreich: Laden (3 Brunnen), Testmodus, Stammdaten ändern, Prüfung, 2 Prüfwerte, 2 Mängel anlegen, Mangel auf „Erledigt“, Mangel bestätigen.
Erkenntnisse:
- Bei Prüfwerten ist die Prüfung mit dem **spätesten Datum** vorgewählt, nicht die zuletzt angelegte. Das Programm wählt die passende per Klick.
- Die Pfeil-Schaltfläche einer jqx-Auswahlliste liegt nicht im direkten Elternelement des Eingabefelds; gesucht wird das nächste umgebende Element, das den Pfeil enthält.
- Eine **bestandene Prüfung setzt „Funktionstüchtig“ automatisch auf Ja** und trägt „Letzte/Nächste Prüfung“ im Intervall ein (Historie: „Funktionstüchtig: Nein → Ja“).
- Wasserlieferung steht in der Historie unter „Weitere Daten Wasserentnahmestellen“.
- Die Historie (Reiter „Historie“) zeigt alle Änderungen mit Benutzer und Zeit.
