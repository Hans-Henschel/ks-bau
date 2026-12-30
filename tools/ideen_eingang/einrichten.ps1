# Ideen-Eingang (#5795): Umgebung und Modell anlegen, Windows-Aufgabe eintragen.
# -NurZeigen nennt nur, was geschehen wuerde.
# -Drive <Pfad>: Google-Drive-Ordner dieses Rechners; bleibt in <lokal>\ort.json.
[CmdletBinding()]
param([switch]$NurZeigen, [string]$Drive)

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
$auswerter = Join-Path $PSScriptRoot 'auswerten.py'
$aufgabeAuswertung = 'Ideen-Auswertung'
$ansicht = Join-Path $PSScriptRoot 'ansicht.py'
$aufgabeAnsicht = 'Ideen-Ansicht'

if ($env:COMPUTERNAME -ne $einst.rechner) {
    Write-Output "Dieser Rechner ($env:COMPUTERNAME) ist nicht $($einst.rechner): nichts zu tun."
    exit 0
}

$ort = Join-Path $lokal 'ort.json'
if ($Drive) {
    if (-not (Test-Path -LiteralPath $Drive -PathType Container)) { throw "Drive-Ordner besteht nicht: $Drive" }
    # voller Pfad: die Aufgabe laeuft in einem anderen Arbeitsordner
    $Drive = (Resolve-Path -LiteralPath $Drive).ProviderPath
}

if ($NurZeigen) {
    Write-Output "NUR ZEIGEN, nichts wird geaendert."
    if ($Drive) { Write-Output "0. Drive:    `"$Drive`" nach `"$ort`"" }
    elseif (Test-Path -LiteralPath $ort) { Write-Output "0. Drive:    `"$ort`" bleibt" }
    else { Write-Output "0. Drive:    fehlt, einrichten.ps1 -Drive <Pfad> angeben" }
    Write-Output "1. Umgebung: py -3.12 -m venv `"$venv`""
    Write-Output "2. Pakete:   $python -m pip install -r `"$pakete`""
    Write-Output "3. Modell:   $($einst.modell) nach `"$modelle`""
    Write-Output "4. Aufgabe '$aufgabe': alle $($einst.takt_minuten) Minuten, nur angemeldet, keine zweite Instanz,"
    Write-Output "   verpasste Starts nachholen, niedrige Prioritaet, keine Laufzeitgrenze."
    Write-Output "   Befehl: `"$pythonw`" `"$skript`" lauf"
    Write-Output "5. Aufgabe '$aufgabeAuswertung': gleicher Takt und gleiche Regeln"
    Write-Output "   Befehl: pythonw.exe des System-Python 3.12 (braucht psutil) `"$auswerter`""
    Write-Output "6. Aufgabe '$aufgabeAnsicht': bei Anmeldung und im gleichen Takt, keine zweite Instanz"
    Write-Output "   Befehl: pythonw.exe des System-Python 3.12 `"$ansicht`""
    Write-Output "   Eine laufende Seite wird vorher beendet und danach neu gestartet."
    exit 0
}

if (-not $Drive -and -not (Test-Path -LiteralPath $ort)) {
    throw 'Drive-Pfad fehlt: einrichten.ps1 -Drive <Pfad> angeben. Nichts wurde geaendert.'
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -and -not $einst.ffmpeg_ordner) {
    throw 'ffmpeg nicht im PATH und ffmpeg_ordner in einstellung.json leer.'
}
# Der Auswerter laeuft mit dem System-Python: der Modell-Adapter braucht psutil, die Umgebung hat es nicht.
$system = & py -3.12 -c "import sys, psutil; print(sys.executable)"
if ($LASTEXITCODE) { throw 'System-Python 3.12 mit psutil fehlt. Nichts wurde geaendert.' }
$systemw = Join-Path (Split-Path -Parent $system) 'pythonw.exe'
if ($Drive) {
    New-Item -ItemType Directory -Force -Path $lokal | Out-Null
    @{ drive = $Drive } | ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $ort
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

$aktion = New-ScheduledTaskAction -Execute $systemw -Argument "`"$auswerter`"" -WorkingDirectory $lokal
Register-ScheduledTask -TaskName $aufgabeAuswertung -Action $aktion -Trigger $takt -Principal $wer -Settings $wie -Force | Out-Null
Write-Output "Aufgabe '$aufgabeAuswertung' eingetragen."

# Die Seite laeuft dauerhaft; der Takt startet sie nur neu, wenn sie weg ist (IgnoreNew).
$anmeldung = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$aktion = New-ScheduledTaskAction -Execute $systemw -Argument "`"$ansicht`"" -WorkingDirectory $lokal
# Eine laufende Seite behielte den alten Code: nur diese eigene Aufgabe beenden und neu starten.
# Hoechstens 20 s je Warten (Ende der alten Seite, Antwort der neuen). Folge bei Ablauf: Abbruch mit
# Meldung; ein neuer Start liefe sonst ins Leere (IgnoreNew, belegter Port).
$warteSekunden = 20
if (Get-ScheduledTask -TaskName $aufgabeAnsicht -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $aufgabeAnsicht
    $bis = (Get-Date).AddSeconds($warteSekunden)
    while ((Get-ScheduledTask -TaskName $aufgabeAnsicht).State -eq 'Running') {
        if ((Get-Date) -ge $bis) {
            throw "Aufgabe '$aufgabeAnsicht' laeuft nach $warteSekunden s noch. Die Seite wurde nicht neu eingetragen; bitte erneut einrichten."
        }
        Start-Sleep -Milliseconds 500
    }
}
Register-ScheduledTask -TaskName $aufgabeAnsicht -Action $aktion -Trigger @($anmeldung, $takt) -Principal $wer -Settings $wie -Force | Out-Null
Start-ScheduledTask -TaskName $aufgabeAnsicht

$adresse = 'http://127.0.0.1:47931/'
$bis = (Get-Date).AddSeconds($warteSekunden)
$antwortet = $false
while (-not $antwortet -and (Get-Date) -lt $bis) {
    $rest = [Math]::Max(1, [int]($bis - (Get-Date)).TotalSeconds)
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $adresse -TimeoutSec $rest | Out-Null
        $antwortet = $true
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $antwortet) {
    throw "Aufgabe '$aufgabeAnsicht' ist eingetragen, aber $adresse antwortet nach $warteSekunden s nicht. Grund steht in $lokal\ansicht.log."
}
Write-Output "Aufgabe '$aufgabeAnsicht' eingetragen und gestartet, die Seite antwortet: $adresse"
