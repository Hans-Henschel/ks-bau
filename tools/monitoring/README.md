# KS – Last & Tor (Monitoring 0b + 1)

## Orte je Rechner

Auf dem Haupt-PC liegen die Programme (`prometheus.exe`, `promtool.exe`) unter `C:\Program Files\Prometheus`; Konfiguration (`prometheus.yml`), `data` und `textfile` liegen unter `C:\ProgramData\Prometheus`. Die übrigen Rechner behalten `C:\prometheus`. Die Befehlsblöcke unten zeigen den alten Ort und sind auf dem Haupt-PC zu ersetzen: für Programme durch `C:\Program Files\Prometheus`, für Konfiguration und Daten durch `C:\ProgramData\Prometheus`.

## Ebene A – für Hans

Unter `http://localhost:3000` zeigt **KS – Last & Tor**, wie viel Rechenkraft und Speicher OpenCode, Claude, weitere Modell-Programme, Tests/Python, Virenschutz, WSL/Docker, Git/Shell (einschließlich OpenConsole), Windows-System, Browser & App-Oberflächen, Monitoring (Messung selbst) und der Rest belegen. Git/Shell macht die Git-Arbeit des Veröffentlichungstors sichtbar, statt sie im Rest zu verstecken. Auch freier Speicher, die Datenträger C:, D: und G: und die zehn rechenstärksten Programmnamen sind zu sehen. Prozessstarts, CPU und Speicher je Set legt `scripts/tor_metrik.py` als kleine Textdatei (`ks_last_<set>.prom`) ab, die der Exporter mit einsammelt — dafür ist einmalig der Admin-Block „Etappe 2 – Textfile einschalten“ unten nötig. Die Ansicht wird aus der veröffentlichten Repo-Fassung geladen, nicht aus diesem Worktree.

In den Gruppen und in der Top-10-Liste wird Leerlauf (`Idle`) nicht gezählt.

„Python nach Skript“ zeigt die zehn größten Skripte nach Rechenkraft und Arbeitsspeicher; gespeichert wird nur der Skript- oder Modulname, weil vollständige Befehlszeilen Zugangsdaten enthalten und unnötig viele Messreihen erzeugen können. Ist kein Skriptname bekannt, zeigt die Ansicht den Namen des Eltern-Programms als Helfer an (z. B. „blender-mcp (Helfer)“); erst wenn auch der fehlt, steht dort „unbekannt“.

Nach jeder Änderung an den Gruppen zeigt die Ansicht für ~5 Minuten doppelte Werte (alte und neue Einträge überlappen) — kein echter Sprung.

**Grenzen (Wert · Quelle · Folge):** Abtastung und Auswertung alle **15 s** (IST-Konfiguration 30.09.; kürzere Spitzen können verschwinden). Aufbewahrung höchstens **30 Tage** oder **20 GB**, je nachdem was zuerst greift (Hans-Entscheid 30.09.; ältere Daten fallen weg). CPU-Berechnung über **1 min** (T6-Etappe-1-Plan; kurze Spitzen werden geglättet); Diagramm-Obergrenze **24 logische Kerne** (IST-Recon; bei Hardwarewechsel anpassen); Topliste **10** (Auftrag; Platz 11+ nicht sichtbar). Grafana ist nur am eigenen Rechner erreichbar (Etappe 0a).

## Ebene B – Einrichtung

Das zusätzliche Label `ks_skript` entsteht ausschließlich auf `windows_process_info` für python/python3 vor dem `labeldrop`: nur der Skript-Basisname an fester Position direkt nach dem Python-Interpreter (und zulässigen Interpreter-Optionen) oder der Modulname direkt nach `-m` an dieser Position wird übernommen; sonst erscheint erst in den Recording-Rules „unbekannt“. Pfade, Argumente nach diesem Token und vollständige Befehlszeilen werden nie in dieses Label übernommen.

**Reihenfolge:** Zuerst veröffentlichte Repo-Fassung in den Repo-Ordner des Rechners bringen. In den Befehlen dieser Datei steht `<Repo-Ordner>` für diesen Ordner (Haupt-PC: der Hauptordner; anderer Rechner: dessen Repo-Ordner, z. B. `C:/ks/Bau_System`) und wird vor dem Ausführen durch den echten Pfad ersetzt. Dann Vorlage und Regeln prüfen; erst danach die Aufgabe neu starten. Die Befehlszeilen-Rollen greifen **nur bei python/python3** und nur auf `windows_process_info`. Vorrang bei Mehrfachtreffern: `tests` vor `bauer` vor `pruefer`; der zweite/dritte Treffer greift nur, wenn `ks_rolle` noch leer ist. Danach wird `cmdline` bei **allen** Metriken verworfen. Keine Befehlszeilen ausgeben, kopieren oder in Logs sichern; eventuell enthalten sie Zugangsdaten. Die Gruppen sind disjunkt, `rest` ist das Komplement der zehn anderen Namenmengen **ohne `Idle`**; Git/Shell umfasst git, git-*, powershell, pwsh, bash, sh, cmd, conhost, OpenConsole und WindowsTerminal; Python-Steuerprogramme bleiben in `tests_python`, mit Unterrolle `bauer`/`pruefer`/`sonstiges`.

Nach Änderungen an den Regeln muss Prometheus über die Aufgabe `KS_prometheus` neu gestartet werden; Neu-Laden über die Weboberfläche ist ausgeschaltet. `Idle` wird schon bei der Prozess-Zuordnung ausgeschlossen, `System` und `Memory Compression` gehören zu `windows_system`.

Nicht-Admin-PowerShell, nach Veröffentlichung (lokale Dateien prüfen, dann kopieren):

```powershell
$repo = '<Repo-Ordner>'  # <Repo-Ordner> durch den Repo-Ordner dieses Rechners ersetzen, z. B. 'C:/ks/Bau_System'
& 'C:\prometheus\promtool.exe' check rules "$repo/tools/monitoring/prometheus/ks_gruppen.rules.yml"
$text = (Get-Content -LiteralPath "$repo/tools/monitoring/prometheus/prometheus.yml.vorlage" -Raw).Replace('@@KS_REPO@@', $repo)
[System.IO.File]::WriteAllText('C:\prometheus\prometheus.yml', $text, (New-Object System.Text.UTF8Encoding $false))
& 'C:\prometheus\promtool.exe' check config 'C:\prometheus\prometheus.yml'
```

**Ein zusammenhängender Admin-PowerShell-Block** (als Administrator starten; Änderung der vorhandenen Aufgabe `\KS_prometheus` behält deren Benutzer `hansh`, S4U, BootTrigger und übrige Einstellungen):

```powershell
$ErrorActionPreference = 'Stop'
$repo = '<Repo-Ordner>'  # <Repo-Ordner> durch den Repo-Ordner dieses Rechners ersetzen, z. B. 'C:/ks/Bau_System'
$taskName = 'KS_prometheus'
$task = Get-ScheduledTask -TaskName $taskName -TaskPath '\'
if ($task.Principal.UserId -notmatch 'hansh$' -or $task.Principal.LogonType -ne 'S4U' -or -not ($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskBootTrigger' })) { throw 'Aufgabe weicht von hansh/S4U/BootTrigger ab: Abbruch' }
$exe = $task.Actions[0].Execute
if ($task.Actions.Count -ne 1 -or $exe -notmatch 'prometheus(\.exe)?$') { throw 'Prometheus-Aktion unerwartet: Abbruch' }
$wd = $task.Actions[0].WorkingDirectory
if ([string]::IsNullOrWhiteSpace($wd)) { throw 'Prometheus-Arbeitsordner fehlt: Abbruch' }
$argumente = '--config.file=C:\prometheus\prometheus.yml --storage.tsdb.path=C:\prometheus\data --storage.tsdb.retention.time=30d --storage.tsdb.retention.size=20GB --web.listen-address=127.0.0.1:9090 --web.enable-admin-api'
$action = New-ScheduledTaskAction -Execute $exe -Argument $argumente -WorkingDirectory $wd
Stop-ScheduledTask -TaskName $taskName -TaskPath '\'
Start-Sleep -Seconds 3  # bekannter Exit 1 bei zu schnellem Neustart
Set-ScheduledTask -TaskName $taskName -TaskPath '\' -Action $action | Out-Null
Start-ScheduledTask -TaskName $taskName -TaskPath '\'
Start-Sleep -Seconds 5; (Get-ScheduledTask -TaskName $taskName -TaskPath '\').State; (Get-ScheduledTask -TaskName $taskName -TaskPath '\').Actions[0] | Select-Object Execute,Arguments,WorkingDirectory
Copy-Item -LiteralPath (Join-Path $repo 'tools\monitoring\grafana\datasources\ks_prometheus.yaml') -Destination 'C:\Program Files\GrafanaLabs\grafana\conf\provisioning\datasources\ks_prometheus.yaml' -Force
Copy-Item -LiteralPath (Join-Path $repo 'tools\monitoring\grafana\dashboards\provider.yaml') -Destination 'C:\Program Files\GrafanaLabs\grafana\conf\provisioning\dashboards\provider.yaml' -Force
Get-Service -Name 'Grafana' -ErrorAction Stop
Restart-Service -Name 'Grafana'  # Dienstname vorab mit Get-Service prüfen; falls abweichend: stoppen und Namen klären
```

Liegt das Repo an einem anderen Ort als dem Hauptordner des Haupt-PC, vorher den Pfad in `tools/monitoring/grafana/dashboards/provider.yaml` (Zeile 9, Dashboard-Ordner) auf den dortigen Repo-Ort anpassen; die Datei trägt einen festen absoluten Pfad, den Grafana unverändert liest.

**Historische Befehlszeilen löschen** (nur nachdem obiger Admin-Block die Admin-API aktiviert hat; Prometheus-Admin-API bleibt nur für diese Löschung an). Nicht-Admin-PowerShell, keine Serienwerte ausgeben:

```powershell
Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:9090/api/v1/admin/tsdb/delete_series?match%5B%5D=windows_process_info' | Out-Null
Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:9090/api/v1/admin/tsdb/clean_tombstones' | Out-Null
# Erst nach Neustart und mindestens einer neuen Abtastung auswerten:
# Prometheus-Weboberfläche http://127.0.0.1:9090/graph
# count(windows_process_info{cmdline!=""})  -> 0 (oder kein Wert bei fehlendem Label)
# count by (ks_rolle) (windows_process_info) -> Rollen und unklassifizierte Prozesse
```

**Nach dem Löschen**, zweiter kurzer Admin-PowerShell-Block: Admin-API wieder aus; 3 s Pause zwischen Stop und Start. Aktionspfad und unveränderte Aufgaben-Metadaten bleiben erhalten.

```powershell
$ErrorActionPreference = 'Stop'
$taskName = 'KS_prometheus'
$task = Get-ScheduledTask -TaskName $taskName -TaskPath '\'
if ($task.Principal.UserId -notmatch 'hansh$' -or $task.Principal.LogonType -ne 'S4U' -or -not ($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskBootTrigger' })) { throw 'Aufgabe weicht von hansh/S4U/BootTrigger ab: Abbruch' }
$exe = $task.Actions[0].Execute
if ($task.Actions.Count -ne 1 -or $exe -notmatch 'prometheus(\.exe)?$') { throw 'Prometheus-Aktion unerwartet: Abbruch' }
$wd = $task.Actions[0].WorkingDirectory
if ([string]::IsNullOrWhiteSpace($wd)) { throw 'Prometheus-Arbeitsordner fehlt: Abbruch' }
$argumente = '--config.file=C:\prometheus\prometheus.yml --storage.tsdb.path=C:\prometheus\data --storage.tsdb.retention.time=30d --storage.tsdb.retention.size=20GB --web.listen-address=127.0.0.1:9090'
Stop-ScheduledTask -TaskName $taskName -TaskPath '\'
Start-Sleep -Seconds 3
Set-ScheduledTask -TaskName $taskName -TaskPath '\' -Action (New-ScheduledTaskAction -Execute $exe -Argument $argumente -WorkingDirectory $wd) | Out-Null
Start-ScheduledTask -TaskName $taskName -TaskPath '\'
Start-Sleep -Seconds 5; (Get-ScheduledTask -TaskName $taskName -TaskPath '\').State; (Get-ScheduledTask -TaskName $taskName -TaskPath '\').Actions[0] | Select-Object Execute,Arguments,WorkingDirectory
```

`windows_memory_available_bytes` und `windows_logical_disk_free_bytes` wurden per lesendem Metriknamen-Lookup gegen die lokale Installation geprüft. Den `volume`-Labelwert für die Laufwerke (C: und das Daten-Laufwerk) bei der Abnahme prüfen; ebenso ob LocalSystem auf `<Repo-Ordner>` lesen kann. Grafana-Provisioning wird erst nach Veröffentlichung und Neustart sichtbar. Keine Alarme in dieser Etappe.

**Etappe 2 – Textfile einschalten** (ein zusammenhängender Admin-PowerShell-Block, einmalig). Der Block liest die bisherigen Argumente der Aufgabe `KS_windows_exporter` lesend per `Get-ScheduledTask` aus und leitet alles daraus ab statt es zu raten (Ist-Stand 01.10.: `--collectors.enabled="cpu,memory,logical_disk,physical_disk,os,system,process" --collector.process.counter-version=1 --web.listen-address=127.0.0.1:9182`, Arbeitsordner leer). Die Netz-Abschottung bleibt: weiter nur `127.0.0.1:9182`.

```powershell
$ErrorActionPreference = 'Stop'
$taskName = 'KS_windows_exporter'
# 1) Bisherige Argumente LESEND ermitteln (nicht raten):
$task = Get-ScheduledTask -TaskName $taskName -TaskPath '\'
$exe = $task.Actions[0].Execute
$altArgs = $task.Actions[0].Arguments
if ($task.Actions.Count -ne 1 -or $exe -notmatch 'windows_exporter(\.exe)?$') { throw 'Exporter-Aktion unerwartet: Abbruch' }
if ([string]::IsNullOrWhiteSpace($altArgs)) { throw 'Exporter-Aufgabe hat keine Argumente: Abbruch (manuell klaeren)' }
$altArgs   # Kontrollausgabe: bisherige Argumente
# 2) Messordner anlegen (Messordner für Textfile-Dateien):
New-Item -ItemType Directory -Path 'C:\prometheus\textfile' -Force | Out-Null
# 3) textfile in die Sammler-Liste aufnehmen, Rest der Liste unveraendert.
#    Beide Schreibweisen sind moeglich: Ist-Stand ist ZITIERT
#    (--collectors.enabled="cpu,memory,..."), unzitiert ist ebenfalls zulaessig.
if ($altArgs -notmatch '--collectors\.enabled=') { throw '--collectors.enabled fehlt: Liste haendisch um textfile ergaenzen, Abbruch' }
if ($altArgs -notmatch '(^|[,"=])textfile([,"\s]|$)') {
    if ($altArgs -match '--collectors\.enabled="([^"]*)"') {
        $liste = $Matches[1]
        $neuListe = if ([string]::IsNullOrWhiteSpace($liste)) { 'textfile' } else { "$liste,textfile" }
        $neuArgs = $altArgs -replace '--collectors\.enabled="[^"]*"', "--collectors.enabled=`"$neuListe`""
    } elseif ($altArgs -match '--collectors\.enabled=([^"\s]+)') {
        $liste = $Matches[1]
        $neuListe = if ([string]::IsNullOrWhiteSpace($liste)) { 'textfile' } else { "$liste,textfile" }
        $neuArgs = $altArgs -replace '--collectors\.enabled=[^"\s]+', "--collectors.enabled=$neuListe"
    } else {
        throw '--collectors.enabled weder zitiert noch unzitiert erkennbar: Abbruch'
    }
} else { $neuArgs = $altArgs }
if ($neuArgs -notmatch '--collector\.textfile\.directories=') {
    $neuArgs = "$neuArgs --collector.textfile.directories=`"C:\prometheus\textfile`""
}
# 4) VOR dem Eingriff das FERTIGE Argument zeigen und pruefen:
$neuArgs   # Kontrollausgabe: neues Argument
if ($neuArgs -notmatch '--collectors\.enabled=("?)([^"\s]+)\1') { throw '--collectors.enabled nicht lesbar: Abbruch' }
$enabledNeu = $Matches[2]
if ($enabledNeu -notmatch '(^|,)textfile(,|$)') { throw 'textfile fehlt in --collectors.enabled des neuen Arguments: Abbruch' }
if ($neuArgs -notmatch '--collector\.textfile\.directories=') { throw '--collector.textfile.directories fehlt: Abbruch' }
if ($neuArgs -notmatch '--web\.listen-address=127\.0\.0\.1:9182') { throw 'Listen-Adresse 127.0.0.1:9182 fehlt: Abbruch (Abschottung Etappe 0a nicht verletzen)' }
# 5) Aufgabe neu setzen - -WorkingDirectory PFLICHT (Lehre NB2), nie $args:
$wd = $task.Actions[0].WorkingDirectory
if ([string]::IsNullOrWhiteSpace($wd)) { $wd = 'C:\prometheus' }
Stop-ScheduledTask -TaskName $taskName -TaskPath '\'
Start-Sleep -Seconds 3
Set-ScheduledTask -TaskName $taskName -TaskPath '\' -Action (New-ScheduledTaskAction -Execute $exe -Argument $neuArgs -WorkingDirectory $wd) | Out-Null
Start-ScheduledTask -TaskName $taskName -TaskPath '\'
# 6) Umgebungsvariable dauerhaft fuer den Benutzer (wirkt erst in NEUEN Prozessen;
#    Hans' Abschluss-Laueufe brauchen sie - frisches Terminal nach diesem Block):
[Environment]::SetEnvironmentVariable('KS_TOR_TEXTFILE_DIR', 'C:\prometheus\textfile', 'User')
# 7) Kontrollausgabe:
Start-Sleep -Seconds 5
(Get-ScheduledTask -TaskName $taskName -TaskPath '\').State
(Get-ScheduledTask -TaskName $taskName -TaskPath '\').Actions[0] | Select-Object Execute,Arguments,WorkingDirectory
[Environment]::GetEnvironmentVariable('KS_TOR_TEXTFILE_DIR', 'User')
(Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 'http://127.0.0.1:9182/metrics').Content -split "`n" | Select-String 'collector_success\{collector="textfile"\}'
```

Abnahme Etappe 2 (nach dem Block, in einem frisch geöffneten PowerShell-Fenster, damit die Umgebungsvariable greift): `windows_exporter_collector_success{collector="textfile"}` muss `1` sein (`windows_textfile_scrape_error` erscheint bei leerem Ordner nicht — gemessen 01.10., Exporter 0.31.8; falls vorhanden, muss es `0` sein); nach dem nächsten Prozessstart eines Sets erscheinen in `http://127.0.0.1:9182/metrics` Zeilen mit `ks_prozessstart_total`. Prüf-Satz für die Prometheus-Weboberfläche: `ks_prozessstart_total`. Die Textdatei selbst liegt je Set unter `C:\prometheus\textfile\ks_last_<set>.prom` und darf von Hand angesehen werden. Ist die Umgebungsvariable nicht gesetzt, bleibt die Messung aus — ein Veröffentlichungs-Lauf ändert sein Verhalten dadurch nie.

> **Stand GL-23 (E1):** Der Tor-Schreiber und mit ihm die Reihen `ks_tor_*` sind entfernt. Der Messordner enthält noch Dateien `ks_tor_<set>.prom`, die ein anderer Helfer verschiebt (30 Tage nach dem Verschieben verschwinden die Reihen aus Prometheus).

## Wärme und Leistung (SYS-RECHNERVERBUND-01)

**Ebene A – in einfachen Worten.** Temperatur und Stromverbrauch werden mitgeschrieben. Dafür läuft je Rechner das fertige Programm OhmGraphite als Windows-Dienst; die Ansicht **KS – Wärme & Leistung** zeigt Takt, Last, Temperatur, Leistung, Grafikkarte, Lüfter und ob jede Quelle liefert. Die Einrichtung endet nur mit Erfolg, wenn CPU-Temperatur und CPU-Leistung größer 0 ankommen; sonst nennt sie den Grund und nimmt Dienst und Firewall-Regel wieder weg.

**Ein Befehl je Rechner** (PowerShell als Administrator, veröffentlichte Repo-Fassung im `<Repo-Ordner>` des jeweiligen Rechners):

```powershell
# Sammelstelle (der Rechner mit Prometheus)
powershell -NoProfile -ExecutionPolicy Bypass -File '<Repo-Ordner>\tools\monitoring\sensoren\einrichten.ps1'
# Zweiter Rechner: <Netzname> = Name im Ziel des Jobs sensoren_mini, <IP> = IP-Adresse der Sammelstelle
powershell -NoProfile -ExecutionPolicy Bypass -File '<Repo-Ordner>\tools\monitoring\sensoren\einrichten.ps1' -LauschName '<Netzname>' -SammelstellenAdresse '<IP>'
```

Ohne Internet: `-Paket <Datei>` mit dem Paket `OhmGraphite-0.38.0.zip`; die Prüfsumme wird geprüft. PawnIO (Treiber zum Lesen der Fühler) lädt das Skript nur, wenn er fehlt oder älter als 2.0 ist.

**Einmalig auf der Sammelstelle: die zwei Jobs übernehmen** (PowerShell als Administrator). Nur der Block zwischen den Markern wird angehängt; die laufende Datei wird nie aus der Vorlage neu geschrieben, weil ihr Regel-Pfad abweichen kann. Voraussetzung: `scrape_configs` ist der letzte Abschnitt der laufenden Datei.

```powershell
& {
$ErrorActionPreference = 'Stop'
$repo = '<Repo-Ordner>'
$task = Get-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\'
$promtool = Join-Path (Split-Path $task.Actions[0].Execute.Trim('"')) 'promtool.exe'
if ($task.Actions[0].Arguments -notmatch '--config\.file="?([^"\s]+)') { throw 'Konfigurations-Pfad nicht lesbar: Abbruch' }
$konfig = $Matches[1]
$alt = [IO.File]::ReadAllText($konfig)
if ($alt -match 'KS-SENSOREN-ANFANG') { throw 'Jobs sind schon eingetragen: Abbruch' }
$vorlage = [IO.File]::ReadAllText("$repo/tools/monitoring/prometheus/prometheus.yml.vorlage")
$block = [regex]::Match($vorlage, '(?s)  # KS-SENSOREN-ANFANG.*?# KS-SENSOREN-ENDE').Value
if (-not $block) { throw 'Marker-Block fehlt in der Vorlage: Abbruch' }
$sicherung = "$konfig.vor-sensoren"
if (Test-Path -LiteralPath $sicherung) { throw "Sicherung $sicherung ist schon vorhanden: Abbruch" }
if (-not (Test-Path -LiteralPath $promtool)) { throw "promtool fehlt: $promtool" }
function Stop-Prom {
    Stop-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\'
    $ende = (Get-Date).AddSeconds(60)
    while (Get-NetTCPConnection -LocalPort 9090 -State Listen -ErrorAction SilentlyContinue) {
        if ((Get-Date) -ge $ende) { return $false }
        Start-Sleep -Seconds 1
    }
    $true
}
function Start-Prom { Start-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\' }
function Wait-Prom {
    $ende = (Get-Date).AddSeconds(180)
    do {
        try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 'http://127.0.0.1:9090/-/ready' | Out-Null; return $true }
        catch { Start-Sleep -Seconds 5 }
    } while ((Get-Date) -lt $ende)
    $false
}
function Wait-Jobs {
    $ende = (Get-Date).AddSeconds(60)
    do {
        try {
            $jobs = (Invoke-RestMethod -TimeoutSec 15 'http://127.0.0.1:9090/api/v1/targets?state=active').data.activeTargets.labels.job
            if ($jobs -contains 'sensoren' -and $jobs -contains 'sensoren_mini') { return $true }
        } catch { Write-Host "Ziele nicht lesbar: $($_.Exception.Message)" }
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $ende)
    $false
}
$pruefung = "$konfig.pruefung"
try {
    [IO.File]::WriteAllText($pruefung, $alt.TrimEnd() + "`n" + $block + "`n", (New-Object Text.UTF8Encoding $false))
    & $promtool check config $pruefung
    if ($LASTEXITCODE -ne 0) { throw 'promtool: Fehler, laufende Datei unverändert' }
    Copy-Item -LiteralPath $konfig -Destination $sicherung
    try {
        Copy-Item -LiteralPath $pruefung -Destination $konfig -Force
        if (-not (Stop-Prom)) { throw 'Port 9090 nach 60 s noch belegt' }
        Start-Prom
        if (-not (Wait-Prom)) { throw 'Prometheus nach 180 s nicht bereit' }
        if (-not (Wait-Jobs)) { throw 'Ziele sensoren und sensoren_mini fehlen nach 60 s' }
    } catch {
        $grund = $_.Exception.Message
        try {
            Move-Item -LiteralPath $sicherung -Destination $konfig -Force
            try { $null = Stop-Prom } finally { Start-Prom }
        } catch {
            throw "${grund}. Rückweg gescheitert: $($_.Exception.Message). Konfiguration und Aufgabe KS_prometheus prüfen, Sicherung (falls noch da): $sicherung"
        }
        throw "${grund}: Sicherung zurückgelegt, Aufgabe neu gestartet"
    }
} finally {
    if (Test-Path -LiteralPath $pruefung) { Remove-Item -LiteralPath $pruefung }
}
'Prometheus ist bereit, die Ziele sensoren und sensoren_mini sind vorhanden.'
}
```

Den Block als Ganzes einfügen: jeder Abbruch beendet ihn. Eine vorhandene Sicherung `<Konfiguration>.vor-sensoren` wird nie überschrieben. Scheitert etwas nach dem Sichern, legt der Block die Sicherung zurück (sie ist dann verbraucht, ein neuer Versuch ist möglich), startet Prometheus und nennt den ursprünglichen Grund.

Die Ansicht erscheint, sobald die veröffentlichte Fassung im Ordner liegt, den `provider.yaml` nennt.

**Rückweg:** je Rechner `einrichten.ps1 -Entfernen` (eigener Dienst, eigene Firewall-Regel und Programm-Ordner; ein Dienst aus einem anderen Ordner bleibt unberührt und wird gemeldet, Regel und Ordner gehen trotzdem; **PawnIO bleibt**, Deinstallation über die Windows-App-Liste). Jobs auf der Sammelstelle (PowerShell als Administrator): nur der Block zwischen den Markern wird aus der laufenden Datei geschnitten, spätere Änderungen bleiben. Keine alte Sicherung zurücklegen.

```powershell
& {
$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\'
$promtool = Join-Path (Split-Path $task.Actions[0].Execute.Trim('"')) 'promtool.exe'
if ($task.Actions[0].Arguments -notmatch '--config\.file="?([^"\s]+)') { throw 'Konfigurations-Pfad nicht lesbar: Abbruch' }
$konfig = $Matches[1]
$alt = [IO.File]::ReadAllText($konfig)
$muster = '(?s)[ \t]*# KS-SENSOREN-ANFANG.*?# KS-SENSOREN-ENDE[^\r\n]*(\r?\n)?'
if ($alt -notmatch $muster) { throw 'Marker-Block fehlt in der laufenden Datei: Abbruch' }
$sicherung = "$konfig.vor-rueckweg"
if (Test-Path -LiteralPath $sicherung) { throw "Sicherung $sicherung ist schon vorhanden: Abbruch" }
function Stop-Prom {
    Stop-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\'
    $ende = (Get-Date).AddSeconds(60)
    while (Get-NetTCPConnection -LocalPort 9090 -State Listen -ErrorAction SilentlyContinue) {
        if ((Get-Date) -ge $ende) { return $false }
        Start-Sleep -Seconds 1
    }
    $true
}
function Start-Prom { Start-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\' }
function Wait-Prom {
    $ende = (Get-Date).AddSeconds(180)
    do {
        try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 'http://127.0.0.1:9090/-/ready' | Out-Null; return $true }
        catch { Start-Sleep -Seconds 5 }
    } while ((Get-Date) -lt $ende)
    $false
}
$pruefung = "$konfig.pruefung"
try {
    [IO.File]::WriteAllText($pruefung, ($alt -replace $muster, ''), (New-Object Text.UTF8Encoding $false))
    & $promtool check config $pruefung
    if ($LASTEXITCODE -ne 0) { throw 'promtool: Fehler, laufende Datei unverändert' }
    Copy-Item -LiteralPath $konfig -Destination $sicherung
    try {
        Copy-Item -LiteralPath $pruefung -Destination $konfig -Force
        if (-not (Stop-Prom)) { throw 'Port 9090 nach 60 s noch belegt' }
        Start-Prom
        if (-not (Wait-Prom)) { throw 'Prometheus nach 180 s nicht bereit' }
    } catch {
        $grund = $_.Exception.Message
        try {
            Move-Item -LiteralPath $sicherung -Destination $konfig -Force
            try { $null = Stop-Prom } finally { Start-Prom }
        } catch {
            throw "${grund}. Zurücklegen gescheitert: $($_.Exception.Message). Konfiguration und Aufgabe KS_prometheus prüfen, Sicherung (falls noch da): $sicherung"
        }
        throw "${grund}: Sicherung zurückgelegt, Aufgabe neu gestartet"
    }
} finally {
    if (Test-Path -LiteralPath $pruefung) { Remove-Item -LiteralPath $pruefung }
}
# Die eben angelegte Sicherung wird nicht mehr gebraucht und darf keinen zweiten Lauf sperren.
Remove-Item -LiteralPath $sicherung
'Prometheus ist bereit, die Sensor-Jobs sind entfernt.'
}
```

Vor einer erneuten Übernahme die alte Datei `<Konfiguration>.vor-sensoren` umbenennen, sonst bricht der Übernahme-Block ab.

**Ebene B – Grenzen (Wert · Quelle · Folge).**

- Port **4445** · README-Beispiel von OhmGraphite · ein Anschluss je Rechner. Auch mit `localhost` zeigt `netstat` `0.0.0.0:4445`; ob von außen erreichbar, ist ungemessen. Die Regel `KS-Sensoren` erlaubt nur die Sammelstelle; schon vorhandene andere Freigaben hebt sie nicht auf.
- Abfrage alle **15 s** · `scrape_interval` der Vorlage · OhmGraphite liest die Fühler je Abfrage.
- Selbstprüfung bis **90 s**, je Abruf höchstens **10 s** · 90 s: Setzung (6 Abfrage-Takte), 10 s: Vorgabe `scrape_timeout` von Prometheus · Lesefehler werden bis zum Ablauf wiederholt, danach Abbruch mit Grund.
- Neustart des Dienstes nach jedem Absturz nach **60 s** (Windows wiederholt die letzte Aktion), Zähler-Rücksetzung nach 1 Tag · Setzung · bis zum Neustart ist `up` = 0.
- Löschen des Dienstes: bis **15 s** warten · Setzung (Windows löscht verzögert) · danach Abbruch, der Programm-Ordner bleibt.
- Löschen des Programm-Ordners: bis **15 s** jede Sekunde neu versuchen · Setzung (der beendete Dienst gibt Dateien verzögert frei) · danach Abbruch mit Grund.
- Bereitschaft von Prometheus nach der Übernahme: bis **180 s**, Abfrage alle **5 s** · Setzung (beim Start werden bis zu 30 Tage Daten eingelesen) · danach wird die Sicherung zurückgelegt.
- Stoppen von Prometheus: bis **60 s** auf den freien Port 9090 warten · Setzung · danach Abbruch.
- Ziele nach der Übernahme: bis **60 s**, Abfrage alle **5 s** · Setzung · fehlt `sensoren` oder `sensoren_mini`, wird die Sicherung zurückgelegt.
- Protokoll täglich, **7** Dateien · `NLog.config` im Paket · Platz begrenzt.
- **Last:** rund 0,5 s CPU-Zeit je 20 s und 146–156 MB Speicher · gemessen 2026-12-29 **ohne** Administrator-Rechte; mit Rechten ungemessen (Messweg: `process_cpu_seconds_total`, `process_working_set_bytes` der Jobs nach 10 min).

## Lastsicht (W-TESTGATE-LASTSICHT-1, M1–M4)

**Ebene A – für Hans.** Die Zeile „Lastsicht – Engpässe, Prozessstarts“ zeigt Engpässe neben der CPU und die Zahl der Programmstarts. Die gemeinsame Auskunft `python scripts/lastsicht.py startauskunft` (auch beim `build.py`-Start) liest nur und reserviert nichts. Davon getrennt lässt die Startkoordination alle Stellen einschließlich Helfern ab 80 % Last nach Einlass warten, nach Rang und dann Ankunft (Hans 2026-11-24, GL-2e #2860); Helfer stehen auf Rang 2 vor Landen.

**Ebene B – Reihen und Grenzen (Wert · Quelle · Folge).**

| Reihe | Art | Labels | Quelle / Bedeutung |
|---|---|---|---|
| `ks:cpu_kern_auslastung` | Regel | `core` | Auslastung je logischer CPU, **1m**-Rate |
| `ks:datentraeger_{lese,schreib}_latenz_sekunden` | Regel | `volume` (C:/D:/G:) | mittlere Latenz je Zugriff über **1m** (Zähler-Quotient, kein Quantil, nicht je Prozess) |
| `ks_prozessstart_total` | Zähler | `set`, `art`, `ergebnis` | Startversuche an instrumentierten KS-Stellen (`scripts/lastsicht.py`), Textfile `ks_last_<set>.prom`; `art` ∈ git/python/pytest/modell_cli/ks_werkzeug/andere, `ergebnis` ∈ erfolg/fehler/unbekannt |
| `ks_prozessstart_startspanne_sekunden_summe_total` · `…_anzahl_total` | Zähler | `set`, `art` | Startspanne = Aufruf der Popen-Fabrik bis Rückkehr mit Handle oder Startfehler, an **allen** instrumentierten Stellen (R1: auch die früheren `subprocess.run`-Stellen laufen über `lastsicht.run(subprocess.Popen, …)`); weder Laufzeit noch Bereitschaft |
| `ks_prozessstart_laufzeit_sekunden_summe_total` · `…_anzahl_total` | Zähler | `set`, `art` | Laufzeit = Rückkehr mit Handle bis Prozessende (`communicate`/`wait`), getrennt gemessen, nur an `run`-Stellen |
| `ks_cpu_sekunden_total` | Zähler | `set`, `art` | CPU-Sekunden (User + Kernel) des **ganzen Prozessbaums** je Ticket, auch beendeter Kurzläufer (Windows Job Object, `scripts/job_messung.py`, GL-18). `art` ∈ graph/gegencheck/cli_adapter/build/landen/andere = **Einstiegsart des äußersten Werkzeugs** (nicht die Startart oben); `sum by (set)` zählt nichts doppelt. Je neue Reihe steht zuerst `0.0` (Grundlinie für `increase()`) |
| `ks_ram_bytes` | Gauge | `set`, `art` | aktuell belegter Job-Speicher (`JobMemory`, Summe der lebenden Läufe), bei jeder 15-s-Abtastung; nach Laufende `0` |
| `ks_ram_zuletzt_sekunden` | Gauge | `set`, `art` | Unix-Zeit der letzten Speicher-Abtastung; ein abgestürzter Lauf lässt sie stehen (Frische-Filter, siehe unten) |
| `ks_cpu_messung_fehler_total` | Zähler | `set`, `art` | Messfehler (Job-Zuweisung oder -Lesung gescheitert; Log-Zeile `[lastsicht]`); Wert > 0 = Lücke, nie als 0 CPU gemeldet |

- **Prozessbaum je Ticket (GL-18):** Abfragen: CPU je Ticket `sum by (set) (increase(ks_cpu_sekunden_total[3h]))`; höchste abgetastete Belegung (nur frische Werte, Untergrenze der Spitze) `max_over_time((sum by (set) (ks_ram_bytes and on(set,art) (time() - ks_ram_zuletzt_sekunden < 45)))[3h:15s])`; Deckung `sum(increase(ks_cpu_sekunden_total[3h])) / sum(increase(windows_cpu_time_total{mode!="idle"}[3h]))` (Rest: Defender, WSL, Claude-App, nicht angeschlossene Werkzeuge). Messung nur unter Windows und mit `KS_TOR_TEXTFILE_DIR`; `KS_CPU_MESSUNG=aus` schaltet sie ab (Tests). Platz-Verfall und Frische 45 s = 3 Abtastintervalle. Eine neue Reihe eines Laufs unter 15 s kann ihre Grundlinie im selben Scrape verlieren: `increase()` ist dann eine Untergrenze, die Rohreihe enthält alles. Die Ansicht „KS – Last & Tor“ zeigt dazu die Zeile „Verbrauch je Ticket (GL-18)“ mit vier Feldern, die nur teilweise dieselben Abfragen sind: „CPU-Sekunden je Ticket“ und „Deckung“ sind die CPU- und Deckungs-Abfrage oben mit dem gewählten Zeitraum `$__range` statt `[3h]`; „CPU-Kerne je Ticket“ ist ein zusätzlicher Verlauf `sum by (set) (rate(ks_cpu_sekunden_total[5m]))` (festes 5-Minuten-Fenster); „RAM je Ticket (nur frische Werte)“ ist der Verlauf der jeweils aktuellen frischen Belegung `sum by (set) (ks_ram_bytes and on(set,art) (time() - ks_ram_zuletzt_sekunden < 45))`, nicht deren Höchstwert — für die höchste Belegung gilt weiter die `max_over_time`-Abfrage oben.
- **Export der Startzähler:** höchstens alle **15 s** je Prozess (= Abtastintervall; Quelle `prometheus.yml.vorlage`) und einmal beim Prozessende. Folge: ein Start zwischen zwei Abtastungen bleibt als Zähler-Zuwachs erhalten; ein hart beendeter Prozess verliert seinen letzten ungeschriebenen Zuwachs (fehlt, wird nie als 0 gemeldet). Ohne `KS_TOR_TEXTFILE_DIR` ist der Export aus; die Zahlen stehen dann nur im Laufbeleg (`messung.prozessstarts` im Publish-Beleg).
- **Kein Histogramm:** Bucket-Grenzen sind fachlich noch nicht begründet (F2-Bauhinweis); Anzahl und Summe zuerst, Mittelwert daraus.
- **Abdeckung:** nur instrumentierte KS-Startstellen (welle_merge, testgate, build, cli_adapter, welle_abschluss_engine, governance_engine). Verschachtelte Wrapper zählen dieselbe OS-Operation einmal (Thread-lokale Messtiefe). Nicht erfasst („Abdeckung unbekannt“, eigenes Panel, nie 0): der `welle_merge`-Selbsttest, Starts in Fremd-/Testmodulen, Werkzeugkinder der Modell-CLIs und der OS-Start der xdist-Worker (passiert in execnet). Keine OS-Vollabdeckung, kein Prozess-/Paketscan je Abtastung.
- **Startauskunft (M4):** `lastsicht.startauskunft` stellt **genau eine** Prometheus-Anfrage (Timeout `HTTP_TIMEOUT_SEKUNDEN`) und zeigt die Ressourcen; die Auskunft selbst sperrt und reserviert nichts. Das Warten schwerer Starts übernimmt getrennt die Startkoordination (unten).

**Ausrollen und Verbraucherbeleg.** Regeln: nach Veröffentlichung `promtool check rules` (Block oben) und Neustart der Aufgabe `KS_prometheus`. Dashboard-JSON: der Grafana-File-Provider liest den Hauptordner; ob die Änderung ohne Neustart erkannt wird, ist nicht belegt. P1-Beleg erst mit angemeldeter Grafana-Sitzung: Dashboard `ks-last-tor` öffnen, ein neues Panel der Zeile „Lastsicht“ mit Werten sehen und im Query-Inspector dieselbe PromQL wie im JSON bestätigen. `promtool`/JSON-Prüfung oder eine Prometheus-Direktabfrage ersetzen diesen Beleg nicht.

## Startkoordination (W7)

Gemeinsame Einlass-Stelle für schwere Starts (`scripts/startkoordination.py`, Plan
`docs/vorhaben/bau-system/1321-sys-pclast-01/BAUPLAN_SYS-PCLAST-01_GL-2d_Scharfschalten.md`).
**GL-2d (#1672): scharf nach Hans' Entscheid 2026-11-20** (#1321/7047707061),
**GL-2e (#2860): Rangfolge nach Hans' Wort vom 2026-11-24**
([Wellenplan](../../docs/vorhaben/bau-system/1321-sys-pclast-01/BAUPLAN_SYS-PCLAST-01_GL-2e.md)).
Alle acht Stellen (helfer, landen, gegencheck, build, cli_adapter, ci, graph_pytest, wecker)
warten bei Last; Hans (Rang 1) fragt nicht an.

- **Scharfer Modus:** `SCHWELLE = 80.0` (Hans, 2026-11-20/21): ab 80 % Last
  **nach Einlass** wartet der nächste schwere Start (`grenze`, auch bei Gleichheit).
  Last = höherer gültiger CPU-Wert aus Prometheus und psutil + Vorgriffe
  frischer Einlässe + eigener Vorgriff (GL-12).
  Rang: Helfer 2, Landen 3, Gegencheck 4, Bauen/Modell-CLI 5, lokale Tests/Wecker 6; innerhalb eines
  Rangs nach Nummer, kein Altern. Ein großer Vorderster hält kleinere Hintere auf.
  Vorgriff Helfer 0,7 Kerne (70/24 Prozentpunkte, obere Schranke aus Messung #1671),
  übrige 1 Kern (100/24), `ci` 5 Kerne (500/24), aus Messung #1671;
  `wecker` 2 Kerne (200/24), F1-Spitze 1,72 Kerne, GL-17B B6 (⚠ BAUCH bis
  Wirkungsmessung); Rang 6 für Wecker = sichtbarer Router-Entscheid.
  Ein Wecker-Platz gilt über den Lauf, befreit seine Modell-Kinder aber nicht;
  `landen` ist eine Router-Schätzung (ein pytest). Frische Einlässe zählen **75 s**
  (Alter < 75, E0), auch nach Freigabe. Die 4-Kern-Reserve ist nur im Mittel geschützt:
  p90-Ausreißer können kurz nur 2,6 Kerne frei lassen (Memo R9-E1, Weg a), keine Extra-Bremse.
  Gemeinsamer Leser ist `lastsicht.host_cpu_lesen()`: immer Prometheus und
  psutil, bei Gleichstand Prometheus; eine lesbare Quelle genügt. Direktfenster
  **0,5 s** je Lesen (Messbeleg `docs/belege/pclast/gl12_lastquellen_vergleich.md`),
  zusätzlich zum unveränderten Prometheus-HTTP-Timeout **2,0 s**.
  Einschwingzeit **75 s** (E0: Plateau nach 60 s plus 15-s-Prüfzyklus), nur nahe
  der Grenze: gemessene CPU + frische und eigene Vorgriffe + Zuschlag für **2,2 Kerne**
  (`100 * 2.2 / Kerne`: 9,2 Punkte bei 24 Kernen, 6,9 bei 32; #6172) ≥ Schwelle. Nach einem
  Bau-Lauf betrifft das den nächsten bei 24 Kernen/80 % ab 62,5 % CPU, bei 32 Kernen/90 %
  ab 76,9 %; darunter gibt es keine Einschwingpause.
  Pause nur für Rang 5/6 nach gleichem/höherem Rang; Rang 2/3/4 ohne Pause.
  Im Mischbetrieb zählt zusätzlich eine jüngere scharfe Marke ohne Rang (#1672).
  Prüfzyklus **15 s** (Prometheus-Scrape-Intervall), keine Warte-Frist.
- **Rückfall Beobachtung:** `SCHWELLE = None` in `scripts/startkoordination.py`;
  das fehlende Argument wird bei jeder Anfrage zur Laufzeit aufgelöst, ein ausdrückliches
  `schwelle=None` bleibt Beobachtung. Jeder Start läuft sofort; eine Messung vor
  der Nummer, außerhalb der Sperre. Unbekannte Messung heißt `messung_unbekannt`,
  aber im scharfen Modus wartet der Vorderste bei Doppel-Ausfall mit `grenze`,
  alle anderen mit `nicht_vorne`. Kein Zeitlimit: jeder Zyklus misst neu.
  Fehler-Art `messung` nennt beide Gründe, einmal je Anfrage auf stderr und
  in `fehler.jsonl`/`status().fehler_total` gezählt. Vorrang bleibt unverändert.
  Codeänderungen erreichen laufende fremde Prozesse erst nach Neustart/Rebase.
- **Helfer:** `helfer` steht auf Rang 2 (Hans 2026-11-24), wartet nach denselben
  Lastregeln und startet ohne Einschwingpause, sobald er vorn steht und hineinpasst.
  Jeder Einlass setzt eine Rang-2-Marke und bucht 75 s lang 70/24 Prozentpunkte;
  auch nach sofortiger Freigabe des Hook-Platzes bleibt dieser Vorgriff bestehen.
  Die CPU-Messung nutzt wie bei allen Stellen beide Quellen (`lastsicht.py`);
  unbekannte Last hält das scharfe Tor geschlossen. Nach einem Helfer-Einlass warten Rang 5/6 nahe der Grenze 75 s,
  Rang 3/4 nicht. **Systemgrenze:** seit Hans' Go vom 2026-11-24 stehen die Hook-Settings
  auf **600 s**, mit `statusMessage` „Helfer wartet auf Einlass (Last ab 80 %)“
  (Commit `0921a1eab`; Claude-Doku-Standard, Codex-Lauf ungeprüft). Bei Zeitüberschreitung
  startet der Helfer weiterhin ungezählt, jetzt erst nach 600 s. Vermutlich wirkt die
  Änderung erst in neu gestarteten Sitzungen; das Nachladen im Betrieb ist ungeprüft.
- **Notausgang:** vorhandenes `KS_START_KOORDINATION=aus`, nur auf Hans'
  Wort, nur pro Aufruf setzen, **nie in die Sitzung exportieren**. Sofortiger Start,
  laute stderr-Zeile und Zählung `grund=aus`; kein Grund-Text und keine Einschwing-Marke.
  Zusätzlich `KS_START_VORRANG=<Grund>` nur auf Hans' ausdrückliches Wort für genau
  einen Start: sofort an Reihe, Grenze und Pause vorbei, laut auf stderr, im Log und
  separat gezählt. Grund maximal **200 Zeichen** (Memo/Bestands-Fehlerlog); leer wird
  laut ignoriert. In Beobachtung nur protokolliert, nicht als Vorrang gezählt.
  Vorrang fragt die CPU-Messquelle nicht ab und steht nie als Wartender in der Reihe;
  der Einlass wird mit `cpu_prozent: null` protokolliert, auch bei hängender Messquelle.
- **Ordner:** `%ProgramData%\ks_startkoordination` (ohne Variable; `KS_START_DIR` nur für
  Tests). Dort `nr_*.json` (Wartende/Halter), `zaehler.json`, `zaehler_zusatz.json`,
  **`zaehler_rang.json`** (optionale neue Datei: `frische_einlaesse`,
  `letzter_einlass_rang`, `einlass_rang_total`) und `ereignisse.jsonl`
  (wächst unbegrenzt, keine Rotation). `python scripts/startkoordination.py status [--json]`
  zeigt Rang-Reihe mit Platz, Halter mit Rang, Modus, Ordner und Export-Ort.
  Nur `zaehler_zusatz.json` trägt `letzter_einlass_scharf`, geschrieben bei aufgelöster
  Schwelle ungleich `None` (bei unbekannter Messung gibt es dort keinen Einlass); alte Beobachtungsprozesse
  schreiben weiter nur `zaehler.json:letzter_einlass` und verlängern die Pause nicht.
  Die alten Zählerformen, Grund-Menge und `ks_start_queue.prom` bleiben unverändert; unbekannte
  künftige Gründe werden beim Lesen erhalten und laut gemeldet. Jeder neue Einlass
  protokolliert `warte_gruende` (Zyklen je Grund, `{}` bei Beobachtungs-/Fehlerwegen);
  neue Rang-Zähler stehen ausschließlich in `zaehler_rang.json` (atomar unter gleicher OS-Sperre).
- **Log Form 2:** `form: 2`, `ereignis: einlass` mit `nr`, `rang`, `modus`,
  `eintritt`/`eingelassen`, `wartezeit_sekunden`, `cpu_prozent`,
  `gebucht_prozentpunkte`, `vorgriff_summe_prozentpunkte`, `vorrang`,
  `warte_gruende` und `schatten_grund`. GL-12 ergänzt bei echter Messung
  `messquelle` (`prometheus`, `psutil`, `keine`) und `prometheus_fehlt` (bool),
  ohne die Log-Form zu ändern. Im Beobachtungsmodus ist
  der Schatten nur eine Einzelentscheidung unter Beobachtungsbedingungen, keine Aussage
  über Häufigkeit/Dauer späteren Wartens. `ereignis: freigabe` nennt getrennt
  `laufzeit_sekunden`, `nr`, `stelle`, `set`, `rang`. Leser filtern Einlass-Zeilen;
  alte Zeilen ohne `ereignis`/`form` gelten als Einlass, Rang aus der Tabelle.
  `kind` hat keinen Log-Eintrag; `kind`/`aus`/`fehler` keine Nummer oder Freigabe-Zeile,
  ihre Laufzeit ist unbekannt. Neueste Zeilen ohne Form zeigen einen alten Prozess an;
  älterer Bestand allein ist kein Mischbetriebssignal.
  Alte Nummern-Dateien mit dem früheren Feld `buchung` bleiben lesbar; es wird nicht
  mehr geprüft oder geschrieben. Alte Wartende behalten ihren gespeicherten Rang bis
  zum Einlass oder Prozessende; alte Marken wirken höchstens 75 s. Kein Umschreiben.
- **Metriken** (Textfile `ks_start_queue.prom` in `KS_TOR_TEXTFILE_DIR`; fehlt die
  Variable, ist der Export aus und das steht in der Meldung des Prozesses):
  `ks_start_wartend{stelle,set,runner}`, `ks_start_eingelassen{stelle,set,runner}`
  (`runner` = CI-Runner-Name aus `scripts/runner_namen.py`, z. B. `ks-mini-test-1`/`ks-mini-test-2`, leer ausserhalb der CI),
  `ks_start_aeltester_wartender_sekunden{stelle}`, `ks_start_stand_zeitpunkt_seconds`,
  `ks_start_einlass_total{stelle,grund}` (Gründe: `beobachtung`, `frei`,
  `messung_unbekannt`, `aus`, `fehler`). Keine Prozess-ID, kein Befehl; je Stelle werden
  alle Gauges auch mit 0 geschrieben.
  Zusätzlich **`ks_start_rang.prom`** im selben Textfile-Ordner:
  `ks_start_vorrang_total{stelle}` (alle Stellen, auch 0) und
  `ks_start_rang_stand_zeitpunkt_seconds`. Alte Prozesse überschreiben nur die alte Datei;
  die Vorrang-Zählung bleibt stehen. Der Exporter liest bereits mehrere `.prom`-Dateien
  aus dem Ordner; keine Konfigurationsänderung erforderlich.
- **Grafana „KS – Last & Tor“, Zeile „Startkoordination (W7)“:** „Wartende Starts“
  (Verlauf), „Alter des ältesten Wartenden“, „Wer wartet“ (Tabelle Stelle/Set/Runner), „Wer läuft (eingelassen)“ (Tabelle Stelle/Set/Runner/Anzahl),
  Panel 44 „Einlässe je Stunde nach Grund und Vorrang gesamt“ (Vorrang als absoluter
  Zähler je Stelle, nicht Stundenrate), „Alter des Standes der Warteschlange“.
  Die Stundenrate lässt `wecker` und `engine` im GL-47-Mischbetrieb aus: ältere
  Ordner exportieren diese Zähler nach der Umbuchung als 0 und erzeugten so
  scheinbare Neustarts bei `increase`. Wieder aufnehmen, wenn der Zähl-Aufruf
  in [11p](../../docs/tech/scripts/11p_startkoordination.md#versions-mischung-gl-47)
  keinen Ordner ohne `CODE_STAND` mehr nennt; Ereignis-Log und Status enthalten
  die Einlässe weiter.
- **Grenze:** Ohne laufenden Teilnehmer schreibt niemand neu; es steht der **letzte
  Stand** (siehe Stand-Alter). Lesung unter Last fällt oft aus (E0: 11 von 138); das
  war im alten Stand `messung_unbekannt`. Seit GL-12 zählt bei einer Lücke die
  zweite Quelle; fallen beide aus, wartet das scharfe Tor mit `grenze` und
  zählt Fehler-Art `messung` einmal je Anfrage. `messung_unbekannt` bleibt für
  Beobachtung und historische Ereignisse lesbar. Ist der Ordner selbst unbeschreibbar, läuft der
  Start laut weiter und kann nicht gezählt werden; eine gestörte Sperre ist zählbar.
  Inhaltlich kaputte Nummern-/Zähler-Dateien (falsche Form) zählen wie unlesbare.
  Jeder Fehlerfall (Sperre/Ordner, unlesbare Nummern-Datei, Löschfehler, Elternkette,
  Export, `zusatz` = Schreibfehler von `zaehler_zusatz.json` oder `zaehler_rang.json`) läuft laut über stderr und wird als Zeile in `fehler.jsonl` im Ordner gezählt
  (nur angehängt, ohne Sperre, damit auch ein Sperrfehler zählbar ist); sichtbar in
  `status` (`fehler_total`), **noch nicht** als Grafana-Metrik (Folgepunkt). Ist selbst
  der Ordner unbeschreibbar, steht „NICHT gezaehlt“ laut da. Eine unlesbare Nummern-Datei
  wird nie übersprungen: der eigene Start läuft mit Grund `fehler`, niemand wird vorbeigelassen.
- **Ausrollen:** Der Grafana-Provider liest den Hauptordner; die Felder erscheinen erst
  nach dem Landen. Kein Prometheus-Regel-Touch, kein Neustart vorgesehen. P1-Beleg
  (Felder in angemeldeter Grafana sehen) steht aus.

## Instrumentierter CI-Testbaum (SYS-PCLAST-01 W3-E1)

Die neue Sicht zählt die CPU-Zeit zugeordneter CI-Testprogramme auch nach ihrem
Ende. Sie ist **nicht** die vollständige kausale Testlast: lokale Starts bleiben
unverändert; WMI/Breakaway sind noch nicht gegengeprüft. `tests_python` bleibt
Python-Prozesssicht. Beide Ansichten überschneiden sich: niemals addieren.

**Liefervertrag (noch kein echter Runner-/UI-Abnahmebeleg):** Nur der self-hosted
Zweig von `Testlauf (Bau-Auswahl)` ruft `scripts/testlast_erfassung.py` mit dem
Interpreter `$env:KS_PY` auf. Schritt-Env: `KS_TESTBAUM_RUNNER=${{ runner.name }}`,
`KS_TOR_TEXTFILE_DIR=C:\prometheus\textfile` (bestehender Pfad aus Etappe 2,
Zeile 104 oben). Keine Repository-Variable, kein Konto-/Dienst-Env-Umbau.
Hosted und lokale Teststarts bekommen keine Instrumentierung oder Startsperre.
`KS_PY` war im Bau-Worker nicht gesetzt; dessen pywin32-Import ist deshalb
ausdrücklich kein Verfügbarkeitsnachweis unter dem echten Runner-Interpreter.

Je registriertem Runner (Namen: `scripts/runner_namen.py` `NAMEN_ERFASSUNG`, je ein Job gleichzeitig) schreibt
genau ein Beobachter `ks_testbaum_<runner>.state.json` und
`ks_testbaum_<runner>.prom` im ausdrücklich übergebenen absoluten Zielordner.
Er bleibt außerhalb des Jobs: suspendierten echten Root erzeugen, zuweisen,
fortsetzen, Accounting während Root-Leben und nach Root-Ende lesen, Handles
schließen. Keine PID-Neuöffnung, kein Kill-on-close, kein Nachläufer-Warten.
Aktive Reste am Root-Ende heißen `aktive_kinder_beim_rootende`, nicht final.
Explizites Breakaway bleibt erlaubt; Assign-/Import-/Rechtefehler werden laut
gemeldet, der Test läuft einmal weiter und behält seinen Exitcode.

**Bekannte Windows-Grenze – verzögerte Accounting-Spülung:** CPU-Zeiten können
bei der Abfrage nach Root-Ende von den Zeiten unabhängig gehaltener
Prozesshandles abweichen, auch bei `ActiveProcesses == 0`. Belegt ist die
Abweichung, nicht ihr genauer Spülverlauf oder ein Konvergenzzeitpunkt
(`plan/_runtime/ticket-1437_e1_auditfix_r3_sub_bericht.md:106–155`). Die dort
abgerufenen Microsoft-Verträge nennen keine garantierte Spül-Barriere.
`final=True` bleibt der unveränderte Abschluss dieses Adapterstands bei
Root-Ende ohne aktive Mitglieder, **kein Beweis einer vollständigen CPU-Endsumme**.
Aktive Kinder bleiben `final=False` mit Gap; dieser Vertrag wird nicht gelockert.
`messzeit` / `ks_testbaum_erfasst_zeitpunkt_seconds` bezeichnet den Zeitpunkt
der Accounting-Abfrage, nicht einen bestätigten Spülabschluss. Auch der
15-s-Takt und die Frischeanzeige unten garantieren keinen solchen Abschluss.
Die exakten Windows-Testvergleiche bleiben unverändert als Diagnose: Abweichungen
können sie rot machen; ein Nullvergleich beweist nicht „Differenz immer null“.
Dieser Pilotanspruch entfällt. Es gibt daraus keine Toleranz, keinen neuen
Schwellwert, Retry oder Wartezeit; kein vierter Fix und kein Planwechsel.
W3-A4/E1-A bleiben bis zur echten Gegenprobe offen.

**Reihen:** `ks_testbaum_cpu_seconds_total{ursprung="ci",runner="ks-mini-test-1|ks-mini-test-2|ks-mini-test-3|ks-mini-test-4|ks-mini-test-5|ks-mini-test-6|ks-mini-vortest-1|ks-mini-vortest-2",mode="user|kernel"}`
ist der laufübergreifende Zähler in CPU-s (Windows-Ticks / **10000000**, 100 ns).
Gauges mit denselben Kanal-Labels ohne Mode:
`ks_testbaum_erfasst_zeitpunkt_seconds` (letzte erfolgreiche Accounting-Abfrage),
`ks_testbaum_generation_zeitpunkt_seconds` (Beginn der Messgeneration),
`ks_testbaum_aktiv` und `ks_testbaum_erfassung_vollstaendig` (0/1).
Nicht gemessene Zeit fehlt, niemals Ersatz 0. Vollständigkeit bleibt wegen der
noch offenen WMI/Breakaway-Gegenprobe **0**; 1 würde nur abgeschlossene,
zugeordnete Mitglieder bezeichnen, niemals die ganze Hostlast.

JSON ist die alleinige Summen-/Deltaautorität, inklusive Laufidentität,
Root-PID+CreationTime, Zeiten, ActiveProcesses und generationsweit klebendem Gap.
Nach offenem Vorgänger fehlt eventuell Ende-CPU: keine PID neu öffnen oder
schätzen. Beschädigte/erkennbar nach Vorbetrieb fehlende Snapshots werden nicht
nullinitialisiert; Original erhalten, Wiederherstellung/ausdrücklich neue
Generation durch Router. Sind sämtliche Spuren eines früheren Kanals entfernt,
kann der Adapter dies nicht von Erstbetrieb unterscheiden; daher State und
Backups niemals als Betriebsroutine entfernen. Erstbetrieb startet eine neue
Generation mit 0 ohne Aussage über frühere CPU.
JSON atomar committen, **danach** denselben Commit vollständig in
`.publish.txt` schreiben/validieren und per `os.replace` zu `.prom` machen.
Kein direktes `atomic_write_text(.prom)` und keine `.prev.prom`-Doppelreihen.
JSON-Commit vor Exportfehler wird beim nächsten Update erneut gerendert, nie
doppelt addiert. Windows-Parent-fsync fehlt im bestehenden Wrapper; kein
Hard-Crash-Verlustfreiheitsversprechen. Bestehende Rename-Retries: maximal 5,
Pausen 0,01/0,02/0,04/0,08 s (zusammen 0,15 s); finaler Prom-Replace ohne Retry.

**Zeit/Anzeige:** Updates bei Start/Ende und im bestehenden **15-s-Takt**;
nach **30 s = 2×15 s** ohne erwartetes aktives Update veraltet, kein Stop/TTL.
Rule `ks:testbaum_cpu_kerne` nimmt zuerst jede **60-s-Einzelrate**, dann summiert
sie Mode je Runner ohne Prozessinfo-Join. Eine Probe ergibt noch keine Rate;
Generationen jünger als 60 s werden nicht als gesicherte Rate angeboten.
Lastsicht liefert `tests_baum_kerne` nur mit beiden gültigen Kanälen, daneben
`tests_baum_status` mit Messzeit/Generation/Aktiv/Vollständigkeit je Kanal;
fehlend/stale heißt unbekannt, bekannte Grenzen unvollständig. Dashboard zeigt
Untergrenzen je Kanal, exakte letzte CPU-s getrennt von geglätteten Kernen und
den zuletzt veröffentlichten Stand. Alte ruhende Datei bestätigt keinen
aktuellen Lauf. Bei totalem Schreibausfall ist nur stderr/Laufprotokoll als
neuer Fehlerbeleg garantiert; Collector-Fehler und Frische mitprüfen.

**Router-Halt vor externer Aktivierung:** NetworkService / echtes `$env:KS_PY`,
pywin32, nested Zuweisung, Schreibrechte und tatsächlichen textfile-Collector
prüfen. P1 bewies nur Prometheus-Lesbarkeit. Fehlende Rechte, Installation oder
Task-Änderung vorlegen, niemals automatisch ausführen. Nach regulärem Landen
effektive Rule-/Target-/Providerpfade selektiv prüfen (aktive Prometheus-Datei
`C:/prometheus/prometheus.yml`, Vorlage ersetzt sie nicht automatisch).
Externen Nicht-Secret-Konfigstand reversibel sichern, Diff und
`promtool check rules/config`; keine globale Vorlagenkopie. Rules benötigen
laut Bestand Neustart `KS_prometheus`: **gesonderter Halt**, da Messzeit
unwiederbringlich verloren geht. Exporter-Neustart nur bei belegtem Bedarf,
ebenfalls vorlegen. Nichts davon wurde hier ausgeführt.

Danach echten Pfad Textfile → `localhost:9182/metrics` → Prometheus-Scrape/Rule
→ `lastsicht startauskunft --json` → angemeldetes Dashboard `ks-last-tor` samt
Query-Inspector prüfen. Provider-Neuladen ohne Neustart ist nicht belegt.
JSON/PromQL-Parse ersetzt dies nicht. W3-A4/E1-A bleiben bis gleichem realen
Messfenster und Abdeckungsgegenprobe offen. Reißleine: self-hosted Aufruf auf
ursprünglichen pytest-Aufruf zurücknehmen, neue Anzeige nicht verfügbar nennen,
extern gesicherten Konfigstand reversibel zurücknehmen; nötige Neustarts erneut
vorlegen. Keine Messdatei löschen, laufende Tests nicht abbrechen, Hostformel
unverändert lassen.

## Razer-Laptop als zweiter Prüfrechner (GL-11 E3)

**Keine neue Anleitung.** Es gelten die vorhandenen Fundstellen (Flags vor dem Einsatz gegen `.\config.cmd --help` des heruntergeladenen Pakets lesen, nicht gemessen):

- `config.cmd`-Aufruf, Schleife und Dienst-Konto-Fall (Win32-Fehler 1068, `sc.exe config <dienst> obj= 'NT AUTHORITY\NetworkService'`): `_archive/vorhaben/BAUPLAN_SYS-ZIELBILD-01_W-ZIELBILD-FREMDKOPIE.md:194,196-217`.
- Schreibsperre und Dienst-Konto-Kennung: `docs/vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01.md:288,292`.

Nur die **Razer-Abweichungen** gelten zusätzlich:

- **Runner-Namen** (Quelle `scripts/runner_namen.py`): Am Razer sind keine Runner eingetragen; auf sie wurde am 2026-12-29 verzichtet. Die Dienste der Alt-Namen (`ks-pc`, `ks-pc-2`, `ks-vortest-1`, `ks-vortest-2`) sind gelöscht, die Namen nicht neu vergeben.
- **Python 3.12** in `C:\ks-runner-py`; `psutil` muss im Python der Hooks und Sitzungen installiert sein (die Bremse liest sonst nur Prometheus).
- **Schreibsperre-Pfad:** Maschinen-Umgebungsvariable `KS_RUNNER_SPERRPFAD` = `C:\ks\Bau_System` (Handgriff Hans; der Runner-Dienst sieht sie erst nach seinem Neustart). Die Workflow-Proben in `.github/workflows/ks-tests-pc.yml` lesen den Pfad daraus; ohne die Variable gilt der im Workflow eingetragene Haupt-PC-Pfad, und fehlt der Ordner, ist die Probe rot.
- **Prometheus-Vorlage:** `prometheus.yml.vorlage` trägt den Platzhalter `@@KS_REPO@@`; die Einsetz-Zeilen oben (Abschnitt Reihenfolge) setzen den Repo-Ordner des Rechners ein (Razer: `C:/ks/Bau_System`).

### Razer: Lastmessung einrichten (GL-11 E4, Ticket #3589)

**Ebene A – für Hans.** Am Razer laufen noch kein Exporter und kein Prometheus. Ohne sie sieht der Razer seine eigene Last nur über psutil; die Lastsicht, die Erfassung der CI-Last und die Tor-Zeilen (`ks_tor_*`) fehlen. Der Block unten richtet beides wie am Haupt-PC ein: dieselben Versionen, dieselben Aufgaben-Namen, nur am Razer selbst erreichbar (`127.0.0.1`).

**Ebene B – Technik.** Ist-Stand: `docs/belege/pclast/gl22_razer_einrichtung.md`. Werte (Wert · Quelle · Folge):

- Prometheus **3.14.0** (Zip `prometheus-3.14.0.windows-amd64.zip`) · Kopf von `prometheus/prometheus.yml.vorlage` (Haupt-PC-Stand) · gleiche Regeln und Abfragen auf beiden Rechnern.
- windows_exporter **0.31.8** als einzelne `.exe`, nicht das MSI (das MSI installiert den Exporter als eigenen Windows-Dienst, Projekt-README `prometheus-community/windows_exporter`; hier startet ihn die Aufgabe) · Haupt-PC-Stand (`/metrics`, gemessen 2026-11-18, `_archive/vorhaben/BAUPLAN_SYS-WORKER-01_W6b_Windows-Aufgaben.md:88`) · keine zweite Exporter-Instanz.
- Sammler `cpu,memory,logical_disk,physical_disk,os,system,process,textfile`, `--collector.process.counter-version=1`, nur `127.0.0.1:9182` · Argumente der Haupt-PC-Aufgabe (Etappe 2 oben) · gleiche Metrik-Namen.
- Aufbewahrung 30 Tage / 20 GB · Admin-Block oben · am Razer 114 GB frei (2026-12-04); wird eine Grenze erreicht, löscht Prometheus die ältesten Daten.
- Neustart der Aufgaben bei Absturz 3-mal im Abstand von 1 Minute · Haupt-PC-Muster `_archive/plan/protokolle/PROT_2026-09-29_set-r-5.md:62` · danach bleibt die Aufgabe aus und `up` zeigt 0.
- Wartezeit 20 s vor der Kontrolle · gewählt, etwas mehr als ein Abtast-Takt (15 s) · ist die `up`-Abfrage leer, nach 30 s wiederholen; das ist kein Fehler.
- `KS_TOR_TEXTFILE_DIR` = `C:\prometheus\textfile` als **Maschinen**-Variable · Auftrag #3589 · gilt für Hans' Sitzungen und die Runner-Dienste (die Workflows setzen den Wert zusätzlich selbst, `ks-tests-pc.yml`, `ks-vortest.yml`).
- Rechte am Textfile-Ordner: geerbt von `C:\` (Authentifizierte Benutzer: Ändern; am Razer `icacls C:\` → `(OI)(CI)(IO)(M)`, gemessen 2026-12-06), wie am Haupt-PC (`docs/belege/startkoordination/e0_messproben.md:101`) · der Runner-Dienst (NetworkService) darf dort schreiben.

**Handgriff Hans — ein Admin-PowerShell-Block, einmalig am Razer** (normale Administrator-Konsole, nicht die ISE). Bricht der Block mittendrin ab, den halb angelegten Ordner `C:\prometheus` verschieben und angelegte Aufgaben abmelden, dann neu starten. Vorher `C:\ks\Bau_System` auf den veröffentlichten `main`-Stand bringen (die Regel-Datei wird von dort gelesen).

```powershell
$ErrorActionPreference = 'Stop'
$repo = 'C:/ks/Bau_System'; $ziel = 'C:\prometheus'
if (Test-Path -LiteralPath $ziel) { throw "$ziel gibt es schon: Abbruch (Ist-Stand klaeren, nichts ueberschreiben)" }
if (Get-ScheduledTask -TaskName 'KS_windows_exporter','KS_prometheus' -ErrorAction SilentlyContinue) { throw 'KS-Aufgabe gibt es schon: Abbruch' }
New-Item -ItemType Directory -Path $ziel, "$ziel\textfile", "$ziel\data" | Out-Null
$tmp = Join-Path $env:TEMP 'ks_prom_einrichtung'; New-Item -ItemType Directory -Force $tmp | Out-Null
Invoke-WebRequest -UseBasicParsing 'https://github.com/prometheus/prometheus/releases/download/v3.14.0/prometheus-3.14.0.windows-amd64.zip' -OutFile "$tmp\prom.zip"
Expand-Archive "$tmp\prom.zip" $tmp -Force
Copy-Item "$tmp\prometheus-3.14.0.windows-amd64\*" $ziel -Recurse
Invoke-WebRequest -UseBasicParsing 'https://github.com/prometheus-community/windows_exporter/releases/download/v0.31.8/windows_exporter-0.31.8-amd64.exe' -OutFile "$ziel\windows_exporter.exe"
& "$ziel\promtool.exe" check rules "$repo/tools/monitoring/prometheus/ks_gruppen.rules.yml"
if ($LASTEXITCODE -ne 0) { throw 'promtool: Regeln fehlerhaft, Abbruch' }
$text = (Get-Content -LiteralPath "$repo/tools/monitoring/prometheus/prometheus.yml.vorlage" -Raw).Replace('@@KS_REPO@@', $repo)
[System.IO.File]::WriteAllText("$ziel\prometheus.yml", $text, (New-Object System.Text.UTF8Encoding $false))
& "$ziel\promtool.exe" check config "$ziel\prometheus.yml"
if ($LASTEXITCODE -ne 0) { throw 'promtool: Konfiguration fehlerhaft, Abbruch' }
$p = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\hansh" -LogonType S4U -RunLevel Limited
$t = New-ScheduledTaskTrigger -AtStartup
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$a1 = New-ScheduledTaskAction -Execute "$ziel\windows_exporter.exe" -WorkingDirectory $ziel -Argument '--collectors.enabled="cpu,memory,logical_disk,physical_disk,os,system,process,textfile" --collector.process.counter-version=1 --web.listen-address=127.0.0.1:9182 --collector.textfile.directories="C:\prometheus\textfile"'
$a2 = New-ScheduledTaskAction -Execute "$ziel\prometheus.exe" -WorkingDirectory $ziel -Argument '--config.file=C:\prometheus\prometheus.yml --storage.tsdb.path=C:\prometheus\data --storage.tsdb.retention.time=30d --storage.tsdb.retention.size=20GB --web.listen-address=127.0.0.1:9090'
Register-ScheduledTask -TaskName 'KS_windows_exporter' -TaskPath '\' -Action $a1 -Trigger $t -Principal $p -Settings $s | Out-Null
Register-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\' -Action $a2 -Trigger $t -Principal $p -Settings $s | Out-Null
[Environment]::SetEnvironmentVariable('KS_TOR_TEXTFILE_DIR', 'C:\prometheus\textfile', 'Machine')
Start-ScheduledTask -TaskName 'KS_windows_exporter' -TaskPath '\'
Start-ScheduledTask -TaskName 'KS_prometheus' -TaskPath '\'
Start-Sleep -Seconds 20
Get-ScheduledTask -TaskName 'KS_*' | Select-Object TaskName,State
(Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 'http://127.0.0.1:9182/metrics').Content -split "`n" | Select-String 'collector_success\{collector="textfile"\}'
(Invoke-RestMethod 'http://127.0.0.1:9090/api/v1/query?query=up').data.result | ForEach-Object { "$($_.metric.job) $($_.value[1])" }
```

Erwartet: beide Aufgaben `Running`; `collector_success{collector="textfile"} 1`; `up` = 1 für `prometheus` und `windows`. Für `otelcol` ist 0 richtig, solange am Razer kein Sammel-Dienst läuft (Abschnitt „Zweiter Rechner“ unter Langfuse). Der Download-Ordner `%TEMP%\ks_prom_einrichtung` bleibt liegen; ihn wegzuräumen ist Deine Wahl.

**Abnahme (Set, nach dem Block, in einem frischen Terminal):** Die Zeile `[startkoordination]` eines `cli_adapter.py`-Laufs zeigt einen Prometheus-Wert statt „Prometheus ohne Wert“ und keinen Hinweis „Export aus“; `http://127.0.0.1:9090/api/v1/query?query=ks:host_cpu_prozent` liefert einen Wert. Grafana gibt es am Razer nicht.

**Rückweg:** `Stop-ScheduledTask` und `Unregister-ScheduledTask` für `KS_prometheus` und `KS_windows_exporter`, Maschinen-Variable `KS_TOR_TEXTFILE_DIR` leeren, `C:\prometheus` verschieben.

### Razer: Runner anmelden (GL-11 E5, Ticket #3589)

**Ebene A – für Hans.** Auf die sieben Runner am Razer wurde am 2026-12-29 verzichtet; sie waren nie eingerichtet. Der Block bleibt als Vorlage stehen und wird nicht ausgeführt. Vor einer späteren Einrichtung müssen die Namen zuerst in `config/rechner.json` und im Regex in `prometheus/ks_gruppen.rules.yml` eingetragen werden. Erst nach Einrichtung nimmt der Razer Prüfaufträge von GitHub an. Das Anmelde-Token ist ein Zugangsdatum: nur Du führst den Block aus, das Token steht in keiner Datei und in keiner Ausgabe (kurz sichtbar ist es nur in der Befehlszeile von `config.cmd`, wie beim Haupt-PC-Muster).

**Ebene B – Technik.** Ist-Stand: `docs/belege/pclast/gl22_razer_einrichtung.md`. Werte:

- Vorlage für sieben Runner: `ks-razer-test-1`, `-2` (`ks-test`), `ks-razer-gate-1` bis `-3` (`ks-gate`), `ks-razer-vortest-1`, `-2` (`ks-vortest`) · Plan GL-11 E5 (volle Zahl) · die Namen sind derzeit nicht in der Erfassung eingetragen.
- `KS_TEST_PYTHON` = `C:\ks-runner-py\Scripts\python.exe` (Maschine) · Suchreihenfolge in `.github/actions/ks-runner-python/action.yml` · ohne sie nähme der Job `C:\Program Files\Python312\python.exe` ohne Test-Pakete.
- Ordner je Runner `C:\ks-runner\<name>`, Dienst-Konto `NT AUTHORITY\NetworkService` mit dem `sc.exe`-Nachzug (Win32-Fehler 1068 auf deutschem Windows) · `_archive/vorhaben/BAUPLAN_SYS-ZIELBILD-01_W-ZIELBILD-FREMDKOPIE.md:194-217`.
- Schreibsperre auf ganz `C:\ks` statt nur `C:\ks\Bau_System` · am Razer liegen dort auch die Ticket-Ordner (`C:\ks\Bau_System.worktrees`) und Werkstücke, die die heutige Sperre nicht deckt; am Haupt-PC deckt die Sperre auf den übergeordneten Projekte-Ordner alles · die Probe über `KS_RUNNER_SPERRPFAD` bleibt gültig (die Sperre wird geerbt).
- Fork-Pull-Requests (#3023): Alle `pull_request`-Jobs auf eigenen Runnern verlangen `head.repo.full_name == github.repository` (`ks-gate-push.yml`, `ks-papier.yml`, `ks-vortest.yml`, `ks-tests-pc.yml`); fremder Code läuft auf keinem eigenen Runner, auch nicht am Razer.

**Handgriff Hans — Admin-PowerShell am Razer** (normale Administrator-Konsole, nicht die ISE; Schalter vorher mit `.\config.cmd --help` des geladenen Pakets gegenlesen; das Token kommt je Runner frisch aus `gh`). Bricht die Schleife ab, den Ordner des betroffenen Runners verschieben (ist er schon bei GitHub registriert, erst `config.cmd remove`) und den Block mit den übrigen Namen neu starten:

```powershell
$ErrorActionPreference = 'Stop'
[Environment]::SetEnvironmentVariable('KS_TEST_PYTHON', 'C:\ks-runner-py\Scripts\python.exe', 'Machine')
icacls 'C:\ks' /deny '*S-1-5-20:(OI)(CI)(W,D,DC)'
if ($LASTEXITCODE -ne 0) { throw 'icacls: Sperre nicht gesetzt, Abbruch' }
$namen = [ordered]@{ 'ks-razer-test-1'='ks-test'; 'ks-razer-test-2'='ks-test'; 'ks-razer-gate-1'='ks-gate'; 'ks-razer-gate-2'='ks-gate'; 'ks-razer-gate-3'='ks-gate'; 'ks-razer-vortest-1'='ks-vortest'; 'ks-razer-vortest-2'='ks-vortest' }
$v = (gh api repos/actions/runner/releases/latest --jq .tag_name).TrimStart('v')
$paket = 'C:\ks-runner\_paket'; New-Item -ItemType Directory -Force $paket | Out-Null
Invoke-WebRequest -UseBasicParsing "https://github.com/actions/runner/releases/download/v$v/actions-runner-win-x64-$v.zip" -OutFile "$paket\runner.zip"
foreach ($name in $namen.Keys) {
  $d = "C:\ks-runner\$name"
  if (Test-Path -LiteralPath $d) { throw "$d gibt es schon: Abbruch" }
  New-Item -ItemType Directory $d | Out-Null; Expand-Archive "$paket\runner.zip" $d; Set-Location $d
  $tok = gh api -X POST repos/Hans-Henschel/kalter-stern/actions/runners/registration-token --jq .token
  if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($tok)) { throw 'Kein Anmelde-Token von gh: Abbruch' }
  .\config.cmd --unattended --url https://github.com/Hans-Henschel/kalter-stern --token $tok --name $name --labels $namen[$name] --work _work --runasservice --windowslogonaccount "NT AUTHORITY\NETWORK SERVICE"
  Remove-Variable tok
  $dienst = (Get-Service "actions.runner.*.$name").Name
  sc.exe config $dienst obj= "NT AUTHORITY\NetworkService"
  Start-Service $dienst
}
Get-Service 'actions.runner.*' | Select-Object Name,Status
gh api repos/Hans-Henschel/kalter-stern/actions/runners --jq '.runners[]|.name+" "+.status'
```

`Cannot start the service` nach `config.cmd` ist erwartet (Dienst-Konto-Fall oben); `Start-Service` danach muss gelingen. Die sieben neuen Namen stehen `online` in der Liste.

**Danach (Wechsel-Ablauf `docs/referenz/REFERENZ_Runner-Zustand.md`):** Kontroll-Lauf `gh workflow run ks-tests-pc.yml --ref main -f weg=lokal -f kontroll=true`, bevor neue Pull-Requests in die Warteschlange gehen; die Jobs-API des Laufs zeigt einen `ks-razer-*`-Namen in `runner_name` (Funktions-Beispiel 1 des Plans GL-11). Die Zeilen `Runner-Zustand` melden am Razer Abweichungen (anderer Sperrpfad, andere Dienstzahl), ohne rot zu werden: die Soll-Datei beschreibt heute nur einen Rechner. Erst danach am Haupt-PC überzählige Dienste anhalten (Plan GL-11 E5, Schritt 2).

**Rückweg:** je Runner im Ordner `.\config.cmd remove --token <neues Entfern-Token>` (Hans), oder nur die Dienste anhalten; `icacls 'C:\ks' /remove:d '*S-1-5-20'` hebt die neue Sperre auf (die alte auf `C:\ks\Bau_System` bleibt).

## Kurzlebige Prozesse (GL-4b)

**Ebene A – für Hans.** Sehr kurze Programme (git, bash, gh …) starten und enden zwischen zwei 15-s-Proben; der Exporter sieht sie fast nie (nur wenn ein Scrape zufällig in ihre Lebenszeit fällt), ihre Last fehlt in der Prozess-Zuordnung. Ein kleiner Dauer-Beobachter (`docs/befunde/w8_ruhe/startmessung.py`, Dauer-Modus) schaut alle 2 Sekunden nach (gewählter Takt, siehe Takt-Wahl unten), zählt die CPU-Zeit solcher Programme (Lebensdauer unter 15 s) und schreibt sie in eine Messdatei, die Prometheus mitliest. Es ist eine **Untergrenze** (zwischen zwei Blicken Gestartetes fehlt). Die Aufgabe legst nur Du an (unten), sie ist erst nach Deinem Handgriff aktiv.

Nachfolger in der Werkzeug-Kopie ist `scripts/kurzlebig_messen.py` (gleiche Schalter und Reihen-Namen; die
Aufgabe stellt `scripts/aufgaben_umstellen.py` um, `docs/tech/scripts/16_2_aufgaben_umstellen.md`).

**Ebene B – Technik.** Metriken (Textfile `C:\prometheus\textfile\ks_kurzlebig.prom`, alle 15 s atomar neu geschrieben, Zähler seit Skriptstart):

- `ks_kurzlebig_cpu_seconds_total{name}` — CPU-Sekunden (user+system, letzter gesehener Stand) beendeter Prozesse mit Lebensdauer unter 15 s; höchstens 20 Namen, Rest unter `name="andere"`.
- `ks_kurzlebig_starts_total{name}` — Anzahl dieser Prozesse.
- `ks_kurzlebig_eigen_cpu_seconds_total` — CPU des Beobachters selbst (in der Host-Last enthalten).
- `ks_kurzlebig_schreibfehler_total` — ausgesetzte Schreibversuche seit Start, weil die Messdatei gesperrt war (nur `kurzlebig_messen.py`).
- `ks_kurzlebig_letzter_lauf_timestamp_seconds` — Lebenszeichen; veraltet = Beobachter läuft nicht.

Für GL-4a (Last ohne Zuordnung): `sum(rate(ks_kurzlebig_cpu_seconds_total[5m]))` = CPU-Kerne durch kurzlebige Prozesse; `sum(rate(ks_kurzlebig_eigen_cpu_seconds_total[5m]))` = Eigenlast. Grenzen und Standardwerte stehen im Docstring des Skripts. Restrisiko Doppelzählung: ein Prozess unter 15 s, den der Exporter trotzdem einmal sah, steht in beiden Quellen.

**Takt-Wahl (Messung 3, `docs/befunde/w8_ruhe/auswertung.md`, Rohdaten `messung3_schritt{1,2}.prom/.json`):** je 300 s, nacheinander, Host im Mittel ≈ 80 %. Takt 1 s: Eigenlast 190,3 CPU-s (0,63 Kern), erfasst 504,3 CPU-s, Verhältnis 0,38. Takt 2 s: Eigenlast 109,5 CPU-s (0,36 Kern), erfasst 432,9 CPU-s, Verhältnis 0,25. Gewählt ist **2 s**: weniger Eigenlast je erfasster CPU-Sekunde, bei 86 % der erfassten CPU von 1 s. Wer die Trefferquote höher gewichtet, setzt `--schritt 1` (je ein Fenster, keine Wiederholung; Last fremder Sitzungen war verschieden).

**Handgriff für Hans** (Nicht-Admin-PowerShell reicht für eine Aufgabe des eigenen Benutzers nicht immer; sonst Admin-PowerShell, wie bei `KS_prometheus`). Erst nach Veröffentlichung, Skript liegt dann im Hauptordner; Muster der Aufgaben `\KS_prometheus` und `\KS_windows_exporter` (Benutzer `hansh`, S4U, BootTrigger). Dies ist die Ersteinrichtung vor der Umstellung; nach [`aufgaben_umstellen.py`](../../docs/tech/scripts/16_2_aufgaben_umstellen.md) (#5849) lädt die Aufgabe `kurzlebig_messen.py` aus dem `ks-bau`-Klon:

```powershell
$ErrorActionPreference = 'Stop'
$py = (Get-Command python).Source
$skript = '<Repo-Ordner>\docs\befunde\w8_ruhe\startmessung.py'
if (-not (Test-Path -LiteralPath $skript)) { throw 'Skript nicht veroeffentlicht: Abbruch' }
$arg = "`"$skript`" --prom-datei C:\prometheus\textfile\ks_kurzlebig.prom --dauer 0 --schritt 2"
$action = New-ScheduledTaskAction -Execute $py -Argument $arg -WorkingDirectory '<Repo-Ordner>'
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\hansh" -LogonType S4U
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KS_kurzlebig' -TaskPath '\' -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName 'KS_kurzlebig' -TaskPath '\'
Start-Sleep -Seconds 20; Get-Content 'C:\prometheus\textfile\ks_kurzlebig.prom' | Select-Object -First 6   # Kontrolle: Zähler da
```

**Rückbau:** `schtasks /end /tn KS_kurzlebig` und `schtasks /delete /tn KS_kurzlebig /f`; danach die Datei `C:\prometheus\textfile\ks_kurzlebig.prom` verschieben oder entfernen (sonst bleibt der letzte Stand als veralteter Zähler stehen). Nichts davon wurde hier ausgeführt.

## Wartezeit und Laufzeit (GL-7b)

**Ebene A – für Hans.** Die Tabelle „Wartezeit und Laufzeit je Stelle (7 Tage)“
in der Gruppe „Gesamtlast (Z1)“ trennt Warten von Arbeiten. Sie zeigt nur lokale
Stellen; die Wartezeit enthält Last-Wartezeit, nicht nur Rangfolge. Die Summen
nach Grund stehen daneben, einschließlich „Sperre Summe (s)“ für belegte
Sperren samt Zyklus-Pause. Ohne Messwerte steht „keine Daten“, nicht 0 Sekunden.
Erst Dein Handgriff unten sorgt für die regelmäßige Auffrischung.

**Ebene B – Technik.** `scripts/wartezeit_auswertung.py` liest das Einlass-Log
mit DuckDB (Bestand 1.5.5). Feste Spalten, Form 1 und 2; Laufzeit per Left Join
über `nr`. Text/JSON enthalten Bilanz, fehlende Laufzeiten und unplausible
Grund-Zerlegungen. [Skript-Doku](../../docs/tech/scripts/11q_wartezeit_auswertung.md).
Alle folgenden Metriken sind Gauges über 7 Tage, nicht kumulative Zähler:

- `ks_wartezeit_sekunden{stelle,statistik="median|p95|max"}`: Warten.
- `ks_laufzeit_sekunden{stelle,statistik="median|p95|max"}`: Arbeiten nach Einlass;
  ohne passende Freigabe keine Reihe, nicht 0.
- `ks_wartezeit_grund_sekunden{stelle,grund="rangfolge|last|einschwingen|sperre|rest"}`:
  Summen plausibler Zerlegungen, Zyklen × 15 s (`startkoordination.py:101`);
  `sperre` ist die ab GL-47 getrennt gemessene Sperrwartezeit einschließlich
  Zyklus-Pause (`s_sperre` in Text/JSON, ohne Log-Feld 0). Rest nach Abzug
  der Zyklus-Summen und Sperrwartezeit separat. Negative, nicht endliche oder
  die Gesamtwartezeit übersteigende Sperrwartezeit ist unplausibel. Rest außerhalb 0–15 s: Lauf bleibt in Wartezeit-Quantilen,
  fehlt aber in Grund-Summen (`n_unplausibel` im Bericht). Wenn alle Zerlegungen
  unplausibel sind, fehlen diese Reihen ganz.
- `ks_wartezeit_laeufe{stelle,art="gesamt|rangfolge"}`: Anzahl;
  Stelle ohne Läufe: nur `art="gesamt"` 0, keine Sekunden-Metriken.
- `ks_wartezeit_auswertung_zeitpunkt_seconds`: Lebenszeichen, Unix-Sekunden.

**Handgriff für Hans – nur Anleitung, hier nicht ausgeführt.** Erst nach der
Veröffentlichung in `main` ausführen. PowerShell, gegebenenfalls als Administrator
wie bei den übrigen Aufgaben. Das Python muss DuckDB installiert haben. Der
Textfile-Ordner folgt `KS_TOR_TEXTFILE_DIR`, sonst dem bestehenden Collector-Pfad
`C:\prometheus\textfile` (Abschnitt Einrichtung oben). Eine schon gleichnamige
Aufgabe wird absichtlich nicht überschrieben (`Register-ScheduledTask` ohne Force).

```powershell
$ErrorActionPreference = 'Stop'
$root = '<Repo-Ordner>'
$skript = Join-Path $root 'scripts\wartezeit_auswertung.py'
$py = (Get-Command python).Source
if (-not (Test-Path -LiteralPath $skript)) { throw 'Skript nicht veroeffentlicht' }
& $py -c 'import duckdb; print(duckdb.__version__)'
if ($LASTEXITCODE -ne 0) { throw 'DuckDB fehlt in diesem Python' }
$textdir = $env:KS_TOR_TEXTFILE_DIR
if ([string]::IsNullOrWhiteSpace($textdir)) { $textdir = 'C:\prometheus\textfile' }
if (-not (Test-Path -LiteralPath $textdir -PathType Container)) { throw 'Textfile-Ordner fehlt' }
$prom = Join-Path $textdir 'ks_wartezeit.prom'
$argumente = "`"$skript`" --seit-tage 7 --prom-datei `"$prom`""
$action = New-ScheduledTaskAction -Execute $py -Argument $argumente -WorkingDirectory $root
# 5 Minuten: Plan GL-7 E4; Wochenfenster bis 5 min veraltet, nicht Startpfad belasten.
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName 'KS_wartezeit' -TaskPath '\' -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName 'KS_wartezeit' -TaskPath '\'
```

Keine eigene Laufzeit-Stoppuhr (ExecutionTimeLimit 0); `IgnoreNew` verhindert
überlappende Aufrufe. Prüfung nach dem Lauf: `Get-ScheduledTaskInfo -TaskName
'KS_wartezeit'` zeigt LastTaskResult 0; in Prometheus
`time() - ks_wartezeit_auswertung_zeitpunkt_seconds` unter 600 (10 Minuten,
Abnahme Plan E4), Panel zeigt Werte. Prometheus liest wie bisher alle 15 s.
Ohne Log oder DuckDB Exit 2, kein leerer Ersatz; eine vorhandene Prom-Datei
bleibt dann unverändert und wird über ihr Lebenszeichen erkennbar alt.

**Rückweg:** Aufgabe `KS_wartezeit` deaktivieren und `ks_wartezeit.prom`
verschieben; das Einlass-Log bleibt unberührt. Aufgaben-Anlage und echte
Panel-Abnahme sind nicht Teil des automatischen Bau-Laufs.

## Phase je Set (GL-23)

**Ebene A – für Hans.** Im Dashboard „KS – Last & Tor“ zeigt die Zeile „Phase je Set — jetzt und aktiv“, was jedes Set gerade tut: Ruhend, Graph-Rahmen, Modell-Lauf, Prüfen/Audit, Bauen oder Landen (laufen mehrere Werkzeuge, gilt die höchste Phase). Daneben der Verlauf der letzten Stunde, die Zahl der Sets, die auf Dich warten, und das Alter dieser Anzeige („veraltet“ erst über 10 Minuten). Die Zeilen „Wartet auf Hans“ und „Ruhend“ sind eingeklappt. Plan ist nicht messbar; Prüfen und Audit sind eine Spur. Sets ohne Speicher-Messung (nur Wartet- oder CI-Signal) stehen als „Nicht gemessen“.

**Ebene B – Reihen und Grenzen (Wert · Quelle · Folge).**

| Reihe | Art | Quelle / Bedeutung |
|---|---|---|
| `ks:set_phase_code{set}` | Regel (`ks_set_phase`, 15 s) | 0–5 aus `ks_ram_bytes{set,art}` > 0 **und** `ks_ram_zuletzt_sekunden` jünger als **120 s**; höchster Code gewinnt |
| `ks:set_inaktiv_sekunden{set}` | Regel | `time() - max(ks_ram_zuletzt_sekunden)` je Set |
| `ks:set_bekannt{set}` | Regel | Sets mit RAM-, Wartet- oder CI-Signal (Quelle der Variable „Set“) |
| `ks:set_phase_jetzt{set}` | Regel | Code 0–5, sonst 9 = „Nicht gemessen“ (Quelle der Tabelle) |
| `ks_set_wartet_auf_hans{set}` | Messwert | `scripts/set_phase_prom.py`: offenes Ticket trägt die Marke `wartet-auf-hans` |
| `ks_set_ci_laeuft{set}` | Messwert | CI-Lauf auf `ticket/<nr>-…` queued/in_progress/waiting (Ausschlussliste `CI_AUSGESCHLOSSEN`; Fenster 100 Läufe, rund 27 min) |
| `ks_set_extern_stand_zeitpunkt_sekunden` | Messwert | Unixzeit der letzten erfolgreichen GitHub-Abfrage |

- Aktiv-Fenster **120 s** = 8 × 15 s Takt (gemessene Lücke 78 s); ein abgestürztes Werkzeug zeigt bis zu 120 s lang falsch „aktiv“. Gruppengrenze „aktiv/ruhend“ **3600 s** (⚠ BAUCH).
- Schreiber `python scripts/set_phase_prom.py schreiben` (alle 120 s, ⚠ BAUCH), Zeitlimit je `gh`-Aufruf 60 s; „wartet“ steht bis 255 s verspätet. Feld „Stand veraltet“: gelb ab 300 s, rot über 600 s.
- Nicht nötig: Neustart der Dienste durch dieses Werkzeug. **Handgriffe für Hans:** (H1) Prometheus neu starten, damit die Regelgruppe `ks_set_phase` geladen wird; (H2) geplante Aufgabe alle 120 s mit `python scripts/set_phase_prom.py schreiben` im Repo-Arbeitsordner anlegen (Umgebungsvariable `KS_TOR_TEXTFILE_DIR` wie beim Admin-Block oben).
- Die Auswertungsdauer (`evaluationTime`) der neuen Gruppe ist erst nach H1 messbar: nicht belegt.
- [Skript-Doku](../../docs/tech/scripts/11q_wartezeit_auswertung.md).

## Anteil ohne Zuordnung (GL-4a)

**Ebene A – für Hans.** Rund ein Drittel der PC-Last erklärt heute kein Programm. Im Dashboard „Last und Tor“ zeigt die Zeile „Ohne Zuordnung (Z4)“ das als Kurve und als zwei Zahlen: „Anteil ohne Zuordnung“ in Prozentpunkten (PC 90 %, Programme erklären 60 % → 30 Prozentpunkte) und „Anteil an der Gesamt-Last“ in Prozent. Darunter eine eigene Kurve für Claude-App, Virenschutz und WSL. **Handgriff Hans:** Die Regeln wirken erst nach der Landung und nach Neustart der Aufgabe `KS_prometheus` (Handgriff wie weiter oben in Ebene B); vorher zeigt die Zeile keine Werte.

**Ebene B – Technik.** Gruppe `ks_ohne_zuordnung` in `prometheus/ks_gruppen.rules.yml` (1m-Rate wie `ks:host_cpu_prozent`):

- `ks:cpu_gesamt_kerne` – Kernzahl minus idle-Kerne (wie `ks:host_cpu_prozent`; nicht die Summe der Modi, weil `privileged` DPC/Interrupt schon enthält).
- `ks:cpu_prozesse_kerne` – Summe aller Prozesse ohne `Idle` plus `ks_kurzlebig_cpu_seconds_total` (GL-4b; fehlt die Reihe: 0).
- `ks:cpu_ohne_zuordnung_kerne` – Differenz, nie negativ.
- `ks:cpu_ohne_zuordnung_prozentpunkte` – Differenz in Prozentpunkten der **PC-Kapazität** (geteilt durch die Zahl der Kerne); die Zahl aus Beispiel 4.
- `ks:cpu_ohne_zuordnung_anteil_prozent` – Differenz als Anteil an der **Gesamt-Last** (die „rund 37 %“-Größe); bei Last 0 keine Reihe.

Grenzen: cpu- und process-Collector werden nicht im selben Moment gelesen (Rauschen); der Kurzlebig-Teil ist eine Untergrenze und kann Prozesse doppelt zählen (siehe „Kurzlebige Prozesse“). Regel-Test: `promtool test rules tools/monitoring/prometheus/ks_ohne_zuordnung.test.yml` (Brücke: `tests/test_monitoring_ohne_zuordnung.py`).

## Langfuse-Dashboard (ClickHouse)

**Ebene A – für Hans.** Das Dashboard „Langfuse — Läufe und Kosten“ in Grafana zeigt Läufe, Token und Kosten je Set, je Welle, je Rolle (getrennt „gesetzt“ und „abgeleitet“) und je Modell, mit Zeitraum-Wahl oben rechts (Voreinstellung 24 Stunden). Modell-Aufrufe ohne Set stehen bewusst in zwei eigenen Zeilen und sind keinem Set zugeschlagen: **„Router (ohne Set)“** sind die Aufrufe der Claude-Code-Router-Chats (Spur-Name `claude_code.llm_request`) — der größte Kostenblock, die aktuelle Höhe zeigt das Panel „Kosten und Token je Set“; **„ohne Set (sonstige)“** sind alle übrigen Modell-Aufrufe ohne Set. „Kosten je Welle“ trennt Aufrufe ohne Welle genauso („(ohne Welle — Router)“ / „(ohne Welle — sonstige)“). Die Rollen-Zählpanels überschneiden sich nicht: „gesetzt“ zählt alle Hüllen nach ihrem Merkmal `attributes.langsmith.metadata.rolle` (so legt Langfuse die vom Adapter gesetzte Rolle ab; ein Merkmal mit dem bloßen Namen `rolle` gibt es an den Hüllen nicht), „abgeleitet“ teilt nur die Hüllen ohne dieses Merkmal auf. „Kosten und Token je Rolle“ verbindet Modell-Aufrufe über ihre Spur-Kennung (`trace_id`, `LEFT ANY JOIN`) mit der gesetzten oder abgeleiteten Rolle der Hülle; ohne passende Hülle bleibt ein Aufruf sichtbar: unter „Router (ohne Set)“ nur Claude-Code-Aufrufe (`claude_code.llm_request`) ohne Hülle **und** ohne Merkmal `ks_set` — dieselbe Definition wie im Panel „Kosten und Token je Set“, so dass beide Router-Zeilen dieselbe Aufruf-Zahl zeigen; unter „ohne Lauf-Zuordnung (ältere Läufe/sonstige)“ alle übrigen Aufrufe ohne Hülle, darunter ältere Läufe ohne Baum und Claude-Code-Aufrufe, die `ks_set` tragen, aber vor dem Baum liefen. „Kosten je Modell“ ist eine Tabelle mit Token-Spalten, ebenso „Kosten je Welle“; überall bedeutet „Token ein“ = `usage_details['input']` (ohne Cache-Anteil), „Token aus“ = `usage_details['output']`. Das Panel „Urteils-Quote je Prüf-Art“ zeigt die Anzahl GO, NO-GO, LAUF-FEHLER und UNPARSBAR sowie den GO-Anteil an allen Prüf-Urteilen in Prozent. Der Zeitraum gilt für den Score-Zeitstempel; Urteile ohne zuordenbare Hülle oder mit leerer Prüf-Art stehen unter „(ohne Prüf-Art)“.

**Grenze der Spur-Zuordnung:** Rollen-Kosten und Urteils-Quote suchen Hüllen vom Zeitraum-Beginn **minus 24 Stunden** bis zum Zeitraum-Ende (Wert aus diesem Dashboard; Grund: lange, vor dem Fenster gestartete Läufe zuordnen, ohne den gesamten Hüllen-Bestand zu lesen); noch früher gestartete Hüllen bleiben unzugeordnet, aber ihre Modell-Aufrufe beziehungsweise Scores verschwinden nicht.

**Einmaliger Admin-Schritt** (Administrator-PowerShell, nach Veröffentlichung nach `main`): installiert das Plugin ausdrücklich in den Grafana-Plugin-Ordner `C:\Program Files\GrafanaLabs\grafana\data\plugins` (Optionen `--homepath` für das Grafana-Installationsverzeichnis und `--pluginsDir` für den Plugin-Ordner; unabhängig vom aktuellen Verzeichnis der PowerShell), kopiert die Datenquelle, startet Grafana neu und prüft `/api/health`:

```powershell
& '<Repo-Ordner>\tools\monitoring\grafana\einrichten_clickhouse.ps1'
```

`<Repo-Ordner>` bezeichnet hier nur, wo das Skript liegt; es nimmt die Datenquelle (`ks_clickhouse.yaml`) nicht aus diesem Ordner, sondern liest die veröffentlichte Fassung am festen Ort des Haupt-PC (Variable `$quelle` im Skript, Hauptordner des Haupt-PC). Liegt das Repo an einem anderen Ort, vorher `$quelle` im Skript auf den dortigen Pfad anpassen.

**Ebene B – Technik.** Datenquelle `ks_clickhouse.yaml` (uid `ks-clickhouse`, `127.0.0.1:28123`, HTTP, Benutzer `grafana_ro` mit nur SELECT auf `events_core`, `traces`, `scores`). Das Passwort liegt ausschließlich in `%USERPROFILE%\tools\langfuse\grafana_ro_password.txt` (hier ist Hans' interaktives Benutzerprofil gemeint, nicht das LocalSystem-Profil des Grafana-Dienstes; die lokale `ks_clickhouse.yaml` enthält weiter den absoluten Ort und wird nicht exportiert; Grafana liest es per `$__file`; nie lesen oder kopieren). Das Dashboard kommt wie das erste aus dem Hauptordner (`provider.yaml`). Alle Abfragen nutzen `FINAL` und `is_deleted = 0`. **Schema-Bindung:** sie hängen an `events_core` und den Merkmals-Feldern (`metadata_names`/`metadata_values`); bei einem Langfuse-Versionssprung können sie brechen. Ein Wächter (E4) ist geparkt, bis dahin zeigt ein gebrochenes Panel den Fehler des Plugins. Top-N-Grenzen: „Läufe je Welle“ 25 Zeilen; „Kosten je Welle“ 27 Zeilen (die bis zu zwei Sammel-Zeilen ohne Welle immer oben, danach mindestens 25 Wellen). Datenquellen-Schlüssel `jsonData.host` entspricht dem Provisionierungs-Beispiel der Plugin-Doku (grafana.com/docs/plugins/grafana-clickhouse-datasource/latest/configure/, abgerufen 2026-10-23, Plugin 4.23.2).

### Abfrage „Graph-Lauf und Bau-Läufe“ (W-LANGFUSE-GRAPH-1 Teil 2, E4)

**Ebene A – für Hans.** Zu einer Welle zeigt eine Tabelle oben die Schritte des Bau-Graphen (Name, Start, Dauer, Ausgang) und darunter die Bau-Läufe dieser Welle mit Rolle, Modell, Token und Kosten. So geht's (einfach): Dashboard „Langfuse — Läufe und Kosten“ öffnen, oben bei „Welle“ die Welle wählen — die Tabelle „Graph-Lauf und Bau-Läufe (gewählte Welle)“ direkt unter der Lesehilfe zeigt Graph-Schritte und Bau-Läufe; in der Zeile `lauf_ende` sagt die Spalte „Ausgang“, wie der Lauf endete. Für Fortgeschrittene (ohne Dashboard): in Grafana „Explore“ öffnen, Datenquelle `ks-clickhouse`, SQL-Editor, den Inhalt von `tools/monitoring/grafana/abfragen/graph_lauf_bau_laeufe.sql` einfügen, in der Zeile `AS welle` die Wellen-Kennung einsetzen, Format „Table“, ausführen.

**Ebene B – Technik.** Gleiche Muster wie das Dashboard (`events_core FINAL`, `is_deleted = 0`, Merkmale über `metadata_names`/`metadata_values`, Rolle wie Panel „Kosten und Token je Rolle“). Verbindung allein über die `welle_id` (Graph-Wurzel `LangGraph` ↔ Hülle `cli_adapter.run`); die Bau-Läufe sind eigene Spuren. **Gemessen 2026-10-23 gegen die echte Datenbank** (Beleg `plan/_runtime/W-LANGFUSE-GRAPH-1-TEIL2_e4_messung.md`): der Merkmals-Schlüssel der Graph-Wurzel ist `welle_id` ohne Präfix, die Spalte `end_time` ist vorhanden. **Offen bleibt nur** die Verbindung Graph ↔ Bau-Läufe am echten Graph-Lauf (E5).

## Sammel-Dienst-Zähler (W-LANGFUSE-LAST-1, S1)

**Ebene A – für Hans.** Der Sammel-Dienst (Collector) zählt selbst, wie viele Spuren er annimmt und wie viele er an Langfuse weitergibt. Damit der Verlust-Bericht (`scripts/langfuse_verlust_bericht.py`) diese Zahlen über die Zeit sehen kann, muss Prometheus sie abholen. Das passiert erst, wenn Du die neue Vorlage übernimmst und Prometheus neu startest (ein Administrator-Schritt, ich mache ihn nicht). Bis dahin meldet der Bericht „Zähler nicht messbar“ statt einer Null.

Nicht-Admin-PowerShell (Vorlage prüfen und übernehmen):

```powershell
$repo = '<Repo-Ordner>'  # <Repo-Ordner> durch den Repo-Ordner dieses Rechners ersetzen, z. B. 'C:/ks/Bau_System'
$text = (Get-Content -LiteralPath "$repo/tools/monitoring/prometheus/prometheus.yml.vorlage" -Raw).Replace('@@KS_REPO@@', $repo)
[System.IO.File]::WriteAllText('C:\prometheus\prometheus.yml', $text, (New-Object System.Text.UTF8Encoding $false))
& 'C:\prometheus\promtool.exe' check config 'C:\prometheus\prometheus.yml'
```

Danach Prometheus neu starten: den **Admin-PowerShell-Block** im Abschnitt „Ebene B – Einrichtung“ oben ausführen (als Administrator; er stoppt und startet die Aufgabe `KS_prometheus`). **Deine Wahl (optional):** Hängst Du dort dem Wert von `$argumente` ` --web.enable-lifecycle` an, genügt künftig `Invoke-RestMethod -Method Post http://127.0.0.1:9090/-/reload` statt Neustart; das öffnet einen schreibenden Steuer-Zugang auf `127.0.0.1` und ist deshalb nicht vorgegeben.

**Ebene B – Technik.** Neuer Scrape-Job `otelcol` auf `127.0.0.1:8888` (interner Metrik-Port des Collectors, Beleg: Abfrage 2026-10-24 lieferte `otelcol_*`-Zähler). Verwendet werden `otelcol_receiver_accepted_spans`, `otelcol_receiver_refused_spans`, `otelcol_exporter_sent_spans`, `otelcol_exporter_send_failed_spans`, `otelcol_exporter_enqueue_failed_spans` (Label `exporter="otlphttp/langfuse"`) und `otelcol_process_uptime` (Neustart-Erkennung). Fehler-Zähler legen sich erst beim ersten Ereignis an. Dazu kommt der Zähler des einzigen erlaubten Filters `filter/auto_freigabe` (automatisch erlaubte Freigaben; einzige Ausnahme von der Leitplanke „keine Spuren-Reduktion“, nur als erster Prozessor der Strecke und genau einmal; jede Abweichung meldet der Bericht als `VERLETZT`): in Prometheus `otelcol_processor_filter_spans.filtered` (mit Punkt, Label `filter`), auch er entsteht erst beim ersten verworfenen Eintrag. Er ist rein erklärend und kippt die übrigen Zähler nie. Der Bericht nennt die Menge nur als Untergrenze „mindestens N“, weil Verworfenes vor dem ersten Messpunkt der Serie, über eine Lücke und über einen Neustart des Collectors hinweg nicht mitgezählt wird. Liegt kein Messpunkt des Zählers im Berichtsfenster selbst (der Vorlauf zählt nicht) oder ist er nicht lesbar, steht dort „absichtlich verworfen nicht messbar“ mit Ursache, nie 0. Prüfung nach dem Neustart: `http://127.0.0.1:9090/api/v1/targets` zeigt `otelcol` mit `health: up`; Abfrage `otelcol_exporter_sent_spans{exporter="otlphttp/langfuse"}`. `config/otel_collector.yaml` bleibt unverändert.

## Langfuse (lokal)

### Ebene A – für Hans
- **Was es ist:** Langfuse läuft dauerhaft auf Deinem Rechner und hält die Spuren (heute nur die Test-Spur der Rückprobe; die Bau-Läufe kommen erst mit W-LANGFUSE-DOPPEL-1). Es ist nur von diesem Rechner aus erreichbar, kein anderer Rechner im Netz bekommt eine Antwort (Beleg unten; ein Test von einem fremden Rechner wurde nicht gemacht).
- **Adresse im Browser:** `http://localhost:3100` (nicht `127.0.0.1`: die Anmeldung hängt an dieser Adresse, `NEXTAUTH_URL` steht auf `localhost`; unter `127.0.0.1` kommt „UNAUTHORIZED“). Skripte und API-Aufrufe funktionieren unter beiden Adressen. Organisation `kalter-stern`, Projekt `ks-bau`.
- **Nach einem Neustart:** Docker Desktop startet beim Anmelden von selbst (Einstellung geprüft: an). Nach einem Rechner-Neustart starten die Langfuse-Dienste nur mit, wenn sie vorher liefen. Wer sie mit `stop` angehalten hat, startet sie mit dem Start-Befehl unten (`docker compose -p ks-langfuse up -d`). Neustart-Probe (W7-E1, gemessen 2026-11-15, `plan/_runtime/t1509_w7_messung.md`): bestanden mit Einschränkung. Kaltstart am 14.11.2026 ohne Handgriff (Boot 14:56:54, Docker 14:59:50, Web bereit 15:00:17, Annahme von Spuren bis 15.11. 03:59); Einschränkung: Port 3100 wurde am 14.11. nicht direkt gemessen, nur das „Ready“ im Container-Log. Das Ende 03:59 war eine Windows-Abmeldung mit Standby, kein Absturz.
- **Starten / Stoppen / Prüfen** (PowerShell, im Ordner `%USERPROFILE%\tools\langfuse`):
  - starten: `docker compose -p ks-langfuse up -d`
  - stoppen (Daten bleiben): `docker compose -p ks-langfuse stop`
  - prüfen: `docker compose -p ks-langfuse ps`
- **Sichern:** Skripte im Repo `tools/langfuse_betrieb/` (seit #3698, 2026-12-10); Aufruf z. B. `pwsh -NoProfile -ExecutionPolicy Bypass -File tools/langfuse_betrieb/sicherung.ps1 -Ablage <Ordner>` legt einen Zeitstempel-Ordner unter der Ablage an (Vorgabe ohne `-Ablage`: `sicherungen\` im Benutzerordner). Der Zeitplan ruft seit #4402 wöchentlich (Sonntag 21:00) mit `-AufraeumenTage 0 -AufbewahrenAnzahl 2 -Ablage <ks_paths.langfuse_sicherung_ablage()>`: fest Laufwerk G, Ordner `Sicherungen/langfuse`, Override `KS_LANGFUSE_ABLAGE`; ClickHouse wird gepackt (`*.native.zst`) ohne Zwischenablage im Container geschrieben. MinIO wird als ein Archiv `minio.tar.gz` gesichert, nicht mehr als Einzeldateien. Die folgenden Messwerte stammen aus der Zeit vor #3698. **Interpreter: `pwsh` (PowerShell 7), nicht `powershell.exe`:** Windows PowerShell 5.1 stellt dem Skript-Text beim Weitergeben an Docker ein Byte-Order-Zeichen voran, `sh` bricht dann mit Exit 127 ab (gemessen 2026-11-15, Lauf `20261115-231003`). Neu seit 2026-11-15 (W7-E2, #1509): **Lauf-Protokoll** `sicherungen\sicherung.log` (je Lauf Start, Ziel, freier Platz, Größe, Ende „OK“ oder „FEHLER: <Meldung>“; Fehler zusätzlich auf stderr, Exit 1) und Parameter **`-AufraeumenTage <N>`**, Vorgabe `0` = **aus**. Bei N > 0 löscht ein erfolgreicher Lauf Ordner mit Zeitstempel-Namen, die älter als N Tage sind (Plan-Wert 7); einschalten nur auf Hans' ausdrückliches Go (Halt 2, Löschung), bisher nie ausgeführt. Aufräumen löscht nur Ordner mit Zeitstempel-Namen, die zusätzlich `manifest.txt` enthalten, nie den gerade erzeugten. Eine leere ClickHouse-Tabellenliste oder eine abweichende Dateizahl bricht den Lauf mit FEHLER ab (geprüft mit falschem Passwort: Exit 4; leere Liste: Exit 1). Rückweg für das Skript: `sicherung.ps1.vor-w7-20261115`. **Platzbedarf (gemessen 2026-11-15):** ein Stand ≈ 17,3 GB (17 267 MB: Postgres, ClickHouse, MinIO), Lauf-Dauer ≈ 40 min; im Oktober waren es 0,4–0,5 MB je Stand (455–481 KB). Bei täglicher Sicherung ohne Aufräumen wachsen die Stände um ≈ 17 GB je Tag (freier Platz C: damals 797 GB). Eine **geplante Aufgabe gibt es noch nicht** (fertiger Befehl in `plan/_runtime/t1509_w7_messung.md`, „Messung 3 / Bau E2“; Anlegen nur durch Hans). Rückspielen nur in eine leere Probe: `ruecksicherung.ps1 -Sicherung <voller Pfad>\sicherungen\<Zeitstempel> -Probe <neuer Name>` (Web `127.0.0.1:3101`, die Probe muss leer sein). **Rückprobe 2026-11-15:** Stand `20261115-231042` in `ks-langfuse-probe6` zurückgespielt, Exit 0 (≈ 1 h 10 min); bekannte Spur `54f8ed674b8b4939bbd95d5acbe751be` in `events_core`: 208 Zeilen (208 verschiedene `span_id`) im Original wie in der Probe, Port 3101 antwortet 200. Frühere Probe: Test-Spur `dienst-1-rueckprobe` am 2026-10-19 bestanden. Probe-Reste (gestoppt, Daten bleiben) liegen in den Docker-Projekten `ks-langfuse-probe` bis `-probe6`; Abbau nur auf Hans' Wort. Der Ordner `20261115-231003` ist ein unvollständiger Rest des Fehlstarts (nur Postgres-Dump), nicht gelöscht.
- **Konto:** von Hans am 2026-10-19 angelegt, Schlüssel liegen in seiner Windows-Benutzer-Umgebung. **Test-Instanz** `langfuse-test` (Port 3001): gestoppt am 2026-10-19 (nicht gelöscht), Stand siehe Bauplan B4 DIENST-1 „Teil B“.
- **Nicht lesen lassen:** die Datei `.env` im Langfuse-Ordner enthält alle Passwörter und Schlüssel. Kein Agent liest oder kopiert sie. Dasselbe gilt für `probe.env` im Langfuse-Ordner: eine Kopie der Geheimnis-Werte, die die Rücksicherung anlegt. Sie wird nur auf Dein Wort gelöscht. `probe.env` wird bei jedem Rückspiel-Lauf überschrieben.

### Ebene B – Technik
- **Ordner** (außerhalb des Repos): `%USERPROFILE%\tools\langfuse\` mit `docker-compose.yml`, `.env` (Geheimnis, per `erzeuge_geheimnisse.py` mit `secrets` erzeugt, überschreibt nie), `probe.env` (von der Rücksicherung angelegt, Kopie der Geheimnis-Werte; nicht lesen, nur auf Hans' Wort löschen). Die Skripte `sicherung.ps1`/`ruecksicherung.ps1` liegen seit #3698 im Repo (`tools/langfuse_betrieb/`), die Stände in der Ablage (Werkstatt-Laufwerk `Sicherungen/langfuse`). Compose-Projekt `ks-langfuse`, Volumes `ks-langfuse_langfuse_*`, getrennt vom Probelauf `langfuse-test` (Ablösung: Stopp, Volumes bleiben bis Hans' Wort).
- **Ports** (alle `127.0.0.1`, per `netstat`/`Get-NetTCPConnection` belegt): Web 3100 · Worker 23030 · Postgres 25432 · Redis 26379 · ClickHouse 28123/29000 · MinIO 29090 (API)/29091 (Konsole). Quelle: freie Ports gegen Probelauf (3001, 13030, 15432, 16379, 18123, 19000, 19090, 19091), Grafana 3000, Prometheus 9090. Folge: Rückspiel-Probe nutzt eigene Ports (3101 usw. in `ruecksicherung.ps1`).
- **Images** auf Digest gepinnt (Quelle: `docker image inspect` der im Test laufenden Images, 2026-10-19; Langfuse v4.62.0). Folge: kein stilles Update, Update = bewusste Welle.
- **Werte:** `TELEMETRY_ENABLED=false`, `restart: unless-stopped`, keine Memory-Limits, Aufbewahrung unbegrenzt (Hans-Entscheid steht aus). `LANGFUSE_INIT_*` nicht gesetzt.
- **Bindungs-Beleg:** `Get-NetTCPConnection -State Listen` zeigt alle acht Ports nur an `127.0.0.1`. Kein Test von einem fremden Rechner.
- **Sicherung:** Postgres `pg_dump -Fc` im Container; ClickHouse je MergeTree-Tabelle `FORMAT Native` mit zstd gepackt (`*.native.zst`, per Wegwerf-Client direkt ins Ziel, Zeilenzahl-Prüfung je Tabelle vor dem Manifest) plus `SHOW CREATE TABLE`; MinIO als ein Archiv `minio.tar.gz` (rohes Volume, Wegwerf-Container). Läuft bei laufendem Dienst (für exakt konsistenten Stand vorher `stop langfuse-web langfuse-worker`). Ziel `<Ablage>\<Zeitstempel>\`; alte Stände räumt nur `-AufbewahrenAnzahl N` (Zeitplan: 2; `-AufraeumenTage` im Zeitplan 0). Belege (abgerufen 2026-10-19): langfuse.com/self-hosting/deployment/infrastructure/clickhouse (ClickHouse-Kopie mit ClickHouse-eigener Methode, Langfuse-Version festhalten, Ingestion pausieren), langfuse.com/changelog/2024-12-09-Langfuse-v3-stable-release (Blob-Speicher als zusätzlicher Stand). Die Doku-Seite „Backup Strategies“ war unter der geratenen URL nicht abrufbar (404).
- **Stand:** `sicherung.ps1` Exit 0; `ruecksicherung.ps1` mit echter Test-Spur (Trace `e4d4af2f50fa4f05f051564a29c4675a`, 3 Beobachtungen, 1 Score) Exit 0, in der Probe dieselben IDs. In Langfuse v4 (`events_only`) liefern `/api/public/scores` und `/traces` 404; Beobachtungen über `/api/public/v2/observations`.
- **Kein Wächter-Automatismus** (analog Collector-Entscheid 2026-08-14).

### Zweiter Rechner

**Ebene A – für Hans.** Auf dem zweiten Rechner läuft nur der Sammler, kein
Docker; Langfuse bleibt auf dem Haupt-PC. Ist dieser aus, warten Spuren auf der
Platte unter `%ProgramData%\Otelcol\FileStorage` und werden nach seiner Rückkehr
ungefähr innerhalb von 30 Sekunden nachgeliefert (Wiederholabstand maximal
30 Sekunden; tatsächliche Zustellung hängt auch von der Erreichbarkeit ab).
Der Puffer fasst 1000 Sende-Blöcke; ist er voll, gehen neue Spuren verloren.
Wird der Ordner gelöscht, sind wartende Spuren weg. Ein falscher Schlüssel
führt zum Verwerfen der Spuren, nicht zu endlosem Wiederholen.
Jede Spur, die über den Sammler läuft, trägt den Namen des Rechners; laut
Langfuse-Doku steht er in den Metadaten der Spur (`resourceAttributes`); in der
Oberfläche noch nicht geprüft.
Ohne den Schalter `KS_SPUREN_AN` entstehen keine Spuren; die Python-Pakete
müssen dem Repo-Stand entsprechen, sonst kann ein Teil der Spuren an einen
fremden Cloud-Dienst gehen statt an Langfuse.
Nach dem Setzen der Werte die Orca-App am Rechner neu starten, sonst sendet der
Sammler mit altem Schlüssel und Langfuse verwirft die Spuren.

**Ebene B – Technik.** Auf dem zweiten Rechner `LANGFUSE_BASE_URL` auf
`http://<MagicDNS-Name des Haupt-PCs>:3100` setzen. `LF_BASIC` richtet nur Hans
in der Benutzer-Umgebung ein; das Set fasst den Schlüssel nicht an. Das
Programm `otelcol-contrib` v0.158.0 liegt unter `~/tools/otelcol/`;
`KS_OTELCOL_EXE` kann seinen Ort vorgeben, `KS_MAIN_ROOT` den Repo-Ordner mit
der Konfiguration. Start im Repo: `python scripts/otel_collector.py ensure`.
Rechner-Kennung: Prozessor `resource_detection/rechner` (vor `batch`) setzt das
Resource-Merkmal `host.name` auf den Betriebssystem-Namen und überschreibt einen
vom Sender gesetzten Wert; in Langfuse unter `metadata.resourceAttributes`, laut
Langfuse-Doku nicht filterbar. Wirkt erst nach Neustart des Sammlers aus einer
neuen Sitzung: `python scripts/otel_collector.py stop`, dann `ensure`.

**Umgebung in Orca-Fenstern (gemessen Mini, 2026-12-12/13):** Orca und jedes
daraus gestartete Fenster erben die Umgebung vom Start der Orca-App, nicht die
später gesetzten Benutzer-Variablen; `ensure_dienst` in `scripts/cli_adapter.py`
startet einen fehlenden Sammler aus genau dieser Umgebung. Ein Sammler aus einem
Fenster mit veraltetem `LF_BASIC` bekam von Langfuse 401 und verwarf 2 Spuren
(Log `_runtime/temp_reports/otelcol.log`: „not retryable … 401“). Abhilfe: nach
dem Setzen von `LF_BASIC`/`LANGFUSE_BASE_URL`/`KS_SPUREN_AN` die Orca-App neu
starten (oder den Rechner neu anmelden). Danach bestand der Ausfall-Versuch:
drei Läufe bei abgeschalteter Freigabe und hartem Sammler-Neustart, alle drei
17 s nach Rückkehr der Freigabe in Langfuse.

**Zwei Einrichtungsschritte je zweitem Rechner, vor dem Neustart des Sammlers:**
1. Benutzer-Variable setzen: `[Environment]::SetEnvironmentVariable('KS_SPUREN_AN','1','User')`.
   Ohne sie erzeugt `scripts/cli_adapter.py` keine Spur (Aus-Weiche,
   `cli_adapter.py:310`, `TRACE_SCHALTER_VAR` :330); am Haupt-PC ist sie gesetzt.
2. Im Repo-Ordner `python -m pip install -r requirements-stack.lock.txt`.
   Soll-Fassung: `langsmith` 0.18.2 (`requirements-stack.lock.txt`). Kontrolle:
   `python -c "import langsmith;print(langsmith.__version__)"`.
   Entscheidend sind die OpenTelemetry-Pakete, nicht die Fassung: Fehlen sie,
   senden sowohl 0.10.10 als auch 0.18.2 trotz Modus `otel` an den Hersteller
   statt an den lokalen Sammler. Der Adapter prüft deshalb vor jedem
   `langsmith`-Import die benötigten OTel-Pakete; fehlen sie, läuft der Aufruf
   laut ohne Mitschrift weiter. Beleg: [Ziel-Probe 2026-12-24](../../docs/belege/3639_audit_reno/langsmith_ziel_probe_2026-12-24.md).
   Mit 0.16.12 wurde auf dem Mini am 2026-12-12 Direktversand (401) gemessen;
   ob damals die OTel-Pakete fehlten, ist nachträglich nicht belegt.

**H1, Haupt-PC:** `tailscale serve --bg --tcp=3100 tcp://localhost:3100`;
zurück mit `tailscale serve --tcp=3100 off`. Rückfall: Firewall-Regel nur für
`100.64.0.0/10` und Langfuse entsprechend auf eine erreichbare Schnittstelle
umbinden; dies verändert die Netzfreigabe. **H2, zweiter Rechner:** Hans setzt
`LF_BASIC` selbst in der Benutzer-Umgebung. Der tatsächliche Weg zwischen den
Rechnern und die Zustellung an Langfuse sind noch gesondert abzunehmen.
