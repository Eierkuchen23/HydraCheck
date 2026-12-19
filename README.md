# HydraCheck Celle – Hydrantenprüfung

Desktop-Programm zum Ausfüllen der Hydranten-Prüfkarten des Netzbetreibers CUN (PDF-Formulare), für Feuerwehren im Landkreis Celle.

## Ablauf

1. Ordner mit den leeren Prüfkarten wählen (z. B. `H:\Protokolle 2026`).
2. In der Liste die geprüften Hydranten anhaken (Spalte „Auswahl“ anklicken oder Leertaste). Suche filtert nach Straße, Nummer, ID …
3. Mängel des ausgewählten Hydranten ankreuzen, optional mit Bemerkung. Text eintragen kreuzt den Mangel automatisch an. Mängel, die auf der Karte nicht vorkommen, sind gesperrt.
4. Prüfdatum, „Bearbeitet durch“ und Gesamtdauer prüfen (Vorgaben aus den Einstellungen).
5. **Prüfkarten erstellen**.

Abschluss der Prüfung je Hydrant:

- **Durchgeführt:** Ja (Standard) oder Nein. Bei „Nein“ bleibt „Hydrant in Ordnung“ auf der Karte leer.
- **Hydrant in Ordnung:** „automatisch“ (Standard): ohne Mängel = Ja, mit Mängeln = Nein. Lässt sich von Hand auf Ja oder Nein setzen (z. B. kleiner Mangel, Hydrant trotzdem einsatzbereit).

Jede Eingabe an einem Hydranten nimmt ihn automatisch in die Auswahl.

**Bilder:** Über „Hinzufügen…“ lassen sich Fotos zu einem Hydranten wählen. Beim Erstellen werden sie in den Zielordner kopiert und wie die Karte ohne Ort benannt, fortlaufend nummeriert, z. B. `Hauptstraße_Hydrant_Nr_050_Hydrantenkontrolle_Feuerwehr-37041926_1.jpg`. Die Originalfotos bleiben unverändert.

Das Prüfdatum wird in beide Datumsfelder eingetragen.

Die ausgefüllten Karten werden im Zielordner gespeichert, die Originale bleiben unverändert. Der Zielordner ist wählbar; leer bzw. „Standard“ = Unterordner `Ausgefüllt` im Kartenordner. Zusätzlich wird dort `Prüfergebnisse.csv` fortgeschrieben. Diese Datei ist die Grundlage für die spätere Übertragung nach FeuerON.

Einstellungen werden in `%APPDATA%\HydraCheck\einstellungen.json` gespeichert.

**Einstellungen…** (Menü, beim ersten Start automatisch): Name der eigenen Feuerwehr („Bearbeitet durch“), Gesamtdauer je Karte, Kürzel und Schema für die Löschbrunnen-Kennung (Standard `LB-{Kürzel}-{Straße}-{Nr}`; Platzhalter `{Kürzel}`, `{Straße}`, `{Hausnr}`, `{Ort}`, `{Ortsteil}`, `{Nr}` – `{Nr}` ist Pflicht, zweistellig, fortlaufend je gleicher übriger Kennung) sowie PLZ/Ort/Ortsteil als Vorgabe für neue Brunnen. Das Programm ist auf keine Ortswehr voreingestellt.

Optional **FeuerON-Anmeldung**: Gemeinde/Stadt (wie auf der Anmeldeseite), Benutzername und Passwort. Benutzername und Passwort liegen verschlüsselt in der Windows-Anmeldeinformationsverwaltung (Eintrag `HydraCheck/FeuerON`, nur für das eigene Windows-Konto), nicht in der Einstellungsdatei. Abwählen löscht den Eintrag. Ohne gespeicherte Daten, oder wenn die automatische Anmeldung nicht klappt, meldet man sich wie bisher selbst im Edge-Fenster an.

## Übertragung nach FeuerON

Nach dem Erstellen der Karten: **Nach FeuerON übertragen…**

- Es öffnet sich ein Browserfenster: Microsoft Edge, sonst Google Chrome, sonst ein installiertes Chromium (Linux: `chromium`/`chromium-browser` im PATH). Dort selbst anmelden, oder das Programm meldet sich mit den unter „Einstellungen…“ gespeicherten Zugangsdaten an.
- Einstellbar: Intervall (Standard: Jährliche Überprüfung), Prüfer (leer = Name des FeuerON-Kontos, max. 25 Zeichen), Uhrzeit (Pflichtfeld, Standard 12:00).
- „Nur testen“ (optional) füllt die Formulare aus und bricht ohne Speichern ab.
- „Prüfung bestanden“ entspricht „Hydrant in Ordnung“. Bei „nicht in Ordnung“ wird am Hydranten „Funktionstüchtig“ entfernt.
- Die Mängel stehen im Befund (max. 80 Zeichen), bei mehr Text vollständig in der Bemerkung. Die Karte wird als Prüfdokument hochgeladen.
- Ausgelassen: nicht durchgeführte Prüfungen, Hydranten ohne Nummer (`UH-…`) und Prüfungen, deren Datum schon eingetragen ist.

## Reiter „Löschbrunnen“

Für Löschbrunnen gibt es keine CUN-Karten. Ablauf:

1. **Aus FeuerON laden…**: alle Löschbrunnen mit Stammdaten, letzter Prüfung und Mängeln. Lokale Prüfungen und neue Brunnen bleiben beim Neuladen erhalten.
2. Prüfen: Schild, Bügel, Verschluss (in Ordnung / beschädigt / fehlt), liefert Wasser (Ja / sehr schlecht / Nein), Eingangsdruck bei 5 und 8 bar. Bestehende Mängel (alle außer „Erledigt“) bestätigen oder als erledigt markieren, neue Mängel als Freitext.
   „Bestanden“ ist Ja, außer der Brunnen liefert kein oder nur sehr schlecht Wasser (änderbar).
3. **Neuer Brunnen… / Stammdaten bearbeiten…**: Kennung nach dem Schema aus den Einstellungen (Vorschlag, max. 35 Zeichen), Koordinaten aus Google-Maps-Link, Wasserlieferung in l/min, optional ein Bild (wird beim Übertragen als Stammdaten-„Bild“ hochgeladen und ersetzt ein vorhandenes). Ob in FeuerON schon ein Bild hinterlegt ist, wird beim Laden abgefragt und angezeigt; vor dem Überschreiben fragt das Programm nach.
4. **Nach FeuerON übertragen…**: Brunnen anlegen/ändern, Prüfung, Prüfwerte (PE5/PE8 in bar), neue Mängel (Nummer fortlaufend, Status „Neu gemeldet“), bestehende Mängel auf „Erledigt“ setzen bzw. Vermerk „bestätigt bei Prüfung am …“. „Nur testen“ ist optional (nicht voreingestellt); am Ende meldet ein Fenster „Fertig“ bzw. „Test erfolgreich“.

Die Daten werden laufend in `%APPDATA%\HydraCheck\loeschbrunnen.json` gespeichert (Arbeit ohne Internet möglich). **Liste leeren…** entfernt sie lokal, nicht in FeuerON.

Hinweis: FeuerON setzt „Funktionstüchtig“ selbst auf Ja, wenn eine bestandene Prüfung eingetragen wird.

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

### Windows-Warnung beim ersten Start

Die exe ist nicht digital signiert. Windows zeigt deshalb beim ersten Start „Der Computer wurde durch Windows geschützt“ (Microsoft Defender SmartScreen). Starten über **Weitere Informationen → Trotzdem ausführen**. Die Warnung erscheint nur, weil kein gekauftes Signaturzertifikat verwendet wird; die exe lässt sich jederzeit selbst aus dem Quellcode bauen (siehe oben).

## Offen

- Hydranten: Speichern in FeuerON noch nicht mit einem echten Hydranten getestet (der gleiche Code ist am Testbrunnen erfolgreich gelaufen).

## Lizenz

HydraCheck steht unter der [European Union Public Licence 1.2 (EUPL-1.2)](LICENSE). Die EUPL gilt in allen Amtssprachen der EU gleichermaßen; der deutsche Wortlaut steht im [Amtsblatt der EU](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32017D0863).
