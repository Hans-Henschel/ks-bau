<#
.SYNOPSIS
  Startet den lokalen PrismML-llama-server fuer die Pruefreihe 2 (Bonsai-2 oder Qwen).

.DESCRIPTION
  Was es tut (in einfachem Deutsch):
   1. Prueft, dass die zwei Pakete (Server und CUDA-Laufzeit) unveraendert sind (SHA256-Vergleich).
      Weicht eine Pruefsumme ab, bricht das Skript laut ab und entpackt nichts.
   2. Entpackt beide Pakete in den Ordner "bin", aber nur wenn dort noch keine llama-server.exe liegt.
   3. Prueft, dass das gewaehlte Modell und der Port frei sind.
   4. Gibt "llama-server --version" aus und startet den Server nur auf 127.0.0.1
      (von aussen nicht erreichbar). Die Meldungen erscheinen in diesem Fenster und
      zusaetzlich in der Datei  <Server-Ordner>\server_<modell>.log .

  Wie gestartet (Beispiele, in PowerShell):
    powershell -ExecutionPolicy Bypass -File scripts\bench\pruefreihe2\lokal_server_start.ps1
    powershell -ExecutionPolicy Bypass -File scripts\bench\pruefreihe2\lokal_server_start.ps1 -Modell qwen -Fenster 98304
  Das Fenster offen lassen: solange es laeuft, laeuft der Server.

  Wie beendet: im Fenster Strg+C druecken (oder das Fenster schliessen).
  Pruefen, ob er bereit ist:  http://127.0.0.1:8080/health  (Antwort "ok").

  Schalter, jeweils mit Quelle (PrismML-Fork, Release prism-b10754-2459f68, Commit 2459f68,
  Datei tools/server/README.md; gelesen 2026-10-30, Fundort
  https://github.com/PrismML-Eng/llama.cpp/blob/2459f68/tools/server/README.md):
    -m, --model FNAME            Modelldatei                                  (README Z. 100)
    --host HOST / --port PORT    Adresse / Port, hier 127.0.0.1               (README Z. 188-189)
    -ngl, --n-gpu-layers N|all   "all" = alle Schichten auf die GPU           (README Z. 85)
    -c, --ctx-size N             Fenster (Pool)                               (README Z. 50)
    -np, --parallel N            Zahl der Slots, hier 1                       (README Z. 175)
    -kvu, --kv-unified           ein gemeinsamer KV-Speicher; "--kv-unified-per-slot" kennt der
                                 Fork NICHT, deshalb -c <Fenster> -kvu mit einem Slot
                                 (README Z. 167; Bauplan BAUPLAN_SYS-LOKAL-LLM-01.md:459)
    -ctk / -ctv TYPE             KV-Typ fuer K und V, hier f16 (oder q8_0)    (README Z. 71-72)
    -fit off                     kein stilles Herunterskalieren des Fensters  (README Z. 89)
    --jinja                      Chat-Vorlage mit nativen tool_calls          (README Z. 227)
    --reasoning-effort LEVEL     Denkstufe fuer die Vorlage, hier medium      (README Z. 230)
    --slots                      /slots-Endpunkt (laut README ohnehin an)     (README Z. 220)
    --version                    Version und Build ausgeben                   (README Z. 35)
  Werte-Quelle: BAUPLAN_SYS-LOKAL-LLM-01.md:333-339 und :459, PLAN_W-PR2-ABDICHTUNG-AGLEICH-1 Abschnitt 7.
  Nicht gesetzt (Server-Standard): -ub, --cache-ram. Die fruehere Pod-Messung nutzte -ub 2048 und
  --cache-ram 40960; das gilt hier nicht, Tempo-Zahlen sind deshalb nur bedingt damit vergleichbar.
  --chat-template-file         Vorlage <modell>_chat_vorlage.jinja aus den Belegen pruefreihe2 (GGUF-Vorlage,
                               System-Nachrichten an den Anfang gestellt); fehlt die Datei, Abbruch.

.PARAMETER Modell
  bonsai (Standard) oder qwen.

.PARAMETER Fenster
  Kontextfenster in Token. bonsai: Standard 204800. qwen: Pflicht (Wert wird gemessen, kein Standard).

.PARAMETER Port
  Port auf 127.0.0.1, Standard 8080. Ist er belegt, bricht das Skript ab.

.PARAMETER KvTyp
  KV-Typ fuer K und V: f16 (Standard) oder q8_0 (nur fuer Qwen, falls f16 nicht ins VRAM passt;
  ist dann als Ungleichheit zu Bonsai zu vermerken).

.PARAMETER ExtraArgs
  Zusaetzliche Server-Schalter, werden unveraendert ans Ende der Argumentliste gehaengt
  (Ticket #1169, Messreihe Tempo). Beispiel MTP:
    -ExtraArgs '--spec-type','draft-mtp','--spec-draft-n-max','2'
  Jeden Schalter und jeden Wert als eigenes Element in Anfuehrungszeichen uebergeben.
  Bei "powershell -File" kommt eine Komma-Liste als ein einziges Element an; das Skript teilt
  deshalb jedes Element an Kommas. Folge: Ein Wert, der selbst ein Komma enthaelt, wird nicht
  unterstuetzt (fuer die Messreihe nicht noetig). Ohne Angabe bleibt die Argumentliste wie bisher.

.PARAMETER ModellDatei
  Ueberschreibt die Modelldatei des gewaehlten -Modell. Voller Pfad, oder nur der Dateiname;
  dann wird er im Ordner der Standard-Modelldatei gesucht. Fehlt die Datei, Abbruch.
  Ohne Angabe gilt die Datei aus der Modell-Tabelle (wie bisher).

.PARAMETER LogName
  Name der Log-Datei: <Server-Ordner>\server_<LogName>.log (erlaubt: Buchstaben, Ziffern,
  Punkt, Unterstrich, Bindestrich). Ohne Angabe: server_<Modell>.log (wie bisher).

.PARAMETER DenkStufe
  Denkstufe des Servers. medium (Standard, wie bisher), low, high, xhigh -> --reasoning-effort <Stufe>.
  off -> --reasoning off (Denken aus; Quelle: llama-server --help "-rea, --reasoning [on|off|auto]",
  Plan Tempo-Messreihe Abschnitt 4: --reasoning-effort none ist im b10754-Hilfetext nicht gelistet).
#>
[CmdletBinding()]
param(
    [ValidateSet('bonsai', 'qwen')]
    [string]$Modell = 'bonsai',

    [int]$Fenster = 0,

    [ValidateRange(1, 65535)]
    [int]$Port = 8080,

    [ValidateSet('f16', 'q8_0')]
    [string]$KvTyp = 'f16',

    [string[]]$ExtraArgs = @(),

    [string]$ModellDatei = '',

    [ValidatePattern('^[A-Za-z0-9_.-]*$')]
    [string]$LogName = '',

    [ValidateSet('low', 'medium', 'high', 'xhigh', 'off')]
    [string]$DenkStufe = 'medium'
)

$ErrorActionPreference = 'Stop'

function Abbruch([string]$Text) {
    Write-Host ''
    Write-Host "ABBRUCH: $Text" -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------- feste Werte
$ServerOrdner = 'G:/00_AI_Projekte/modelle/prism-server/b10754'
$BinOrdner    = "$ServerOrdner/bin"
$ServerExe    = "$BinOrdner/llama-server.exe"

$Pakete = @(
    @{ Datei = 'llama-prism-b10754-2459f68-bin-win-cuda-13.3-x64.zip'
       Soll  = '4a589d87d69dc102843c3cdfe6619a6fbbbd731c8cb52f4ab9da82a6f2dfdd1a' },
    @{ Datei = 'cudart-llama-bin-win-cuda-13.3-x64.zip'
       Soll  = '1462a050eb4c684921ba51dcc4cc488a036674c3e73e9945ee705b854808d03e' }
)

$Modelle = @{
    bonsai = 'G:/00_AI_Projekte/modelle/bonsai-2-27b/Ternary-Bonsai-2-27B-PQ2_0.gguf'
    qwen   = 'G:/00_AI_Projekte/modelle/qwen3.8-27b/Qwen3.8-27B-UD-Q4_K_M.gguf'
}

# ---------------------------------------------------------------- Parameter pruefen
if (-not $PSBoundParameters.ContainsKey('Fenster') -or $Fenster -le 0) {
    if ($Modell -eq 'bonsai') {
        $Fenster = 204800
    } else {
        Abbruch ("Fuer -Modell qwen ist -Fenster Pflicht (Token, z. B. -Fenster 98304). " +
                 "Das groesste Fenster, das mit f16-KV ins VRAM passt, wird gemessen; es gibt keinen Standardwert.")
    }
}
if ($Fenster -lt 1024) {
    Abbruch "-Fenster $Fenster ist unplausibel klein (mindestens 1024 Token)."
}

$StandardModellDatei = $Modelle[$Modell]
if ($ModellDatei -ne '') {
    # nur ein Dateiname (ohne Ordner): im Ordner der Standard-Modelldatei suchen
    if ($ModellDatei -notmatch '[\/]') {
        $ModellDatei = (Split-Path -Parent $StandardModellDatei) + '/' + $ModellDatei
    }
} else {
    $ModellDatei = $StandardModellDatei
}
if (-not (Test-Path -LiteralPath $ModellDatei -PathType Leaf)) {
    Abbruch "Modelldatei fehlt: $ModellDatei"
}

# ---------------------------------------------------------------- Chat-Vorlage (bonsai und qwen)
# Die GGUF-Vorlagen werfen bei einer System-Nachricht, die nicht am Anfang steht (HTTP 500, KS-Plugins haengen welche an).
# Die Dateien stellen alle System-Nachrichten an den Anfang; Quelle und Aenderung stehen in ihrem Kopf.
$VorlageName = @{ bonsai = 'bonsai_chat_vorlage.jinja'; qwen = 'qwen_chat_vorlage.jinja' }[$Modell]
$VorlageDatei = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "../../../docs/belege/pruefreihe2/$VorlageName"))
if (-not (Test-Path -LiteralPath $VorlageDatei -PathType Leaf)) {
    Abbruch "Chat-Vorlage fehlt: $VorlageDatei (ohne sie scheitern opencode-Laeufe mit KS-Plugins an HTTP 500)."
}
$VorlageArgumente = @('--chat-template-file', $VorlageDatei)

# ---------------------------------------------------------------- Pakete pruefen
Write-Host "== Pakete pruefen (SHA256) =="
foreach ($p in $Pakete) {
    $pfad = "$ServerOrdner/$($p.Datei)"
    if (-not (Test-Path -LiteralPath $pfad -PathType Leaf)) {
        Abbruch "Paket fehlt: $pfad"
    }
    $ist = (Get-FileHash -LiteralPath $pfad -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ist -ne $p.Soll) {
        Abbruch ("SHA256 stimmt nicht: $($p.Datei)`n  soll: $($p.Soll)`n  ist:  $ist`n" +
                 "Es wird nichts entpackt und nichts gestartet.")
    }
    Write-Host "  ok  $($p.Datei)"
}

# ---------------------------------------------------------------- entpacken (nur wenn Server fehlt)
if (-not (Test-Path -LiteralPath $ServerExe -PathType Leaf)) {
    Write-Host "== Entpacken nach $BinOrdner =="
    New-Item -ItemType Directory -Force -Path $BinOrdner | Out-Null
    foreach ($p in $Pakete) {
        Expand-Archive -LiteralPath "$ServerOrdner/$($p.Datei)" -DestinationPath $BinOrdner -Force
        Write-Host "  entpackt  $($p.Datei)"
    }
    if (-not (Test-Path -LiteralPath $ServerExe -PathType Leaf)) {
        Abbruch "Nach dem Entpacken fehlt llama-server.exe in $BinOrdner (Paket-Aufbau anders als erwartet)."
    }
} else {
    Write-Host "== llama-server.exe liegt schon in $BinOrdner, kein Entpacken =="
}

# ---------------------------------------------------------------- Port pruefen
$lauscher = $null
try {
    $lauscher = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Parse('127.0.0.1'), $Port)
    $lauscher.Start()
} catch {
    Abbruch "Port $Port auf 127.0.0.1 ist belegt (anderer Server laeuft?). Anderen -Port waehlen oder den alten Prozess beenden."
} finally {
    if ($lauscher) { $lauscher.Stop() }
}

# ---------------------------------------------------------------- Version
Write-Host "== llama-server --version =="
$ErrorActionPreference = 'Continue'   # --version schreibt nach stderr; das ist kein Fehler
& $ServerExe --version 2>&1 | ForEach-Object { Write-Host $_.ToString() }
$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------- Start
$LogBasis = if ($LogName -ne '') { $LogName } else { $Modell }
$LogDatei = "$ServerOrdner/server_$LogBasis.log"
if ($DenkStufe -eq 'off') {
    $DenkArgumente = @('--reasoning', 'off')
} else {
    $DenkArgumente = @('--reasoning-effort', $DenkStufe)
}
$Argumente = @(
    '-m', $ModellDatei,
    '--host', '127.0.0.1',
    '--port', "$Port",
    '-ngl', 'all',
    '-c', "$Fenster",
    '-np', '1',
    '-kvu',
    '-ctk', $KvTyp,
    '-ctv', $KvTyp,
    '-fit', 'off',
    '--jinja'
)
# Die Denkstufe steht an der alten Stelle (direkt nach --jinja), damit der Standardfall dieselbe
# Argumentliste liefert wie vor Ticket #1169 (Standard: --reasoning-effort medium).
$Argumente += $DenkArgumente
$Argumente += @(
    # CORS nur fuer localhost (Quelle tools/server/README.md, Commit 2459f68, Z. 192).
    # Ohne den Schalter duerfen alle Webseiten den Server ansprechen.
    '--cors-origins', 'localhost',
    '--slots'
)
$Argumente += $VorlageArgumente
$Argumente += @($ExtraArgs | ForEach-Object { $_ -split ',' } | Where-Object { $_ -ne '' })

Write-Host ''
Write-Host "== Start: Modell=$Modell  Fenster=$Fenster  KV=$KvTyp  Port=$Port =="
Write-Host "   Log:  $LogDatei"
Write-Host "   Bereit, wenn http://127.0.0.1:$Port/health mit ok antwortet. Beenden: Strg+C."
Write-Host ''
Add-Content -LiteralPath $LogDatei -Encoding UTF8 -Value ("==== Start {0:yyyy-MM-dd HH:mm:ss}: {1} {2}" -f (Get-Date), $ServerExe, ($Argumente -join ' '))

# llama-server schreibt sein Log nach stderr; 2>&1 fuehrt es ins Fenster und in die Datei.
$ErrorActionPreference = 'Continue'
& $ServerExe @Argumente 2>&1 | ForEach-Object {
    $zeile = $_.ToString()
    Write-Host $zeile
    Add-Content -LiteralPath $LogDatei -Encoding UTF8 -Value $zeile
}
$code = $LASTEXITCODE
Write-Host ''
Write-Host "Server beendet (Exit-Code $code). Log: $LogDatei"
exit $code
