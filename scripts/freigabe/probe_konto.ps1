# E9 step 1: Hans' elevated terminal, after his own ks-review login.
# runas alone prompts for the password. No credentials enter this script.
[CmdletBinding()]
param(
    [string]$Wurzel = 'C:\ProgramData\KS-Freigabe',
    [switch]$Trockenlauf,
    [string]$Python = '',
    [string]$PruefElement = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
function Test-IstAdministrator {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Resolve-ProbeWurzel([string]$Pfad) {
    . (Join-Path $PSScriptRoot 'einrichten_freigabe.ps1')
    return (Resolve-FreigabeWurzel $Pfad)
}
function Join-RunasZeile([string[]]$Argumente) {
    # Windows command line per CommandLineToArgvW rules; PS 5.1 does not escape inner quotes for native calls.
    $teile = foreach ($a in $Argumente) {
        if ($a.Length -gt 0 -and $a -notmatch '[\s"]') { $a; continue }
        $z = $a -replace '(\\*)"', '$1$1\"'
        $z = $z -replace '(\\+)$', '$1$1'
        '"' + $z + '"'
    }
    return ($teile -join ' ')
}
function Invoke-Runas([string[]]$Argumente) {
    if ($Wurzel -ine 'C:\ProgramData\KS-Freigabe') { throw 'Arbeiter-Start: uebersprungen (Test-Wurzel)' }
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = Join-Path ([Environment]::SystemDirectory) 'runas.exe'
    $info.WorkingDirectory = [Environment]::SystemDirectory
    $info.Arguments = Join-RunasZeile $Argumente
    $info.UseShellExecute = $false # no redirection: runas asks for the password in this console
    $prozess = [Diagnostics.Process]::Start($info)
    $prozess.WaitForExit()
    if ($prozess.ExitCode -ne 0) { throw 'runas: Start abgelehnt' }
}
function Start-ProbeArbeiter([string]$Wurzel, [string]$Python, [string]$Rechner = $env:COMPUTERNAME) {
    # Single source of the B3 worker command. --probe reads bot/probe_antrag.json.
    $worker = '"' + $Python + '" "' + (Join-Path $Wurzel 'bot\review_lage.py') + '" --probe'
    $command = 'cmd.exe /d /c "cd /d "' + (Join-Path $Wurzel 'bot') + '" && ' + $worker + '"'
    Invoke-Runas @(('/user:' + $Rechner + '\ks-review'), $command)
}
function Get-ProbeZeit { return [DateTimeOffset]::UtcNow }
function Wait-ProbeEnde([string]$Ende, [string]$Lebenszeichen, [DateTimeOffset]$Start) {
    # E3: 30 minutes without heartbeat, BAUCH; no total runtime limit.
    $last = $Start
    while ($true) {
        if ([IO.File]::Exists($Ende)) {
            $e = [IO.File]::ReadAllText($Ende) | ConvertFrom-Json
            if ($null -eq $e.PSObject.Properties['ende'] -or
                [DateTimeOffset]::Parse($e.ende) -lt $Start) { throw 'Probe-Ende fehlt oder ist veraltet' }
            return $e
        }
        if ([IO.File]::Exists($Lebenszeichen)) {
            try {
                $pulse = [IO.File]::ReadAllText($Lebenszeichen) | ConvertFrom-Json
                $time = [DateTimeOffset]::Parse($pulse.zeit)
                $now = Get-ProbeZeit
                if ($time -gt $now) { throw 'Lebenszeichen aus der Zukunft' }
                if ($time -gt $last) { $last = $time }
            } catch { throw 'Lebenszeichen unlesbar' }
        }
        if (((Get-ProbeZeit) - $last).TotalMinutes -gt 30) { throw 'Lebenszeichen laenger als 30 Minuten ausgeblieben; Admin-Weg bleibt aus' }
        Start-Sleep -Milliseconds 250 # Polling only, not a completion assumption.
    }
}
function Measure-ProbePunkt {
    . (Join-Path $PSScriptRoot 'ks_freigabe_wrapper.ps1')
    $d = Get-PunktDeckung 'probe'
    $line = $d.messzeile
    if ($d.punkt.StartsWith('gedeckt ')) { $line = 'uebersprungen, Punkt vom ' + $d.punkt.Substring(8) + '; Messung beim naechsten Lauf (' + [DateTimeOffset]::UtcNow.ToString('o') + ')' }
    if (-not $line) { $line = $d.punkt + '; Messung beim naechsten Lauf (' + [DateTimeOffset]::UtcNow.ToString('o') + ')' }
    return @{messzeile=$line; punkt=$d.punkt; zeit=[DateTimeOffset]::UtcNow.ToString('o')}
}
if ($MyInvocation.InvocationName -eq '.') { return }
try {
    $Wurzel = Resolve-ProbeWurzel $Wurzel
    $echt = $Wurzel -ieq 'C:\ProgramData\KS-Freigabe'
    if ($PruefElement -and $echt) { throw 'Testparameter an echter Wurzel abgelehnt' }
    if ($PruefElement) { . $PruefElement }
    if ($Trockenlauf) {
        Write-Output 'wuerde: Einrichtung/Konto/Aufgaben/Ordner und festen Probe-Antrag pruefen; Schalter bleibt aus'
        Write-Output 'wuerde: runas /user:<Rechner>\ks-review starten: review_lage.py --probe, aus bot; Kennwort fragt nur runas'
        Write-Output 'wuerde: per Lebenszeichen auf probe_e.json warten (30 Minuten ohne Puls, kein Laufzeitlimit)'
        Write-Output 'wuerde: Computerschutz und Punkt messen; 24-Stunden-Standard, bot\probe_punkt.json'
        exit 0
    }
    if (-not (Test-IstAdministrator)) { throw 'Administrator erforderlich' }
    if (-not $echt) {
        Write-Output 'Konto, Aufgaben, Besitzer/ACL, Wiederherstellungspunkt und Arbeiter-Start: uebersprungen (Test-Wurzel)'
        $null = [IO.Directory]::CreateDirectory((Join-Path $Wurzel 'bot'))
        $value = @{messzeile=('Messung beim naechsten Lauf (' + [DateTimeOffset]::UtcNow.ToString('o') + '); Test-Wurzel')}
    } else {
        $switch = [IO.File]::ReadAllText((Join-Path $Wurzel 'vertretung.json')) | ConvertFrom-Json
        if ($switch.version -ne 1 -or $switch.verlauf.Count -eq 0 -or $switch.verlauf[-1].stand -ne 'aus') { throw 'Schalter muss aus bleiben; zuerst durch Hans ausschalten' }
        foreach ($file in @('bot\review_lage.py','bot\review_antrag.py','bot\ks-review.SOUL.md','bot\probe_antrag.json','probe_skript.ps1')) {
            if (-not [IO.File]::Exists((Join-Path $Wurzel $file))) { throw ('Einrichtung unvollstaendig: ' + $file) }
        }
        $end = Join-Path $Wurzel 'stempel\probe_e.json'
        if ([IO.File]::Exists($end)) { throw 'Altes probe_e.json vorhanden: Hans muss den Beleg zuerst sichern/verschieben' }
        if (-not $Python) { $Python = (Get-Command python -ErrorAction Stop).Source }
        $start = Get-ProbeZeit
        Start-ProbeArbeiter $Wurzel $Python
        $e = Wait-ProbeEnde $end (Join-Path $Wurzel 'stempel\lebenszeichen.json') $start
        # B3-Schnittstelle: probe_e.json hat urteil (freigegeben) und bei Fehlern das Feld fehler, kein bestanden.
        if ($e.urteil -ne 'freigegeben' -or $null -ne $e.PSObject.Properties['fehler']) { throw 'Probe (e) nicht bestanden; Admin-Weg bleibt aus' }
        Write-Output ('Probe (e): Start=' + $e.start + ' Ende=' + $e.ende)
        $value = Measure-ProbePunkt
    }
    [IO.File]::WriteAllText((Join-Path $Wurzel 'bot\probe_punkt.json'), ($value | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
    Write-Output $value.messzeile
    Write-Output 'Schritt 2: probe_nutzer.ps1 im NICHT erhoehten Terminal. Schalter bleibt aus.'
} catch { Write-Error $_; exit 1 }
