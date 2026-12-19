# TODO / Ideen

## Geplant

- [ ] **Versionsprüfung auf Knopfdruck**: Programm bekommt eine Versionsnummer; ein Knopf vergleicht sie mit dem neuesten GitHub-Release. Voraussetzung: Repo öffentlich (bei privatem Repo bräuchte jeder Nutzer einen Zugangsschlüssel).
- [ ] **Fertige exe als GitHub-Release** statt im Repo (73 MB; GitHub warnt ab 50 MB, Limit 100 MB je Datei). Passt zur Versionsprüfung.
- [x] **Hinweis auf vorhandenes Stammdaten-Bild** bei Löschbrunnen (19.12.2026).
- [x] **Eigenes Benennungsschema für Brunnen** (19.12.2026): Vorlage in den Einstellungen, Standard `LB-{Kürzel}-{Straße}-{Nr}`.
- [ ] **exe signieren über die SignPath Foundation** (kostenlos, gewünscht). Voraussetzungen: Repo öffentlich, Open-Source-Lizenz (EUPL-1.2), exe automatisch auf GitHub bauen (GitHub Actions), Zwei-Faktor-Anmeldung für alle Mitarbeitenden bei GitHub und SignPath (nicht für Nutzer), Antrag bei SignPath. SmartScreen-Warnung verschwindet erst mit der Zeit.
- [ ] **Präzisere Beschreibungen in den Einstellungen** (später).
- [ ] **Hilfe-Fragezeichen**: kleines „?“ neben Feldern, das beim Überfahren mit der Maus eine längere Erklärung zeigt (Tooltip).
- [ ] **Hinweis auf getestete FeuerON-Version** (z. B. im README und im Programm, etwa unter „Über“/Einstellungen): zuletzt geprüft mit FeuerON 2026.22.1 (19.12.2026).
- [ ] **Fehlende Hydranten erfassen**: Hydranten, für die es keine CUN-Prüfkarte gibt, im Programm aufnehmen (z. B. Lage, Durchmesser, Mängel) und die Daten auf den USB-Stick schreiben.
- [ ] **README aufhübschen**: Hinweis, dass das Programm per „Vibecoding“ mit Claude entstanden ist; Löschbrunnen-Teil ist nicht auf den Landkreis Celle beschränkt.

## Vor dem Öffentlichmachen des Repos

- [ ] **Lizenz EUPL-1.2** (entschieden 19.12.2026): Lizenztext als `LICENSE` ins Repo, Hinweis im README. OSI-anerkannt, Voraussetzung für SignPath.

- [x] Repo-Inhalt und Git-Historie auf personenbezogene Daten und interne Angaben geprüft und bereinigt (19.12.2026): Ortsangaben neutralisiert, Commit-E-Mail auf GitHub-noreply umgeschrieben.

## Offen / ungetestet

- [ ] Chromium unter Linux (Programm aus dem Quellcode).
- [ ] Speichern einer Hydranten-Prüfung mit einem echten Hydranten.
