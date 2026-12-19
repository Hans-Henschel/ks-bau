# Verkleinert das Docker-Desktop-Abbild docker_data.vhdx mit Optimize-VHD -Mode Full (Ausweich-Weg: diskpart compact vdisk).
# Aufruf (als ADMINISTRATOR, Windows PowerShell oder pwsh):
#   powershell -NoProfile -ExecutionPolicy Bypass -File vhdx_verkleinern.ps1 [-Ablage <Ordner>] [-LogDir <Ordner>] [-Vhdx <Pfad>]
# -Ablage: Ordner der Sicherungs-Staende (Vorgabe G:/Sicherungen/langfuse, wie sicherung.ps1 im Zeitplan).
# -LogDir: Ort von vhdx_verkleinern.log (Vorgabe %USERPROFILE%\tools\langfuse\, ausserhalb des Repos).
# Quelle: vorher %USERPROFILE%\tools\langfuse\vhdx_verkleinern.ps1 (Ticket #4402 E6 uebernimmt es ins Repo; Pfade vom Skriptort -> Parameter).
# VORHER (eigener Schritt, nicht eingebaut): frische Langfuse-Sicherung
#   pwsh -NoProfile -ExecutionPolicy Bypass -File sicherung.ps1 -Ablage G:/Sicherungen/langfuse
# Schritt 0 prueft nur, dass die neueste Sicherung vollstaendig (manifest.txt, Log "Ende: OK") und juenger als -MaxSicherungStunden ist.
# Ablauf: 0 Sicherung pruefen, a Admin pruefen, b Groesse vorher, b2 fstrim per docker run (alpine, privilegiert), c Docker beenden + wsl --shutdown + warten,
#         d Optimize-VHD, e Groesse nachher, f Docker wieder starten. Bei jedem Fehler: Stopp und Meldung, nichts wird geloescht.
# Log: vhdx_verkleinern.log neben diesem Skript.
param(
    [string]$Vhdx = (Join-Path $env:LOCALAPPDATA 'Docker\wsl\disk\docker_data.vhdx'),
    [string]$Ablage = "G:/Sicherungen/langfuse",
    [string]$LogDir = (Join-Path $env:USERPROFILE 'tools\langfuse'),
    [int]$MaxSicherungStunden = 24,
    [int]$MinFreiGB = 20,          # BAUCH: Reserve fuer Optimize-VHD-Zwischendateien; Quelle: keine Messung
    [int]$WarteSekunden = 120,     # Wartezeit bis WSL/VM beendet ist; Fehler bei Ueberschreitung (kein stilles Weitermachen)
    [switch]$OhneSicherungsPruefung
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "vhdx_verkleinern.log"
$SichDir = $Ablage

function Protokoll([string]$Text) {
    $z = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Text
    Write-Host $z
    Add-Content -Encoding UTF8 -Path $Log -Value $z
}
function GroesseGB([string]$Pfad) { [math]::Round((Get-Item -LiteralPath $Pfad).Length / 1GB, 2) }
function Laeuft-Wsl {
    # Ausgabe von wsl.exe ist UTF-16: NUL-Zeichen entfernen. Leere Ausgabe = keine laufende Distribution.
    $o = (& wsl.exe --list --running --quiet 2>&1 | Out-String) -replace "`0", ""
    $o = $o.Trim()
    if ($o -match "(?i)keine|no (running )?distrib") { return $false }
    return ($o.Length -gt 0)
}
# wslservice zaehlt bewusst NICHT: das ist der dauerhaft laufende Windows-Dienst von WSL (WslService), er laeuft auch ohne Distribution und ohne VM.
function Laeuft-Vm { [bool](Get-Process -Name vmmem, vmmemWSL, wslhost -ErrorAction SilentlyContinue) }

$DockerGestoppt = $false
try {
    Protokoll "Start. Vhdx=$Vhdx"

    # 0) Sicherung pruefen (nicht ausfuehren)
    if (-not $OhneSicherungsPruefung) {
        $neu = Get-ChildItem -Directory -Path $SichDir -ErrorAction Stop |
            Where-Object { $_.Name -match '^\d{8}-\d{6}$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'manifest.txt')) } |
            Sort-Object Name | Select-Object -Last 1
        if (-not $neu) { throw "Schritt 0: keine vollstaendige Sicherung (Ordner mit manifest.txt) in $SichDir. Zuerst sicherung.ps1 ausfuehren." }
        $alter = (Get-Date) - [datetime]::ParseExact($neu.Name, "yyyyMMdd-HHmmss", $null)
        if ($alter.TotalHours -gt $MaxSicherungStunden) { throw ("Schritt 0: neueste Sicherung {0} ist {1:N1} h alt (Grenze {2} h). Zuerst sicherung.ps1 ausfuehren." -f $neu.Name, $alter.TotalHours, $MaxSicherungStunden) }
        $sLog = Join-Path $SichDir "sicherung.log"
        $letzte = (Get-Content -LiteralPath $sLog -Tail 1)
        if ($letzte -notmatch "Ende: OK") { throw "Schritt 0: letzte Zeile von sicherung.log ist nicht 'Ende: OK': $letzte" }
        Protokoll ("Schritt 0 OK: Sicherung {0} ({1:N1} h alt), Log-Ende OK" -f $neu.Name, $alter.TotalHours)
    } else { Protokoll "Schritt 0 uebersprungen (-OhneSicherungsPruefung)" }

    # a) Admin-Rechte
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "Schritt a: keine Administrator-Rechte. PowerShell per Rechtsklick 'Als Administrator ausfuehren' starten."
    }
    $HatOptimize = [bool](Get-Command Optimize-VHD -ErrorAction SilentlyContinue)
    if (-not $HatOptimize) { Protokoll "Schritt a: Optimize-VHD nicht vorhanden (Hyper-V-PowerShell-Modul fehlt); Schritt d nimmt direkt den diskpart-Weg" }
    if (-not (Test-Path -LiteralPath $Vhdx)) { throw "Datei nicht gefunden: $Vhdx" }
    Protokoll "Schritt a OK: Administrator (Optimize-VHD vorhanden: $HatOptimize)"

    # b) Groesse vorher + freier Platz
    $vorher = GroesseGB $Vhdx
    $frei = [math]::Round((Get-Item -LiteralPath $Vhdx).PSDrive.Free / 1GB, 1)
    Protokoll "Schritt b: Groesse vorher = $vorher GB, freier Platz Laufwerk = $frei GB"
    if ($frei -lt $MinFreiGB) { throw "Schritt b: nur $frei GB frei (Mindest $MinFreiGB GB)." }

    # b2) fstrim ueber einen privilegierten Container (docker run), NICHT ueber "wsl -d docker-desktop" (haengt mit Wsl/Service/0x8007274c, gemessen 2026-12-10).
    #     Gibt freie ext4-Bloecke von /var/lib/docker ans Abbild zurueck; ohne das kann Optimize-VHD sie nicht entfernen.
    #     Ausgabe ins Log; Fehler = Abbruch (Docker ist hier noch nicht beendet, nichts geloescht). Dauert bei grossem Abbild mehrere Minuten.
    Protokoll "Schritt b2: fstrim -v /d (docker run alpine:3.20, /var/lib/docker)"
    $t1 = Get-Date
    $o = (& docker run --rm --privileged -v /var/lib/docker:/d alpine:3.20 fstrim -v /d 2>&1 | Out-String) -replace "`0", ""
    $o = $o.Trim()
    Protokoll "Schritt b2: fstrim Ausgabe: $o"
    if ($LASTEXITCODE -ne 0) { throw "Schritt b2: fstrim -> Exit $LASTEXITCODE (Docker Desktop laeuft? docker run moeglich?)" }
    if ($o -notmatch "(?i)trimmed") { throw "Schritt b2: fstrim-Ausgabe ohne 'trimmed': $o" }
    Protokoll ("Schritt b2 OK: Dauer {0:N1} Min" -f ((Get-Date) - $t1).TotalMinutes)

    # c) Docker Desktop beenden, WSL stoppen, warten
    Protokoll "Schritt c: Docker Desktop beenden"
    $dockerExe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path -LiteralPath $dockerExe)) { throw "Docker Desktop.exe nicht gefunden: $dockerExe" }
    $DockerGestoppt = $true
    & docker desktop stop 2>&1 | Out-Null   # ab Docker Desktop 4.37; bei Fehler greift der Prozess-Stopp darunter
    Start-Sleep -Seconds 5
    Get-Process -Name "Docker Desktop", "com.docker.backend", "com.docker.proxy", "com.docker.build", "com.docker.dev-envs" -ErrorAction SilentlyContinue |
        Stop-Process -Force -ErrorAction Stop
    Protokoll "Schritt c: wsl --shutdown"
    & wsl.exe --shutdown
    if ($LASTEXITCODE -ne 0) { throw "wsl --shutdown -> Exit $LASTEXITCODE" }
    $ende = (Get-Date).AddSeconds($WarteSekunden)
    while ((Laeuft-Wsl) -or (Laeuft-Vm)) {
        if ((Get-Date) -gt $ende) { throw "Schritt c: WSL/VM laeuft nach $WarteSekunden s noch (vmmem/wslhost/Distribution). Nicht optimiert." }
        Start-Sleep -Seconds 3
    }
    Start-Sleep -Seconds 5   # Datei-Handle freigeben lassen
    Protokoll "Schritt c OK: keine WSL-Distribution und keine VM mehr aktiv"

    # d) Optimieren (liest die ganze Datei; Dauer BAUCH: ca. 10-40 Min fuer 183 GB, nicht gemessen)
    Protokoll "Schritt d: Optimize-VHD -Mode Full (bitte nicht abbrechen)"
    $t0 = Get-Date
    $dpNoetig = -not $HatOptimize
    if ($HatOptimize) {
        try {
            Optimize-VHD -Path $Vhdx -Mode Full
            Protokoll ("Schritt d OK: Dauer {0:N1} Min" -f ((Get-Date) - $t0).TotalMinutes)
        } catch {
            Protokoll "Schritt d: Optimize-VHD fehlgeschlagen ($($_.Exception.Message)); Ausweich-Weg diskpart compact vdisk"
            $dpNoetig = $true
        }
    }
    if ($dpNoetig) {
        # Ausweich-Weg (Bauplan #4402 E6): diskpart compact vdisk; das Ergebnis wird wie beim Hauptweg gemessen (Schritt e).
        $dp = Join-Path ([IO.Path]::GetTempPath()) "vhdx_compact_$PID.txt"
        $dpAb = Join-Path ([IO.Path]::GetTempPath()) "vhdx_detach_$PID.txt"
        try {
            Set-Content -Encoding ASCII -LiteralPath $dp -Value @("select vdisk file=`"$Vhdx`"", "attach vdisk readonly", "compact vdisk", "detach vdisk", "exit")
            $dpAus = (& diskpart.exe /s $dp 2>&1 | Out-String)
            $dpRc = $LASTEXITCODE
            Protokoll "Schritt d: diskpart Ausgabe: $($dpAus.Trim())"
            if ($dpRc -ne 0) { throw "Schritt d: diskpart -> Exit $dpRc (Optimize-VHD und diskpart fehlgeschlagen oder nicht vorhanden)" }
        } finally {
            # Auch im Fehlerfall: Abbild wieder abkoppeln, sonst bleibt die Datei gesperrt und Docker startet nicht.
            Set-Content -Encoding ASCII -LiteralPath $dpAb -Value @("select vdisk file=`"$Vhdx`"", "detach vdisk", "exit")
            $abAus = (& diskpart.exe /s $dpAb 2>&1 | Out-String)
            Protokoll "Schritt d: diskpart detach (Aufraeumen) Exit $LASTEXITCODE : $($abAus.Trim())"
            Remove-Item -LiteralPath $dp, $dpAb -Force -ErrorAction SilentlyContinue
        }
        Protokoll ("Schritt d OK (diskpart): Dauer {0:N1} Min" -f ((Get-Date) - $t0).TotalMinutes)
    }

    # e) Groesse nachher
    $nachher = GroesseGB $Vhdx
    Protokoll ("Schritt e: Groesse vorher = {0} GB, nachher = {1} GB, gewonnen = {2} GB" -f $vorher, $nachher, ([math]::Round($vorher - $nachher, 2)))

    # f) Docker Desktop wieder starten
    Protokoll "Schritt f: Docker Desktop starten"
    Start-Process -FilePath $dockerExe
    $DockerGestoppt = $false
    Protokoll "Ende: OK (Docker startet; Langfuse-Container pruefen: docker compose -p ks-langfuse ps)"
    exit 0
} catch {
    $m = $_.Exception.Message
    [Console]::Error.WriteLine("FEHLER: $m")
    try { Protokoll "Ende: FEHLER: $m" } catch { [Console]::Error.WriteLine("Protokoll nicht schreibbar: $($_.Exception.Message)") }
    if ($DockerGestoppt) { [Console]::Error.WriteLine("HINWEIS: Docker Desktop wurde beendet und NICHT neu gestartet. Nach Klaerung von Hand starten. Nichts wurde geloescht.") }
    exit 1
}
