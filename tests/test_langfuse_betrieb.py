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
SKRIPTE = ["sicherung.ps1", "ruecksicherung.ps1", "vhdx_verkleinern.ps1"]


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


def _code(name):
    """Skripttext ohne Kommentarzeilen (Kommentare duerfen alte Namen als Begruendung nennen)."""
    zeilen = (BETRIEB / name).read_text(encoding="utf-8").splitlines()
    return chr(10).join(z for z in zeilen if not z.lstrip().startswith("#"))


def test_t4_sicherung_ohne_zwischenablage_tmp_chb():
    """#4402 E2: ClickHouse-Export per Wegwerf-Client ueber stdout, nie ueber /tmp/chb im Server-Container
    und nie ueber einen schreibenden Bind-Mount (errno 12 sporadisch, Messung 2026-12-15)."""
    code = _code("sicherung.ps1")
    assert "/tmp/chb" not in code, "Rueckfall auf die Zwischenablage /tmp/chb im Server-Container (waechst die vhdx)"
    assert "cp clickhouse:" not in code
    assert "run --rm --no-deps" in code and "/dev/stdout" in code
    assert "${ChDir}:/out" not in code, "schreibender Bind-Mount fuer ClickHouse nach G: scheiterte sporadisch mit errno 12"
    assert ":/in:ro" in code, "nur lesender Mount fuer die Pruefung"
    assert "7.4" in code, "Umleitung nativer Bytes braucht pwsh >= 7.4"


def test_t5_clickhouse_export_zstd_direkt():
    code = _code("sicherung.ps1")
    assert "INTO OUTFILE" in code and "TRUNCATE COMPRESSION" in code and "zstd" in code and "LEVEL 3" in code
    assert ".native.zst" in code
    assert "FORMAT Native" in code


def test_t6_zeilenzahl_pruefung_vor_manifest():
    """Pruefung roh gegen roh (count vorher <= Datei <= count nachher); bei Abweichung Abbruch vor dem Manifest."""
    code = _code("sicherung.ps1")
    assert "clickhouse-local" in code and "file('$f'" in code
    assert "RawBLOB" in code, "leere Tabellen (z. B. audit_logs): Native liefert ohne Zeilen keine Struktur; Probelauf 2026-12-14 brach daran ab"
    assert "FINAL" not in code, "roh zaehlen: FINAL wuerde ReplacingMergeTree-Duplikate verdecken"
    assert "[long]@(ChAbfrage" in code and "$tabs = @(ChAbfrage" in code, "Einzelwert muss Array bleiben: sonst liefert [0] das erste ZEICHEN ('0' -> 48), Handlauf 2026-12-15"
    assert "-lt $vor" in code and "-gt $nach" in code
    assert code.index("FEHLER: Zeilenzahl") < code.index('Set-Content -Encoding UTF8 (Join-Path $Ziel "manifest.txt")')
    # Anzahl-Regel zaehlt nur Staende mit Manifest
    assert "manifest.txt" in code[code.index("function Bereinige-NachAnzahl"):code.index("try {")]


def test_t7_ruecksicherung_liest_neu_und_alt():
    code = _code("ruecksicherung.ps1")
    assert "*.native.zst" in code and "COMPRESSION 'zstd'" in code and "FROM INFILE" in code
    assert "*.native" in code.replace("*.native.zst", ""), "Alt-Format *.native muss lesbar bleiben (Alt-Staende auf C:/D:)"
    assert "MVT" in code, "MV-Ziel-Logik (events_core) muss bleiben"


def test_t8_vhdx_skript_parameter_und_fstrim_container():
    code = _code("vhdx_verkleinern.ps1")
    kopf = code[code.index("param("):code.index("$ErrorActionPreference")]
    assert "$Ablage" in kopf and "G:/Sicherungen/langfuse" in kopf
    assert "$LogDir" in kopf and r"tools\langfuse" in kopf
    assert "docker run --rm --privileged" in code and "fstrim" in code
    assert "wsl -d docker-desktop" not in code and "'-d', 'docker-desktop'" not in code
    assert "Optimize-VHD" in code and "diskpart" in code and "compact vdisk" in code
    assert "$MyInvocation" not in code, "Pfade nicht mehr vom Skriptort ableiten"


def test_t9_vhdx_diskpart_detach_auch_im_fehlerfall():
    """Audit #4402: scheitert compact, muss das Abbild trotzdem abgekoppelt werden (finally mit eigenem select+detach)."""
    code = _code("vhdx_verkleinern.ps1")
    fin = code[code.index("} finally {"):]
    assert "detach vdisk" in fin and "select vdisk" in fin and "diskpart.exe /s" in fin


def test_t10_vhdx_ohne_optimize_vhd_nimmt_diskpart_statt_abbruch():
    code = _code("vhdx_verkleinern.ps1")
    assert 'throw "Optimize-VHD nicht vorhanden' not in code
    assert "$dpNoetig = -not $HatOptimize" in code


def test_t11_ruecksicherung_tr_literal_einzeilig():
    """Audit #4402: tr -d Backslash-r darf kein mehrzeiliges Literal sein (Zeilenumbruch/CR zwischen den Hochkommas)."""
    text = (BETRIEB / "ruecksicherung.ps1").read_text(encoding="utf-8")
    zeile = "tr -d '" + chr(92) + "r'"
    assert not re.search("tr -d '[" + chr(13) + chr(10) + "]", text), "tr -d '<Zeilenumbruch>' zerbricht das Literal"
    assert text.count(zeile) >= 3


def test_t12_export_client_ohne_log_treiber():
    """Audit R4: stdout des Export-Containers wuerde sonst ueber den json-file-Log-Treiber in die vhdx laufen
    (gemessen 2026-12-15: Spitze +2,87 GB bei events_full, mit Treiber none +18 MB)."""
    code = _code("sicherung.ps1")
    assert "driver: none" in code and "logging:" in code
    assert code.count("docker compose @ChCompose run") == 4, "jeder Client-Aufruf muss den Override tragen"
    assert "docker compose -p $Projekt run" not in code
    assert "'-f', $ChOverride" in code and "Remove-Item -LiteralPath $ChOverride" in code

