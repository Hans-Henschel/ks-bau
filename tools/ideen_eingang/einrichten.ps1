# Ideen-Eingang (#5795): Umgebung und Modell anlegen, Windows-Aufgabe eintragen.
# -NurZeigen nennt nur, was geschehen wuerde.
[CmdletBinding()]
param([switch]$NurZeigen)

$ErrorActionPreference = 'Stop'
$einst = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot 'einstellung.json') | ConvertFrom-Json
$lokal = [Environment]::ExpandEnvironmentVariables($einst.lokal)
$venv = Join-Path $lokal 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
$pythonw = Join-Path $venv 'Scripts\pythonw.exe'
$skript = Join-Path $PSScriptRoot 'ideen_eingang.py'
$pakete = Join-Path $PSScriptRoot 'requirements.txt'
$modelle = Join-Path $lokal 'modelle'
$aufgabe = 'Ideen-Eingang'

if ($env:COMPUTERNAME -ne $einst.rechner) {
    Write-Output "Dieser Rechner ($env:COMPUTERNAME) ist nicht $($einst.rechner): nichts zu tun."
    exit 0
}

if ($NurZeigen) {
    Write-Output "NUR ZEIGEN, nichts wird geaendert."
    Write-Output "1. Umgebung: py -3.12 -m venv `"$venv`""
    Write-Output "2. Pakete:   $python -m pip install -r `"$pakete`""
    Write-Output "3. Modell:   $($einst.modell) nach `"$modelle`""
    Write-Output "4. Aufgabe '$aufgabe': alle $($einst.takt_minuten) Minuten, nur angemeldet, keine zweite Instanz,"
    Write-Output "   verpasste Starts nachholen, niedrige Prioritaet, keine Laufzeitgrenze."
    Write-Output "   Befehl: `"$pythonw`" `"$skript`" lauf"
    exit 0
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -and -not $einst.ffmpeg_ordner) {
    throw 'ffmpeg nicht im PATH und ffmpeg_ordner in einstellung.json leer.'
}
if (-not (Test-Path $python)) {
    & py -3.12 -m venv $venv
    if ($LASTEXITCODE) { throw "venv fehlgeschlagen ($LASTEXITCODE)" }
}
& $python -m pip install -r $pakete
if ($LASTEXITCODE) { throw "pip fehlgeschlagen ($LASTEXITCODE)" }
& $python -c "import sys; from faster_whisper import WhisperModel; WhisperModel(sys.argv[1], device='cpu', compute_type='int8', download_root=sys.argv[2])" $einst.modell $modelle
if ($LASTEXITCODE) { throw "Modell-Download fehlgeschlagen ($LASTEXITCODE)" }

$aktion = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$skript`" lauf" -WorkingDirectory $lokal
$takt = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes $einst.takt_minuten)
$wer = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$wie = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -Priority 7 `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $aufgabe -Action $aktion -Trigger $takt -Principal $wer -Settings $wie -Force | Out-Null
Write-Output "Aufgabe '$aufgabe' eingetragen."
