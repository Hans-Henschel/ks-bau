# Rueckspielen einer Sicherung in eine LEERE Probe-Installation (Projekt ks-langfuse-probe, eigene Ports).
# Aufruf:  pwsh -NoProfile -ExecutionPolicy Bypass -File ruecksicherung.ps1 -Sicherung <Ablage>\<Zeitstempel> [-LangfuseDir <Ordner>] [-Ablage <Ordner>] [-ProbeProjekt ks-langfuse-probe]
# -LangfuseDir: Ordner mit docker-compose.yml und .env (Vorgabe %USERPROFILE%\tools\langfuse). MinIO: minio.tar.gz (neu) oder Ordner minio\ (Altstaende).
# Beruehrt die Produktiv-Instanz ks-langfuse nie. Liest keine .env-Werte (Datei wird nur kopiert).
# Ablauf: Probe hochfahren (Migrationen legen Schemas an) -> web/worker stoppen -> Postgres (pg_restore --clean),
#         ClickHouse (je Tabelle leeren + *.native.zst bzw. *.native einlesen), MinIO (mc mirror) -> web/worker starten -> HTTP-Status.
param([Parameter(Mandatory=$true)][string]$Sicherung,
      [string]$LangfuseDir = (Join-Path $env:USERPROFILE 'tools\langfuse'),
      [string]$Ablage = (Join-Path $LangfuseDir 'sicherungen'),
      [string]$ProbeProjekt = "ks-langfuse-probe")
$ErrorActionPreference = "Stop"
$Probe = $ProbeProjekt
$Dir = $LangfuseDir
Set-Location $Dir
$AlpineImage = 'alpine@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf'   # gleicher Digest wie in sicherung.ps1
if ($Probe -eq "ks-langfuse") { throw "Ziel darf nicht das Produktiv-Projekt sein." }
$Sicherung = (Resolve-Path $Sicherung).Path
foreach ($f in "postgres.dump", "clickhouse") { if (-not (Test-Path (Join-Path $Sicherung $f))) { throw "Sicherung unvollstaendig: $f fehlt" } }
$MinioArchiv = Join-Path $Sicherung "minio.tar.gz"
$MinioOrdner = Join-Path $Sicherung "minio"
if (-not ((Test-Path -LiteralPath $MinioArchiv) -or (Test-Path -LiteralPath $MinioOrdner))) { throw "Sicherung unvollstaendig: minio.tar.gz oder minio\ fehlt" }

# Probe muss leer sein: keine Container, keine Volumes
$vorh = & docker compose -p $Probe ps -a -q
if ($vorh) { throw "Probe-Projekt $Probe hat schon Container - Rueckspielen nur in eine leere Probe." }
$vol = & docker volume ls -q --filter "name=^${Probe}_"
if ($vol) { throw "Probe-Projekt $Probe hat schon Volumes - Rueckspielen nur in eine leere Probe." }

# Eigene Ports; .env wird kopiert (gleiche Schluessel wie Produktiv), Ports angehaengt
$ports = [ordered]@{ LF_PORT_WEB=3101; LF_PORT_WORKER=33030; LF_PORT_CH_HTTP=38123; LF_PORT_CH_NATIVE=39000;
  LF_PORT_MINIO=39090; LF_PORT_MINIO_CONSOLE=39091; LF_PORT_REDIS=36379; LF_PORT_POSTGRES=35432 }
$belegt = Get-NetTCPConnection -State Listen | Select-Object -ExpandProperty LocalPort
foreach ($k in $ports.Keys) { if ($belegt -contains $ports[$k]) { throw "Port $($ports[$k]) ($k) ist belegt." } }
Copy-Item (Join-Path $Dir ".env") (Join-Path $Dir "probe.env") -Force
Add-Content (Join-Path $Dir "probe.env") (($ports.GetEnumerator() | % { "$($_.Key)=$($_.Value)" }) -join "`n")

function Dc { & docker compose -p $Probe --env-file (Join-Path $Dir "probe.env") @args; if ($LASTEXITCODE -ne 0) { throw "docker compose $args -> Exit $LASTEXITCODE" } }
function InContainer([string]$Dienst, [string]$Skript) {
    $s = $Skript.Replace("`r`n", "`n")
    $s | & docker compose -p $Probe --env-file (Join-Path $Dir "probe.env") exec -T $Dienst sh -c "tr -d '\r' | sh -s"
    if ($LASTEXITCODE -ne 0) { throw "Skript in $Dienst -> Exit $LASTEXITCODE" }
}

Dc up -d
# warten bis Web antwortet (Migrationen fertig)
$ok = $false
for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
    try { $ok = ((Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:3101/api/public/health").StatusCode -eq 200) } catch { Start-Sleep 5 }
}
if (-not $ok) { throw "Probe-Web antwortet nicht." }
Dc stop langfuse-web langfuse-worker

# Postgres
Dc cp (Join-Path $Sicherung "postgres.dump") postgres:/tmp/pg.dump
# pg_restore: Exit 1 = einzelne Fehler wurden uebergangen (laut warnen, weitermachen); Exit > 1 = Abbruch.
'pg_restore -U postgres -d postgres --clean --if-exists --no-owner /tmp/pg.dump; rc=$?; rm -f /tmp/pg.dump; exit $rc' |
    & docker compose -p $Probe --env-file (Join-Path $Dir "probe.env") exec -T postgres sh -c "tr -d '\r' | sh -s"
if ($LASTEXITCODE -eq 1) { Write-Warning "pg_restore Exit 1: einzelne Fehler beim Wiederherstellen wurden ignoriert, Ausgabe pruefen." }
elseif ($LASTEXITCODE -gt 1) { throw "pg_restore -> Exit $LASTEXITCODE" }
# ClickHouse (#4402 E3): neues Format *.native.zst (zstd, per INSERT ... FROM INFILE ... COMPRESSION 'zstd') und
# Alt-Format *.native (roh) gleichermassen. Ein kurzlebiger Client-Container (compose run, Probe-Projekt) liest den Stand
# nur lesend (/in:ro); nichts wird in den Server-Container kopiert. Alt-Staende auf C:/D: bleiben lesbar (keine Frist).
$ChStand = Join-Path $Sicherung "clickhouse"
$chSkript = @'
set -e
CH="clickhouse-client --host clickhouse --user $CLICKHOUSE_USER --password $CLICKHOUSE_PASSWORD"
# Ziel-Tabellen von Materialized Views (z.B. events_core) NICHT einlesen: der Insert in die Quelltabelle (events_full)
# fuellt sie selbst; ein zweites Einlesen verdoppelt die Zeilen (ReplacingMergeTree dedupliziert erst beim Merge).
MVT=" $($CH -q "SELECT DISTINCT extract(create_table_query, 'TO default[.]([A-Za-z0-9_]+)') FROM system.tables WHERE engine='MaterializedView'" </dev/null | tr '
' ' ') "
for f in /in/*.native.zst /in/*.native; do
  [ -e "$f" ] || continue
  case "$f" in
    *.native.zst) t=$(basename "$f" .native.zst); comp="COMPRESSION 'zstd' "
      zeilen=$(clickhouse-local -q "SELECT count() FROM file('$f', 'Native')" </dev/null 2>/dev/null || true)
      if [ -z "$zeilen" ]; then   # leere Tabelle: nur gueltig, wenn der zstd-Strom 0 Byte Inhalt hat
        roh=$(clickhouse-local -q "SELECT max(length(raw_blob)) FROM file('$f', 'RawBLOB')" </dev/null 2>/dev/null || true)
        if [ "$roh" = "0" ]; then zeilen=0; else echo "FEHLER: $f nicht lesbar" >&2; exit 1; fi
      fi ;;
    *) t=$(basename "$f" .native); if [ -s "$f" ]; then zeilen=1; else zeilen=0; fi; comp="" ;;
  esac
  [ "$zeilen" -gt 0 ] || continue   # leere Tabelle: INSERT aus leerer Datei wuerde Code 108 werfen
  case "$MVT" in *" $t "*) continue;; esac
  $CH -q "TRUNCATE TABLE default.\`$t\`" </dev/null
  $CH -q "INSERT INTO default.\`$t\` FROM INFILE '$f' ${comp}FORMAT Native" </dev/null
done
'@
$chSkript = $chSkript.Replace("`r`n", "`n")
$chSkript | & docker compose -p $Probe --env-file (Join-Path $Dir "probe.env") run --rm --no-deps -T -v "${ChStand}:/in:ro" --entrypoint sh clickhouse -c "tr -d '\r' | sh -s"
if ($LASTEXITCODE -ne 0) { throw "ClickHouse-Einlesen (Client-Container) -> Exit $LASTEXITCODE" }
# MinIO
if (Test-Path -LiteralPath $MinioArchiv) {
    # Archiv: Probe-MinIO stoppen, per Wegwerf-Container ins Probe-Volume entpacken, MinIO wieder starten
    if ($AlpineImage -match 'DIGEST_EINTRAGEN') { throw "AlpineImage ist nicht auf einen Digest gesetzt (Kopf von ruecksicherung.ps1)." }
    $probeVol = "${Probe}_langfuse_minio_data"
    Dc stop minio
    & docker run --rm -v "${probeVol}:/data" -v "${Sicherung}:/in:ro" $AlpineImage sh -c 'tar xzf /in/minio.tar.gz -C /data'
    if ($LASTEXITCODE -ne 0) { throw "MinIO-Archiv entpacken -> Exit $LASTEXITCODE" }
    Dc start minio
} else {
    Dc cp $MinioOrdner minio:/tmp/mcb
    InContainer minio @'
set -e
export MC_CONFIG_DIR=/tmp/mcc
mc alias set l http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
mc mirror --quiet /tmp/mcb l/langfuse
rm -rf /tmp/mcb /tmp/mcc || true
'@
}
Dc start langfuse-web langfuse-worker
$ok = $false
for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
    try { $ok = ((Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:3101/api/public/health").StatusCode -eq 200) } catch { Start-Sleep 5 }
}
if (-not $ok) { throw "Probe-Web nach Rueckspielen nicht erreichbar." }
Write-Host "Rueckspielen fertig. Probe: http://127.0.0.1:3101  (Projekt $Probe). Abbau der Probe: nur mit Hans' Wort (docker compose -p $Probe down -v)."
exit 0
