# temp_aufraeumen.ps1 - Temp-Aufraeumer (Ticket #3516, Etappe E1; Vorlage: loeschen_2026-12-11.ps1)
# Laeuft taeglich 04:30 unter der Aufgabenplanung (Konto hansh, RunLevel Limited). Ohne -Ausfuehren = Probe (loescht nichts).
# Die Logik steht in scripts/temp_aufraeumen_lib.ps1 (Regeln, Werte, Restfenster dort im Kopf); dieses Skript ruft sie nur auf.
# Feste Wurzeln unter %TEMP%: claude\<hash>\<sitzung-uuid>, opencode (Dateien), Temp-Rest, pytest-of-<Benutzer>.
# TempRoot/VerlaufWurzeln/Protokoll haben echte Pfade als Vorgabe; die Aufgabe ruft ohne sie auf.
# Kompatibel mit Windows PowerShell 5.1 und PowerShell 7.
param(
  [switch]$Ausfuehren,
  [string]$TempRoot = $env:TEMP,
  [string[]]$VerlaufWurzeln = @(
    (Join-Path $env:USERPROFILE '.claude\projects\*'),
    (Join-Path $env:APPDATA 'orca\claude-profiles\*\home\projects\*')),
  [string]$Protokoll = (Join-Path $env:USERPROFILE 'logs\temp_aufraeumen.log')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'temp_aufraeumen_lib.ps1')

Initialize-TempAufraeumen -Ausfuehren:$Ausfuehren -TempRoot $TempRoot -VerlaufWurzeln $VerlaufWurzeln -Protokoll $Protokoll
Invoke-Sammeln
Write-Probe
if (-not $Ausfuehren) { Log 'Probe fertig, nichts geloescht.'; exit 0 }
Start-Loeschphase
Invoke-Loeschphase
exit 0
