# Sicherung der Langfuse-Daten (Postgres, ClickHouse, MinIO) nach .\sicherungen\<Zeitstempel>\
# Aufruf:  pwsh -NoProfile -ExecutionPolicy Bypass -File sicherung.ps1 [-Projekt ks-langfuse] [-AufraeumenTage 0] [-AufbewahrenAnzahl 2] [-LangfuseDir <Ordner>] [-Ablage <Ordner>]
# -LangfuseDir: Ordner mit docker-compose.yml und .env (Vorgabe %USERPROFILE%\tools\langfuse); Compose und Zugangsdaten bleiben dort.
# -Ablage: Ziel der Staende (Vorgabe <LangfuseDir>\sicherungen).
# MinIO: ein Archiv minio.tar.gz (rohes Volume, Wegwerf-Container) statt ~778.000 Einzeldateien.
# NICHT unter Windows PowerShell 5.1 (powershell.exe): es stellt dem Text an Docker ein BOM voran -> sh Exit 127.
# Liest keine .env. Passwoerter werden nur INNERHALB der Container aus deren Umgebung genommen.
# Konsistenz: Sicherung laeuft bei laufendem Dienst (Langfuse-Doku: Postgres per pg_dump; ClickHouse per
# ClickHouse-eigenem Export; Blob-Speicher = zusaetzlicher Stand, aus dem Langfuse v3 Ereignisse rekonstruieren kann).
# Fuer einen exakt konsistenten Stand vorher `docker compose -p ks-langfuse stop langfuse-web langfuse-worker`.
# -AufraeumenTage: Vorgabe 0 = AUS. Bei N > 0 werden nach erfolgreicher Sicherung Staende aelter als N Tage geloescht.
#   Einschalten NUR auf Hans' ausdrueckliches Go (Halt 2: Loeschung); Plan-Wert 7 (W7-E2, Ticket #1509).
# -AufbewahrenAnzahl: Vorgabe 2 (Hans-Go 2026-12-06, Ticket #3516). Nach erfolgreicher Sicherung bleiben die N neuesten
#   Staende (nach Ordnername, der neu erzeugte zaehlt mit), aeltere werden geloescht. 0 = AUS. Laeuft nur im Erfolgsfall
#   (bei Fehler springt das Skript vorher in catch). Unabhaengig vom Alter: ausgefallene Naechte loeschen nichts.
# Aufraeumen loescht nur Ordner mit Zeitstempel-Namen UND manifest.txt (Herkunftsnachweis), nie den gerade erzeugten.
# Lauf-Protokoll: .\sicherungen\sicherung.log (Start, Ziel, freier Platz, Groesse, Ende "OK" oder "FEHLER: ...").
param([string]$Projekt = "ks-langfuse", [int]$AufraeumenTage = 0, [int]$AufbewahrenAnzahl = 2,
      [string]$LangfuseDir = (Join-Path $env:USERPROFILE 'tools\langfuse'),
      [string]$Ablage = (Join-Path $LangfuseDir 'sicherungen'))
$ErrorActionPreference = "Stop"
$Dir = $LangfuseDir
Set-Location $Dir
$SichDir = $Ablage
# Festes Image fuer den MinIO-Archiv-Lauf (Digest statt Tag). Vor dem ersten Lauf eintragen:
#   docker image inspect alpine --format '{{index .RepoDigests 0}}'
$AlpineImage = 'alpine@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf'
$MinioVolume = "${Projekt}_langfuse_minio_data"   # Standard-Projekt: ks-langfuse_langfuse_minio_data
$Log = Join-Path $SichDir "sicherung.log"
function Protokoll([string]$Text) { New-Item -ItemType Directory -Force -Path $SichDir | Out-Null; Add-Content -Encoding UTF8 -Path $Log -Value ("{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Text) }
$Ziel = Join-Path $SichDir (Get-Date -Format "yyyyMMdd-HHmmss")

function Dc { & docker compose -p $Projekt @args; if ($LASTEXITCODE -ne 0) { throw "docker compose $args -> Exit $LASTEXITCODE" } }
function InContainer([string]$Dienst, [string]$Skript) {
    $s = $Skript.Replace("`r`n", "`n")
    $s | & docker compose -p $Projekt exec -T $Dienst sh -c "tr -d '\r' | sh -s"
    if ($LASTEXITCODE -ne 0) { throw "Skript in $Dienst -> Exit $LASTEXITCODE" }
}

function Bereinige-NachAnzahl([string]$Verz, [int]$Anzahl, [string]$NeuesZiel) {
    # Behaelt die $Anzahl neuesten Ordner (Muster yyyyMMdd-HHmmss + manifest.txt); der neue Ordner zaehlt mit. Andere Namen nie anfassen.
    $alle = @(Get-ChildItem -Directory -Path $Verz | Where-Object { $_.Name -match '^\d{8}-\d{6}$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'manifest.txt')) } | Sort-Object Name -Descending)
    foreach ($d in ($alle | Select-Object -Skip $Anzahl)) {
        if ($NeuesZiel -and $d.FullName -eq $NeuesZiel) { continue }
        Remove-Item -Recurse -Force -LiteralPath $d.FullName
        Protokoll "GELOESCHT (nur die $Anzahl neuesten bleiben): $($d.Name)"
    }
}

try {
    Protokoll "Start: Projekt=$Projekt Ziel=$Ziel"
    $frei = [math]::Round((Get-Item -LiteralPath (New-Item -ItemType Directory -Force -Path $SichDir)).PSDrive.Free / 1GB, 1)
    Protokoll "Freier Platz Laufwerk: $frei GB"
    New-Item -ItemType Directory -Force -Path $Ziel | Out-Null
    # 1) Postgres
    InContainer postgres 'set -e; pg_dump -U postgres -Fc -f /tmp/pg.dump postgres; ls -l /tmp/pg.dump >/dev/null'
    Dc cp postgres:/tmp/pg.dump (Join-Path $Ziel "postgres.dump")
    InContainer postgres 'rm -f /tmp/pg.dump'

    # 2) ClickHouse: je MergeTree-Tabelle der DB default ein Native-Export + Schema (SHOW CREATE)
    InContainer clickhouse @'
set -e
rm -rf /tmp/chb; mkdir -p /tmp/chb
CH="clickhouse-client --user $CLICKHOUSE_USER --password $CLICKHOUSE_PASSWORD"
tabs=$($CH -q "SELECT name FROM system.tables WHERE database='default' AND engine LIKE '%MergeTree%' AND NOT is_temporary ORDER BY name")
if [ -z "$tabs" ]; then echo "FEHLER: ClickHouse-Tabellenliste ist leer" >&2; exit 1; fi
n=0
for t in $tabs; do
  $CH -q "SELECT * FROM default.\`$t\` FORMAT Native" > /tmp/chb/$t.native
  $CH -q "SHOW CREATE TABLE default.\`$t\` FORMAT TSVRaw" > /tmp/chb/$t.sql
  n=$((n+1))
done
c=$(ls /tmp/chb/*.native | wc -l)
if [ "$c" -ne "$n" ]; then echo "FEHLER: $c Native-Dateien fuer $n Tabellen" >&2; exit 1; fi
echo "ClickHouse: $n Tabellen exportiert"
'@
    Dc cp clickhouse:/tmp/chb (Join-Path $Ziel "clickhouse")
    InContainer clickhouse 'rm -rf /tmp/chb'

    # 3) MinIO: rohes Volume als ein Archiv (Wegwerf-Container, Volume nur lesend), danach gzip-Pruefung
    if ($AlpineImage -match 'DIGEST_EINTRAGEN') { throw "AlpineImage ist nicht auf einen Digest gesetzt (Kopf von sicherung.ps1)." }
    # Volume muss existieren: sonst legt docker es still leer an und das Archiv waere ein gueltiges, leeres Archiv
    & docker volume inspect $MinioVolume *> $null
    if ($LASTEXITCODE -ne 0) {
        [Console]::Error.WriteLine("FEHLER: MinIO-Volume $MinioVolume existiert nicht (Projekt $Projekt)")
        throw "MinIO-Volume $MinioVolume existiert nicht"
    }
    & docker run --rm -v "${MinioVolume}:/data:ro" -v "${Ziel}:/out" $AlpineImage sh -c 'tar czf /out/minio.tar.gz -C /data . && gzip -t /out/minio.tar.gz'
    $rcMinio = $LASTEXITCODE
    $arch = Join-Path $Ziel "minio.tar.gz"
    if ($rcMinio -ne 0 -or -not (Test-Path -LiteralPath $arch) -or ((Get-Item -LiteralPath $arch).Length -le 0)) {
        [Console]::Error.WriteLine("FEHLER: MinIO-Archiv fehlgeschlagen (Exit $rcMinio, Datei fehlt oder leer): $arch")
        throw "MinIO-Archiv fehlgeschlagen (Exit $rcMinio, Datei fehlt oder leer)"
    }

    # Manifest (keine Geheimnisse)
    $imgs = (& docker compose -p $Projekt images --format json | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { throw "docker compose images -> Exit $LASTEXITCODE" }
    @("zeit=$(Get-Date -Format s)", "projekt=$Projekt", "langfuse=v4.62.0 (Digest-Pin im Compose)", "minio=minio.tar.gz (rohes Volume-Archiv; Ruecksicherung braucht denselben MinIO-Release, Digest siehe compose images)", $imgs) | Set-Content -Encoding UTF8 (Join-Path $Ziel "manifest.txt")
    $mb = [math]::Round(((Get-ChildItem $Ziel -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 2)
    Write-Host "Sicherung fertig: $Ziel ($mb MB)"
    Protokoll "Groesse: $mb MB"

    # 4) Aufraeumen alter Staende (Vorgabe aus; nur mit Hans' Go, siehe Kopf)
    if ($AufraeumenTage -gt 0) {
        $Grenze = (Get-Date).AddDays(-$AufraeumenTage)
        foreach ($d in Get-ChildItem -Directory -Path $SichDir | Where-Object { $_.Name -match '^\d{8}-\d{6}$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'manifest.txt')) }) {
            if ($d.FullName -eq $Ziel) { continue }
            if ($d.CreationTime -lt $Grenze) {
                Remove-Item -Recurse -Force -LiteralPath $d.FullName
                Protokoll "GELOESCHT (aelter als $AufraeumenTage Tage): $($d.Name)"
            }
        }
    } else { Protokoll "Aufraeumen nach Alter: aus (AufraeumenTage=0)" }
    if ($AufbewahrenAnzahl -gt 0) { Bereinige-NachAnzahl $SichDir $AufbewahrenAnzahl $Ziel } else { Protokoll "Aufraeumen nach Anzahl: aus (AufbewahrenAnzahl=0)" }
    Protokoll "Ende: OK"
    exit 0
} catch {
    $m = $_.Exception.Message
    [Console]::Error.WriteLine("FEHLER: $m")
    try { Protokoll "Ende: FEHLER: $m" } catch { [Console]::Error.WriteLine("Protokoll nicht schreibbar: $($_.Exception.Message)") }
    exit 1
}
