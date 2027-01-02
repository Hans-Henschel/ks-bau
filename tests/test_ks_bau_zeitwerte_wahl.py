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
    ("zaehlung_nicht_abrufbar", "300", 0),
    ("zaehlung_kaputtes_json", "300", 0),
    ("rote_ausserhalb_warteschlange", "300", 0),
    ("alte_rote_und_gleicher_zeitpunkt", "300", 0),
    ("cancelled_und_timed_out", "100", 2),
    ("unbrauchbare_und_fremde_gruene", "100", 1),
    ("letzter_gruener_der_warteschlange", "100", 2),
    ("letzter_brauchbarer_als_rueckfall", "200", 4),
])
def test_6512_wahl_des_gruenen_laufs(tmp_path, fall, erwartet, rote):
    schritt, = [s for s in yaml.safe_load(
        (ROOT / ".github/workflows/ks-bau-pruefung.yml").read_text(encoding="utf-8")
    )["jobs"]["ks-zeitwerte"]["steps"] if s.get("id") == "rechnen"]
    gruene = [_lauf(300, 3), _lauf(200, 2), _lauf(100, 1)]
    rot = [_lauf(400 + i, 4, "failure") for i in range(rote)]
    unbrauchbar = []
    if fall == "rote_ausserhalb_warteschlange":
        rot = [_lauf(400, 4, "failure", "main"), _lauf(401, 4, "cancelled", "ticket/1"),
               _lauf(402, 4, "timed_out", "x/mergify/merge-queue/main")]
    elif fall == "alte_rote_und_gleicher_zeitpunkt":
        rot = [_lauf(400, 2, "failure"), _lauf(401, 3, "failure")]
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
    # Auch Seitenwechsel, fremde Forks und nicht-rote Ergebnisse duerfen die Zahl nicht verfaelschen.
    seiten = [{"workflow_runs": rot[:1]}, {"workflow_runs": [
        *rot[1:], _lauf(500, 4, "success"), _lauf(501, 4, "skipped"),
        _lauf(502, 4, "failure", repo="fremd/fork"),
    ]}]

    def ps_json(daten):
        return "'" + json.dumps(daten).replace("'", "''") + "'"

    auswahl = tmp_path / "auswahl.txt"
    messung = tmp_path / "messung.txt"
    output = tmp_path / "output.txt"
    apis = tmp_path / "apis.txt"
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
    [IO.File]::AppendAllText('{apis.as_posix()}', "$pfad`n")
    if ($pfad -like '*status=success*') {{ {ps_json({"workflow_runs": gruene})}; return }}
    if ($pfad -match '/runs/([0-9]+)/artifacts') {{
        if (@({','.join(map(str, unbrauchbar))}) -contains [int]$Matches[1]) {{
            '{{"artifacts":[{{"name":"junit-Windows-teil-1","expired":true}}]}}'
        }} else {{ '{{"artifacts":[{{"name":"junit-Windows-teil-1","expired":false}}]}}' }}
        return
    }}
    if ('{fall}' -eq 'zaehlung_nicht_abrufbar') {{ $global:LASTEXITCODE = 1; return }}
    if ('{fall}' -eq 'zaehlung_kaputtes_json') {{ 'kein JSON'; return }}
    if (-not ($args -contains '--paginate') -or -not ($args -contains '--slurp')) {{
        throw 'Zaehlen muss alle Seiten lesen'
    }}
    {ps_json(seiten)}
}}
function Invoke-TestPython {{
    [IO.File]::WriteAllText('{messung.as_posix()}', ($args -join '|'))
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
    assert auswahl.read_text(encoding="utf-8") == erwartet, lauf.stdout + lauf.stderr
    # Python liest den gemeinsamen Elternordner; die Laufnummer gehoert nur zum Download-Ziel.
    assert f"--junit-ordner|{tmp_path.as_posix()}/zeitwerte-junit|" in messung.read_text(encoding="utf-8").replace("\\", "/")
    assert "datei=ja" in output.read_text(encoding="utf-8")
    assert f"Lauf {erwartet}" in lauf.stdout and f"rote Laeufe: {rote}" in lauf.stdout
    if fall.startswith("zaehlung_"):
        assert "::warning::" in lauf.stdout
    else:
        assert "::warning::" not in lauf.stdout
    assert "created=" in apis.read_text(encoding="utf-8")
