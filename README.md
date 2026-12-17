# HydraCheck Celle – Hydrantenprüfung

Desktop-Programm zum Ausfüllen der Hydranten-Prüfkarten des Netzbetreibers CUN (PDF-Formulare), für Feuerwehren im Landkreis Celle.

## Ablauf

1. Ordner mit den leeren Prüfkarten wählen (z. B. `H:\Protokolle 2026`).
2. In der Liste die geprüften Hydranten anhaken (Spalte „Auswahl“ anklicken oder Leertaste). Suche filtert nach Straße, Nummer, ID …
3. Mängel des ausgewählten Hydranten ankreuzen, optional mit Bemerkung. Text eintragen kreuzt den Mangel automatisch an. Mängel, die auf der Karte nicht vorkommen, sind gesperrt.
4. Prüfdatum, „Bearbeitet durch“ (Standard: FFW Musterdorf) und Gesamtdauer (Standard: 0,7 h) prüfen.
5. **Prüfkarten erstellen**.

Abschluss der Prüfung je Hydrant:

- **Durchgeführt:** Ja (Standard) oder Nein. Bei „Nein“ bleibt „Hydrant in Ordnung“ auf der Karte leer.
- **Hydrant in Ordnung:** „automatisch“ (Standard): ohne Mängel = Ja, mit Mängeln = Nein. Lässt sich von Hand auf Ja oder Nein setzen (z. B. kleiner Mangel, Hydrant trotzdem einsatzbereit).

Jede Eingabe an einem Hydranten nimmt ihn automatisch in die Auswahl.

**Bilder:** Über „Hinzufügen…“ lassen sich Fotos zu einem Hydranten wählen. Beim Erstellen werden sie in den Zielordner kopiert und wie die Karte ohne Ort benannt, fortlaufend nummeriert, z. B. `Hauptstraße_Hydrant_Nr_050_Hydrantenkontrolle_Feuerwehr-37041926_1.jpg`. Die Originalfotos bleiben unverändert.

Das Prüfdatum wird in beide Datumsfelder eingetragen.

Die ausgefüllten Karten werden im Zielordner gespeichert, die Originale bleiben unverändert. Der Zielordner ist wählbar; leer bzw. „Standard“ = Unterordner `Ausgefüllt` im Kartenordner. Zusätzlich wird dort `Prüfergebnisse.csv` fortgeschrieben. Diese Datei ist die Grundlage für die spätere Übertragung nach FeuerON.

Einstellungen (Ordner, Zielordner, Bearbeiter, Dauer) werden in `%APPDATA%\HydraCheck\einstellungen.json` gespeichert.

## Übertragung nach FeuerON

Nach dem Erstellen der Karten: **Nach FeuerON übertragen…**

- Es öffnet sich ein Edge-Fenster. Dort selbst anmelden, das Programm speichert keine Zugangsdaten.
- Einstellbar: Intervall (Standard: Jährliche Überprüfung), Prüfer (leer = Name des FeuerON-Kontos, max. 25 Zeichen), Uhrzeit (Pflichtfeld, Standard 12:00).
- „Nur testen“ (voreingestellt) füllt die Formulare aus und bricht ohne Speichern ab.
- „Prüfung bestanden“ entspricht „Hydrant in Ordnung“. Bei „nicht in Ordnung“ wird am Hydranten „Funktionstüchtig“ entfernt.
- Die Mängel stehen im Befund (max. 80 Zeichen), bei mehr Text vollständig in der Bemerkung. Die Karte wird als Prüfdokument hochgeladen.
- Ausgelassen: nicht durchgeführte Prüfungen, Hydranten ohne Nummer (`UH-…`) und Prüfungen, deren Datum schon eingetragen ist.

## Starten

```powershell
pip install -r requirements.txt
python main.py
```

## Als .exe bauen

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --collect-all playwright --name HydraCheck main.py
```

Die Datei liegt danach in `dist\HydraCheck.exe`.

## Offen

- Übertragung nach FeuerON: Speichern noch nicht getestet.
