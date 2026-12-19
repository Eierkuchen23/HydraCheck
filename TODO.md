# TODO / Ideen

## Geplant

- [ ] **Versionsprüfung auf Knopfdruck**: Programm bekommt eine Versionsnummer; ein Knopf vergleicht sie mit dem neuesten GitHub-Release. Voraussetzung: Repo öffentlich (bei privatem Repo bräuchte jeder Nutzer einen Zugangsschlüssel).
- [ ] **Fertige exe als GitHub-Release** statt im Repo (73 MB; GitHub warnt ab 50 MB, Limit 100 MB je Datei). Passt zur Versionsprüfung.
- [ ] **Hinweis auf vorhandenes Stammdaten-Bild** bei Löschbrunnen: beim Laden nur abfragen, ob es ein Bild gibt (kein Herunterladen). Beim Wählen eines neuen Bildes Hinweis, dass das vorhandene überschrieben wird. Vorher klären, wie FeuerON „kein Bild“ darstellt.
- [ ] **Eigenes Benennungsschema für Brunnen**: Vorlage in den Einstellungen; voreingestellt ist das bisherige Schema `LB-<Kürzel>-<Straße>-NN`.
- [ ] **exe signieren über die SignPath Foundation** (kostenlos, gewünscht). Voraussetzungen: Repo öffentlich, Open-Source-Lizenz (EUPL-1.2), exe automatisch auf GitHub bauen (GitHub Actions), Zwei-Faktor-Anmeldung für alle Mitarbeitenden bei GitHub und SignPath (nicht für Nutzer), Antrag bei SignPath. SmartScreen-Warnung verschwindet erst mit der Zeit.
- [ ] **Präzisere Beschreibungen in den Einstellungen** (später).
- [ ] **README aufhübschen**: Hinweis, dass das Programm per „Vibecoding“ mit Claude entstanden ist; Löschbrunnen-Teil ist nicht auf den Landkreis Celle beschränkt.

## Vor dem Öffentlichmachen des Repos

- [ ] **Lizenz EUPL-1.2** (entschieden 19.12.2026): Lizenztext als `LICENSE` ins Repo, Hinweis im README. OSI-anerkannt, Voraussetzung für SignPath.

- [ ] Repo-Inhalt und Git-Historie auf personenbezogene Daten und interne Angaben prüfen (z. B. Namen, Hydrantenlisten in `docs/feueron.md`).

## Offen / ungetestet

- [ ] Chromium unter Linux (Programm aus dem Quellcode).
- [ ] Speichern einer Hydranten-Prüfung mit einem echten Hydranten.
