#Requires -Version 5.1
# Einmaliger Admin-Schritt: ClickHouse-Plugin fuer Grafana, Datenquelle kopieren, Dienst neu starten.
# Aufruf in einer Administrator-PowerShell. Enthaelt kein Passwort.
$ErrorActionPreference = 'Stop'

function Schritt($text) { Write-Host "[einrichten] $text" -ForegroundColor Cyan }

$istAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $istAdmin) {
    Write-Host '[einrichten] ABBRUCH: Keine Administrator-Rechte. PowerShell als Administrator starten und das Skript erneut ausfuehren.' -ForegroundColor Red
    exit 1
}
Schritt 'Administrator-Rechte vorhanden.'

$grafana = 'C:\Program Files\GrafanaLabs\grafana'
$exe = Join-Path $grafana 'bin\grafana.exe'
$quelle = 'G:\00_AI_Projekte\01_Bau_System\Bau_System\tools\monitoring\grafana\datasources\ks_clickhouse.yaml'
$ziel = Join-Path $grafana 'conf\provisioning\datasources\ks_clickhouse.yaml'

if (-not (Test-Path -LiteralPath $exe)) { throw "grafana.exe nicht gefunden: $exe" }
if (-not (Test-Path -LiteralPath $quelle)) { throw "Datenquelle im Hauptordner fehlt (erst veroeffentlichen): $quelle" }

$pluginOrdner = Join-Path $grafana 'data\plugins\grafana-clickhouse-datasource'
if (Test-Path -LiteralPath $pluginOrdner) {
    Schritt 'Plugin grafana-clickhouse-datasource ist schon installiert - uebersprungen.'
} else {
    Schritt 'Installiere Plugin grafana-clickhouse-datasource ...'
    & $exe cli --homepath $grafana --pluginsDir (Join-Path $grafana 'data\plugins') plugins install grafana-clickhouse-datasource
    if ($LASTEXITCODE -ne 0) { throw "Plugin-Installation fehlgeschlagen (Exit $LASTEXITCODE)" }
    if (-not (Test-Path -LiteralPath $pluginOrdner)) { throw "Plugin-Ordner nach Installation nicht gefunden: $pluginOrdner" }
    Schritt 'Plugin installiert.'
}

Schritt "Kopiere Datenquelle nach $ziel"
Copy-Item -LiteralPath $quelle -Destination $ziel -Force
if (-not (Test-Path -LiteralPath $ziel)) { throw 'Kopie fehlgeschlagen.' }
Schritt 'Datenquelle kopiert.'

Get-Service -Name 'Grafana' -ErrorAction Stop | Out-Null
Schritt 'Starte Dienst Grafana neu ...'
Restart-Service -Name 'Grafana'
Schritt 'Dienst neu gestartet.'

Schritt 'Pruefe http://127.0.0.1:3000/api/health (bis zu 60 s) ...'
$ok = $false
for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
    Start-Sleep -Seconds 2
    try {
        $antwort = Invoke-RestMethod -UseBasicParsing -TimeoutSec 5 -Uri 'http://127.0.0.1:3000/api/health'
        if ($antwort.database -eq 'ok') { $ok = $true; Schritt "Grafana antwortet, Version $($antwort.version)." }
    } catch { }
}
if (-not $ok) {
    Write-Host '[einrichten] FEHLER: Grafana antwortet nach 60 s nicht auf /api/health.' -ForegroundColor Red
    exit 2
}
Schritt 'Fertig. Dashboard "Langfuse - Laeufe und Kosten" in Grafana oeffnen; die Datenquelle "KS Langfuse ClickHouse" per "Save & test" pruefen.'
