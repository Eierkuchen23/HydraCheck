# TODO / Ideen

## Geplant

- [x] **Versionsprüfung auf Knopfdruck** (19.12.2026): Menü „Neue Version suchen…“ vergleicht mit dem neuesten GitHub-Release und bietet die Download-Seite an.
- [x] **Fertige exe als GitHub-Release** (19.12.2026): GitHub Actions baut exe und Linux-Datei; ein Versions-Tag `v…` legt das Release an.
- [x] **Hinweis auf vorhandenes Stammdaten-Bild** bei Löschbrunnen (19.12.2026).
- [x] **Eigenes Benennungsschema für Brunnen** (19.12.2026): Vorlage in den Einstellungen, Standard `LB-{Kürzel}-{Straße}-{Nr}`.
- [ ] **exe signieren über die SignPath Foundation** (kostenlos, gewünscht). Voraussetzungen: Repo öffentlich, Open-Source-Lizenz (EUPL-1.2), exe automatisch auf GitHub bauen (GitHub Actions), Zwei-Faktor-Anmeldung für alle Mitarbeitenden bei GitHub und SignPath (nicht für Nutzer), Antrag bei SignPath. SmartScreen-Warnung verschwindet erst mit der Zeit. Vorbereitet (19.12.2026): Versionsangaben in der exe, Abschnitt „Code signing policy“ im README, Hinweis in den Release-Notizen. Antrag gestellt am 19.12.2026 (signpath.org/apply). Offen: Antwort von SignPath; nach Zusage Signierschritt in den Build und Pflichtsatz „Free code signing provided by SignPath.io, certificate by SignPath Foundation“ ins README.
- [ ] **Präzisere Beschreibungen in den Einstellungen** (später).
- [x] **Hilfe-Fragezeichen** (19.12.2026): „?“ neben Feldern im Hauptfenster, in den Einstellungen, den Übertragungsfenstern und „Neuer Brunnen“; Erklärung beim Überfahren mit der Maus oder Klick.
- [x] **Hinweis auf getestete FeuerON-Version** (19.12.2026): Menü „Über…“, Fenstertitel mit Programmversion (0.9.0), Hinweis im Protokoll der Übertragungsfenster, README. Werte in `hydracheck/__init__.py`; nach jedem erfolgreichen Test mit neuer FeuerON-Version dort aktualisieren.
- [x] **FeuerON-Update automatisch erkennen** (20.12.2026, Version 0.10.0): Version aus `#appversion` nach der Anmeldung, Rückfrage vor echtem Speichern bei abweichender Version, Hinweis nach einem Update (Idee aus FunkOn).
- [x] **Fehlende Hydranten erfassen** (19.12.2026): Knopf „Fehlende Hydranten…“ im Hydranten-Reiter; Lage, Art, Nennweite, Hinweisschild, Mängel, Fotos; Excel-Liste für CUN mit kopierten Fotos.
- [x] **README aufhübschen** (19.12.2026): Hinweis, dass das Programm per „Vibecoding“ mit Claude entstanden ist; Löschbrunnen-Teil ist nicht auf den Landkreis Celle beschränkt.

## Vor dem Öffentlichmachen des Repos

- [x] **Lizenz EUPL-1.2** (19.12.2026): Lizenztext als `LICENSE` im Repo, Hinweis im README. OSI-anerkannt, Voraussetzung für SignPath.

- [x] Repo-Inhalt und Git-Historie auf personenbezogene Daten und interne Angaben geprüft und bereinigt (19.12.2026): Ortsangaben neutralisiert, Commit-E-Mail auf GitHub-noreply umgeschrieben.

## Offen / ungetestet

- [x] Linux: Einstellungen in `~/.config`, Zugangsdaten im Schlüsselbund, Bildfilter, fertige Datei per GitHub Actions.
- [ ] Linux auf einem echten Desktop testen (Fenster, Schlüsselbund, Browser).
- [ ] Speichern einer Hydranten-Prüfung mit einem echten Hydranten.
