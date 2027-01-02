# Langfuse-Betrieb: Sicherung und Rücksicherung

Zweck: wöchentliche Sicherung der Langfuse-Daten (Postgres, ClickHouse, MinIO) und Rückspielen in eine leere Probe-Installation.
Compose und Zugangsdaten bleiben in `%USERPROFILE%\tools\langfuse`; hier liegen nur die Skripte.

## Sicherung

`pwsh -NoProfile -File sicherung.ps1 [-Projekt ks-langfuse] [-AufraeumenTage 0] [-AufbewahrenAnzahl 2] [-LangfuseDir <Ordner>] [-Ablage <Ordner>]`

- `-LangfuseDir`: Vorgabe `%USERPROFILE%\tools\langfuse` (Compose-Datei, `.env`).
- `-Ablage`: Vorgabe `<LangfuseDir>\sicherungen`; je Lauf ein Ordner `yyyyMMdd-HHmmss`.
- ClickHouse: je MergeTree-Tabelle `<t>.native.zst` (Native-Format, zstd Stufe 3) und `<t>.sql` (Schema). Ein kurzlebiger Client-Container (`compose run --rm --no-deps`, ohne Mount) schreibt `INTO OUTFILE '/dev/stdout' TRUNCATE COMPRESSION 'zstd'` auf seinen Ausgabestrom, und `pwsh` (>= 7.4, unveränderte Bytes) legt ihn per `>` im Ziel-Ordner ab; der Client-Container läuft mit Log-Treiber `none` (Compose-Override als Temp-Datei, Produktiv-Compose unverändert), sonst legte Docker den Strom als json-Log in die vhdx (gemessen +2,87 GB Spitze bei `events_full`, mit `none` +18 MB, also Hintergrund-Rauschen); im Server-Container entsteht keine Zwischenablage (kein `/tmp/chb`, die Docker-Platte `docker_data.vhdx` wächst nicht).
- Zeilenzahl-Prüfung je Tabelle (roh gegen roh): `count()` vorher <= Zeilen der Datei <= `count()` nachher. Bei Abweichung oder unlesbarer Datei bricht der Lauf ab, **ohne `manifest.txt`**; ein solcher Stand zählt nicht und rotiert keinen guten Stand weg.
- MinIO wird als **ein Archiv** `minio.tar.gz` gesichert (rohes Volume, Wegwerf-Container mit festem Alpine-Digest, anschließend `gzip -t`). Der Digest steht im Skriptkopf (`$AlpineImage`); bei einem Wechsel den neuen Digest in beiden Skripten (`sicherung.ps1`, `ruecksicherung.ps1`) eintragen.
- `manifest.txt` wird zuletzt geschrieben; ein abgebrochener Stand ohne Manifest wird nie als guter Stand gezählt.
- Aufruf aus dem Zeitplan: `scripts/worker_start.py langfuse-sicherung`, **wöchentlich Sonntag 21:00** (`docs/worker/zeitplan.json`), mit `-AufraeumenTage 0 -AufbewahrenAnzahl 2` (nur die zwei neuesten Stände bleiben; Alters-Aufräumen aus, weil 7 Tage Takt + 7 Tage Alter nur einen Stand ließen) und `-Ablage` = fest `G:/Sicherungen/langfuse` (Override `KS_LANGFUSE_ABLAGE`), #4402. Die Vorgabe des Skripts bleibt für Handaufrufe.
- Stolperstein: Im Benutzerordner `%USERPROFILE%\tools\langfuse` liegen **alte Kopien** (`sicherung.ps1`, `ruecksicherung.ps1`, `*.bak-*`, `*.vor-*`). Maßgeblich ist nur diese Repo-Fassung; die Kopien nicht verwenden. Entfernen entscheidet Hans (Löschung).

## Rücksicherung

`pwsh -NoProfile -File ruecksicherung.ps1 -Sicherung <Ablage>\<Stand> [-LangfuseDir <Ordner>] [-Ablage <Ordner>] [-ProbeProjekt ks-langfuse-probe]`

- Nur in ein leeres Probe-Projekt, nie ins Produktiv-Projekt. Kopiert die `.env` nach `probe.env` (Zugangsdaten): ein Lauf nur auf Hans' Ja.
- ClickHouse: liest das neue Format `*.native.zst` (`INSERT ... FROM INFILE ... COMPRESSION 'zstd'`) und weiterhin das alte `*.native` (Altstände auf C: und D:), über einen kurzlebigen Client-Container mit nur lesendem Mount.
- MinIO: `minio.tar.gz` (neu) wird in das Probe-MinIO-Volume entpackt; ältere Stände mit Ordner `minio\` laufen wie bisher.
- Das Archiv braucht denselben MinIO-Release (Digest siehe `compose images` im Manifest).
- Lesbarkeits-Probe ohne Zugangsdaten (E5, #4402): Wegwerf-`clickhouse-server` ohne Produktiv-Volume, Stand nur lesend gemountet, `<t>.sql` einspielen, `INSERT ... FROM INFILE '/in/<t>.native.zst' COMPRESSION 'zstd' FORMAT Native`, Zeilenzahl gegen Datei und Produktiv-Zählung; danach `docker rm -f -v`.

## Docker-Laufwerk verkleinern

`vhdx_verkleinern.ps1` (als Administrator) `[-Ablage <Ordner>] [-LogDir <Ordner>] [-Vhdx <Pfad>]`: Schritt 0 prüft die neueste vollständige Sicherung in `-Ablage` (Vorgabe `G:/Sicherungen/langfuse`: Ordner mit `manifest.txt`, `sicherung.log` "Ende: OK", jünger als 24 h), dann `fstrim` über einen privilegierten Wegwerf-Container (nicht `wsl -d docker-desktop`), Docker Desktop beenden, `wsl --shutdown`, `Optimize-VHD -Mode Full` (bei Fehler Ausweich-Weg `diskpart` `compact vdisk`), Docker Desktop starten. Log in `-LogDir` (Vorgabe `%USERPROFILE%\tools\langfuse\`, außerhalb des Repos). Docker und Langfuse sind dabei rund 10 bis 15 Minuten aus; Zeitpunkt mit Hans abstimmen.
