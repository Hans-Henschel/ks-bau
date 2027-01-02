<#
.SYNOPSIS
  Zeichnet Lese- und Schreibzugriffe auf C: auf (Sysinternals Process Monitor) und wertet sie je Ordner aus.

.DESCRIPTION
  Hans startet dieses Skript einmal als Administrator. Es
    1. prueft das Administratorrecht (sonst klare Meldung, Ende),
    2. holt Process Monitor, falls nicht vorhanden (erst NACH diesem Start, Quelle und Pruefsumme
       werden genannt, Signatur muss "Valid" und Herausgeber Microsoft sein, sonst Abbruch),
    3. zeichnet -Sekunden lang auf (Standard 600 s = 10 Minuten; Wert: soll mehrere Arbeitsrunden
       der Chat-Werkzeuge decken; Konsequenz: Momentaufnahme, per Parameter aenderbar),
    4. exportiert ALLE Aufzeichnungsteile (roh.pml, roh-1.pml, ... - Procmon rollt bei grossen Dateien auf
       einen neuen Teil um) je als CSV mit den Spalten Duration und Parent PID und ruft
       scripts\ks_zugriffe_auswerten.py mit allen CSVs auf.
  Nachexport ohne neue Aufzeichnung (kein Administratorrecht noetig, getestet): -NachExportAus <Ordner> exportiert
  die vorhandenen roh*.pml dieses Ordners nach <Ordner>\export2\ (vorhandene Dateien werden nie ueberschrieben).
  Die Spaltenwahl geht ueber HKCU\Software\Sysinternals\Process Monitor (ColumnMap/ColumnCount/Columns); der alte
  Wert wird vorher gesichert und danach wiederhergestellt.
  Rohdaten und Auswertung liegen unter D:\KS-Daten\ks_zugriffe\<Zeit>\ (nicht auf C:, damit die Messung
  C: nicht belastet; ausserhalb von D:\Temp, das die Raeum-Routine nach 7 Tagen leert).
  Ausgewertet wird nur Laufwerk C: (Filter in der Auswertung).
  Veraendert wird nichts ausser dem Ausgabeordner (und, einmalig, dem Unterordner tools\ darin);
  Process Monitor laedt waehrend der Aufzeichnung seinen Treiber und legt seine Einstellung unter
  HKCU\Software\Sysinternals ab.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ks_zugriffe_messen.ps1
#>
[CmdletBinding()]
param(
    [int]$Sekunden = 600,
    [string]$AusgabeRoot = 'D:\KS-Daten\ks_zugriffe',
    [string]$ProcmonPfad = '',
    [string]$Python = 'python',
    [switch]$KeinDownload,
    [string]$NachExportAus = ''
)

$ErrorActionPreference = 'Stop'
$ProcmonZipUrl = 'https://download.sysinternals.com/files/ProcessMonitor.zip'

function Zeige([string]$Text) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Text) }

# 1. Administratorrecht
$ident = [Security.Principal.WindowsIdentity]::GetCurrent()
$istAdmin = ([Security.Principal.WindowsPrincipal]$ident).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $istAdmin -and -not $NachExportAus) {
    Write-Host 'FEHLER: Dieses Skript braucht Administratorrechte (Dateizugriffe aller Prozesse mitzuschneiden geht sonst nicht).'
    Write-Host 'Rechtsklick auf PowerShell -> Als Administrator ausfuehren, dann den Befehl erneut starten. Es wurde nichts veraendert.'
    exit 1
}
if ($Sekunden -lt 30) { Write-Host 'FEHLER: -Sekunden muss mindestens 30 sein.'; exit 1 }
if (-not (Test-Path 'D:\')) { Write-Host 'FEHLER: Laufwerk D: nicht gefunden (Rohdaten gehen nicht auf C:).'; exit 1 }

$auswerter = Join-Path $PSScriptRoot 'ks_zugriffe_auswerten.py'
if (-not (Test-Path $auswerter)) { Write-Host "FEHLER: $auswerter fehlt."; exit 1 }

if ($NachExportAus) {
    if (-not (Test-Path $NachExportAus)) { Write-Host "FEHLER: $NachExportAus nicht gefunden."; exit 1 }
    $ausgabe = (Resolve-Path $NachExportAus).Path
    $exportOrdner = Join-Path $ausgabe 'export2'
} else {
    $zeit = Get-Date -Format 'yyyyMMdd_HHmmss'
    $ausgabe = Join-Path $AusgabeRoot $zeit
    $exportOrdner = $ausgabe
}
New-Item -ItemType Directory -Force -Path $ausgabe, $exportOrdner | Out-Null
Zeige "Ausgabeordner: $ausgabe"

# 2. Process Monitor finden oder (nach Hans' Start) holen und pruefen
function PruefeSignatur([string]$Exe) {
    $sig = Get-AuthenticodeSignature -FilePath $Exe
    $ok = ($sig.Status -eq 'Valid') -and ($sig.SignerCertificate.Subject -match 'O=Microsoft Corporation')
    Zeige ("Signatur {0}: Status={1}, Herausgeber={2}" -f $Exe, $sig.Status, $sig.SignerCertificate.Subject)
    return $ok
}

$procmon = $ProcmonPfad
if (-not $procmon) {
    $kandidaten = @((Join-Path $AusgabeRoot 'tools\Procmon64.exe'))
    $imPfad = Get-Command 'procmon64.exe' -ErrorAction SilentlyContinue
    if ($imPfad) { $kandidaten += $imPfad.Source }
    $procmon = $kandidaten | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $procmon) {
    if ($KeinDownload) { Write-Host 'FEHLER: Process Monitor nicht gefunden und -KeinDownload gesetzt.'; exit 1 }
    $toolsDir = Join-Path $AusgabeRoot 'tools'
    New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
    $zip = Join-Path $toolsDir 'ProcessMonitor.zip'
    Zeige "Lade Process Monitor von $ProcmonZipUrl (Microsoft Sysinternals, https://learn.microsoft.com/sysinternals/downloads/procmon)"
    Invoke-WebRequest -Uri $ProcmonZipUrl -OutFile $zip -UseBasicParsing
    $hash = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash
    Zeige "SHA256 der ZIP: $hash"
    Expand-Archive -Path $zip -DestinationPath $toolsDir -Force
    $procmon = Join-Path $toolsDir 'Procmon64.exe'
    if (-not (Test-Path $procmon)) { Write-Host 'FEHLER: Procmon64.exe nicht in der ZIP.'; exit 1 }
}
if (-not (PruefeSignatur $procmon)) {
    Write-Host 'FEHLER: Signatur ist nicht gueltig oder nicht von Microsoft. Abbruch, nichts aufgezeichnet.'
    exit 1
}

# 3. Aufzeichnen (entfaellt beim Nachexport)
if (-not $NachExportAus) {
    $pml = Join-Path $ausgabe 'roh.pml'
    Zeige "Aufzeichnung startet: $Sekunden Sekunden. Bitte in dieser Zeit normal arbeiten (Orca, Claude, CLIs)."
    $p = $null
    $ok = $false
    try {
        $p = Start-Process -FilePath $procmon -ArgumentList @('/AcceptEula', '/Quiet', '/Minimized', '/BackingFile', $pml, '/Runtime', $Sekunden) -PassThru
        $start = Get-Date
        $letzte = -1
        while (-not $p.HasExited) {
            Start-Sleep -Seconds 5
            $vergangen = [int]((Get-Date) - $start).TotalSeconds
            $minute = [math]::Floor($vergangen / 60)
            if ($minute -ne $letzte) {
                $letzte = $minute
                $groesse = if (Test-Path $pml) { [math]::Round((Get-Item $pml).Length / 1MB, 1) } else { 0 }
                Zeige ("laeuft: {0} s von {1} s, Aufzeichnung {2} MB" -f $vergangen, $Sekunden, $groesse)
            }
            if ($vergangen -ge ($Sekunden + 30) -and -not $p.HasExited) {
                # Die eingestellte Dauer ist um; Procmon beendet sich sonst selbst. Regulaeres Ende anfordern.
                Zeige 'Dauer erreicht, bitte Procmon um Ende (/Terminate)'
                & $procmon /Terminate | Out-Null
                $p.WaitForExit()
            }
        }
        $ok = $true
    }
    finally {
        # Bei Fehler, Strg+C oder Ausnahme darf Process Monitor nicht weiterlaufen (Treiber, Plattenverbrauch auf D:).
        if ($p -and -not $p.HasExited) {
            if (-not $ok) { Write-Host 'ABBRUCH: Aufzeichnung wird beendet (Procmon /Terminate); Rohdaten bleiben in ' $pml }
            & $procmon /Terminate | Out-Null
            $p.WaitForExit()
        }
    }
    Zeige 'Aufzeichnung beendet.'
    if (-not (Test-Path $pml)) { Write-Host "FEHLER: $pml wurde nicht geschrieben."; exit 1 }

}

# 4. Alle Teile als CSV exportieren (Spalten inkl. Duration und Parent PID) und auswerten
# Spalten-IDs von Process Monitor (ColumnMap, je 4 Byte): per Probe-Export gegen Spaltenkoepfe ermittelt (12.12.2026).
$SpaltenIds = @(0x9c8e, 0x9c75, 0x9c76, 0x9c97, 0x9c77, 0x9c87, 0x9c78, 0x9c79, 0x9c8d)  # Time of Day, Process Name, PID, Parent PID, Operation, Path, Result, Detail, Duration
$RegPfad = 'HKCU:\Software\Sysinternals\Process Monitor'

function SichereSpalten {
    $alt = @{}
    if (Test-Path $RegPfad) {
        foreach ($n in 'ColumnMap', 'ColumnCount', 'Columns') {
            $v = (Get-ItemProperty -Path $RegPfad -Name $n -ErrorAction SilentlyContinue).$n
            if ($null -ne $v) { $alt[$n] = $v }
        }
    }
    return $alt
}
function SetzeSpalten {
    if (-not (Test-Path $RegPfad)) { New-Item -Path $RegPfad -Force | Out-Null }
    $map = New-Object byte[] 256
    $breite = New-Object byte[] 128
    for ($i = 0; $i -lt $SpaltenIds.Count; $i++) {
        [BitConverter]::GetBytes([int]$SpaltenIds[$i]).CopyTo($map, $i * 4)
        [BitConverter]::GetBytes([int]100).CopyTo($breite, $i * 4)
    }
    Set-ItemProperty -Path $RegPfad -Name ColumnMap -Value $map -Type Binary
    Set-ItemProperty -Path $RegPfad -Name ColumnCount -Value $SpaltenIds.Count -Type DWord
    Set-ItemProperty -Path $RegPfad -Name Columns -Value $breite -Type Binary
}
function StelleSpaltenWiederHer($alt) {
    foreach ($n in 'ColumnMap', 'ColumnCount', 'Columns') {
        if ($alt.ContainsKey($n)) {
            $typ = if ($n -eq 'ColumnCount') { 'DWord' } else { 'Binary' }
            Set-ItemProperty -Path $RegPfad -Name $n -Value $alt[$n] -Type $typ
        } else {
            Remove-ItemProperty -Path $RegPfad -Name $n -ErrorAction SilentlyContinue
        }
    }
}

# Rollover: Procmon legt bei grossen Aufzeichnungen roh-1.pml, roh-2.pml ... an; alle muessen exportiert werden.
$teile = @(Get-ChildItem -Path $ausgabe -Filter 'roh*.pml' | Sort-Object Name)
if ($teile.Count -eq 0) { Write-Host "FEHLER: keine roh*.pml in $ausgabe."; exit 1 }
Zeige ("Aufzeichnungsteile: {0}" -f (($teile | ForEach-Object { '{0} ({1} GB)' -f $_.Name, [math]::Round($_.Length / 1GB, 1) }) -join ', '))
$csvs = @()
foreach ($t in $teile) {
    $ziel = Join-Path $exportOrdner ([IO.Path]::GetFileNameWithoutExtension($t.Name) + '.csv')
    if (Test-Path $ziel) { Write-Host "FEHLER: $ziel existiert schon (wird nie ueberschrieben)."; exit 1 }
    $csvs += $ziel
}

$alteSpalten = SichereSpalten
Zeige 'Spaltenwahl in der Registry gesetzt (alter Wert gesichert, wird nach dem Export wiederhergestellt)'
try {
    SetzeSpalten
    for ($i = 0; $i -lt $teile.Count; $i++) {
        $pmlTeil = $teile[$i].FullName
        $csvTeil = $csvs[$i]
        Zeige "Exportiere $($teile[$i].Name) -> $csvTeil (Lebenszeichen alle 30 s)"
        $e = $null
        $okE = $false
        try {
            $e = Start-Process -FilePath $procmon -ArgumentList @('/AcceptEula', '/Quiet', '/Minimized', '/OpenLog', $pmlTeil, '/SaveAs', $csvTeil) -PassThru
            while (-not $e.HasExited) {
                Start-Sleep -Seconds 30
                $g = if (Test-Path $csvTeil) { [math]::Round((Get-Item $csvTeil).Length / 1MB, 1) } else { 0 }
                Zeige "Export laeuft, CSV $g MB"
            }
            $okE = $true
        }
        finally {
            if ($e -and -not $e.HasExited) {
                if (-not $okE) { Write-Host 'ABBRUCH: Export wird beendet; die Aufzeichnung bleibt in ' $pmlTeil }
                Stop-Process -Id $e.Id -Force
            }
        }
        if (-not (Test-Path $csvTeil)) { Write-Host "FEHLER: CSV-Export fehlgeschlagen ($csvTeil fehlt). Rohdaten bleiben in $pmlTeil."; exit 1 }
        $kopf = (Get-Content -Path $csvTeil -TotalCount 1)
        if (($kopf -notmatch '"Duration"') -or ($kopf -notmatch '"Parent PID"')) {
            Write-Host "FEHLER: $csvTeil hat keine Spalten Duration/Parent PID (Kopf: $kopf)."; exit 1
        }
    }
}
finally {
    StelleSpaltenWiederHer $alteSpalten
    Zeige 'Spaltenwahl in der Registry auf den alten Wert zurueckgesetzt'
}

Zeige 'Werte aus'
& $Python $auswerter @csvs --out $exportOrdner
if ($LASTEXITCODE -ne 0) { Write-Host "FEHLER: Auswertung endete mit Exit $LASTEXITCODE. Rohdaten: $($csvs -join ', ')"; exit 1 }
Zeige "Fertig. Ergebnis: $(Join-Path $exportOrdner 'auswertung.md')"
