# Langfuse-Betrieb: Sicherung und Rücksicherung

Zweck: nächtliche Sicherung der Langfuse-Daten (Postgres, ClickHouse, MinIO) und Rückspielen in eine leere Probe-Installation.
Compose und Zugangsdaten bleiben in `%USERPROFILE%\tools\langfuse`; hier liegen nur die Skripte.

## Sicherung

`pwsh -NoProfile -File sicherung.ps1 [-Projekt ks-langfuse] [-AufraeumenTage 0] [-AufbewahrenAnzahl 2] [-LangfuseDir <Ordner>] [-Ablage <Ordner>]`

- `-LangfuseDir`: Vorgabe `%USERPROFILE%\tools\langfuse` (Compose-Datei, `.env`).
- `-Ablage`: Vorgabe `<LangfuseDir>\sicherungen`; je Lauf ein Ordner `yyyyMMdd-HHmmss`.
- MinIO wird als **ein Archiv** `minio.tar.gz` gesichert (rohes Volume, Wegwerf-Container mit festem Alpine-Digest, anschließend `gzip -t`). Der Digest steht im Skriptkopf (`$AlpineImage`) und ist gesetzt; bei einem Wechsel den neuen Digest in beiden Skripten (`sicherung.ps1`, `ruecksicherung.ps1`) eintragen.
- `manifest.txt` wird zuletzt geschrieben; ein abgebrochener Stand ohne Manifest wird nie als guter Stand gezählt.
- Aufruf aus dem Zeitplan: `scripts/worker_start.py langfuse-sicherung` (`-AufraeumenTage 7`).

## Rücksicherung

`pwsh -NoProfile -File ruecksicherung.ps1 -Sicherung <Ablage>\<Stand> [-LangfuseDir <Ordner>] [-Ablage <Ordner>] [-ProbeProjekt ks-langfuse-probe]`

- Nur in ein leeres Probe-Projekt, nie ins Produktiv-Projekt.
- MinIO: `minio.tar.gz` (neu) wird in das Probe-MinIO-Volume entpackt; ältere Stände mit Ordner `minio\` laufen wie bisher.
- Das Archiv braucht denselben MinIO-Release (Digest siehe `compose images` im Manifest).
