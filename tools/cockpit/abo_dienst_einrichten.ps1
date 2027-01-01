# E8c-4: nur ausdruecklicher Aufruf richtet die eigene Windows-Aufgabe ein.
[CmdletBinding()]
param([switch]$NurZeigen, [switch]$Entfernen, [switch]$Pruefen)

$ErrorActionPreference = 'Stop'
$script:Kopie = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$script:Aufgabe = 'KS_cockpit_abo'
# Wert/Quelle/Folge: 20 s wie tools/ideen_eingang/einrichten.ps1 (Ansicht).
# Eine ausbleibende Antwort darf nicht als erfolgreiche Einrichtung gelten.
$script:AntwortFristSekunden = 20
# 100 ms: BAUCH, begrenzt nur erneute HTTP-Proben; nie blind Erfolg annehmen.
$script:ProbeTaktMillisekunden = 100
# Wert/Quelle/Folge: 20 s und 500 ms wie tools/ideen_eingang/einrichten.ps1.
# Laeuft die alte Aufgabe dann noch, wird nichts neu eingetragen: ein neuer
# Start liefe sonst ins Leere (IgnoreNew) und der alte Prozess bliebe.
$script:EndeFristSekunden = 20
$script:EndeTaktMillisekunden = 500

# Einzige Aufgabenplaner-Grenze; Tests ersetzen sie, nicht den Kontrollfluss.
function Invoke-AufgabenBefehl {
    param([string]$Name, [hashtable]$Argumente)
    # CIM-Befehle erben $ErrorActionPreference des Skripts nicht: ohne diesen
    # Zusatz liefe ein Fehler der Aufgabenplanung als Erfolg durch.
    if (-not $Argumente.ContainsKey('ErrorAction')) { $Argumente = $Argumente + @{ErrorAction='Stop'} }
    & $Name @Argumente
}

function Test-PythonStartet {
    param([string]$Python)
    # '""' kommt als leeres Programm an; ein nacktes "" verschluckt PowerShell 5.1.
    try {
        & $Python -c '""' | Out-Null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false  # Laesst sich nicht starten: der naechste Treffer ist dran.
    }
}

function Get-DienstKontext {
    # Der Suchpfad kann mehrere Treffer liefern: der erste, dessen python.exe
    # daneben auch startet, gilt.
    $pythonw = Get-Command pythonw.exe -CommandType Application -All -ErrorAction Stop |
        ForEach-Object { $_.Source } |
        Where-Object {
            $daneben = Join-Path (Split-Path -Parent $_) 'python.exe'
            (Test-Path -LiteralPath $daneben -PathType Leaf) -and (Test-PythonStartet $daneben)
        } |
        Select-Object -First 1
    if (-not $pythonw) {
        throw 'Kein startendes python.exe neben pythonw.exe. Nichts wurde eingerichtet.'
    }
    $python = Join-Path (Split-Path -Parent $pythonw) 'python.exe'
    # Bestehender Ausgabeort-/Port-Vertrag, keine zweite Pfad- oder Port-Vorgabe.
    # Nur Modulimport und Aufloesung, kein Dienststart und kein Preislisten-Zugriff.
    $code = "import sys,json; sys.path.insert(0,sys.argv[1]); import cockpit_erzeuger as ce; print(json.dumps(dict(ziel=str(ce.ausgabeort()),port=ce.port_lesen('KS_ABO_PORT',ce.ABO_PORT),cockpit_port=ce.port_lesen('KS_COCKPIT_PORT',ce.PORT))))"
    $json = & $python -c $code (Join-Path $script:Kopie 'scripts')
    if ($LASTEXITCODE -ne 0) { throw 'Ausgabeort oder Port nicht bestimmbar. Nichts wurde eingerichtet.' }
    $kontext = $json | ConvertFrom-Json
    return @{pythonw=$pythonw; ziel=$kontext.ziel; port=$kontext.port; cockpit_port=$kontext.cockpit_port}
}

function Get-LangfuseStatus {
    # Nur registrierte Variablennamen lesen, niemals Zugangswerte.
    # Benutzer-Umgebung ueberschreibt Maschinen-Umgebung; beide Aufgaben laufen
    # unter demselben interaktiven Konto. Ein alter Planer-Prozess kann veraltet sein:
    # der echte Dienstzugang ist deshalb bei der Einrichtung gesondert zu messen.
    $benutzer = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment')
    $maschine = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey('SYSTEM\CurrentControlSet\Control\Session Manager\Environment')
    try {
        $namen = @()
        if ($null -ne $benutzer) { $namen += $benutzer.GetValueNames() }
        if ($null -ne $maschine) { $namen += $maschine.GetValueNames() }
        foreach ($name in @('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY')) {
            if ($namen -notcontains $name) { return 'nicht gesetzt' }
        }
        return 'gesetzt'
    } finally {
        if ($null -ne $benutzer) { $benutzer.Dispose() }
        if ($null -ne $maschine) { $maschine.Dispose() }
    }
}

function Test-AboAntwort {
    param($Kontext)
    $uri = "http://127.0.0.1:$($Kontext.port)/stand"
    $headers = @{Origin="http://127.0.0.1:$($Kontext.cockpit_port)"}
    $uhr = [Diagnostics.Stopwatch]::StartNew()
    do {
        $rest = $script:AntwortFristSekunden - $uhr.Elapsed.TotalSeconds
        if ($rest -le 0) { break }
        try {
            # PS 5.1 hat ganzzahlige Sekunden: aufrunden, hoechstens <1 s Ueberhang.
            $antwort = Invoke-WebRequest -UseBasicParsing -Uri $uri -Headers $headers `
                -TimeoutSec ([Math]::Max(1, [int][Math]::Ceiling($rest))) -ErrorAction Stop
            $inhalt = $antwort.Content | ConvertFrom-Json
            if ($antwort.StatusCode -eq 200 -and $inhalt.merkmal -is [string] -and $inhalt.merkmal.Length -gt 0) {
                Write-Host "Dienst antwortet: $uri"
                return $true
            }
        } catch {
            # HTTP-/JSON-Grenze: keine Rohantwort (enthaelt Preise oder Merkmal) ausgeben.
        }
        $restMs = ($script:AntwortFristSekunden - $uhr.Elapsed.TotalSeconds) * 1000
        if ($restMs -gt 0) { Start-Sleep -Milliseconds ([int][Math]::Min($script:ProbeTaktMillisekunden, $restMs)) }
    } while ($uhr.Elapsed.TotalSeconds -lt $script:AntwortFristSekunden)
    $log = Join-Path $Kontext.ziel 'abo_dienst_<JJJJ-MM>.jsonl'
    Write-Host "Dienst antwortet nicht innerhalb von $script:AntwortFristSekunden s. Protokoll: $log. Aufgabe kann bereits eingetragen sein."
    return $false
}

function Test-AufgabeVorhanden {
    param([hashtable]$ZielAufgabe)
    try {
        Invoke-AufgabenBefehl 'Get-ScheduledTask' $ZielAufgabe | Out-Null
    } catch {
        # Nur diese Kennung heisst "gibt es nicht"; alles andere bleibt ein Fehler.
        if ($_.FullyQualifiedErrorId -notlike 'CmdletizationQuery_NotFound*') { throw }
        return $false
    }
    return $true
}

function Stop-AlteAufgabe {
    param([hashtable]$ZielAufgabe)
    # Eine laufende Aufgabe behielte Arbeitsordner, Umgebung und Code.
    if (-not (Test-AufgabeVorhanden $ZielAufgabe)) { return $true }
    Invoke-AufgabenBefehl 'Stop-ScheduledTask' $ZielAufgabe | Out-Null
    $uhr = [Diagnostics.Stopwatch]::StartNew()
    while ((Invoke-AufgabenBefehl 'Get-ScheduledTask' $ZielAufgabe).State -eq 'Running') {
        if ($uhr.Elapsed.TotalSeconds -ge $script:EndeFristSekunden) {
            Write-Host "$script:Aufgabe laeuft nach $script:EndeFristSekunden s noch. Nicht neu eingetragen; bitte erneut einrichten."
            return $false
        }
        Start-Sleep -Milliseconds $script:EndeTaktMillisekunden
    }
    return $true
}

function Invoke-AboEinrichtung {
    param([switch]$NurZeigen, [switch]$Entfernen, [switch]$Pruefen)
    try {
        if ($Entfernen -and $Pruefen) { throw '-Entfernen und -Pruefen sind nicht kombinierbar.' }
        $zielAufgabe = @{TaskName=$script:Aufgabe; TaskPath='\'}
        if ($Entfernen) {
            if ($NurZeigen) { Write-Host "NUR ZEIGEN: nur $script:Aufgabe in \ stoppen und entfernen."; return 0 }
            if (-not (Test-AufgabeVorhanden $zielAufgabe)) {
                Write-Host "$script:Aufgabe war nicht eingerichtet; nichts geaendert."
                return 0
            }
            Invoke-AufgabenBefehl 'Stop-ScheduledTask' $zielAufgabe | Out-Null
            Invoke-AufgabenBefehl 'Unregister-ScheduledTask' ($zielAufgabe + @{Confirm=$false}) | Out-Null
            Write-Host "$script:Aufgabe entfernt; keine andere Aufgabe oder Preisliste geaendert. Seite bleibt lesbar."
            return 0
        }
        $k = Get-DienstKontext
        $dienst = Join-Path $script:Kopie 'scripts/cockpit_abo_dienst.py'
        Write-Host "Langfuse-Umgebung (registrierte Namen fuer Aufgabe): $(Get-LangfuseStatus)"
        Write-Host "Aufgabe $script:Aufgabe in \: Anmeldung und jede Minute; IgnoreNew; Limited; nur interaktiv; keine Laufzeitgrenze."
        Write-Host "Befehl: `"$($k.pythonw)`" `"$dienst`"; Arbeitsordner: $script:Kopie"
        Write-Host "Protokoll: $(Join-Path $k.ziel 'abo_dienst_<JJJJ-MM>.jsonl')"
        if ($NurZeigen) { Write-Host 'NUR ZEIGEN: keine Aufgabe anlegen, starten oder entfernen; keine HTTP-Probe.'; return 0 }
        if ($Pruefen) {
            Invoke-AufgabenBefehl 'Get-ScheduledTask' $zielAufgabe | Out-Null
        } else {
            if (-not (Stop-AlteAufgabe $zielAufgabe)) { return 1 }
            $wer =[Security.Principal.WindowsIdentity]::GetCurrent().Name
            $aktion = Invoke-AufgabenBefehl 'New-ScheduledTaskAction' @{
                Execute=$k.pythonw; Argument="`"$dienst`""; WorkingDirectory=$script:Kopie
            }
            $anmeldung = Invoke-AufgabenBefehl 'New-ScheduledTaskTrigger' @{AtLogOn=$true; User=$wer}
            $takt = Invoke-AufgabenBefehl 'New-ScheduledTaskTrigger' @{
                Once=$true; At=(Get-Date); RepetitionInterval=(New-TimeSpan -Minutes 1)
            }
            $principal = Invoke-AufgabenBefehl 'New-ScheduledTaskPrincipal' @{
                UserId=$wer; LogonType='Interactive'; RunLevel='Limited'
            }
            $settings = Invoke-AufgabenBefehl 'New-ScheduledTaskSettingsSet' @{
                MultipleInstances='IgnoreNew'; ExecutionTimeLimit=(New-TimeSpan -Seconds 0)
                StartWhenAvailable=$true; AllowStartIfOnBatteries=$true; DontStopIfGoingOnBatteries=$true
            }
            Invoke-AufgabenBefehl 'Register-ScheduledTask' ($zielAufgabe + @{
                Action=$aktion; Trigger=@($anmeldung,$takt); Principal=$principal; Settings=$settings; Force=$true
            }) | Out-Null
            Invoke-AufgabenBefehl 'Start-ScheduledTask' $zielAufgabe | Out-Null
        }
        if (-not (Test-AboAntwort $k)) { return 1 }
        return 0
    } catch {
        # Kein Exception-Rohtext: Betriebssystemantworten koennen Umgebung enthalten.
        Write-Host "Einrichtung/Pruefung fehlgeschlagen ($($_.Exception.GetType().Name)). Aufgabe $script:Aufgabe und genannten Protokollort pruefen."
        return 1
    }
}

# Dot-Sourcing erlaubt Tests den echten Ablauf mit ersetzter Systemgrenze.
if ($MyInvocation.InvocationName -ne '.') {
    exit (Invoke-AboEinrichtung -NurZeigen:$NurZeigen -Entfernen:$Entfernen -Pruefen:$Pruefen)
}
