"""GL-17D: echter Starter-Kontrollfluss, poodle nur an der Programmgrenze ersetzt.

V1: vier Kindlaeufe pruefen unterschiedliche echte Halterketten.
V5: gezielte Laeufe ohne -n laut Bauauftrag, kein -n auto. 120 s nur H6-Testschutz.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import mutations_start as m
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echte Elternketten unter build/graph_pytest/landen/ci brauchen Kindprozesse",
    zustaendig="GL-17D #3458")


@pytest.fixture
def welt(tmp_path, monkeypatch):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "conftest.py").write_text("# pytest_lastriegel", encoding="utf-8")
    (tmp_path / "scripts/pytest_lastriegel.py").write_text("# poodle_pruefen", encoding="utf-8")
    konfig = tmp_path / "poodle.toml"
    konfig.write_text("", encoding="utf-8")
    monkeypatch.setattr(m.shutil, "which", lambda p: "fake-poodle")
    return konfig


@pytest.mark.parametrize("worker,erwartet", [(23, 5), (3, 3)])
@pytest.mark.parametrize("grund", ["frei", "fehler", "aus"])
def test_starter_deckel_einlass_exit_und_umgebung(welt, monkeypatch, capsys, worker, erwartet, grund):
    schritte = []

    @contextmanager
    def einlass(stelle, set_id, **kw):
        assert (stelle, set_id) == ("ci", "3458")
        assert kw == dict(set_ordner=welt.parent, quelle="mutation_lokal", kind_von=("ci",))
        schritte.append("einlass")
        yield SimpleNamespace(grund=grund)
        schritte.append("freigabe")

    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    if grund == "aus":
        monkeypatch.setenv("KS_START_KOORDINATION", "aus")

    def run(argv, **kw):
        assert schritte == ["einlass"]
        assert argv == ["fake-poodle", "-w", "99", "-c", "fremd.toml",
                        "-c", str(welt), "-w", str(erwartet)]
        assert kw["cwd"] == welt.parent and kw["stdin"] == subprocess.DEVNULL
        assert kw["env"].get("KS_START_KOORDINATION") == ("aus" if grund in ("fehler", "aus") else None)
        for k, v in verborgen_kwargs().items():
            assert kw[k] == v
        return SimpleNamespace(returncode=17)

    monkeypatch.setattr(m.startkoordination, "einlass", einlass)
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=run, DEVNULL=subprocess.DEVNULL))
    assert m.main(["--konfig", str(welt), "--set-id", "3458", "--worker", str(worker),
                   "--", "-w", "99", "-c", "fremd.toml"]) == 17
    assert schritte == ["einlass", "freigabe"]
    text = capsys.readouterr().err
    assert ("auf 5 gedeckelt" in text) == (worker == 23)
    assert ("Tor gestoert" in text) == (grund == "fehler")
    assert os.environ.get("KS_START_KOORDINATION") == ("aus" if grund == "aus" else None)


@pytest.mark.parametrize("defekt", ["poodle", "conftest", "conftest_alt", "regel", "konfig"])
def test_fehlt_ohne_einlass_und_kind(welt, monkeypatch, capsys, defekt):
    def verboten(*a, **kw):
        pytest.fail("Kein Einlass und kein poodle bei Vorpruef-Fehler")

    monkeypatch.setattr(m.startkoordination, "einlass", verboten)
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=verboten))
    if defekt == "poodle":
        monkeypatch.setattr(m.shutil, "which", lambda p: None)
    elif defekt == "conftest":
        (welt.parent / "conftest.py").unlink()
    elif defekt == "conftest_alt":
        (welt.parent / "conftest.py").write_text("# keine Regel", encoding="utf-8")
    elif defekt == "regel":
        (welt.parent / "scripts/pytest_lastriegel.py").write_text("# alt", encoding="utf-8")
    else:
        welt.unlink()
    assert m.main(["--konfig", str(welt), "--set-id", "3458"]) == 2
    assert ("poodle nicht gefunden" if defekt == "poodle" else "Ordner ohne Riegel-Regel") in capsys.readouterr().err


def test_worker_muss_positiv_sein(welt):
    with pytest.raises(SystemExit) as exc:
        m.main(["--konfig", str(welt), "--set-id", "3458", "--worker", "0"])
    assert exc.value.code == 2


def test_startfehler_ist_laut_und_gibt_frei(welt, monkeypatch, capsys):
    schritte = []

    @contextmanager
    def einlass(*a, **kw):
        schritte.append("einlass")
        try:
            yield SimpleNamespace(grund="frei")
        finally:
            schritte.append("freigabe")

    def kaputt(*a, **kw):
        raise OSError("Start-Probe")

    monkeypatch.setattr(m.startkoordination, "einlass", einlass)
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=kaputt, DEVNULL=subprocess.DEVNULL))
    assert m.main(["--konfig", str(welt), "--set-id", "3458"]) == 2
    assert schritte == ["einlass", "freigabe"]
    assert "poodle nicht startbar: Start-Probe" in capsys.readouterr().err


@pytest.mark.parametrize("aussen", ["build", "graph_pytest", "landen", "ci"])
def test_echte_verschachtelte_halter(welt, tmp_path, aussen):
    (tmp_path / "export").mkdir()
    env = dict(os.environ, KS_START_DIR=str(tmp_path / "tor"),
               KS_TOR_TEXTFILE_DIR=str(tmp_path / "export"))
    env.pop("KS_START_KOORDINATION", None)
    env.pop("KS_START_VORRANG", None)
    code = f"""
import sys, json
sys.path.insert(0, {str(ROOT)!r})
from types import SimpleNamespace
from scripts import mutations_start as m
sk = m.startkoordination
sk.messen = lambda: 0.0
def run(*a, **kw):
    kette = sk.vorfahr_halter_stellen()
    assert kette == {('ci',) if aussen == 'ci' else ('ci', aussen)!r}, kette
    print('KETTE=' + json.dumps(kette))
    return SimpleNamespace(returncode=0)
m.subprocess = SimpleNamespace(run=run, DEVNULL=-3)
assert m.main(['--konfig', {str(welt)!r}, '--set-id', '3458', '--poodle', sys.executable]) == 0
"""
    code = (f"import sys, subprocess\nsys.path.insert(0, {str(ROOT)!r})\n"
            "from scripts import startkoordination as sk\n"
            "from scripts.start_hilfe import verborgen_kwargs\n"
            f"with sk.einlass({aussen!r}, 'aussen', messer=lambda: 0.0):\n"
            f"    cp = subprocess.run([sys.executable, '-c', {code!r}], stdin=subprocess.DEVNULL, timeout=110, **verborgen_kwargs())\n"
            "raise SystemExit(cp.returncode)\n")
    cp = subprocess.run([sys.executable, "-c", code], env=env, cwd=tmp_path,
                        stdin=subprocess.DEVNULL, capture_output=True, text=True,
                        timeout=120, **verborgen_kwargs())
    assert cp.returncode == 0, cp.stdout + cp.stderr
    assert "KETTE=" in cp.stdout
    log = [json.loads(z) for z in (tmp_path / "tor/ereignisse.jsonl").read_text().splitlines()]
    einlass = [e for e in log if e.get("ereignis") == "einlass"]
    assert [e["stelle"] for e in einlass] == (["ci"] if aussen == "ci" else [aussen, "ci"])
    if aussen != "ci":
        assert einlass[-1]["quelle"] == "mutation_lokal" and einlass[-1]["grund"] != "kind"
    assert not list((tmp_path / "tor").glob("nr_*.json"))
