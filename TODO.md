# TODO / Ideen

## Geplant

Rückmeldung eines Nutzers (22.12.2026):

- [ ] **Fehler: Hilfe-Fragezeichen zeigen leere Felder** beim Nutzer (unter Windows bei uns gefüllt). Offen: Betriebssystem, Programmversion, leerer Kasten oder gar nichts?
- [x] **Import für Löschbrunnen aus eigener Excel-/CSV-Datei** (22.12.2026): Knopf „Importieren…“, Vorlage mit Auswahllisten, Prüfung und Vorschau je Zeile.
- [ ] **Import aus wasserkarte.info** (KML-Export, nur PLUS-Paket): wartet auf eine echte Beispieldatei.

Weitere Ideen (22.12.2026):

- [x] **Fälligkeit der Prüfungen anzeigen** (22.12.2026): Spalte „Fällig am“ und Farben (lila > 5 Jahre überfällig, rot überfällig/nie geprüft, orange Vorwarnzeit) bei Hydranten und Löschbrunnen; Prüfabstand je 1 oder 2 Jahre einstellbar; letzte Prüfungen aller Wasserentnahmestellen per FeuerON-Bericht „Intervallüberwachung“. Echter Abruf über das Fenster getestet (17 s, 81 Stellen, 8 mit Prüfdatum).
- [x] **Eigene Brunnen auf der Karte** (22.12.2026): schon erfasste Löschbrunnen (bzw. bei „Fehlende Hydranten“ die schon erfassten) als orange Quadrate mit Kennung als Tooltip; der gerade bearbeitete Eintrag wird nicht doppelt gezeigt.
- [x] **Doppelte beim Import auch an der Lage erkennen** (22.12.2026): Hinweis in der Vorschau, wenn ein Brunnen weniger als 25 m neben einem vorhandenen oder einer früheren Zeile liegt (wird trotzdem übernommen).
- [x] **Brunnenliste als Excel exportieren** (22.12.2026): „Excel-Export…“ im Reiter Löschbrunnen; Stammdaten mit Importüberschriften (wieder einlesbar), Karte, letzte Prüfung, Fälligkeit farbig, offene Mängel, In FeuerON.
- [x] **Automatische Tests im Repo** (22.12.2026): 40 pytest-Tests in `tests/` (Fälligkeit, Kennungsschema, Import/Export, Bericht „Intervallüberwachung“, Karte, fehlende Hydranten, Versionsabgleich); Workflow `tests.yml` bei Push/Pull Request (Windows und Linux), außerdem vor jedem Build. Lauf auf GitHub erst nach dem nächsten Push prüfbar.
- [x] **Release-exe selbst prüfen** (22.12.2026, v0.11.0): Karte lädt (HTTPS geht in der exe), Overpass-Punkte, Hinweis, Einrasten, Übernahme der Koordinaten; „Aus FeuerON laden…“ mit unsichtbarem Browser lief durch.
- [x] **Fenster mittig über dem Hauptfenster öffnen** (22.12.2026): alle Dialoge mittig über ihrem Elternfenster, ganz im Arbeitsbereich des Bildschirms (nicht unter einer oben liegenden Taskleiste).
- [x] **Koordinaten per Karte wählen** (22.12.2026): Knopf „Karte…“ bei Löschbrunnen und fehlenden Hydranten; OpenStreetMap-Kacheln, nur tkinter (keine Zusatzpakete), OSM-Nutzungsregeln (eigene Kennung, Quellenhinweis, Zwischenspeicher 7 Tage); startet beim vorhandenen Punkt, sonst in der Mitte der erfassten Punkte, sonst bei der letzten Ansicht. Optional Wasserentnahmestellen aus OpenStreetMap (Overpass, ovp.dresel.systems), Klick auf ein Symbol übernimmt dessen Lage.
- [x] **Browser unsichtbar im Hintergrund** (22.12.2026): Häkchen in beiden FeuerON-Fenstern, nur mit gespeicherten Zugangsdaten, voreingestellt an, wird gemerkt; Fortschritt im Protokoll; fehlgeschlagene automatische Anmeldung bricht sofort ab.
- [ ] **Übersichtlichere Reiter**: weniger auf einmal zeigen (aufklappbare Bereiche/Detailfenster für seltene Felder); vorher festlegen, welche Felder wichtig sind.

- [x] **Versionsprüfung auf Knopfdruck** (19.12.2026): Menü „Neue Version suchen…“ vergleicht mit dem neuesten GitHub-Release und bietet die Download-Seite an.
- [x] **Fertige exe als GitHub-Release** (19.12.2026): GitHub Actions baut exe und Linux-Datei; ein Versions-Tag `v…` legt das Release an.
- [x] **Hinweis auf vorhandenes Stammdaten-Bild** bei Löschbrunnen (19.12.2026).
- [x] **Eigenes Benennungsschema für Brunnen** (19.12.2026): Vorlage in den Einstellungen, Standard `LB-{Kürzel}-{Straße}-{Nr}`.
- [ ] **Präzisere Beschreibungen in den Einstellungen** (später).
- [x] **Hilfe-Fragezeichen** (19.12.2026): „?“ neben Feldern im Hauptfenster, in den Einstellungen, den Übertragungsfenstern und „Neuer Brunnen“; Erklärung beim Überfahren mit der Maus oder Klick.
- [x] **Hinweis auf getestete FeuerON-Version** (19.12.2026): Menü „Über…“, Fenstertitel mit Programmversion (0.9.0), Hinweis im Protokoll der Übertragungsfenster, README. Werte in `hydracheck/__init__.py`; nach jedem erfolgreichen Test mit neuer FeuerON-Version dort aktualisieren.
- [x] **FeuerON-Update automatisch erkennen** (20.12.2026, Version 0.10.0): Version aus `#appversion` nach der Anmeldung, Rückfrage vor echtem Speichern bei abweichender Version, Hinweis nach einem Update (Idee aus FunkOn).
- [x] **Fehlende Hydranten erfassen** (19.12.2026): Knopf „Fehlende Hydranten…“ im Hydranten-Reiter; Lage, Art, Nennweite, Hinweisschild, Mängel, Fotos; Excel-Liste für CUN mit kopierten Fotos.
- [x] **README aufhübschen** (19.12.2026): Hinweis, dass das Programm per „Vibecoding“ mit Claude entstanden ist; Löschbrunnen-Teil ist nicht auf den Landkreis Celle beschränkt.

## Vor dem Öffentlichmachen des Repos

- [x] **Lizenz EUPL-1.2** (19.12.2026): Lizenztext als `LICENSE` im Repo, Hinweis im README. OSI-anerkannt.

- [x] Repo-Inhalt und Git-Historie auf personenbezogene Daten und interne Angaben geprüft und bereinigt (19.12.2026): Ortsangaben neutralisiert, Commit-E-Mail auf GitHub-noreply umgeschrieben.

## Offen / ungetestet

- [x] Linux: Einstellungen in `~/.config`, Zugangsdaten im Schlüsselbund, Bildfilter, fertige Datei per GitHub Actions.
- [ ] Linux auf einem echten Desktop testen (Fenster, Schlüsselbund, Browser).
- [ ] Speichern einer Hydranten-Prüfung mit einem echten Hydranten.
