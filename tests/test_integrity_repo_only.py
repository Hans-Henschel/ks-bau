"""Tests integrity_check.py — Bau-System-Pruefungen ohne Foto.

Herkunft: W-Integrity-Foto-RepoOnly-1 (Foto nur Repo-Code + deterministisch). Seit
W-INTEGRITY-WEGB-1 (Hans "B", 2026-10-23) gibt es kein Foto mehr: Foto-Code,
.integrity_state/baseline.json und die neun Foto-Tests sind weg (E1-E3; die neun Foto-Tests sind mit W-INTEGRITY-WEGB-1 E3 entfernt; sie sind im Testgate abgemeldet (`scripts/testgate.py ausserdienst`, W-INTEGRITY-WEGB-1)). Den Schrumpf-Schutz traegt der
Pull-Request (scripts/schrumpf_pruefung.py, tests/test_schrumpf_pruefung.py).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import integrity_check as ic
from scripts.start_hilfe import verborgen_kwargs

# Die Datei startet Kindprozesse (echtes pyflakes); Marke je Datei nach Regel "schwere Tests" (d).
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes pyflakes prueft Interpreter und PATH-Grenze",
    zustaendig="ticket-4647")


@pytest.mark.parametrize("fall", [
    "timeout_bytes", "timeout_str", "timeout_leer", "traceback", "modul_pfad",
    "absturz_stdout", "absturz_all", "absturz_kein_fund",
])
def test_ausfall_hat_eigenen_code_und_fail_geht_vor(tmp_path, monkeypatch, capsys, fall):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (tmp_path / "probe.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(ic, "BASE_DIR", tmp_path)
    def run(argv, **kwargs):
        raise OSError("Startfehler")
    monkeypatch.setattr(ic.subprocess, "run", run)
    ausfall = ic.check_pyflakes()
    assert ausfall.fail_count == 0 and ausfall.ok_count == 0
    assert ic.print_report([ausfall]) == 3
    aus = capsys.readouterr().out
    assert "AUSFALL" in aus and "::warning::" in aus
    assert "Startfehler" in summary.read_text(encoding="utf-8")
    hart = ic.CategoryResult("Python", fail_count=1)
    hart.issues.append(ic.Issue("FAIL", "python", "probe.py", "SyntaxError"))
    assert ic.print_report([ausfall, hart]) == 1
    assert "SyntaxError" in capsys.readouterr().out

    # W13-C1c E2: Ein Absturz darf bereits ausgegebene harte Funde nicht verschlucken.
    def crash(argv, **kwargs):
        return subprocess.CompletedProcess(
            argv, 1, "probe.py:1:1: undefined name 'fehlt'\n",
            "Traceback (most recent call last):\nRuntimeError: kaputt\n")
    monkeypatch.setattr(ic.subprocess, "run", crash)
    gemischt = ic.check_pyflakes()
    assert gemischt.fail_count == 1 and gemischt.ausfall_count == 1
    assert gemischt.ok_count == 0
    assert ic.print_report([gemischt]) == 1
    aus = capsys.readouterr().out
    assert "undefined name 'fehlt'" in aus and "AUSFALL" in aus
    assert "::warning::" in aus

    # W13-C1c Runde 4: Nur echte stdout-Fundzeilen bleiben neben Ausfall hart.
    fund = "probe.py:1:1: undefined name 'fehlt'\n"
    python_vorspann = sys.executable
    if ":" not in python_vorspann:
        python_vorspann = "Interpreter: " + python_vorspann
    def ausgefallen(argv, **kwargs):
        if fall.startswith("timeout"):
            output = {"timeout_bytes": fund.encode("utf-8"),
                      "timeout_str": fund, "timeout_leer": None}[fall]
            raise subprocess.TimeoutExpired(
                argv, 30, output=output,
                stderr=b"RuntimeError: undefined name 'kein_fund'\n")
        stdout, stderr = {
            "traceback": ("", "Traceback (most recent call last):\n"
                          "RuntimeError: undefined name 'kein_fund'\n"),
            "modul_pfad": ("", python_vorspann + ": No module named pyflakes"),
            "absturz_stdout": (fund, "Traceback (most recent call last):\n"
                               "RuntimeError: undefined name 'kein_fund'\n"),
            "absturz_all": (fund.rstrip("\n") + " in __all__\n",
                            "Traceback (most recent call last):\nRuntimeError: kaputt\n"),
            "absturz_kein_fund": (
                "undefined name 'kein_fund'\nprobe.py:1: undefined name 'kein_fund'\n",
                "Traceback (most recent call last):\nRuntimeError: kaputt\n"),
        }[fall]
        return subprocess.CompletedProcess(argv, 1, stdout, stderr)
    monkeypatch.setattr(ic.subprocess, "run", ausgefallen)
    ergebnis = ic.check_pyflakes()
    hat_fund = fall in ("timeout_bytes", "timeout_str", "absturz_stdout", "absturz_all")
    assert ergebnis.ausfall_count == 1
    assert ergebnis.fail_count == int(hat_fund)
    assert ergebnis.warn_count == 0 and ergebnis.ok_count == 0
    assert [i.level for i in ergebnis.issues].count("AUSFALL") == 1
    assert all(i.message == "undefined name 'fehlt'"
               for i in ergebnis.issues if i.level == "FAIL")
    assert ic.print_report([ergebnis]) == (1 if hat_fund else 3)
    assert "AUSFALL" in capsys.readouterr().out


def test_ledger_fund_meldet_ohne_fail(tmp_path, monkeypatch, capsys):
    live = tmp_path / "docs" / "vorhaben" / "bench_data" / "live"
    live.mkdir(parents=True)
    (live / "probe.jsonl").write_text("{}\n", encoding="utf-8")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(ic, "BASE_DIR", tmp_path)
    bruch = SimpleNamespace(file="probe.jsonl", line_no=1, kind="hash", detail="Kettenbruch")
    for art in ("breaks", "git_anchor_breaks", "import", "replay"):
        def replay(**kwargs):
            if art == "replay":
                raise RuntimeError("Replay kaputt")
            return SimpleNamespace(ok=False, breaks=[bruch] if art == "breaks" else [],
                                   git_anchor_breaks=[bruch] if art == "git_anchor_breaks" else [])
        monkeypatch.setattr(ic, "_blrv", None if art == "import" else SimpleNamespace(replay=replay))
        result = ic.check_bench_live_chain()
        assert result.fail_count == 0 and result.ok_count == 0
        assert ic.print_report([result]) == (3 if art in ("import", "replay") else 0)
        assert "::warning::" in capsys.readouterr().out
    text = summary.read_text(encoding="utf-8")
    assert "Kettenbruch" in text and "Replay kaputt" in text and "nicht importierbar" in text


def test_keine_app_pruefungen_mehr(monkeypatch):
    # E2 (f) W-INTEGRITY-RAUSCHEN-1: die sechs App-Pruefungen und ihr Zubehoer sind weg;
    # Bau-Pruefungen bleiben. W-INTEGRITY-WEGB-1 E3: sieben Pruefungen, kein Foto-Teil;
    # #1004: Owner-Drift entfiel (owner_drift_check.py geloescht) -> sechs.
    names = [cr.name for cr in ic.run_all_checks()]
    assert len(names) == 6, names
    assert not any("Owner-Drift" in n for n in names), names
    assert not any("Drift vs." in n or "Baseline" in n for n in names), names
    for verboten in ("Persona", "Knowledge", "JSON", "YAML", "DNA", "Frontend"):
        assert not any(verboten in n for n in names), (verboten, names)
    for gone in ("APP_UMGEZOGENE_DATEIEN", "paths", "check_json", "_user_data_glob_patterns"):
        assert not hasattr(ic, gone), gone
    for kept in ("Python-Module", "Pyflakes", "Deny-Policy-Sync"):
        assert any(kept in n for n in names), (kept, names)
    for gone in ("BASELINE_FILE", "BASELINE_TRACK_PATTERNS", "save_baseline", "check_drift"):
        assert not hasattr(ic, gone), gone
    # --baseline ist laut weg (kein Alias): Exit 2 des Aufruf-Parsers
    monkeypatch.setattr(sys, "argv", ["integrity_check.py", "--baseline"])
    with pytest.raises(SystemExit) as fehler:
        ic.main()
    assert fehler.value.code == 2


@pytest.mark.schwer(warum_nicht_leichter="Echtes pyflakes prueft Interpreter und PATH-Grenze", zustaendig="ticket-4647")
def test_pyflakes_unbekannter_name_ist_fail(tmp_path, monkeypatch):
    quelle = tmp_path / "probe.py"
    quelle.write_text("print(gibt_es_nicht)\n", encoding="utf-8")
    # Das kaputte python3 bleibt als Nachweis, dass der Stand vor E1 hier rot war.
    kaputt = tmp_path / "bin"
    kaputt.mkdir()
    if os.name == "nt":
        shutil.copyfile(sys.executable, kaputt / "python3.exe")
        (kaputt / "python3._pth").write_text("fehlt\n", encoding="utf-8")
    else:
        platzhalter = kaputt / "python3"
        platzhalter.write_text("#!/bin/sh\nexit 127\n", encoding="utf-8")
        platzhalter.chmod(0o755)
    monkeypatch.setenv("PATH", str(kaputt) + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(ic, "BASE_DIR", tmp_path)
    def run(argv, **kwargs):
        # Windows sucht sonst vor PATH im Ordner des laufenden Python.
        # Nur die Fremdprogramm-Aufloesung folgt hier ausdruecklich PATH.
        if argv[0] == "python3":
            argv = [shutil.which("python3"), *argv[1:]]
        kwargs.pop("creationflags", None)
        return subprocess.run(argv, **kwargs, **verborgen_kwargs())

    # Nur ic bekommt den Ersatz; run() selbst ruft das echte subprocess.run.
    monkeypatch.setattr(ic, "subprocess",
                        SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    ergebnis = ic.check_pyflakes()
    assert ergebnis.fail_count == 1, ergebnis
    assert ergebnis.ok_count == 0
    assert any("undefined name 'gibt_es_nicht'" in i.message for i in ergebnis.issues)


@pytest.mark.parametrize("fall,grund", [
    ("modul", "No module named pyflakes"),
    ("exit", "9009"),
    ("leer", "ohne Ausgabe"),
    ("timeout", "30"),
    ("start", "Startfehler"),
])
def test_pyflakes_nicht_gelaufen_ist_fail(tmp_path, monkeypatch, fall, grund):
    (tmp_path / "probe.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(ic, "BASE_DIR", tmp_path)

    def run(argv, **kwargs):
        if fall == "timeout":
            raise subprocess.TimeoutExpired(argv, 30)
        if fall == "start":
            raise OSError("Startfehler")
        code, stdout, stderr = {
            "modul": (1, "", "No module named pyflakes"),
            "exit": (9009, "", ""),
            "leer": (1, "", ""),
        }[fall]
        return subprocess.CompletedProcess(argv, code, stdout, stderr)

    monkeypatch.setattr(ic.subprocess, "run", run)
    ergebnis = ic.check_pyflakes()
    # W13-C1c E2, CF33/CF34, Hans 2026-12-29: Ausfall ist weder Fund noch OK.
    assert ergebnis.ausfall_count == 1 and ergebnis.fail_count == 0, ergebnis
    assert ergebnis.ok_count == 0
    assert all(i.level == "AUSFALL" for i in ergebnis.issues)
    meldung = "\n".join(i.message for i in ergebnis.issues)
    assert grund in meldung
    assert f"{sys.executable} -m pip install -r requirements-adapter.txt" in meldung


@pytest.mark.schwer(warum_nicht_leichter="Echtes pyflakes belegt OK und WARN statt Dauer-Rot", zustaendig="ticket-4647")
def test_pyflakes_saubere_datei_ok_unbenutzter_import_warn(tmp_path, monkeypatch):
    quelle = tmp_path / "probe.py"
    monkeypatch.setattr(ic, "BASE_DIR", tmp_path)
    quelle.write_text("x = 1\n", encoding="utf-8")
    sauber = ic.check_pyflakes()
    assert (sauber.ok_count, sauber.warn_count, sauber.fail_count) == (1, 0, 0)
    quelle.write_text("import os\n", encoding="utf-8")
    warnung = ic.check_pyflakes()
    assert (warnung.ok_count, warnung.warn_count, warnung.fail_count) == (0, 1, 0)
    assert any("imported but unused" in i.message for i in warnung.issues)


def test_pyflakes_absturz_mit_exit_eins_ist_fail(tmp_path, monkeypatch):
    (tmp_path / 'probe.py').write_text('x = 1\n', encoding='utf-8')
    monkeypatch.setattr(ic, 'BASE_DIR', tmp_path)
    traceback = 'Traceback (most recent call last):\n  File "api.py", line 1\nUnicodeEncodeError: charmap\n'

    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, '', traceback)

    monkeypatch.setattr(ic.subprocess, 'run', run)
    ergebnis = ic.check_pyflakes()
    # W13-C1c E2, CF34, Hans 2026-12-29: Absturz mit 1 bleibt Ausfall, nicht Fund.
    assert ergebnis.ausfall_count == 1 and ergebnis.fail_count == 0, ergebnis
    assert ergebnis.ok_count == 0
    assert any('nicht gelaufen' in i.message and 'Traceback' in i.message for i in ergebnis.issues)


@pytest.mark.schwer(warum_nicht_leichter='Echter Kindprozess unter Nicht-UTF8 belegt beide Kodierungen', zustaendig='ticket-4647')
def test_pyflakes_unbekannter_unicode_name_ist_fail(tmp_path, monkeypatch):
    (tmp_path / 'probe.py').write_text('print(\u0394x)\n', encoding='utf-8')
    monkeypatch.setattr(ic, 'BASE_DIR', tmp_path)
    monkeypatch.setenv('PYTHONUTF8', '0')
    monkeypatch.setenv('PYTHONIOENCODING', 'cp1252')
    ergebnis = ic.check_pyflakes()
    assert ergebnis.fail_count == 1, ergebnis
    assert any("undefined name '\u0394x'" in i.message for i in ergebnis.issues)
    assert not any('Traceback' in i.message for i in ergebnis.issues)


def test_pyflakes_syntaxfehler_bleibt_warn(tmp_path, monkeypatch):
    (tmp_path / 'probe.py').write_text('if :\n', encoding='utf-8')
    monkeypatch.setattr(ic, 'BASE_DIR', tmp_path)
    ergebnis = ic.check_pyflakes()
    assert ergebnis.fail_count == 0, ergebnis
    assert ergebnis.warn_count > 0 and ergebnis.ok_count == 0
    assert any('invalid syntax' in i.message for i in ergebnis.issues)


def test_paketliste_gleiche_versionen_wie_ci_liste():
    root = Path(__file__).resolve().parent.parent

    def pins(name):
        return dict(zeile.split("==", 1) for roh in (root / name).read_text(
            encoding="utf-8").splitlines() if (zeile := roh.split("#", 1)[0].strip()))

    adapter = pins("requirements-adapter.txt")
    ci = pins("requirements-ci-hosted.txt")
    assert {"pyflakes", "psutil", "PyYAML"} <= adapter.keys()
    for paket in adapter.keys() & ci.keys():
        assert adapter[paket] == ci[paket], paket
