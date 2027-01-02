"""#6512: echter PowerShell-Schritt, nur gh und Python an der Systemgrenze unecht."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = "beispiel/oeffentlich"
QUEUE = "mergify/merge-queue/main/pr-1"
pytestmark = [
    pytest.mark.skipif(os.name != "nt", reason="Windows-PowerShell ist die Workflow-Prozessgrenze"),
    pytest.mark.schwer(
        warum_nicht_leichter="Echter Workflow-Schritt braucht je Fall einmal PowerShell; gh und Python sind unecht",
        zustaendig="SYS-FIXDIENST-01 #6512",
    ),
]


def _lauf(nr, tag, conclusion="success", branch=QUEUE, repo=REPO):
    return {"id": nr, "created_at": f"2027-01-{tag:02d}T12:00:00Z",
            "conclusion": conclusion, "head_branch": branch,
            "head_repository": {"full_name": repo}}


@pytest.mark.parametrize("fall,erwartet,rote", [
    ("kein_roter", "300", 0),
    ("zwei_rote", "100", 2),
    ("mehr_rote_als_gruene", "100", 4),
    ("zaehlung_nicht_abrufbar", None, 0),
    ("zaehlung_kaputtes_json", None, 0),
    ("rote_ausserhalb_warteschlange", "300", 0),
    ("alte_rote_und_gleicher_zeitpunkt", "300", 0),
    ("cancelled_und_timed_out", "100", 2),
    ("unbrauchbare_und_fremde_gruene", "100", 1),
    ("letzter_gruener_der_warteschlange", "100", 2),
    ("zehn_gruene_handlaeufe_vor_roten", "100", 2),
    ("gruener_handlauf_nach_rotem", "200", 1),
    ("kein_gruener_warteschlangenlauf", None, 1),
    ("letzter_brauchbarer_als_rueckfall", "200", 4),
])
def test_6512_wahl_des_gruenen_laufs(tmp_path, fall, erwartet, rote):
    schritt, = [s for s in yaml.safe_load(
        (ROOT / ".github/workflows/ks-bau-pruefung.yml").read_text(encoding="utf-8")
    )["jobs"]["ks-zeitwerte"]["steps"] if s.get("id") == "rechnen"]
    gruene = [_lauf(300, 3), _lauf(200, 2), _lauf(100, 1)]
    rot = [_lauf(400 + i, 4, "failure") for i in range(rote)]
    unbrauchbar = []
    davor = []
    dazwischen = []
    danach = []
    if fall == "rote_ausserhalb_warteschlange":
        rot = [_lauf(400, 4, "failure", "main"), _lauf(401, 4, "cancelled", "ticket/1"),
               _lauf(402, 4, "timed_out", "x/mergify/merge-queue/main")]
    elif fall == "alte_rote_und_gleicher_zeitpunkt":
        danach = [_lauf(400, 2, "failure"), _lauf(401, 3, "failure")]
        rot = []
    elif fall == "cancelled_und_timed_out":
        rot = [_lauf(400, 4, "cancelled"), _lauf(401, 4, "timed_out")]
    elif fall == "unbrauchbare_und_fremde_gruene":
        gruene.insert(0, _lauf(350, 3, repo="fremd/fork"))
        unbrauchbar = [200]
    elif fall == "letzter_gruener_der_warteschlange":
        gruene[0]["head_branch"] = "main"
        rot = [_lauf(400, 3, "failure"), _lauf(401, 4, "failure")]
    elif fall == "letzter_brauchbarer_als_rueckfall":
        unbrauchbar = [100]
    elif fall == "zehn_gruene_handlaeufe_vor_roten":
        davor = [_lauf(600 + i, 5, branch="main") for i in range(10)]
    elif fall == "gruener_handlauf_nach_rotem":
        dazwischen = [_lauf(350, 3, branch="main")]
    elif fall == "kein_gruener_warteschlangenlauf":
        gruene = [_lauf(300, 3, branch="main")]
    laeufe = [*davor, *rot, *dazwischen, *gruene, *danach,
              _lauf(501, 1, "skipped"), _lauf(502, 1, "failure", repo="fremd/fork")]
    # V7: Abnahmefall 6 ersetzt Seiten-/Adress-/Wortlaut-Pruefungen durch Ergebnispruefungen.
    # Die Attrappe liefert auch fuer den alten Zwei-Abfragen-Weg dieselbe geordnete Historie.

    def ps_json(daten):
        return "'" + json.dumps(daten).replace("'", "''") + "'"

    auswahl = tmp_path / "auswahl.txt"
    output = tmp_path / "output.txt"
    env = os.environ.copy()
    env.update(RUNNER_TEMP=str(tmp_path), GITHUB_OUTPUT=str(output), GITHUB_REPOSITORY=REPO,
               PY_BASIS="Invoke-TestPython", KS_TEST_PYTHON="Invoke-TestPython")
    treiber = f"""
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
function gh {{
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'run' -and $args[1] -eq 'download') {{
        [IO.File]::WriteAllText('{auswahl.as_posix()}', [string]$args[2]); return
    }}
    $pfad = [string]$args[1]
    if ($pfad -match '/runs/([0-9]+)/artifacts') {{
        if (@({','.join(map(str, unbrauchbar))}) -contains [int]$Matches[1]) {{
            '{{"artifacts":[{{"name":"junit-Windows-teil-1","expired":true}}]}}'
        }} else {{ '{{"artifacts":[{{"name":"junit-Windows-teil-1","expired":false}}]}}' }}
        return
    }}
    if ('{fall}' -eq 'zaehlung_nicht_abrufbar') {{ $global:LASTEXITCODE = 1; return }}
    if ('{fall}' -eq 'zaehlung_kaputtes_json') {{ 'kein JSON'; return }}
    $historie = {ps_json({'workflow_runs': laeufe})} | ConvertFrom-Json
    if ($pfad -like '*status=success*') {{
        $historie.workflow_runs = @($historie.workflow_runs | Where-Object {{ $_.conclusion -eq 'success' }} | Select-Object -First 10)
    }}
    $historie | ConvertTo-Json -Depth 10 -Compress
}}
function Invoke-TestPython {{
    $global:LASTEXITCODE = 0
}}
""" + schritt["run"]
    shell = shutil.which("powershell") or shutil.which("pwsh")
    assert shell, "PowerShell fuer echten Workflow-Schritt erforderlich"
    # H6/V1: echter Shell-Schritt ohne main; 30 s nur Test-Haengerschutz wie beim vorhandenen Workflow-Test.
    lauf = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", treiber],
                          env=env, cwd=tmp_path, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert (auswahl.read_text(encoding="utf-8") if auswahl.exists() else None) == erwartet, lauf.stdout + lauf.stderr
    assert ("datei=ja" in (output.read_text(encoding="utf-8") if output.exists() else "")) == (erwartet is not None)
    assert ("::warning::" in lauf.stdout) == (erwartet is None)
