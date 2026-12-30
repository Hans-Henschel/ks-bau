"""GL26: literal Git reads must not refresh the original index.

Scanner boundary: dynamic commands outside the named helper list are not covered
(75 dynamic sites in the reviewed baseline). Shell launchers are covered too.
"""
import ast
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="braucht echte Git-Prozesse in Wegwerf-Repos, weil gerade das Index-Schreiben gemessen wird; eine Attrappe misst das nicht",
    zustaendig="ticket-3812",
)

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from start_hilfe import verborgen_kwargs  # noqa: E402

# Each entry names a helper whose environment is verified from its actual source.
HELPERS = {
    "ticket_sitzung.py": ("git", "_wieder_git"),  # common and resume Git reads
    "nachzug.py": ("_git",),  # hook reads; missing import must fail closed
    "build.py": ("_git_run",),  # worker inspection
    "graph_prototype_w_graph2.py": ("_git_im_ordner",),  # graph inspection
    "holdout_probe.py": ("_git",),  # holdout inspection
    "hygiene_checks.py": ("_git_umgebung",),  # hygiene subprocess environment
    "langstack_ernte_urteil.py": ("_git_standard",),  # runner inspection
    "main_read.py": ("_git",),  # main inspection
    "papier_umzug.py": ("_git",),  # includes caller environment
    "praxis_lauf.py": ("_git",),  # practice inspection
    "secret_scan.py": ("_git",),  # secret scanner inspection
    "welle_merge.py": ("_git",),  # merge inspection
}
# Ranges are tree-to-tree, not worktree diffs; verified individually below.
RANGES = {
    ("bau_umfang.py", "_messen"),  # start_head + '..HEAD'
    ("befunde_schutz.py", "geaenderte_pfade"),  # basis, kopf
    ("graph_prototype_w_graph2.py", "commit_node"),  # start_head..jetzt_head
    ("holdout_probe.py", "cmd_run"),  # ausgangs_commit..HEAD
    ("nachzug.py", "_dateien"),  # bereich = old..new
    ("quarantaene_eintrag.py", "_dateiliste"),  # bereich: one explicit range or two refs
    ("rot_tor.py", "rot_tor_pruefen"),  # merge base, head
    ("rot_vor_gruen.py", "_evaluate"),  # base, head
    ("rot_vor_gruen.py", "_discover"),  # base, head
    ("schrumpf_pruefung.py", "lies_aenderungen"),  # refs, required tree pair
    ("testgate.py", "_git_diff_entries"),  # old, new
    ("testgate_klassen.py", "diff_auswahl"),  # f"{basis}...HEAD" (-c core.quotePath=false prefix), tree range
    ("ticket_sitzung.py", "_papier_pruefen"),  # basis_sha..HEAD
    ("ticket_sitzung.py", "_beispiele_verschiebungen"),  # basis_sha..HEAD
    ("ticket_sitzung.py", "_formpruefungen"),  # caller's tree range
    ("ticket_sitzung.py", "_cmd_landen"),  # origin/main...branch; aus cmd_landen verschoben, B′4.4, #4607
    ("vortest_hook.py", "geaenderte_papiere"),  # basis..kopf
    ("worker_regeln.py", "hunks"),  # self.basis, self.ref
}
NON_GIT = {
    ("bench_live_schema.py", "<module>"),  # schema field names
    ("graph_starter.py", "main"),  # CLI choices status/stopp
    ("herzschlag_runner.py", "_orca_status_json"),  # orca status, not Git
    ("ks_bau_a2_lauf.py", "messen_bewerten"),  # status/dateien/treffer field names
    ("papier_check.py", "check_k"),  # status/zustand field names
    ("papier_check.py", "etappen_zeichen"),  # status/zustand field names
    ("papier_check.py", "offene_etappen"),  # status/zustand field names
    ("park_wiedervorlage.py", "_status_spalte"),  # status/zustand field names
    ("routinen_karte.py", "karte_lesen"),  # orca status --json, not Git
}
# Literal sites routed through a protected helper, verified from source above.
ROUTED = {
    ("main_read.py", "_dirty_paths"): "_git",
    ("main_read.py", "_is_self_referential"): "_git",
    ("langstack_ernte_urteil.py", "stand_ermitteln"): "_git_standard",
    ("orca_ticket.py", "pruefen"): "prozess",
    ("orca_ticket.py", "werkstuecke_pruefen"): "prozess",
    ("orca_ticket.py", "werkstueck_raeumen"): "prozess",  # naht.git -> prozess, GIT_OPTIONAL_LOCKS=0 (#4614)
    ("orca_ticket.py", "rest_frisch_lesen"): "prozess",
    ("orca_ticket.py", "verknuepfung_herstellen"): "prozess",
    ("orca_ticket.py", "ordner_sauber_pruefen"): "prozess",  # naht.git -> prozess, GIT_OPTIONAL_LOCKS=0
    ("orca_ticket.py", "_leer_fall"): "prozess",  # naht.git -> prozess, GIT_OPTIONAL_LOCKS=0
    # V7: #5826 E1, Hans 2026-12-29: Status-Leser verschoben, Schutz weiter ueber naht.git -> prozess.
    ("orca_ticket.py", "_projekt_seiten_lesen"): "prozess",  # naht.git -> prozess, GIT_OPTIONAL_LOCKS=0
    ("orca_ticket.py", "_papier_seite_pruefen"): "prozess",  # naht.git -> prozess, GIT_OPTIONAL_LOCKS=0
    ("worker_regeln.py", "paar_buendel_abarbeiten"): "git",
    ("worker_regeln.py", "buendel_abarbeiten"): "git",
    ("worker_regeln.py", "stand_abweichung"): "git",
}
HELPERS["orca_ticket.py"] = ("prozess",)  # existing GIT_OPTIONAL_LOCKS environment
HELPERS["worker_regeln.py"] = ("git",)  # existing GIT_OPTIONAL_LOCKS environment


def _name(node):
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _strings(nodes):
    return [n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)]


_OPT_MIT_WERT = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
_UNTERKOMMANDOS = {"describe", "diff", "status", "update-index"}


def _kommando(tokens):
    """First Git subcommand after leading Git options (-c <v>, -C <p>, --no-pager, --git-dir=...)."""
    rest = tokens[1:] if tokens and tokens[0] == "git" else tokens
    i = 0
    while i < len(rest) and rest[i].startswith("-"):
        i += 2 if rest[i] in _OPT_MIT_WERT else 1
    return rest[i] if i < len(rest) else ""


def scan(source, filename):
    """Return unprotected literal sites, including runner argument sequences."""
    tree = ast.parse(source)
    # Breitenlauf wie ast.walk, aber die Kindkanten nur einmal fuer Knoten und Eltern lesen.
    nodes = [tree]
    parents = {}
    for node in nodes:
        for child in ast.iter_child_nodes(node):
            nodes.append(child)
            parents[child] = node
    # #5578: nach dem Parsen nur Dateien ohne moegliche Literal-Fundstelle auslassen;
    # die benannten Helfer werden auch ohne status/diff weiter auf ihre Umgebung geprueft.
    if filename not in HELPERS and not any(
            isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in {"status", "diff"}
            for n in nodes):
        return []
    functions = {n.name: n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    contexts = {}

    def context_of(function):
        # ast.get_source_segment zerlegt die ganze Datei; pro Funktion nur einmal.
        if function not in contexts:
            contexts[function] = ast.get_source_segment(source, functions[function])
        return contexts[function]

    errors = []
    for helper in HELPERS.get(filename, ()):
        body = context_of(helper)
        if "git_lesen.lese_umgebung" not in body and "GIT_OPTIONAL_LOCKS" not in body:
            errors.append(f"{filename}:{helper}: missing read environment")
    for node in nodes:
        tokens = []
        if isinstance(node, (ast.List, ast.Tuple)):
            tokens = _strings(node.elts)
            if not tokens or (tokens[0] != "git" and not tokens[0].startswith("-") and tokens[0] not in _UNTERKOMMANDOS):
                continue
            if tokens[0].startswith("-") or tokens[0] == "git":
                if _kommando(tokens) not in _UNTERKOMMANDOS:
                    continue
        elif isinstance(node, ast.Call) and "git" in _name(node.func):
            tokens = _strings(node.args)
        else:
            continue
        if "status" not in tokens and "diff" not in tokens:
            continue
        ancestors = []
        cur = node
        while cur in parents:
            cur = parents[cur]
            ancestors.append(cur)
        call = next((a for a in ancestors if isinstance(a, ast.Call)), node)
        function = next((a.name for a in ancestors if isinstance(a, ast.FunctionDef)), "<module>")
        if (filename, function) in NON_GIT:
            continue
        if "--no-optional-locks" in tokens:
            continue
        if (filename, function) in ROUTED and "status" in tokens:
            continue
        if "status" in tokens:
            helper = _name(node.func) if isinstance(node, ast.Call) else _name(call.func) if isinstance(call, ast.Call) else ""
            if helper in HELPERS.get(filename, ()):
                continue
            # Cross-module calls to the named, source-checked helper.
            if filename == "regeln_index.py" and isinstance(node, ast.Call) and ast.unparse(node.func) == "pu._git":
                continue
            if filename == "regeln_index.py" and isinstance(call, ast.Call) and ast.unparse(call.func) == "pu._git":
                continue
            context = context_of(function) if function in functions else source
            if "git_lesen.lese_umgebung" in context or "GIT_OPTIONAL_LOCKS" in context or "_git_umgebung()" in ast.unparse(call):
                continue
        else:
            if any(".." in t for t in tokens) or "--cached" in tokens or "--no-index" in tokens:
                continue
            tail = tokens[tokens.index("diff") + 1:]
            tail = tail[:tail.index("--")] if "--" in tail else tail
            if len([t for t in tail if not t.startswith("-")]) >= 2:
                continue
            if (filename, function) in RANGES:
                continue
            if (filename, function) == ("quarantaene_eintrag.py", "_stand"):
                # The loop literal precedes the with-block; only its diff arm uses a copy.
                body = context_of(function)
                if 'if args[0] == "diff"' in body and "git_lesen.mit_index_kopie" in body and "env=env" in body:
                    continue
            if any(isinstance(a, ast.With) and "git_lesen.mit_index_kopie" in ast.unparse(a.items) for a in ancestors):
                continue
        errors.append(f"{filename}:{node.lineno}:{function}: {tokens}")
    return errors


def test_projekt_status_route_nennt_den_lesenden_helfer():
    """Faengt einen veralteten ROUTED-Eintrag nach dem Verschieben des Status-Lesers."""
    # V7: #5826 E1, Hans 2026-12-29: Status-Leser verschoben, Index-Schutz bleibt Pflicht.
    tree = ast.parse((SCRIPTS / "orca_ticket.py").read_text(encoding="utf-8"))
    routen = [funktion for (datei, funktion), helfer in ROUTED.items()
              if datei == "orca_ticket.py" and funktion.startswith("_projekt_seiten_")
              and helfer == "prozess"]
    assert len(routen) == 1, routen
    funktion = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == routen[0])
    assert any(isinstance(n, ast.Call) and ast.unparse(n.func) == "naht.git"
               and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == "status"
               for n in ast.walk(funktion)), routen


@pytest.mark.bestand
def test_git_literal_guard():
    errors = []
    for path in SCRIPTS.rglob("*.py"):
        if any(p in {"_archive", "bench"} for p in path.parts) or "hooks/tests" in path.as_posix():
            continue
        errors.extend(scan(path.read_text(encoding="utf-8-sig"), path.name))
    for pattern in ("*.sh", "*.ps1", "*.cmd"):
        for path in (SCRIPTS / "hooks").glob(pattern):
            if re.search(r"\bgit\s+(?:status|diff)\b", path.read_text(encoding="utf-8-sig")):
                errors.append(str(path))
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("code", [
    'subprocess.run(["git", "status", "--porcelain"])',
    '_lauf(run, ["status", "--porcelain"])',
    'args = ("diff", "--binary", "HEAD", "--")',
])
def test_guard_detects_new_literal(code):
    assert scan(code, "new_script.py")


@pytest.mark.parametrize("code", [
    'x = ["-c", "core.quotePath=false", "status", "--porcelain"]',
    'x = ["-c", "core.quotePath=false", "diff", "--name-only"]',
    'x = ["-C", "sub", "--no-pager", "status"]',
    'x = ("--no-pager", "diff", "HEAD", "--")',
    'subprocess.run(["git", "-c", "core.quotePath=false", "status", "--porcelain"])',
])
def test_guard_detects_leading_git_options(code):
    # Fehler: Listen mit vorangestellter Git-Option (-c ...) wurden vom Scanner uebersprungen.
    assert scan(code, "new_script.py")


def test_guard_ignores_non_git_option_lists():
    assert not scan('x = ["-c", "status"]', "new_script.py")


def _git(repo, *args, env=None):
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True,
                          check=True, stdin=subprocess.DEVNULL, timeout=30,
                          **verborgen_kwargs()).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Konsumenten importieren Papier-Pruefer: auch deren Wurzel ist Wegwerf-
    # Zustand, nicht das eventuell fehlende Ticket-Papier des Test-Aufrufers.
    monkeypatch.setenv('KS_PAPIER_ROOT', str(tmp_path))
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    (tmp_path / "file").write_text("hello\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "initial")
    stat = (tmp_path / "file").stat()
    os.utime(tmp_path / "file", ns=(stat.st_atime_ns, stat.st_mtime_ns - 10_000_000_000))
    return tmp_path


@pytest.mark.parametrize("module,helper", [("ticket_sitzung", "_wieder_git"), ("nachzug", "_git")])
def test_status_preserves_index(repo, module, helper):
    import importlib
    mod = importlib.import_module(module)
    index = repo / ".git" / "index"
    before = index.read_bytes()
    assert getattr(mod, helper)(repo, "status", "--porcelain") == ""
    assert index.read_bytes() == before
    lock = index.with_name("index.lock")
    lock.write_bytes(b"existing lock")
    assert getattr(mod, helper)(repo, "status", "--porcelain") == ""
    assert lock.read_bytes() == b"existing lock"


def test_read_environment_retains_overrides(monkeypatch):
    import git_lesen
    monkeypatch.setenv("GL26_PARENT", "yes")
    base = {"GL26_CALLER": "yes", "GIT_OPTIONAL_LOCKS": "1"}
    env = git_lesen.lese_umgebung(base)
    assert env["GL26_PARENT"] == env["GL26_CALLER"] == "yes"
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    assert base["GIT_OPTIONAL_LOCKS"] == "1"


@pytest.mark.parametrize("raises", [False, True])
def test_index_copy_cleanup(repo, raises):
    import git_lesen
    before = (repo / ".git" / "index").read_bytes()
    copied = None
    try:
        with git_lesen.mit_index_kopie(repo) as env:
            copied = Path(env["GIT_INDEX_FILE"])
            assert copied.read_bytes() == before
            _git(repo, "diff", "HEAD", env=env)
            if raises:
                raise LookupError("block error")
    except LookupError:
        assert raises
    assert copied is not None and not copied.exists()
    assert (repo / ".git" / "index").read_bytes() == before


def test_index_kopie_behaelt_zeitstempel(repo):
    import git_lesen
    datei, index = repo / 'file', repo / '.git/index'
    sekunde = 1_700_000_000  # Deterministisch: keine Wartezeit auf die Uhr.
    _git(repo, 'config', 'core.trustctime', 'false')
    _git(repo, 'config', 'core.checkstat', 'minimal')
    os.utime(datei, (sekunde, sekunde))
    _git(repo, 'add', 'file')
    os.utime(index, (sekunde, sekunde))
    datei.write_bytes(b'other\n')  # Gleiche Laenge, gleiche Statdaten.
    os.utime(datei, (sekunde, sekunde))
    vorher = index.read_bytes(), index.stat().st_mtime_ns
    with git_lesen.mit_index_kopie(repo) as env:
        assert Path(env['GIT_INDEX_FILE']).stat().st_mtime_ns == vorher[1]
        assert _git(repo, 'diff', '--name-only', 'HEAD', env=env).strip() == b'file'
    assert (index.read_bytes(), index.stat().st_mtime_ns) == vorher


def _diff_consumer(name, repo):
    if name == "gate_vorflug":
        import gate_vorflug
        return gate_vorflug._umbenannt_von(repo, "renamed", "HEAD")
    if name == "testgate_klassen":
        import testgate_klassen
        return testgate_klassen._diff_entries_arbeitsbaum(repo, "HEAD")
    if name == "ticket_sitzung":
        import ticket_sitzung
        return ticket_sitzung._ersatz_landen(repo, "3812", {
            "fremd": False, "papiere": {}, "plaene": ["plan.md"]}, nur_pruefen=True)
    import quarantaene_eintrag
    return quarantaene_eintrag._stand(repo)


CONSUMERS = ["gate_vorflug", "testgate_klassen", "ticket_sitzung", "quarantaene_eintrag"]


@pytest.mark.parametrize("consumer", CONSUMERS)
@pytest.mark.parametrize("scenario", ["timestamp", "content_binary", "rename_add_delete"])
def test_real_diff_consumers_preserve_index(repo, consumer, scenario, monkeypatch, tmp_path):
    import shutil
    (repo / "plan.md").write_text("**Stand:** initial\n", encoding="utf-8")
    (repo / "binary").write_bytes(b"a\0b")
    (repo / "deleted").write_text("gone\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "scenario base")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    if scenario == "content_binary":
        (repo / "binary").write_bytes(b"a\0c")
        (repo / "file").write_text("different\n", encoding="utf-8")
    elif scenario == "rename_add_delete":
        (repo / "file").rename(repo / "renamed")
        (repo / "deleted").unlink()
        (repo / "new").write_text("new\n", encoding="utf-8")
    # Force stat-cache mismatch, without sleeping or changing tracked content.
    for path in repo.iterdir():
        if path.is_file():
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns - 10_000_000_000))
    clone = tmp_path.parent / (tmp_path.name + "_comparison")
    shutil.copytree(repo, clone)
    before = (repo / ".git" / "index").read_bytes()
    run = subprocess.run
    diffs = []

    def record(argv, *args, **kwargs):
        result = run(argv, *args, **{**kwargs, **verborgen_kwargs()})
        if argv[0] == "git" and "diff" in argv:
            assert kwargs["env"]["GIT_INDEX_FILE"] != str(repo / ".git" / "index")
            compare = dict(kwargs, cwd=clone)
            compare.pop("env", None)
            command = [str(clone) if str(a) == str(repo) else a for a in argv]
            expected = run(command, *args, **{**compare, **verborgen_kwargs()})
            assert result.stdout == expected.stdout
            assert result.returncode == expected.returncode
            diffs.append(result.stdout)
        return result

    monkeypatch.setattr(subprocess, "run", record)
    _diff_consumer(consumer, repo)
    assert len(diffs) == 1
    assert (repo / ".git" / "index").read_bytes() == before


@pytest.mark.parametrize("consumer", CONSUMERS)
@pytest.mark.parametrize("failure", ["index", "temp"])
def test_copy_failure_never_runs_diff(repo, consumer, failure, monkeypatch, capsys):
    import git_lesen
    (repo / "plan.md").write_text("**Stand:** initial\n", encoding="utf-8")
    before = (repo / ".git" / "index").read_bytes()
    if failure == "index":
        # Invalid index path, without deleting or modifying the real index.
        copy = git_lesen.shutil.copy2
        def fail_index(src, dst):
            return copy(str(src) + ".missing", dst)
        monkeypatch.setattr(git_lesen.shutil, "copy2", fail_index)
    else:
        def fail_temp(*args, **kwargs):
            raise PermissionError("temp denied")
        monkeypatch.setattr(git_lesen.tempfile, "mkstemp", fail_temp)
    run = subprocess.run
    diffs = []
    def record(argv, *args, **kwargs):
        if argv[0] == "git" and "diff" in argv:
            diffs.append(argv)
        return run(argv, *args, **{**kwargs, **verborgen_kwargs()})
    monkeypatch.setattr(subprocess, "run", record)
    if consumer in {"quarantaene_eintrag", "testgate_klassen"}:
        with pytest.raises((ValueError, RuntimeError), match="Index-Kopie"):
            _diff_consumer(consumer, repo)
    elif consumer == "gate_vorflug":
        assert "Index-Kopie" in _diff_consumer(consumer, repo)[1]
    else:
        _diff_consumer(consumer, repo)
        assert "Index-Kopie" in capsys.readouterr().out
    assert not diffs
    assert (repo / ".git" / "index").read_bytes() == before


def test_nachzug_without_git_helper_runs_no_git(monkeypatch, capsys, tmp_path):
    import importlib.util
    monkeypatch.setitem(sys.modules, "git_lesen", None)
    spec = importlib.util.spec_from_file_location("nachzug_gl26_missing", SCRIPTS / "nachzug.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a))
    assert module._git(tmp_path, "status", "--porcelain") is None
    assert calls == []
    assert "git_lesen nicht ladbar" in capsys.readouterr().err
    assert module.main(["--cwd", str(tmp_path)]) == 0
