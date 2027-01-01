"""E8c-4: echter PowerShell-Ablauf, nur Betriebssystem-/HTTP-Grenzen ersetzt.

V1: PowerShell ist kein Python-Modul; je Fall ein nichtinteraktiver Prozess.
V5: statt xdist-Lastprobe nur diese Datei laut begrenztem Bauauftrag.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKRIPT = ROOT / "tools/cockpit/abo_dienst_einrichten.ps1"


@pytest.fixture
def lauf(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    # Fremde Konfiguration wird nicht an Kindprozesse weitergegeben.
    env = {k: v for k, v in os.environ.items() if not k.startswith("LANGFUSE_")}
    env["KS_COCKPIT_ORDNER"] = str(tmp_path / "cockpit")
    protokoll = tmp_path / "aufrufe.json"

    def starten(schalter="", antwort=True, status="nicht gesetzt", aufgabe=""):
        code = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
. $env:KS_TEST_SKRIPT
$script:AntwortFristSekunden = 0.01 # V3: keine echte 20-s-Fehlerfrist abwarten.
$script:aufrufe = [System.Collections.Generic.List[object]]::new()
$script:gestoppt = $false
$script:nachStopp = 0
$script:EndeTaktMillisekunden = 1
# V3: haengende Aufgabe ohne echte 20-s-Frist; die endende braucht zwei Proben.
$script:EndeFristSekunden = if ($env:KS_TEST_AUFGABE -eq 'haengt') { 0.05 } else { 10 }
function Invoke-AufgabenBefehl($Name, $Argumente) {
    $script:aufrufe.Add(@{name=$Name; args=$Argumente})
    switch ($Name) {
        'New-ScheduledTaskAction' { return [pscustomobject]$Argumente }
        'New-ScheduledTaskTrigger' { return [pscustomobject]$Argumente }
        'New-ScheduledTaskPrincipal' { return [pscustomobject]$Argumente }
        'New-ScheduledTaskSettingsSet' {
            $Argumente.ExecutionTimeLimit = $Argumente.ExecutionTimeLimit.TotalSeconds
            return [pscustomobject]$Argumente
        }
        'Register-ScheduledTask' { return }
        'Get-ScheduledTask' {
            if (-not $env:KS_TEST_AUFGABE) { return }
            if ($script:gestoppt) { $script:nachStopp++ }
            # Nach dem Stopp laeuft sie noch eine Probe lang: Warten ist noetig.
            $laeuft = $env:KS_TEST_AUFGABE -eq 'haengt' -or $script:nachStopp -le 1
            return [pscustomobject]@{State=$(if ($laeuft) { 'Running' } else { 'Ready' })}
        }
        'Start-ScheduledTask' { return }
        'Stop-ScheduledTask' { $script:gestoppt = $true; return }
        'Unregister-ScheduledTask' { return }
        default { throw "Unerlaubter Aufgabenbefehl: $Name" }
    }
}
function Get-DienstKontext {
    return @{pythonw=(Join-Path $env:KS_TEST_ORT 'Python mit Leerzeichen/pythonw.exe');
             ziel=$env:KS_COCKPIT_ORDNER; port=12345; cockpit_port=12346}
}
function Get-LangfuseStatus { return $env:KS_TEST_LANGFUSE }
function Invoke-WebRequest {
    param($Uri, $Headers, $TimeoutSec, [switch]$UseBasicParsing, $ErrorAction)
    $script:aufrufe.Add(@{name='HTTP'; uri=$Uri; headers=$Headers; timeout=$TimeoutSec})
    if ($env:KS_TEST_ANTWORT -eq 'False') { throw 'keine Verbindung' }
    if ($env:KS_TEST_ANTWORT -eq 'fremder-dienst') { return @{StatusCode=200; Content='{}'} }
    if ($env:KS_TEST_ANTWORT -eq 'kaputtes-json') { return @{StatusCode=200; Content='kein json'} }
    return @{StatusCode=200; Content='{"merkmal":"test-merkmal","abos":[]}'}
}
$rc = Invoke-AboEinrichtung SCHALTER
ConvertTo-Json -InputObject @($script:aufrufe) -Depth 20 | Set-Content -LiteralPath $env:KS_TEST_LOG -Encoding UTF8
exit $rc
""".replace("SCHALTER", schalter)
        e = dict(env, KS_TEST_SKRIPT=str(SKRIPT), KS_TEST_ORT=str(tmp_path),
                 KS_TEST_LOG=str(protokoll), KS_TEST_LANGFUSE=status,
                 KS_TEST_ANTWORT="ja" if antwort is True else str(antwort),
                 KS_TEST_AUFGABE=aufgabe)
        # H6: 30 s nur Haengerschutz fuer den kurzen PS-Testprozess, keine Produktfrist.
        p = subprocess.run([shutil.which("pwsh") or "powershell", "-NoProfile",
                            "-NonInteractive", "-Command", code], env=e,
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", timeout=30)
        assert protokoll.exists(), p.stdout + p.stderr
        return p, json.loads(protokoll.read_text(encoding="utf-8-sig"))
    return starten


@pytest.mark.parametrize("status", ["gesetzt", "nicht gesetzt"])
def test_w16_nur_zeigen_aendert_nichts(lauf, status):
    p, calls = lauf("-NurZeigen", status=status)
    assert p.returncode == 0, p.stdout + p.stderr
    assert calls == []
    for wort in ("KS_cockpit_abo", "pythonw.exe", "cockpit_abo_dienst.py",
                 "Anmeldung", "Minute", "IgnoreNew", "Limited", "keine Laufzeitgrenze",
                 "abo_dienst_", "Langfuse-Umgebung (registrierte Namen fuer Aufgabe): " + status):
        assert wort in p.stdout
    assert str(ROOT / "scripts/cockpit_abo_dienst.py") in p.stdout


@pytest.mark.parametrize("nur_pruefen", [False, True])
def test_w16_aufgabe_richtig_beschrieben(lauf, nur_pruefen):
    p, calls = lauf("-Pruefen" if nur_pruefen else "")
    assert p.returncode == 0, p.stdout + p.stderr
    if nur_pruefen:
        assert [c["name"] for c in calls] == ["Get-ScheduledTask", "HTTP"]
        assert calls[0]["args"] == {"TaskName": "KS_cockpit_abo", "TaskPath": "\\"}
        assert "Dienst antwortet:" in p.stdout
        return
    reg = next(c["args"] for c in calls if c["name"] == "Register-ScheduledTask")
    assert reg["TaskName"] == "KS_cockpit_abo" and reg["TaskPath"] == "\\"
    assert Path(reg["Action"]["Execute"]).name == "pythonw.exe"
    assert reg["Action"]["Argument"] == '"' + str(ROOT / "scripts/cockpit_abo_dienst.py") + '"'
    assert Path(reg["Action"]["WorkingDirectory"]) == ROOT
    assert reg["Principal"]["RunLevel"] == "Limited"
    assert reg["Principal"]["LogonType"] == "Interactive"
    assert reg["Settings"]["MultipleInstances"] == "IgnoreNew"
    assert reg["Settings"]["ExecutionTimeLimit"] == 0
    assert len(reg["Trigger"]) == 2
    anmeldung, takt = reg["Trigger"]
    assert anmeldung["AtLogOn"] and anmeldung["User"] == reg["Principal"]["UserId"]
    assert takt["Once"] and takt["RepetitionInterval"]["TotalMinutes"] == 1
    assert "RepetitionDuration" not in takt
    start = next(c for c in calls if c["name"] == "Start-ScheduledTask")
    assert start["args"] == {"TaskName": "KS_cockpit_abo", "TaskPath": "\\"}
    assert calls.index(start) > next(i for i, c in enumerate(calls) if c["name"] == "Register-ScheduledTask")
    http = next(c for c in calls if c["name"] == "HTTP")
    assert http["uri"] == "http://127.0.0.1:12345/stand"
    assert http["headers"] == {"Origin": "http://127.0.0.1:12346"}
    assert "Dienst antwortet" in p.stdout


@pytest.mark.parametrize("antwort", [False, "fremder-dienst", "kaputtes-json"])
def test_w16_dienst_antwortet_nicht_wird_gemeldet(lauf, antwort):
    p, calls = lauf(antwort=antwort)
    assert p.returncode != 0
    assert any(c["name"] == "Register-ScheduledTask" for c in calls)
    assert any(c["name"] == "HTTP" for c in calls)
    assert "antwortet nicht" in p.stdout
    assert "abo_dienst_<JJJJ-MM>.jsonl" in p.stdout
    # Erfolgstext mit Doppelpunkt, nicht das gemeinsame Praefix der Fehlermeldung.
    assert "Dienst antwortet:" not in p.stdout


def test_w16_entfernen_nimmt_nur_diese_aufgabe(lauf):
    p, calls = lauf("-Entfernen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert [c["name"] for c in calls] == ["Stop-ScheduledTask", "Unregister-ScheduledTask"]
    for c in calls:
        assert c["args"]["TaskName"] == "KS_cockpit_abo"
        assert c["args"]["TaskPath"] == "\\"
    assert calls[-1]["args"]["Confirm"] is False
    assert "entfernt" in p.stdout


@pytest.mark.parametrize("aufgabe", ["endet", "haengt"])
def test_w16_erneut_einrichten_beendet_alten_dienst(lauf, aufgabe):
    # Nachbar: test_w16_aufgabe_richtig_beschrieben richtet ohne vorhandene Aufgabe ein.
    p, calls = lauf(aufgabe=aufgabe)
    namen = [c["name"] for c in calls]
    assert "Stop-ScheduledTask" in namen, namen
    stopp = namen.index("Stop-ScheduledTask")
    assert calls[stopp]["args"] == {"TaskName": "KS_cockpit_abo", "TaskPath": "\\"}
    if aufgabe == "haengt":
        assert p.returncode != 0
        assert "Register-ScheduledTask" not in namen and "Start-ScheduledTask" not in namen
        assert "laeuft nach" in p.stdout
        return
    assert p.returncode == 0, p.stdout + p.stderr
    register = namen.index("Register-ScheduledTask")
    assert namen[stopp + 1:register].count("Get-ScheduledTask") == 2
    assert namen.index("Start-ScheduledTask") > register
