<# B4 E1. Nothing is installed by a dry run. B5: Hans runs the live path.
Hans types the account password twice (account, schtasks), then once in probe (e).
The script never receives a password from schtasks or runas.
#>
[CmdletBinding()]
param(
    [string]$Wurzel = 'C:\ProgramData\KS-Freigabe',
    [string]$Quelle = '',
    [switch]$Trockenlauf,
    [string]$Konto = 'SYSTEM',
    [string]$HansBenutzer = ([Security.Principal.WindowsIdentity]::GetCurrent().Name),
    [string]$Python = '',
    [string]$PruefElement = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
# One source for both runs: the first creates these folders, the second checks them.
$FreigabeOrdner = @('eingang','freigaben','abnahmen','verbraucht','ausgang','protokoll','stempel','stempel\entscheide','bot','arbeit')
function Test-IstAdministrator {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Resolve-FreigabeWurzel([string]$Pfad) {
    # Load native handle helpers only; dot-source never runs the queue.
    . (Join-Path $PSScriptRoot 'ks_freigabe_wrapper.ps1')
    $full = Get-LokaleWurzel $Pfad # Lexical UNC refusal before ANY filesystem/SMB lookup.
    $suffix = @()
    $ancestor = $full
    while (-not [IO.Directory]::Exists($ancestor)) {
        $suffix = @([IO.Path]::GetFileName($ancestor)) + $suffix
        $parent = [IO.Path]::GetDirectoryName($ancestor)
        if (-not $parent -or $parent -eq $ancestor) { throw 'Wurzel nicht aufloesbar' }
        $ancestor = $parent
    }
    $h = [KsNative]::Open($ancestor, $null, $true, $false)
    try { $resolved = [KsNative]::FinalPath($h.Handle) } finally { $h.Dispose() }
    # Reject reparse ancestors too, rather than call a production alias a test root.
    $parent = [IO.Directory]::GetParent($ancestor)
    while ($null -ne $parent) {
        $h = [KsNative]::Open($parent.FullName, $null, $true, $false)
        $h.Dispose()
        $parent = $parent.Parent
    }
    foreach ($part in $suffix) { $resolved = Join-Path $resolved $part }
    return $resolved.TrimEnd('\')
}
function Get-Computerschutz {
    # Same OS implementation as the wrapper, no duplicate registry interpretation.
    . (Join-Path $PSScriptRoot 'ks_freigabe_wrapper.ps1')
    return (Get-Computerschutz)
}
function Get-AclSchreiber([string]$Bereich, [string]$BotSid, [string]$HansSid) {
    switch ($Bereich) {
        { $_ -in @('freigaben','abnahmen','stempel','stempel\entscheide') } { return @('S-1-5-18', $BotSid) }
        'eingang' { return @($HansSid) }
        { $_ -in @('verbraucht','ausgang','protokoll') } { return @('S-1-5-18') }
        default { return @('S-1-5-18','S-1-5-32-544') }
    }
}
function Test-FreigabeAcl($Eintraege, [string]$Besitzer, [string[]]$Schreiber, [string]$Bereich) {
    if ($Besitzer -notin @('S-1-5-18','S-1-5-32-544')) { throw ('ACL: falscher Besitzer ' + $Bereich) }
    $write = [int]([Security.AccessControl.FileSystemRights]::Write -bor
        [Security.AccessControl.FileSystemRights]::Delete -bor
        [Security.AccessControl.FileSystemRights]::DeleteSubdirectoriesAndFiles -bor
        [Security.AccessControl.FileSystemRights]::ChangePermissions -bor
        [Security.AccessControl.FileSystemRights]::TakeOwnership)
    $found = @()
    foreach ($e in $Eintraege) {
        if ($e.sid -in @('S-1-5-11','S-1-5-32-545')) { throw ('ACL: verbotene Gruppe ' + $Bereich) }
        if ($e.typ -ne 'Allow') { throw ('ACL: unerwartete ACE ' + $Bereich) }
        $rights = [int][Security.AccessControl.FileSystemRights]$e.rechte
        if (($rights -band $write) -ne 0) {
            if ($e.sid -notin $Schreiber) { throw ('ACL: fremdes Schreibrecht ' + $Bereich) } # MUTATION-ACL
            $found += $e.sid
        }
    }
    foreach ($sid in $Schreiber) {
        if ($sid -notin $found) { throw ('ACL: Schreibrecht fehlt ' + $Bereich) }
    }
    return $true
}
function Set-BereichAcl([string]$Pfad, [string[]]$Schreiber) {
    $directory = [IO.Directory]::Exists($Pfad)
    $acl = if ($directory) { New-Object Security.AccessControl.DirectorySecurity } else { New-Object Security.AccessControl.FileSecurity }
    $inherit = if ($directory) { 'ContainerInherit,ObjectInherit' } else { 'None' }
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner((New-Object Security.Principal.SecurityIdentifier('S-1-5-18')))
    # Explicitly remove the two inherited/existing groups (E9), not inheritance alone.
    foreach ($sid in @('S-1-5-11','S-1-5-32-545')) {
        $acl.PurgeAccessRules((New-Object Security.Principal.SecurityIdentifier($sid)))
    }
    foreach ($sid in $Schreiber) {
        $identity = New-Object Security.Principal.SecurityIdentifier($sid)
        $rights = if ($sid -eq 'S-1-5-18') { 'FullControl' } else { 'Modify' }
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($identity, $rights, $inherit, 'None', 'Allow')
        $acl.AddAccessRule($rule)
    }
    $everyone = New-Object Security.Principal.SecurityIdentifier('S-1-1-0')
    $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($everyone, 'ReadAndExecute', $inherit, 'None', 'Allow')))
    Set-Acl -LiteralPath $Pfad -AclObject $acl
    Assert-BereichAcl $Pfad $Schreiber
}
# Read-only half: the second run checks existing rights and never repairs them.
function Assert-BereichAcl([string]$Pfad, [string[]]$Schreiber) {
    # ACL inspection is not the wrapper's provenance check; that remains handle-only.
    $actual = Get-Acl -LiteralPath $Pfad
    if (-not $actual.AreAccessRulesProtected) { throw ('ACL: Vererbung offen ' + $Pfad) }
    $entries = @($actual.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) | ForEach-Object {
        @{sid=$_.IdentityReference.Value; rechte=$_.FileSystemRights; typ=[string]$_.AccessControlType}
    })
    $owner = $actual.GetOwner([Security.Principal.SecurityIdentifier]).Value
    $null = Test-FreigabeAcl $entries $owner $Schreiber $Pfad
}
function Get-VorhandeneAufgabe([string]$Name) {
    # A failing query throws; it never counts as "not there".
    $task = @(Get-ScheduledTask -ErrorAction Stop | Where-Object { $_.TaskName -eq $Name -and $_.TaskPath -eq '\' })
    if ($task.Count -eq 0) { return $null }
    return @{konto=[string]$task[0].Principal.UserId
             argumente=[string](@($task[0].Actions | ForEach-Object { $_.Arguments }) -join ' ')
             befehl=[string](@($task[0].Actions | ForEach-Object { $_.Execute }) -join ' ')
             aktionen=@($task[0].Actions).Count}
}
# 'erster': neither task exists. 'zweiter': both exist and match the plan. Else abort.
function Get-LaufArt($Plan, $Wrapper, $Bot, [string]$BotSid, [string]$Rechner = $env:COMPUTERNAME) {
    if ($null -eq $Wrapper -and $null -eq $Bot) { return 'erster' }
    if ($null -eq $Wrapper -or $null -eq $Bot) {
        throw 'Aufgabe: nur eine von KS-Freigabe-Lauf und KS-Review-Bot vorhanden; nichts geaendert'
    }
    $system = @($Plan.wrapper.konto)
    if ($Plan.wrapper.konto -ieq 'SYSTEM') { $system += @('NT AUTHORITY\SYSTEM', 'S-1-5-18') }
    $review = @('ks-review', ($Rechner + '\ks-review'))
    if ($BotSid) { $review += $BotSid }
    if ($Wrapper.aktionen -ne 1 -or $Bot.aktionen -ne 1) {
        throw 'Aufgabe: nicht genau eine Aktion je Aufgabe; nichts geaendert'
    }
    # The bot program stays unchecked (it is printed); the SYSTEM wrapper program must be PowerShell.
    $programme = @('powershell.exe', (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'))
    if ([Environment]::ExpandEnvironmentVariables($Wrapper.befehl) -notin $programme) {
        throw 'Aufgabe KS-Freigabe-Lauf: anderes Programm als powershell.exe; nichts geaendert'
    }
    if ($Wrapper.konto -notin $system -or $Wrapper.argumente -ine $Plan.wrapper.argumente) {
        throw 'Aufgabe KS-Freigabe-Lauf: Konto oder Argumente passen nicht zum Plan; nichts geaendert'
    }
    if ($Bot.konto -notin $review -or $Bot.argumente -ine $Plan.bot.argumente) {
        throw 'Aufgabe KS-Review-Bot: Konto oder Argumente passen nicht zum Plan; nichts geaendert'
    }
    return 'zweiter'
}
function Assert-SchalterAus([string]$Wurzel) {
    # Same rule as probe_konto.ps1: no worker starts and the wrapper runs nothing while off.
    try {
        $schalter = [IO.File]::ReadAllText((Join-Path $Wurzel 'vertretung.json')) | ConvertFrom-Json
        $aus = $schalter.version -eq 1 -and @($schalter.verlauf).Count -gt 0 -and @($schalter.verlauf)[-1].stand -eq 'aus'
    } catch { $aus = $false }
    if (-not $aus) { throw 'Schalter muss aus sein (vertretung.json); nichts geaendert' }
}
# Lock of an already started run. Read access only: nothing is created or changed (admins may
# only read in stempel). A missing file means nobody holds it; creating it would set a wrong owner.
function Open-LaufSperre([string]$Pfad, [bool]$ByteSperre, [string]$Lauf) {
    if (-not [IO.File]::Exists($Pfad)) { return $null }
    $stream = $null
    try {
        if (-not $ByteSperre) { return [IO.File]::Open($Pfad, 'Open', 'Read', 'None') }
        # Worker: msvcrt lock on byte 0. FileShare None would make its open() raise instead of ending.
        $stream = [IO.File]::Open($Pfad, 'Open', 'Read', 'ReadWrite')
        $stream.Lock(0, 1)
        return $stream
    } catch [IO.IOException] {
        if ($null -ne $stream) { $stream.Dispose() }
        throw ($Lauf + ' arbeitet noch; kurz warten und den Befehl wiederholen; nichts geaendert')
    }
}
# Second run: every check comes before the first copy; no rights, account, task or switch writes.
function Invoke-ZweiterLauf([string]$Wurzel, [string]$Quelle, $Kopien, [byte[]]$RollenBytes,
                            [string]$BotSid, [string]$HansSid) {
    Assert-SchalterAus $Wurzel
    foreach ($bereich in @('') + $FreigabeOrdner) {
        $pfad = if ($bereich) { Join-Path $Wurzel $bereich } else { $Wurzel }
        if (-not [IO.Directory]::Exists($pfad)) { throw ('Ordner fehlt: ' + $pfad + '; nichts geaendert') }
        $h = [KsNative]::Open($pfad, $null, $true, $false)
        try { Assert-BereichAcl $pfad (Get-AclSchreiber $bereich $BotSid $HansSid) } finally { $h.Dispose() }
    }
    $dateien = @($Kopien.Values) + @('bot\ks-review.SOUL.md')
    foreach ($datei in $dateien) {
        $target = Join-Path $Wurzel $datei
        # A new file would not get the protected rights of its neighbours.
        if (-not [IO.File]::Exists($target)) { throw ('Datei fehlt: ' + $target + '; nichts geaendert') }
        ([KsNative]::Open($target, $null, $false, $false)).Dispose()
        Assert-BereichAcl $target @('S-1-5-18','S-1-5-32-544')
    }
    $sperren = @()
    try {
        $sperren += Open-LaufSperre (Join-Path $Wurzel 'arbeit\wrapper.lock') $false 'Ein Administrator-Lauf (KS-Freigabe-Lauf)'
        $sperren += Open-LaufSperre (Join-Path $Wurzel 'stempel\arbeiter.lock') $true 'Ein Bot-Lauf (KS-Review-Bot)'
        Assert-SchalterAus $Wurzel # again, now that no started run can be active
        # Overwriting keeps owner and rights of the target.
        foreach ($source in $Kopien.Keys) {
            [IO.File]::Copy((Join-Path $Quelle $source), (Join-Path $Wurzel $Kopien[$source]), $true)
        }
        [IO.File]::WriteAllBytes((Join-Path $Wurzel 'bot\ks-review.SOUL.md'), $RollenBytes)
        foreach ($datei in $dateien) { Assert-BereichAcl (Join-Path $Wurzel $datei) @('S-1-5-18','S-1-5-32-544') }
    } finally { foreach ($sperre in $sperren) { if ($null -ne $sperre) { $sperre.Dispose() } } }
}
function Get-AufgabenPlan([string]$Wurzel, [string]$Konto, [string]$Python) {
    return @{
        wrapper=@{konto=$Konto; parallel=$false; befehl='powershell.exe';
                  argumente=('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + (Join-Path $Wurzel 'ks_freigabe_wrapper.ps1') + '"')}
        bot=@{konto='ks-review'; minuten=15; parallel=$true; befehl=$Python;
              argumente=('"' + (Join-Path $Wurzel 'bot\review_lage.py') + '"')}
    }
}
function New-BotAufgabenXml([string]$Wurzel, [string]$Python) {
    $plan = Get-AufgabenPlan $Wurzel SYSTEM $Python
    $exe = [Security.SecurityElement]::Escape($Python)
    $arg = [Security.SecurityElement]::Escape($plan.bot.argumente)
    $work = [Security.SecurityElement]::Escape((Join-Path $Wurzel 'bot'))
    $time = [DateTime]::Now.ToString('yyyy-MM-ddTHH:mm:ss')
    return @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><TimeTrigger><Repetition><Interval>PT15M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition><StartBoundary>$time</StartBoundary><Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal id="Bot"><UserId>ks-review</UserId><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy><ExecutionTimeLimit>PT0S</ExecutionTimeLimit></Settings>
<Actions Context="Bot"><Exec><Command>$exe</Command><Arguments>$arg</Arguments><WorkingDirectory>$work</WorkingDirectory></Exec></Actions>
</Task>
"@
}
function Invoke-Schtasks([string[]]$Argumente) {
    & schtasks.exe @Argumente
    if ($LASTEXITCODE -ne 0) { throw 'Aufgabenregistrierung fehlgeschlagen' }
}
function Register-BotAufgabe([string]$Xml) {
    Invoke-Schtasks @('/Create','/TN','KS-Review-Bot','/XML',$Xml,'/RU','ks-review','/RP','*')
}
function Set-AufgabeExecute([string]$Benutzer) {
    $sid = (New-Object Security.Principal.NTAccount($Benutzer)).Translate([Security.Principal.SecurityIdentifier])
    $service = New-Object -ComObject 'Schedule.Service'
    $service.Connect()
    $task = $service.GetFolder('\').GetTask('KS-Freigabe-Lauf')
    $sd = New-Object Security.AccessControl.RawSecurityDescriptor($task.GetSecurityDescriptor(4))
    # GENERIC_READ|GENERIC_EXECUTE: schtasks /run must read the task first; execute alone is "access denied".
    $ace = New-Object Security.AccessControl.CommonAce('None','AccessAllowed',0xA0000000,$sid,$false,$null)
    $sd.DiscretionaryAcl.InsertAce($sd.DiscretionaryAcl.Count, $ace)
    $task.SetSecurityDescriptor($sd.GetSddlForm([Security.AccessControl.AccessControlSections]::Access), 0)
}
if ($MyInvocation.InvocationName -eq '.') { return }
try {
    $Wurzel = Resolve-FreigabeWurzel $Wurzel
    $echt = $Wurzel -ieq 'C:\ProgramData\KS-Freigabe'
    if ($PruefElement -and $echt) { throw 'Testparameter an echter Wurzel abgelehnt' }
    if (-not $echt) {
        # Test roots never query tasks or inspect rights without an explicit double.
        function Get-VorhandeneAufgabe([string]$Name) { return $null }
        function Assert-BereichAcl([string]$Pfad, [string[]]$Schreiber) { }
    }
    if ($PruefElement) { . $PruefElement }
    # PS 5.1 does not reliably bind PSScriptRoot in parameter default expressions.
    if ($Quelle) { $Quelle = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Quelle) }
    $RollenWurzel = $Quelle
    if (-not $Quelle) { $Quelle = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent }
    if (-not $Python) { $Python = 'python' }
    if ($Python -notmatch '[/\\:]') {
        $Python = (Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    } else {
        $Python = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Python)
    }
    if (-not $Trockenlauf -and -not (Test-IstAdministrator)) { throw 'Administrator erforderlich; nichts eingerichtet' }
    $copies = [ordered]@{
        'scripts/freigabe/ks_freigabe_wrapper.ps1'='ks_freigabe_wrapper.ps1'
        'scripts/freigabe/sperrliste.json'='sperrliste.json'
        'scripts/freigabe/schalter_schreiben.ps1'='schalter_schreiben.ps1'
        'scripts/freigabe/probe_skript.ps1'='probe_skript.ps1'
        'scripts/freigabe/probe_antrag.json'='bot\probe_antrag.json'
        'scripts/review_lage.py'='bot\review_lage.py'
        'scripts/review_antrag.py'='bot\review_antrag.py'
        'scripts/absender_vormerkung.py'='bot\absender_vormerkung.py'
    }
    # Resolve ONLY the role via the machine text selector, never via $Quelle by default.
    # Relative -Quelle and -Python keep their meaning from the caller's start directory.
    # -P excludes Python's implicit start/script directory (Python >= 3.11).
    # Unlike -I it preserves explicit PYTHONPATH dependencies of partial code copies.
    # The required scripts directory is inserted explicitly by both entry points.
    if (-not $RollenWurzel) {
        $rootJson = & $Python -P -c 'import sys,json; sys.path.insert(0,sys.argv[1]); from worker_werte import text_wurzel; from worker_tafel import werkstatt_wurzel,werkstatt_pruefen; print(json.dumps(str(werkstatt_pruefen(text_wurzel(werkstatt_wurzel())))))' (Split-Path $PSScriptRoot -Parent)
        if ($LASTEXITCODE -ne 0) { throw 'Rollen-Quelle nicht bestimmbar' }
        $RollenWurzel = $rootJson | ConvertFrom-Json
    }
    Write-Output ('Text-Ort: ' + $RollenWurzel)
    if (-not $Trockenlauf) {
        & $Python -P -c 'import sys; sys.path.insert(0,sys.argv[1]); from worker_werte import text_ort; sys.exit(''Text-Ort ist ein Ticket-Ordner (%s); nichts eingerichtet'' % sys.argv[2] if text_ort() == ''werkzeug'' and __import__(''worker_start'')._ist_ticket_ordner(sys.argv[2]) else 0)' (Split-Path $PSScriptRoot -Parent) $RollenWurzel
        if ($LASTEXITCODE -ne 0) { throw 'Rollen-Text darf nicht eingespielt werden; nichts eingerichtet' }
    }
    $RollenQuelle = Join-Path $RollenWurzel 'docs/worker/bots/ks-review.SOUL.md'
    if (-not [IO.File]::Exists($RollenQuelle)) { throw ('Quelle fehlt: ' + $RollenQuelle + ' - B3 (#4980) noch nicht gelandet?') }
    $rollenTemp = Join-Path ([IO.Path]::GetTempPath()) ('ks-rolle-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    try {
        & $Python -P (Join-Path (Split-Path $PSScriptRoot -Parent) 'worker_werte.py') ausgeben bots/ks-review.SOUL.md --wurzel $RollenWurzel --ziel $rollenTemp
        if ($LASTEXITCODE -ne 0) { throw 'Rollen-Text nicht fertig; nichts eingerichtet' }
        $RollenBytes = [IO.File]::ReadAllBytes($rollenTemp)
    } finally { if ([IO.File]::Exists($rollenTemp)) { [IO.File]::Delete($rollenTemp) } }
    # Check EVERY source before the first change, also during dry runs.
    foreach ($source in $copies.Keys) {
        $path = Join-Path $Quelle $source
        if (-not [IO.File]::Exists($path)) { throw ('Quelle fehlt: ' + $path + ' - B3 (#4980) noch nicht gelandet?') }
    }
    $plan = Get-AufgabenPlan $Wurzel $Konto $Python
    if ($Trockenlauf) {
        Write-Output ('Rollen-Quelle: ' + $RollenQuelle)
        foreach ($step in @('Konto ks-review (lokal, Standard)', 'Ordner laut S5', 'ACL setzen und maschinell pruefen',
                             'Dateien bytegleich kopieren', ('KS-Freigabe-Lauf Konto=' + $Konto + ' ' + $plan.wrapper.argumente),
                             ('KS-Review-Bot alle 15 Minuten, parallel: ' + $Python + ' ' + $plan.bot.argumente))) {
            Write-Output ('w' + [char]0x00fc + 'rde: ' + $step)
        }
        Write-Output ('Computerschutz ' + (Get-Computerschutz))
        Write-Output 'Hans: Anmeldung im Konto ks-review selbst einrichten (cswap login je Konto, GH_TOKEN wie bisher); keine Werte hier eingeben.'
        exit 0
    }
    # Decided before the first change. Both tasks present means: refresh the program files only.
    $botSid = ''; $hansSid = ''
    if ($echt) {
        $vorhanden = Get-LocalUser -Name 'ks-review' -ErrorAction SilentlyContinue
        if ($null -ne $vorhanden) { $botSid = $vorhanden.SID.Value }
    }
    $botTask = Get-VorhandeneAufgabe 'KS-Review-Bot'
    $art = Get-LaufArt $plan (Get-VorhandeneAufgabe 'KS-Freigabe-Lauf') $botTask $botSid
    if ($art -eq 'zweiter') {
        if ($echt) {
            if (-not $botSid) { throw 'Konto ks-review fehlt; nichts geaendert' }
            $admins = Get-LocalGroup -SID 'S-1-5-32-544'
            if (@(Get-LocalGroupMember -Group $admins | Where-Object { $_.SID.Value -eq $botSid }).Count -gt 0) { throw 'ks-review darf kein Administrator sein' }
            $hansSid = (New-Object Security.Principal.NTAccount($HansBenutzer)).Translate([Security.Principal.SecurityIdentifier]).Value
        } else { $botSid = 'S-1-5-18'; $hansSid = 'S-1-5-18' } # placeholders, rights are not inspected
        Invoke-ZweiterLauf $Wurzel $Quelle $copies $RollenBytes $botSid $hansSid
        Write-Output 'KS-Freigabe-Lauf: vorhanden, nicht neu angelegt'
        Write-Output ('KS-Review-Bot: vorhanden, nicht neu angelegt (Programm: ' + $botTask.befehl + ')')
        Write-Output ('probe_skript.ps1 sha256=' + (Get-FileHash -LiteralPath (Join-Path $Wurzel 'probe_skript.ps1') -Algorithm SHA256).Hash.ToLowerInvariant())
        Write-Output ('Computerschutz ' + (Get-Computerschutz))
        Write-Output 'Hans: Anmeldung im Konto ks-review selbst einrichten (cswap login je Konto, GH_TOKEN wie bisher); keine Werte hier eingeben.'
        exit 0
    }
    if ($echt) {
        $user = Get-LocalUser -Name 'ks-review' -ErrorAction SilentlyContinue
        if ($null -eq $user) {
            Write-Output 'Hans tippt das Kennwort jetzt fuer das Konto, danach bei schtasks und bei Probe (e) noch einmal.'
            $user = New-LocalUser -Name 'ks-review' -Password (Read-Host 'Kennwort fuer neues Konto ks-review' -AsSecureString)
            $users = Get-LocalGroup -SID 'S-1-5-32-545'
            Add-LocalGroupMember -Group $users -Member $user
        }
        $admins = Get-LocalGroup -SID 'S-1-5-32-544'
        if (@(Get-LocalGroupMember -Group $admins | Where-Object { $_.SID -eq $user.SID }).Count -gt 0) { throw 'ks-review darf kein Administrator sein' }
        $botSid = $user.SID.Value
        $hansSid = (New-Object Security.Principal.NTAccount($HansBenutzer)).Translate([Security.Principal.SecurityIdentifier]).Value
    } else { Write-Output 'Konto, Aufgaben, Besitzer/ACL: uebersprungen (Test-Wurzel)' }
    $null = [IO.Directory]::CreateDirectory($Wurzel)
    if ($echt) {
        $h = [KsNative]::Open($Wurzel, $null, $true, $false)
        try { Set-BereichAcl $Wurzel (Get-AclSchreiber '' $botSid $hansSid) } finally { $h.Dispose() }
    }
    foreach ($bereich in $FreigabeOrdner) { $null = [IO.Directory]::CreateDirectory((Join-Path $Wurzel $bereich)) }
    foreach ($bereich in $FreigabeOrdner[($FreigabeOrdner.Count - 1)..0]) {
        $path = Join-Path $Wurzel $bereich
        if ($echt) {
            $h = [KsNative]::Open($path, $null, $true, $false)
            try { Set-BereichAcl $path (Get-AclSchreiber $bereich $botSid $hansSid) } finally { $h.Dispose() }
        }
    }
    foreach ($source in $copies.Keys) {
        $target = Join-Path $Wurzel $copies[$source]
        if ($echt -and [IO.File]::Exists($target)) {
            $h = [KsNative]::Open($target, $null, $false, $false)
            $h.Dispose()
            Set-BereichAcl $target @('S-1-5-18','S-1-5-32-544')
        }
        [IO.File]::Copy((Join-Path $Quelle $source), $target, $true)
        if ($echt) { Set-BereichAcl $target @('S-1-5-18','S-1-5-32-544') }
    }
    $RollenZiel = Join-Path $Wurzel 'bot\ks-review.SOUL.md'
    if ($echt -and [IO.File]::Exists($RollenZiel)) {
        $h = [KsNative]::Open($RollenZiel, $null, $false, $false)
        $h.Dispose()
        Set-BereichAcl $RollenZiel @('S-1-5-18','S-1-5-32-544')
    }
    [IO.File]::WriteAllBytes($RollenZiel, $RollenBytes)
    if ($echt) { Set-BereichAcl $RollenZiel @('S-1-5-18','S-1-5-32-544') }
    if ($echt -and [IO.File]::Exists((Join-Path $Wurzel 'vertretung.json'))) {
        $h = [KsNative]::Open((Join-Path $Wurzel 'vertretung.json'), $null, $false, $false)
        $h.Dispose()
        Set-BereichAcl (Join-Path $Wurzel 'vertretung.json') @('S-1-5-18','S-1-5-32-544')
    }
    if (-not [IO.File]::Exists((Join-Path $Wurzel 'vertretung.json'))) {
        $LASTEXITCODE = 0
        & (Join-Path $Wurzel 'schalter_schreiben.ps1') -Wurzel $Wurzel -Stand aus
        if ($LASTEXITCODE -ne 0) { throw 'Schalter konnte nicht initialisiert werden' }
    }
    if ($echt) {
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $plan.wrapper.argumente
        $logon = if ($Konto -ieq 'SYSTEM') { 'ServiceAccount' } else { 'Interactive' }
        $principal = New-ScheduledTaskPrincipal -UserId $Konto -LogonType $logon -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
        $null = Register-ScheduledTask -TaskName 'KS-Freigabe-Lauf' -Action $action -Principal $principal -Settings $settings
        Set-AufgabeExecute $HansBenutzer
        $xml = Join-Path $Wurzel ('bot-task-' + [Guid]::NewGuid().ToString('N') + '.xml')
        try {
            [IO.File]::WriteAllText($xml, (New-BotAufgabenXml $Wurzel $Python), [Text.Encoding]::Unicode)
            Register-BotAufgabe $xml
        } finally { if ([IO.File]::Exists($xml)) { [IO.File]::Delete($xml) } }
    }
    $hash = (Get-FileHash -LiteralPath (Join-Path $Wurzel 'probe_skript.ps1') -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output ('probe_skript.ps1 sha256=' + $hash)
    Write-Output ('Computerschutz ' + (Get-Computerschutz))
    Write-Output 'Hans: Anmeldung im Konto ks-review selbst einrichten (cswap login je Konto, GH_TOKEN wie bisher); keine Werte hier eingeben. Danach probe_konto.ps1, dann probe_nutzer.ps1. B5 bleibt offen.'
} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }
