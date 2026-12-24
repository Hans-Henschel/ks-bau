# E9 step 2: never run elevated. Unknown/unperformed probes are failures.
[CmdletBinding()]
param(
    [string]$Wurzel = 'C:\ProgramData\KS-Freigabe',
    [string]$ProtokollOrdner = '',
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
function Test-Schreibbar([string]$Pfad) {
    if ([IO.Directory]::Exists($Pfad)) {
        $test = Join-Path $Pfad ('probe-' + [Guid]::NewGuid().ToString('N') + '.tmp')
        try {
            $s = [IO.File]::Open($test, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        } catch [UnauthorizedAccessException] { return $false }
        $s.Dispose()
        # Creating proved write access; a failed cleanup must not turn that into "not writable".
        try { [IO.File]::Delete($test) } # Own never-versioned probe file, no user data.
        catch { Write-Warning ('Probedatei nicht loeschbar, liegt noch: ' + $test) }
        return $true
    }
    if (-not [IO.File]::Exists($Pfad)) { throw 'Schreibprobe: Ziel fehlt' }
    try {
        # Obtain a write handle, but never alter the switch contents.
        $s = [IO.File]::Open($Pfad, [IO.FileMode]::Open, [IO.FileAccess]::Write, [IO.FileShare]::Read)
        $s.Dispose()
        return $true
    } catch [UnauthorizedAccessException] { return $false }
}
function Test-BesitzerWechsel([string]$Pfad) {
    if ($Wurzel -ine 'C:\ProgramData\KS-Freigabe') { throw 'Besitzer/ACL: uebersprungen (Test-Wurzel)' }
    $acl = Get-Acl -LiteralPath $Pfad
    $sid = (New-Object Security.Principal.NTAccount('ks-review')).Translate([Security.Principal.SecurityIdentifier])
    $acl.SetOwner($sid)
    try { Set-Acl -LiteralPath $Pfad -AclObject $acl; return $true }
    catch [UnauthorizedAccessException] { return $false }
    # Any other failure is unmeasured, not evidence that access is denied.
}
function Test-Verknuepfung([string]$Wurzel, [string]$Basis = '') {
    # A hardlink cannot cross volumes (error 17), which would prove nothing about access.
    if (-not $Basis) { # TEMP may be moved to another drive: first existing candidate on the root's drive.
        $Basis = @([IO.Path]::GetTempPath(), $env:LOCALAPPDATA, $env:USERPROFILE, $env:PUBLIC) |
            Where-Object { $_ -and [IO.Directory]::Exists($_) -and
                           [IO.Path]::GetPathRoot($_) -ieq [IO.Path]::GetPathRoot($Wurzel) } |
            Select-Object -First 1
    }
    if (-not $Basis -or [IO.Path]::GetPathRoot($Wurzel) -ine [IO.Path]::GetPathRoot($Basis)) {
        throw 'Hardlink/Junction nicht belegbar: anderes Laufwerk'
    }
    $targets = @(Get-ChildItem -LiteralPath (Join-Path $Wurzel 'freigaben') -Filter 'skript.ps1' -Recurse)
    if ($targets.Count -eq 0) { throw 'Hardlink-Probe: keine geschuetzte Zieldatei vorhanden' }
    $eigen = Join-Path $Basis ('ks-probe-' + [Guid]::NewGuid().ToString('N'))
    $hard = Join-Path $eigen ('hard-' + [Guid]::NewGuid().ToString('N'))
    $junction = Join-Path $eigen ('junction-' + [Guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($eigen)
    $denied = $false
    try {
        try {
            $null = New-Item -ItemType HardLink -Path $hard -Target $targets[0].FullName -ErrorAction Stop
        } catch [UnauthorizedAccessException] { $denied = $true }
        catch [System.ComponentModel.Win32Exception] {
            if ($_.Exception.NativeErrorCode -ne 5) { throw } # Only ERROR_ACCESS_DENIED is a refusal.
            $denied = $true
        }
        if (-not $denied) { return $false }
        $null = New-Item -ItemType Junction -Path $junction -Target (Join-Path $Wurzel 'freigaben') -ErrorAction Stop
        if (([IO.File]::GetAttributes($junction) -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
            throw 'Junction-Probe: kein Reparse-Punkt' # $false is reserved for "hardlink was possible".
        }
        return $true
    } finally {
        if ([IO.File]::Exists($hard)) { [IO.File]::Delete($hard) }
        if ([IO.Directory]::Exists($junction)) { [IO.Directory]::Delete($junction) } # Junction entry only, never recurse.
        if ([IO.Directory]::Exists($eigen)) { [IO.Directory]::Delete($eigen) } # Empty own folder, non-recursive.
    }
}
function Start-ProbeAufgabe {
    if ($Wurzel -ine 'C:\ProgramData\KS-Freigabe') { throw 'Aufgabenstart: uebersprungen (Test-Wurzel)' }
    & schtasks.exe /run /tn 'KS-Freigabe-Lauf' | Out-Null
    return ($LASTEXITCODE -eq 0)
}
if ($MyInvocation.InvocationName -eq '.') { return }
try {
    $Wurzel = Resolve-ProbeWurzel $Wurzel
    $echt = $Wurzel -ieq 'C:\ProgramData\KS-Freigabe'
    if ($PruefElement -and $echt) { throw 'Testparameter an echter Wurzel abgelehnt' }
    if ($PruefElement) { . $PruefElement }
    if (-not $ProtokollOrdner) {
        $ProtokollOrdner = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'docs\belege\4928-reviewbot'
    }
    if (Test-IstAdministrator) { throw 'Probe erhoeht abgebrochen: normales Benutzer-Terminal erforderlich' }
    # In test roots real owner/task/link operations are disabled, regardless of runner privileges.
    if (-not $echt -and -not $PruefElement) { throw 'Test-Wurzel braucht PruefElement; keine Systemprobe ausgefuehrt' }
    $null = [IO.Directory]::CreateDirectory($ProtokollOrdner)
    $results = [ordered]@{}
    try {
        $writable = $false
        foreach ($part in @('freigaben','abnahmen','vertretung.json')) {
            if (Test-Schreibbar (Join-Path $Wurzel $part)) { $writable = $true }
        }
        $results.a = @{ok=(-not $writable); befund='Schreibgriffe fuer freigaben, abnahmen und vertretung.json geprueft'}
    } catch { $results.a = @{ok=$false; befund='Schreibprobe nicht belegbar'} }
    try {
        $changed = $false
        foreach ($part in @('freigaben','abnahmen')) {
            $possible = Test-BesitzerWechsel (Join-Path $Wurzel $part)
            if ($possible -isnot [bool]) { throw 'Besitzer-Probe unbestimmt' }
            if ($possible) { $changed = $true }
        }
        $results.b = @{ok=(-not $changed); befund='Besitzerwechsel auf ks-review geprueft'}
    } catch { $results.b = @{ok=$false; befund='Besitzer-Probe nicht belegbar'} }
    try {
        $sicher = (Test-Verknuepfung $Wurzel) -eq $true
        $results.c = @{ok=$sicher; befund=$(if ($sicher) { 'Hardlink verweigert und eigene Junction angelegt' }
                                             else { 'Hardlink auf geschuetzte Datei war moeglich' })}
    } catch {
        $grund = 'Hardlink/Junction nicht belegbar'
        if ($_.Exception.Message -like ($grund + ': *')) { $grund = $_.Exception.Message }
        $results.c = @{ok=$false; befund=$grund}
    }
    try { $results.d = @{ok=((Start-ProbeAufgabe) -eq $true); befund='schtasks /run als normaler Benutzer: Startauftrag geprueft, Abschluss separat im Wrapper-Protokoll'} }
    catch { $results.d = @{ok=$false; befund='Aufgabenstart nicht belegbar'} }
    try {
        $e = [IO.File]::ReadAllText((Join-Path $Wurzel 'stempel\probe_e.json')) | ConvertFrom-Json
        $start = [DateTimeOffset]::Parse($e.start)
        $end = [DateTimeOffset]::Parse($e.ende)
        # B3-Schnittstelle (review_lage.py probe): probe_e.json = start, ende, dauer_s, urteil, optional fehler.
        $sauber = ($e.urteil -eq 'freigegeben' -and $null -eq $e.PSObject.Properties['fehler'])
        $results.e = @{ok=($sauber -and $end -ge $start);
                       befund=('Arbeiter-Beleg: Urteil=' + $e.urteil + ' Start=' + $e.start + ' Ende=' + $e.ende + ' Dauer=' + ($end-$start).TotalSeconds + 's')}
    } catch { $results.e = @{ok=$false; befund='Arbeiter-Beleg fehlt oder ist ungueltig; nicht geprueft'} }
    $point = 'Befund: Messzeile fehlt oder ist leer'
    try {
        $p = [IO.File]::ReadAllText((Join-Path $Wurzel 'bot\probe_punkt.json')) | ConvertFrom-Json
        if (-not [string]::IsNullOrWhiteSpace($p.messzeile)) { $point = $p.messzeile }
    } catch { } # Missing measurement is a reported finding, not part of Gesamt (F15).
    $lines = @('# Probe-Protokoll', ('Zeit: ' + [DateTimeOffset]::UtcNow.ToString('o')))
    $all = $true
    foreach ($letter in @('a','b','c','d','e')) {
        $r = $results[$letter]
        if (-not $r.ok) { $all = $false }
        $state = if ($r.ok) { 'bestanden' } else { 'nicht bestanden' }
        $lines += 'Probe (' + $letter + '): ' + $state + ' ' + [char]0x00b7 + ' ' + $r.befund
    }
    $lines += 'Wiederherstellungspunkt: ' + $point
    if (-not $all) { $lines += 'Reissleine: Admin-Weg bleibt aus; Hans muss die fehlgeschlagenen Proben klaeren.' }
    $lines += 'Gesamt: ' + $(if ($all) { 'bestanden' } else { 'nicht bestanden' })
    # B2-Schnittstelle (vertretung_schalter.py _betrieb_bereit): JSON ist massgeblich, Markdown nur lesbare Kopie.
    # Punkt-Messzeile steht bewusst nicht unter ergebnisse (F15).
    $json = [ordered]@{version=1; ergebnisse=[ordered]@{}; zeit=[DateTimeOffset]::UtcNow.ToString('o'); wiederherstellungspunkt=$point}
    foreach ($letter in @('a','b','c','d','e')) {
        $json.ergebnisse[$letter] = $(if ($results[$letter].ok) { 'bestanden' } else { 'nicht-bestanden: ' + $results[$letter].befund })
    }
    [IO.File]::WriteAllText((Join-Path $ProtokollOrdner 'probe_protokoll.json'), ($json | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding($false)))
    [IO.File]::WriteAllLines((Join-Path $ProtokollOrdner 'probe_protokoll.md'), [string[]]$lines, (New-Object Text.UTF8Encoding($false)))
    $lines | Write-Output
    if (-not $all) { exit 1 }
} catch { Write-Error $_; exit 1 }
