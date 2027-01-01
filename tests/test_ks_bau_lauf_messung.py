"""Echte tmp-Prozessproben; nie die Repo-Probe-Menge starten.

V1-Abweichung: sitecustomize und Vererbung sind nur mit echten Kindern belegbar.
Alle Test-Schreiborte: tmp_path (H5); keine fremden Dienste/Programme.
Zaeher-Tests: echte Mini-Git-Repos (git grep liest nur getrackte Dateien);
semgrep wird an der Prozessgrenze gemockt; der echte Lauf ist die Ausgangsmessung.
"""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from scripts import ks_bau_lauf_messung as m
from scripts import start_hilfe
from scripts.start_hilfe import flags_verborgen
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN
_REL_BELEGE = _ort_wurzeln.REL_BELEGE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Audit-Hook und sitecustomize-Vererbung muessen echte Python-Kinder treiben; reine Ausdruckstests belegten die Prozessgrenze nicht",
    zustaendig="ticket-3543",
)


@pytest.fixture(scope="module")
def win_venv(tmp_path_factory):
    """Ein frisches Windows-venv ohne pip — E19 braucht den echten Redirector.

    Quelle: CI-Lauf 47365701901 (Windows-Runner, Python aus einem venv).
    Konsequenz: beide venv-Tests teilen sich einen Anlauf; zeitliche Grenze
    180 s ist eine Test-Wartezeit (H6), kein Produkt-Limit.
    """
    if sys.platform != "win32":
        pytest.skip("Windows-venv-Redirector ist die CI-Prozessgrenze")
    venv = tmp_path_factory.mktemp("venv") / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)],
                   check=True, stdin=subprocess.DEVNULL, capture_output=True,
                   timeout=180, creationflags=flags_verborgen())
    return venv


# Wert 60 s; Quelle H6, Schutz gegen defekten/hängenden Test-Kindcode (kein
# Produktions-Limit). DEVNULL kommt aus _execute; Timeout ist roter Test.
def bounded_execute(command, cwd, env, stdout, stderr):
    with stdout.open("wb") as out, stderr.open("wb") as err:
        with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=err,
                              creationflags=flags_verborgen()) as child:
            try:
                return child.wait(timeout=60), child.pid
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise


@pytest.mark.parametrize("execute", [m._execute, bounded_execute])
@pytest.mark.parametrize("windows", [True, False])
def test_execute_platform_creationflags(tmp_path, monkeypatch, execute, windows):
    # E16: echter Start-Helfer bis zur Betriebssystemgrenze Popen; kein Linux
    # erforderlich. _NT ist der ausdrueckliche Plattform-Testschalter der Hilfe.
    # Naechster Test test_neutral_green prueft nur die aktuelle Host-Plattform.
    monkeypatch.setattr(start_hilfe, "_NT", windows)
    calls = []

    class Child:
        pid = 123

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def wait(self, **kwargs):
            return 0

    def popen(command, **kwargs):
        calls.append(kwargs)
        return Child()

    monkeypatch.setattr(subprocess, "Popen", popen)
    result = execute([sys.executable, "-c", "pass"], tmp_path, {},
                     tmp_path / "stdout", tmp_path / "stderr")
    assert result == (0, 123)
    assert len(calls) == 1
    assert calls[0]["creationflags"] == (0x08000000 if windows else 0)
    assert calls[0]["stdin"] == subprocess.DEVNULL


def run(tmp_path, source, *, blocked_name="gesperrt", block=True, kind="mini", modules=()):
    code = tmp_path / "produkt"
    code.mkdir()
    blocked = tmp_path / blocked_name
    blocked.mkdir(parents=True)
    target = blocked / "daten.txt"
    target.write_text("werkstatt", encoding="utf-8")
    script = code / "mini.py"
    script.write_text(source.replace("TARGET", repr(str(target))), encoding="utf-8")
    for name in modules:
        (code / name).write_text("VALUE = 'produkt'\n", encoding="utf-8")
    # Das ganze explizit erzeugte Mini-Produkt ist die Code-Wurzel (inklusive
    # Daten-/Home-Attrappen). Nicht dessen beliebiger CI-basetemp-Vorfahre.
    # Werkstattmuster INNERHALB dieses Baums und explizite Sperren bleiben aktiv:
    # test_patterns_detect_foreign_workshop_under_temp prueft genau das.
    result = m.run_probes([(kind, [sys.executable, str(script)])], [blocked] if block else [],
                          tmp_path / "logs", tmp_path, execute=bounded_execute)
    return result, target


def test_neutral_green(tmp_path):
    result, _ = run(tmp_path, "from pathlib import Path\n"
                    "assert list(Path.cwd().iterdir()) == []\n"
                    "Path('nur-temp.txt').write_text('ok')\n")
    assert result["exit_code"] == 0
    assert result["hits"] == 0
    assert result["by_kind"]["mini"]["failures"] == 0


def test_blocked_open_red_exactly_one(tmp_path):
    result, target = run(tmp_path, "open(TARGET).read()\n")
    assert result["exit_code"] == 1
    assert result["hits"] == 1
    assert result["by_prefix"][str(target.parent)] == 1
    rows = m._rows(Path(result["results"][0]["log"]))
    hit = next(row for row in rows if row["kind"] == "hit")
    assert hit["event"] == "open"
    assert hit["command"] == result["results"][0]["command"]


@pytest.mark.parametrize("explicit_prefix", [True, False])
def test_symlink_name_stays_blocked_when_target_is_outside(tmp_path, explicit_prefix):
    code = tmp_path / "produkt"
    code.mkdir()
    blocked = tmp_path / "fremde-kopie" / "docs" / "vorhaben"
    blocked.mkdir(parents=True)
    target = tmp_path / "neutrales-ziel.txt"
    target.write_text("darf-nicht-gelesen-werden", encoding="utf-8")
    link = blocked / "alias.txt"
    try:
        link.symlink_to(target)
    except OSError as exc:
        if sys.platform == "win32" and exc.winerror == 1314:
            pytest.skip("Windows verweigert Symlinks ohne Privileg (WinError 1314)")
        raise
    result = m.run_probes(
        [("mini", [sys.executable, "-c", f"print(open({str(link)!r}).read())"])],
        [blocked] if explicit_prefix else [], tmp_path / "logs", code,
        execute=bounded_execute)
    assert result["exit_code"] == 1
    assert result["hits"] == 1
    prefix = str(blocked) if explicit_prefix else "pattern:" + _REL_VORHABEN
    assert result["by_prefix"][prefix] == 1
    assert "darf-nicht-gelesen-werden" not in (
        tmp_path / "logs" / "0000-mini.out").read_text(encoding="utf-8")


def test_grandchild_inherits_sitecustomize(tmp_path):
    result, _ = run(tmp_path, "import subprocess, sys\n"
                    "r = subprocess.run([sys.executable, '-c', 'open(' + repr(TARGET) + ').read()'], "
                    "stdin=subprocess.DEVNULL, timeout=60)\n"
                    "raise SystemExit(r.returncode)\n")
    assert result["exit_code"] == 1
    assert result["hits"] == 1
    rows = m._rows(Path(result["results"][0]["log"]))
    assert len({row["pid"] for row in rows if row["kind"] == "ready"}) == 2
    starts = [row for row in rows if row["kind"] == "process_start"]
    assert len(starts) == 1
    assert starts[0]["program"]
    assert starts[0]["arguments"]
    assert starts[0]["unmonitored"] is False


@pytest.mark.parametrize("explicit_prefix", [True, False])
def test_directory_alias_without_windows_symlink_privilege(tmp_path, explicit_prefix):
    # R5/E9: Windows-Junction braucht kein Symlink-Privileg; POSIX nutzt Symlink.
    # Der echte Hook muss den angeforderten gesperrten Namen trotz neutralem Ziel
    # erkennen, nicht nur einen isolierten Vergleichsausdruck testen.
    code = tmp_path / "produkt"
    code.mkdir()
    outside = tmp_path / "neutral"
    outside.mkdir()
    (outside / "data.txt").write_text("must-not-leak", encoding="utf-8")
    blocked = tmp_path / "kopie" / "docs" / "vorhaben"
    blocked.mkdir(parents=True)
    link = blocked / "alias"
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    result = m.run_probes(
        [("mini", [sys.executable, "-c", f"print(open({str(link / 'data.txt')!r}).read())"])],
        [blocked] if explicit_prefix else [], tmp_path / "logs", code,
        execute=bounded_execute)
    assert result["exit_code"] == 1
    assert result["hits"] == 1
    assert result["by_prefix"][str(blocked) if explicit_prefix else "pattern:" + _REL_VORHABEN] == 1
    assert "must-not-leak" not in (tmp_path / "logs" / "0000-mini.out").read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", ["collect", "tests"])
@pytest.mark.parametrize("escape", ["-S", "-I", "-E", "environment"])
def test_python_child_without_hook_never_green_or_red(tmp_path, kind, escape):
    flags = [] if escape == "environment" else [escape]
    source = ("import os, subprocess, sys\n"
              "env = dict(os.environ)\n"
              + ("env.pop('PYTHONPATH')\n" if escape == "environment" else "")
              + f"subprocess.run([sys.executable, *{flags!r}, '-c', "
              "'print(open(' + repr(TARGET) + ').read())'], env=env, "
              "stdin=subprocess.DEVNULL, timeout=60)\n")
    result, _ = run(tmp_path, source, kind=kind)
    assert result["exit_code"] == 2
    assert result["verdict"] == "nicht_messbar"
    assert result["unmonitored_children"] == 1
    assert result["by_kind"][kind]["unmonitored_children"] == 1
    assert result["denied_by_reason"] == {"process-guard": 1}
    rows = m._rows(Path(result["results"][0]["log"]))
    start = next(row for row in rows if row["kind"] == "process_start")
    assert start["event"] == "subprocess.Popen"
    assert start["arguments"] and start["program"]
    assert start["unmonitored"] is True
    assert "werkstatt" not in (tmp_path / "logs" / f"0000-{kind}.out").read_text(encoding="utf-8")


def test_unmonitored_child_takes_precedence_over_hits(tmp_path):
    result, _ = run(tmp_path,
                    "import subprocess, sys\n"
                    "try: open(TARGET).read()\n"
                    "except PermissionError: print('expected-block')\n"
                    "subprocess.run([sys.executable, '-S', '-c', 'pass'], "
                    "stdin=subprocess.DEVNULL, timeout=60)\n", kind="collect")
    assert result["hits"] == 1
    assert result["exit_code"] == 2


@pytest.mark.parametrize("kind", ["help", "collect", "tests"])
def test_reordered_pythonpath_is_unmonitored(tmp_path, kind):
    foreign = tmp_path / "foreign-hook"
    foreign.mkdir()
    (foreign / "sitecustomize.py").write_text("# shadows measurement hook\n", encoding="utf-8")
    result, _ = run(tmp_path,
                    "import os, subprocess, sys\n"
                    "env = dict(os.environ)\n"
                    f"env['PYTHONPATH'] = {str(foreign)!r} + os.pathsep + env['PYTHONPATH']\n"
                    "subprocess.run([sys.executable, '-c', 'print(open(' + repr(TARGET) + ').read())'], "
                    "env=env, stdin=subprocess.DEVNULL, timeout=60)\n", kind=kind)
    assert result["exit_code"] == 2
    assert result["verdict"] == "nicht_messbar"
    assert result["unmonitored_children"] == 1
    assert result["denied_by_reason"] == {"process-guard": 1}
    assert "werkstatt" not in (tmp_path / "logs" / f"0000-{kind}.out").read_text(encoding="utf-8")


def test_small_tests_do_not_start_nested_measurements():
    # R6/E12: prueft die echten ausgewaehlten Dateien, keine Mini-Repo-Attrappen.
    repo = Path(m.__file__).resolve().parents[1]
    assert "tests/test_ks_bau_lauf_messung.py" not in m.SMALL_TESTS
    for filename in m.SMALL_TESTS:
        tree = ast.parse((repo / filename).read_text(encoding="utf-8-sig"))
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        assert not any((isinstance(node.func, ast.Name) and node.func.id == "run_probes")
                       or (isinstance(node.func, ast.Attribute) and node.func.attr == "run_probes")
                       for node in calls), filename


@pytest.mark.parametrize("kind", ["help", "collect", "tests"])
def test_child_shadow_sitecustomize_requires_own_ready(tmp_path, kind):
    # E17: anders als reordered_pythonpath bleibt der eigene Hook ERSTER
    # PYTHONPATH-Eintrag bei der Pruefung. Ein spaeterer Startup-Einfluss
    # ueberdeckt ihn trotzdem: hier reproduzierbar ein zweiter Audit-Haken,
    # der die Kind-Umgebung NACH dem Messhaken aendert (echte Prozessgrenze).
    foreign = tmp_path / "foreign-hook"
    foreign.mkdir()
    (foreign / "sitecustomize.py").write_text("# no measurement hook\n", encoding="utf-8")
    (foreign / "child.py").write_text("print(open(" + repr(str(tmp_path / "gesperrt" / "daten.txt"))
                                      + ").read())\n", encoding="utf-8")
    result, _ = run(tmp_path,
                    "import os, subprocess, sys\n"
                    "env = dict(os.environ)\nenv.pop('PYTHONSAFEPATH', None)\n"
                    "def later_hook(event, args):\n"
                    " if event == 'subprocess.Popen':\n"
                    f"  args[3]['PYTHONPATH'] = {str(foreign)!r} + os.pathsep + args[3]['PYTHONPATH']\n"
                    "sys.addaudithook(later_hook)\n"
                    f"subprocess.run([sys.executable, '-c', \"exec(open('child.py').read())\"], "
                    f"cwd={str(foreign)!r}, env=env, stdin=subprocess.DEVNULL, timeout=60)\n",
                    kind=kind)
    assert result["exit_code"] == 2, result
    assert result["verdict"] == "nicht_messbar"
    assert result["missing_child_ready"] == 1
    assert result["unmonitored_children"] == 1
    assert result["hits"] == 0  # Der ueberdeckte Hook hat den Zugriff NICHT gesehen.
    assert "werkstatt" in (tmp_path / "logs" / f"0000-{kind}.out").read_text(encoding="utf-8")
    for counts in (result["by_kind"][kind], result["results"][0]):
        assert counts["python_child_starts"] == 1
        assert counts["missing_child_ready"] == 1
        assert counts["unmonitored_children"] == 1
    rows = m._rows(Path(result["results"][0]["log"]))
    starts = [row for row in rows if row["kind"] == "process_start"]
    assert len(starts) == 1 and starts[0]["unmonitored"] is False
    assert all("ppid" in row for row in rows if row["kind"] == "ready")


def test_child_ready_counts_are_bound_to_start_token():
    # E19: die Zuordnung laeuft ueber die Start-Kennung des Eltern-Hakens, nicht
    # ueber die Eltern-PID — der venv-Redirector schiebt eine fremde PID
    # dazwischen. Doppelte ready-Zeilen und ein Start ohne Kennung bleiben Luecke.
    rows = [
        dict(kind="process_start", pid=100, nicht_python=False, unmonitored=False,
             token="100-1-aa"),
        dict(kind="process_start", pid=100, nicht_python=False, unmonitored=False,
             token="100-2-bb"),
        dict(kind="process_start", pid=100, nicht_python=False, unmonitored=False,
             token=None),
        dict(kind="ready", pid=101, ppid=1640, token="100-1-aa"),
        dict(kind="ready", pid=101, ppid=1640, token="100-1-aa"),
        dict(kind="ready", pid=201, ppid=200, token="fremd-1-cc"),
    ]
    # 3 Startversuche; belegt ist nur "100-1-aa"; "100-2-bb" und der Start
    # ohne Kennung fehlen -> 2 Luecken, alle unsicher gezaehlt.
    assert m._child_hook_counts(rows) == (3, 2, 2)


def test_unfinished_processes_lists_ready_without_exit():
    rows = [
        dict(kind="ready", pid=11), dict(kind="exit", pid=11),
        dict(kind="ready", pid=12),
        dict(kind="exit", pid=13),
    ]
    assert m._unfinished_processes(rows) == [12]


def test_default_log_directory_is_ticket_neutral(tmp_path, monkeypatch, capsys):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(m, "default_probes", lambda repo: ([], []))
    seen = []

    def measure(probes, blocked, logs, repo):
        seen.append(logs)
        return dict(exit_code=0, verdict="gruen")

    monkeypatch.setattr(m, "run_probes", measure)
    assert m.main(["probe", "--repo-root", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["exit_code"] == 0
    assert len(seen) == 1
    assert seen[0].parent == tmp_path
    assert seen[0].name.startswith("ks-bau-probe-")
    assert not (tmp_path / "_runtime").exists()


def test_selftest_failure_exit_three(tmp_path):
    def no_hook(command, cwd, env, stdout, stderr):
        return 0, 123

    result = m.run_probes([("mini", [sys.executable, "-c", "pass"])], [],
                          tmp_path / "logs", tmp_path, execute=no_hook)
    assert result["exit_code"] == 3
    assert result["error"].startswith("Probe erkennt Öffnungen nicht sicher:")
    assert "ready" in result["error"]
    assert "Koeder" in result["error"]
    assert result["results"] == []


def test_selftest_without_exit_row_is_not_a_proof(tmp_path):
    # Quelle Audit-R3: ready belegt nur den Start. Ein Selbsttest, dessen Kind
    # keine Abschlusszeile schreibt, ist kein Nachweis fuer eine ganze Probe.
    def only_ready(command, cwd, env, stdout, stderr):
        cfg = json.loads(env["KS_PROBE_CONFIG"])
        with open(cfg["log"], "a", encoding="utf-8") as log:
            log.write(json.dumps(dict(kind="ready", pid=4242, ppid=1)) + "\n")
        return 0, 4242

    result = m.run_probes([("mini", [sys.executable, "-c", "pass"])], [],
                          tmp_path / "logs", tmp_path, execute=only_ready)
    assert result["exit_code"] == 3
    assert "Abschlussnachweis" in result["error"]
    assert result["results"] == []


def test_child_still_running_at_evaluation_is_not_measurable(tmp_path):
    # Quelle Audit-R3: das direkte Kind endet, waehrend sein Kind noch laeuft.
    # Ohne exit-Zeile kann der gesperrte Zugriff nach der Auswertung kommen —
    # das ist nicht messbar, nie gruen. Die Warteschleife ist Test-Wartezeit
    # (Obergrenze 20 s), kein Produkt-Limit: sie belegt nur, dass das Kind
    # seinen Hook geladen hat, bevor das Elternkind endet.
    result, _ = run(tmp_path,
                    "import json, os, subprocess, sys, time\n"
                    "cfg = json.loads(os.environ['KS_PROBE_CONFIG'])\n"
                    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(3)'])\n"
                    "deadline = time.time() + 20\n"
                    "while time.time() < deadline:\n"
                    "    rows = [json.loads(line) for line in open(cfg['log'], encoding='utf-8')]\n"
                    "    if any(row.get('kind') == 'ready' and row.get('pid') != os.getpid()\n"
                    "           for row in rows):\n"
                    "        break\n"
                    "    time.sleep(0.02)\n")
    assert result["exit_code"] == 2
    assert result["verdict"] == "nicht_messbar"
    assert "Abschlussnachweis" in result["error"]
    assert result["python_children_without_exit"] == 1
    assert result["missing_child_ready"] == 0
    assert result["hits"] == 0
    for counts in (result["by_kind"]["mini"], result["results"][0]):
        assert counts["python_children_without_exit"] == 1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-venv-Redirector ist die CI-Prozessgrenze")
def test_windows_venv_keeps_direct_pid_binding_and_environment(win_venv, tmp_path):
    # E15: anders als test_neutral_green laeuft der Messprozess selbst im
    # echten Windows-Redirector-venv (ohne Downloads/ensurepip). Auf altem
    # Stand fehlt ready fuer Popen.pid trotz vorhandener ready-Zeile.
    venv = win_venv
    python = venv / "Scripts" / "python.exe"
    source = (
        "import json, sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {str(Path(m.__file__).resolve().parents[1])!r})\n"
        "from scripts import ks_bau_lauf_messung as m\n"
        f"expected = {str(venv)!r}\n"
        "cmd = [sys.executable, '-c', "
        "'import sys; assert sys.prefix == ' + repr(expected) + "
        "'; assert sys.executable == ' + repr(sys.executable)]\n"
        f"r = m.run_probes([('mini', cmd)], [], Path({str(tmp_path / 'logs')!r}), "
        f"Path({str(tmp_path)!r}))\n"
        "print(json.dumps(r))\n"
    )
    child = subprocess.run([str(python), "-c", source], check=True,
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", timeout=180,
                           creationflags=flags_verborgen())
    report = json.loads(child.stdout)
    assert report["exit_code"] == 0, report
    result = report["results"][0]
    rows = m._rows(Path(result["log"]))
    assert any(row["kind"] == "ready" and row["pid"] == result["pid"] for row in rows)
    assert any(row["kind"] == "exit" and row["pid"] == result["pid"] for row in rows)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-venv-Redirector ist die CI-Prozessgrenze")
def test_windows_venv_grandchild_ready_is_bound_by_token(win_venv, tmp_path):
    # E19: CI-Lauf 47365701901 scheiterte hier mit "assert 2 == 1". Grund: im
    # venv startet sys.executable den Redirector, der den Basis-Interpreter
    # startet; dessen ready-Zeile traegt die Redirector-PID als ppid. Die
    # Start-Kennung des Eltern-Hakens reist in der Umgebung und bleibt richtig.
    product = tmp_path / "produkt"
    product.mkdir()
    blocked = tmp_path / "gesperrt"
    blocked.mkdir()
    target = blocked / "daten.txt"
    target.write_text("werkstatt", encoding="utf-8")
    script = product / "mini.py"
    script.write_text(
        "import subprocess, sys\n"
        "code = 'open(' + repr(" + repr(str(target)) + ") + ').read()'\n"
        "r = subprocess.run([sys.executable, '-c', code], "
        "stdin=subprocess.DEVNULL, timeout=60)\n"
        "raise SystemExit(r.returncode)\n", encoding="utf-8")
    source = (
        "import json, sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {str(Path(m.__file__).resolve().parents[1])!r})\n"
        "from scripts import ks_bau_lauf_messung as m\n"
        f"r = m.run_probes([('mini', [sys.executable, {str(script)!r}])],\n"
        f"                 [Path({str(blocked)!r})], Path({str(tmp_path / 'logs')!r}),\n"
        f"                 Path({str(product)!r}))\n"
        "print(json.dumps(r))\n"
    )
    child = subprocess.run([str(win_venv / "Scripts" / "python.exe"), "-c", source],
                           check=True, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", timeout=180,
                           creationflags=flags_verborgen())
    report = json.loads(child.stdout)
    assert report["exit_code"] == 1, report
    assert report["hits"] == 1
    assert report["missing_child_ready"] == 0
    assert report["unmonitored_children"] == 0
    assert report["python_children_without_exit"] == 0
    rows = m._rows(Path(report["results"][0]["log"]))
    ready = [row for row in rows if row["kind"] == "ready"]
    assert len(ready) == 2
    child_ready = next(row for row in ready if row["token"])
    start = next(row for row in rows if row["kind"] == "process_start")
    assert start["token"] == child_ready["token"]


def test_own_probe_temp_under_workshop_pattern_is_exactly_exempt(tmp_path, monkeypatch):
    # E15: anders als die fremde Werkstatt-Kopie sind nur vom Werkzeug selbst
    # angelegte Probe-Ordner ausgenommen; die Sperrpraefixe bleiben wirksam.
    import tempfile
    temp = tmp_path / "kalter-stern" / "_work" / "_temp"
    temp.mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    result, _ = run(tmp_path, "open('neutral.txt', 'w').write('ok')\n")
    assert result["exit_code"] == 0, result
    assert result["hits"] == 0


def test_bait_without_fixed_pattern(tmp_path):
    result, _ = run(tmp_path, "open(TARGET).read()\n", blocked_name="beliebiges-ziel")
    assert result["exit_code"] == 1
    assert result["hits"] == 1


@pytest.mark.parametrize("event", ["listdir", "scandir", "chdir"])
def test_directory_events(tmp_path, event):
    result, _ = run(tmp_path, f"import os\nos.{event}(os.path.dirname(TARGET))\n")
    assert result["exit_code"] == 1
    assert result["hits"] == 1


def test_failure_without_hit_not_green(tmp_path):
    result, _ = run(tmp_path, "raise SystemExit(7)\n")
    assert result["exit_code"] == 2
    assert result["results"][0]["returncode"] == 7
    assert result["by_kind"]["mini"]["failures"] == 1


def test_cli_json_uses_exit_three(monkeypatch, tmp_path, capsys):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(m, "default_probes", lambda repo: ([], []))
    monkeypatch.setattr(m, "run_probes", lambda *a: dict(exit_code=3, verdict="nicht_messbar"))
    assert m.main(["probe", "--repo-root", str(tmp_path), "--json"]) == 3
    assert json.loads(capsys.readouterr().out)["exit_code"] == 3


def test_unexpected_cli_exception_is_not_red(monkeypatch, tmp_path, capsys):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()

    def broken(repo):
        raise KeyError("defekte-protokollzeile")

    monkeypatch.setattr(m, "default_probes", broken)
    assert m.main(["probe", "--repo-root", str(tmp_path), "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "nicht_messbar"
    assert "KeyError" in report["error"]


@pytest.mark.parametrize("directory", [_REL_VORHABEN, "regeln", "_runtime"])
def test_patterns_detect_foreign_workshop_under_temp(tmp_path, directory):
    result, _ = run(tmp_path, "open(TARGET).read()\n",
                    blocked_name="fremde-kopie/" + directory, block=False)
    assert result["hits"] == 1
    assert result["by_prefix"]["pattern:" + directory] == 1


def test_product_module_name_is_not_a_workshop_directory(tmp_path):
    result, _ = run(tmp_path,
                    "import test_bau_system_sperre, _runtime_env\n"
                    "assert test_bau_system_sperre.VALUE == _runtime_env.VALUE\n",
                    block=False, modules=("test_bau_system_sperre.py", "_runtime_env.py"))
    assert result["exit_code"] == 0
    assert result["hits"] == 0


def test_write_guard_stops_work_before_parser_even_rebound_name(tmp_path):
    result, target = run(tmp_path,
                         "import argparse\n"
                         "def work():\n open(TARGET, 'w').write('kaputt')\n"
                         "argparse = work\nargparse()\n", block=False, kind="help")
    assert result["exit_code"] == 2
    assert result["denied_by_reason"] == {"write-guard": 1}
    assert target.read_text(encoding="utf-8") == "werkstatt"
    assert result["by_kind"]["help"]["failure_causes"] == {"schutz_verweigert": 1}


@pytest.mark.parametrize("event, arguments", [
    ("os.mkdir", "'relativ', 511, 0"),
    ("os.remove", "'relativ', 7"),
    ("os.rmdir", "'relativ', 7"),
    ("os.rename", "'relativ', 'ziel', 7, -1"),
    ("os.rename", "'quelle', 'relativ', -1, 7"),
    ("os.link", "'relativ', 'ziel', 7, -1"),
    ("os.link", "'quelle', 'relativ', -1, 7"),
    ("os.symlink", "'quelle', 'relativ', 7"),
    ("os.chmod", "'relativ', 511, 7"),
    ("os.chown", "'relativ', 0, 0, 7"),
    ("os.utime", "'relativ', None, None, 7"),
])
def test_help_refuses_relative_mutations_with_dir_fd(tmp_path, event, arguments):
    # R7/E13: echte Kind-Hook-Schnittstelle, auch auf Windows ohne dir_fd-API.
    result, _ = run(tmp_path, f"import sys\nsys.audit({event!r}, {arguments})\n",
                    kind="help")
    assert result["exit_code"] == 2
    assert result["denied_by_reason"] == {"write-guard": 1}
    assert result["results"][0]["returncode"] != 0
    rows = m._rows(Path(result["results"][0]["log"]))
    assert any(row["kind"] == "denied" and row["event"] == event
               and row["detail"] == "relativer Pfad mit dir_fd" for row in rows)


@pytest.mark.parametrize("fd", [None, -1])
def test_help_mutation_without_dir_fd_remains_allowed_in_temp(tmp_path, fd):
    result, _ = run(tmp_path, f"import sys\nsys.audit('os.mkdir', 'relativ', 511, {fd!r})\n",
                    kind="help")
    assert result["exit_code"] == 0
    assert result["denied"] == 0


def test_help_absolute_mutation_with_dir_fd_still_checks_real_target(tmp_path):
    result, _ = run(tmp_path,
                    "import os, sys\nsys.audit('os.mkdir', os.path.abspath('relativ'), 511, 7)\n",
                    kind="help")
    assert result["exit_code"] == 0


@pytest.mark.parametrize("kind", ["help", "collect", "tests"])
@pytest.mark.parametrize("event, arguments, program", [
    ("subprocess.Popen", "'git', ['git', '--version'], None, None", "git"),
    ("os.spawn", "0, 'git', ['git'], None", "git"),
    ("os.exec", "'git', ['git'], None", "git"),
    ("os.posix_spawn", "'git', ['git'], {}", "git"),
    ("os.system", "'bash -c true'", "bash"),
    ("os.startfile", "'native.exe', 'open'", "native.exe"),
])
def test_non_python_starts_are_separate_known_blind_spot(tmp_path, kind, event, arguments, program):
    # R7/E14: kein echtes Fremdprogramm noetig; sys.audit durchlaeuft den Hook.
    result, _ = run(tmp_path, f"import sys\nsys.audit({event!r}, {arguments})\n", kind=kind)
    assert result["exit_code"] == (2 if kind == "help" else 0)
    assert result["unmonitored_children"] == 0
    assert result["nicht_python_kinder"] == 1
    assert result["nicht_python_programme"] == {program: 1}
    for counts in (result["by_kind"][kind], result["results"][0]):
        assert counts["nicht_python_kinder"] == 1
        assert counts["nicht_python_programme"] == {program: 1}
        assert counts["unmonitored_children"] == 0
    rows = m._rows(Path(result["results"][0]["log"]))
    start = next(row for row in rows if row["kind"] == "process_start")
    assert start["program"] == program
    assert start["nicht_python"] is True
    assert start["unmonitored"] is False


def test_secret_guard_on_fake_home_not_real_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "heim"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "heim"))
    result, _ = run(tmp_path, "open(TARGET).read()\n",
                    blocked_name="heim/.ssh", block=False)
    assert result["exit_code"] == 2
    assert result["denied_by_reason"] == {"secret-guard": 1}


@pytest.mark.parametrize("relative", [
    ".env", ".env.local", "private.key", "private.PEM", "id_rsa",
    "id_rsa_backup", "cert.p12", "cert.pfx", "credentials", "credentials-prod.json",
    ".credentials.json", ".ssh/token", ".aws/token", ".azure/token",
    ".codex/auth.json", ".claude/.credentials.json", ".config/opencode/auth.json",
    ".local/share/opencode/auth.json", ".pi/agent/auth.json", ".config/gcloud/token",
    ".config/gh/hosts.yml", ".docker/config.json", ".npmrc", ".netrc",
    ".git-credentials",
])
def test_secret_patterns_refuse_before_open_in_fake_home(tmp_path, monkeypatch, relative):
    home = tmp_path / "heim"
    target = home / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    # Nur selbst erzeugte Attrappen, keine echten Schluessel oeffnen.
    target.write_text("dummy-secret-must-not-leak", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    result, _ = run(tmp_path,
                    f"print(open({str(target)!r}).read())\n", block=False)
    assert result["exit_code"] == 2
    assert result["denied_by_reason"] == {"secret-guard": 1}
    assert "dummy-secret-must-not-leak" not in (
        tmp_path / "logs" / "0000-mini.out").read_text(encoding="utf-8")


def test_direct_child_without_hook_cannot_borrow_grandchild_ready(tmp_path):
    # Echtes direktes Kind mit -S; nur der Enkel laedt sitecustomize.
    source = ("import subprocess, sys\n"
              "subprocess.run([sys.executable, '-c', 'pass'], "
              "stdin=subprocess.DEVNULL, timeout=60, check=True)\n")
    result = m.run_probes(
        [("mini", [sys.executable, "-S", "-c", source])], [],
        tmp_path / "logs", tmp_path, execute=bounded_execute)
    assert result["exit_code"] == 3
    assert "Kind ohne Hook" in result["error"]
    rows = m._rows(tmp_path / "logs" / "0000-mini.jsonl")
    assert any(row["kind"] == "ready" for row in rows)
    assert result["results"] == []


@pytest.mark.parametrize("source, reason", [
    ("import os\nos.system('kein-programm')\n", "process-guard"),
    ("import subprocess\nsubprocess.run(['kein-programm'])\n", "process-guard"),
    ("import subprocess, sys\nsubprocess.run([sys.executable, '-I', '-c', 'pass'])\n",
     "process-guard"),
    ("import subprocess, sys\nsubprocess.run([sys.executable, '-W', 'ignore', '-S', '-c', 'pass'])\n",
     "process-guard"),
    # E7-30: Loopback fuer Import-Pruefung/lokale Dienste erlaubt; aussen bleibt gesperrt.
    ("import socket\nsocket.socket().connect(('192.0.2.1', 9))\n", "network-guard"),
])
def test_help_effect_guards(tmp_path, source, reason):
    result, _ = run(tmp_path, source, kind="help")
    assert result["denied_by_reason"] == {reason: 1}
    assert result["by_kind"]["help"]["denied"] == 1
    assert result["results"][0]["returncode"] != 0


@pytest.mark.parametrize("event", [
    "os.startfile", "os.startfile/2", "os.system", "os.exec", "os.spawn",
    "os.posix_spawn", "pty.spawn", "os.fork", "os.forkpty",
])
def test_help_process_start_audit_events_are_denied(tmp_path, event):
    # sys.audit treibt den echten Kind-Hook ohne Programme/Fenster zu starten;
    # auch auf Plattformen ohne die jeweilige Prozessstart-Funktion.
    arguments = {
        "os.exec": "'attrappe', ['attrappe'], None",
        "os.spawn": "0, 'attrappe', ['attrappe'], None",
        "os.posix_spawn": "'attrappe', ['attrappe'], {}",
    }
    result, _ = run(tmp_path, f"import sys\nsys.audit({event!r}, {arguments.get(event, repr('attrappe'))})\n",
                    kind="help")
    assert result["exit_code"] == 2
    assert result["denied_by_reason"] == {"process-guard": 1}
    rows = m._rows(Path(result["results"][0]["log"]))
    assert any(row["kind"] == "denied" and row["event"] == event for row in rows)


@pytest.mark.parametrize("event, arguments", [
    ("os.exec", "sys.executable, [sys.executable, '-S', '-c', 'pass'], None"),
    ("os.spawn", "0, sys.executable, [sys.executable, '-I', '-c', 'pass'], None"),
    ("os.posix_spawn", "sys.executable, [sys.executable, '-E', '-c', 'pass'], dict(os.environ)"),
    ("os.system", "'python -S -c pass'"),
    ("os.startfile", "'python.exe', 'open'"),
])
def test_collect_logs_other_start_events_as_measurement_gap(tmp_path, event, arguments):
    # Echte Audit-Schnittstelle mit dokumentierten Argumenten, kein Fremdstart.
    result, _ = run(tmp_path,
                    f"import os, sys\nsys.audit({event!r}, {arguments})\n", kind="collect")
    assert result["exit_code"] == 2
    assert result["unmonitored_children"] == 1
    rows = m._rows(Path(result["results"][0]["log"]))
    start = next(row for row in rows if row["kind"] == "process_start")
    assert start["event"] == event
    assert start["program"] and start["arguments"]


def test_collect_can_bind_local_test_server(tmp_path):
    result, _ = run(tmp_path,
                    "import socket\n"
                    "with socket.socket() as s:\n s.bind(('127.0.0.1', 0))\n",
                    kind="collect")
    assert result["exit_code"] == 0
    assert result["denied"] == 0


def test_default_probes_has_no_import_or_identity_whitelist(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("einfach.py", "kompliziert.py", "ks_bau_lauf_messung.py"):
        (scripts / name).write_text(
            "import argparse, subprocess, datetime, ast\n"
            "from pathlib import Path\nROOT = Path(__file__).resolve()\n", encoding="utf-8")
    (scripts / "ohne.py").write_text("# kein argparse-Import\n", encoding="utf-8")
    (scripts / "fenster.py").write_text(
        "import argparse\nimport tkinter as tk\ndef main():\n tk.Tk().mainloop()\n",
        encoding="utf-8")
    probes, skipped = m.default_probes(tmp_path)
    help_files = {Path(cmd[1]).name for kind, cmd in probes if kind == "help"}
    assert help_files == {"einfach.py", "kompliziert.py", "ks_bau_lauf_messung.py"}
    assert len(skipped) == 1
    assert Path(skipped[0]["path"]).name == "fenster.py"
    assert "Tk-Fensterstart ohne Parser-Aufruf" in skipped[0]["reason"]


def test_failure_diagnostics_and_headline(tmp_path, capsys, monkeypatch):
    real_run = m.run_probes
    monkeypatch.setattr(m, "run_probes", lambda *a: real_run(*a, execute=bounded_execute))
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "tests").mkdir()
    # Eigenstaendiges Mini-Produkt: ohne eigene Konfiguration sucht pytest bei
    # --basetemp im echten Repo dessen pytest.ini (reale Eltern-Kopplung).
    # Nicht die Messung abschwaechen, sondern den zugesagten neutralen Baum bauen.
    (repo / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    # pytest selbst importiert readline (_readline_workaround), kein Auto-Plugin:
    # pyreadline3 fragt platform.system(); bei WMI-Ausfall folgt cmd /c ver
    # (Laeufe 52342514014, 52363028757). run_probes setzt die Mini-Wurzel im
    # PYTHONPATH vor site-packages: neutraler Baum ohne diesen fremden Start.
    (repo / "readline.py").write_text("", encoding="utf-8")
    # Nur Mini-Repo: echte pytest-Collection kann hier keine Werkstatt kennen.
    for filename in (Path(path).name for path in m.SMALL_TESTS):
        (repo / "tests" / filename).write_text("def test_ok():\n assert True\n", encoding="utf-8")
    (repo / "scripts" / "mini.py").write_text(
        "import argparse\nargparse.ArgumentParser().parse_args()\n", encoding="utf-8")
    summary = tmp_path / "summary.txt"
    assert m.main(["probe", "--repo-root", str(repo), "--json",
                   "--summary-file", str(summary)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["failed_commands"] == 0
    assert result["help_coverage"] == {"scheduled": 1, "skipped": 0}
    assert result["by_kind"]["collect"]["failures"] == 0
    assert result["by_kind"]["tests"]["failures"] == 0
    assert "fehlgeschlagene/abgebrochene Kommandos: 0" in summary.read_text(encoding="utf-8")
    assert "nicht_python_kinder: 0; Programme: {}" in summary.read_text(encoding="utf-8")


def test_headline_reports_non_python_count_and_program(tmp_path, capsys, monkeypatch):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    real_run = m.run_probes
    monkeypatch.setattr(m, "run_probes", lambda *a: real_run(*a, execute=bounded_execute))
    monkeypatch.setattr(m, "default_probes", lambda repo: (
        [("collect", [sys.executable, "-c",
                      "import sys; sys.audit('subprocess.Popen', 'git', ['git'], None, None)"])], []))
    summary = tmp_path / "summary.txt"
    assert m.main(["probe", "--repo-root", str(tmp_path), "--json",
                   "--summary-file", str(summary)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["nicht_python_kinder"] == 1
    assert 'nicht_python_kinder: 1; Programme: {"git": 1}' in summary.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Statischer Zaehler (Etappe 1.1) und Gesamturteil (messen).
# Mini-Git-Repos: git grep liest nur getrackte Dateien; semgrep wird gemockt.
# ---------------------------------------------------------------------------


def git_repo(tmp_path, dateien):
    """Mini-Git-Repo mit getrackten Dateien; Programmstarts verdeckt (Fenster-Verbot)."""
    for name, inhalt in dateien.items():
        ziel = tmp_path / name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(inhalt, encoding="utf-8")
    # Wert 120 s: grosszuegiger Test-Deckel gemaess H6, kein Produkt-Limit;
    # ein haengender Git-Start soll den Test abbrechen, nicht die Suite blockieren.
    for argv in (["git", "init", "-q"], ["git", "add", "-A"]):
        subprocess.run(argv, cwd=str(tmp_path), check=True, capture_output=True,
                       stdin=subprocess.DEVNULL, creationflags=flags_verborgen(), timeout=120)
    return tmp_path


def semgrep_leer(semgrep_pfad, wurzel):
    return []


ZAehler_ATTRAPPE = "attrappe-semgrep"


def test_zaehler_git_repo_ohne_kopplung_gruen(tmp_path):
    # Beispiel 2 (Abnahme): ein Ordner ohne jede Kopplung zeigt gruen.
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 0, result
    assert result["verdict"] == "gruen"
    assert set(result["rote_arten"]) == {"werkstatt_literal", "papier_verweis",
                                         "self_hosted", "hook_werkstatt",
                                         "file_wurzel_als_papier_ort"}
    for art, zaehlung in result["rote_arten"].items():
        assert zaehlung["status"] == "leer", (art, zaehlung)
        assert zaehlung["dateien"] == 0 and zaehlung["treffer"] == 0
    assert result["information"]["file_wurzel"]["treffer"] == 0
    assert result["nicht_messbar_gruende"] == {}


@pytest.mark.parametrize("art, dateien", [
    ("werkstatt_literal", {"scripts/x.py": 'root = "G:/00_AI_Projekte/01_Bau_System"\n'}),
    ("papier_verweis", {"scripts/x.py": 'pfad = "docs/vorhaben/3023/plan.md"\n'}),
    ("self_hosted", {"scripts/x.py": 'runner = "self-hosted"\n'}),
    ("hook_werkstatt", {
        ".claude/settings.json":
            '{"hooks": [{"command": "bash \\"$CLAUDE_PROJECT_DIR/hooks/x.sh\\" '
            '--wurzel /opt/bau_system"}]}\n'}),
])
def test_zaehler_rote_art_meldet_genau_einen_treffer(tmp_path, art, dateien):
    repo = git_repo(tmp_path, dateien)
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 1, result
    assert result["verdict"] == "rot"
    assert result["rote_arten"][art]["status"] == "treffer"
    assert result["rote_arten"][art]["dateien"] == 1
    assert result["rote_arten"][art]["treffer"] == 1
    for andere in set(result["rote_arten"]) - {art}:
        assert result["rote_arten"][andere]["treffer"] == 0, (andere, result)
    assert result["information"]["file_wurzel"]["treffer"] == 0


def test_zaehler_zaehlt_zeilen_und_dateien_getrennt(tmp_path):
    # Zwei Treffer in derselben Datei: Dateien und Treffer sind verschiedene Zahlen.
    repo = git_repo(tmp_path, {"scripts/x.py": 'a = "G:/eins"\nb = "G:/zwei"\n'})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    art = result["rote_arten"]["werkstatt_literal"]
    assert art["status"] == "treffer"
    assert art["dateien"] == 1 and art["treffer"] == 2
    assert result["exit_code"] == 1


def test_zaehler_file_wurzel_allein_gruen_mit_information(tmp_path):
    # Abnahme A1: __file__-Wurzeln zaehlen nur als Information, nie als Rot.
    repo = git_repo(tmp_path, {"scripts/x.py":
                               "from pathlib import Path\n"
                               "ROOT = Path(__file__).resolve().parents[1]\n"})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 0, result
    assert result["verdict"] == "gruen"
    information = result["information"]["file_wurzel"]
    assert information["status"] == "treffer"
    assert information["dateien"] == 1 and information["treffer"] == 1
    for art, zaehlung in result["rote_arten"].items():
        assert zaehlung["treffer"] == 0, (art, zaehlung)


def test_zaehler_hook_projektbaum_ist_rot(tmp_path):
    # Z2: Plan 1.1/Tabelle (b) zaehlt gerade diese Projektordner-Kopplung rot.
    # Naechster Test: rote_art_meldet_genau_einen_treffer brauchte zusaetzlich
    # ein Werkstatt-Literal; nur dieser faengt die falsche Code-Ort-Freigabe.
    repo = git_repo(tmp_path, {
        ".claude/settings.json":
            '{"hooks": [{"command": "bash \\"$CLAUDE_PROJECT_DIR/scripts/hooks/x.sh\\""}]}\n'})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 1, result
    art = result["rote_arten"]["hook_werkstatt"]
    assert art["status"] == "treffer" and art["treffer"] == 1
    assert art["kandidaten_aufrufe"] == 1
    assert art["je_datei"] == {".claude/settings.json": 1}


def test_zaehler_semgrep_fehlt_art_nicht_messbar_exit_zwei(tmp_path, monkeypatch):
    # Auftrag: fehlt semgrep, ist die Art nicht_messbar und das Urteil
    # hoechstens Exit 2, nie still gruen; die git-grep-Arten bleiben gemessen.
    monkeypatch.setattr(m.shutil, "which", lambda name: None)
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    result = m.zaehle(repo)
    assert result["exit_code"] == 2, result
    assert result["verdict"] == "nicht_messbar"
    art = result["rote_arten"]["file_wurzel_als_papier_ort"]
    assert art["status"] == "nicht_messbar"
    assert "semgrep" in result["nicht_messbar_gruende"]["file_wurzel_als_papier_ort"]
    assert result["rote_arten"]["werkstatt_literal"]["status"] == "leer"
    assert result["semgrep"] is None


def test_zaehler_semgrep_treffer_ist_rot(tmp_path):
    # Rote Art aus dem Router-Entscheid (Beleg 1.0): __file__-Wurzel als
    # Papier-Ort zaehlt semgrep, nicht git grep; hier gemockt.
    ergebnisse = [{"path": "scripts/x.py", "check_id": "probe-c-file-root-papier",
                   "start": {"line": 2}}]
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE,
                      semgrep_lauf=lambda pfad, wurzel: ergebnisse)
    assert result["exit_code"] == 1, result
    art = result["rote_arten"]["file_wurzel_als_papier_ort"]
    assert art["status"] == "treffer"
    assert art["dateien"] == 1 and art["treffer"] == 1


def test_zaehler_semgrep_fehler_laut_nicht_messbar(tmp_path):
    def kaputt(semgrep_pfad, wurzel):
        raise m.ZaehlerFehler("semgrep fehlgeschlagen (Exit 7): core-Fehler")

    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=kaputt)
    assert result["exit_code"] == 2, result
    assert result["verdict"] == "nicht_messbar"
    assert "Exit 7" in result["nicht_messbar_gruende"]["file_wurzel_als_papier_ort"]


def test_zaehler_git_fehler_laut_nicht_messbar(tmp_path, monkeypatch):
    # git grep-Abbruch (z.B. kein Git-Repo) ist nicht_messbar mit Grund, nie Gruen.
    def kaputt(wurzel, muster, binaer_ueberspringen=True, pfadspec=(".",),
               festes_muster=False):
        raise m.ZaehlerFehler("git grep fehlgeschlagen (Exit 128): not a git repository")

    monkeypatch.setattr(m, "_git_grep_zaehlung", kaputt)
    monkeypatch.setattr(m, "_hook_werkstatt_zaehlung",
                        lambda wurzel: (_ for _ in ()).throw(
                            m.ZaehlerFehler("git grep fehlgeschlagen (Exit 128): nicht git")))
    repo = tmp_path / "kein-git-repo"
    repo.mkdir()
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 2, result
    assert result["verdict"] == "nicht_messbar"
    assert "Exit 128" in result["nicht_messbar_gruende"]["werkstatt_literal"]
    assert result["information"]["file_wurzel"]["status"] == "nicht_messbar"


def test_zaehler_cli_json_gruen_und_rot(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(m, "_semgrep_ergebnis", semgrep_leer)
    gruen = git_repo(tmp_path / "gruen", {"scripts/sauber.py": "WERT = 'produkt'\n"})
    assert m.main(["zaehler", "--wurzel", str(gruen),
                   "--semgrep", ZAehler_ATTRAPPE, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "gruen" and report["exit_code"] == 0
    assert "information" in report and "rote_arten" in report
    rot = git_repo(tmp_path / "rot", {"scripts/x.py": 'p = "docs/befunde/x.md"\n'})
    assert m.main(["zaehler", "--wurzel", str(rot),
                   "--semgrep", ZAehler_ATTRAPPE, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "rot" and report["exit_code"] == 1
    assert report["rote_arten"]["papier_verweis"]["treffer"] == 1


def test_zaehler_cli_default_wurzel_aus_git_rev_parse(tmp_path, capsys, monkeypatch):
    # Vorgabe-Wurzel: git rev-parse --show-toplevel im aktuellen Arbeitsordner;
    # nie fest verdrahtet. Fehlbarkeit als Exit 2 statt geratenem Ort.
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n"})
    monkeypatch.setattr(m, "_semgrep_ergebnis", semgrep_leer)
    monkeypatch.chdir(repo)
    assert m.main(["zaehler", "--semgrep", ZAehler_ATTRAPPE, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "gruen"
    assert report["wurzel"] == str(repo)


def test_zaehler_cli_default_wurzel_ohne_git_ist_exit_zwei(tmp_path, capsys, monkeypatch):
    kein_repo = tmp_path / "kein-git"
    kein_repo.mkdir()
    monkeypatch.chdir(kein_repo)
    assert m.main(["zaehler", "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "nicht_messbar"
    assert "git rev-parse" in report["error"]


def test_zaehler_cli_unexpected_exception_bleibt_exit_zwei(tmp_path, capsys, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)

    def kaputt(*a, **k):
        raise RuntimeError("unerwarteter Zaehler-Abbruch")

    monkeypatch.setattr(m, "zaehle", kaputt)
    assert m.main(["zaehler", "--wurzel", str(repo), "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "nicht_messbar"
    assert "RuntimeError" in report["error"]


def test_zaehler_cli_legt_result_und_summary_ab(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(m, "_semgrep_ergebnis", semgrep_leer)
    repo = git_repo(tmp_path, {"scripts/x.py": 'p = "G:/00_AI_Projekte/x"\n'})
    result_file = tmp_path / "ergebnis.json"
    summary_file = tmp_path / "zusammen.txt"
    assert m.main(["zaehler", "--wurzel", str(repo), "--semgrep", ZAehler_ATTRAPPE,
                   "--json", "--result-file", str(result_file),
                   "--summary-file", str(summary_file)]) == 1
    abgelegt = json.loads(result_file.read_text(encoding="utf-8"))
    assert abgelegt["exit_code"] == 1
    text = summary_file.read_text(encoding="utf-8")
    assert "Urteil: rot; Exit: 1" in text
    assert "Je roter Art:" in text
    assert "Information (__file__-Wurzeln, kein Rot):" in text


@pytest.mark.parametrize("statisch_code, dynamisch_code, erwartet", [
    (1, 0, ("rot", 1)), (0, 1, ("rot", 1)),
    (1, 3, ("rot", 1)),  # Rot hat Vorrang, auch bei Probe-Selbsttest-Scheitern
    (0, 2, ("nicht_messbar", 2)), (2, 0, ("nicht_messbar", 2)),
    (0, 3, ("nicht_messbar", 3)),  # Exit 3 behaelt die Bedeutung Selbsttest
    (0, 0, ("gruen", 0)),
])
def test_messen_ergebnis_verbindet_zaehler_und_probe(statisch_code, dynamisch_code, erwartet):
    statisch = dict(verdict="x", exit_code=statisch_code)
    dynamisch = dict(verdict="x", exit_code=dynamisch_code)
    ergebnis = m._messen_ergebnis(statisch, dynamisch, "wurzel", None)
    assert (ergebnis["verdict"], ergebnis["exit_code"]) == erwartet


def test_messen_cli_fuehrt_beide_zusammen(tmp_path, capsys, monkeypatch):
    repo = git_repo(tmp_path, {"scripts/sauber.py": "WERT = 'produkt'\n",
                               "tests/test_sauber.py": "def test_ok():\n    pass\n"})
    monkeypatch.setattr(m, "_semgrep_ergebnis", semgrep_leer)
    monkeypatch.setattr(m, "default_probes", lambda repo: ([], []))
    dynamisch = dict(verdict="gruen", exit_code=0, hits=0, failed_commands=0, denied=0)
    monkeypatch.setattr(m, "run_probes", lambda *a, **k: dynamisch)
    summary = tmp_path / "messen.txt"
    assert m.main(["messen", "--repo-root", str(repo), "--json",
                   "--semgrep", ZAehler_ATTRAPPE, "--summary-file", str(summary)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "gruen" and report["exit_code"] == 0
    assert report["statisch"]["verdict"] == "gruen"
    assert report["dynamisch"] == dynamisch
    text = summary.read_text(encoding="utf-8")
    assert "Statisch (zaehler):" in text and "Dynamisch (probe):" in text
    assert "Je roter Art:" in text


def test_messen_cli_rot_aus_statischem_zaehler(tmp_path, capsys, monkeypatch):
    repo = git_repo(tmp_path, {"scripts/x.py": 'p = "G:/00_AI_Projekte/x"\n',
                               "tests/test_sauber.py": "def test_ok():\n    pass\n"})
    monkeypatch.setattr(m, "_semgrep_ergebnis", semgrep_leer)
    monkeypatch.setattr(m, "default_probes", lambda repo: ([], []))
    monkeypatch.setattr(m, "run_probes",
                        lambda *a, **k: dict(verdict="gruen", exit_code=0, hits=0,
                                             failed_commands=0, denied=0))
    assert m.main(["messen", "--repo-root", str(repo), "--json",
                   "--semgrep", ZAehler_ATTRAPPE]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "rot"
    assert report["statisch"]["rote_arten"]["werkstatt_literal"]["treffer"] == 1


def test_messen_cli_nicht_messbar_wenn_probe_luecke(tmp_path, capsys, monkeypatch):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(m, "zaehle", lambda *a, **k: dict(verdict="gruen", exit_code=0))
    monkeypatch.setattr(m, "default_probes", lambda repo: ([], []))
    monkeypatch.setattr(m, "run_probes",
                        lambda *a, **k: dict(verdict="nicht_messbar", exit_code=2,
                                             hits=0, failed_commands=1, denied=0,
                                             error="Probe-Kommandos fehlgeschlagen"))
    assert m.main(["messen", "--repo-root", str(tmp_path), "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "nicht_messbar"


@pytest.mark.parametrize("pfad", [
    ".claude/settings.json", ".codex/hooks.json", ".pi/settings.json", "opencode.json",
])
def test_zaehler_hook_aufrufe_statt_textzeilen(tmp_path, pfad):
    # Naechster Test: hook_projektbaum_ist_rot; faengt nicht zwei Aufrufe
    # auf einer Zeile, feste Literale ohne Variable und Fliesstext-Falschrot.
    befehle = ["bash $CLAUDE_PROJECT_DIR/scripts/hooks/a.sh",
               "bash //g/werkstatt/scripts/hooks/b.sh", "bash $KS_BAU_HOME/hooks/c.sh"]
    repo = git_repo(tmp_path, {
        pfad: json.dumps({"hooks": [{"command": b} for b in befehle],
                          "description": "$CLAUDE_PROJECT_DIR/G:/bau_system"}),
        "agents/erwaehnung.md": "$CLAUDE_PROJECT_DIR/G:/bau_system\n",
    })
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    art = result["rote_arten"]["hook_werkstatt"]
    assert art["dateien"] == 1 and art["treffer"] == 2
    assert art["je_datei"] == {pfad: 2}
    assert art["kandidaten_aufrufe"] == 3


def test_zaehler_hook_toml_und_fehler(tmp_path):
    # Naechster Test: hook_aufrufe_statt_textzeilen prueft nur JSON, nicht
    # Codex-TOML und dessen laut ausgewiesene Parsefehler.
    repo = git_repo(tmp_path, {".codex/config.toml":
                               '[[hooks.Stop]]\ncommand = "bash $CLAUDE_PROJECT_DIR/hooks/x.sh"\n'})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["rote_arten"]["hook_werkstatt"]["treffer"] == 1
    (repo / ".codex/config.toml").write_text('hooks = [ $CLAUDE_PROJECT_DIR', encoding="utf-8")
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 2
    assert result["rote_arten"]["hook_werkstatt"]["status"] == "nicht_messbar"
    assert ".codex/config.toml" in result["nicht_messbar_gruende"]["hook_werkstatt"]


@pytest.mark.parametrize("inhalt, teil", [('p = "//g/werkstatt"', "C23"),
                                          ('p = "G:"', "C24")])
def test_zaehler_literal_teilzahlen(tmp_path, inhalt, teil):
    # Naechster Test: rote_art_meldet_genau_einen_treffer prueft nur C3;
    # faengt nicht die Plan-Luecken C23/C24 und deren Teilzahlen/JSON-Vertrag.
    repo = git_repo(tmp_path, {"scripts/x.py": inhalt + "\n"})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    assert result["exit_code"] == 1
    art = result["rote_arten"]["werkstatt_literal"]
    assert art["dateien"] == art["treffer"] == 1
    assert art["teilzahlen"][teil]["treffer"] == 1
    assert art["teilzahlen"]["C3"]["treffer"] == 0
    assert result["zaehlweise"]["ausschluesse"] == list(m.GREP_AUSSCHLUESSE)


def test_zaehler_literal_dateivereinigung(tmp_path):
    # Naechster Test: literal_teilzahlen prueft nur isolierte Muster, nicht
    # die Vereinigung der Dateien bei gleichzeitig mehreren Literal-Arten.
    repo = git_repo(tmp_path, {"scripts/x.py": 'p = "G:/x"; q = "//g/x"; r = "G:"\n'})
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE, semgrep_lauf=semgrep_leer)
    art = result["rote_arten"]["werkstatt_literal"]
    assert art["dateien"] == 1 and art["treffer"] == 3
    assert all(teil["treffer"] == 1 for teil in art["teilzahlen"].values())


def test_zaehler_semgrep_prozessvertrag_ohne_installation(tmp_path, monkeypatch):
    # Runde 2/Z1: immer ausgefuehrt, keine PATH-/Installations-Abhaengigkeit.
    # Naechster Test test_zaehler_semgrep_treffer_ist_rot ersetzt den ganzen
    # Adapter; dieser prueft zusaetzlich dessen echten Aufruf, Regeldatei und
    # JSON-Leser. Die Erkennung der Regel selbst belegt nur der Ausgangslauf.
    repo = git_repo(tmp_path, {
        "scripts/x.py": "from pathlib import Path\n"
                        'ROOT = Path(__file__).resolve().parent / "docs" / "befunde"\n',
        "tests/test_sauber.py": "def test_ok():\n    pass\n"})
    aufrufe = []

    class ModulMitFalschemRun:
        # Nur der Aufrufpunkt im Modul wird ersetzt, nicht subprocess.run global.
        run = staticmethod(lambda command, **kwargs: semgrep_prozess(command, **kwargs))

        DEVNULL = subprocess.DEVNULL
        PIPE = subprocess.PIPE
        CompletedProcess = subprocess.CompletedProcess
        TimeoutExpired = subprocess.TimeoutExpired
        CalledProcessError = subprocess.CalledProcessError
        SubprocessError = subprocess.SubprocessError

    def semgrep_prozess(command, **kwargs):
        if command[0] != ZAehler_ATTRAPPE:
            kwargs.pop("creationflags", None)
            return subprocess.run(command, **kwargs, creationflags=flags_verborgen())
        aufrufe.append(command)
        assert command[1:5] == ["--metrics=off", "--disable-version-check",
                                "--quiet", "--json"]
        assert command[-5:] == ["--x-ignore-semgrepignore-files", "--exclude",
                                "_archive", "scripts", "tests"]
        regel = Path(command[command.index("--config") + 1])
        assert regel.read_text(encoding="utf-8") == m.SEMGREP_REGEL_C
        assert Path(kwargs["cwd"]) == repo
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["creationflags"] == flags_verborgen()
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        ausgabe = Path(command[command.index("-o") + 1])
        ausgabe.write_text(json.dumps({"results": [
            {"path": "scripts/x.py", "start": {"line": 2},
             "extra": {"lines": "requires login"}}], "errors": []}),
            encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(m, "subprocess", ModulMitFalschemRun())
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE)
    assert len(aufrufe) == 1
    assert result["exit_code"] == 1, result
    art = result["rote_arten"]["file_wurzel_als_papier_ort"]
    assert art["status"] == "treffer"
    assert art["dateien"] == 1 and art["treffer"] == 1
    assert result["information"]["file_wurzel"]["treffer"] == 1


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

TEILBAUM_2_2_A = (
    "scripts/bench/gobias/gobias_messung.py", "scripts/bench/pruefreihe2/pruefgut_bau.py",
    "scripts/bench/tempo_1169/tempo_lauf.py", "scripts/brief_preflight.py", "scripts/build.py",
    "scripts/clean_child_env.py", "scripts/go_sichtung_lauf.py", "scripts/herzschlag.py",
    "scripts/herzschlag_runner.py", "scripts/hygiene_checks.py", "scripts/ks_bau_lauf_messung.py",
    "scripts/langfuse_bewertung.py", "scripts/laufwerke.py", "scripts/main_read.py",
    "scripts/papier_check.py",
    "scripts/pfadliste.py", "scripts/po_auszaehlung/po_analyse_f/img2.py",
    "scripts/po_auszaehlung/po_analyse_f/img4.py", "scripts/po_auszaehlung/po_analyse_f/img5.py",
    "scripts/po_auszaehlung/po_analyse_f/img6.py", "scripts/po_auszaehlung/po_analyse_f/img7.py",
    "scripts/pruefer_messung.py", "scripts/runner_zustand.py",
    "scripts/worker_systemzustand.py", "scripts/wurzeln.py",
)


# Begruendung (V7): die fruehere Restzeile herzschlag.WORKTREES_VORGABE liegt seit dem Umzug auf D:
# (#3517) nicht mehr auf G:; diese Ausnahme ist weggefallen. Eine Restzeile bleibt (#4205):
# laufwerke.ZUSATZ_LAUFWERKE traegt das ueberwachte Zusatz-Laufwerk G: offen als ausgewiesene
# Restzeile (Wurzel-Vertrag 7.2, Fuenfte Restzeile): es ist ein ueberwachtes Laufwerk, kein
# Werkstatt-Pfad; Quelle Hans 2026-12-12, #4205. Die Messlatte selbst nimmt nichts aus.
RESTZEILEN_2_2_A = {"C24": {"scripts/laufwerke.py": 1}}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_2_a_nur_bekannte_restzeile():
    """Faengt: Rueckfall eines festen Orts oder Papier-Pfads in eine der 25 Dateien."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_2_A)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_2_A, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_2_A
    zeilen = (wurzel / "scripts/laufwerke.py").read_text(encoding="utf-8").splitlines()
    [rest] = [z for z in zeilen if re.search(m.C24_MUSTER, z)]
    assert rest.startswith("ZUSATZ_LAUFWERKE = "), rest


def test_zaehler_muster_aus_teilen_unveraendert():
    """Faengt: beim Zusammensetzen verrutschte Muster, Praefixe oder Schutz-Datei der Probe."""
    import re
    import wurzeln
    papier = (wurzeln.REL_VORHABEN, wurzeln.REL_BEFUNDE, wurzeln.REL_BELEGE)
    assert all(re.search(m.C5_MUSTER, text) for text in (*papier, wurzeln.ARCHIV_ORDNER + "/x"))
    # E7-30: eigene Regeln sind Produkt; fremde regeln bleiben im unveraenderten PATTERNS.
    assert m.BLOCKED_DIRS == (*papier, wurzeln.ARCHIV_ORDNER, "_runtime")
    assert set(papier) <= set(m.PATTERNS) and len(m.PATTERNS) == 12
    assert (m.C23_MUSTER, m.C24_MUSTER, m.SH_MUSTER) == (
        "/" * 2 + "g/", '"' + 'G:"', "-".join(("self", "hosted")))
    [schutz] = m._schutz_dateien()
    assert schutz.lower().endswith(":/config.txt") and schutz[0] == "G"
    assert len(m.GREP_AUSSCHLUESSE) == 9


TEILBAUM_2_2_B1 = (
    "scripts/adapter_puls.py", "scripts/befunde.py", "scripts/befunde_schutz.py",
    "scripts/bench/pruefreihe2/pruefgut_kern.py", "scripts/bench/pruefreihe2/r1_start.py",
    "scripts/bench_live_record.py", "scripts/bench_live_replay_validator.py",
    "scripts/gate_vorflug.py", "scripts/gate_vorflug_backtest.py", "scripts/graph_starter.py",
    "scripts/kontra.py", "scripts/ks_bau_strace_auswertung.py", "scripts/langstack_probe.py",
    "scripts/model_registry.py", "scripts/papier_pfade.py",
)

# Begruendung (V7): Audit 2.2-B1 — papier_pfade.VORHABEN_ROOT ist die erklaerte Quelle der inneren
# Papier-Ordnung (Ort aus wurzeln.papier_root, Ordnung aus papier_pfade, Entscheid K5) und traegt das
# Literal des Vorhaben-Ordners offen, statt es zu zerlegen: genau eine ausgewiesene Restzeile.
RESTZEILEN_2_2_B1 = {"C5": {"scripts/papier_pfade.py": 1}}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_2_b1_ohne_rote_treffer():
    """Faengt: Rueckfall eines festen Orts oder Papier-Pfads in eine der 15 Dateien (ausser der ausgewiesenen Restzeile)."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_2_B1)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_2_B1, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_2_B1


def test_teilbaum_2_2_b1_papier_namen_im_gleichschritt_mit_wurzeln():
    """Faengt: beim Zusammensetzen verrutschte Papier-Namen in den Skripten ohne eigenes wurzeln."""
    import ks_bau_strace_auswertung as strace
    import papier_pfade
    import wurzeln
    assert papier_pfade.VORHABEN_ROOT == wurzeln.REL_VORHABEN
    assert strace.STANDARD_MUSTER[-5:] == (
        wurzeln.REL_VORHABEN, wurzeln.REL_BEFUNDE, wurzeln.REL_BELEGE,
        wurzeln.ARCHIV_ORDNER, "_runtime")


#: Die 14 Skripte des Teilbaums 2.2-B2.
TEILBAUM_2_2_B2 = (
    "scripts/papier_umzug.py", "scripts/praxis_lauf.py", "scripts/pruef_freigabe.py",
    "scripts/regeln_index.py", "scripts/schlank_messung.py", "scripts/secret_scan.py",
    "scripts/testgate.py", "scripts/ticket_sitzung.py", "scripts/welle_stats_aggregator.py",
    "scripts/worker_deadcode.py", "scripts/worker_neuerungen.py", "scripts/worker_newsfeed.py",
    "scripts/worker_pakete.py", "scripts/worker_regeln.py",
)

# Begruendung (V7): schlank_messung vergleicht das GitHub-Runner-Label woertlich; es ist ein Bezeichner,
# kein Ort, und wurzeln kann es nicht liefern. Offen ausgewiesen statt zerlegt: genau eine Restzeile.
# Zweite Restzeile: pruef_freigabe.BESTAND ist ein Werkzeug-Beleg der Modellkarte (Router-Urteil Audit
# Runde 4), kein Papier der Werkstatt; die Seite klaert W-KSBAU-3.
# Etappe 5.1b (#3547): pruef_freigabe.BESTAND liest kein Papier mehr (config/pruefer_bestand.md).
RESTZEILEN_2_2_B2 = {"SH": {"scripts/schlank_messung.py": 1}}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_2_b2_ohne_rote_treffer():
    """Faengt: Rueckfall eines festen Orts oder Papier-Pfads in eine der 14 Dateien (ausser der ausgewiesenen Restzeile)."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_2_B2)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_2_B2, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_2_B2
    zeilen = (wurzel / "scripts/schlank_messung.py").read_text(encoding="utf-8").splitlines()
    [rest] = [z for z in zeilen if re.search(m.SH_MUSTER, z)]
    assert rest.strip().startswith("eigen = ")


#: Die 44 Dateien der Teilbaeume 2.2-C1 und 2.2-C2 (Treffer in Kommentar, Docstring, Meldung).
TEILBAUM_2_2_C = tuple("scripts/" + name for name in (
    "beispiel_vergleich.py", "bench/README.md", "bench/pruefreihe2/lokal_server_start.ps1",
    "bench/regelwirkung/README.md", "bench_live_review_record.py", "bench_live_schema.py",
    "ci_testliste_vergleich.py", "ci_testweg.py", "classifier.py", "cli_adapter.py", "code_bild.py",
    "code_eingang_docs.json", "code_root.py", "cost_render.py", "docwacht_bauplan_waechter.py",
    "einordnung.py", "eskalation.py", "fenster_messen.py", "fenster_pruefung.py",
    "graph_prototype_w_graph2.py", "holdout_probe.py", "job_messung.py", "lastsicht.py",
    "modellkarte_waechter.py", "nachzug.py", "orca_ticket.py", "park_wiedervorlage.py",
    "plan_fingerprint.py", "po_auszaehlung/README.md", "prozess_kennung.py",
    "quarantaene_eintrag.py", "regeln_quellen/MEMORY_archiv.md", "rot_vor_gruen.py", "ruhe.py",
    "runner_namen.py", "schwer_messung.py", "session_label.py", "set_schalter.py",
    "startkoordination.py", "tempo_ableitung.py", "testgate_klassen.py", "worker_runner.py",
    "worker_wackler.py", "zu_hans.py",
))

# Begruendung (V7): keine dieser Zeilen ist reiner Text; offen ausgewiesen statt zerlegt.
# lokal_server_start.ps1: feste Modell-Orte und der Vorlagen-Pfad sind Code.
# ci_testweg / schwer_messung: GitHub-Runner-Label woertlich im Code, ein Bezeichner, kein Ort.
# code_eingang_docs.json: die Feldwerte "pfad" sind Daten, die ein Test gegen den Baum prueft.
# regelwirkung/README: zwei Shell-Befehle, die dem Nutzer den echten Pfad nennen.
# MEMORY_archiv.md: Eingabe des erzeugten Regel-Verzeichnisses; eine Aenderung verlangt dessen
# Neu-Erzeugung unter regeln/ (Halt 4).
RESTZEILEN_2_2_C = {
    "C3": {"scripts/bench/pruefreihe2/lokal_server_start.ps1": 3},
    "C5": {"scripts/bench/pruefreihe2/lokal_server_start.ps1": 1,
           "scripts/bench/regelwirkung/README.md": 2,
           # #3583: Beleg-Eintrag in nicht_steuer erhoeht den Bestand um eine Restzeile.
           "scripts/code_eingang_docs.json": 16,  # 5.1b (#3547): Bestand liegt in config/
           "scripts/regeln_quellen/MEMORY_archiv.md": 3},
    "SH": {"scripts/ci_testweg.py": 6, "scripts/schwer_messung.py": 1},
}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_2_c_nur_ausgewiesene_restzeilen():
    """Faengt: verbliebenes oder neues Ort-/Papier-Literal in einer der 44 Dateien."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert len(set(TEILBAUM_2_2_C)) == 44
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_2_C)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_2_C, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_2_C

    def reste(rel, muster):
        text = (wurzel / "scripts" / rel).read_text(encoding="utf-8")
        return [z.strip() for z in text.splitlines() if re.search(muster, z)]

    # Die Zahl allein genuegt nicht: ein Tausch Code-Zeile gegen Text-Zeile bliebe unbemerkt.
    ps1 = reste("bench/pruefreihe2/lokal_server_start.ps1", m.C3_MUSTER + "|" + m.C5_MUSTER)
    assert [z.split()[0] for z in ps1] == ["$ServerOrdner", "bonsai", "qwen", "$VorlageDatei"]
    befehle = reste("bench/regelwirkung/README.md", m.C5_MUSTER)
    assert [z.split()[0] for z in befehle] == ["mkdir", "export"]
    label = '"' + m.SH_MUSTER + '"'
    laeufer = reste("ci_testweg.py", m.SH_MUSTER) + reste("schwer_messung.py", m.SH_MUSTER)
    assert all(label in z for z in laeufer), laeufer
    for zeile in reste("code_eingang_docs.json", m.C5_MUSTER):
        assert re.search(m.C5_MUSTER, json.loads(zeile.rstrip(","))["pfad"]), zeile


#: Die 11 Dateien des Teilbaums 2.2-H (Hooks und ihre Shell-Tests).
TEILBAUM_2_2_H = tuple("scripts/hooks/" + name for name in (
    "_shell_write_scan.py", "checks/kern_budget.py", "checks/secret.py", "codex_gate_adapter.py",
    "helferstart_erinnerung.py", "pi_gate_adapter.py", "ruhig_marke.py", "selbstanklage_waechter.py",
    "tests/test_generate_deny_policy.sh", "tests/test_pi_gate_adapter.sh", "tests/wrapper_canary.sh",
))

# Begruendung (V7): der Shell-Test prueft, dass genau der feste Schutzpfad (Wurzel-Vertrag 7.3, K4) als
# Schluessel-Ort erkannt wird; die Eingabe muss ihn woertlich nennen. Offen ausgewiesen statt zerlegt.
RESTZEILEN_2_2_H = {"C3": {"scripts/hooks/tests/test_generate_deny_policy.sh": 1}}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_2_h_nur_ausgewiesene_restzeile():
    """Faengt: verbliebenes oder neues Ort-/Papier-Literal in einer der 11 Hook-Dateien."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert len(set(TEILBAUM_2_2_H)) == 11
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_2_H)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_2_H, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_2_H
    text = (wurzel / "scripts/hooks/tests/test_generate_deny_policy.sh").read_text(encoding="utf-8")
    [rest] = [z for z in text.splitlines() if re.search(m.C3_MUSTER, z)]
    assert rest.startswith("assert secret._is_secret(") and rest.endswith("config.txt\") is True")


#: Die 66 Testdateien der Teilbaeume 2.3-B1 bis 2.3-B3 (Treffer in Kommentar, Docstring, Meldung).
TEILBAUM_2_3_B = tuple("tests/" + name for name in (
    "_fenster_schutz.py", "_startzaehler/spawn_benchmark.py", "_startzaehler/zaehle.py",
    "conftest.py", "opencode_alltag.test.mjs", "test_adapter_puls.py",
    "test_beispiele_938_leerlauf.py", "test_beispiele_sys_angebot_03.py",
    "test_beispiele_sys_sichtbarkeit_01_w2.py", "test_beispiele_w_testgate_lokal_abbau.py",
    "test_beispiele_w_zielbild_ort_1.py", "test_bench_backfill_aggregate.py",
    "test_bench_live.py", "test_bench_live_hashchain.py", "test_bench_live_outbox.py",
    "test_bench_live_review_record.py", "test_bench_rec_from_tally.py",
    "test_build_pi_a6_beispiele.py", "test_doc_tor_exitcode.py", "test_einordnung.py",
    "test_gl12_beispiele.py", "test_gl2e_beispiele.py", "test_graph_abschluss_beispiele.py",
    "test_graph_hinweis_teilende.py", "test_graph_pflege01_g11_g13_beispiele.py",
    "test_graph_reclaim_nach_tod_beispiele.py", "test_graph_stufe1_e4_invarianten.py",
    "test_graph_stufe2_e1_bauausgabe.py", "test_graph_stufe2_e2_rueckkanal.py",
    "test_graph_stufe2_e3_laufzeit.py", "test_graph_teile_beispiele.py",
    "test_herzschlag_runner.py", "test_kernumbau_beispiele.py", "test_konten_ausschluss_3360.py",
    "test_orca_ticket_doppel.py", "test_pe6_workspace_achse.py", "test_pi_a9_a10_beispiele.py",
    "test_pruefer_luna_3360.py", "test_quittung_1528_beispiele.py",
    "test_regelkarte_w_rk_4_beispiele.py", "test_rueckbau01_beispiele.py", "test_ruhe.py",
    "test_schlank_w1_beispiele.py", "test_schlank_w3_beispiele.py", "test_schlank_w3_landen.py",
    "test_schlank_w4_schalterwirkung.py", "test_selbstanklage_waechter.py",
    "test_t2304_w2_beispiele.py", "test_t2304_w3_beispiele.py", "test_t2304_w5_beispiele.py",
    "test_testbau_w2_beispiele.py", "test_testbau_w3_beispiele.py",
    "test_testbau_w3b_beispiele.py", "test_testgate_klassen_umkehr.py",
    "test_testgate_listenwaechter.py", "test_ticket_sitzung_fremd.py",
    "test_ticket_sitzung_weg_pruefen.py", "test_ticketweg_e4.py",
    "test_w_agy_erlaubnis_beispiele.py", "test_w_rg_9_beispiele.py",
    "test_wackler_w1_beispiele.py", "test_wackler_w2_beispiele.py",
    "test_wackler_w4_beispiele.py", "test_wht6_beispiele.py",
    "test_worker_w11fix_eingeschraenkt_beispiele.py", "test_zielfaden_w4_beispiele.py",
))

# Begruendung (V7): die Zeilen im Node-Test sind Eingabedaten (Sitzungs-Verzeichnisse, an denen das
# Plugin den Hauptordner erkennen soll), kein Text; offen ausgewiesen statt zerlegt.
RESTZEILEN_2_3_B = {"C3": {"tests/opencode_alltag.test.mjs": 7}}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_3_b_nur_ausgewiesene_restzeilen():
    """Faengt: verbliebenes oder neues Ort-/Papier-Literal in einer der 66 Testdateien."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert len(set(TEILBAUM_2_3_B)) == 66
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_3_B)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False), ("C5", m.C5_MUSTER, False),
                               ("SH", m.SH_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_3_B, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_3_B
    # Die Zahl allein genuegt nicht: ein Tausch Daten-Zeile gegen Text-Zeile bliebe unbemerkt.
    text = (wurzel / "tests/opencode_alltag.test.mjs").read_text(encoding="utf-8")
    reste = [z.strip() for z in text.splitlines() if re.search(m.C3_MUSTER, z)]
    assert all("01_Agent" in z and not z.startswith("//") for z in reste), reste


#: Die 48 Testdateien der Teilbaeume 2.3-C1 und 2.3-C2 (Literale in Fixtures und Test-Eingaben) und
#: die gemeinsame Ort-Hilfe, aus der sie ihre Probe-Orte nehmen.
TEILBAUM_2_3_C12 = tuple("tests/" + name for name in (
    "fixtures/bauplaene_testdaten/KONZEPT_Beleg_Heimat.md",
    "fixtures/bauplaene_testdaten/PLAN_W-PR2-R1.md",
    "fixtures/bauplaene_testdaten/SYS-LERNSCHLEIFE-01_vergleich_faelle.yaml",
    "fixtures/bauplaene_testdaten/liste_w-abbau-11.txt",
    "fixtures/ci_testweg/run42498213290_jobs.json", "fixtures/ci_testweg/run42687992336_jobs.json",
    "fixtures/ci_testweg/run42937970910_jobs.json", "fixtures/pi_probe/e0_m4_selected.jsonl",
    "fixtures/t5e6_doc_kopien/BAUPLAN_SYS-BEFUNDAKTEN-01.md",
    "fixtures/t5e6_doc_kopien/BAUPLAN_SYS-ENF-01_enforcement-haertung.md",
    "fixtures/t5e6_doc_kopien/BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md",
    "fixtures/t5e6_doc_kopien/BAUPLAN_SYS-LANGSTACK-01.md",
    "fixtures/t5e6_doc_kopien/BAUPLAN_SYS-PLANORDNUNG-01.md",
    "fixtures/t5e6_doc_kopien/HERKUNFT.md",
    "fixtures/t5e6_doc_kopien/Kalter_Stern_Erledigt_Archiv.md",
    "fixtures/t5e6_doc_kopien/Kalter_Stern_Fahrplan_v26.md",
    "fixtures/t5e6_doc_kopien/MEMO_Bau-Fehlerbilder.md",
    "fixtures/t5e6_doc_kopien/MEMO_Pruefer-Ausfaelle.md",
    "fixtures/t5e6_doc_kopien/RENOVATION_PLAN_6df88e3bf.md", "fixtures/worker_deadcode/dead.txt",
    "fixtures/worker_systemzustand/prom_disk_free.json",
    "fixtures/worker_systemzustand/prom_disk_size.json",
    "fixtures/worker_systemzustand/runners_repo.json",
    "fixtures/worker_wackler/annotations_lost.json", "fixtures/zaehlung_tickets.json",
    "fixtures/zaehlung_tickets_fix.json", "test_agy_hooks_e712d.py", "test_bau_system_sperre.py",
    "test_befunde_graph.py", "test_befunde_ticketweg.py", "test_beispiel_vergleich_fremdrepo.py",
    "test_brief_preflight_l6_zusatz.py", "test_build.py", "test_ci_tests_vergessen.py",
    "test_ci_testweg.py", "test_ci_testweg_e6_beispiele.py", "test_clean_child_env.py",
    "test_cli_adapter.py", "test_cli_adapter_pi.py", "test_cli_adapter_trace.py",
    "test_codex_disziplin_adapter.py", "test_disziplin_hook_bedingung.py",
    "test_docwacht_bw4_verdrahtung.py", "test_fenster_messen.py", "test_gegencheck.py",
    "test_gl5_vortest_weg.py", "test_gl5_vortest_workflow.py",
    "test_graph_pflege01_e1_beispiele.py",
    "_ort_hilfe.py",
))

# Begruendung (V7): keine dieser Zeilen laesst sich ersetzen, ohne den Fall zu verlieren.
# _ort_hilfe: das GitHub-Label des Eigen-Runners, einmal woertlich fuer alle Tests (Bezeichner).
# test_agy_hooks: der feste Schluessel-Ort, dessen Sperre genau geprueft wird (K4).
# ci_testweg/*.json: aufgezeichnete GitHub-Antworten, deren Labels der gepruefte Code liest.
# liste_w-abbau-11: echte Dateipfade, gegen die der Abbau-Waechter den Baum prueft.
# dead.txt: aufgezeichnete Werkzeug-Ausgabe; der Archiv-Anteil ist der gepruefte Ausschluss.
# Eingefrorene Papier-Kopien (.md unter tests/fixtures): bewusst alte Staende, unveraendert auf
# origin/main; die Docwacht prueft ihre Form bei jeder Aenderung. Ihre Literale sind Restzeilen.
RESTZEILEN_2_3_FIXTURES = {
    "C23": {
        "tests/fixtures/t5e6_doc_kopien/MEMO_Pruefer-Ausfaelle.md": 1,
    },
    "C3": {
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-ENF-01_enforcement-haertung.md": 6,
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-LANGSTACK-01.md": 5,
        "tests/fixtures/t5e6_doc_kopien/Kalter_Stern_Erledigt_Archiv.md": 20,
        "tests/fixtures/t5e6_doc_kopien/Kalter_Stern_Fahrplan_v26.md": 3,
        "tests/fixtures/t5e6_doc_kopien/MEMO_Pruefer-Ausfaelle.md": 32,
        "tests/fixtures/t5e6_doc_kopien/RENOVATION_PLAN_6df88e3bf.md": 3,
    },
    "C5": {
        # E7-25: lokale Beispiel-Ziele statt Archiv-Verweise: diese Datei hat 0 Restzeilen.
        "tests/fixtures/bauplaene_testdaten/PLAN_W-PR2-R1.md": 8,
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-BEFUNDAKTEN-01.md": 4,
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md": 1,
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-LANGSTACK-01.md": 9,
        "tests/fixtures/t5e6_doc_kopien/BAUPLAN_SYS-PLANORDNUNG-01.md": 5,
        "tests/fixtures/t5e6_doc_kopien/HERKUNFT.md": 6,
        "tests/fixtures/t5e6_doc_kopien/Kalter_Stern_Erledigt_Archiv.md": 62,
        "tests/fixtures/t5e6_doc_kopien/Kalter_Stern_Fahrplan_v26.md": 93,
        "tests/fixtures/t5e6_doc_kopien/MEMO_Bau-Fehlerbilder.md": 4,
        "tests/fixtures/t5e6_doc_kopien/RENOVATION_PLAN_6df88e3bf.md": 25,
    },
}


_RESTZEILEN_2_3_C12_TEST = {
    "C3": {"tests/test_agy_hooks_e712d.py": 1},
    # #3392 r17: 9 statt 7 - die Liste fuehrt seit E9.4 zwei Ausfall-Akten-Pfade
    # (t3392_...md, woertlicher Audit-Ausfall) als bewusste Reste (Kommentar in der Liste, Teil 2).
    "C5": {"tests/fixtures/bauplaene_testdaten/liste_w-abbau-11.txt": 9,
           "tests/fixtures/worker_deadcode/dead.txt": 2},
    "SH": {"tests/_ort_hilfe.py": 1,
           "tests/fixtures/ci_testweg/run42498213290_jobs.json": 1,
           "tests/fixtures/ci_testweg/run42687992336_jobs.json": 1,
           "tests/fixtures/ci_testweg/run42937970910_jobs.json": 1},
}


RESTZEILEN_2_3_C12 = {
    art: {**_RESTZEILEN_2_3_C12_TEST.get(art, {}), **RESTZEILEN_2_3_FIXTURES.get(art, {})}
    for art in sorted({*_RESTZEILEN_2_3_C12_TEST, *RESTZEILEN_2_3_FIXTURES})
}


#: Etappe 5.1b (#3547): diese Testdateien haben nach dem Verschieben ihrer Werkstatt-Faelle keinen
#: eigenen Test mehr und heissen seitdem als Helfer `tests/_<name>.py` (Inhalt unveraendert); die
#: Messlatten zaehlen dieselben Zeilen unter dem neuen Namen.
UMBENANNT_5_1B = {"tests/test_%s.py" % n: "tests/_%s.py" % n for n in (
    "docwacht_uebersicht_grob_beispiele", "gl5_cache_main_workflow", "t2304_w11_beispiele",
    "worker_newsfeed_auftrag")}


#: Die 45 Testdateien der Teilbaeume 2.3-C3 und 2.3-C4 (Literale in Fixtures, Test-Eingaben,
#: Platzhaltern und erwarteten Werten).
TEILBAUM_2_3_C34 = tuple(UMBENANNT_5_1B.get("tests/test_%s.py" % name, "tests/test_%s.py" % name) for name in (
    "graph_steuer_profil", "graph_stufe1_e3_plannode", "herzschlag", "lastsicht", "mainfolder",
    "modell_hinweise_cockpit_beispiele", "monitoring_gruppen", "nachzug",
    "namensliste_register_konsistenz", "oc_disziplin_reminder", "oc_kontext_melder", "orca_ticket",
    "otel_collector", "papier_umzug", "pc_aus_beispiele_w_autoaus_05", "pc_aus_fenster",
    "pc_aus_wenn_fertig", "pi_gate_adapter_shell", "pi_sitzung", "popup_block", "pr2_r1_start",
    "regeln_index", "runner_namen", "s1a2_kennung", "schlank_messung", "schlank_w2_landung",
    "session_label", "set_schalter", "t2019_beispiele", "testgate_klassen_schwer",
    "urteil_zaehlung_t3291", "w3_kopf_zustand", "w5_pruef_kommentar", "w_abbau_11_sets",
    "worker_automationen", "worker_neuerungen_beispiele", "worker_newsfeed_auftrag",
    "worker_newsfeed_stufen", "worker_pr_tag", "worker_runner_t3028", "worker_start_gekapselt",
    "worker_systemzustand", "worker_urteile", "worker_wackler", "wurzeln",
))

# Begruendung (V7): keine dieser Zeilen laesst sich ersetzen, ohne den Fall zu verlieren.
# mainfolder / pi_gate_adapter_shell: der feste Schutzpfad (Wurzel-Vertrag 7.3, K4), einmal woertlich;
# die uebrigen Schreibweisen leiten sich daraus ab. mainfolder / nachzug: die Sperr-Eintraege, wie sie
# in .claude/settings.json stehen.
# monitoring: der Test nagelt den festen Ordner einer versionierten Konfigurations-Datei fest; eine
# Ableitung aus derselben Datei pruefte sich selbst, wurzeln liefert in der CI einen anderen Ort.
# (Seit W-KSBAU-8 8.3/8.5 entfallen: worker_newsfeed_auftrag, worker_neuerungen, worker_pr_tag, worker_urteile,
# worker_wackler und runner_namen pruefen den Platzhalter `{KS_SYSTEM_ORT}` bzw. die Kette Sperrpfad > Ort.)
# namensliste / set_schalter: geprueft wird das Urteil ueber genau diesen festen Werkstatt-Ort.
RESTZEILEN_2_3_C34 = {
    "C3": {"tests/test_mainfolder.py": 1,
           "tests/test_namensliste_register_konsistenz.py": 1,
           "tests/test_pi_gate_adapter_shell.py": 1,
           "tests/test_set_schalter.py": 1},
    "C23": {"tests/test_mainfolder.py": 1, "tests/test_nachzug.py": 1},
    "C24": {"tests/test_worker_systemzustand.py": 1},
}


#: Die 42 Testdateien der Teilbaeume 2.3-A1 und 2.3-A2 (Papier-Pfade in Tests); die eine Quelle ist
#: `<Belege>/3544_schnitt_2_2/gruppen.json` (Feld `teilbaum`, Schluessel `dateien`).
def _teilbaum_dateien(*namen):
    # Testmaterial: Kopie von <Belege>/3544_schnitt_2_2/gruppen.json (Etappe 5.1b, #3547).
    quelle = Path(__file__).resolve().parent / "fixtures" / "ks_bau_schnitt_2_2" / "gruppen.json"
    gruppen = json.loads(quelle.read_text(encoding="utf-8"))["teilbaeume"]
    je_name = {g["teilbaum"].split()[0]: g["dateien"] for g in gruppen}
    return tuple(UMBENANNT_5_1B.get(rel, rel) for name in namen for rel in je_name[name])


TEILBAUM_2_3_A12 = _teilbaum_dateien("2.3-A1", "2.3-A2")

# Begruendung (V7): der Test bildet den Kern-Wortlaut ab, der den festen Schutzpfad (Wurzel-Vertrag
# 7.3, K4) nennt; er steht einmal woertlich, beide Soll-Zeilen leiten sich daraus ab.
RESTZEILEN_2_3_A12 = {"C3": {"tests/test_kernumbau3_beispiele.py": 1}}


#: Die 42 Testdateien der Teilbaeume 2.3-A3 und 2.3-A4 (Papier-Pfade in Tests, Klasse ii); Quelle wie oben.
TEILBAUM_2_3_A34 = _teilbaum_dateien("2.3-A3", "2.3-A4")

# Begruendung (V7): (1) `tests/test_ks_bau_lauf_messung.py` ist die Messlatte selbst; ihre Eingaben fuer
# die Zaehler-Tests (Quelltext-Schnipsel mit Werkstatt-, Papier- und Runner-Literal) muessen das Muster
# woertlich tragen, sonst prueften sie den Zaehler nicht (Selbstausnahme laut GRENZEN). (2)
# `tests/test_regelkarte_w_rk_2_beispiele.py` traegt seit O3 (#4093) keinen C3-Treffer mehr: die dort
# erwartete Beschreibung ist gekuerzt und nennt keinen Hauptordner-Literal; die Datei bleibt in der Liste,
# damit ein neu eingeschleppter Literal auffaellt.
RESTZEILEN_2_3_A34 = {
    "C3": {"tests/test_ks_bau_lauf_messung.py": 7},
    "C23": {"tests/test_ks_bau_lauf_messung.py": 3},
    "C24": {"tests/test_ks_bau_lauf_messung.py": 2},
    "C5": {"tests/test_ks_bau_lauf_messung.py": 2},
    "SH": {"tests/test_ks_bau_lauf_messung.py": 1},
}


#: Die Dateien der Teilbaeume 2.4-D1..D4 und 2.4-X (Papier und Config-Texte); Quelle wie oben.
TEILBAUM_2_4_DX = _teilbaum_dateien("2.4-D1", "2.4-D2", "2.4-D3", "2.4-D4", "2.4-X")

# Begruendung (V7), Restzeilen je Datei: (1) `ks-tests-pc.yml`: seit dem Umzug auf D: (#3517) ohne Restzeile (die frueheren zwei Zeilen waren der beabsichtigte Sperrpfad des Haupt-PC als
# letztes Glied der Kette `KS_RUNNER_SPERRPFAD` > `KS_SYSTEM_ORT` > fester Sperrpfad (Wurzel-Vertrag, Klasse K4;
# W-KSBAU-8 A2: auf dem Runner ist heute keine Variable gesetzt, die Zeile nennt laut die greifende Quelle). (2) `REFERENZ_Fremd-Integritaet.md`: `git worktree list`-Ausgabe des App-Speichers
# als Beleg. (3) `REFERENZ_Runner-Zustand.md`: Beispiel-Ausgabe des Runner-Zustands, der Schluessel ist der
# gemessene Sperrpfad. (4) `REFERENZ_SYS-KREISERKENNUNG-01_Kontra-Pruefung.md`: woertlich abgelegter
# Pruef-Auftrag. (5) `REFERENZ_Wurzel-Vertrag.md`: der Vertrag nennt die festen Zeichenketten als
# Gegenstand und den Schutzpfad. (6) `SCRIPTS.md`: Schutzpfad der Anmeldedatei und die Muster der
# Messlatte selbst. (7) `provider.yaml`: Grafana liest hier nur einen absoluten Pfad; ein Ersatz braeuchte
# eine neue Maschinen-Variable (andere Etappe). (8) `REFERENZ_Riegel_IST-Lage.md`: die als bestaetigte
# `pwd`-Ausgabe ausgewiesene historische Adresse; ein Beleg wird nicht umgeschrieben.
# `SCRIPTS.md` nennt zusaetzlich zwei CWD-Belegzeilen alter Befund-Katalog-Eintraege (historisch).
# (9) `REFERENZ_Riegel_Fremdloesungs-Nachweis.md`: die als bestaetigte `Get-Location`-Ausgabe ausgewiesene
# historische Adresse (Beleg). (10) `einrichten_clickhouse.ps1`: beabsichtigter fester Ort der
# veroeffentlichten Fassung; der Auftrag erlaubt keine Verhaltensaenderung. (11) `e6_messung.py`: fester
# Ort des Fremd-Projekts Produktions_Ordnung im Code; Verhalten bleibt (keine Code-Aenderung im Papier-Paket).
# (12) `E3-Messung-Handarbeit.md`, `E3-Messung-zaehlbare-Sorten.md`, `Waechter-Historie.md`: je eine
# woertliche CWD-Bestaetigung (`git rev-parse`/`pwd`) alter Messberichte (historischer Beleg).
# (13) Runde 4, wiederhergestellte historische Belege (Orte und Ausgaben gemessener Laeufe, wortgleich aus
# `origin/main`): `Herkunfts-Messung-1/-2` (CWD-Bestaetigung und Lauf-Ort), `TESTGATE-01_Ausgangslage`
# (Lauf-Ort, md5-Pfad), `TESTGATE-01_Eichung` (Mess-Tabelle je Arbeitsordner, zwei Befund-Orte),
# `Zielort-Entscheid` (Ausgabe `git rev-parse --git-common-dir`), `Landkarte` (Quellen-Ort des IST-Groundings).
# (14) Runde 6, weitere wiederhergestellte historische Belege (wortgleich aus `origin/main`): `TESTGATE-01_Eichung`
# (zusaetzlich der beobachtete Suchpfad-Eintrag des Beobachters), `TESTGATE-01_Messung-2026-08-28` (gemessener
# fester Pfad eines Tests), `SYS-BENCH-01_CLI-Betrieb` (am 2026-07-13 selbst getestete Arbeitsordner). Zitierte
# Fundstellen ohne Laufwerksbuchstaben (`*/01_Agent/...`, `/g/01_Agent/...`, `01_Agent/`) zaehlt die Messlatte nicht;
# sie stehen mit Grund im Wurzel-Vertrag 7.2.
RESTZEILEN_2_4_DX = {
    "C3": {
        "docs/referenz/REFERENZ_Fremd-Integritaet.md": 7,
        "docs/referenz/REFERENZ_Riegel_Fremdloesungs-Nachweis.md": 1,
        "docs/referenz/REFERENZ_Riegel_IST-Lage.md": 1,
        "docs/referenz/REFERENZ_Runner-Zustand.md": 2,
        "docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_E3-Messung-Handarbeit.md": 1,
        "docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_E3-Messung-zaehlbare-Sorten.md": 1,
        "docs/referenz/REFERENZ_SYS-BAUSYSTEM-01_Zielort-Entscheid.md": 1,
        "docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Betrieb.md": 1,
        "docs/referenz/REFERENZ_SYS-CONTROLPLANE-01_Landkarte.md": 1,
        "docs/referenz/REFERENZ_SYS-HERKUNFT-01_Herkunfts-Messung-1.md": 2,
        "docs/referenz/REFERENZ_SYS-HERKUNFT-01_Herkunfts-Messung-2.md": 2,
        "docs/referenz/REFERENZ_SYS-HERKUNFT-01_Waechter-Historie.md": 1,
        "docs/referenz/REFERENZ_SYS-KREISERKENNUNG-01_Kontra-Pruefung.md": 1,
        "docs/referenz/REFERENZ_SYS-TESTGATE-01_Ausgangslage-2026-08-16.md": 2,
        "docs/referenz/REFERENZ_SYS-TESTGATE-01_Eichung-2026-08-17.md": 7,
        "docs/referenz/REFERENZ_SYS-TESTGATE-01_Messung-2026-08-28.md": 1,
        "docs/referenz/REFERENZ_Wurzel-Vertrag.md": 5,
        "docs/tech/SCRIPTS.md": 3,
        "tools/monitoring/grafana/einrichten_clickhouse.ps1": 1,
        "tools/po_kontext_messung/e6_messung.py": 1,
    },
    "C23": {"docs/referenz/REFERENZ_Wurzel-Vertrag.md": 1, "docs/tech/SCRIPTS.md": 1},
    "C24": {"docs/tech/SCRIPTS.md": 1},
}


#: Die Dateien der Teilbaeume 2.4-K (Kern, Agent-Specs, Plugins) und 2.4-R1..R4 (`regeln/`); Quelle wie oben.
TEILBAUM_2_4_KR = _teilbaum_dateien("2.4-K", "2.4-R1", "2.4-R2", "2.4-R3", "2.4-R4")

# Begruendung (V7), Restzeilen je Datei: (S) Schutzpfad auf festen Ort: Kern (`AGENTS.md`) und die geltende Regel
# nennen seit #4611 keinen festen Ort mehr (der Kern entfaellt hier; das Schluessel-Datei-Literal config.txt
# (Schutzpfad K4) entfiel mit Ticket #4936 — Datei laut Hans (2026-12-18) laengst geloescht, der Schutz bleibt in
# `scripts/hooks/deny_policy.json` (schluessel-orte), dessen Sync `test_generate_deny_policy.sh` prueft); die Zeile
# der festen Sperre in `.claude/settings.json` bleibt. Wegweiser `bei-werkzeug-shell-und-git-nutzung`
# (Writers-Room-Ordner, 1), `feedback_hauptordner_nie_handedit.md` (Herkunfts-/Abloese-Zeilen, 11).
# Die gekuerzte Beschreibung (O3, #4093) traegt keinen Pfad-Literal mehr, auch nicht im Wegweiser.
# `reference_ks_enforcement_surface` (Sperrliste, 1), `regel_session_start_ende_
# rehydrate` (Read-Sperre der Schluessel-Datei, 1), `project_writers_room_ordner_kein_ks` (Hans' fremder Ordner als
# Schutz, dazu Herkunft, 9). (H) historische Herkunft/Beleg: `project_kalter_stern_setup.md` (Messbefund, Herkunft und
# Abloese-Zeile; Fremd-Ordner des Produkt-Repos ohne Bezug zum System-Ort, 4), `feedback_hook_text_lauf_pruefen`
# (gemessene Abloese-Zeile, 1). (R) Regel ueber Pfad-Formen:
# `_subagent_briefing_reminder.md` (1). Zitierte Fundstellen ohne Laufwerksbuchstaben zaehlt die Messlatte nicht;
# sie stehen mit Grund im Wurzel-Vertrag 7.2.
RESTZEILEN_2_4_KR = {
    "C3": {
        "agents/_subagent_briefing_reminder.md": 1,
        "regeln/_wegweiser/bei-werkzeug-shell-und-git-nutzung.md": 1,
        "regeln/bei-orientierung-im-projekt-setup-strategie-hintergrund/project_kalter_stern_setup.md": 4,
        "regeln/bei-regel-kern-und-memory-pflege/reference_ks_enforcement_surface_2026-09-11_claude-ext.md": 1,
        "regeln/bei-skill-edits/feedback_hook_text_lauf_pruefen_2026-11-15_ticket-1980.md": 1,
        "regeln/bei-werkzeug-shell-und-git-nutzung/feedback_hauptordner_nie_handedit.md": 11,
        "regeln/bei-werkzeug-shell-und-git-nutzung/project_writers_room_ordner_kein_ks_2026-09-09_claude-ext.md": 9,
        "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_session_start_ende_rehydrate_2026-11-15_ticket-1978.md": 1,
    },
    "C23": {"regeln/bei-regel-kern-und-memory-pflege/reference_ks_enforcement_surface_2026-09-11_claude-ext.md": 2},
}


@pytest.mark.bestand
def test_zaehler_teilbaum_2_4_kr_nur_ausgewiesene_restzeilen():
    """Faengt: verbliebenes oder neues Werkstatt-Literal (C3/C23/C24) in Kern, Agent-Specs und `regeln/` (2.4-K, R1..R4)."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert len(set(TEILBAUM_2_4_KR)) == len(TEILBAUM_2_4_KR) == 91
    assert all((wurzel / rel).is_file() for rel in TEILBAUM_2_4_KR)
    funde = {}
    for name, muster, fest in (("C3", m.C3_MUSTER, False), ("C23", m.C23_MUSTER, True),
                               ("C24", m.C24_MUSTER, False)):
        treffer = m._git_grep_zaehlung(wurzel, muster, pfadspec=TEILBAUM_2_4_KR, festes_muster=fest)
        if treffer:
            funde[name] = treffer
    assert funde == RESTZEILEN_2_4_KR
    # Die Zahl allein genuegt nicht: der Pfad-Formen-Hinweis bleibt woertlich stehen.
    # (Die Zeichenkette wird zusammengesetzt, sonst traefe die Messlatte ihren eigenen Test.)
    # V7-Abweichung: das fruehere Literal-Assert auf config.txt (Schutzpfad K4) im Kern entfaellt mit Ticket #4936
    # (Datei laut Hans (2026-12-18) laengst geloescht; der Schutz liegt in deny_policy.json/settings.json und
    # wird von test_generate_deny_policy.sh gesichert, nicht mehr durch Kern-Prosa).
    kern = (wurzel / "AGENTS.md").read_text(encoding="utf-8")
    assert "Den Hauptordner (Grundkopie jedes Projekts) nie mit der Hand editieren" in kern


#: Die 19 Dateien des Teilbaums 2.5 (Werkstatt-Betriebsdaten `docs/worker/*`); Quelle wie oben.
TEILBAUM_2_5 = _teilbaum_dateien("2.5")

# Begruendung (V7), Restzeilen je Datei: (1) entfaellt seit W-KSBAU-8 8.3: die 10 `*.task.xml` tragen in
# `WorkingDirectory` den Platzhalter `{KS_SYSTEM_ORT}`, kein Werkstatt-Literal mehr.
# (2) `zeitplan.json` traegt seit Runde 4 den Platzhalter `<Hauptordner>` (kein Werkstatt-Literal mehr);
# `soll_wecker()` setzt den Hauptordner ein. (3) `newsfeed.quellen_bericht.md` (1): wortgleiche CWD-Bestaetigung eines alten
# Berichts (historischer Beleg).
RESTZEILEN_2_5 = {
    "C3": {
        "docs/worker/newsfeed.quellen_bericht.md": 1,
    },
}


#: W-AR-7 (#3639): Name zusammengesetzt, damit die Suche nicht ihren eigenen Test trifft.
AUDITOR_ROLLE = "ks-" + "code-auditor"
AUDITOR_ROLLENDATEIEN = (f".opencode/agent/{AUDITOR_ROLLE}.md", f".claude/agents/{AUDITOR_ROLLE}.md")


def test_war7_auditor_rolle_archiviert():
    """Faengt: eine noch (oder wieder) im Baum liegende Rollendatei oder ihr Claude-Adapter."""
    wurzel = m._SKRIPT_ORDNER.parent
    assert [rel for rel in AUDITOR_ROLLENDATEIEN if (wurzel / rel).exists()] == []


def test_war7_kein_lebender_zeiger_auf_auditor_rolle():
    """Faengt: verbliebenen Zeiger mit dem Rollennamen ausserhalb von Abloese-, Zusatz- und Vorher-Wortlaut-Zeilen."""
    wurzel = m._SKRIPT_ORDNER.parent
    historie = ("Abgelöst ", "Zusatz ", "Vorher-Wortlaut", "Alter Wortlaut")
    dateien = subprocess.run(
        ["git", "ls-files", "-z", "--", "AGENTS.md", "agents", "regeln", ".claude", ".opencode"],
        cwd=wurzel, capture_output=True, check=True, timeout=60, stdin=subprocess.DEVNULL,
    ).stdout.decode("utf-8").split("\0")
    funde = [
        f"{rel}:{nr}"
        for rel in dateien
        # Die Rollendateien selbst prueft test_war7_auditor_rolle_archiviert.
        if rel and rel not in AUDITOR_ROLLENDATEIEN and (wurzel / rel).is_file()
        for nr, zeile in enumerate((wurzel / rel).read_text(encoding="utf-8").splitlines(), 1)
        if "code-auditor" in zeile and not zeile.startswith(historie)
    ]
    assert funde == []
