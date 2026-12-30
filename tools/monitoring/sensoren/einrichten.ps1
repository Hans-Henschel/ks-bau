# Richtet OhmGraphite als Windows-Dienst ein, der Temperatur und Leistung fuer Prometheus liefert
# (Port 4445). Als Administrator starten. Rueckweg: einrichten.ps1 -Entfernen (PawnIO bleibt).
[CmdletBinding()]
param(
    [string]$Paket,
    [string]$LauschName = 'localhost',
    [string]$SammelstellenAdresse,
    [switch]$Entfernen
)

$DienstName = 'OhmGraphite'
$RegelName = 'KS-Sensoren'
$Port = 4445
$PaketAdresse = 'https://github.com/nickbabcock/OhmGraphite/releases/download/v0.38.0/OhmGraphite-0.38.0.zip'
$PaketSumme = '35dc1fea76f3f2f766ea0d416a1ac01ce61e3e6c239e13aad97b29d7ec9de418'
$PawnIoAdresse = 'https://github.com/namazso/PawnIO.Setup/releases/download/2.2.0/PawnIO_setup.exe'
$PawnIoSumme = '1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032'
$PawnIoMindestens = [version]'2.0'
# Selbstpruefung: 90 s = 6 Abfrage-Takte zu je 15 s; danach Abbruch mit Grund.
$PruefSekunden = 90
$TaktSekunden = 15
# Zeitlimit je Abruf: 10 s wie Prometheus (Vorgabe scrape_timeout); langsamer faellt durch.
$AbrufSekunden = 10
# Windows loescht einen Dienst verzoegert: so lange warten, danach Abbruch (Setzung).
$LoeschSekunden = 15

function Get-KonfigText {
    param([string]$LauschName, [string]$SammelstellenAdresse)
    if ($LauschName -ne 'localhost' -and [string]::IsNullOrWhiteSpace($SammelstellenAdresse)) {
        throw 'SammelstellenAdresse fehlt: sie ist Pflicht, wenn LauschName nicht localhost ist.'
    }
    if ($LauschName -eq 'localhost' -and -not [string]::IsNullOrWhiteSpace($SammelstellenAdresse)) {
        throw 'LauschName fehlt: mit SammelstellenAdresse darf er nicht localhost sein.'
    }
    # Die Firewall nimmt auch Woerter wie Any an: nur eine einzelne IP-Adresse grenzt den Absender ein.
    $ip = $null
    if ($LauschName -ne 'localhost' -and -not [ipaddress]::TryParse($SammelstellenAdresse, [ref]$ip)) {
        throw "SammelstellenAdresse muss eine einzelne IP-Adresse sein: $SammelstellenAdresse"
    }
    $name = [System.Security.SecurityElement]::Escape($LauschName)
    @"
<?xml version="1.0" encoding="utf-8" ?>
<configuration>
  <appSettings>
    <add key="type" value="prometheus" />
    <add key="prometheus_host" value="$name" />
    <add key="prometheus_port" value="$Port" />
    <add key="/storage/enabled" value="false" />
    <add key="/network/enabled" value="false" />
  </appSettings>
</configuration>
"@
}

function Test-Pruefsumme {
    param([string]$Datei, [string]$Summe)
    $ist = (Get-FileHash -LiteralPath $Datei -Algorithm SHA256).Hash
    if ($ist -ne $Summe) {
        throw "Pruefsumme falsch fuer ${Datei}: erwartet $Summe, gefunden $ist"
    }
}

# Liefert die Namen der Werte, die fehlen oder nicht groesser 0 sind.
function Get-FehlendeWerte {
    param([string]$Text)
    $temperatur = $false
    $leistung = $false
    foreach ($zeile in ($Text -split "`n")) {
        if ($zeile -notmatch '^(ohm_cpu_celsius|ohm_cpu_watts)\{(.*)\}\s+(\S+)') { continue }
        $reihe = $Matches[1]
        $merkmale = $Matches[2]
        $wert = [double]::Parse($Matches[3], [Globalization.CultureInfo]::InvariantCulture)
        if (-not ($wert -gt 0)) { continue }
        # Dieselben Fuehler wie in der Ansicht ks_waerme_und_leistung.json.
        if ($reihe -eq 'ohm_cpu_celsius' -and $merkmale -match 'sensor="(Core \(Tctl/Tdie\)|Core \(Tctl\)|Core \(Tdie\)|CPU Package)"') { $temperatur = $true }
        if ($reihe -eq 'ohm_cpu_watts' -and $merkmale -match 'sensor="(Package|CPU Package)"') { $leistung = $true }
    }
    if (-not $temperatur) { 'CPU-Temperatur' }
    if (-not $leistung) { 'CPU-Leistung' }
}

function Get-PawnIoVersion {
    # Beide Ansichten lesen: ein alter Eintrag in der einen darf den neueren nicht verdecken.
    $hoechste = $null
    foreach ($ansicht in 'Registry32', 'Registry64') {
        $basis = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', $ansicht)
        $schluessel = $basis.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO')
        if ($null -eq $schluessel) { continue }
        $version = $null
        if ([version]::TryParse([string]$schluessel.GetValue('DisplayVersion'), [ref]$version)) {
            if ($null -eq $hoechste -or $version -gt $hoechste) { $hoechste = $version }
        }
    }
    $hoechste
}

function Install-PawnIoBeiBedarf {
    param([string]$Ordner)
    $version = Get-PawnIoVersion
    if ($version -and $version -ge $PawnIoMindestens) {
        Write-Output "PawnIO $version ist vorhanden."
        return
    }
    $setup = Join-Path $Ordner 'PawnIO_setup.exe'
    Invoke-WebRequest -UseBasicParsing -Uri $PawnIoAdresse -OutFile $setup
    Test-Pruefsumme -Datei $setup -Summe $PawnIoSumme
    $signatur = (Get-AuthenticodeSignature -LiteralPath $setup).Status
    if ($signatur -ne 'Valid') { throw "Signatur von PawnIO_setup.exe ist nicht gueltig: $signatur" }
    $lauf = Start-Process -FilePath $setup -ArgumentList '-install' -Wait -PassThru
    $version = Get-PawnIoVersion
    if (-not $version -or $version -lt $PawnIoMindestens) {
        throw "PawnIO wurde nicht installiert (Exit-Code $($lauf.ExitCode))."
    }
    Write-Output "PawnIO $version installiert."
}

# Programmpfad des eingetragenen Dienstes (PathName ohne Anfuehrungszeichen und Argumente).
function Get-DienstPfad {
    $eintrag = Get-CimInstance -ClassName Win32_Service -Filter "Name='$DienstName'"
    if ($eintrag.PathName -match '^\s*"?(.*?\.exe)') { return $Matches[1] }
    return [string]$eintrag.PathName
}

# Nur die eigene Regel: Name und Gruppe muessen stimmen.
function Remove-EigeneRegel {
    Get-NetFirewallRule -DisplayName $RegelName -ErrorAction SilentlyContinue |
        Where-Object { $_.Group -eq $RegelName } | Remove-NetFirewallRule
}

function Remove-DienstUndRegel {
    param([string]$Ordner)
    $fremd = $false
    if (Get-Service -Name $DienstName -ErrorAction SilentlyContinue) {
        $pfad = Get-DienstPfad
        $programm = Join-Path $Ordner 'OhmGraphite.exe'
        if ($pfad -ne $programm) {
            $fremd = $true
            Write-Output "Der Dienst $DienstName gehoert nicht zu dieser Einrichtung (Programm: $pfad) und bleibt unberuehrt."
        } elseif (Test-Path -LiteralPath $programm) {
            & $programm stop | Out-Host
            & $programm uninstall | Out-Host
        } else {
            & sc.exe stop $DienstName | Out-Host
            & sc.exe delete $DienstName | Out-Host
        }
    }
    Remove-EigeneRegel
    $ende = (Get-Date).AddSeconds($LoeschSekunden)
    while (-not $fremd -and (Get-Service -Name $DienstName -ErrorAction SilentlyContinue)) {
        if ((Get-Date) -ge $ende) {
            throw "Der Dienst $DienstName ist nach $LoeschSekunden s noch eingetragen: services.msc schliessen, dann einrichten.ps1 -Entfernen."
        }
        Start-Sleep -Seconds 1
    }
}

# Der beendete Dienst-Prozess gibt seine Dateien verzoegert frei: bis zum Ablauf erneut versuchen.
function Remove-Ordner {
    param([string]$Ordner)
    $ende = (Get-Date).AddSeconds($LoeschSekunden)
    while (Test-Path -LiteralPath $Ordner) {
        try {
            Remove-Item -LiteralPath $Ordner -Recurse -Force -ErrorAction Stop
        } catch {
            if ((Get-Date) -ge $ende) {
                throw "Ordner $Ordner nach $LoeschSekunden s nicht geloescht: $($_.Exception.Message)"
            }
            Start-Sleep -Seconds 1
        }
    }
}

function Wait-Fuehlerwerte {
    param([string]$Adresse)
    $ende = (Get-Date).AddSeconds($PruefSekunden)
    do {
        Start-Sleep -Seconds $TaktSekunden
        try {
            $text = (Invoke-WebRequest -UseBasicParsing -TimeoutSec $AbrufSekunden -Uri $Adresse).Content
            $fehlt = @(Get-FehlendeWerte -Text $text)
            if ($fehlt.Count -eq 0) { return }
            $grund = "Nicht groesser 0 geliefert: $($fehlt -join ', ')"
        } catch {
            # Jeder Lesefehler kann voruebergehend sein: merken und bis zum Ablauf erneut versuchen.
            $grund = "$Adresse nicht lesbar: $($_.Exception.Message)"
        }
        Write-Host "Warte auf Werte: $grund"
    } while ((Get-Date) -lt $ende)
    throw "Selbstpruefung nach $PruefSekunden s gescheitert. $grund"
}

function Invoke-Einrichtung {
    # Ein fremdes Paket faellt vor allem anderen auf, auch ohne Administrator-Rechte.
    if ($Paket -and -not $Entfernen) { Test-Pruefsumme -Datei $Paket -Summe $PaketSumme }
    $ordner = Join-Path $env:ProgramFiles 'KS-Sensoren'
    if (-not $Entfernen) {
        $konfig = Get-KonfigText -LauschName $LauschName -SammelstellenAdresse $SammelstellenAdresse
    }

    $ich = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $ich.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Administrator-Rechte fehlen: PowerShell "Als Administrator" starten.'
    }

    if ($Entfernen) {
        Remove-DienstUndRegel -Ordner $ordner
        Remove-Ordner -Ordner $ordner
        Write-Output 'Eigenes (Dienst, Firewall-Regel, Ordner) entfernt. PawnIO bleibt installiert.'
        return
    }

    if (Get-Service -Name $DienstName -ErrorAction SilentlyContinue) {
        $pfad = Get-DienstPfad
        if ($pfad -eq (Join-Path $ordner 'OhmGraphite.exe')) {
            throw "Der Dienst $DienstName ist schon vorhanden (Programm: $pfad): zuerst einrichten.ps1 -Entfernen."
        }
        throw "Der Dienst $DienstName ist schon vorhanden (Programm: $pfad). Er stammt nicht von diesem Skript und bleibt unberuehrt."
    }

    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    New-Item -ItemType Directory -Path $ordner -Force | Out-Null
    $archiv = Join-Path $ordner 'OhmGraphite.zip'
    if ($Paket) {
        Copy-Item -LiteralPath $Paket -Destination $archiv -Force
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri $PaketAdresse -OutFile $archiv
    }
    # Geprueft wird die Datei, die ausgepackt wird.
    Test-Pruefsumme -Datei $archiv -Summe $PaketSumme
    Expand-Archive -LiteralPath $archiv -DestinationPath $ordner -Force
    $programm = Join-Path $ordner 'OhmGraphite.exe'
    if (-not (Test-Path -LiteralPath $programm)) { throw "OhmGraphite.exe fehlt nach dem Auspacken in $ordner" }
    [IO.File]::WriteAllText("$programm.config", $konfig, (New-Object Text.UTF8Encoding $false))

    Install-PawnIoBeiBedarf -Ordner $ordner

    try {
        if ($LauschName -ne 'localhost') {
            Remove-EigeneRegel
            New-NetFirewallRule -DisplayName $RegelName -Group $RegelName -Direction Inbound -Protocol TCP -LocalPort $Port `
                -RemoteAddress $SammelstellenAdresse -Action Allow | Out-Null
        }
        & $programm install | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "OhmGraphite install: Exit-Code $LASTEXITCODE" }
        & $programm start | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "OhmGraphite start: Exit-Code $LASTEXITCODE" }
        # Nach jedem Absturz Neustart nach 60 s (Windows wiederholt die letzte Aktion), Zaehler-Ruecksetzung nach 1 Tag.
        & sc.exe failure $DienstName reset= 86400 actions= restart/60000/restart/60000/restart/60000 | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "sc.exe failure: Exit-Code $LASTEXITCODE" }
        Wait-Fuehlerwerte -Adresse "http://${LauschName}:$Port/metrics"
    } catch {
        $fehler = $_
        Write-Output "Einrichtung gescheitert, Dienst und Firewall-Regel werden entfernt. Grund: $($fehler.Exception.Message)"
        try {
            Remove-DienstUndRegel -Ordner $ordner
        } catch {
            Write-Warning "Aufraeumen unvollstaendig: $($_.Exception.Message)"
        }
        throw $fehler
    }
    Write-Output "Fertig: http://${LauschName}:$Port/metrics liefert CPU-Temperatur und CPU-Leistung."
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    try {
        # Vorgesehen und geprueft ist nur Windows PowerShell 5.1.
        if ($PSVersionTable.PSVersion.Major -gt 5) {
            throw 'Dieses Skript braucht Windows PowerShell 5.1: mit powershell statt pwsh starten.'
        }
        # Aus PowerShell 7 gestartet erbt 5.1 deren Modulpfad; Get-FileHash und andere Befehle fehlen dann.
        $env:PSModulePath = [Environment]::GetEnvironmentVariable('PSModulePath', 'Machine')
        Invoke-Einrichtung
    } catch {
        Write-Output "FEHLER: $($_.Exception.Message)"
        exit 1
    }
}
