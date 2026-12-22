# HydraCheck – Hydranten- und Löschbrunnenprüfung

Programm für Windows und Linux für Feuerwehren, das die jährliche Prüfung von Hydranten und Löschbrunnen erleichtert:

- **Hydranten (Landkreis Celle):** füllt die Hydranten-Prüfkarten des Netzbetreibers CUN (PDF-Formulare) aus und trägt die Prüfungen in **FeuerON** ein.
- **Löschbrunnen (überall, wo FeuerON genutzt wird):** lädt die Brunnen aus FeuerON, nimmt Prüfung, Mängel und Stammdaten auf und schreibt sie zurück. Dieser Teil hängt nicht von den CUN-Karten ab und funktioniert für jede Organisation in FeuerON.

Das Programm ist auf keine Ortsfeuerwehr voreingestellt; Name, Kürzel und Vorgaben werden beim ersten Start in den Einstellungen eingetragen. Ein blaues **?** neben einem Feld zeigt beim Überfahren mit der Maus eine Erklärung.

> **Getestet mit FeuerON 2026.22.1** (Stand 19.12.2026). Ändert Dräger die Oberfläche von FeuerON, kann die Übertragung scheitern. Mit „Nur testen“ lässt sich das vorher gefahrlos prüfen. Nach der Anmeldung liest HydraCheck die FeuerON-Version aus und schreibt sie ins Protokoll; zeigt FeuerON eine andere als die getestete Version, fragt das Programm vor dem echten Speichern nach. Wurde FeuerON seit dem letzten Lauf aktualisiert, gibt es einen Hinweis. Programmversion und getestete FeuerON-Version stehen auch im Programm unter **Über…**. **Neue Version suchen…** im Menü vergleicht die Programmversion mit dem neuesten Release auf GitHub; nur auf Knopfdruck, ohne dass dabei Daten des Programms übertragen werden.

## Inhalt

- [Hydranten-Prüfkarten](#hydranten-prüfkarten)
- [Fehlende Hydranten](#fehlende-hydranten)
- [Übertragung nach FeuerON](#übertragung-nach-feueron)
- [Reiter „Löschbrunnen“](#reiter-löschbrunnen)
- [Einstellungen](#einstellungen)
- [Starten und bauen](#starten-und-bauen)
- [Datenschutz](#datenschutz)
- [Entstehung](#entstehung)
- [Lizenz](#lizenz)

## Hydranten-Prüfkarten

1. Ordner mit den leeren Prüfkarten wählen (z. B. `H:\Protokolle 2026`).
2. In der Liste die geprüften Hydranten anhaken (Spalte „Auswahl“ anklicken oder Leertaste). Die Suche filtert nach Straße, Nummer, ID …
3. Mängel des ausgewählten Hydranten ankreuzen, optional mit Bemerkung. Text eintragen kreuzt den Mangel automatisch an. Mängel, die auf der Karte nicht vorkommen, sind gesperrt.
4. Prüfdatum, „Bearbeitet durch“ und Gesamtdauer prüfen (Vorgaben aus den Einstellungen).
5. **Prüfkarten erstellen**.

Abschluss der Prüfung je Hydrant:

- **Durchgeführt:** Ja (Standard) oder Nein. Bei „Nein“ bleibt „Hydrant in Ordnung“ auf der Karte leer.
- **Hydrant in Ordnung:** „automatisch“ (Standard): ohne Mängel = Ja, mit Mängeln = Nein. Lässt sich von Hand auf Ja oder Nein setzen (z. B. kleiner Mangel, Hydrant trotzdem einsatzbereit).

Jede Eingabe an einem Hydranten nimmt ihn automatisch in die Auswahl. Das Prüfdatum wird in beide Datumsfelder eingetragen.

**Bilder:** Über „Hinzufügen…“ lassen sich Fotos zu einem Hydranten wählen. Beim Erstellen werden sie in den Zielordner kopiert und wie die Karte ohne Ort benannt, fortlaufend nummeriert, z. B. `Hauptstraße_Hydrant_Nr_050_Hydrantenkontrolle_Feuerwehr-37041926_1.jpg`. Die Originalfotos bleiben unverändert.

Die ausgefüllten Karten werden im Zielordner gespeichert, die Originale bleiben unverändert. Der Zielordner ist wählbar; leer bzw. „Standard“ = Unterordner `Ausgefüllt` im Kartenordner. Zusätzlich wird dort `Prüfergebnisse.csv` fortgeschrieben. Diese Datei ist die Grundlage für die Übertragung nach FeuerON.

### Fehlende Hydranten

Für Hydranten, die vor Ort gefunden werden, aber keine CUN-Prüfkarte haben: **Fehlende Hydranten…**

- **Neu… / Bearbeiten…**: Lage (Straße, Hausnummer, Ort, Lagebeschreibung, Koordinaten per Klick auf eine Karte – schon erfasste fehlende Hydranten sind dort als orange Quadrate zu sehen – oder aus einem Google-Maps-Link), Art (Unter-/Überflurhydrant), Nennweite, Angaben vom Hinweisschild, Mängel (dieselbe Liste wie auf den Karten), Bemerkung und Fotos.
- Jeder Eintrag bekommt eine laufende Nummer, die auch nach dem Löschen anderer Einträge nicht neu vergeben wird.
- **Excel schreiben…**: erstellt eine Excel-Liste für den Netzbetreiber CUN (z. B. auf dem USB-Stick) und kopiert die Fotos in denselben Ordner, benannt wie `Fehlender_Hydrant_01_Hauptstraße_12_1.jpg`. Die Liste enthält einen Google-Maps-Link je Hydrant.

Die Einträge werden in `%APPDATA%\HydraCheck\fehlende_hydranten.json` gespeichert.

## Übertragung nach FeuerON

Nach dem Erstellen der Karten: **Nach FeuerON übertragen…**

- Es öffnet sich ein Browserfenster: Microsoft Edge, sonst Google Chrome, sonst ein installiertes Chromium (Linux: `chromium`/`chromium-browser` im PATH). Dort selbst anmelden, oder das Programm meldet sich mit den unter „Einstellungen…“ gespeicherten Zugangsdaten an.
- **Browser unsichtbar im Hintergrund** (Häkchen unten im Übertragungsfenster, auch bei den Löschbrunnen): Mit gespeicherten Zugangsdaten läuft der Browser ohne Fenster, der Fortschritt steht im Protokoll. Ist es aus, sieht man FeuerON beim Arbeiten zu. Ohne gespeicherte Zugangsdaten ist der Browser immer sichtbar, weil man sich dann selbst anmeldet; schlägt die automatische Anmeldung im unsichtbaren Modus fehl, bricht das Programm mit einem Hinweis ab.
- Bei sichtbarem Browser während der Übertragung nicht im Browserfenster klicken oder scrollen – das Programm bedient FeuerON selbst.
- Einstellbar: Intervall (Standard: Jährliche Überprüfung), Prüfer (leer = Name des FeuerON-Kontos, max. 25 Zeichen), Uhrzeit (Pflichtfeld, Standard 12:00).
- „Nur testen“ (optional) füllt die Formulare aus und bricht ohne Speichern ab.
- „Prüfung bestanden“ entspricht „Hydrant in Ordnung“. Bei „nicht in Ordnung“ wird am Hydranten „Funktionstüchtig“ entfernt.
- Die Mängel stehen im Befund (max. 80 Zeichen), bei mehr Text vollständig in der Bemerkung. Die Karte wird als Prüfdokument hochgeladen.
- Ausgelassen: nicht durchgeführte Prüfungen, Hydranten ohne Nummer (`UH-…`) und Prüfungen, deren Datum schon eingetragen ist.
- Am Ende meldet ein Fenster „Fertig“, „Test erfolgreich“, „Fertig mit Fehlern“ oder „Abgebrochen“.

## Fälligkeit der Prüfungen

Beide Listen (Hydranten und Löschbrunnen) zeigen in der Spalte **Fällig am**, wann die nächste Prüfung ansteht: letzte Prüfung plus Prüfabstand aus den Einstellungen (1 oder 2 Jahre, für Hydranten und Löschbrunnen getrennt). Zeilenfarben: **lila** = mehr als 5 Jahre überfällig, **rot** = überfällig oder keine Prüfung bekannt, **orange** = innerhalb der Vorwarnzeit fällig (Standard 2 Monate). Ein Klick auf die Spaltenüberschrift sortiert die dringendsten nach oben; die Statuszeile zählt die fälligen.

Als letzte Prüfung gilt das jüngste bekannte Datum: von der CUN-Karte bzw. aus der Brunnenliste und aus den Prüfdaten von FeuerON. **Prüfdaten aus FeuerON…** (in beiden Reitern) ruft dazu den FeuerON-Bericht „Intervallüberwachung“ für alle Wasserentnahmestellen ab (etwa eine Minute, nur lesend) und merkt sich das Ergebnis in `pruefdaten_feueron.json` im Einstellungsordner. Hydranten werden über ihre Nummer (`UH-…`) aus der Kartenbemerkung zugeordnet.

## Reiter „Löschbrunnen“

Für Löschbrunnen gibt es keine CUN-Karten; alles läuft über FeuerON. Ablauf:

1. **Aus FeuerON laden…**: alle Löschbrunnen mit Stammdaten, letzter Prüfung und Mängeln. Lokale Prüfungen und neue Brunnen bleiben beim Neuladen erhalten.
2. Prüfen: Schild, Bügel, Verschluss (in Ordnung / beschädigt / fehlt), liefert Wasser (Ja / sehr schlecht / Nein), Eingangsdruck bei 5 und 8 bar. Bestehende Mängel (alle außer „Erledigt“) bestätigen oder als erledigt markieren, neue Mängel als Freitext.
   „Bestanden“ ist Ja, außer der Brunnen liefert kein oder nur sehr schlecht Wasser (änderbar).
3. **Neuer Brunnen… / Stammdaten bearbeiten…**: Kennung nach dem Schema aus den Einstellungen (Vorschlag, max. 35 Zeichen), Koordinaten per Klick auf eine Karte (**Karte…**, OpenStreetMap: ziehen verschiebt, Mausrad zoomt, Klick setzt den Punkt; optional Häkchen „Wasserentnahmestellen aus OpenStreetMap“ – Hydranten, Löschbrunnen, Saugstellen, Behälter und Löschteiche ab Zoomstufe 14, ein Klick auf ein Symbol übernimmt dessen Lage; angezeigt wird nur, was in OpenStreetMap eingetragen ist; schon erfasste eigene Löschbrunnen erscheinen als orange Quadrate mit Kennung beim Darüberfahren) oder aus einem Google-Maps-Link, Wasserlieferung in l/min, optional ein Bild (wird beim Übertragen als Stammdaten-„Bild“ hochgeladen und ersetzt ein vorhandenes). Ob in FeuerON schon ein Bild hinterlegt ist, wird beim Laden abgefragt und angezeigt; vor dem Überschreiben fragt das Programm nach.
   **Importieren…**: viele Brunnen auf einmal aus einer selbst ausgefüllten Excel- oder CSV-Datei übernehmen (Ersterfassung). „Vorlage speichern…“ legt eine Excel-Vorlage mit Auswahllisten und einem Blatt „Hinweise“ an; eigene Dateien gehen auch, wenn die Überschriften passen (z. B. „Straße“, „Breitengrad“). Jede Zeile wird wie bei „Neuer Brunnen“ geprüft und in einer Vorschau mit Fehlern und Hinweisen gezeigt; leere Kennung = Vorschlag nach dem Schema. Liegt ein Brunnen weniger als 25 m neben einem schon vorhandenen oder einer früheren Zeile der Datei, weist die Vorschau auf eine mögliche Doppelung hin.

   **Excel-Export…**: die ganze Brunnenliste als Excel-Datei (Bestands- und Prüfliste) mit Stammdaten, Link zur Karte, letzter Prüfung, Fälligkeit (farbig wie in der Liste), offenen Mängeln und ob der Brunnen schon in FeuerON ist. Die Stammdatenspalten haben die Überschriften der Importvorlage; die Datei lässt sich also bearbeiten und wieder importieren. Die Brunnen werden erst mit „Nach FeuerON übertragen…“ in FeuerON angelegt – vorher „Aus FeuerON laden…“, damit vorhandene Brunnen nicht doppelt angelegt werden.
4. **Nach FeuerON übertragen…**: Brunnen anlegen/ändern, Prüfung, Prüfwerte (PE5/PE8 in bar), neue Mängel (Nummer fortlaufend, Status „Neu gemeldet“), bestehende Mängel auf „Erledigt“ setzen bzw. Vermerk „bestätigt bei Prüfung am …“. „Nur testen“ ist optional (nicht voreingestellt); am Ende meldet ein Fenster „Fertig“, „Test erfolgreich“ oder „Fertig mit Fehlern“. Bei sichtbarem Browser während des Ladens und Übertragens nicht im Browserfenster klicken oder scrollen – das Programm bedient FeuerON selbst.

Die Daten werden laufend in `%APPDATA%\HydraCheck\loeschbrunnen.json` gespeichert (Arbeit ohne Internet möglich). **Liste leeren…** entfernt sie lokal, nicht in FeuerON.

Hinweis: FeuerON setzt „Funktionstüchtig“ selbst auf Ja, wenn eine bestandene Prüfung eingetragen wird.

## Einstellungen

**Einstellungen…** (Menü, beim ersten Start automatisch), gespeichert in `%APPDATA%\HydraCheck\einstellungen.json` (Linux: `~/.config/HydraCheck/einstellungen.json`):

- Name der eigenen Feuerwehr („Bearbeitet durch“) und Gesamtdauer je Karte.
- Kürzel und Schema für die Löschbrunnen-Kennung. Standard `LB-{Kürzel}-{Straße}-{Nr}`; Platzhalter `{Kürzel}`, `{Straße}`, `{Hausnr}`, `{Ort}`, `{Ortsteil}`, `{Nr}` – `{Nr}` ist Pflicht, zweistellig, fortlaufend je gleicher übriger Kennung.
- PLZ/Ort/Ortsteil als Vorgabe für neue Brunnen.
- Fälligkeit: Prüfabstand Hydranten und Löschbrunnen (je 1 oder 2 Jahre, Standard 1 Jahr), Vorwarnzeit in Monaten (Standard 2).
- Optional **FeuerON-Anmeldung**: Gemeinde/Stadt (wie auf der Anmeldeseite), Benutzername und Passwort. Benutzername und Passwort liegen verschlüsselt in der Windows-Anmeldeinformationsverwaltung (Eintrag `HydraCheck/FeuerON`, nur für das eigene Windows-Konto), unter Linux im Schlüsselbund des Systems (GNOME-Schlüsselbund oder KWallet, Dienst `HydraCheck/FeuerON`) – nicht in der Einstellungsdatei. Abwählen löscht den Eintrag. Ohne gespeicherte Daten, oder wenn die automatische Anmeldung nicht klappt, meldet man sich selbst im Browserfenster an.

## Starten und bauen

**Fertiges Programm:** unter **Releases** `HydraCheck.exe` (Windows) bzw. `HydraCheck-linux-x86_64.tar.gz` (Linux) herunterladen. Keine Installation nötig; die exe startet direkt.

Aus dem Quellcode (Python 3.12):

```powershell
pip install -r requirements.txt
python main.py
```

Tests der Programmlogik (ohne Fenster, Netz und FeuerON; laufen auch bei jedem Push in GitHub Actions unter Windows und Linux sowie vor jedem Build):

```powershell
pip install pytest
python -m pytest tests
```

Als einzelne .exe:

```powershell
pip install pyinstaller
python tools/versionsinfo.py
pyinstaller --onefile --windowed --collect-all playwright --version-file build/versionsinfo.txt --name HydraCheck main.py
```

`tools/versionsinfo.py` schreibt Produktname und Version (aus `hydracheck/__init__.py`) in die Dateieigenschaften der exe.

Die Datei liegt danach in `dist\HydraCheck.exe`.

### Release erstellen

Beide Dateien baut GitHub Actions (`.github/workflows/build.yml`). Für ein neues Release:

1. Version in `hydracheck/__init__.py` (`__version__`) erhöhen und committen.
2. Passendes Tag setzen und pushen, z. B. `git tag v0.9.0` und `git push origin v0.9.0`.

Der Build legt dann das Release an und hängt exe und Linux-Datei an. Passt das Tag nicht zu `__version__`, bricht er ab. Ohne Tag (von Hand unter **Actions → Build → Run workflow**) liegen die Dateien nur unter „Artifacts“ des jeweiligen Laufs.

### Linux

Getestet wird unter Windows; die Linux-Fassung ist für Ubuntu/Debian und ähnliche Systeme gebaut, aber noch nicht auf einem echten Linux-Desktop ausprobiert.

Benötigt wird ein Browser: Chromium, Google Chrome oder Microsoft Edge, z. B.

```bash
sudo apt install chromium
```

**Fertige Datei:** `HydraCheck-linux-x86_64.tar.gz` (unter „Releases“ bzw. aus dem Build unter „Actions“) entpacken und starten:

```bash
tar -xzf HydraCheck-linux-x86_64.tar.gz
./HydraCheck
```

**Aus dem Quellcode** (Python 3.12):

```bash
sudo apt install python3-tk python3-venv
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Selbst bauen geht wie unter Windows mit PyInstaller; die Datei liegt dann in `dist/HydraCheck`.

### Windows-Warnung beim ersten Start

Die exe ist nicht digital signiert. Windows zeigt deshalb beim ersten Start „Der Computer wurde durch Windows geschützt“ (Microsoft Defender SmartScreen). Starten über **Weitere Informationen → Trotzdem ausführen**. Die Warnung erscheint nur, weil kein Signaturzertifikat verwendet wird; die exe lässt sich jederzeit selbst aus dem Quellcode bauen (siehe oben).

### Noch nicht getestet

- Hydranten: Speichern in FeuerON noch nicht mit einem echten Hydranten getestet (der gleiche Code ist am Testbrunnen erfolgreich gelaufen).

## Datenschutz

HydraCheck überträgt nur auf ausdrückliche Anforderung: Anmeldung und Übertragung an FeuerON über den Browser sowie die Abfrage der neuesten Version bei GitHub über „Neue Version suchen…“. Beim Öffnen der Karte (**Karte…**) lädt das Programm Kartenkacheln von OpenStreetMap (tile.openstreetmap.org); dabei werden nur die angezeigten Kartenausschnitte abgefragt, keine Daten des Programms. Kacheln werden bis zu 7 Tage im Einstellungsordner zwischengespeichert (`kacheln`). Ist das Häkchen „Wasserentnahmestellen“ gesetzt, fragt das Programm diese für den sichtbaren Ausschnitt beim freien Overpass-Server ovp.dresel.systems ab (OpenStreetMap-Daten, ODbL) und speichert sie ebenfalls 7 Tage (`wasserstellen`).

## Entstehung

HydraCheck ist per „Vibecoding“ entstanden: Der Code wurde im Gespräch mit der KI Claude (Anthropic) geschrieben, die Anforderungen und Tests kamen aus der Praxis einer Ortsfeuerwehr. Fehler sind deshalb nicht ausgeschlossen – Rückmeldungen und Verbesserungen sind willkommen.

HydraCheck ist eine unabhängige Open-Source-Entwicklung und steht in keiner offiziellen Verbindung zur Dräger Safety AG & Co. KGaA (Hersteller von Drägerware.ZMS/FeuerON), zum Land Niedersachsen (FeuerON ist dort als Landeslösung eingeführt) oder zum Netzbetreiber CUN. Genannte Produkt- und Firmennamen gehören ihren jeweiligen Inhabern.

## Lizenz

HydraCheck steht unter der [European Union Public Licence 1.2 (EUPL-1.2)](LICENSE). Die EUPL gilt in allen Amtssprachen der EU gleichermaßen; der deutsche Wortlaut steht im [Amtsblatt der EU](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32017D0863). Die Software wird ohne Gewährleistung bereitgestellt (Art. 7 und 8 der EUPL).
