# ks-bau

## Zweck

`ks-bau` ist ein Baukasten für die Arbeit mit KI-Assistenten an Softwareprojekten.
Er hält Ziele, Zuständigkeiten, Prüfungen und bewusste Haltepunkte zusammen:
Änderungen sollen nachvollziehbar entstehen, geprüft werden und kontrolliert
in ein Projekt gelangen. Er ist keine fertige Anwendung und kein KI-Modell.

## Was drin ist

- `scripts/`, `tools/`: Werkzeuge für Bauabläufe, Prüfungen und Anbindungen.
- `tests/`: Tests der Werkzeuge.
- `agents/`: Rollen-Übersicht; `.opencode/` enthält die kanonischen Rollen.
- `regeln/` und [AGENTS.md](AGENTS.md): Regelwissen und verbindlicher Ablaufkern.
- `.claude/`, `.codex/`, `.pi/`, `.agents/`: Adapter für KI-Werkzeuge.
- `config/`: Konfigurationen, darunter die Export-Sortierung.
- `docs/tech/`, `docs/decisions/`, ausgewählte Dateien in `docs/referenz/`:
  technische Dokumentation, Architekturentscheidungen und dauerhafte Verträge.
- `.github/`: CI-Prüfungen und Vorlagen.

Der [Produkt-Doku-Index](docs/tech/INDEX.md) führt zu den Einstiegen und Referenzen.

## Voraussetzungen

Erprobt sind Windows mit Git Bash, Python 3.12 und Git. Für den Probe-Export
wird zusätzlich `gitleaks` benötigt (erprobter Scanner-Stand: 8.30.1).
Weitere Werkzeuge, Modellzugänge und Dienste hängen vom jeweiligen Ablauf ab;
sie werden durch eine Python-Paketinstallation nicht eingerichtet.

## Installation: heutiger Arbeitsstand

`ks-bau` ist **noch nicht eigenständig installierbar**. Eine installierte Kopie
und ihre Rechner-/Projekt-Anbindung sind erst für spätere Ausbauschritte vorgesehen. Heute lässt sich
der Quellstand klonen und eine Python-Umgebung vorbereiten. Das ist keine
Zusage, dass alle Abläufe anschließend ohne weitere Einrichtung laufen.

In Git Bash (Repository-Adresse durch die tatsächlich bereitgestellte ersetzen):

```sh
git clone <Repository-Adresse> ks-bau
cd ks-bau
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements-adapter.txt
```

Die Paketlisten haben unterschiedliche Zwecke:

- [requirements-adapter.txt](requirements-adapter.txt): JSONC-/CODEOWNERS- und
  Markdown-Parser für Adapter und Dokumentwerkzeuge sowie pyflakes für die
  Namens-Prüfung, psutil für Ticket-Befehle und PyYAML für die Regel-Liste.
- [requirements-stack.txt](requirements-stack.txt): direkte Pakete für
  Regelprüfung, Modell-/Telemetrie-Anbindungen und Feed-Verarbeitung;
  [requirements-stack.lock.txt](requirements-stack.lock.txt) hält einen
  eingefrorenen Stack-Stand fest. Bei Bedarf:
  `python -m pip install -r requirements-stack.txt`.
- [requirements-worker.txt](requirements-worker.txt): zusätzliche Pakete für
  Betriebsroutinen, etwa Codeanalyse und Zeitplanung; nur bei deren Nutzung:
  `python -m pip install -r requirements-worker.txt`.
- [requirements-ci-hosted.txt](requirements-ci-hosted.txt): umfangreicher
  eingefrorener Windows-CI-Stand einschließlich Testwerkzeugen, **keine minimale
  Produktinstallation**.

Die Listen sind keine einheitliche Komplettinstallation.
[package.json](package.json) beschreibt zusätzlich eine JavaScript-Abhängigkeit
für die OpenCode-Telemetrie; diese gehört nicht zu den Python-Paketlisten.

## Nutzung: erste Prüfungen

Alle Befehle laufen aus der Repository-Wurzel. Eine erste Prüfung, die in
`ks-bau` selbst läuft, ist der Konsistenz-Check (benötigt neben der
Python-Standardbibliothek pyflakes aus `requirements-adapter.txt`):

```sh
python integrity_check.py --check
```

Sortierung und Probe-Export laufen auch in `ks-bau` selbst. Seine Sortier-Liste
führt nur Einzelzeilen zu Dateien, die hier getrackt sind; `pruefen` ist ohne
Befund und endet wie `liste` mit Exit 0. Jede Einzelzeile ohne Datei ist ein
echter Sortier-Befund. Dateien, die noch nicht hier liegen, führt die Liste
der Quellkopie; deren Einträge bleiben dort erhalten. In einer Probe-Export-Kopie
meldet `pruefen` die Zeilen der dort weggelassenen Papier-Dateien als Befunde.

Die Sortierung benötigt nur
Python-Standardbibliothek und Git; sie ordnet Dateien dem Produkt oder dem
nicht exportierten Bestand zu, prüft aber keine Geheimnisse. Eine Datei ist
Produkt, außer es gibt einen benannten Grund dagegen:
[Öffentlich ist der Normalfall](regeln/bei-konzept-und-planungsarbeit/regel_oeffentlich_ist_der_normalfall_2026-12-29_ticket-5942.md).

```sh
python scripts/ks_bau_sortierung.py pruefen
python scripts/ks_bau_sortierung.py liste --seite produkt
```

Für einen Probe-Export in einen **neuen oder leeren Ordner außerhalb der
Quellkopie**, beispielsweise einen benachbarten Ordner:

```sh
python scripts/ks_bau_export.py export --ziel ../ks-bau-probe
```

Der Export liest standardmäßig die Revision `HEAD`, nicht uncommittete
Änderungen. Er erzeugt eine Kopie ohne Quellhistorie mit einem neuen lokalen
Git-Commit und prüft sie mit gitleaks sowie einer Benutzerpfad-Suche; er
veröffentlicht nichts. Exit 0 bedeutet einen sauberen Probe-Lauf, nicht die
Freigabe einer vollständigen Installation. Details und Exit-Codes:
[Sortierung](docs/tech/scripts/11y_ks_bau_sortierung.md) und
[Probe-Export](docs/tech/scripts/11z_ks_bau_export.md).

## Grenzen

- Halte, Regeln und Abläufe sind deutschsprachig.
- Andere Betriebssysteme sind nicht als vollständiger Betriebsweg erprobt.
- Ticket-, Modell- und Dienstanbindungen setzen weitere Einrichtung voraus.
  Werkstatt-Bezüge wie Orca beschreiben Betrieb, keine mitgelieferte Plattform.
- Die Produkt-Sortierung trennt Dateien, beweist aber weder deren Lauffähigkeit
  noch Geheimnisfreiheit. Ein Export-Scan ersetzt kein fachliches Audit.
- Regeln und Adapter sind keine Sicherheitsgrenze für beliebige fremde Projekte.

## Sicherheit

Schwachstellen bitte vertraulich melden: [SECURITY.md](SECURITY.md).

## Lizenz

`ks-bau` steht unter der MIT-Lizenz ([LICENSE](LICENSE)); Inhaber ist Hans Henschel.

Hinweis: Tickets landen in zwei Läufen, erst der Code, dann das Papier (Probe B'4.6).

Hinweis: Wegwerf-Probe B'7.2 (Ticket #5031) prüft jeden gh-Aufruf mit issue auf das Repo kalter-stern.

Hinweis: Neue Tickets entstehen ohne Schalter aus ks-bau, geprüft am Wegwerf-Ticket #5656 (Probe B'7.5).
