# RV-5-W2 E2: Grundinstallation, danach KS samt eigener Python-Umgebung.
# notwendigkeit: muss. Keine Zeitgrenze, keine dauerhafte Umgebungs-Aenderung.
param(
    [string]$Soll = (Join-Path (Split-Path $PSScriptRoot -Parent) 'config\rechner_soll.json'),
    [string]$Winget = 'winget'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$WingetGenannt = $PSBoundParameters.ContainsKey('Winget')

# winget liefert HRESULT als vorzeichenbehafteten Int32, auch unter PS 5.1.
$KEIN_TREFFER = [int]0x8A150014
$APPINSTALLER_CLI_ERROR_NO_APPLICABLE_INSTALLER = [int]0x8A150010
$SCHON_DA = [int]0x8A150061
$APPINSTALLER_CLI_ERROR_INSTALL_CANCELLED_BY_USER = [int]0x8A15010C
$APPINSTALLER_CLI_ERROR_SHELLEXEC_INSTALL_FAILED = [int]0x8A150006
$ERROR_CANCELLED = [int]0x800704C7
# microsoft/winget-cli v1.30.320, doc/windows/package-manager/winget/returnCodes.md:173-175.
$APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_TO_FINISH = [int]0x8A150109
$APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_FOR_INSTALL = [int]0x8A15010A
$APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_INITIATED = [int]0x8A15010B
$NeustartExits = @($APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_TO_FINISH,
    $APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_FOR_INSTALL,
    $APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_INITIATED)
$AbbruchExits = @($APPINSTALLER_CLI_ERROR_INSTALL_CANCELLED_BY_USER,
    $APPINSTALLER_CLI_ERROR_SHELLEXEC_INSTALL_FAILED, $ERROR_CANCELLED)

# E0b erster Teil: Git fragt; die anderen ohne Abfrage (vorlaeufig).
# Die Tabelle ist eine Nachpruef-Regel, keine zweite Installations-Liste.
$Regeln = @{
    'Git.Git' = @{Befehl='git'; Argumente=@('--version'); Einstufung='Abfrage'}
    'GitHub.cli' = @{Befehl='gh'; Argumente=@('--version'); Einstufung='keine Abfrage'}
    'Gitleaks.Gitleaks' = @{Befehl='gitleaks'; Argumente=@('version'); Einstufung='keine Abfrage'}
    'Anthropic.ClaudeCode' = @{Befehl='claude'; Argumente=@('--version'); Einstufung='keine Abfrage'}
    'Python.Python.3.12' = @{Befehl=$null; Argumente=@(); Einstufung='keine Abfrage'}
}

function Format-Exit([object]$Code) {
    if ($null -eq $Code) { return '-' }
    return ('{0} (0x{1:X8})' -f [int]$Code, [int]$Code)
}

function Get-KSNeustartOrt {
    if ($env:KS_SYSTEM_ORT) {
        return ("`nIm neuen Fenster vorher (PowerShell):`n`$env:KS_SYSTEM_ORT = '" + [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($env:KS_SYSTEM_ORT) + "'`n")
    }
    return ''
}

function Update-ProzessPfad {
    # Windows-Umgebung aus der Registry neu lesen; HKCU\Environment kann fehlen.
    # Nur diese Systemgrenze ist optional, andere Lesefehler bleiben Fehler.
    $Maschine = Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment' -ErrorAction Stop
    $Benutzer = $null
    try {
        $Benutzer = Get-ItemProperty -LiteralPath 'HKCU:\Environment' -ErrorAction Stop
    } catch [System.Management.Automation.ItemNotFoundException] {
        $Benutzer = $null
    }
    $Teile = @($env:Path)
    foreach ($Eintrag in @($Maschine, $Benutzer)) {
        if ($null -ne $Eintrag -and $null -ne $Eintrag.PSObject.Properties['Path']) {
            $Teile += [Environment]::ExpandEnvironmentVariables([string]$Eintrag.Path)
        }
    }
    if ($env:LOCALAPPDATA) {
        $Teile += Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'
    }
    # Fenster zuerst; auch schon geerbte Dubletten nur einmal behalten.
    $Gesehen = @{}
    $Eindeutig = foreach ($Teil in $Teile) {
        foreach ($Pfad in ($Teil -split ';')) {
            $Schluessel = $Pfad.TrimEnd('\').ToUpperInvariant()
            if (-not $Gesehen.ContainsKey($Schluessel)) {
                $Gesehen[$Schluessel] = $true
                $Pfad
            }
        }
    }
    $env:Path = $Eindeutig -join ';'
}

function Invoke-Installation([string]$Id) {
    # Gemeinsame E3-Versuchsregel auch fuer Python; keine Probe in dieser Funktion.
    $Ergebnis = @{Erster=$null; Zweiter=$null; Status='fehler'; Hinweis=''; Fehler=''}
    if ($Regeln[$Id].Einstufung -eq 'Abfrage') {
        Write-Host 'Windows kann gleich nach dem Administrator fragen. Bei Nein bleibt das Programm weg; der Rest laeuft weiter.'
    }
    if ($Id -eq 'Python.Python.3.12') {
        Write-Host 'Python oeffnet ein eigenes englisches Fenster. Es kann rund 20 Minuten dauern. Bitte das Fenster offen lassen und nicht abbrechen.'
    }
    try {
        $Basis = @('install', '--id', $Id, '--exact', '--source', 'winget', '--no-upgrade')
        $Zustimmung = @('--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')
        $Argumente = $Basis + @('--scope', 'user') + $Zustimmung
        & $WingetPfad @Argumente
        $Ergebnis.Erster = $LASTEXITCODE
        $Letzter = $Ergebnis.Erster
        if ($Letzter -ne 0 -and $Letzter -ne $SCHON_DA -and $Letzter -notin $AbbruchExits -and $Letzter -notin $NeustartExits) {
            Write-Host ("${Id}: zweiter Versuch ohne Beschraenkung auf dieses Konto; erster Exit: " + (Format-Exit $Letzter))
            $Argumente = $Basis + $Zustimmung
            & $WingetPfad @Argumente
            $Ergebnis.Zweiter = $LASTEXITCODE
            $Letzter = $Ergebnis.Zweiter
        }
        if ($Letzter -eq $APPINSTALLER_CLI_ERROR_SHELLEXEC_INSTALL_FAILED) {
            throw 'Installer gescheitert oder Administrator-Abfrage abgebrochen'
        }
        if ($Letzter -in @($APPINSTALLER_CLI_ERROR_INSTALL_CANCELLED_BY_USER, $ERROR_CANCELLED)) {
            throw 'Administrator-Abfrage abgelehnt'
        }
        if ($Letzter -eq $APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_FOR_INSTALL) {
            throw ('Installation fehlgeschlagen. Neustart zuerst; nach dem Neustart den Befehl noch einmal starten.' + (Get-KSNeustartOrt))
        }
        if ($Letzter -in $NeustartExits) {
            $Ergebnis.Status = 'installiert, Neustart noetig'
            $Ergebnis.Hinweis = 'Neustart noetig; falls die Start-Pruefung scheitert, nach dem Neustart den Befehl noch einmal starten.' + (Get-KSNeustartOrt)
            if ($Letzter -eq $APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_INITIATED) {
                $Ergebnis.Hinweis = 'Neustart wurde eingeleitet. ' + $Ergebnis.Hinweis
            }
        }
        elseif ($Letzter -eq 0) { $Ergebnis.Status = 'installiert' }
        elseif ($Letzter -eq $SCHON_DA) { $Ergebnis.Status = 'vorhanden'; $Ergebnis.Hinweis = 'schon da' }
        else { throw 'Installation gescheitert; siehe Exit beider Versuche' }
    } catch { $Ergebnis.Fehler = $_.Exception.Message }
    # Kein return: Zuweisung/Bedingung am Aufrufer wuerde native Ausgabe abfangen.
    $script:InstallationsErgebnis = $Ergebnis
}

$script:KonsolenHinweisGemeldet = $false
function Invoke-NativeUtf8([string]$Programm, [string[]]$Argumente, [switch]$FehlerLesen) {
    $KodierungVorher = [Console]::OutputEncoding
    $Vorher = $ErrorActionPreference
    $OhneKonsole = $false
    try {
        try {
            [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        } catch [System.IO.IOException] {
            # Win32 ERROR_INVALID_HANDLE (6): ISE/Fernsitzung ohne Konsole.
            if ($_.Exception.HResult -ne -2147024890) { throw }
            $OhneKonsole = $true
            if (-not $script:KonsolenHinweisGemeldet) {
                Write-Host 'Keine Konsole: Konsolen-Kodierung kann nicht umgestellt werden; Einrichtung laeuft weiter.'
                $script:KonsolenHinweisGemeldet = $true
            }
        }
        if ($OhneKonsole) {
            # Ohne Konsole kann PS 5.1 seinen nativen UTF-8-Leser nicht umstellen.
            # An dieser OS-Grenze die Leitungen explizit mit UTF-8 lesen.
            $Start = [System.Diagnostics.ProcessStartInfo]::new()
            $Start.UseShellExecute = $false
            # Gelesene Aufrufe brauchen kein kurzlebiges neues Konsolenfenster.
            $Start.CreateNoWindow = $true
            $Start.RedirectStandardOutput = $true
            $Start.RedirectStandardError = [bool]$FehlerLesen
            $Start.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
            if ($FehlerLesen) { $Start.StandardErrorEncoding = $Start.StandardOutputEncoding }
            $Worte = @($Programm) + $Argumente
            $Zitiert = @($Worte | ForEach-Object {
                '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
            })
            if ([System.IO.Path]::GetExtension($Programm) -in @('.cmd', '.bat')) {
                $Start.FileName = $env:ComSpec
                $Start.Arguments = '/d /s /c "' + ($Zitiert -join ' ') + '"'
            } else {
                $Start.FileName = $Programm
                $Start.Arguments = ($Zitiert | Select-Object -Skip 1) -join ' '
            }
            $Prozess = [System.Diagnostics.Process]::new()
            $Prozess.StartInfo = $Start
            try {
                if (-not $Prozess.Start()) { throw 'Nativer Prozess startet nicht' }
                if ($FehlerLesen) { $Stderr = $Prozess.StandardError.ReadToEndAsync() }
                $Text = $Prozess.StandardOutput.ReadToEnd()
                $Prozess.WaitForExit()
                $Ausgabe = @($Text)
                if ($FehlerLesen -and $Stderr.Result) {
                    $Ausgabe += [System.Management.Automation.ErrorRecord]::new(
                        [System.Exception]::new($Stderr.Result), 'NativeStderr',
                        [System.Management.Automation.ErrorCategory]::NotSpecified, $Programm)
                }
                return @{Ausgabe=$Ausgabe; Code=$Prozess.ExitCode}
            } finally { $Prozess.Dispose() }
        }
        if ($FehlerLesen) {
            # PS 5.1: umgeleitetes natives stderr ist ein ErrorRecord, kein Abbruch.
            $ErrorActionPreference = 'Continue'
            $Ausgabe = @(& $Programm @Argumente 2>&1)
        } else {
            $Ausgabe = @(& $Programm @Argumente)
        }
        return @{Ausgabe=$Ausgabe; Code=$LASTEXITCODE}
    } finally {
        $ErrorActionPreference = $Vorher
        try {
            # Auch ein gescheiterter Setter kann den .NET-Encoding-Cache aendern.
            [Console]::OutputEncoding = $KodierungVorher
        } catch [System.IO.IOException] {
            if (-not $OhneKonsole -or $_.Exception.HResult -ne -2147024890) { throw }
        }
    }
}

# E2: Nur die Systemgrenzen laden/registrieren/reparieren, nie Vorhandenes ersetzen.
function Find-Winget {
    try {
        return (Get-Command -Name winget -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    } catch [System.Management.Automation.CommandNotFoundException] { return $null }
}

function Assert-WingetDesktop {
    if ($PSVersionTable.PSEdition -eq 'Core') {
        $script:WingetHaltRat = 'core'
        $Start = "powershell -NoProfile -ExecutionPolicy Bypass -File '" +
            [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($PSCommandPath) + "' -Soll '" +
            [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($Soll) + "'"
        throw ("Registrieren und Reparatur brauchen Windows PowerShell 5.1. Diesen Befehl neu starten:`n" + $Start)
    }
}

function Import-WingetWerkzeug([bool]$FallA) {
    # Vorhandensein reicht: niemals einen Token-Wert lesen oder veraendern.
    $Gesetzt = @(foreach ($Name in @('GH_TOKEN', 'GITHUB_TOKEN')) {
        if (Test-Path -LiteralPath ('Env:' + $Name)) { $Name }
    })
    if ($Gesetzt.Count -gt 0) {
        $script:WingetHaltRat = 'token'
        $Rat = @($Gesetzt | ForEach-Object { 'Remove-Item Env:' + $_ }) -join "`n"
        throw ('Reparatur nicht gestartet: ' + ($Gesetzt -join ', ') +
            " vorhanden. Den Befehl in einem Fenster ohne diese Variablen neu starten. Nur fuer dieses Fenster entfernen:`n" + $Rat)
    }
    Write-Host ('Ein Werkzeug von Microsoft wird geladen, weil winget ' + $(if ($FallA) { 'fehlt.' } else { 'nichts findet.' }))
    $ProgressPreference = 'SilentlyContinue'
    $script:WingetSchritt = 'Modul laden'
    $Ordner = Join-Path $env:TEMP ('ks-winget-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $Ordner -ErrorAction Stop | Out-Null
    Write-Host ("Werkzeug-Ordner bleibt stehen: $Ordner")
    $Zip = Join-Path $Ordner 'modul.zip'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://www.powershellgallery.com/api/v2/package/Microsoft.WinGet.Client/1.30.320' -OutFile $Zip -ErrorAction Stop
    $script:WingetSchritt = 'Modul Pruefsumme'
    $Hash = Get-FileHash -LiteralPath $Zip -Algorithm SHA512 -ErrorAction Stop
    if ($Hash.Hash -cne 'DD22BB5834D4BAC15DAD00C678B005126B3A1A50E2B3C5662C9ADDC117FFA6774D3CE9F6FF312031C64A65DC5F9A85D047EA6F3F6BD0F88FF42874D940DCC36B') {
        throw 'Pruefsumme weicht ab'
    }
    $script:WingetSchritt = 'Modul entpacken'
    $Modul = Join-Path $Ordner 'modul'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($Zip, $Modul)
    $script:WingetSchritt = 'Modul Signatur'
    foreach ($Datei in @('Microsoft.WinGet.Client.psd1', 'net48\Microsoft.WinGet.Client.Cmdlets.dll',
        'net48\DirectDependencies\Microsoft.WinGet.Client.Engine.dll', 'net48\SharedDependencies\Microsoft.WinGet.SharedLib.dll')) {
        $Signatur = Get-AuthenticodeSignature -LiteralPath (Join-Path $Modul $Datei) -ErrorAction Stop
        if ($Signatur.Status -ne 'Valid' -or $null -eq $Signatur.SignerCertificate -or
            ($Signatur.SignerCertificate.Subject -split ',\s*')[0] -cne 'CN=Microsoft Corporation') {
            throw ("Signatur nicht erwartet: $Datei")
        }
    }
    $script:WingetSchritt = 'Modul importieren'
    Import-Module (Join-Path $Modul 'Microsoft.WinGet.Client.psd1') -Global -ErrorAction Stop
}

function Repair-Winget([bool]$FallA) {
    Assert-WingetDesktop
    Import-WingetWerkzeug -FallA $FallA
    $script:WingetSchritt = 'winget reparieren'
    if ($FallA) { Repair-WinGetPackageManager -Version v1.30.320 -ErrorAction Stop }
    else { Repair-WinGetPackageManager -ErrorAction Stop }
    $script:WingetSchritt = 'winget nach Reparatur suchen'
    Update-ProzessPfad
    $script:WingetPfad = Find-Winget
    if (-not $script:WingetPfad) { throw 'winget fehlt nach Reparatur weiterhin' }
    $script:WingetSchritt = 'Herausgeber nach Reparatur'
    $script:WingetHaltRat = 'herausgeber'
    foreach ($Name in @('Microsoft.DesktopAppInstaller', 'Microsoft.Winget.Source')) {
        $script:WingetPruefPaket = $Name
        $Pakete = @(Get-AppxPackage -Name $Name -ErrorAction Stop)
        if ($Pakete.Count -ne 1 -or ($Pakete[0].Publisher -split ',\s*')[0] -cne 'CN=Microsoft Corporation') {
            throw ("Herausgeber nicht erwartet oder Paket fehlt: $Name")
        }
    }
    $script:WingetHaltRat = 'alias'
}

function Get-WingetSuche {
    try {
        $Ergebnis = Invoke-NativeUtf8 -Programm $script:WingetPfad -Argumente @('search', '--id', 'Git.Git',
            '--exact', '--source', 'winget', '--accept-source-agreements', '--disable-interactivity')
        return @{Code=$Ergebnis.Code; Fehler=''}
    } catch { return @{Code=$null; Fehler=$_.Exception.Message} }
}

function Write-WingetSuchHinweis($Suche) {
    if ($Suche.Fehler) { Write-Host ('winget search: ' + $Suche.Fehler + '; Programm-Pruefung laeuft weiter.') }
    elseif ($Suche.Code -ne 0) { Write-Host ('winget search: ' + (Format-Exit $Suche.Code) + '; Programm-Pruefung laeuft weiter.') }
}

function Initialize-Winget {
    $script:WingetHaltRat = 'alias'
    $script:WingetFallA = $false
    $script:WingetSchritt = 'winget suchen'
    $Repariert = $false
    if (-not $WingetGenannt) {
        # Z1: vorhandenes winget zuerst; nur den Prozess-Pfad ergaenzen.
        $script:WingetPfad = Find-Winget
        if (-not $script:WingetPfad) {
            $WindowsApps = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps'
            $env:Path += ';' + $WindowsApps
            $script:WingetPfad = Find-Winget
        }
        if (-not $script:WingetPfad) {
            Assert-WingetDesktop
            # Z2: ein Registrierungsversuch, noch kein Download.
            $script:WingetSchritt = 'winget registrieren'
            Write-Host 'winget wird fuer dieses Konto angemeldet.'
            $RegistrierFehler = ''
            try {
                Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe -ErrorAction Stop
            } catch { $RegistrierFehler = $_.Exception.Message }
            $script:WingetPfad = Find-Winget
            if ($RegistrierFehler) { Write-Host ('Hinweis: ' + $RegistrierFehler) }
            if ($RegistrierFehler -and -not $script:WingetPfad) {
                # Z3 nur ohne winget und bei fehlerfreier leerer Abfrage; sonst Z4.
                $script:WingetSchritt = 'App-Installer abfragen'
                try { $Pakete = @(Get-AppxPackage -Name Microsoft.DesktopAppInstaller -ErrorAction Stop) }
                catch { throw ($RegistrierFehler + '; Paket-Abfrage: ' + $_.Exception.Message) }
                if ($Pakete.Count -ne 0) { throw ($RegistrierFehler + '; App-Installer ist vorhanden') }
                $script:WingetFallA = $true
                Repair-Winget -FallA $true
                $Repariert = $true
            } elseif (-not $script:WingetPfad) {
                # Z4: Registrieren gelang, aber Alias startet nicht; nie ersetzen.
                throw 'Registrieren beendet, aber winget nicht zu finden'
            }
        }
    }
    $script:WingetSchritt = 'winget search'
    $Suche = Get-WingetSuche
    if ($Suche.Code -eq [int]0x8A15000F -and -not $WingetGenannt) {
        if ($Repariert) { throw ('winget search nach Reparatur: ' + (Format-Exit $Suche.Code)) }
        # Fall B: eine startende Fassung ist Voraussetzung, sonst wuerde das Modul sie ersetzen.
        $script:WingetSchritt = 'winget --version vor Reparatur'
        $Version = Invoke-NativeUtf8 -Programm $script:WingetPfad -Argumente @('--version')
        if ($Version.Code -ne 0) { throw ('winget --version: ' + (Format-Exit $Version.Code)) }
        Repair-Winget -FallA $false
        $script:WingetSchritt = 'winget search nach Reparatur'
        $Suche = Get-WingetSuche
        if ($Suche.Code -eq [int]0x8A15000F) { throw ('winget search nach Reparatur: ' + (Format-Exit $Suche.Code)) }
    }
    # Auch Z0 und nicht startende Suchaufrufe: melden, Programme entscheiden einzeln.
    Write-WingetSuchHinweis $Suche
}

function Test-Python {
    $Befunde = @()
    foreach ($Wurzel in @('HKCU:', 'HKLM:')) {
        $Schluessel = $Wurzel + '\Software\Python\PythonCore\3.12\InstallPath'
        try {
            $Eintrag = Get-ItemProperty -LiteralPath $Schluessel -ErrorAction Stop
        } catch [System.Management.Automation.ItemNotFoundException] {
            $Befunde += "$Schluessel fehlt"
            continue
        }
        $Kandidaten = @()
        if ($null -ne $Eintrag.PSObject.Properties['ExecutablePath'] -and $Eintrag.ExecutablePath) {
            $Kandidaten += [string]$Eintrag.ExecutablePath
        }
        if ($null -ne $Eintrag.PSObject.Properties['(default)'] -and $Eintrag.'(default)') {
            $Kandidaten += Join-Path ([string]$Eintrag.'(default)') 'python.exe'
        }
        foreach ($Pfad in $Kandidaten) {
            if ($Pfad -match '(?i)(^|[\\/])WindowsApps([\\/]|$)') {
                $Befunde += "$Pfad ist Store-Platzhalter"
                continue
            }
            if (-not (Test-Path -LiteralPath $Pfad -PathType Leaf)) {
                $Befunde += "$Pfad fehlt"
                continue
            }
            try {
                # PS 5.1: umgeleitetes natives stderr ist ein ErrorRecord, kein Abbruch.
                Write-Host 'Python-Probe: Version und Module werden gelesen (keine direkte Versionsausgabe).'
                $Ergebnis = Invoke-NativeUtf8 -Programm $Pfad -Argumente @('-X', 'utf8', '-c',
                    'import sys; import venv, ensurepip; print(sys.version.split()[0]); sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)') -FehlerLesen
                $Ausgabe = $Ergebnis.Ausgabe
                $Code = $Ergebnis.Code
                $Text = ($Ausgabe | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }) -join "`n"
                $Fehlertext = ($Ausgabe | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] }) -join "`n"
                if ($Code -eq 0 -and $Text -match '(?m)^3\.12\.\d+(?:\s|$)') {
                    return @{Laeuft=$true; Befund="$Pfad startet: $Text"; Pfad=$Pfad}
                }
                $Befunde += "${Pfad}: Exit $(Format-Exit $Code), Ausgabe: $Text; stderr: $Fehlertext"
            } catch { $Befunde += "${Pfad}: $($_.Exception.Message)" }
        }
    }
    return @{Laeuft=$false; Befund=('kein startender Python 3.12; ' + ($Befunde -join '; '))}
}

function Get-PythonProtokoll {
    # winget-Ort: rv5_stufe0/roh/a2_lauf2/winget/; TEMP auch fuer Teilpakete.
    $Ordner = @()
    $Hinweise = @()
    if ($env:LOCALAPPDATA) {
        $Ordner += Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\LocalState\DiagOutputDir'
    } else { $Hinweise += 'LOCALAPPDATA fehlt' }
    if ($env:TEMP) { $Ordner += $env:TEMP } else { $Hinweise += 'TEMP fehlt' }
    $Fund = 'kein Python-Installer-Protokoll gefunden'
    foreach ($Ort in $Ordner) {
        $SuchFehler = @()
        $Protokoll = $null
        try {
            if (-not (Test-Path -LiteralPath $Ort -PathType Container -ErrorAction Stop)) { continue }
            # Unlesbare Unterordner melden, lesbare Treffer trotzdem auswerten.
            $Protokoll = Get-ChildItem -LiteralPath $Ort -Filter 'Python.Python.3.12*.log' -File -Recurse -ErrorAction Continue -ErrorVariable SuchFehler 2>$null |
                Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
        } catch { $Hinweise += "${Ort}: $($_.Exception.Message)" }
        foreach ($Fehler in $SuchFehler) { $Hinweise += "${Ort}: $Fehler" }
        if ($null -ne $Protokoll) { $Fund = $Protokoll.FullName; break }
    }
    if ($Hinweise.Count -gt 0) { $Fund += ' | Protokoll-Suche Hinweise: ' + ($Hinweise -join '; ') }
    return $Fund
}

function Invoke-Python {
    $Installation = @{Erster=$null; Zweiter=$null; Status='vorhanden'; Hinweis=''; Fehler=''}
    $Status = 'fehler'
    $Hinweis = ''
    $Probe = @{Laeuft=$false; Befund='nicht ausgefuehrt'}
    try {
        $Probe = Test-Python
        if (-not $Probe.Laeuft) {
            Invoke-Installation 'Python.Python.3.12'
            $Installation = $script:InstallationsErgebnis
            # Nach jedem Installations-Ausgang neu pruefen, auch bei Ablehnung.
            $Probe = Test-Python
            if ($Installation.Fehler) { throw $Installation.Fehler }
            if (-not $Probe.Laeuft) { throw 'Python startet nach der Installation nicht erfolgreich' }
        }
        $Status = $Installation.Status
        $Hinweis = $Installation.Hinweis
    } catch { $Hinweis = $_.Exception.Message + ' ' + $Installation.Hinweis }
    if ($Hinweis.Trim()) { $Hinweis += ' | ' } else { $Hinweis = '' }
    $Hinweis += 'Probe: ' + $Probe.Befund
    if ($Status -eq 'fehler') { $Hinweis += ' | Protokoll: ' + (Get-PythonProtokoll) }
    Write-Host ("Python.Python.3.12 | $Status | Versuch 1: $(Format-Exit $Installation.Erster); Versuch 2: $(Format-Exit $Installation.Zweiter) | $Hinweis")
    $script:SchrittErfolgreich = ($Status -ne 'fehler')
    if ($script:SchrittErfolgreich) { $script:PythonPfad = $Probe.Pfad }
}

function Invoke-Programm([string]$Id) {
    $Erster = $null
    $Zweiter = $null
    $Liste = $null
    $ListenFehler = $false
    $NeustartHinweis = ''
    $Status = 'fehler'
    $Hinweis = ''
    try {
        $Ergebnis = Invoke-NativeUtf8 -Programm $WingetPfad -Argumente @('list', '--id', $Id,
            '--exact', '--source', 'winget', '--accept-source-agreements', '--disable-interactivity')
        $Ausgabe = $Ergebnis.Ausgabe
        $Liste = $Ergebnis.Code
        if ($Liste -eq 0) {
            # Die ID muss eine eigene Spalte sein, nicht Teil eines Namens.
            $Muster = '(?im)(?:^|\s)' + [regex]::Escape($Id) + '(?:\s|$)'
            if (($Ausgabe -join "`n") -notmatch $Muster) {
                $ListenFehler = $true
                throw 'winget list meldet Erfolg, aber keine passende ID-Spalte'
            }
            $Status = 'vorhanden'
            $Hinweis = 'schon da'
        } elseif ($Liste -eq $KEIN_TREFFER) {
            Invoke-Installation $Id
            $Installation = $script:InstallationsErgebnis
            $Erster = $Installation.Erster
            $Zweiter = $Installation.Zweiter
            if ($Installation.Fehler) { throw $Installation.Fehler }
            $Status = $Installation.Status
            $Hinweis = $Installation.Hinweis
            if ($Installation.Status -eq 'installiert, Neustart noetig') { $NeustartHinweis = $Installation.Hinweis }
        } else {
            $ListenFehler = $true
            throw 'winget list fehlgeschlagen; es wird nichts installiert'
        }
        Update-ProzessPfad
        $Regel = $Regeln[$Id]
        $Programm = Get-Command -Name $Regel.Befehl -CommandType Application -ErrorAction Stop | Select-Object -First 1
        $ProbeArgumente = $Regel.Argumente
        Write-Host ("Probe: " + $Regel.Befehl + ' startet')
        & $Programm.Source @ProbeArgumente
        if ($LASTEXITCODE -ne 0) { throw 'Programm startet nicht erfolgreich' }
        if ($Id -eq 'Git.Git') { $script:GitPfad = $Programm.Source }
    } catch [System.Management.Automation.CommandNotFoundException] {
        $Status = 'fehler'
        $Hinweis = 'Programm startet nicht: Befehl nicht gefunden'
        if ($NeustartHinweis) { $Hinweis += ' | ' + $NeustartHinweis }
    } catch {
        $Status = 'fehler'
        $Hinweis = $_.Exception.Message
        if ($NeustartHinweis) { $Hinweis += ' | ' + $NeustartHinweis }
    }
    $Exits = "Versuch 1: $(Format-Exit $Erster); Versuch 2: $(Format-Exit $Zweiter)"
    if ($ListenFehler) { $Exits += "; list: $(Format-Exit $Liste)" }
    $Zeile = "$Id | $Status | $Exits"
    if ($Hinweis.Trim()) { $Zeile += ' | ' + $Hinweis }
    Write-Host $Zeile
    $script:SchrittErfolgreich = ($Status -ne 'fehler')
}

function Test-KSKopieDateien([string]$Ziel, [switch]$QuellePruefen) {
    $Problem = if ($QuellePruefen) { "Kopie unvollstaendig: $Ziel" } else { "Ziel belegt, aber keine KS-Kopie: $Ziel" }
    $Rat = if ($QuellePruefen) { '' } else { '. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen' }
    if (-not (Test-Path -LiteralPath (Join-Path $Ziel '.git'))) {
        throw "$Problem (.git fehlt)$Rat"
    }
    foreach ($Name in @('integrity_check.py', 'requirements-adapter.txt')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Ziel $Name) -PathType Leaf)) {
            throw "$Problem ($Name fehlt)$Rat"
        }
    }
}

function Invoke-KSNative([string]$Programm, [string[]]$Argumente, [switch]$OhneStdout) {
    # PS5.1-Hosts duerfen stderr als ErrorRecord liefern: nur der Exit entscheidet.
    $Vorher = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        # Ein nicht gestartetes Programm darf keinen alten Erfolgs-Exit erben.
        $global:LASTEXITCODE = $null
        if ($OhneStdout) { & $Programm @Argumente | Out-Null }
        else { & $Programm @Argumente }
        $script:KSNativeCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $Vorher }
}

function Test-KSZielVerknuepfung([string]$Ziel) {
    try {
        $Eintrag = Get-Item -LiteralPath $Ziel -Force -ErrorAction Stop
    } catch [System.Management.Automation.ItemNotFoundException] {
        return
    }
    # Cloud-Ordner sind ebenfalls ReparsePoints, aber keine Verknuepfungen.
    if ($Eintrag.LinkType -in @('Junction', 'SymbolicLink')) {
        throw "Ziel ist eine Verknuepfung: $Ziel; bleibt unveraendert. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen"
    }
}

function Test-KSKopie([string]$Ziel, [string]$Git, [switch]$QuellePruefen) {
    Test-KSKopieDateien $Ziel -QuellePruefen:$QuellePruefen
    # Arbeitsordner, nicht dessen .git: Ausnahme nur fuer diesen Aufruf.
    $ZielGit = $Ziel.Replace('\', '/')
    $GitVerzeichnis = (Join-Path $Ziel '.git').Replace('\', '/')
    # ~0 verlangt ein lesbares Commit-Objekt, ohne cmd-Sonderzeichen ^.
    Invoke-KSNative -Programm $Git -Argumente @('-c', "safe.directory=$ZielGit", '-C', $Ziel, "--git-dir=$GitVerzeichnis", 'cat-file', '-e', 'HEAD~0') -OhneStdout
    if ($script:KSNativeCode -ne 0) {
        if ($QuellePruefen) { throw "Kopie unvollstaendig: git HEAD, Exit $script:KSNativeCode" }
        throw "Ziel ist keine gueltige KS-Kopie: git HEAD, Exit $script:KSNativeCode. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen"
    }
}

function Get-KSLaufwerkTyp([string]$Pfad) {
    return [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Pfad)).DriveType
}

function Test-KSUmgebung([string]$Umgebung) {
    if (Test-Path -LiteralPath $Umgebung) {
        if ((Test-Path -LiteralPath $Umgebung -PathType Container) -and
            @(Get-ChildItem -LiteralPath $Umgebung -Force).Count -eq 0) { return }
        $Cfg = Join-Path $Umgebung 'pyvenv.cfg'
        if (-not (Test-Path -LiteralPath $Cfg -PathType Leaf)) {
            throw "Fremde Umgebung: $Cfg fehlt; Ordner $Umgebung pruefen und, wenn nicht gebraucht, selbst entfernen; nichts geaendert"
        }
        $Zeilen = @(Get-Content -LiteralPath $Cfg -Encoding UTF8)
        if (@($Zeilen | Where-Object { $_ -cmatch "^prompt = 'ks-bau-system'$" }).Count -ne 1) {
            throw "Fremde Umgebung ohne KS-Kennung: Ordner $Umgebung pruefen und, wenn nicht gebraucht, selbst entfernen; nichts geaendert"
        }
    }
}

function Test-KSUmgebungVollstaendig([string]$Umgebung) {
    $script:KSUmgebungVollstaendig = $false
    $Python = Join-Path $Umgebung 'Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { return }
    try {
        Invoke-KSNative -Programm $Python -Argumente @('-c', 'import sys; sys.exit(0)')
        if ($script:KSNativeCode -ne 0) { return }
        Invoke-KSNative -Programm $Python -Argumente @('-m', 'pip', '--version')
        if ($script:KSNativeCode -ne 0) { return }
    } catch [System.Management.Automation.ApplicationFailedException] {
        Write-Host ("Umgebungs-Python startet nicht: " + $_.Exception.Message)
        return
    }
    $script:KSUmgebungVollstaendig = Test-Path -LiteralPath (Join-Path $Umgebung 'Scripts\Activate.ps1') -PathType Leaf
}

function Invoke-KS {
    $script:SchrittErfolgreich = $false
    if (-not $GanzeKopie) {
        Write-Host 'KS NICHT abgelegt: nur der Auszug, ganze Kopie noetig. Exit 0 heisst hier nur: Programme da.'
        $script:SchrittErfolgreich = $true
        return
    }
    Write-Host "KS: Quelle $Quelle | Ort $Ort. Fuer einen anderen Ort vorher KS_SYSTEM_ORT setzen; nichts wird dauerhaft gesetzt."
    if (-not (Test-Path -LiteralPath (Join-Path $Quelle '.git'))) {
        Write-Host 'KS | fehler | der git-Ordner fehlt'
        return
    }
    if (-not $script:GitPfad) {
        # winget kann scheitern, obwohl Git unabhaengig davon schon startet.
        try {
            Update-ProzessPfad
            $Git = (Get-Command -Name git -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
            Write-Host 'KS-Probe: Git aus dem Pfad startet; winget-Fehler bleibt bestehen.'
            Invoke-KSNative -Programm $Git -Argumente @('--version')
            if ($script:KSNativeCode -eq 0) { $script:GitPfad = $Git }
            else { Write-Host ("KS-Git-Probe: Exit $script:KSNativeCode") }
        } catch [System.Management.Automation.CommandNotFoundException] {
            Write-Host 'KS-Git-Probe fehlgeschlagen: Befehl nicht gefunden'
        } catch { Write-Host ('KS-Git-Probe fehlgeschlagen: ' + $_.Exception.Message) }
    }
    if (-not $script:GitPfad -or -not $script:PythonPfad) {
        Write-Host 'KS | uebersprungen | Git oder Python nicht erfolgreich; kein Klon'
        return
    }
    $Schritt = 'Ziel pruefen'
    try {
        # Vor dem Schreiben erneut pruefen: ein zwischenzeitlich belegtes Ziel bleibt stehen.
        Test-KSUmgebung $Umgebung
        Test-KSZielVerknuepfung $Ziel
        if (Test-Path -LiteralPath $Ort -PathType Container) {
            foreach ($Rest in @(Get-ChildItem -LiteralPath $Ort -Force -Filter 'KSneu-*')) {
                Write-Host ("Unfertiger Klon bleibt stehen: " + $Rest.FullName + '; nach Pruefung selbst entfernen moeglich.')
            }
        }
        $Klon = $true
        if (Test-Path -LiteralPath $Ziel) {
            if (-not (Test-Path -LiteralPath $Ziel -PathType Container)) { throw 'Ziel ist kein Ordner. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen' }
            if (@(Get-ChildItem -LiteralPath $Ziel -Force).Count -gt 0) {
                Test-KSKopie $Ziel $script:GitPfad
                $Klon = $false
                Write-Host 'KS-Kopie schon da; keine Dateien oder Commits werden ueberschrieben.'
            }
        }
        if ($Klon) {
            $Schritt = 'git clone'
            # Genau die Quelle des gestarteten Skripts; Zusatz nur fuer diesen Aufruf.
            $QuelleGit = $Quelle.Replace('\', '/')
            # Git clone kuerzt X:/ intern zu X: (remote-X); X:/. bleibt absolut.
            if ($QuelleGit -match '^[A-Za-z]:/$') { $QuelleGit += '.' }
            $QuelleGitVerzeichnis = (Join-Path $Quelle '.git').Replace('\', '/')
            do {
                # KSneu- plus vier Zeichen: genau so lang wie Bau_System.
                $Zwischen = Join-Path $Ort ('KSneu-' + [guid]::NewGuid().ToString('N').Substring(0, 4))
            } while (Test-Path -LiteralPath $Zwischen)
            Write-Host "Klon-Zwischenordner: $Zwischen; bei Abbruch nach Pruefung selbst entfernen moeglich."
            Invoke-KSNative -Programm $script:GitPfad -Argumente @('-c', "safe.directory=$QuelleGitVerzeichnis", 'clone', $QuelleGit, $Zwischen)
            if ($script:KSNativeCode -ne 0) { throw "Exit $script:KSNativeCode; Rest $Zwischen pruefen und selbst entfernen" }
            $Schritt = "Klon pruefen: $Zwischen"
            try {
                Test-KSKopie $Zwischen $script:GitPfad -QuellePruefen
            } catch {
                throw "Quelle unvollstaendig: $($_.Exception.Message); Rest $Zwischen pruefen und selbst entfernen"
            }
            $Schritt = "Umbenennen von $Zwischen auf $Ziel"
            Test-KSZielVerknuepfung $Ziel
            if (Test-Path -LiteralPath $Ziel) {
                # Ausschliesslich einen noch leeren Ordner entfernen; nie rekursiv.
                [IO.Directory]::Delete($Ziel, $false)
            }
            [IO.Directory]::Move($Zwischen, $Ziel)
        }
        $Schritt = 'Umgebung'
        $UmgebungWarDa = (Test-Path -LiteralPath $Umgebung -PathType Container) -and
            @(Get-ChildItem -LiteralPath $Umgebung -Force).Count -gt 0
        $Ausweg = "Ordner $Umgebung pruefen und selbst entfernen moeglich; nichts wird geloescht"
        if ($UmgebungWarDa) {
            Write-Host 'Abweichende KS-Pakete werden auf die feste Version zurueckgesetzt; zusaetzliche eigene Pakete bleiben.'
        }
        Test-KSUmgebungVollstaendig $Umgebung
        if (-not $script:KSUmgebungVollstaendig) {
            if ($UmgebungWarDa) {
                Write-Host 'KS-Umgebung: Python oder pip fehlt/startet nicht oder Activate.ps1 fehlt; venv wird erneut ohne Loeschen angelegt.'
            }
            Invoke-KSNative -Programm $script:PythonPfad -Argumente @('-m', 'venv', '--prompt', 'ks-bau-system', $Umgebung)
            if ($script:KSNativeCode -ne 0) { throw "venv Exit $script:KSNativeCode; $Ausweg" }
            Test-KSUmgebung $Umgebung
            Test-KSUmgebungVollstaendig $Umgebung
            if (-not $script:KSUmgebungVollstaendig) { throw "Umgebung nach venv weiterhin unvollstaendig; $Ausweg" }
        }
        $Python = Join-Path $Umgebung 'Scripts\python.exe'
        $Schritt = 'pip'
        Invoke-KSNative -Programm $Python -Argumente @('-m', 'pip', 'install', '-r', (Join-Path $Ziel 'requirements-adapter.txt'))
        if ($script:KSNativeCode -ne 0) { throw "Exit $script:KSNativeCode" }
        $Schritt = 'integrity_check.py --check'
        Invoke-KSNative -Programm $Python -Argumente @((Join-Path $Ziel 'integrity_check.py'), '--check')
        if ($script:KSNativeCode -ne 0) { throw "Exit $script:KSNativeCode" }
        Write-Host 'KS | erfolgreich | Kopie, Umgebung, Pakete und Pruefung erfolgreich'
        $script:SchrittErfolgreich = $true
    } catch { Write-Host ("KS | fehler | ${Schritt}: " + $_.Exception.Message) }
}

# Alle Eingaben pruefen, bevor winget oder eine schreibende Aktion gestartet wird.
try {
    if ($PSVersionTable.PSVersion -lt [version]'5.1') { throw 'Windows PowerShell ab 5.1 wird gebraucht' }
    $Daten = Get-Content -LiteralPath $Soll -Raw -Encoding UTF8 | ConvertFrom-Json
    $Programme = $Daten.schichten.grund.programme
    if ($Programme -isnot [array]) { throw 'Soll-Datei: schichten.grund.programme muss eine Liste sein' }
    $Ids = @()
    foreach ($Zeile in $Programme) {
        if ($Zeile.id -isnot [string] -or $Zeile.id -cnotmatch '^programm:.+' -or $Zeile.soll -cne 'vorhanden') {
            throw 'Soll-Datei: ungueltige Programm-Zeile'
        }
        $Id = $Zeile.id.Substring('programm:'.Length)
        if (-not $Regeln.ContainsKey($Id)) { throw "Keine Nachpruef-Regel fuer $Id" }
        if ($Id -in $Ids) { throw "Doppelte Programm-ID: $Id" }
        $Ids += $Id
    }
    $Quelle = [System.IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
    $QuelleWurzel = [System.IO.Path]::GetPathRoot($Quelle)
    if ($Quelle.Length -gt $QuelleWurzel.Length) { $Quelle = $Quelle.TrimEnd('\', '/') }
    $GanzeKopie = Test-Path -LiteralPath (Join-Path $Quelle 'integrity_check.py') -PathType Leaf
    if ($GanzeKopie) {
        $OrtEingabe = if ($env:KS_SYSTEM_ORT) { $env:KS_SYSTEM_ORT } else { Join-Path $env:USERPROFILE 'KS' }
        if ($Quelle -match '^[\\/]{2}' -or $OrtEingabe -match '^[\\/]{2}') {
            throw 'Netzwerk-Freigabe: die Kopie zuerst auf ein eigenes Laufwerk legen und einen Ort auf einem eigenen Laufwerk waehlen. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        # IsPathRooted allein akzeptiert C:relativ und \relativ unter .NET/PS5.1.
        if ($OrtEingabe -notmatch '^[A-Za-z]:[\\/]') {
            throw 'KS-Ort muss absolut sein. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        $Ort = [System.IO.Path]::GetFullPath($OrtEingabe)
        if ((Get-KSLaufwerkTyp $Quelle) -eq [IO.DriveType]::Network -or
            (Get-KSLaufwerkTyp $Ort) -eq [IO.DriveType]::Network) {
            throw 'Netzwerk-Freigabe: die Kopie zuerst auf ein eigenes Laufwerk legen und einen Ort auf einem eigenen Laufwerk waehlen. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        $OrtWurzel = [System.IO.Path]::GetPathRoot($Ort)
        if (-not [IO.Directory]::Exists($OrtWurzel)) {
            throw "Laufwerk $OrtWurzel fehlt. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen"
        }
        if ($Ort.Length -gt $OrtWurzel.Length) { $Ort = $Ort.TrimEnd('\', '/') }
        if ($Ort -ieq $Quelle -or $Ort.StartsWith($Quelle.TrimEnd('\', '/') + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw 'KS-Ort liegt in der Quelle. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        $Ziel = Join-Path $Ort 'Bau_System'
        $Umgebung = Join-Path $Ort 'venv'
        # Umbenannte Grundkopie: sonst entstuende eine zweite Kopie neben kalter-stern\_haupt.
        if ((Test-Path -LiteralPath (Join-Path $Ort 'kalter-stern\_haupt\.git')) -and -not (Test-Path -LiteralPath (Join-Path $Ziel '.git'))) {
            throw 'Die Grundkopie liegt schon unter kalter-stern\_haupt, unter Bau_System steht keine. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        if ((Test-Path -LiteralPath $Ort) -and -not (Test-Path -LiteralPath $Ort -PathType Container)) {
            throw 'KS-Ort ist kein Ordner. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen'
        }
        Test-KSZielVerknuepfung $Ziel
        Test-KSUmgebung $Umgebung
        if (Test-Path -LiteralPath $Ziel) {
            if (-not (Test-Path -LiteralPath $Ziel -PathType Container)) { throw 'Ziel ist kein Ordner. Einen anderen Ort ueber KS_SYSTEM_ORT waehlen' }
            if (@(Get-ChildItem -LiteralPath $Ziel -Force).Count -gt 0) {
                # Erst Dateien: ein fremdes Ziel braucht noch kein Git.
                Test-KSKopieDateien $Ziel
                # Der erste Lauf hat den Pfad nur in seinem Kindprozess erneuert.
                Update-ProzessPfad
                $VorabGit = $null
                try {
                    $VorabGit = (Get-Command -Name git -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
                } catch [System.Management.Automation.CommandNotFoundException] {
                    # Fehlendes Git wird unten installiert; Invoke-KS prueft danach HEAD.
                    $VorabGit = $null
                }
                # Mit vorhandenem Git weiter vor jeder Installation pruefen.
                if ($VorabGit) { Test-KSKopie $Ziel $VorabGit }
            }
        }
    }
    # Z0: ausdrueckliche Datei oder Name bleibt eine reine Eingabe-Pruefung.
    if ($WingetGenannt) {
        try {
            $WingetPfad = (Get-Command -Name $Winget -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
        } catch [System.Management.Automation.CommandNotFoundException] {
            throw ('winget fehlt. Bitte App-Installer aus dem Microsoft Store installieren, danach den Einrichtungs-Befehl neu starten' + (Get-KSNeustartOrt))
        }
    }
} catch {
    Write-Host ("Fehler: " + $_.Exception.Message + '. Vor der ersten Aktion abgebrochen, nichts veraendert.')
    exit 2
}

$Identitaet = [Security.Principal.WindowsIdentity]::GetCurrent()
try {
    $Prinzipal = [Security.Principal.WindowsPrincipal]::new($Identitaet)
    if ($Prinzipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Write-Host 'Dieses Fenster hat erhoehte Rechte. Ein normales Fenster genuegt und ist empfohlen; Einrichtung laeuft weiter.'
    }
} finally { $Identitaet.Dispose() }

try { Initialize-Winget }
catch {
    Write-Host ("winget | fehler | ${script:WingetSchritt}: " + $_.Exception.Message)
    if ($script:WingetHaltRat -eq 'herausgeber') {
        Write-Host 'winget nicht benutzen und den Befehl nicht noch einmal starten, bevor das Paket geprueft ist.'
        Write-Host ('Get-AppxPackage -Name ' + $script:WingetPruefPaket + ' | Select-Object Name, Publisher, PackageFullName')
        Write-Host 'Erwarteter Herausgeber: CN=Microsoft Corporation'
    } else {
        if ($script:WingetHaltRat -eq 'alias') {
            Write-Host 'App-Ausfuehrungsalias fuer winget in den Windows-Einstellungen einschalten oder den App-Installer im Microsoft Store aktualisieren; danach den Einrichtungs-Befehl neu starten.'
            if ($script:WingetFallA) {
                Write-Host 'GitHub erlaubt ohne Anmeldung nur 60 Anfragen je Stunde; bei 403 oder 429 spaeter noch einmal starten.'
            }
        }
        Write-Host (Get-KSNeustartOrt)
    }
    exit 1
}

$Gesamt = 0
$script:GitPfad = $null
$script:PythonPfad = $null
$Reihenfolge = @($Ids | Where-Object { $_ -ne 'Python.Python.3.12' -and $Regeln[$_].Einstufung -ne 'Abfrage' })
$Reihenfolge += @($Ids | Where-Object { $_ -ne 'Python.Python.3.12' -and $Regeln[$_].Einstufung -eq 'Abfrage' })
foreach ($Id in $Reihenfolge) {
    Invoke-Programm $Id
    if (-not $script:SchrittErfolgreich) { $Gesamt = 1 }
}
if ('Python.Python.3.12' -in $Ids) {
    Invoke-Python
    if (-not $script:SchrittErfolgreich) { $Gesamt = 1 }
}
Invoke-KS
if (-not $script:SchrittErfolgreich) { $Gesamt = 1 }
Write-Host 'Fuer die Anmeldungen zuerst ein neues Fenster oeffnen. Noch bei dir:'
if ($GanzeKopie -and $script:SchrittErfolgreich) { Write-Host ('KS-Ordner: ' + $Ziel) }
Write-Host '1. gh auth login (bei GitHub anmelden).'
Write-Host '2. Anmeldung in Claude Code.'
Write-Host '3. git-Identitaet: git config --global user.name und git config --global user.email selbst setzen.'
if ($GanzeKopie -and $script:SchrittErfolgreich) {
    $Aktivieren = Join-Path $Umgebung 'Scripts\Activate.ps1'
    Write-Host '4. KS-Umgebung einschalten: in PowerShell die naechste Zeile; danach zeigt die neue Shell (ks-bau-system).'
    Write-Host ("powershell -NoExit -ExecutionPolicy Bypass -File '" + [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($Aktivieren) + "'")
    Write-Host 'In cmd stattdessen diese Zeile:'
    Write-Host ('powershell -NoExit -ExecutionPolicy Bypass -File "' + $Aktivieren + '"')
} else {
    if ($GanzeKopie) {
        Write-Host ('KS ist noch nicht fertig eingerichtet. Nach Behebung denselben Befehl noch einmal starten.' + (Get-KSNeustartOrt))
    } else {
        Write-Host ('Fuer KS braucht man die ganze Kopie statt des Auszugs; mit ihr denselben Befehl noch einmal starten.' + (Get-KSNeustartOrt))
    }
}
Write-Host 'Diese Anmeldungen und die git-Identitaet werden hier nicht gelesen, gesetzt oder geprueft.'
exit $Gesamt
