"""Shell-Lesegrenze am echten pi-Einstieg; nur Befehlstext, keine Shell-Ausfuehrung."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from _ort_hilfe import PROBE_HAUPT

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Zustaende und Pi-Prozesse pruefen den JSON-/Exit-Vertrag.",
    zustaendig="Ticket #6036",
)

# Fester Schutzpfad (Wurzel-Vertrag 7.3, K4), einmal woertlich (Restzeile 7.2).
SCHLUESSEL_ORT = "G:/config.txt"


@pytest.fixture
def adapter(monkeypatch):
    # Der Adapter importiert checks aus hooks; auch diesen Import-Zustand rueckbauen.
    import sys

    vorher = set(sys.modules)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "hooks"))
    spec = importlib.util.spec_from_file_location(
        "pi_gate_shell_test", Path(__file__).resolve().parents[1]
        / "scripts" / "hooks" / "pi_gate_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    yield mod
    for name in set(sys.modules) - vorher:
        if name == "checks" or name.startswith("checks."):
            sys.modules.pop(name, None)


@pytest.mark.parametrize("tool", ["bash", "powershell"])
@pytest.mark.parametrize("command", [
    'cat "{tmp}/x.key"',
    'cat "{tmp}/ordner mit leerraum/x.key"',
    'type "{win}\\x.key"',
    'type "{win}\\ordner mit leerraum\\x.key"',
    "Get-Content " + SCHLUESSEL_ORT,
    "cat .env",
    "cat .env.production",
    "cat ~/.pi/agent/auth.json",  # benutzerpfad-ok: nur Prueftext, kein Zugriff
    "cat /g/config.txt",
    "cat " + SCHLUESSEL_ORT.replace("/config", "/anders/../config"),
    "cat<.env",
    "Get-Content -LiteralPath:" + SCHLUESSEL_ORT,
    'cat --file="' + SCHLUESSEL_ORT + '"',
    "bash -c 'cat " + SCHLUESSEL_ORT + "'",
])
def test_shell_blockt_geheimnis_pfad(adapter, tmp_path, tool, command):
    command = command.format(tmp=tmp_path.as_posix(), win=str(tmp_path).replace("/", "\\"))
    erlaubt, grund = adapter.pruefe(tool, {"command": command}, str(tmp_path))
    assert erlaubt is False
    assert "Geheimnisschutz" in grund and "deny_policy.json" in grund


@pytest.mark.parametrize("tool", ["bash", "powershell"])
@pytest.mark.parametrize("command", [
    "cat .env.example", "cat .env.sample", "git log -1", "pytest -q",
    "cat scripts/halte_tafel.py", 'cat "ordner mit leerraum/.env.example"',
])
def test_shell_erlaubt_normale_befehle_und_platzhalter(adapter, tmp_path, tool, command):
    assert adapter.pruefe(tool, {"command": command}, str(tmp_path)) == (True, None)


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("command", [
    "git stash", "git stash pop",
    pytest.param("echo probe > " + PROBE_HAUPT + "/probe.txt", id="hauptordner-schreiben"),
])
def test_shell_hauptordner_und_stash_bleiben_gesperrt(adapter, tmp_path, command):
    erlaubt, grund = adapter.pruefe("bash", {"command": command}, str(tmp_path))
    assert erlaubt is False and grund


def test_shell_klassifikation_ausfall_blockt(adapter, tmp_path, monkeypatch):
    def kaputt(*args):
        raise OSError("synthetischer Policy-Lesefehler")

    monkeypatch.setattr(adapter._KERN["secret"], "_is_secret", kaputt)
    erlaubt, grund = adapter.pruefe("bash", {"command": "git log -1"}, str(tmp_path))
    assert erlaubt is False and "Geheimnis-Klassifikation (Shell)" in grund
    assert "fail-closed" in grund


def test_shell_policy_ladefehler_blockt(adapter, tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, "_KERN_FEHLER", "Policy nicht ladbar")
    erlaubt, grund = adapter.pruefe("bash", {"command": "git log -1"}, str(tmp_path))
    assert erlaubt is False and "Policy nicht ladbar" in grund


@pytest.mark.parametrize("tool", ["bash", "powershell"])
def test_verwerfen_rot_und_gruen(tmp_path, tool):
    # V1: Prozessaufrufe je Zustand belegen den echten Pi-JSON-/Exit-Vertrag.
    from test_codex_hooks_e712a import _verwerfen_git, _verwerfen_repo
    repo = _verwerfen_repo(tmp_path)
    script = Path(__file__).resolve().parents[1] / "scripts/hooks/pi_gate_adapter.py"

    def urteil(command, cwd=repo):
        p = subprocess.run([sys.executable, str(script)], check=False, input=json.dumps({
            "tool": tool, "args": {"command": command}, "cwd": str(cwd)}).encode(),
            capture_output=True, timeout=60)
        obj = json.loads(p.stdout)
        assert p.returncode == (0 if obj["erlaubt"] else 2), p.stderr
        return obj

    assert urteil("git reset --hard")["erlaubt"] is True
    (repo / "f").write_text("zwei\n", encoding="utf-8")
    _verwerfen_git(repo, "add", "f")  # echte Vormerkung fuer restore --staged
    obj = urteil("git reset --hard")
    assert obj["erlaubt"] is False
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    assert obj["grund"] == verwerfen_grund("git reset --hard", str(repo), tool)
    for command in ("git restore --staged f", "git switch other"):
        assert urteil(command)["erlaubt"] is True
    cd = "Set-Location" if tool == "powershell" else "cd"
    assert urteil(f'{cd} "{repo.as_posix()}"; git reset --hard', tmp_path)["erlaubt"] is False
    # Unterschiedliche Shell-Grammatik: Bash-Backtick fuehrt aus, PS maskiert nur.
    assert urteil("echo `git reset --hard`")["erlaubt"] is (tool == "powershell")
    wt = tmp_path / "wt"
    _verwerfen_git(repo, "worktree", "add", "-qb", "wt", str(wt))
    command = f'git worktree remove -f "{wt.as_posix()}"'
    assert urteil(command)["erlaubt"] is True
    (wt / "f").write_text("ungesichert\n", encoding="utf-8")
    assert urteil(command)["erlaubt"] is False
    assert (repo / "f").read_text(encoding="utf-8") == "zwei\n"
    assert _verwerfen_git(repo, "diff", "--cached", "--name-only").stdout.strip() == b"f"


@pytest.mark.parametrize("fehler", ["laden", "lauf"])
def test_verwerfen_ausfall_blockt(adapter, tmp_path, monkeypatch, fehler):
    import builtins
    from types import SimpleNamespace
    original = builtins.__import__
    versuche = []

    def kaputt(*a, **kw):
        raise RuntimeError("synthetischer Ausfall")

    def laden(name, *a, **kw):
        if name == "checks.git_verwerfen":
            versuche.append(name)
            if fehler == "laden":
                raise ImportError("synthetischer Ausfall")
            return SimpleNamespace(verwerfen_grund=kaputt)
        return original(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", laden)
    for tool in ("bash", "powershell"):
        assert adapter.pruefe(tool, {"command": "git status"}, str(tmp_path)) == (True, None)
        assert versuche == []
    for tool in ("bash", "powershell"):
        erlaubt, grund = adapter.pruefe(tool, {"command": "git reset --hard"}, str(tmp_path))
        assert erlaubt is False and "Verwerfen-Pruefung fehlgeschlagen" in grund
        assert "fail-closed" in grund
    assert len(versuche) == 2


def test_verwerfen_hinter_find_exec_nicht_im_falschen_ordner(adapter, tmp_path):
    # Nur Text pruefen: find wird nie ausgefuehrt. Der Kern kann dessen CWD nicht bestimmen.
    from test_codex_hooks_e712a import _verwerfen_repo

    dirty = _verwerfen_repo(tmp_path)
    (dirty / "f").write_text("ungesichert\n", encoding="utf-8")
    clean_parent = tmp_path / "clean"
    clean_parent.mkdir()
    clean = _verwerfen_repo(clean_parent)
    # Gezielte Datei in beiden Repos, damit der bestehende Baum-Schutz frei bleibt.
    command = f'cd "{clean.as_posix()}"; find f -exec git reset --hard \\;'
    assert adapter.pruefe("bash", {"command": command}, str(dirty)) == (True, None)
    # Die direkte Pruefung am ganzen Befehl bleibt aktiv.
    assert adapter.pruefe("bash", {"command": "git reset --hard"}, str(dirty))[0] is False
    assert (dirty / "f").read_text(encoding="utf-8") == "ungesichert\n"


def test_shell_unbalancierte_quotes_blocken(adapter, tmp_path):
    erlaubt, grund = adapter.pruefe("bash", {"command": 'cat "unvollstaendig'}, str(tmp_path))
    assert erlaubt is False and "nicht tokenisierbar" in grund
