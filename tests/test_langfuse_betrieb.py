"""#3698: Langfuse-Sicherungsskripte im Repo (tools/langfuse_betrieb/).

Fangen Pfad-, Syntax- und Geheimnis-Fehler; nicht Docker-Verhalten, Archiv-Inhalt, echte Ruecksicherung.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import worker_start as ws  # noqa: E402
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='der PowerShell-Parser laesst sich nur ueber pwsh als Kindprozess aufrufen (subprocess.run)',
    zustaendig='ticket-3698 (Langfuse-Betrieb)',
)

BETRIEB = REPO / "tools" / "langfuse_betrieb"
SKRIPTE = ["sicherung.ps1", "ruecksicherung.ps1"]


def test_t1_sicherung_ps1_zeigt_auf_repo_fassung():
    ziel = Path(ws.SICHERUNG_PS1).resolve()
    assert ziel == (BETRIEB / "sicherung.ps1").resolve()
    assert ziel.is_file()


@pytest.mark.parametrize("name", SKRIPTE)
def test_t2_skript_laedt_mit_powershell_parser(name):
    pwsh = shutil.which("pwsh") or shutil.which("pwsh.exe")
    if not pwsh:
        pytest.skip("nicht ausgefuehrt: pwsh nicht auf PATH")
    cmd = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
           "$env:KS_PARSE_DATEI,[ref]$t,[ref]$e); if ($e.Count) { $e | % { $_.ToString() }; exit 1 }")
    r = subprocess.run([pwsh, "-NoProfile", "-Command", cmd], env={**os.environ, "KS_PARSE_DATEI": str(BETRIEB / name)},
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                       **verborgen_kwargs())
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def test_t3_keine_zugangsdaten_im_betriebsordner():
    dateien = [p for p in BETRIEB.rglob("*") if p.is_file()]
    assert dateien
    for p in dateien:
        assert not p.name.startswith(".env") and p.name != "probe.env", p
        assert "compose" not in p.name.lower(), p
        text = p.read_text(encoding="utf-8", errors="replace")
        zuweisung = re.compile(
            r"""(?i)\b[\w]*(PASSWORD|SECRET|KEY)[\w]*\s*[=:]\s*(["']?)[A-Za-z0-9+/_\-.]{6,}\2(?=\s|$)""")
        for zeile in text.splitlines():
            if zeile.lstrip().startswith("#"):
                continue
            m = zuweisung.search(zeile)
            assert not m or "$" in zeile[m.start():m.end()], "%s: %s" % (p.name, zeile)
